# Day 040 · Ember Cat

[![Play Ember Cat · WebGPU](media/play.svg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

[**Play in the browser ↗**](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/) · [中文说明](README.zh-CN.md) · [Unity on macOS](#run-on-macos) · [Gallery](#earlier-experiments)

[![Play Ember Cat in your browser](media/web-player.png)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

## Play in the browser

Use a WebGPU-capable browser with hardware acceleration. Allow the first **22 MB** download to finish. The five-second capture loops automatically. No installation, camera or Neon glasses are required.

Toggle **AI Performance** with **P**. Enable the camera to time MediaPipe face/iris and hand calls, including frames with no detections. GPU time samples WebGPU compute and draw passes where timestamps are supported. FPS counts submitted frames. The charts show 250 ms averages over 10 seconds with independent scales.

| Try this | What happens |
| --- | --- |
| Hover over the chest or touch the cat | **X-ray** reveals blue skeletal points. Toggle it in the bottom bar. |
| Drag, then scroll or pinch the screen | Orbit and zoom. Pause and drag the timeline to study one pose. |
| Raise **Disperse** slowly and move the pointer | The coat lifts and follows the pointer. Return to 0% to gather it. |
| Choose **Motion** as the head rises | Faster points glow yellow. Try the other six views or press 1–7. |

### Optional webcam controls

1. Choose **Enable camera** and allow access. Face the camera in even light. Keep your head still and look at each of five amber dots until it moves. No clicks are needed.
2. Look from the chest to the face. If the scan drifts, choose **Recalibrate**. **Skip gaze · Hands only** keeps hand tracking and lets the pointer scan instead.
3. Open your left hand to disperse the coat. Move the palm to steer, then close your fist to gather. Roll your open right palm 15° per view. Pinch your right thumb and index finger and drag to orbit. Release to hold.
4. Open **Guide** to adjust **Scan radius** and **Orbit sensitivity**. Use **Stop camera** to release the camera or **R** to reset the scene.

Webcam gaze is an estimate. Frames stay in the browser. Models load on demand. If permission is denied, you can still play with the pointer. [Web implementation and privacy](demo/README.md)

## From fur to embers

[![Particle and skeletal scan gallery](media/Lift-preview.jpg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

*Read the first two rows left to right. The bottom row compares a rib scan, a skull scan and the unmodified coat. These are Unity captures with simulated control input.*

## Unity controls with Neon

1. Keep the left fist closed. Look at the cat’s chest, then its face. Only the area around your gaze reveals blue points. Looking away restores the coat.
2. Open the left hand slowly. Watch the back release first. Move your palm sideways to carry the cloud, then close your hand.
3. Face the camera with your right palm. Roll your hand like turning a dial. Each 15° step changes the view. Curl your fingers to disengage, then reopen to set a new starting angle.
4. Pinch the right thumb and index finger. Drag horizontally to orbit or vertically to tilt. Release to hold the angle. Pinch again to continue around the cat.

| Input | Action |
| --- | --- |
| Left hand | Fist gathers, open palm disperses, palm position steers the airborne points |
| Right palm | Roll clockwise or counterclockwise to cycle through seven views |
| Right pinch | Continuous yaw and pitch, with tilt limited to ±80° |
| Neon | Local skeletal scan only. The right index finger is free for pinching |
| Minus / equals | Change orbit sensitivity from 0.25× to 2.5× in 0.25 steps |
| Left / right bracket | Shrink or enlarge the scan radius |
| Space / R | Pause the captured motion / reset view and return to Natural |
| H / T | Toggle hand camera / screen markers. Gaze mapping needs the markers |
| Mouse drag / scroll | Horizontal orbit / zoom |
| Up / down arrow | Manually disperse / gather when the left hand is absent |
| G / B | Brief flare / switch between warm embers and cool smoke |

## Seven ways to see the same cat

Natural preserves the captured base colors. The six alternate views below show the same instant during a head movement.

![Top row Alpha, Depth, Normals. Bottom row Points, Motion, Contour](media/Wrist-preview.jpg)

| View | What the image means |
| --- | --- |
| Natural | Recorded base color. The packed asset omits higher-order view-dependent color coefficients. |
| Alpha | Brightness represents each splat’s time-weighted opacity. |
| Depth | Camera-relative depth shifts from indigo through cyan to pale yellow. |
| Normals | The shortest axis of each Gaussian approximates a surface normal. RGB encodes the camera-space direction. |
| Points | Small particle footprints expose how the coat is sampled. |
| Motion | Stored velocity magnitude drives the heat map. Watch the head brighten as the cat lifts it. |
| Contour | Mint bands mark equal camera depth across the animal. |

![The same frozen instant from five angles around the cat](media/Orbit-preview.jpg)

*One orbit sampled at quarter turns. The current pinch control moves continuously between these angles.*

## Run on macOS

Tested on Apple Silicon with Metal, Unity **6000.3.23f1**, Xcode’s Swift compiler and Python 3.12 for the optional Neon bridge. Run commands from this directory. The [packed cat](Assets/StreamingAssets/Cat.bin) is included. No Blender download is needed to play.

```bash
bash wrist.sh
open Build/Wrist.app
```

The script builds the local Vision plugin, signs it ad hoc, builds the Unity player, then runs a simulated input test that closes automatically. The default editor path is under Unity Hub. Set the `UNITY` environment variable to your Unity executable if installed elsewhere. Allow camera access for hand tracking. The app uses the Mac camera for hands and the Neon scene camera for screen registration.

### Connect Neon

Connect the Companion phone and Mac to the same local network. Wear Neon, open Companion and leave the four corner tags visible. Only one viewer can bind localhost UDP 9039.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r Neon/requirements-mapping.txt
./start-neon.sh
```

For manual connection, run `./start-neon.sh --device PHONE_IP` with the address displayed in Companion. Stop the bridge with Ctrl+C. The launch script does not record gaze. No personal recordings or fixed phone addresses are included.

- **WAITING** means no recent OSC packets. Check the bridge and UDP port.
- **FIND TAGS** means gaze is not mapped. Keep at least three markers in the scene camera, ideally all four, and look inside the window.
- **X-RAY** means gaze maps to the viewer. Without Neon, hand controls still work. Invalid gaze fades the scan.

## How it works

- **Time.** [Four.cs](Assets/Four.cs) advances a five-second clock. [Project4.compute](Assets/Resources/Project4.compute) evaluates per-splat lifetime, moves points according to velocity, culls and groups them into depth bins. [View4.shader](Assets/Resources/View4.shader) projects the oriented Gaussians. Pause and orbit to inspect a single captured instant.
- **Embers.** [Drift.cginc](Assets/Resources/Drift.cginc) delays release by height, local variation and a stable per-point seed. Points rise before spiraling toward the palm. Sorting and drawing evaluate the same displacement. This is a reversible procedural deformation, with no persistent fluid simulation.
- **Hands.** [Hand.swift](Tools/Hand.swift) reads up to two hands with Apple Vision. [Deck.cs](Assets/Deck.cs) combines handedness and recent palm positions. [Swipe.cs](Assets/Swipe.cs) measures the wrist-to-middle-knuckle angle and divides pinch distance by palm length. The pinch engages below 0.27 palm lengths and releases at 0.44. Separate thresholds reduce jitter.
- **Eyes.** [Surface mapping](Neon/surface_mapping.py) fits scene-camera coordinates to the viewer using AprilTags. [Interaction.cs](Assets/Interaction.cs) reads OSC gaze and validity flags. [Neon.cs](Assets/Neon.cs) smooths small movements and follows larger gaze jumps. A soft radial mask thins the coat, leaving its color visible.
- **Bones.** [Bones.cs](Assets/Bones.cs) approximates the cat’s pose with animated segments. [Bone.shader](Assets/Resources/Bone.shader) samples them as blue points near the gaze position. The skeleton is an artistic reconstruction, not CT data. Alignment is approximate, particularly around the jaw and legs.

## Earlier experiments

These comparison images document the design process. The controls shown in older captures may differ from the current build.

<details>
<summary>From solid bones to a soft gaze scan</summary>

The first rig followed the cat lowering and raising its head.

![Solid skeleton prototype](media/Bones-preview.jpg)

The first point scan cut a dark circular hole in the coat.

![Earlier hard-edged aperture](media/Scan-preview.jpg)

Keeping sparse fur in the window preserved the cat’s silhouette. The trigger later moved from fingertip to gaze.

![Soft point-cloud scan](media/Finger-preview.jpg)
</details>

<details>
<summary>Embers and two-handed interaction</summary>

![Early amber particle transition](media/EmberCat.jpg)

![One hand moves the cloud while the other scans](media/Duet-preview.jpg)

The final version gives orientation and rendering to the right hand. Gaze controls the scan independently.
</details>

<details>
<summary>Time echoes and gaze reconstruction, retired experiments</summary>

![Earlier experiments with temporal samples and local reconstruction](media/Gaze-preview.jpg)

The top row overlays earlier and later samples. The bottom row restores a patch of fur under gaze. Both experiments are disabled in the current build.
</details>

## Asset and credits

**Real-time 4D Gaussian Splatting – Nunchucks & The Cat**, © 2025 Mediastorm & 4DV.ai, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Blender demo files](https://www.blender.org/download/demo-files/#geometry-nodes) · [Source blend](https://mirrors.ocf.berkeley.edu/blender/demo/geometry-nodes/4D_Gaussian_Splatting-Nunchucks_and_cat.blend). The adapted Cat.bin and gallery depict the cropped, quantized and stylized cat from this work. Only the cat scene was used.

To regenerate the 900,352-splat asset, run [extract.py](extract.py) in Blender 5 with the source file, then [pack.py](pack.py) with NumPy on the same Mac. This overwrites the packed asset. The scripts share a temporary file at `/tmp/cattr.npz`.

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b -Y ~/Downloads/4D_Gaussian_Splatting-Nunchucks_and_cat.blend -P extract.py
.venv/bin/python -m pip install numpy
.venv/bin/python pack.py
```

The warm particle study was inspired by [Obscurial, Tinker Day 51](https://dasprinzip.com/tinker/day51/). Live gaze uses [Pupil Labs Realtime API](https://github.com/pupil-labs/pl-realtime-api). The camera bridge and controls build on earlier work in this series.
