# Day 23 · Unfolding Neural Film

The particles of a whole-brain MRI stretch along the line from one hand to the other. Both hands shape the field that moves the particles and their embedded tags. To send a selected sagittal image to the cube, blink once or hold your gaze for one second.

## Run in TouchDesigner

Open `Day23-Unfolding-Neural-Film.toe` in TouchDesigner 2025.33230 on macOS. Keep the `assets` folder and the `hand_pose` helper beside the project. Use **F1** for Perform Mode. The output is `/project1/neural_film/out_film`.

- **Live webcam** is the default under **Neural Film → Hands**. Hold two open hands inside the frame. Spread them to stretch the film, turn them independently to twist its ends, and move one finger to reshape its part of the film.
- Spreading the hands adds particles across the wider MRI volume so the tissue keeps its density. After screen registration, putting your hands down holds the film and numbered MRI tags in place for gaze selection. If you have yet to make a two-handed pose, the film opens in the center.
- **Animated demo** supplies moving fingertip positions for testing without the camera. Use **Neural Film → Gaze → Mouse** and hold the pointer on a dot for one second to collect its slice. **R** clears the films and cube. **D** shows tracking status.
- **Neon AprilTags** is the default gaze source. Open Perform Mode and let the Neon scene camera see the four black-and-white corner markers. Start the Day 12 Neon bridge in live mode using port **9023** and `--surface-layout` set to this project's `assets/screen-apriltags.json`. The bridge maps gaze to the screen as your head moves. The corner markers are screen references. The numbered tags inside the film select MRI slices. [Pupil Labs Real-time Screen Gaze](https://github.com/pupil-labs/real-time-screen-gaze)
- The eye inset points to the gaze cursor and the active slice. Looking at a tag highlights it and starts a thin progress ring. Blink once to launch the selected plate, or hold your gaze for one second until the ring fills. Each grayscale plate tilts and docks at its sagittal position in the right-hand cube, regardless of collection order.
- The cube counts the unique plates as they land. The brain assembles as you collect all 145 slices. The remaining tags appear as small unnumbered dots.
- When only your right hand is in view, bring your thumb and index finger together and then spread them to turn the cube and its grayscale slices through 360° about the vertical axis. Lower your hand to hold the current angle.
- Press your palms together briefly to clear the film, plates and cube. Show two separated open hands to start again. **R** also clears the plates and cube.
- **A** switches between AprilTags and **Calibrated Neon**, which uses the original bridge on port **9000**. In the latter mode, press **C** to start manual registration. Press **Space** while looking steadily at each of the four dots. The result saves locally as `.gaze-calibration.json`. **Escape** cancels manual registration.
- The upper-left **Neon Video** inset shows the live infrared eye feed. It uses the Companion configured in Neon Bridge or `neon.local`. Use **Show Eye Video** to hide it or **Neon Eye RTSP** to select a specific Companion. The video reader uses the existing Neon Python environment or FFmpeg.
- The **Neural Film** page exposes intensity, scanline strength, hand smoothing, gaze radius, film flight time, and OSC port. Moving to another tag or losing gaze restarts the timer. A completed Neon blink can confirm the most recent selection through the brief gaze loss while the eyelids are closed. The gaze cursor can bridge a brief AprilTag dropout on screen.

To start the AprilTag bridge from the Day 23 folder, run this with the dependencies from Day 12's `requirements-mapping.txt` installed in your Python environment. Add `--device` with the Companion IP if discovery is unavailable.

```sh
python ../012-gaze-fluid/neon_bridge.py --port 9023 live --surface-layout assets/screen-apriltags.json
```

## Image and geometry

The ICBM152 2009c symmetric T1 reference has 193 sagittal planes at 1 mm. Day 23 keeps 151 contiguous native planes after cropping the outer background, including all 145 planes with CerebrA brain tissue and three padding planes on either side. The transparent particles sample all those planes, and selected tags reveal a sharp image from the same registered volume. A wider hand span stretches the volume along that line. Tilting both hands changes its orientation. The project renders at 1280 × 720. Monocular palm landmarks estimate depth from hand scale and orientation.

Eleven guide dots are brighter among the remaining tags. The white number appears beside the current selection. Straight green segments connect the fingertips and branch at the seams with fine jitter and tiny breaks. Fast white pulses pass along them with a faint halo. Bringing the hands together shortens the straight segments and compresses the MRI volume along the hand axis.

## MRI provenance

The film uses McGill's ICBM152 2009c nonlinear symmetric template at 1 mm isotropic resolution. McGill built the template by registering and averaging real human T1-weighted MRI scans. The exact project input is `tpl-MNI152NLin2009cSym_res-1_T1w.nii.gz`. Its download URL, SHA-256 checksum and voxel-to-MNI affine are recorded in [mri.json](assets/mri.json). [Download the NIfTI from TemplateFlow](https://templateflow.s3.amazonaws.com/tpl-MNI152NLin2009cSym/tpl-MNI152NLin2009cSym_res-1_T1w.nii.gz) · [TemplateFlow record](https://www.templateflow.org/templates/MNI152NLin2009cSym/) · [McGill source and methods](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009) · [MNI license](assets/MRI-LICENSE.txt)

Each numbered `SAG` tag identifies one native sagittal plane. Read the NIfTI in RAS+ orientation and add 21 to the tag number to get the zero-based x voxel index. Subtract 96 from that voxel index to get MNI x in millimeters. For example, [`SAG 078`](assets/SAG-078.png) is voxel x = 99 at MNI x = +3 mm. The extracted plates preserve that plane's pixel grid. A grayscale window and black padding prepare the plate for display.

- Fonov et al. (2011). *Unbiased average age-appropriate atlases for pediatric studies*. NeuroImage, 54(1), 313–327. [DOI 10.1016/j.neuroimage.2010.07.033](https://doi.org/10.1016/j.neuroimage.2010.07.033)
- Fonov et al. (2009). *Unbiased nonlinear average age-appropriate brain templates from birth to adulthood*. NeuroImage, 47(Suppl. 1), S102. [DOI 10.1016/S1053-8119(09)70884-5](https://doi.org/10.1016/S1053-8119%2809%2970884-5)
- Ciric et al. (2022). *TemplateFlow: FAIR-sharing of multi-scale, multi-species brain models*. Nature Methods, 19, 1568–1571. [DOI 10.1038/s41592-022-01681-2](https://doi.org/10.1038/s41592-022-01681-2)

To regenerate the assets, run `prepare.py` with NumPy, NiBabel, SciPy and OpenCV. The source files are under Day 19. The sagittal texture, pulled slices, particle seed data, particle quad and source metadata are included. To rebuild the project run `python3 build.py` with the published Day 22 project next to Day 23 and TouchDesigner 2025.33230 installed. Rebuild the Apple Vision helper with `swiftc -O hand_pose.swift -o hand_pose`. The runtime uses NumPy and OpenCV in TouchDesigner’s Python environment.
