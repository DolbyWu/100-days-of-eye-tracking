"""Compare visual and gaze features on held-out StudyForrest movie runs."""
import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import eigh
from scipy.stats import false_discovery_control


CONDITIONS = {"video": "Video only", "gaze": "Video + aligned gaze", "shifted": "Video + shifted gaze"}
TEST_RUNS = (7, 8)
TR_SECONDS = 2
DISPLAY_LATENCY_SECONDS = 0.100
RESPONSE_LAGS = np.array([2, 3, 4])  # 4, 6 and 8 seconds before BOLD
SHIFT = 30  # 60 seconds earlier within the same run, with no wrap
RIDGE_STRENGTHS = np.array([0.003, 0.03, 0.3, 3.0])
MIN_SUBJECTS = 10


def load_frame_features(directory, cuts_directory, run):
    prefix = directory / f"fg_av_ger_seg{run - 1}"
    optical = []
    for name, column in (("brmean", "brmean"), ("brlr", "brlr"), ("brud", "brud"), ("normdiff", "norm_diff")):
        data = pd.read_csv(f"{prefix}_{name}.tsv", sep="\t")
        if not np.allclose(data.onset, np.arange(len(data)) / 25, atol=0.0001):
            raise ValueError(f"Unexpected media time grid: {prefix}_{name}")
        optical.append(data[column].to_numpy(dtype=float))

    phash = pd.read_csv(f"{prefix}_phash.tsv", sep="\t", dtype={"phash": str})
    if not np.allclose(phash.onset, np.arange(len(phash)) / 25, atol=0.0001):
        raise ValueError(f"Unexpected pHash grid: {prefix}")
    if not phash.phash.str.fullmatch("[0-9a-fA-F]{36}").all():
        raise ValueError(f"Expected 144-bit frame hashes: {prefix}")
    packed = np.frombuffer(bytes.fromhex("".join(phash.phash)), dtype=np.uint8)
    bits = np.unpackbits(packed).reshape(-1, 12, 12)
    # Retain the lowest spatial frequencies. The published normdiff uses all bits.
    low_frequency_bits = bits[:, :6, :6].reshape(len(phash), -1)
    cuts = pd.read_csv(cuts_directory / f"cuts_segment{run - 1}.csv")["1st_shot_frame"].to_numpy(dtype=int)
    frames = np.arange(len(phash))
    shot_starts = np.unique(np.r_[0, cuts])
    shot_age = (frames - shot_starts[np.searchsorted(shot_starts, frames, side="right") - 1]) / 25
    return np.column_stack([*optical, np.isin(frames, cuts), np.log1p(shot_age)]), low_frequency_bits


def visual_bold_grid(events_path, n_trs, frame_features):
    frame_stats, frame_bits = frame_features
    events = pd.read_csv(events_path, sep="\t", usecols=["onset", "videotime", "frameidx"])
    video_frames = events.frameidx.to_numpy(dtype=int)
    if not np.allclose(events.videotime, video_frames / 25, atol=0.001):
        raise ValueError(f"Movie timestamps and frame numbers differ in {events_path}")
    tr_bins = np.floor((events.onset.to_numpy() + DISPLAY_LATENCY_SECONDS) / TR_SECONDS).astype(int)
    keep = (tr_bins >= 0) & (tr_bins < n_trs) & (video_frames >= 0) & (video_frames < len(frame_bits))
    tr_bins = tr_bins[keep]
    video_frames = video_frames[keep]
    count = np.bincount(tr_bins, minlength=n_trs)
    count_safe = np.maximum(count, 1)

    values = frame_stats[video_frames]
    totals = np.zeros((n_trs, values.shape[1]), dtype=float)
    squares = np.zeros_like(totals)
    np.add.at(totals, tr_bins, values)
    np.add.at(squares, tr_bins, values**2)
    means = totals / count_safe[:, None]
    spreads = np.sqrt(np.maximum(squares / count_safe[:, None] - means**2, 0))

    bits = np.zeros((n_trs, frame_bits.shape[1]), dtype=float)
    np.add.at(bits, tr_bins, frame_bits[video_frames])
    features = np.column_stack([means, spreads, bits / count_safe[:, None]])
    features[count < 25] = np.nan  # Require at least half of the nominal 50 frames in a TR.
    return features


def align_conditions(video, gaze, measured):
    sample = np.arange(SHIFT + RESPONSE_LAGS.max(), len(video))
    history = sample[:, None] - RESPONSE_LAGS
    video_history = video[history].reshape(len(sample), -1)
    actual_history = gaze[history].reshape(len(sample), -1)
    shifted_history = gaze[history - SHIFT].reshape(len(sample), -1)
    shared = (
        np.isfinite(video_history).all(axis=1)
        & np.isfinite(actual_history).all(axis=1)
        & np.isfinite(shifted_history).all(axis=1)
    )
    return (
        {
            "video": video_history[shared],
            "gaze": np.column_stack([video_history, actual_history])[shared],
            "shifted": np.column_stack([video_history, shifted_history])[shared],
        },
        measured[sample[shared]],
        sample[shared],
    )


def pearson(predicted, measured):
    centered_p = predicted - predicted.mean(axis=0)
    centered_y = measured - measured.mean(axis=0)
    denominator = np.linalg.norm(centered_p, axis=0) * np.linalg.norm(centered_y, axis=0)
    return np.divide(
        (centered_p * centered_y).sum(axis=0),
        denominator,
        out=np.zeros_like(denominator),
        where=denominator > 1e-12,
    )


def ridge_path(train_x, train_y, test_x, strengths):
    # Standardize and fit using only the fit fold. Use one decomposition for the
    # entire regularization grid and a shared strength across parcels.
    center = train_x.mean(axis=0)
    scale = train_x.std(axis=0)
    scale[scale < 1e-8] = 1
    train = (train_x - center) / scale
    test = (test_x - center) / scale
    mean_y = train_y.mean(axis=0)
    eigenvalues, axes = eigh(train.T @ train, check_finite=False)
    projected = axes.T @ (train.T @ (train_y - mean_y))
    test_axes = test @ axes
    eigenvalues = np.maximum(eigenvalues, 0)
    return [
        (test_axes / (eigenvalues + strength * len(train))) @ projected + mean_y
        for strength in strengths
    ]


def model_subject(designs, condition, usable_parcels):
    train_runs = [run for run in designs if run not in TEST_RUNS]
    matrices = {run: (x[condition], y[:, usable_parcels]) for run, (x, y, _) in designs.items()}

    def combine(runs):
        runs = list(runs)
        return tuple(np.concatenate([matrices[run][axis] for run in runs]) for axis in (0, 1))

    scores = []
    for dev in train_runs:
        train_x, train_y = combine(run for run in train_runs if run != dev)
        dev_x, dev_y = matrices[dev]
        scores.append([
            pearson(prediction, dev_y).mean()
            for prediction in ridge_path(train_x, train_y, dev_x, RIDGE_STRENGTHS)
        ])
    chosen = RIDGE_STRENGTHS[np.argmax(np.mean(scores, axis=0))]

    train_x, train_y = combine(train_runs)
    predictions = {
        run: ridge_path(train_x, train_y, matrices[run][0], [chosen])[0]
        for run in TEST_RUNS
    }
    test_r = np.mean([pearson(predictions[run], matrices[run][1]) for run in TEST_RUNS], axis=0)
    return test_r, predictions, float(chosen)


def paired_statistics(condition_scores):
    contrasts = condition_scores[:, 1:2] - condition_scores[:, [0, 2]]
    n_people, _, n_parcels = contrasts.shape
    flips = np.asarray(list(product((-1.0, 1.0), repeat=n_people)))
    rng = np.random.default_rng(34)
    adjusted = np.ones(n_parcels)
    tested = np.zeros(n_parcels, dtype=bool)
    p_values = np.ones(n_parcels)
    intervals = np.full((2, n_parcels), np.nan)
    for parcel in range(n_parcels):
        valid = np.isfinite(contrasts[:, :, parcel]).all(axis=1)
        paired = contrasts[valid, :, parcel]
        if not len(paired):
            continue
        totals = paired.sum(axis=0)
        intervals[:, parcel] = np.percentile(
            paired[rng.integers(len(paired), size=(5000, len(paired))), 0].mean(axis=1), [2.5, 97.5]
        )
        if len(paired) >= MIN_SUBJECTS:
            # Intersection-union: the aligned model must beat each comparator.
            p_values[parcel] = np.max(np.mean(flips[:, valid] @ paired >= totals - 1e-12, axis=0))
            tested[parcel] = True
    if tested.any():
        adjusted[tested] = false_discovery_control(p_values[tested], method="bh")
    return adjusted, intervals, tested


def round_value(value):
    return round(float(value), 6) if np.isfinite(value) else None


def export_results(result_path, scores, roi_ids, labels, examples, participants, provenance):
    q, intervals, tested = paired_statistics(scores)
    n = np.isfinite(scores[:, 0]).sum(axis=0)
    average = np.divide(np.nansum(scores, axis=0), n, out=np.zeros(scores.shape[1:]), where=n > 0)
    rows = []
    for index in np.flatnonzero(n >= MIN_SUBJECTS):
        identifier = str(int(roi_ids[index]))
        base, aligned, shifted = average[:, index]
        rows.append({
            "id": identifier,
            **labels.get(identifier, {"label": f"Shen parcel {identifier}"}),
            "n": int(n[index]),
            "metrics": {key: {"r": round_value(value)} for key, value in zip(CONDITIONS, average[:, index])},
            "delta": {
                "value": round_value(aligned - base),
                "aligned_vs_shifted": round_value(aligned - shifted),
                "ci_low": round_value(intervals[0, index]),
                "ci_high": round_value(intervals[1, index]),
                "q": round_value(q[index]) if tested[index] else None,
                "supported": bool(tested[index] and q[index] < 0.05 and aligned > max(base, shifted)),
            },
        })
    if not rows:
        raise RuntimeError("No atlas parcels had enough complete paired participants.")
    rows.sort(key=lambda row: row["delta"]["value"], reverse=True)
    featured = next((row for row in rows if row["delta"]["supported"]), rows[0])
    example = export_example(featured, examples, roi_ids)
    result = {
        "schema_version": 1,
        "title": "StudyForrest | Does gaze improve prediction?",
        "conditions": [{"id": key, "label": value} for key, value in CONDITIONS.items()],
        "metric_label": "Held-out Pearson r",
        "split_label": f"{len(participants)} participants | fit runs 1–6, held-out runs 7–8",
        "notes": [
            "Offline StudyForrest: measured BOLD, movie-frame features and scanner eye tracking.",
            "Visual features: frame pHash, brightness, inter-frame change and cuts. All conditions use ridge regression.",
            "Shifted gaze is 60 s earlier in the same run. Three models use identical scored TRs.",
            "Asterisk: aligned beats both controls; paired sign-flip tests, BH q < .05.",
        ],
        "atlas": "StudyForrest aggregate Shen atlas; approximate anatomical labels from Harvard–Oxford overlap",
        "participants": participants,
        "tested_parcels": int(tested.sum()),
        "rois": rows,
        "timeseries": example,
        "provenance": provenance,
    }
    result_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = result_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
    temporary.replace(result_path)
    return result


def export_example(featured, examples, roi_ids):
    """Display the earliest held-out window for the first available participant."""
    parcel = np.flatnonzero(roi_ids == int(featured["id"]))[0]
    run = TEST_RUNS[0]
    for participant, (usable_parcels, designs, predictions) in examples.items():
        where = np.flatnonzero(usable_parcels == parcel)
        if not len(where):
            continue
        _, measured, sample = designs[run]
        begin = sample[0]
        show = sample < begin + 60
        return {
            "roi_id": featured["id"],
            "label": f"{participant} • held-out run {run} • {featured['label']}",
            "participant": participant,
            "run": run,
            "time_seconds": (sample[show] * TR_SECONDS).tolist(),
            "measured": measured[show, parcel].round(5).tolist(),
            "predictions": {
                condition: by_run[run][show, where[0]].round(5).tolist()
                for condition, by_run in predictions.items()
            },
        }
    raise RuntimeError("Could not find a held-out example for the top parcel.")


def run_analysis(args):
    with np.load(args.aligned, allow_pickle=False) as data:
        subjects, runs, roi_ids = data["subjects"], data["runs"], data["parcel_ids"]
        lengths, bold, gaze = data["lengths"], data["bold"], data["gaze"]
        names = data["gaze_feature_names"].tolist()
    if list(runs) != list(range(1, 9)):
        raise ValueError("Expected the eight StudyForrest audiovisual movie runs.")
    labels = json.loads(args.labels.read_text())
    gaze_columns = [names.index(name) for name in (
        "x_median_norm", "y_median_norm", "x_std_norm", "y_std_norm", "gaze_speed_mean_px_s"
    )]
    frame_features = {int(run): load_frame_features(args.frames, args.cuts, run) for run in runs}
    scores = np.full((len(subjects), len(CONDITIONS), len(roi_ids)), np.nan)
    examples = {}
    exclusions = {}
    sample_counts = {}
    ridge_choices = {}
    for index, subject in enumerate(subjects.tolist()):
        designs = {}
        for run_index, run in enumerate(runs.tolist()):
            length = lengths[index, run_index]
            events = args.events / subject / "ses-movie" / "func" / (
                f"{subject}_ses-movie_task-movie_run-{run}_events.tsv"
            )
            visual = visual_bold_grid(events, length, frame_features[run])
            real_gaze = gaze[index, run_index, :length, :][:, gaze_columns].astype(float)
            real_gaze[:, -1] = np.log1p(real_gaze[:, -1])
            designs[run] = align_conditions(visual, real_gaze, bold[index, run_index, :length])
        counts = {run: len(sample) for run, (_, _, sample) in designs.items()}
        if min(counts.values()) < 120:
            exclusions[subject] = counts
            print(subject, "excluded: fewer than 120 matched TRs in at least one run", counts, flush=True)
            continue
        usable = np.flatnonzero(np.all([
            np.isfinite(y).all(axis=0) & (np.nan_to_num(y).std(axis=0) > 1e-8)
            for _, y, _ in designs.values()
        ], axis=0))
        if not len(usable):
            raise RuntimeError(f"No parcel with complete BOLD across the eight runs for {subject}")
        predictions = {}
        ridge_choices[subject] = {}
        for condition_index, condition in enumerate(CONDITIONS):
            score, predictions[condition], strength = model_subject(designs, condition, usable)
            scores[index, condition_index, usable] = score
            ridge_choices[subject][condition] = strength
        examples[subject] = (usable, designs, predictions)
        sample_counts[subject] = counts
        print(subject, counts, len(usable), ridge_choices[subject], flush=True)

    provenance = {
        "sources": {
            "gaze_and_events": "https://openneuro.org/datasets/ds000113",
            "fmri": "https://github.com/psychoinformatics-de/studyforrest-data-aggregate/tree/9f0f805d39506f89aabbb51bee831799b1f37136",
            "visual_frames": "https://github.com/psychoinformatics-de/studyforrest-data-confoundsannotation",
            "visual_cuts": "https://github.com/psychoinformatics-de/studyforrest-data-phase2/tree/master/code/stimulus/movie",
            "anatomical_annotation": "https://fsl.fmrib.ox.ac.uk/fsl/docs/other/datasets.html",
        },
        "response_lags_seconds": (RESPONSE_LAGS * TR_SECONDS).tolist(),
        "display_latency_seconds": DISPLAY_LATENCY_SECONDS,
        "gaze_shift_seconds": -SHIFT * TR_SECONDS,
        "gaze_features": [names[column] for column in gaze_columns],
        "ridge_strengths": RIDGE_STRENGTHS.tolist(),
        "train_runs": [1, 2, 3, 4, 5, 6],
        "held_out_runs": list(TEST_RUNS),
        "scored_trs_per_run": sample_counts,
        "excluded_participants": exclusions,
        "ridge_selected_by_participant": ridge_choices,
        "scoring": "Pearson r averaged over held-out runs, then across paired participants. Exact one-sided paired sign flips per contrast, intersection-union p, BH correction over parcels. Intervals: descriptive paired 95% bootstrap.",
    }
    result = export_results(args.output, scores, roi_ids, labels, examples, list(examples), provenance)
    supported = [row for row in result["rois"] if row["delta"]["supported"]]
    print(f"{len(supported)}/{result['tested_parcels']} parcels passed both controls with BH q < .05.")
    for row in (supported or result["rois"])[:8]:
        print(row["id"], row["label"], row["metrics"], row["delta"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aligned", type=Path, required=True, help="Aligned StudyForrest BOLD and gaze NPZ")
    parser.add_argument("--events", type=Path, required=True, help="BIDS root with run-level frame events TSV")
    parser.add_argument("--frames", type=Path, required=True, help="Directory with StudyForrest visual feature TSVs")
    parser.add_argument("--cuts", type=Path, required=True, help="Directory with StudyForrest run-level shot cuts")
    parser.add_argument("--labels", type=Path, required=True, help="Anatomical parcel metadata JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run_analysis(args)


if __name__ == "__main__":
    main()
