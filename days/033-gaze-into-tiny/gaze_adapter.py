"""Train and run a gaze tokenizer in front of Meta's frozen Tiny encoder."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import torch
from torch import nn

REVISION = "ff11aae548ba58e318f041e2aed581ee69f85383"
ENCODER_ID = "facebook/universal-brain-tiny"
STEPS = 50
PATCH = 10


def load_tiny():
    from universal_brain import load_encoder

    return load_encoder("tiny", device="eeg", revision=REVISION, progress=False).eval().requires_grad_(False)


class GazeAdapter(nn.Module):
    """Turn gaze into tokens without using the EEG patchifier or electrode positions."""

    def __init__(self, tiny):
        super().__init__()
        self.core = tiny.model
        width = self.core.encoder_dim
        self.tokenizer = nn.Sequential(nn.Linear(PATCH * 3, width), nn.GELU(), nn.Linear(width, width))
        self.positions = nn.Parameter(torch.randn(STEPS // PATCH, width) * 0.02)

    def forward(self, samples):
        if samples.ndim != 3 or samples.shape[1:] != (STEPS, 3):
            raise ValueError("Expected gaze shaped (batch, 50, 3) with x, y and validity.")
        valid = samples[..., 2:3] > 0.5
        xy = torch.where(valid, 2 * samples[..., :2] - 1, 0)
        inputs = torch.cat((xy, valid.to(samples.dtype)), dim=-1).reshape(len(samples), STEPS // PATCH, -1)
        mask = valid.reshape(len(samples), STEPS // PATCH, PATCH).any(dim=-1)
        tokens = self.tokenizer(inputs) + self.positions
        # This is the same shared encoder path used by NeuralTrain's EEG wrapper,
        # after that wrapper tokenizes EEG. Here every data token came from gaze.
        return self.core._run_encoder(tokens, mask, return_registers=True)

    def learned_state(self):
        return {"tokenizer": self.tokenizer.state_dict(), "positions": self.positions.detach().cpu()}


def load_adapter(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint["revision"] != REVISION or checkpoint["schema"] != "gaze50-v1":
        raise ValueError("Checkpoint targets a different Tiny revision or gaze input format.")
    adapter = GazeAdapter(load_tiny())
    adapter.tokenizer.load_state_dict(checkpoint["learned"]["tokenizer"])
    with torch.no_grad():
        adapter.positions.copy_(checkpoint["learned"]["positions"])
    return adapter.eval(), checkpoint["metadata"]


def fit(args):
    from sklearn.linear_model import Ridge

    with np.load(args.pairs, allow_pickle=False) as pairs:
        gaze = torch.from_numpy(pairs["gaze"].astype(np.float32))
        teacher = torch.from_numpy(pairs["registers"].astype(np.float32))
        groups = pairs["participants"].astype(str)
    if not np.isfinite(gaze.numpy()).all() or not np.isfinite(teacher.numpy()).all():
        raise ValueError("Calibration data contains non-finite values.")
    if teacher.shape != (len(gaze), 4, 192):
        raise ValueError("Expected synchronized Tiny EEG teacher targets shaped (N,4,192).")

    test = groups == args.holdout
    if not 10 <= test.sum() <= len(test) - 10:
        raise ValueError("Need at least 10 windows each in the held-out participant and training data.")
    is_test = torch.from_numpy(test)
    x_train, x_test = gaze[~is_test], gaze[is_test]
    y_train, y_test = teacher[~is_test], teacher[is_test]
    mean = y_train.mean(0)
    scale = y_train.std(0).clamp_min(max(float(y_train.std()) * 0.03, 1e-4))

    adapter = GazeAdapter(load_tiny())
    adapter.tokenizer.train()
    optimizer = torch.optim.AdamW([*adapter.tokenizer.parameters(), adapter.positions], lr=0.002)
    for epoch in range(args.epochs):
        total = 0.0
        for batch in torch.randperm(len(x_train)).split(24):
            optimizer.zero_grad(set_to_none=True)
            error = (adapter(x_train[batch]) - y_train[batch]) / scale
            loss = error.square().mean()
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(batch)
        print(f"epoch {epoch + 1}/{args.epochs} train_nmse={total / len(x_train):.4f}", flush=True)

    adapter.eval()
    with torch.inference_mode():
        predicted = torch.cat([adapter(batch) for batch in x_test.split(32)])
        delta = (predicted[1:] - predicted[:-1]).square().mean().sqrt()
    ridge = Ridge(alpha=10.0).fit(x_train.flatten(1).numpy(), y_train.flatten(1).numpy())
    ridge_pred = torch.from_numpy(ridge.predict(x_test.flatten(1).numpy())).reshape_as(y_test)

    def normalized_mse(values):
        return float(((values - y_test) / scale).square().mean())

    metadata = {
        "input": "one second of top-left normalized gaze at 50 Hz",
        "target": "4x192 frozen Tiny EEG registers from simultaneous EEG",
        "calibration": "ZuCo 2.0 screen eye tracking",
        "holdout_participant": args.holdout,
        "training_participants": sorted(set(map(str, groups[~test]))),
        "train_windows": len(x_train),
        "heldout_windows": len(x_test),
        "heldout_adapter_nmse": normalized_mse(predicted),
        "heldout_mean_nmse": normalized_mse(mean),
        "heldout_direct_ridge_nmse": normalized_mse(ridge_pred),
        "adjacent_gaze_output_rms_difference": float(delta),
    }
    args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"revision": REVISION, "schema": "gaze50-v1", "learned": adapter.learned_state(),
                "metadata": metadata}, args.checkpoint)
    args.checkpoint.with_suffix(".json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(metadata, indent=2), flush=True)


def smoke():
    adapter = GazeAdapter(load_tiny())
    # Synthetic trajectories check wiring and gradient flow, not scientific validity.
    samples = torch.zeros(2, STEPS, 3)
    samples[:, :, 0] = torch.linspace(0.25, 0.75, STEPS)
    samples[1, :, 0] = samples[0, :, 0].flip(0)
    samples[:, :, 1] = 0.5
    samples[:, :, 2] = 1
    output = adapter(samples)
    output.square().mean().backward()
    assert output.shape == (2, 4, 192) and torch.isfinite(output).all()
    assert not torch.allclose(output[0], output[1])
    assert torch.count_nonzero(adapter.tokenizer[0].weight.grad) > 0
    assert all(parameter.grad is None for parameter in adapter.core.parameters())
    print(json.dumps({"model": ENCODER_ID, "revision": REVISION, "shape": list(output.shape),
                      "input": "synthetic gaze for wiring check only", "core_frozen": True,
                      "trajectory_changes_output": True}))


def emit(adapter, metadata, samples, source, source_time, coordinate_space, source_epoch_ns=None):
    with torch.inference_mode():
        registers = adapter(torch.as_tensor(samples, dtype=torch.float32)[None])[0]
    print(json.dumps({
        "model": ENCODER_ID,
        "gaze_source": source,
        "start_seconds": float(source_time),
        "source_epoch_ns": str(source_epoch_ns) if source_epoch_ns is not None else None,
        "coordinate_space": coordinate_space,
        "valid_fraction": float(np.mean(samples[:, 2])),
        "calibration": metadata["calibration"],
        "calibration_cross_device_validated": False,
        "heldout_beats_mean": metadata["heldout_adapter_nmse"] < metadata["heldout_mean_nmse"],
        "registers": registers.tolist(),
    }, separators=(",", ":")), flush=True)


def live(args):
    from gaze_input import iter_live_windows

    adapter, metadata = load_adapter(args.checkpoint)
    print(f"Waiting for gaze OSC on 127.0.0.1:{args.port}", file=sys.stderr, flush=True)
    for index, window in enumerate(
        iter_live_windows(port=args.port, timeout=args.timeout, surface=args.surface), start=1
    ):
        emit(adapter, metadata, window.samples, "Day 12 OSC", window.start_s, window.coordinate_space,
             source_epoch_ns=window.epoch_ns)
        if args.limit and index >= args.limit:
            break


def replay(args):
    adapter, metadata = load_adapter(args.checkpoint)
    with np.load(args.pairs, allow_pickle=False) as pairs:
        mask = pairs["participants"].astype(str) == metadata["holdout_participant"]
        windows = pairs["gaze"][mask]
        starts = pairs["start_seconds"][mask]
        if not len(windows):
            raise ValueError("No replay windows for the held-out participant.")
        for window, source_time in zip(windows[:args.limit], starts[:args.limit]):
            emit(adapter, metadata, window, "ZuCo 2.0 replay", source_time, "screen")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("smoke", help="Check gesture-to-encoder wiring with synthetic data.")
    fit_parser = sub.add_parser("fit", help="Train only the gaze tokenizer with synchronized recordings.")
    fit_parser.add_argument("pairs", type=Path)
    fit_parser.add_argument("checkpoint", type=Path)
    fit_parser.add_argument("--holdout", required=True)
    fit_parser.add_argument("--epochs", type=int, default=16)
    live_parser = sub.add_parser("live", help="Encode normalized eye data from an existing Neon OSC bridge.")
    live_parser.add_argument("checkpoint", type=Path)
    live_parser.add_argument("--port", type=int, default=9032)
    live_parser.add_argument("--timeout", type=float, default=10)
    live_parser.add_argument("--surface", action="store_true", help="Use mapped screen gaze when available.")
    live_parser.add_argument("--limit", type=int, default=0, help="Number of windows; zero means continuous.")
    replay_parser = sub.add_parser("replay", help="Encode real gaze windows of the held-out participant.")
    replay_parser.add_argument("checkpoint", type=Path)
    replay_parser.add_argument("pairs", type=Path)
    replay_parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    torch.set_num_threads(4)
    torch.manual_seed(0)
    if args.command == "smoke":
        smoke()
    elif args.command == "fit":
        if args.epochs < 1:
            parser.error("--epochs must be positive")
        fit(args)
    elif args.command == "live":
        if args.limit < 0:
            parser.error("--limit must be non-negative")
        try:
            live(args)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"{exc}\n")
    else:
        if args.limit < 1:
            parser.error("--limit must be positive")
        replay(args)


if __name__ == "__main__":
    main()
