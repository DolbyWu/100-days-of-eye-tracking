"""Verify a StudyForrest paired export against all original parcel CSV files."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('data_dir', type=Path, help='Directory passed to prepare_aligned.py')
args = parser.parse_args()
root = args.data_dir.expanduser().resolve()
meta = json.loads((root / 'aligned.json').read_text())
checks = meta['pairs']
with np.load(root/'aligned.npz',allow_pickle=False) as original:
    data = dict(original)
assert len(checks) == 120 and np.count_nonzero(data['lengths']) == 120
min_agreement = min(c['matched_frame_count'] / max(c['event_frame_count'], c['eye_frame_count']) for c in checks)
assert min_agreement > 0.9999
unmatched = [dict(subject=c['subject'],run=c['run'],gaze=c['eye_frame_count'],event=c['event_frame_count'],matched=c['matched_frame_count']) for c in checks if c['matched_frame_count'] != max(c['event_frame_count'],c['eye_frame_count'])]
assert np.allclose(data['gaze'][...,1],data['gaze'][...,9]/546,equal_nan=True)
assert np.allclose(data['gaze'][...,0],data['gaze'][...,8]/1280,equal_nan=True)
assert (np.nanmin(data['gaze'][...,7]),np.nanmax(data['gaze'][...,7])) == (0.,1.)
assert np.array_equal(np.isfinite(data['gaze'][...,0]),data['gaze'][...,7] >= .25)
unaligned_tr = {}
for clock in ('movie_seconds','reported_video_seconds'):
    outside_events = np.argwhere(np.isfinite(data['scanner_seconds']) & ~np.isfinite(data[clock]))
    assert all(r==7 and t==337 for _,r,t in outside_events)
    unaligned_tr[clock] = [[str(data['subjects'][s]), int(data['runs'][r]), int(t)] for s,r,t in outside_events]
for i, subject in enumerate(data['subjects']):
    for j, run in enumerate(data['runs']):
        original = pd.read_csv(root/'fmri'/subject/'shen_fconn'/f'{subject}_task-avmovie_run-{run}_bold.csv',dtype=np.float32)
        rows = data['lengths'][i,j]
        actual = data['bold'][i,j]
        mapped = np.searchsorted(data['parcel_ids'],original.columns.astype(int))
        assert np.array_equal(actual[:rows, mapped],original.to_numpy())
        assert np.isnan(actual[rows:]).all()
        assert np.isnan(actual[:,np.setdiff1d(np.arange(actual.shape[1]),mapped)]).all()
        assert np.array_equal(data['scanner_seconds'][i,j,:rows],2.*np.arange(rows))
summary = dict(matched_subjects=len(data['subjects']), matched_runs=len(checks), tr_length=data['lengths'][0].tolist(), min_frame_index_agreement=min_agreement, frame_index_unmatched_pairs=unmatched, absent_video_midpoints=unaligned_tr, min_run_clock_delta_s=min(c['clock_delta_s_at_last_eye_anchor'] for c in checks), max_run_clock_delta_s=max(c['clock_delta_s_at_last_eye_anchor'] for c in checks), mean_gaze_valid_fraction=float(np.nanmean(data['gaze'][...,7])), gazes_under_25_percent_valid=sum(c['trs_under_25_percent_valid_gaze'] for c in checks), runs_with_mean_gaze_coverage_at_least_75_percent=sum(c['mean_gaze_valid_fraction'] >= .75 for c in checks), coverage_by_subject={str(s):float(np.nanmean(data['gaze'][i,:,:,7])) for i,s in enumerate(data['subjects'])})
meta['validation'] = summary
(root/'aligned.json').write_text(json.dumps(meta, indent=2) + '\n')
print('Verified gaze scaling, threshold, clocks, all CSV BOLD data, masks and run counts')
