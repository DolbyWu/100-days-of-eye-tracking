# Day 034 · Media & Brain

A single TouchDesigner dashboard plays video or music, shows the live Pupil Labs Neon eye camera, and aligns gaze and pupil measurements to the playback timeline. The brain panel shows Meta TRIBE v2 predictions for the media. Two evidence cards show how eye measurements affected prediction accuracy in public fMRI datasets.

![Day 034 video dashboard with the NATVIEW stimulus, a TRIBE v2 cortex map and the research comparison](touchdesigner/preview.png)

## Run on a Mac

Clone the challenge repository so the project and its `touchdesigner/assets` folder stay together. Open [Day34-Media-Brain.toe](touchdesigner/Day34-Media-Brain.toe) in TouchDesigner 2025.33230 or later. Both included stimuli and their prediction tracks play offline.

| Control | Action |
| --- | --- |
| **V** / **A** | Switch between Video and Music. |
| **Space** / **U** | Play or pause, or toggle sound. |
| **Click timeline** / **←** / **→** | Seek directly or step two seconds. |
| **Click an evidence row or panel** | Inspect its measurements or benchmark details in place. |
| **Click the cortex** | Read the Desikan–Killiany label at that position. |

The recording build renders text natively at **2560 × 1440**. Use [Day34-Media-Brain-720p.toe](touchdesigner/Day34-Media-Brain-720p.toe) with the Non-Commercial license, which caps TOP dimensions at 1280 pixels. [TouchDesigner licensing](https://docs.derivative.ca/Licensing)

## Connect Neon

Day 34 receives timestamped Neon OSC on UDP **9034**. If your Day 33 relay already mirrors to 9034, keep using it. Enable **Compute Eye State** on Neon Companion for the left and right pupil diameters. From the Day 034 directory, install the camera and calibration dependencies into the project's local environment.

```sh
cd touchdesigner
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-live.txt
```

For a fresh setup, start the challenge's Neon bridge and the timestamp relay in separate terminals from `touchdesigner/`. The bridge and both camera readers need access to the Neon Companion on the same network. Set `DAY34_NEON_HOST` before opening TouchDesigner if discovery needs the Companion hostname or IP.

```sh
.venv/bin/python ../../033-gaze-into-tiny/neon_bridge.py --port 9035 live
.venv/bin/python relay_neon.py
```

In Video mode, aim the Neon scene camera so at least three screen-corner AprilTags are visible. The calibration maps gaze into the displayed video rectangle, including the letterboxing. Live readouts show the decoded frame, calibrated gaze position, gaze speed, fixation duration and pupil diameter. The cut card summarizes changes using samples at 500–50 ms before a cut, 150–650 ms afterward for gaze, and 450–1,500 ms afterward for pupil diameter. In Music mode, the dashboard aligns the eye measurements to the audio playhead and shows the audio spectrum.

Eye-camera frames stay live while the player is paused. Time alignment uses bridge receipt times on the Mac and decoded media time. Camera, network and display delays contribute uncertainty. The dashboard keeps a short rolling history in memory.

## What the brain and evidence panels show

- **Video** plays a 24-second excerpt from NATVIEW's Monkey1 stimulus. The right panel replays aligned cortical predictions from a 150-second pilot with frozen TRIBE v2 weights and reduced video sampling. The pilot uses offline, noncausal model context. [Video source and playback mapping](touchdesigner/assets/natview-monkey1.source.json) · [NATVIEW pilot](research/natview/)
- **Music** plays an original 12-second electronic track. Its cortical prediction uses the same frozen TRIBE v2 checkpoint with audio-only Wav2Vec-BERT features. The prediction track follows the input stimulus clock; the model's BOLD target is five seconds later. [Audio inference receipt](touchdesigner/assets/music-study.source.json)
- **Live Neon** measures your eyes and aligns the samples to media. In this dashboard the live eye stream feeds the gaze and cut analysis. The brain map estimates group-average fMRI responses to the stimulus from the precomputed tracks.
- **NATVIEW** compares the frozen-model baseline with aligned and time-shifted gaze/pupil corrections against held-out measured fMRI from 20 participants. Mean visual-parcel correlation changed from **0.12988** to **0.12993** with aligned gaze, with no evidence of an improvement in this pilot. [Held-out metrics](research/natview/monkey1-heldout.json)
- **StudyForrest** compares a separate ridge-regression video model with aligned and shifted gaze on synchronized eye tracking and fMRI. [StudyForrest methods and results](research/studyforrest/)

![Day 034 music dashboard with the original track and stimulus-aligned cortical predictions](touchdesigner/music-preview.png)

## Import predictions and rebuild

Select audio or video files in `/project1/day34_av/av_media`. To add a cortical track, save a numeric NPZ with `predictions` in `T × 20484` fsaverage5 vertex order (10,242 left, then 10,242 right) and `time_seconds` in stimulus playback time. Run the converter from `touchdesigner/` with NumPy. The player checks the SHA-256 of the selected source and shows neutral anatomy until a matching sidecar is available.

```sh
python3 import_tribe.py /path/to/media.mp4 /path/to/predictions.npz
```

`export_audio_tribe.py` exports an audio-only track when run in the upstream TRIBE v2 inference environment. `synthesize_music.py` regenerates the original audio and waveform using NumPy and SciPy. `prepare_recording_font.py` bakes the Arimo glyph atlas with Pillow. The native builder uses the tracked Day 33 project as a seed, embeds the Day 34 callbacks, and checks both media modes in a disposable TouchDesigner process with camera input disabled. Run it from `touchdesigner/` on a Mac with TouchDesigner 2025.33230 installed.

```sh
python3 build_av.py
python3 build_av.py --scale 1
```

To regenerate the public video sidecar after replacing the display encoding, put a time-preserving transcode of the first 24 seconds of `Movie1.avi` at `assets/natview-monkey1.mp4`, then run `python3 prepare_video_sidecar.py`. The script uses the archived prediction samples at stimulus seconds 0–23.

## Credits

- Brian E. Russ and David A. Leopold provided `Movie1.avi` under CC BY 4.0. The bundled excerpt was trimmed, deinterlaced and re-encoded at square-pixel 640 × 480. Russ and Leopold (2015), *NeuroImage* 109, 84–94. [Original movies](https://zenodo.org/records/4623809) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Paper](https://doi.org/10.1016/j.neuroimage.2015.01.012)
- The project uses Meta's research checkpoint and includes its derived predictions. Download model weights separately from the source. [TRIBE v2](https://github.com/facebookresearch/tribev2) · [Checkpoint terms](https://huggingface.co/facebook/tribev2)
- Arimo is distributed with its SIL Open Font License. The screen-corner tags use AprilTag. [Arimo license](licenses/Arimo-OFL.txt) · [AprilTag license](licenses/AprilTag-BSD-2-Clause.txt)
- The pial surfaces and atlas labels use FreeSurfer fsaverage5 and the Desikan–Killiany parcellation. [Mesh and atlas provenance](touchdesigner/assets/tribe-geometry.source.json) · [FreeSurfer license](licenses/FreeSurfer.txt)
