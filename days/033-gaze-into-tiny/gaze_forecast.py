"""Forecast a near-term gaze shift from recorded eye history and frozen Tiny features."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path

import numpy as np


SCHEMA = "zuco-200ms-gaze-shift-v1"
RATE = 50
HORIZON_SAMPLES = 10
DISPLACEMENT_THRESHOLD = 0.05
HOLDOUT = "sub-YFS"
STRIDE = 10
EMBEDDING_COMPONENTS = 12
REGULARIZATION = (0.1, 1.0, 10.0)
FEATURE_COUNT = 2 + 4 * 9
KINDS = ("gaze", "tiny_and_gaze")


def _history(samples):
    gaze = np.asarray(samples, dtype=np.float64)
    if gaze.shape != (RATE, 3):
        return None
    xy = gaze[:, :2]
    valid = (np.isfinite(gaze).all(axis=1) & (gaze[:, 2] > 0.5)
             & ((xy >= 0) & (xy <= 1)).all(axis=1))
    if valid.sum() < 40 or not valid[-1] or valid[-5:].sum() < 4:
        return None
    origin = np.median(xy[-5:][valid[-5:]], axis=0)
    features = origin.tolist()
    for length in (5, 10, 25, 50):
        tail = xy[-length:]
        valid_tail = valid[-length:]
        points = tail[valid_tail]
        std = points.std(axis=0)
        span = np.ptp(points, axis=0)
        deltas = np.diff(tail, axis=0)[valid_tail[1:] & valid_tail[:-1]]
        if len(deltas):
            velocity = np.linalg.norm(deltas, axis=1)
            mean_delta = deltas.mean(axis=0)
            movement = [*mean_delta, velocity.mean(), velocity.max()]
        else:
            movement = [0.0, 0.0, 0.0, 0.0]
        features.extend([valid_tail.mean(), *std, *span, *movement])
    return np.asarray(features), origin


@dataclass(frozen=True)
class Forecast:
    kind: str
    center: np.ndarray
    scale: np.ndarray
    weight: np.ndarray
    intercept: float
    embedding_center: np.ndarray
    embedding_basis: np.ndarray
    beats_constant: bool
    rank_head: Forecast | None = None
    rank_mean: float = 0.0
    rank_std: float = 1.0
    has_discrimination: bool = False

    @property
    def horizon_ms(self):
        return HORIZON_SAMPLES * 1000 // RATE

    @property
    def threshold(self):
        return DISPLACEMENT_THRESHOLD

    def _logit(self, samples, registers):
        history = _history(samples)
        if history is None:
            return None
        features, _ = history
        if self.kind == "tiny_and_gaze":
            embedding = np.asarray(registers, dtype=np.float64)
            if embedding.shape != (4, 192) or not np.isfinite(embedding).all():
                return None
            projected = (embedding.ravel() - self.embedding_center) @ self.embedding_basis.T
            features = np.concatenate((features, projected))
        return float(((features - self.center) / self.scale) @ self.weight + self.intercept)

    def predict(self, samples, registers=None):
        """Return a probability, or None when recent gaze or required registers are unusable."""
        score = self._logit(samples, registers)
        return None if score is None else float(1 / (1 + np.exp(-np.clip(score, -35, 35))))

    def shift_score(self, samples, registers):
        """Return a unitless experimental ranking score in training standard deviations."""
        if not self.has_discrimination or self.rank_head is None:
            return None
        score = self.rank_head._logit(samples, registers)
        return None if score is None else (score - self.rank_mean) / self.rank_std


def _load_head(record, kind, *, prefix="", beats_constant=False):
    center = np.asarray(record[prefix + "center"], dtype=np.float64)
    scale = np.asarray(record[prefix + "scale"], dtype=np.float64)
    weight = np.asarray(record[prefix + "weight"], dtype=np.float64)
    intercept = float(record[prefix + "intercept"].item())
    embedding_center = np.asarray(record[prefix + "embedding_center"], dtype=np.float64)
    embedding_basis = np.asarray(record[prefix + "embedding_basis"], dtype=np.float64)
    n_components = EMBEDDING_COMPONENTS if kind == "tiny_and_gaze" else 0
    feature_shape = (FEATURE_COUNT + n_components,)
    if (center.shape != feature_shape or scale.shape != feature_shape or weight.shape != feature_shape
            or embedding_center.shape != ((768,) if n_components else (0,))
            or embedding_basis.shape != (n_components, 768)
            or not all(np.isfinite(x).all() for x in (center, scale, weight, intercept, embedding_center, embedding_basis))
            or not (scale > 0).all()):
        raise ValueError("Malformed gaze forecast parameters.")
    return Forecast(kind, center, scale, weight, intercept, embedding_center, embedding_basis, beats_constant)


def load_forecast(path):
    """Load the numeric forecast heads without pickle or network access."""
    with np.load(path, allow_pickle=False) as record:
        schema = str(record["schema"].item())
        kind = str(record["kind"].item())
        if schema != SCHEMA or kind not in KINDS:
            raise ValueError("Unsupported gaze forecast format or input features.")
        probability_head = _load_head(record, kind, beats_constant=bool(record["beats_constant"].item()))
        if not any(name.startswith("rank_") for name in record.files):
            return probability_head
        rank_head = _load_head(record, "tiny_and_gaze", prefix="rank_")
        rank_mean = float(record["rank_mean"].item())
        rank_std = float(record["rank_std"].item())
        if not np.isfinite([rank_mean, rank_std]).all() or rank_std <= 0:
            raise ValueError("Malformed gaze shift score normalization.")
        return replace(probability_head, rank_head=rank_head, rank_mean=rank_mean, rank_std=rank_std,
                       has_discrimination=bool(record["rank_has_discrimination"].item()))


def _read_examples(folder):
    for source in sorted(folder.glob("sub-*/eeg/*_recording-eyetrack_physio.tsv.gz")):
        stem = source.name.removesuffix(".tsv.gz")
        metadata = json.loads(source.with_name(stem + ".json").read_text())
        rate = metadata["SamplingFrequency"]
        if rate != 500 or metadata["Columns"][:3] != ["eye1_x_coordinate", "eye1_y_coordinate", "eye1_pupil_size"]:
            raise ValueError(f"Expected 500 Hz ZuCo eye tracking coordinates in {source}.")
        raw = np.loadtxt(source, delimiter="\t")[::int(rate / RATE)]
        xy = raw[:, :2] / np.array([800.0, 600.0])
        valid = (np.isfinite(raw[:, :3]).all(axis=1) & (raw[:, 2] > 0)
                 & ((xy >= 0) & (xy <= 1)).all(axis=1))
        samples = np.column_stack((np.where(valid[:, None], xy, 0), valid)).astype(np.float32)
        subject = source.parents[1].name
        for anchor in range(RATE - 1, len(samples) - HORIZON_SAMPLES, STRIDE):
            history = samples[anchor - RATE + 1:anchor + 1]
            sample = _history(history)
            if sample is None or not valid[anchor + 1:anchor + HORIZON_SAMPLES + 1].all():
                continue
            features, origin = sample
            future = xy[anchor + 1:anchor + HORIZON_SAMPLES + 1]
            centers = np.median(np.stack((future[:-2], future[1:-1], future[2:])), axis=0)
            target = float(np.linalg.norm(centers - origin, axis=1).max()) >= DISPLACEMENT_THRESHOLD
            yield subject, stem, history, features, target


def _embed(adapter_path, gaze):
    import torch
    from gaze_adapter import load_adapter

    torch.set_num_threads(4)
    adapter, _ = load_adapter(adapter_path)
    with torch.inference_mode():
        features = [adapter(torch.from_numpy(batch)).flatten(1).numpy()
                    for batch in np.array_split(gaze, max(1, (len(gaze) + 63) // 64))]
    return np.concatenate(features).astype(np.float64)


def _fit(kind, regularization, features, embeddings, targets):
    from sklearn.decomposition import PCA
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    if kind == "tiny_and_gaze":
        pca = PCA(n_components=EMBEDDING_COMPONENTS, svd_solver="randomized", random_state=0)
        features = np.column_stack((features, pca.fit_transform(embeddings)))
        embedding_center = pca.mean_
        embedding_basis = pca.components_
    else:
        embedding_center = np.empty(0)
        embedding_basis = np.empty((0, 768))
    scaler = StandardScaler()
    scaled = scaler.fit_transform(features)
    head = LogisticRegression(C=regularization, max_iter=500).fit(scaled, targets)
    return Forecast(kind, scaler.mean_, scaler.scale_, head.coef_[0], float(head.intercept_[0]),
                    embedding_center, embedding_basis, False)


def _logits(model, features, embeddings):
    if model.kind == "tiny_and_gaze":
        projected = (embeddings - model.embedding_center) @ model.embedding_basis.T
        features = np.column_stack((features, projected))
    return ((features - model.center) / model.scale) @ model.weight + model.intercept


def _probabilities(model, features, embeddings):
    return 1 / (1 + np.exp(-np.clip(_logits(model, features, embeddings), -35, 35)))


def _scores(targets, predicted):
    from sklearn.metrics import average_precision_score, roc_auc_score

    p = np.clip(predicted, 1e-12, 1 - 1e-12)
    return {
        "brier": float(np.mean((p - targets) ** 2)),
        "log_loss": float(-np.mean(targets * np.log(p) + (1 - targets) * np.log1p(-p))),
        "roc_auc": float(roc_auc_score(targets, p)),
        "average_precision": float(average_precision_score(targets, p)),
        "mean_probability": float(p.mean()),
    }


def fit(dataset, adapter, output):
    examples = list(_read_examples(dataset))
    if not examples:
        raise ValueError(f"No eligible eye-tracking windows in {dataset}.")
    subjects, runs, histories, features, targets = map(np.asarray, zip(*examples))
    training = subjects != HOLDOUT
    test = ~training
    groups = sorted(set(subjects[training]))
    if len(groups) < 2 or not test.any():
        raise ValueError("Expected at least two training subjects and the YFS holdout.")
    print(f"Forecast corpus: {len(subjects)} windows across {len(set(runs))} real runs.", flush=True)
    embeddings = _embed(adapter, histories)

    def prevalence(mask):
        return np.full(np.count_nonzero(mask), targets[training & ~mask].mean())

    candidate_scores = {kind: {} for kind in KINDS}
    constant_scores = {subject: _scores(targets[subjects == subject], prevalence(subjects == subject))
                       for subject in groups}
    for kind in KINDS:
        for c_value in REGULARIZATION:
            folds = {}
            for subject in groups:
                validation = subjects == subject
                train = training & ~validation
                model = _fit(kind, c_value, features[train], embeddings[train], targets[train])
                predicted = _probabilities(model, features[validation], embeddings[validation])
                folds[subject] = _scores(targets[validation], predicted)
            candidate_scores[kind][c_value] = folds
    choices = {kind: min(REGULARIZATION, key=lambda c: np.mean([row["brier"] for row in rows[c].values()]))
               for kind, rows in candidate_scores.items()}
    gaze_cv = candidate_scores["gaze"][choices["gaze"]]
    combo_cv = candidate_scores["tiny_and_gaze"][choices["tiny_and_gaze"]]
    # Require an improvement on both development subjects before adding Tiny features.
    selected = ("tiny_and_gaze" if all(combo_cv[s]["brier"] < gaze_cv[s]["brier"] for s in groups)
                else "gaze")
    print(f"Development selected {selected}; evaluating untouched subject {HOLDOUT}.", flush=True)
    models = {kind: _fit(kind, choices[kind], features[training], embeddings[training], targets[training])
              for kind in KINDS}
    results = {"prevalence": _scores(targets[test], prevalence(test))}
    for kind, model in models.items():
        results[kind] = _scores(targets[test], _probabilities(model, features[test], embeddings[test]))
    model = models[selected]
    beats_constant = results[selected]["brier"] < results["prevalence"]["brier"]
    rank = models["tiny_and_gaze"]
    training_logits = _logits(rank, features[training], embeddings[training])
    rank_mean, rank_std = float(training_logits.mean()), float(training_logits.std())
    development_auc = {subject: row["roc_auc"] for subject, row in combo_cv.items()}
    holdout_auc = results["tiny_and_gaze"]["roc_auc"]
    has_discrimination = min(*development_auc.values(), holdout_auc) > 0.5
    report = {
        "schema": SCHEMA,
        "source": "ZuCo 2.0 task-specific reading, NEMAR nm000279",
        "coordinate_space": "screen (800 by 600 px, normalized separately to [0,1])",
        "history_samples": RATE,
        "sample_rate_hz": RATE,
        "stride_seconds": STRIDE / RATE,
        "horizon_ms": HORIZON_SAMPLES * 1000 // RATE,
        "normalized_displacement_threshold": DISPLACEMENT_THRESHOLD,
        "positive_definition": "At least one centered three-sample future median in the next 200 ms moves at least 0.05 in Euclidean normalized-screen position relative to the last five history samples' valid median.",
        "eligibility": "At least 40/50 valid history samples, last sample valid, at least four of last five valid, all 10 future samples valid for labels.",
        "tiny": "Frozen existing gaze adapter and Meta Tiny encoder, 12-dimensional PCA fit separately per development fold. Adapter previously trained to approximate paired EEG features on YDR/YHS; YFS has not trained it.",
        "selection": "Logistic regularization chosen by mean Brier on development participants held out in turn. Combined readout must beat gaze-only Brier on both development subjects. Model choice does not access YFS.",
        "selected": selected,
        "selected_beats_holdout_prevalence": beats_constant,
        "development_participants": groups,
        "holdout_participant": HOLDOUT,
        "counts": {subject: {"windows": int((subjects == subject).sum()), "runs": len(set(runs[subjects == subject])),
                             "positive_fraction": float(targets[subjects == subject].mean())}
                   for subject in sorted(set(subjects))},
        "development_prevalence": constant_scores,
        "development_candidates": candidate_scores,
        "selected_regularization": choices,
        "holdout_results": results,
        "experimental_ranking": {
            "head": "tiny_and_gaze",
            "score": "Combined-model logit centered and scaled by its training-window mean and standard deviation.",
            "training_logit_mean": rank_mean,
            "training_logit_std": rank_std,
            "has_discrimination": has_discrimination,
            "auc_gate": "Combined ROC AUC must exceed 0.5 on both development folds and untouched YFS.",
            "development_combined_roc_auc": development_auc,
            "holdout_combined_roc_auc": holdout_auc,
            "holdout_gaze_only_roc_auc": results["gaze"]["roc_auc"],
            "interpretation": "Unitless experimental ranking, not a calibrated probability. This comparison does not establish a reliable improvement from Tiny features.",
        },
        "limitations": "One held-out participant during screen reading, overlapping windows, no cross-device validation or EEG inference. Forecast probabilities are experimental.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output, schema=SCHEMA, kind=selected, center=model.center, scale=model.scale,
                        weight=model.weight, intercept=model.intercept, embedding_center=model.embedding_center,
                        embedding_basis=model.embedding_basis, beats_constant=beats_constant,
                        rank_center=rank.center, rank_scale=rank.scale, rank_weight=rank.weight,
                        rank_intercept=rank.intercept, rank_embedding_center=rank.embedding_center,
                        rank_embedding_basis=rank.embedding_basis, rank_mean=rank_mean, rank_std=rank_std,
                        rank_has_discrimination=has_discrimination)
    output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"selected": selected, "beats_holdout_prevalence": beats_constant,
                      "counts": report["counts"], "holdout_results": results,
                      "experimental_ranking": report["experimental_ranking"]}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("adapter", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    fit(args.dataset, args.adapter, args.output)


if __name__ == "__main__":
    main()
