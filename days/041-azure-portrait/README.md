# Day 041 · Azure Portrait

[Open the WebGPU portrait](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/) · [中文](README.zh-CN.md) · [Original 4DV](https://github.com/DolbyWu/100-days-of-eye-tracking/releases/tag/day-041-azure)

[![Play Azure Portrait](media/play.svg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/)

[![Gaze reveals the skull in the moving portrait](media/web.jpg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/)

Pause mid-expression and orbit the portrait. The five-second performance is stored as Gaussian splats with time-dependent visibility and motion. A separate point atlas follows the head pose and jaw. The scan reveals a blue skull, gold brain, teal eyes and warm ears. This is an artistic overlay, not a scan of the performer.

| Input | Effect |
|---|---|
| Gaze | Scan the face with Neon in Unity or calibrated webcam gaze on the web. |
| Left hand | Open gradually to lift blue particles from the portrait. Move the palm to steer them and close to reassemble. |
| Right pinch | Drag horizontally or vertically to orbit. Move closer to zoom in and away to zoom out. Apparent palm size estimates distance. Release to hold and pinch again to continue. |
| Open right palm | Roll the wrist about 15° per view in either direction. |

![Blue particle dispersion](media/lift.jpg)

## Browser

Use Chrome with hardware acceleration and WebGPU. Hover to scan, drag to orbit, scroll to zoom and try **Disperse**. Space pauses playback. Scrub the timeline or press R to reset. Keys 1–7 select Natural, Alpha, Depth, Normals, Points, Motion and Contour. For hands and approximate gaze, choose **Enable camera** and follow the targets. MediaPipe dependencies load from jsDelivr and Google Storage. Camera processing runs locally.

![Rendering modes](media/Portrait-modes.jpg)

## Unity on Apple silicon

From this directory, with Xcode command line tools and Unity 6000.3.23f1 installed at the Hub default path, run

```sh
./azure.sh
open Build/Azure.app
```

The script downloads and checks the capture, compiles the Swift hand plugin, builds the player and runs interaction tests. Allow camera access for hands. For optional Neon tracking, connect the companion phone on the same network and run

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r Neon/requirements-mapping.txt
./start-neon.sh
```

The bridge uses UDP 9039. Supply `--device PHONE_IP` if needed.

![Unity preview](media/Azure-preview.jpg)

## Files and credits

- [4sj_headshot.4dv](https://github.com/DolbyWu/100-days-of-eye-tracking/releases/download/day-041-azure/4sj_headshot.4dv) is the original 223,038,114-byte 4DV sample. Run [fetch-asset.sh](fetch-asset.sh) to restore it to Assets/StreamingAssets with SHA-256 verification. The capture retains its original rights.
- [Assets/Resources](Assets/Resources) contains the anatomy point atlas, head and jaw tracks, markers and shaders. Anatomy adapted from Z-Anatomy under CC BY-SA 4.0. See [anatomy](License-anatomy.txt) and [ears](License-ear.txt).
- [Web implementation](demo/) uses one in three splats with the original block quantization. Regenerate with `python3 pack_web.py` after fetching the capture.
