# Day 024 · MRI Window

Keep both hands in view. Extend the matching finger pair on each hand to set the edges of a window. Close the pair on one side to turn the window into a triangle. The fingertip traces use the same positions, subdivisions and white pulses as Day 23.

- **Thumb + index** opens a dark MRI film sheet with fine grid lines and numbered real slices over the live background. The live eye positions and head rotation register a larger structural MRI image to the face. The relative distance of the hands changes the scan depth.
- **Index + ring finger** reveals the tracked Day 20 skull mesh over a cool, gridded view of the live room.
- **Middle + little finger** renders the person and surrounding scene as moving particles. An Apple Vision person matte gives the person brighter and denser particles.

Curl fingers you are not using to isolate one mode. When the windows overlap, the film is in front, followed by the skull and particles. The webcam image shows through outside the windows, with the Day 23 traces above it.

Look at a numbered MRI tile until its edge lights up, then blink to collect it. Once the first three frames have landed, looking at a new tile sends it straight to the cube. When the 20th distinct slice lands in the right-hand cube, the remaining slices fly in automatically until the counter reaches **64/64**. The frames settle at their measured coronal depths. Move both hands up or down to browse through the film. With just one hand in view, an open palm sends the grayscale MRI particles into a surge that reflects off the cube walls, and a fist pulls the same particles back into the detailed brain. Press your palms together to return to the opening view with the eye feed and an empty cube. Spread both hands apart to start collecting again.

Clone the repository and open `Day24-MRI-Window.toe` in TouchDesigner 2025.33230 on macOS. Keep Days 20, 22 and 23 beside Day 24 for the skull, gesture recognition and oscilloscope. Press **F1** for Perform Mode. The output is `/project1/mri_window/out_window`. For gaze, use the same AprilTag layout and [Neon bridge setup as Day 23](../023-unfolding-neural-film/) on UDP port 9023. The **Neon** page also offers **Mouse Preview** for checking the gaze graphics.

The upper-left inset shows the live infrared eye video. When you look at a selectable MRI tile, a fine line connects the eye video to the gaze brackets on that tile. The video uses the Neon Bridge device preference or `neon.local` and reads the stream through the Neon Python environment or FFmpeg. Override the stream in **Neon Eye RTSP** or hide the inset with **Show Eye Video** on the **Neon** page.

The scan is an artistic alignment of McGill's ICBM152 2009c symmetric T1-weighted template, a registered average of real participant scans. The texture uses 64 source planes at 3 mm intervals from MNI y = −96 mm through +93 mm. It resamples them in-plane for the TouchDesigner texture and interpolates between them as the head turns. The checksum, exact download and voxel indices are in [mri.json](assets/mri.json). [MRI data and reuse terms](https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009) · [TemplateFlow record](https://www.templateflow.org/templates/MNI152NLin2009cSym/)

The cube uses the same T1 intensities with a co-registered CerebrA brain mask to isolate the brain tissue from each incoming frame. Particle positions and brightness come from that masked volume. [CerebrA paper](https://doi.org/10.1038/s41597-020-0557-9) · [CerebrA dataset](https://doi.org/10.12751/g-node.be5e62)

The mesh is from the Z-Anatomy model used by Day 20. [Mesh license and attribution](../020-visual-pathways/assets/License.txt)

Run `swiftc -O track.swift -o track` to rebuild the local Vision helper. To regenerate the atlas, run `prepare.py` with NumPy, NiBabel and OpenCV. It checks the Day 19 source volume against the Day 23 metadata. Run `python3 build.py` to rebuild the project from the neighboring Day 23 project.
