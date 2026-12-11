"""Extract the reduced-sampling V-JEPA 2 features for this NATVIEW pilot."""

import argparse
from functools import partial
import hashlib
from pathlib import Path

from huggingface_hub import snapshot_download
from moviepy import VideoFileClip
from neuralset.extractors.video import _HFVideoModel
import numpy as np
import torch

VJEPA_ID = 'facebook/vjepa2-vitg-fpc64-256'
VJEPA_REVISION = '875c192b7b704b87d1e1d99345769632dd5f739a'
CLIP_SHA256 = 'c000e2cefd9131035ffd1d69c0ad3bbf94ddb4aead5f5d924bf74c7ecd704cfd'


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clip', type=Path, help='Checksum-verified first 150 seconds of Movie1.avi')
    parser.add_argument('output', type=Path, help='Sparse video feature NPZ')
    parser.add_argument('--hub-cache', type=Path)
    args = parser.parse_args()
    if args.output.suffix != '.npz':
        parser.error('The output path must end in .npz')
    if digest(args.clip) != CLIP_SHA256:
        parser.error('Clip SHA-256 differs from the documented inference input')
    if not torch.backends.mps.is_available():
        parser.error('The archived feature settings require an Apple Silicon MPS device')

    torch.set_num_threads(3)
    snapshot = snapshot_download(VJEPA_ID, revision=VJEPA_REVISION, cache_dir=args.hub_cache,
                                 allow_patterns=('config.json', 'model.safetensors', 'video_preprocessor_config.json'))
    model = _HFVideoModel(snapshot, num_frames=16)
    model.model.forward = partial(model.model.forward, skip_predictor=True)
    model.model.to('mps')
    seconds = np.arange(2.0, 151.0, 2.0)
    features = []
    with VideoFileClip(str(args.clip), audio=False) as clip:
        last_source_time = (4496 - 1) * (1001 / 30000)
        for end in seconds:
            frame_times = np.clip(end - np.arange(15, -1, -1) / 4.0, 0, last_source_time)
            frames = np.stack([clip.get_frame(float(t)) for t in frame_times])
            with torch.autocast('mps', dtype=torch.float16):
                layers = model.predict_hidden_states(frames)[0]
                chosen = np.rint(np.linspace(0, len(layers) - 1, 20)).astype(int).tolist()
                pooled = layers[chosen].mean(1).float().cpu().numpy()
            if pooled.shape != (20, 1408) or not np.isfinite(pooled).all():
                raise ValueError(f'Unexpected video feature output at {end:g} s')
            features.append(pooled)
            if len(features) % 5 == 0:
                print(f'{len(features)}/{len(seconds)} feature windows', flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.output, features=np.stack(features), time_seconds=seconds,
                        source_clip_sha256=CLIP_SHA256, feature_checkpoint_revision=VJEPA_REVISION)


if __name__ == '__main__':
    main()
