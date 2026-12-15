# Day 037 · Spatial Hearing

[![Auditory pathways and stereo meters](cover.png)](media/demo.mp4)

[Watch the stereo demo](media/demo.mp4) with headphones. Listen for a source near the left ear, further away on the left, then close to the right ear. This demo uses simulated gestures and excludes camera footage.

## Run on a Mac

1. Keep this folder together. With the Xcode command line tools installed, run `./setup-mac.sh` here to build the camera helper and the optional Motion Ears app.
2. Select headphones as the Mac audio output. For AirPods tracking, open Motion Ears and grant motion access if requested. It writes the most recent reading to the local user cache. Quit it from the D36 menu.
3. Open [Day37-Spatial-Hearing.toe](Day37-Spatial-Hearing.toe) with TouchDesigner 2025.33230 on macOS. Allow camera access. The embedded scripts use NumPy and OpenCV. Press F1 and click **PLAY**. Hands out of view mute both channels while the music continues.
4. Optional Neon tracking uses [the Day 012 bridge](../012-gaze-fluid/) on OSC port 9000. Use only one listener. Turn on **Seeing Brain → Mock** for synthetic gaze. Neon coordinates refer to the scene camera, without screen registration.

## Performance

- Move your index fingertip toward the corresponding ear to increase volume. Distance is estimated in the camera image using face width. The fingertip also sets direction on a virtual plane in front of you.
- Each scope and pathway follows its own hand before the binaural mix. Both ears receive spatial cues when both earbuds are worn. Removing an earbud mutes that output and disables its hand source. Without a compatible sensor, set **AirPods → Ear Display** to the both-ears preview.
- Face forward when pressing **PLAY** to establish the head tracking reference. Bring both palms together and spread them to open the skull.
- Double blink with a valid Neon gaze stream to save the state before the first blink. The colored pathways are a frontal projection over a reference MRI slice. The animation illustrates hearing and does not measure brain activity.
- **RESET** pauses and rewinds playback, clears the on-screen slice archive and resets the skull and meters. Recording continues until you press **STOP**.

![Left, right and bilateral hearing overlays](media/hearing-slices.png)

## Record with stereo audio

Press **REC** and then **STOP** to save a single `scan-<timestamp>.mov` beside the project. The recorder combines the performance view, including visible camera and gaze overlays, with the final binaural stereo PCM signal. It excludes microphone audio and other apps. Check footage for personal information before sharing.

## Sources and credits

- [Day 018](../018-blink-to-slice/) supplies the project base and [anatomical meshes](../018-blink-to-slice/assets/README.md). Derived models and anatomical renders use the applicable [share-alike terms](assets/License.txt). The [MRI](assets/mri/LICENSE) is a public reference template. The added central routes and outer-ear connectors are schematic.
- [EDM Detection Mode by Kevin MacLeod](music/CREDITS.txt), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The demo uses an excerpt with spatial filtering and gain changes.
- [KEMAR measurements](music/KEMAR.txt) by Bill Gardner and Keith Martin, MIT Media Laboratory. The two ear responses are interpolated by direction.
- This project builds on [Day 036](../036-hearing-brain/) and shares the D36 motion helper cache. See [pods-control](https://github.com/raulgg/pods-control) for the placement property mapping.

## Rebuild and test

After setup, run `python3 build.py` with TouchDesigner 2025.33230 installed. Run `python3 verify_record.py`, `python3 verify_blink_hearing.py` and `python3 verify_reset.py` separately for simulated checks. Test output goes to `exports/`.
