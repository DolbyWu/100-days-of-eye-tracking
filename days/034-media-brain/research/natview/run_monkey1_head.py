"""Run the unmodified TRIBE v2 checkpoint on cached real V-JEPA 2 features."""
import argparse
import json
from pathlib import Path
import time

from huggingface_hub import snapshot_download
import numpy as np
import pandas as pd
import torch
from neuralset.base import TimedArray, _UNSET_START
from neuralset.events.utils import standardize_events
from neuralset.extractors.video import HuggingFaceVideo
from tribev2.demo_utils import TribeModel

from extract_monkey1_features import CLIP_SHA256, VJEPA_ID, VJEPA_REVISION, digest

TRIBE_ID = 'facebook/tribev2'
TRIBE_REVISION = 'f894e783020944dcd96e5568550afe2aa9743f9f'
SOURCE_MD5 = 'efeab24caba9a245fe9ab58ace71e801'



def run(args):
    started = time.monotonic()
    torch.set_num_threads(5)
    source = args.original.resolve()
    clip = args.clip.resolve()
    if digest(source, 'md5') != SOURCE_MD5 or digest(clip) != CLIP_SHA256:
        raise ValueError('Original or first-150-second NATVIEW video checksum failed.')
    with np.load(args.features, allow_pickle=False) as archive:
        source_seconds = archive['time_seconds']
        features = archive['features']
        if archive['source_clip_sha256'].item() != CLIP_SHA256 or archive['feature_checkpoint_revision'].item() != VJEPA_REVISION:
            raise ValueError('Feature archive identity or model revision differs from the pilot input.')
    if features.shape != (len(source_seconds), 20, 1408) or not np.isfinite(features).all():
        raise ValueError('Invalid V-JEPA feature dimensions.')
    duration = 150
    if not np.array_equal(source_seconds, np.arange(2.0, duration + 1.0, 2.0)):
        raise ValueError(f'Expected every 2 s up to {duration}s, got {source_seconds}.')
    endpoints = np.arange(0.5, duration + 0.25, 0.5)
    upper = np.minimum(np.searchsorted(source_seconds, endpoints, side='right'), len(source_seconds) - 1)
    lower = np.maximum(upper - 1, 0)
    fraction = np.clip((endpoints - source_seconds[lower]) / 2, 0, 1).astype(np.float32)
    dense = features[lower] + (features[upper] - features[lower]) * fraction[:, None, None]
    dense = np.ascontiguousarray(dense.transpose(1, 2, 0))
    snapshot = snapshot_download(TRIBE_ID, revision=TRIBE_REVISION, cache_dir=args.hub_cache,
                                 allow_patterns=('config.yaml', 'best.ckpt'))
    model = TribeModel.from_pretrained(
        snapshot, device='cpu', cache_folder=args.work_cache,
        config_update={
            'data.features_to_use': ['video'],
            'data.video_feature.image.device': 'cpu',
            'data.num_workers': 0,
            'data.batch_size': 1,
        },
    )
    if (
        model.data.video_feature.image.model_name != VJEPA_ID
        or model.data.video_feature.image.cache_n_layers != features.shape[1]
        or model.data.video_feature.image.token_aggregation != 'mean'
        or model.data.video_feature.frequency != 2
        or model.data.TR != 1.0
    ):
        raise ValueError('Checkpoint preprocessing differs from the cached feature contract.')

    def use_cached_features(self, events):
        for event in events:
            if (
                Path(event.filepath).resolve() != clip
                or abs(event.offset) > 1e-6
                or abs(event.duration - duration) > 1e-6
            ):
                raise ValueError(f'Mismatched video event for cached features: {event!r}')
            yield TimedArray(data=dense, frequency=2.0, start=_UNSET_START, duration=event.duration)

    # Use native layer grouping, segment construction, and checkpoint prediction.
    HuggingFaceVideo._get_data = use_cached_features
    events = standardize_events(pd.DataFrame([{
        'type': 'Video', 'filepath': str(clip), 'start': 0.0,
        'duration': float(duration), 'frequency': 30000 / 1001,
        'timeline': 'monkey1', 'subject': 'average',
    }]))
    model.remove_empty_segments = False
    predictions, segments = model.predict(events)
    all_seconds = np.array([segment.start for segment in segments], dtype=np.float64)
    keep = (all_seconds >= 0) & (all_seconds < duration)
    time_seconds = all_seconds[keep]
    predictions = predictions[keep].astype(np.float32)
    if (
        not np.array_equal(time_seconds, np.arange(duration))
        or predictions.shape != (duration, 20484)
        or not np.isfinite(predictions).all()
        or np.allclose(predictions[3:], predictions[:-3])
    ):
        raise ValueError(f'Unexpected native outputs: {predictions.shape}, {time_seconds}.')
    offset = float(model.data.neuro.offset)
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output, predictions=predictions, time_seconds=time_seconds,
        bold_target_seconds=time_seconds + offset,
        measured_video_embedding_end_seconds=source_seconds,
    )
    metadata = {
        'dataset': 'NKI NATVIEW nm000254',
        'task': 'monkey1',
        'source_url': 'https://zenodo.org/records/4623809/files/Movie1.avi?download=1',
        'source_license': 'CC BY 4.0',
        'original_media_md5': SOURCE_MD5,
        'stimulus_sha256': CLIP_SHA256,
        'stimulus_excerpt_seconds': [0, duration],
        'lossless_input_frame_size': [720, 480],
        'lossless_input_frame_rate': '30000/1001',
        'model': TRIBE_ID,
        'model_hub_revision': TRIBE_REVISION,
        'video_features': VJEPA_ID,
        'video_hub_revision': VJEPA_REVISION,
        'configuration': 'Official frozen TRIBE v2 checkpoint, video branch only. The NATVIEW Monkey1 AVI contains no audio track.',
        'frame_count': 16,
        'encoder_window_seconds': 4.0,
        'encoder_warmup': 'First clip repeats frame zero before movie onset.',
        'actual_video_embedding_rate_hz': 0.5,
        'brain_input_video_feature_rate_hz': 2.0,
        'brain_device': 'CPU float32',
        'brain_context_seconds': 100,
        'brain_attention_is_causal': False,
        'streaming_status': 'Offline track with feature interpolation and noncausal attention.',
        'video_device': 'MPS autocast float16',
        'deviation_from_release': 'Reduction from 64 to 16 frames per trailing 4 s window, actual embeddings each 2 s rather than each 0.5 s; linear dense interpolation at feature level, nearest edge. Unused V-JEPA predictor head skipped. Brain checkpoint and stock layer grouping untouched.',
        'timestamp_reference': 'Original Movie1.avi playback time, first frame at t=0. Official stimulus event start assigned to playback t=0.',
        'bold_target_offset_seconds': offset,
        'fsaverage5_vertex_order': '10242 left then 10242 right',
        'shape': list(predictions.shape),
        'native_predictions_sha256': digest(output),
        'adjacent_change_rms': float(np.sqrt(np.mean(np.diff(predictions, axis=0) ** 2))),
        'elapsed_head_seconds': time.monotonic() - started,
    }
    output.with_suffix('.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps(metadata, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path, help='Original Movie1.avi from the authors')
    parser.add_argument('clip', type=Path, help='Exact first-150-second clip')
    parser.add_argument('features', type=Path, help='Output from extract_monkey1_features.py')
    parser.add_argument('output', type=Path, help='Numeric TRIBE prediction NPZ')
    parser.add_argument('--hub-cache', type=Path)
    parser.add_argument('--work-cache', type=Path, required=True)
    args = parser.parse_args()
    if args.output.suffix != '.npz':
        parser.error('The output path must end in .npz')
    run(args)


if __name__ == '__main__':
    main()
