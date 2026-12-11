"""Run Meta's released TRIBE v2 cortex checkpoint on one local audio file."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import soundfile as sf
import torch
from tribev2.demo_utils import TribeModel, get_audio_and_text_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--checkpoint', default='facebook/tribev2')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    audio = args.audio.resolve(strict=True)
    recording = sf.info(audio)
    audio_event = {'type': 'Audio', 'filepath': str(audio), 'start': 0.0,
                   'duration': recording.frames / recording.samplerate,
                   'timeline': 'local-audio', 'subject': 'average'}
    events = get_audio_and_text_events(pd.DataFrame([audio_event]), audio_only=True)
    if events.empty or set(events.type) != {'Audio'}:
        raise ValueError('The audio-only pipeline must produce at least one Audio event.')
    print(events[['type', 'start', 'duration']].to_string(index=False), flush=True)
    if args.prepare_only:
        return
    torch.set_num_threads(4)
    cortex = TribeModel.from_pretrained(
        args.checkpoint, device='cpu', cache_folder=args.output.parent / 'tribe-cache',
        config_update={'data.features_to_use': ['audio'], 'data.audio_feature.device': 'cpu',
                       'data.num_workers': 0, 'data.batch_size': 1},
    )
    cortex.remove_empty_segments = False
    predictions, segments = cortex.predict(events)
    provenance = {
        'source': str(audio), 'duration_seconds': audio_event['duration'],
        'audio_sha256': hashlib.sha256(audio.read_bytes()).hexdigest(),
        'model': args.checkpoint, 'configuration': 'audio only, CPU, speech transcription skipped',
        'signal': 'Average-subject fsaverage5 cortical fMRI prediction (model units)',
        'bold_target_offset_seconds': float(cortex.data.neuro.offset),
        'axis_order': 'time x fsaverage5 vertices, left 10242 then right 10242',
        'timing': ('Playback time is the start of the returned stimulus segment. '
                   'The model was trained on fMRI targets offset by +5 s; a separate target timestamp is retained.'),
    }
    if predictions.ndim != 2 or predictions.shape != (len(segments), 20484) or not np.isfinite(predictions).all():
        raise ValueError(f'Unexpected cortical prediction array {predictions.shape}')
    starts = np.array([segment.start for segment in segments], dtype=float)
    active = (starts >= 0) & (starts < audio_event['duration'])
    starts = starts[active]
    if len(starts) < 2 or not (np.diff(starts) > 0).all():
        raise ValueError('Expected increasing TRIBE playback timestamps within the duration of the audio.')
    provenance['array_shape'] = list(predictions[active].shape)
    provenance['playback_times_seconds'] = starts.tolist()
    np.savez_compressed(args.output, time_seconds=starts,
                        bold_target_seconds=starts + provenance['bold_target_offset_seconds'],
                        predictions=predictions[active].astype(np.float32))
    args.output.with_suffix('.json').write_text(json.dumps(provenance, indent=2) + '\n')


if __name__ == '__main__':
    main()
