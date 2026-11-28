# Day 018 · The Seeing Brain · Blink to Slice

![Live Neon session showing the 3D brain, eye measurements, and captured MRI template slices](media/cover.png)

Clone the repository and open **[Day18-MRI-Activation.toe](Day18-MRI-Activation.toe)** with TouchDesigner 2025.33230 on macOS. Select `/project1/seeing_brain` and open **Slice Mode**. View `out_scan` for the camera, anatomy, dashboard and archive together.

Two quick blinks within 0.65 seconds capture one tile using the regional emission immediately before the first blink. The capture excludes blink-triggered illumination. It favors a slice intersecting an active region and advances the depth so consecutive captures show different anatomy when another matching plane is available. The grayscale base stays visible beneath the same colors used by the scene. **Manual Capture** takes a tile on demand. The archive holds up to 24 tiles, and **Export Archive JSON** saves the recorded metadata in `exports/`.

Use the existing [Neon bridge](../012-gaze-fluid/) on OSC port 9000. The eye-video receiver uses the TD-Neon companion setting or the **Eye URL** parameter under **Seeing Brain**, plus FFmpeg. Allow Mac camera access for background and hand tracking. **Seeing Brain → Mock** provides synthetic gaze and double blinks for testing. The [Day 017 controls](../017-neural-silk/) describe hand gestures, saccade tasks and Emotion Mode.

The MRI comes from [TemplateFlow MNI152NLin2009cAsym T1w](https://templateflow.s3.amazonaws.com/tpl-MNI152NLin2009cAsym/tpl-MNI152NLin2009cAsym_res-01_T1w.nii.gz). See the [full axial contact sheet](assets/mri/axial-contact-sheet.png), [template license](assets/mri/LICENSE), and [anatomical asset credits](assets/README.md). The region contours are projected using an approximate bounds alignment between the existing anatomical meshes and the [matching template brain mask](https://templateflow.s3.amazonaws.com/tpl-MNI152NLin2009cAsym/tpl-MNI152NLin2009cAsym_res-01_desc-brain_mask.nii.gz). Fine anatomical boundaries may differ.

To regenerate the MRI assets install NumPy, NiBabel and Pillow, then run `python3 slice/prepare_mri.py T1.nii.gz` and `python3 slice/register_overlay.py BRAIN_MASK.nii.gz`. The TouchDesigner runtime uses NumPy and OpenCV. Run `python3 -m unittest discover -s tests` from this directory.

**Neuroscience-informed simulation · Not measured brain activity.** The live data comes from the viewer's eyes. The MRI is a public reference template.
