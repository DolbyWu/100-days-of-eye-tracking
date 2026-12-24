# Ember Cat · WebGPU edition

[![Play Ember Cat · WebGPU](../media/play.svg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

[▶ Play](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/) · [中文网页指南](../README.zh-CN.md#网页版怎么玩) · [Unity project and capture credits](../README.md)

Use a browser with WebGPU and hardware acceleration, over HTTPS or localhost. The viewer streams the existing 22 MB Cat.bin. No Unity install or Neon device is required.

## Play

- Hover over the cat to scan the illustrated skeleton. Drag to orbit, scroll to zoom, or use a two-finger pinch on a touchscreen. The X-ray button hides or shows the scan.
- Pause and scrub the five-second capture. Try Motion when the cat raises its head. Select a view from the palette or use 1–7. R resets the scene.
- Move Disperse slowly and then move your pointer to steer the cloud.
- Enable camera to use both hands and an approximate gaze scan. Look at each of the five amber dots until it moves. Keep the head steady and the eyes well lit. Recalibrate after moving or changing window size. Skip gaze to keep just the hand controls.
- Open the left hand to lift the coat, close to gather. Roll the open right palm in 15° increments to switch views. Pinch and drag with the right hand to orbit. Adjust scan radius and sensitivity in Guide.

## Implementation

Three compute passes in [cat.wgsl](cat.wgsl) decode time-varying 4D splats, project the anisotropic footprints, count depth bins and construct the sorted draw order. One indirect draw composites the points. [bones.js](bones.js) projects an approximate animated rig into a local blue point overlay. It is an artistic illustration.

Camera access is opt-in. The browser loads MediaPipe Tasks Vision from jsDelivr and face and hand models from Google Storage. The [worker](tracker.js) analyzes video frames locally. [Calibration](vision.js) uses iris position relative to eye landmarks and a small head-position correction. Estimates drift with changes in pose or lighting. This is a simulation, not a calibrated research eye tracker. No camera frames or landmarks are recorded or sent to a server by this viewer. Stop camera releases the camera stream.

Serve the repository root with `python3 -m http.server 8000 --bind 127.0.0.1` and open the demo path on localhost. Keep the parent Assets/StreamingAssets directory accessible.

Cat capture © 2025 Mediastorm & 4DV.ai, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Source and adaptations](../README.md#asset-and-credits).
