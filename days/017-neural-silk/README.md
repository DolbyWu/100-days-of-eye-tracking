# Day 017 · The Seeing Brain · Emotion Study

![Synthetic replay of the anatomical model and eye-feature dashboard](media/cover.png)

Clone the repository and open **[Day17-Emotion-Study.toe](Day17-Emotion-Study.toe)** in TouchDesigner 2025.33230 on macOS. Open Viewer on `/project1/seeing_brain/out_scan`. Keep the project in its Day 017 directory alongside its bundled meshes and helper. The Mac camera, hand controls, live eyes, dashboard and orange eye-event illumination build on [Day 016](../016-seeing-brain/).

To try the project with no headset, use **Emotion Mode → Dataset Replay** with an empty file field, or **Saccade Task → Demo** with Emotion Mode off. The [Exploded Skull study](Day17-Neural-Silk.toe) and [Saccade Study](Day17-Saccade-Study.toe) are earlier iterations of the same Day 017 scene.

## Exploded skull

Hold both palms together with fingers extended, then move them apart. The distance between the palms controls separation of 13 bone groups and the intensity of the cyan-blue brain tint. The tint returns to its resting color as the pieces close. Quickly touch the thumb and index finger together and reopen them to toggle HOLD for that hand. The left hand controls scale and the right hand controls rotation. Both controls work while the skull is spread. They pause during palm contact and reassembly. Bring the palms together to reassemble the skull. If tracking briefly drops, the last separation is held. Part geometry and movement directions are in `assets/exploded_skull/`. Run `src/prepare_exploded_skull.py` in Blender to rebuild the meshes from the same source asset.

## Pro and Anti saccade experiment

Open [Day17-Saccade-Study.toe](Day17-Saccade-Study.toe) in TouchDesigner. Select `/project1/seeing_brain`, open the **Saccade Task** parameter page and choose **Demo** to see alternating synthetic Pro and Anti trials. The project opens in **Off** mode. The eye feed, quick pinch HOLD gestures, skull explosion and orange regional illumination remain available in the experiment.

Use **Pro** or **Anti** for live gaze. With the existing Neon bridge running on OSC port 9000, follow the three calibration crosses while holding the head relatively still. After the center cross, look toward the orange dot in Pro or equally far to the opposite side in Anti. The cyan marker represents calibrated gaze within the strip. A qualifying endpoint has to stay near the expected or wrong side for about 50 ms. Responses that start within 85 ms of target onset are flagged as invalid, and missing or stale gaze can also invalidate a trial. The on-screen latency uses the time a gaze sample arrives in the application. Display timing and transport delay limit its precision.

[Demo screenshot](saccade-study-preview.png). To run the task tests from this directory, use `python3 -m unittest discover -s tests -v`.

The orange response uses the existing FEF, IPS and SC model channels. Anti preparation adds cool emphasis to the same illustrative network, with FEF represented by the existing middle frontal gyrus proxy. The project retains the disclosure “Neuroscience-informed simulation · Not measured brain activity.” Matsuda et al. reported shared activity in both conditions and additional associations in the antisaccade contrast at an uncorrected threshold. DLPFC and ACC would require registered functional overlays for this head model. BrainProject labels gross anatomy and licenses its 3D assets under CC BY-SA 4.0. This experiment uses the existing Z-Anatomy assets and coordinate system. [Matsuda et al.](https://mhlw-grants.niph.go.jp/system/files/2004/043141/200400734A/200400734A0009.pdf) · [Petit et al.](https://doi.org/10.1152/jn.1997.77.6.3386) · [Yamamoto et al.](https://doi.org/10.1093/cercor/bhaf242) · [BrainProject asset provenance](https://github.com/itayinbarr/brainproject#attribution--licence)

## Emotion Study

Open [Day17-Emotion-Study.toe](Day17-Emotion-Study.toe). Select `/project1/seeing_brain` and open the **Emotion Mode** parameter page. The project opens with Emotion Mode off. Selecting an emotion mode suspends the saccade prompts. Turning it off resumes the selected Pro or Anti task. The camera, eye inset, hand gestures, skull explosion, and existing eye-event visualization continue to run.

| Mode | What appears |
| --- | --- |
| Manual | Select Happiness, Sadness, Fear, Anger, Disgust, Surprise, or Neutral. The chosen label drives the region display. The temporal eye readouts come from Neon when samples are available. |
| Dataset Replay | Choose a labeled CSV. Leave the path blank to play the bundled synthetic demo through all seven labels. **Restart Replay** reloads the file from the start. The anatomy uses the supplied label, and the dashboard reads the recorded eye channels. |
| Live | Uses live Neon eye measurements and displays **Unknown** with unavailable model scores. This build has no validated eye-only classifier. |

The existing [Neon Python bridge](../012-gaze-fluid/) or TD-Neon sends OSC to the configured **Port**, 9000 by default. For live eyes on macOS the project can read the companion IP from TD-Neon's saved settings. You can also set **Eye URL** on the **Seeing Brain** page to `rtsp://COMPANION_IP:8086/?camera=eyes`. Live eye video uses FFmpeg on PATH or at a standard Homebrew location. Enable camera permission for TouchDesigner and reselect the camera device on another Mac if needed. The bundled Apple Vision hand helper is built for Apple silicon. To rebuild it for your Mac, run `swiftc -O scripts/hand_pose.swift -o scripts/hand-pose` from this directory. The project uses the TouchDesigner Python environment's NumPy and OpenCV.

### Labeled replay files

Export a continuous recording per file as UTF-8 CSV with these columns.

```csv
timestamp_s,emotion,valid,gx,gy,pupil_l,pupil_r,blink
0.000,Neutral,1,0.49,0.51,3.8,3.9,0
0.020,Neutral,1,0.49,0.51,3.8,3.9,0
```

Use strictly increasing elapsed seconds, including time across label changes. Both gaze coordinates are normalized to a common image or screen, with the origin at top left for Neon-compatible export. Use millimeters for pupil diameters and a running blink count. Use `0` for invalid gaze and leave unavailable channel values blank. `Neutrality` is accepted as `Neutral`. For SEED-VII, convert an authorized participant's raw eye exports and use its matching trial or time labels. Keep recordings from different participants in separate files. The CSV interface expects exported samples in this schema.

### Temporal features and validation

The display computes pupil mean and standard deviation, mean pupil change against the preceding portion of a 25-second personal reference, dilation velocity, fixation duration and rate, saccade amplitude, speed and rate, blink rate, and RMS gaze dispersion in a rolling five-second window. The baseline requires at least two seconds of earlier valid pupil data. Invalid gaze and blink intervals break derivatives and movement detection. Fixation and saccade detection reuse the Day17 gaze-speed settings. Distances and speeds are in normalized gaze coordinates, so the values depend on the camera and recording geometry.

SEED-VII was recorded with a screen-based Tobii Pro Fusion. The feature families overlap with the paper's eye features. This causal display uses a rolling per-session baseline and available Neon samples. The paper also interpolated blink gaps and used a multi-participant, matched-stimulus PCA luminance correction. There was no authorized SEED-VII data in the workspace to test an equivalent pipeline, and the synthetic fixture is only for interaction testing. Before enabling inference, use authorized data, harmonize the features across devices, split recordings by participant before fitting transforms or the model, and choose uncertainty and input-quality rejection rules on participant-disjoint validation data. Evaluate the finalized pipeline on a separate participant holdout and test the device transfer with Neon recordings. [SEED-VII paper](https://bcmi.sjtu.edu.cn/home/blu/papers/2024/2024-7.pdf) · [Dataset and access](https://bcmi.sjtu.edu.cn/home/seed/seed-vii.html)

### Anatomical overlays

`config/emotion_activation.json` records the source study, contrast, gross structure and limits of every overlay. Neutral uses no additional regional emission. The association display uses the same emission scale and smooth transitions for all parcels. Emission is an artistic display control. The overlays represent a small subset of distributed, overlapping results in the studies.

BrainProject references the same Z-Anatomy source. The OBJ parcels were exported from the project's existing Z-Anatomy Blender asset using the Day17 skull transform. They align with the existing head geometry. The study clusters are described in the config and the colored anatomy is a gross proxy with no functional registration. Parcel geometry derives from the corresponding Z-Anatomy meshes under CC BY-SA 4.0. See the inherited atlas manifest for provenance and attribution. [Vytal and Hamann](https://doi.org/10.1162/jocn.2009.21366) · [Saarimäki et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC6007366/) · [BrainProject attribution](https://github.com/itayinbarr/brainproject#attribution--licence) · [Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy)

The output displays **Research-informed emotion visualization. Estimated affect, not measured brain activity.** Eye tracking does not directly measure neural activity. Establishing affect from eye data requires independent validation.

### Emotion decoding reference

Kragel, P. A., & LaBar, K. S. (2015). **Multivariate neural biomarkers of emotional states are categorically distinct.** *Social Cognitive and Affective Neuroscience, 10*(11), 1437–1448. [DOI: 10.1093/scan/nsv032](https://doi.org/10.1093/scan/nsv032).

This fMRI study informs the project's use of distributed emotion-associated patterns. It does not validate emotion prediction from Neon eye measurements. Its categories include contentment and amusement; they are not identical to the seven labels used in this interface.

![Reference figure showing distributed emotion-related brain patterns and classification confusion matrices across three studies](media/kragel-labar-2016-figure-4.jpeg)

**Figure source:** the complete image supplied for this project is **Figure 4** in Kragel, P. A., & LaBar, K. S. (2016), *Decoding the nature of emotion in the brain*, *Trends in Cognitive Sciences, 20*(6), 444–455. [DOI: 10.1016/j.tics.2016.03.011](https://doi.org/10.1016/j.tics.2016.03.011) · [Authors' PDF, page 452](https://dibs-web01.vm.duke.edu/labar/pdfs/Kragel%26LaBar_2016b.pdf#page=9). **Panel B corresponds to the 2015 study cited above; the full A–C composite is from the 2016 review.** Image credit: the source authors and publishers; this reference image is not covered by the project's code or anatomical-asset licenses.

The colored maps and confusion matrices illustrate brain-imaging research. They are not registered activation masks for this model, universal emotion color codes, or performance results of this application. Day 17's illumination colors are artistic labels, and Live mode remains **Unknown** without a validated eye-only model.

### Rebuild and test

The included OBJ files are ready to use. To regenerate them, first prepare the pinned Blender source using the [Day 016 asset instructions](../016-seeing-brain/#reproduce-the-build), then run `src/prepare_emotion_meshes.py` and `src/prepare_exploded_skull.py` in Blender from this directory. See [anatomical asset credits and build notes](assets/README.md). To rebuild the TouchDesigner version, open the Saccade Study and run `emotion/touchdesigner/build_network.py` from its Textport. The script embeds the temporal feature and dashboard adapters and saves a new project file. It expects the target project filename to be available. Run `python3 -m unittest discover -s tests -v` to check the temporal features, replay format, and saccade task state.
