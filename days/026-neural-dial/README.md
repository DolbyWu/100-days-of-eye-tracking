# Day 026 · Neural Dial

Clone the repository and open `Day26-Neural-Dial.toe` in TouchDesigner 2025.33230 on macOS. Press **F1** to enter Perform Mode. Day 26 uses the webcam and the bundled Apple Silicon Vision helper. To rebuild the helper for your Mac, run `swiftc -O ../024-mri-window/track.swift -o ../024-mri-window/track` from this directory.

Hold the right palm toward the webcam. Rotate it clockwise to turn the palm dial through **Skull → Human Brain & Subcortical Structures → Ventricular System → Tractograms**. About 18 degrees advances one stage, with a gentle detent at each layer. Counterclockwise rotation moves back. The white rings and pointer stay registered to the palm and fingers. Closing the right fist or lowering that hand holds the selected layer.

Lower the right hand before using the left hand. Hold a fist to keep the selected anatomy, then gradually open the left palm to reveal a reconstructed pyramidal cell followed by the full-screen neuronal filter. Close it again to return to the selected anatomical layer. The 3D anatomy follows the tracked eye position, head rotation and apparent head size. The **Head Scale** parameter adjusts fit.

The hand roles follow the performer's sides in the mirrored camera. Keep the palm visible when turning. Reacquiring a hand establishes a new rotation anchor and preserves the current stage.

## X-ray mirror appearance

The default view blends translucent skull and brain anatomy with the live face through a softly feathered half-face window for the skull stage only. Brain/subcortex, ventricles and tractograms use the full anatomical view. The skull window follows head position and roll, and the 3D geometry follows yaw and pitch. A restrained blue-white edge enhancement keeps bone cavities readable while retaining camera detail. Cellular reconstructions remain visible across the head. Small leader labels change with the anatomical stage. Label positions are illustrative tracked display anchors rather than measured patient landmarks.

## Scientific assets

The human skull is the Z-Anatomy mesh from Day 20. Brain surfaces, subcortical structures and ventricles come from the existing CerebrA labels on the MNI152 2009c symmetric template. The ventricular surface includes labeled lateral, inferior lateral, third and fourth ventricles. The cerebral aqueduct is limited by the atlas label resolution.

The tractogram samples 32 streamlines per bundle from the HCP842 RecoBundles 80-bundle atlas. Tubes are colored by their dominant source RAS direction, with red for left–right, green for anterior–posterior and blue for superior–inferior. These are diffusion tractography estimates. This atlas uses ICBM 2009a and shares an artistic head transform with the 2009c surface display.

The pyramidal cell is real mouse visual-cortex MICrONS segment **864691135572530981**, materialization 1300, LOD 3. The final independent neuron is the MICrONS tutorial SWC for segment **864691135122603047**, nucleus **292685**, materialization 661. Their scale is normalized for visual exploration. Thin branches receive a small display thickness adjustment for readability. Their placement over a human head is an artistic scale transition.

Neuro3DModels supplied the visual and research direction. Its Ko-fi store distributes finished animations. Its official [3D model page](https://neuro3dmodels.com/3d-models/) and [Open Collection](https://neuro3dmodels.com/open-collection/) describe anatomical reconstructions, MICrONS sources and CC BY-NC-SA media terms. The runnable meshes in this project are prepared directly from the sources listed in [asset attribution](ASSET-ATTRIBUTION.md), with source identifiers in [asset uses](asset-uses.json) and display transformations in [asset metadata](assets/manifest.json).

## Rebuild

Keep Days 20, 22, 23 and 24 in the neighboring folders. The camera and Vision helper are reused from Days 22 and 24. Run `python3 build.py` to regenerate the TouchDesigner project.

Run `prepare.py` in an environment with NumPy, NiBabel, SciPy, scikit-image, trimesh and fast-simplification to rebuild the model derivatives. It expects the original HCP842 ZIP in `assets/source/` and the MICrONS files in the sibling neuroscience asset library. The source ZIP is locally cached and excluded from Git.

Run `prepare_scanner.py` with NumPy, NiBabel and OpenCV to repack the original Day 19 T1w volume using the verified Day 24 source metadata.

The terminal full-frame filter uses Neuro3DModels **Approach Animation – Action Potentials**, a three-second portrait loop with simulated activity on a MICrONS neuronal reconstruction. The live composite center-crops the video, blends it over the camera image and restores the creator credit lost in the crop. The original clip and the video adaptation are licensed CC BY-NC-SA 4.0. See [the source clip](https://ko-fi.com/s/8e8eed66fc) and [asset attribution](ASSET-ATTRIBUTION.md).

The right-hand dial now uses discrete 18-degree detents. Each clockwise detent advances one anatomy stage; a counterclockwise detent returns one stage. Transitions ease briefly between stages. Hand loss or a fist resets the partial-turn accumulator without changing the selected stage.

In the brain/subcortex stage, the cortical hemispheres separate laterally as translucent shells. Turning the head progressively opens and fades them, revealing the colored subcortical anatomy. Internal structures retain their registered positions. The skull stage restores the original shell alignment. This is an exploded educational display.

## Two-hand MRI scanner

Showing both hands pauses the anatomy dial and cellular reveal and preserves their selected state. Spread the thumbs and index fingers to form a four-corner glass window. The glass pane follows the fingertips and has refracted edges and a soft reflection. A scan line moves with the pane while the MRI image stays aligned to the head. Move the pane vertically relative to the head to scan all 229 coronal slices of the MNI152 T1w volume, spaced 1 mm apart. The window displays the current slice number. Returning to one hand restores the previous anatomy selection and resumes the existing controls. The overlay uses a reference MRI volume. Atlas provenance is in assets/scanner-mri.json.
