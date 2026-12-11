# StudyForrest TRIBE v2 and gaze validation

StudyForrest publishes synchronized scanner eye tracking and parcel BOLD. Its stimulus scripts and time references describe the specific research cut, including the German audio, grey bars, and eight segments. The evaluator needs numerical predictions from the released `facebook/tribev2` checkpoint on those exact segments. The visual-feature experiment uses different inputs and has its own results. [StudyForrest acquisition and data](https://doi.org/10.1038/sdata.2016.92) · [Stimulus recipe and timing references](https://github.com/psychoinformatics-de/studyforrest-data-phase2/tree/01ed46012d5a6bcb384e8a5e6b0be62824cb09a3/code/stimulus/movie) · [TRIBE v2 model and inference](https://github.com/facebookresearch/tribev2)

## Required inputs

1. Produce `aligned.npz` using `fetch_inputs.py` and `prepare_aligned.py`. Keep the public BIDS event root from the download.
2. Establish the identity of all eight movie segments. For reconstructed stimuli, compare decoded frames and cut boundaries against the official 25 fps frame references and verify the German audio and timeline separately. Retain that evidence and each input file SHA-256. The evaluator checks local media hashes when the files are provided and records external verification references. Film identity depends on the acquisition or reconstruction evidence.
3. Run the official average-subject `facebook/tribev2` model on each segment. Keep each actual floating-point output and its raw stimulus timestamps in an NPZ. Use `predictions` or `preds` as `samples × 20,484` in fsaverage5 order, left then right. Use ascending, zero-based clip-local `time_seconds` from the inference segment starts. If present, `bold_target_seconds` must equal `time_seconds + 5`. The study timeline, media files, and the archive should share the same clip-local zero point. [TRIBE v2 methods §5.8](https://arxiv.org/html/2605.04326#S5.SS8)
4. Provide a registered mapping. Use a mapping NPZ containing `vertex_parcel_ids` as 20,484 integer Shen IDs (0 for unmapped), scalar `surface_order=fsaverage5-lh-rh`, and scalar `mapping_provenance`. Alternatively, pair each archive's mapped prediction columns with unique integer `parcel_ids` and declare `space=shen_studyforrest` and `mapping_provenance` in the manifest.

### Build a vertex map

Use `build_tribe_shen_map.py` with the original StudyForrest Shen atlas resampled by nearest-neighbor through a validated registration into the coordinate space of registered pial and white fsaverage5 surfaces. Meta's volume extraction code uses pial and white meshes registered to `MNI152NLin2009cAsym`. The mapper checks topology against the model's display geometry and selects a label whenever at least three of five samples through the cortical ribbon agree. Eval requires at least ten mapped vertices per parcel and averages its vertices. The Shen measurement is a volumetric parcel average, so the comparison is a registered parcel approximation. Apparent correspondence of parcel numbers or coordinates is insufficient. [Meta cortical extraction implementation](https://github.com/facebookresearch/tribev2/blob/af58661791a351a448a489042a28f6c37e1c14b7/tribev2/utils_fmri.py) · [StudyForrest aggregate Shen atlas](https://github.com/psychoinformatics-de/studyforrest-data-aggregate/tree/9f0f805d39506f89aabbb51bee831799b1f37136/atlases/shen)

```sh
python research/studyforrest/build_tribe_shen_map.py \
  --atlas /data/shen_registered_to_surface_space.nii.gz \
  --surfaces /data/registered-fsaverage5 \
  --geometry touchdesigner/assets/tribe-geometry.npz \
  --registration-reference 'Template and recorded transform provenance' \
  --output /data/fsaverage5_shen_map.npz
```

## Run the comparison

Create a JSON manifest with the following fields and all eight run entries. Paths are relative to the manifest or absolute. `stimulus` is optional when the input bytes and their verification evidence are kept separately.

```json
{
  "dataset": "studyforrest_phase2",
  "model": "facebook/tribev2",
  "model_revision": "pinned checkpoint revision",
  "source": "archived inference code and configuration",
  "space": "fsaverage5",
  "timestamp_reference": "clip_local_stimulus_seconds",
  "runs": [
    {
      "run": 1,
      "predictions": "run-01.tribe.raw.npz",
      "predictions_sha256": "lowercase SHA-256 of the predictions archive",
      "stimulus": "fg_av_ger_seg0.mkv",
      "stimulus_sha256": "lowercase SHA-256 of exact stimulus bytes",
      "stimulus_identity": "StudyForrest phase-2 German AV segment 0",
      "verification_reference": "reference for the acquisition source or matching reconstructed frames and audio"
    }
  ]
}
```

From the Day 34 directory:

```sh
python research/studyforrest/run_tribe_gaze.py \
  --aligned /data/aligned.npz \
  --events /data/openneuro \
  --manifest /data/tribe_manifest.json \
  --mapping /data/fsaverage5_shen_map.npz \
  --output /data/tribe_gaze_comparison.json
```

All three arms share a per-participant and parcel affine TRIBE calibration fitted on runs 1–6. Aligned and shifted gaze add the same ridge model to the calibrated residual, with penalties chosen inside runs 1–6. The gaze features use measured position, spread, and speed with 4, 6, and 8 second response lags. Shifted gaze is taken 60 seconds earlier in the same run. The three models score identical rows in runs 7–8. A parcel passes only when the synchronized-gaze model outperforms both controls and the paired test survives correction across parcels. The JSON reports held-out correlations, both contrasts, data coverage and the tracked input hashes. A predictive difference does not establish causation.

The scanner event alignment can be checked using the released data alone. The mapping and statistical code can be exercised using explicitly synthetic fixtures. Without exact model predictions, there is no StudyForrest TRIBE v2 gaze-lift estimate.
