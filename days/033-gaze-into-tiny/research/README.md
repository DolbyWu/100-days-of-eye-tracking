# Which Neon signals can be used with Meta Tiny?

Day 033 has three distinct data paths. The published TouchDesigner demo transforms Neon gaze through an experimental adapter into frozen Tiny features. Meta's official encoder processes neural recordings. A separate supervised prediction can learn to estimate those native features from synchronized eye measurements, with performance measured against real recordings.

~~~text
Current demo: Neon gaze x/y/valid → trained gaze tokenizer → frozen Tiny → 4 × 192 features
Native EEG:   measured EEG and electrode positions → official EEG processor → frozen Tiny
Research:     eye features from time t → fit against native EEG features from time t
~~~

Tiny officially accepts **EEG, MEG, iEEG, fMRI, and fNIRS**. Structural MRI can provide an anatomical template for display, while the fMRI mode consumes functional time series in the official format. A–C in Day 033 are three fixed RMS summaries of hidden features. Their point-cloud positions are designed for illustration. Source localization would require an appropriate forward/inverse model, sensor positions, and validation against neural recordings. [Meta Universal Brain](https://github.com/facebookresearch/universal-brain#embed-brain-recordings)

## Neon signal-by-signal check

Neon's coordinate frames, units, sampling, and availability depend on the stream and the Companion configuration. The native export and Pupil Cloud format also differ. [Data streams](https://docs.pupil-labs.com/neon/data-collection/data-streams/) · [Export schema](https://docs.pupil-labs.com/neon/data-collection/data-format/) · [Binocular and monocular modes](https://docs.pupil-labs.com/neon/data-collection/gaze-mode/)

| Neon input | What was checked | Possible use in this project |
| --- | --- | --- |
| Binocular gaze x/y, timestamps, worn/valid flag | Passed the current bridge and adapter with controlled and public Neon inputs. Stale or unworn gaze clears validity. ZuCo x/y alone improved same-window EEG-feature error 0.14%, or 0.79% with validity. | Keep the measured scanpath and validity visible. The current 50 × 3 array is the only gaze tensor the published checkpoint consumes. |
| Screen-space gaze, azimuth/elevation, surface or AOI coordinates | Scene and mapped screen coordinates passed bridge fixtures. Public Neon exports included azimuth/elevation. ZuCo training used screen-relative x/y. | Map live gaze onto the display for comparable screen tasks. Use angles or tracked surfaces for moving-view analyses. AOI dwell requires reliable alignment to the surface. |
| Monocular left and right gaze | Current bridge retained the primary x/y in a mixed fixture and rejected single-eye fields without primary x/y. There was no paired test of Neon monocular estimates. | Compare primary and per-eye gaze, measure disagreement, and test one-eye dropout separately. |
| Speed, direction, dispersion, dwell | Derived from measured ZuCo gaze. Speed improved error 1.66%. Direction and the dwell proxy underperformed on their own. | Add window-based features to a newly trained readout, keeping speed units and coordinates consistent across devices. |
| Fixations, saccades, blinks | Verified OSC counters with fixtures and tested timestamped EyeLink events from ZuCo. In isolation the effects were small or inconsistent. The best combination included motion, events, and pupil. | Use event onsets and occupancy on the same clock as the EEG. The dashboard counters alone discard timing and duration. Compare fits with blink/eye-movement artifact controls. |
| Left/right pupil size in mm | Both diameters pass the bridge and display separately. Invalid samples clear the display values. ZuCo had one eye's pupil **area in arbitrary units**. Short-term pupil dynamics improved error 1.84%; raw area level improved 0.05%. | Keep separate measured left/right traces. Test recent-baseline change, slopes, and left/right differences. Model luminance, blinks, and tracking quality. |
| Eyelid aperture, upper/lower angles | Aperture passed the bridge fixture. Both angles and aperture were present in both public Neon clips. No synchronized EEG analysis of Neon eyelid angles/aperture was possible with the paired data used here. | Use for blink detection, quality control, or as a separate candidate predictor. |
| 3D eyeball centers and optical axes | Both fields were aligned in public Neon clips. Adding them as predictors worsened error in both held-out time blocks of the Core + EEG recording. | Estimate binocular geometry and direction in the camera frame, and use it to distinguish eye movement from head movement. |
| IMU acceleration, gyroscope, orientation quaternion; exported Euler angles | Acceleration and orientation passed OSC fixtures. Real Neon IMU observations joined to gaze by time. Paired Neon IMU/EEG fitting remains untested. | Use for movement control, eye/head separation, and artifact checks. Transform sensor and camera coordinates before combining. |
| Two infrared eye cameras | Decoded both infrared views from a public Neon file. The demo displays eye video through its separate media path. | Show eye position and closures, or extract tracking quality and occlusion cues. |
| First-person scene video, frame timestamps, camera intrinsics | Decoded 217 frames and extracted a brightness patch around aligned gaze for 156 frames. Tiny's public encoder rejected a scene input. | Align a frame with measured gaze, estimate local luminance, detect the looked-at object, or attach a stimulus label. Test the incremental predictive value against synchronized neural data. |
| Stereo audio | Decoded the public scene clip’s audio and extracted eight one-second RMS values. Tiny has no public audio input. | Add stimulus timing or acoustic features as context. TRIBE v2 is a separate stimulus-response route for video, audio or text. |
| Experiment markers, camera calibration and recording metadata | Parsed public recording markers and scene intrinsics. Markers are separate from the gaze tensor. | Align streams and trial windows, calibrate geometry, and separate train/test by session, person or stimulus. |

[Bridge and adapter reproducer](check_neon_bridge.py) · [Bridge check output](bridge_results.json)

## Measured-data checks

### PyNeon · replay two actual Neon recordings

Both clips had 200 Hz gaze and exact gaze/eye-state timestamp matches for all 1,711 rows, including bilateral pupil diameters, eyelid data and 3D eye state. Gaze-to-nearest-IMU offsets had 95th percentiles of 4.73 and 6.81 ms. Frame timings extended outside the gaze interval, so scene features were computed only where gaze and frame times overlapped. A native eye recording decoded as a 384 × 192 frame with both views, and a 1600 × 1200 scene clip had a decodable mono audio track. [PyNeon sample and schema](https://ncc-brain.github.io/PyNeon/tutorials/read_recording_cloud.html)

We replayed the two Neon clips through Day 033's bridge, resampled the measured x/y and validity to 50 Hz, and ran six one-second windows through the shipped adapter. The output was finite with shape `6 × 4 × 192`. Both pupils reached the bridge on all 1,711 gaze rows. Those clips contain eye-tracking data and media only, so this verifies ingestion and rendering inputs. [Reproducer](check_public_neon.py) · [Aggregate result](public_neon_results.json)

### ZuCo 2.0 · which eye features predict same-window EEG features?

We aligned 447 usable one-second windows from seven public screen-reading runs and three participants. The target was 768 values from four Tiny register tokens computed on measured EEG. Each test fold withheld one participant, with standardization and Ridge regularization selection confined to the training data. Skill is `1 − model test error / training-mean baseline test error`, averaged equally across the three people. [Dataset, CC BY 4.0](https://doi.org/10.82901/nemar.nm000279) · [All 23 feature groups and three outputs](zuco_signal_results.json)

| Input group | Relative test error reduction | People improved |
| --- | ---: | ---: |
| Eye motion, annotated events, and pupil | +2.55% | 3 / 3 |
| All tested eye features | +2.54% | 3 / 3 |
| Gaze position, motion, and events | +2.03% | 3 / 3 |
| Pupil dynamics | +1.84% | 3 / 3 |
| Gaze speed | +1.66% | 2 / 3 |
| Pupil level relative to recent history | +1.07% | 2 / 3 |
| x/y and validity | +0.79% | 3 / 3 |
| x/y | +0.14% | 2 / 3 |
| Absolute pupil area | +0.05% | 2 / 3 |

These small exploratory differences can reflect shared stimuli or eye-related EEG artifacts. They do not establish transfer to Neon or validate the shipped gaze tokenizer, which lost to its held-out mean baseline. The released 200 ms gaze-shift score is a separate behavior target and has not shown better probability calibration than a constant predictor. [Shipped adapter evaluation](../results/gaze_adapter.json) · [Gaze-shift evaluation](../results/gaze_forecast.json)

### OpenNeuro ds007262 · synchronized Pupil Core and real EEG

The public XDF has 690.99 seconds of overlapping eye and EEG recordings. We corrected the LSL clocks and sorted the irregular gaze timestamps. The official Tiny EEG processor accepted eight one-second windows with 19 channels and template 10–20 positions. It returned finite arrays of shape `8 × 38 × 192` for sensor/time tokens and `8 × 4 × 192` for registers. Those windows contained 1,887 in-bounds gaze observations at confidence ≥0.6, and each contained valid samples for both pupil diameters. This check verified synchronization and native EEG processing on a **Pupil Core** recording. [OpenNeuro dataset](https://openneuro.org/datasets/ds007262) · [Dataset on GitHub](https://github.com/OpenNeuroDatasets/ds007262) · [Reproducer](check_pupil_core_eeg.py) · [Result](pupil_core_eeg_results.json)

The same recording also provided a separate one-person test with **331 common nonoverlapping seconds** and two forward time blocks. Relative to the training mean, pooled error was 1.001 for 2D gaze, 0.991 with bilateral pupil diameter, change, and asymmetry, 1.038 with the 3D gaze rays and origins, and 1.045 with all three groups. Pupils helped in one temporal block. The 3D geometry features increased error in both. This tests Core measurements within one session. [Field comparison code](compare_core_eye_fields.py) · [Aggregate result](pupil_core_eye_fields_results.json)

### Tiny native inputs · pinned release on CPU

| Official input | Test data | Input and output token shape |
| --- | --- | --- |
| EEG | Real MNE sample EEG | `1 × 60 × 200` → `1 × 120 × 192` |
| MEG | Real MNE sample MEG | `1 × 306 × 200` → `1 × 612 × 192` |
| iEEG | Synthetic one-second tensor with template anatomy | `1 × 12 × 4000` → `1 × 192 × 192` |
| fNIRS | Synthetic one-second tensor with template anatomy | `1 × 8 × 80` → `1 × 32 × 192` |
| fMRI | Synthetic surface time series | `1 × 91282 × 16` → `1 × 3256 × 192` |

All five synthetic forwards and both real sample forwards produced finite output. These checks cover wiring and shapes. The installed encoder rejected the device names `gaze`, `pupil`, `imu`, `scene`, `stimulus`, and `dino`. Meta's training code can use DINOv2 features as visual-stimulus supervision. The released Tiny inference API encodes the five neural data types. [Checkpoint loader](https://github.com/facebookresearch/universal-brain/blob/main/universal_brain/checkpoints.py) · [Training code](https://github.com/facebookresearch/universal-brain/blob/main/universal_brain/launch.py) · [MNE sample](https://mne.tools/stable/overview/datasets_index.html#sample) · [Reproducer](smoke_tiny_modalities.py) · [Result](tiny_native_smoke.json)

## GitHub projects and open routes

| Code | What it contributes |
| --- | --- |
| [pupil-labs/pl-realtime-api](https://github.com/pupil-labs/pl-realtime-api) and [pupil-labs/pl-neon-recording](https://github.com/pupil-labs/pl-neon-recording) | Live streams and offline native recording access. |
| [pupil-labs/real-time-screen-gaze](https://github.com/pupil-labs/real-time-screen-gaze) | Maps gaze onto a tracked display, the closest geometry to the screen-based ZuCo test. |
| [pupil-labs/neon-eeg-sync](https://github.com/pupil-labs/neon-eeg-sync), [LabRecorder](https://github.com/labstreaminglayer/App-LabRecorder) and [MNE-LSL](https://github.com/mne-tools/mne-lsl) | Synchronizes Neon and external EEG with LSL. Use [Neon’s native LSL outlet](https://docs.pupil-labs.com/neon/data-collection/lab-streaming-layer/) where supported. Record the same hardware clocked events in both streams and check the residual offset. |
| [YYao-42/Eccentricity_Confound](https://github.com/YYao-42/Eccentricity_Confound) | Published **Neon + 64-channel EEG + 4-channel EOG** in a fixed-gaze natural-video task. Its distributed eye data include mapped gaze and saccade/blink flags. The data API returned HTTP 429 from this environment, so no Tiny inference on these files was completed. [Dataset and protocol](https://doi.org/10.48804/5PBGIY) |
| [ncc-brain/PyNeon](https://github.com/ncc-brain/PyNeon) and [facebookresearch/sam2](https://github.com/facebookresearch/sam2) | Recorded Neon analysis and a gaze point as a prompt for object segmentation in a scene. This could provide a stimulus descriptor for a future paired experiment. |
| [facebookresearch/tribev2](https://github.com/facebookresearch/tribev2) | A separate model for population-level fMRI response to a stimulus. The public model supports video, audio and text. The full local forward pass was not attempted because the available Mac environment lacks the release default CUDA extractor path and the required feature checkpoints. |

The closest test of **whether Neon improves a brain-feature estimate** is a synchronized Neon + EEG recording. Use official Tiny on real EEG as the reference, then compare gaze-only, gaze plus pupil/motion/events, and gaze plus scene context on entire held-out recordings. Include gaze/EEG time shifts, EOG or ocular-artifact controls, and scene luminance controls. That would test which eye measurements add information beyond a task or mean baseline.

## Reproduce

Run from Day 033 with the Python environment in the [project README](../README.md).

~~~sh
.venv/bin/python research/check_neon_bridge.py --encoder
~~~

For the Neon test, download `simple.zip` from [PyNeon's OSF sample](https://osf.io/download/gv46n/). Enable `--media` with FFmpeg and FFprobe installed to check actual eye/scene video, gaze-local pixel brightness and audio.

~~~sh
.venv/bin/python research/check_public_neon.py /path/to/simple.zip /tmp/public_neon_results.json --encoder --media
~~~

For ZuCo, download the BrainVision and BIDS eye-tracking files from NEMAR for the runs listed under `sources` in [the result JSON](zuco_signal_results.json), keeping the `nm000279-v1.0.0/` folder and original layout. Include BIDS event tables and the participant electrode/coordinate tables.

~~~sh
.venv/bin/python prepare_gaze_pairs.py /path/to/data/nm000279-v1.0.0 /path/to/data/paired_registers.npz
.venv/bin/python research/audit_zuco_signals.py /path/to/data /tmp/zuco_signal_results.json
~~~

For the Core recording, add `pyxdf` to the environment and download `sourcedata/xdf/001_arithmetic.xdf` from [OpenNeuro](https://openneuro.org/datasets/ds007262).

~~~sh
.venv/bin/python research/check_pupil_core_eeg.py /path/to/001_arithmetic.xdf /tmp/pupil_core_eeg_results.json
.venv/bin/python research/compare_core_eye_fields.py /path/to/001_arithmetic.xdf /tmp/pupil_core_eye_fields_results.json
~~~

For the native smoke checks, populate the pinned Tiny cache by running the bridge check with `--encoder` once. Supply the [MNE fsaverage subject](https://mne.tools/stable/generated/mne.datasets.fetch_fsaverage.html) and public MNE FIF. The fMRI check fetches atlas metadata from Meta if necessary.

~~~sh
.venv/bin/python research/smoke_tiny_modalities.py \
  --fsaverage /path/to/fsaverage --mne-fif /path/to/sample_audvis_raw.fif
~~~

The scripts use the model downloaded from Meta's release. The GitHub directory includes aggregate results and scripts. Raw synchronized signals and media live at the linked dataset sources.
