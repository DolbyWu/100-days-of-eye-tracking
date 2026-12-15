# Day 036 · The Hearing Brain

![Skull, brain, and left and right auditory pathways in TouchDesigner](cover.png)

Raise one hand to hear one ear. Bring your palm closer to your face to raise that channel's volume, then move it vertically to explore elevation cues. The two scopes show the stereo signal sent to the recorder. Active channels glow amber (left) or blue (right). Below −80 dBFS the scope dims to a flat line. This visual threshold does not change the recording. The brain animation illustrates auditory pathways. It does not measure neural activity.

## Run on a Mac

1. Keep this folder together. With the Xcode command line tools installed, run `./setup-mac.sh` here to build the camera helper and the optional Motion Ears app.
2. Select headphones as the Mac audio output. For AirPods tracking, open Motion Ears and grant motion access if requested. It writes the most recent reading to the local user cache. Quit it from the D36 menu.
3. Open [Day36-The-Hearing-Brain.toe](Day36-The-Hearing-Brain.toe) with TouchDesigner 2025.33230 on macOS. Allow camera access. The embedded scripts use NumPy and OpenCV. Press F1 and click **PLAY**. Hands out of view mute both channels while the music continues.
4. Optional Neon tracking uses [the Day 012 bridge](../012-gaze-fluid/) on OSC port 9000. Use only one listener. Turn on **Seeing Brain → Mock** for synthetic gaze. Neon coordinates refer to the scene camera, without screen registration.

## Interaction

- One hand controls the corresponding channel. With both hands present, pinch with the left hand to scale. Open the right thumb and index finger from a pinch to rotate through 360°. A quick pinch toggles hold. The skull faces forward again when either hand leaves.
- Bring both open palms together, then spread them to separate the skull. **Mirror → Mirror Skull + Brain** flips the anatomical view independently of the camera and stereo channels.
- **AirPods → Ear Display** includes manual previews. When a bud leaves the ear, its auricle separates. **IMU** indicates same-side motion, **HAND** uses wrist roll when same-side tracking stops, and **HOLD** retains the last pose. Core Motion provides one stream, and ear placement availability varies by device and OS. The [placement property mapping](https://github.com/raulgg/pods-control) uses read-only Core Audio queries.
- Optional gaze CSV logging writes to `exports/`. Keep personal data and recordings private.

## Record video with stereo audio

Select `/project1/seeing_brain` and toggle **Seeing Brain → Record** on to start and off to finalize. Look for `scan-<timestamp>.mov` beside the project. The recorder captures `out_scan` including any visible camera and gaze overlays. Its audio comes from `stereo_stimulus` after hand gating and filtering, as stereo 16-bit PCM. It excludes microphone and other system audio. Start playback and keep a hand visible to hear sound. The saved track does not include Bluetooth playback latency.

## Sources and credits

- [Day 018](../018-blink-to-slice/) supplies the project base and [anatomical meshes](../018-blink-to-slice/assets/README.md). Derived models and anatomical renders use the applicable [share-alike terms](assets/License.txt). The [MRI](assets/mri/LICENSE) is a public reference template. The added central routes and outer-ear connectors are schematic.
- [Carefree by Kevin MacLeod](music/CREDITS.txt) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Include attribution and indicate edits when sharing a recording with the music. [KEMAR measurement credits](music/KEMAR.txt). The elevation filter uses only the same-side response to preserve channel isolation.
- To rebuild, run `python3 build.py` after setup. The script uses the bundled Day 018 seed and local TouchDesigner tools. Run `python3 verify_record.py` to record a short model-only test with simulated stereo input. The test writes `exports/audio-test.mov`.
