# Day 033 · Gaze into Tiny

A live TouchDesigner dashboard turns Pupil Labs Neon gaze into experimental features from Meta's Universal Brain Model Tiny. The left side shows the Mac camera, Neon eye video and pupil diameters, and the actual one-second gaze window entering the model. The right side shows a rotating 3D head and a 30-second chart of three groups of Tiny features.

Open an empty palm to place five yellow labels on the fingertips. Pinch one with the other hand, stretch the amber tether by one palm length, and release to send it into the head. Use keys **0–5** for Tiny, EEG, MEG, fMRI, fNIRS and iEEG and **O** for a full orbit. The instrument modes are schematic views. All six share the chart from the current gaze input.

![Recorded-gaze preview of the point cloud, formulas and feature chart](media/cover.png)

## Run on a Mac

Clone the repository so the project and its assets stay together. This was developed with TouchDesigner 2025.33230, Python 3.12, and a Neon Companion on the same network.

~~~sh
cd days/033-gaze-into-tiny
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
xcrun swiftc -O touchdesigner/face_hand_track.swift -o touchdesigner/face_hand_track
~~~

Install FFmpeg if you want the Neon eye video. Start the Tiny relay in one terminal, then start the bundled Neon bridge in another. If you already have a bridge sending to localhost UDP 9000, keep using it. Set **Compute Eye State** in Neon Companion for pupil diameters.

~~~sh
.venv/bin/python -u touchdesigner/td_live.py --port 9000 --mirror-port 9033
~~~

~~~sh
.venv/bin/python -u neon_bridge.py --port 9000 live
~~~

Use the bridge's `--device` and the relay's `--device-host` options if they need the Companion's address. The first relay run downloads the pinned Tiny model weights. Open [Day33-Gaze-Into-Tiny.toe](touchdesigner/Day33-Gaze-Into-Tiny.toe) for Perform mode. Press **Escape** to edit and **F1** to return. The panel waits for a valid gaze window after launch or a loss of tracking.

## What the graph measures

The adapter takes a 50 × 3 window of normalized gaze x, y and validity. It sends learned tokens through frozen Tiny and returns a 4 × 192 feature array. A, B and C plot the root mean square over fixed subsets of the flattened array. These unitless features drive an illustrated anatomical template. Pupil diameter in millimeters is measured separately by Neon.

The 200 ms gaze-shift score combines gaze history and Tiny features. It estimates a change in gaze behavior. The held-out ZuCo screen-reading AUC was 0.664 with Tiny and 0.661 with gaze alone. Probability calibration did not beat a constant baseline, and transfer to the Neon scene has not been validated. The experiment that predicted concurrent EEG features from gaze also lost to the held-out mean baseline. [Gaze shift evaluation](results/gaze_forecast.json) · [Gaze adapter evaluation](results/gaze_adapter.json)

## Neon and Tiny signal audit

See the [signal-by-signal audit](research/) for official Tiny input checks, synchronized EEG comparisons, and reproducible results for 23 eye-feature groups.

## Credits

The experiment uses Meta's Tiny release and synchronized ZuCo 2.0 EEG and gaze. The included adapter checkpoint stores only the separately fitted gaze tokenizer and position parameters. The forecast archive contains the fitted readouts. Raw research recordings and Meta's pretrained weights are downloaded at the source as needed. [Universal Brain Model](https://github.com/facebookresearch/universal-brain) · [ZuCo 2.0 dataset, CC BY 4.0](https://doi.org/10.82901/nemar.nm000279)

Head and cortex assets derive from CerebrA and the FreeSurfer average head. See the [point-cloud attribution](touchdesigner/BRAIN-CLOUD-ATTRIBUTION.md) and [licenses directory](licenses/). The tether draws inspiration from [Venom Button](https://github.com/exteestudio/venom-button). The gesture uses the challenge's [Day 020 Visual Pathways](../020-visual-pathways/).
