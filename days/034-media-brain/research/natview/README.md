# NATVIEW Monkey1 TRIBE v2 pilot

The pilot compares actual model predictions on the NATVIEW Monkey1 stimulus with measured BOLD and eye movements from the same viewing task. The source playback began at the start of the authors’ original silent movie. NATVIEW normally stopped the presentation at roughly 300 seconds, while the original asset lasts 339.44 seconds. The first 150 seconds suffice for the planned evaluation. [NATVIEW paper](https://doi.org/10.1038/s41597-023-02458-8) · [Original monkey video release](https://zenodo.org/records/4623809) · [NATVIEW stimulus code](https://github.com/NathanKlineInstitute/NATVIEW_EEGFMRI/blob/a7ac63d526e13817e1031e8a910cc58b46a18ae7/stimulus/natview_stimuli_video.m)

## Real inputs and mapping

- NATVIEW released the scanner events, raw EyeLink signals and 100-parcel Schaefer BOLD arrays. The script pairs actual `R128` events with the BOLD rows, confirms the 2.1-second TR and matches the volume-trigger stream against the eye recording. It uses the first playback marker to estimate clip start. Display normalization uses the eye sidecar's pixel bounds. Gaze bins report coverage and exclude positions, spread and speed below 25% coverage. The observed scanner and eye clocks agreed to within a per-repeat 95th-percentile error of 16.4 ms across the 41 included repeats. [NATVIEW public data release](https://fcon_1000.projects.nitrc.org/indi/retro/nat_view.html)
- TRIBE cortex outputs have 20,484 vertices in fsaverage5 order. The CBIG 100-parcel annotation maps them into 100 named Schaefer cortical parcels, with 78–444 vertices per parcel. The model's surface average and the measured NKI volume average refer to the same named atlas parcels. A cross-check using the downloaded NKI preprocessed 4D file for `sub-01` / repeat 1 reproduced all 100 TSV row identities with the nearest-label-resampled MNI atlas (median Pearson r .9954 across rows). [Projection QA](schaefer-row-order-qa.json) · [CBIG Schaefer atlas](https://github.com/ThomasYeoLab/CBIG/tree/634f676630929a71297852d01dd92a287103e861/stable_projects/brain_parcellation/Schaefer2018_LocalGlobal/Parcellations)
- Keep the inferencer's original numeric `predictions`, `time_seconds`, and `bold_target_seconds` NPZ and its separate provenance. The evaluator checks the original movie MD5, released `facebook/tribev2` identifier, 20,484 numeric vertices, and the model’s +5 second BOLD target clock. Include the checkpoint revision, exact clip URL or checksum, feature extraction settings, model modality, and timestamps in the provenance. [TRIBE v2 model and inference](https://github.com/facebookresearch/tribev2) · [TRIBE time alignment](https://arxiv.org/html/2605.04326#S5.SS8)

## Fit and scoring

Fit on movie time [25.2 s, 75.6 s), then evaluate [94.5 s, 145 s), with a minimum of 12 common samples in each window per repeat. Fit an affine TRIBE calibration per participant and parcel on the fit windows. The eye arms add residual ridge predictions to that same calibrated baseline, with the same fixed penalty and either synchronized gaze or gaze from 16.8 seconds earlier. Raw TRIBE is included as a reference on the same samples. Eye features use x/y position, x/y spread and log speed at response lags of 4.2, 6.3 and 8.4 seconds. A positive affine calibration preserves Pearson correlation within a window, and a zeroed negative training gain is reported as a constant baseline with r=0.

The visual-network mean is the primary endpoint. Pearson correlations are averaged over held-out repeats within each participant and then over participants. Intervals resample participants. The paired test requires improvement against both controls. Secondary parcel tests use Benjamini–Hochberg correction across the 100 parcels. This pilot scores held-out measured BOLD windows within one movie in the recorded cohort. TRIBE used 100-second noncausal attention and offline feature interpolation. The experiment used reduced video-frame sampling.

## Reproduce the scores from the archived predictions

From the Day 34 directory, use Python 3.12 with NumPy, SciPy, pandas and NiBabel. The [prediction archive](monkey1_0-150_tribe_pilot.npz) contains 150 samples of 20,484 signed vertex predictions, stimulus timestamps and BOLD target timestamps. Its [provenance](monkey1_0-150_tribe_pilot.json) binds the archive to the licensed silent stimulus and checkpoint. The first 150 seconds were inferred for this retrospective experiment. The dashboard uses a separate 24-second display excerpt.

```sh
python research/studyforrest/fetch_natview.py /data/natview
python research/studyforrest/prepare_natview.py /data/natview --output /data/natview/monkey1-measured.npz
python research/studyforrest/run_natview_tribe_gaze.py \
  --measured /data/natview/monkey1-measured.npz \
  --prediction research/natview/monkey1_0-150_tribe_pilot.npz \
  --provenance research/natview/monkey1_0-150_tribe_pilot.json \
  --projected-output /data/natview/monkey1-tribe-schaefer.npz \
  --output /data/natview/monkey1-heldout.json
```

The score replay downloads public measured inputs to your data directory. For a local stimulus checksum check, pass `--clip` with the actual 150-second inference excerpt and `--original-stimulus` with the original AVI. The evaluator verifies the archive SHA-256 against its supplied provenance whether or not media files are available. Compare the replay with the [archived report](monkey1-heldout.json).

## Recompute the model predictions

Score replay uses the archived predictions and ordinary scientific Python. Model recomputation additionally uses Apple Silicon MPS for V-JEPA and CPU for TRIBE. The source run used Python 3.12, PyTorch 2.6.0, Transformers 5.27.0, NeuralSet 0.0.2, MoviePy 2.2.1, NumPy 2.2.6, pandas 3.1.2 and Hugging Face Hub 2.7.0. Use a separate environment so the scoring dependencies can remain independent. The two scripts pin both model revisions, validate the exact clip bytes and record the recomputed archive's checksum.

```sh
python -m pip install \
  'tribev2 @ git+https://github.com/facebookresearch/tribev2.git@af58661791a351a448a489042a28f6c37e1c14b7' \
  torch==2.6.0 transformers==5.27.0 neuralset==0.0.2 moviepy==2.2.1 \
  numpy==2.2.6 pandas==3.1.2 huggingface-hub==2.7.0
mkdir -p /data/natview
curl -fL 'https://zenodo.org/records/4623809/files/Movie1.avi?download=1' -o /data/natview/Movie1.avi
ffmpeg -i /data/natview/Movie1.avi -t 150 -map 0:v:0 -c:v copy -an /data/natview/Movie1-first150.avi
python research/natview/extract_monkey1_features.py \
  /data/natview/Movie1-first150.avi /data/natview/monkey1-features.npz
python research/natview/run_monkey1_head.py \
  /data/natview/Movie1.avi /data/natview/Movie1-first150.avi \
  /data/natview/monkey1-features.npz /data/natview/monkey1-recomputed.npz \
  --work-cache /data/natview/tribe-cache
```

FFmpeg 8.1 reproduces the archived clip hash with the command above. Other remuxers can produce different AVI bytes, so reuse the verified reference file for strict replay. Newly computed floating-point results may vary across environments. The reports and dashboards here use the provided archive. [Original stimulus and CC BY 4.0](https://zenodo.org/records/4623809) · [TRIBE v2 model and CC BY-NC 4.0](https://huggingface.co/facebook/tribev2) · [V-JEPA 2 model and Apache 2.0](https://huggingface.co/facebook/vjepa2-vitg-fpc64-256)

## Observed result

The pilot scored 34 matched repeats from 20 people. Across the 17 visual-network parcels, the mean held-out Pearson correlations were .175 for raw TRIBE, .130 for calibrated TRIBE, .130 for calibrated TRIBE plus aligned gaze, and .076 for calibrated TRIBE plus shifted gaze.

Aligned gaze changed the calibrated score by +.00005 (95% participant-bootstrap interval [−.081, +.074]) and exceeded the shifted score by +.053 (interval [−.049, +.150]). The paired test against both controls gave p=.496, and 0 of 100 secondary parcels passed correction. The pilot found no evidence that synchronized gaze improved prediction beyond the shared calibrated baseline.

The run used genuine frozen TRIBE v2 video-only inference on the checksum-verified clip. V-JEPA used 16 video frames per four-second window, with embeddings measured every two seconds and interpolated for TRIBE. This lowered the compute cost relative to the full release configuration. The evaluator verified the original AVI, excerpt and raw predictions against their published or recorded checksums.
