# Day 031 · The Invisible Reflex

A Unity observation station for seated rotation with Meta Quest 3 and Pupil Labs Neon. An operator turns the chair while the wearer looks at a room-fixed white point on a dark background. The desktop view shows both infrared eye feeds, independent horizontal eye-motion bands, pupil size, gaze X/Y and a translucent 3D skull.

[![Simulated Observation view with the skull opened around the brain and a cyan pathway lit near the brainstem](media/cover.png)](https://youtu.be/MK35ZdpS2gw)

[Watch the Day 031 video on YouTube](https://youtu.be/MK35ZdpS2gw)

The skull turns with the tracked head pose. During rotation, 13 bone groups separate to expose the brain and brainstem. They close as the head slows. When the two eye signals indicate counter-rotation, a cyan pulse crosses the brainstem midline and branches toward the two eyes. The pathway mirrors when the turn reverses.

`MODELED PATHWAYS` identifies the anatomical illustration. Quest and Neon supply head pose and eye signals. The illustration uses approximate anatomical positions. The `Reference` view shows structural MRI from the Day 019 population template.

## Run in Unity

1. Add the [`unity`](unity/) folder in Unity Hub using Unity **6000.3.23f1**. The first import restores the packages listed in `Packages/manifest.json`.
2. Open [`Assets/Scenes/Rotation and Gaze.unity`](unity/Assets/Scenes/Rotation%20and%20Gaze.unity) and press Play. **Simulation** opens with synthetic inputs and runs without a headset.
3. For live data on Windows, open Quest Link and start Neon Companion on a network reachable from the PC. Copy [the example configuration](unity/Docs/neon-study.example.json) to `unity/NeonConfig/neon-study.json`, set `enabled` to `true` and enter the Companion IPv4 address. Set `decoderPath` to the local FFmpeg executable or put FFmpeg on `PATH` for the eye video.
4. While Play is running, click **Live Neon**. When ready, the headset shows the fixed white point and the desktop shows the observation station. **Hide white dot** blanks the headset target. **Zero eye bars** captures a neutral baseline while the wearer keeps their head still and looks at the point. **Eye order** labels the infrared views after the physical eye order has been checked.

The headset pose and Neon gaze use their synchronized timestamps when available. The infrared preview has an independent decoder delay. Gaze X/Y is in scene-camera pixels. The optional `calibration.bin` and verified mount parameters belong to the local device configuration.

`1`, `2` and `3` mark baseline, turning and recovery. `T` toggles the point, `C` resets the eye baseline, `Z` re-centers the head angle and Space starts or stops local CSV recording. Eye video is a live preview.

## Build for Windows

With Windows Build Support installed, run this from the `unity` directory:

```powershell
$editor = 'C:\Program Files\Unity\Hub\Editor\6000.3.23f1\Editor\Unity.exe'
$build = (New-Item -ItemType Directory -Force 'Builds').FullName
& $editor -batchmode -nographics -quit -buildTarget Win64 -projectPath (Get-Location).Path -executeMethod RotationGaze.Editor.BuildStation.Windows -stationOutput (Join-Path $build 'InvisibleReflex.exe') -logFile (Join-Path $build 'build.log')
```

Launch the build normally for Simulation, or with `-quest -live` and a local `NeonConfig` beside the executable for a hardware run. [Asset credits](ASSET_CREDITS.md)

## Validation

In the Quest 3 and Neon rotation trial, the skull followed the tracked headset and both turn directions triggered the earlier regional brainstem highlight. The updated exploded skull and mirrored pathways passed the Windows simulation regression suite, including expansion, closing, direction reversal and disconnected Live behavior. [Runtime test results](unity/Docs/reflex-runtime-tests.txt)
