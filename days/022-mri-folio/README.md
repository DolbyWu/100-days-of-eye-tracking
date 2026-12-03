# Day 022 · Skull Cycle and MRI Folio

## Skull Cycle

Open `Day22-Skull-Cycle.toe` and view `/project1/seeing_brain/out_scan` or use **F1**. This TouchDesigner study starts on the Mac camera. The model comes from the skull asset in the [published Day20 Visual Pathways project](https://github.com/DolbyWu/100-days-of-eye-tracking/tree/main/days/020-visual-pathways).

- Make a fist to assemble the oversized skull over the tracked face.
- Open one hand to disperse the skull into particles. Make a fist again to assemble it.
- Bring the thumb and index finger of either hand to the skull outline. A small ring marks the grip point. Pinch, move that hand, then open the fingers to leave a solid skull at the drop location in the camera image.
- Once placed, the skull switches to the original Day20 polygon mesh at full opacity. Open your left palm to reveal the translucent skull, brain, eyes, and visual pathways. Close your left hand to restore the opaque mesh.
- After placement, increase or decrease the gap between the right thumb and index finger to rotate through a full turn around the Y axis. Tap the fingertips together and immediately reopen them to toggle **ROTATE HOLD**. The skull stays anchored at its placement point. **Reset to Face** clears the position and the mask.
- Press both palms together briefly to clear the MRI study and return the particle skull to your tracked face. Lower your hands before making the next gesture.

On `seeing_brain → Skull Cycle`, adjust **Head Coverage**, **Head Offset X/Y**, **Mask Opacity**, and **Particle Spread**. The default coverage is 1.30 and the opening skull mask defaults to 91 percent opacity. **Form Skull** and **Dissolve Skull** are manual controls. The placed skull is anchored to the camera image, so calibration uses the Mac camera view.

### When the Brain Distorts Reality

The upper-left inset displays Neon eye-camera video. Under **Perception**, leave **Neon Eye RTSP** blank to use the existing Neon Bridge Companion setting or `neon.local`. Enter an explicit eye RTSP URL to select a different Companion. The reader uses the installed TD-Neon companion Python environment and falls back to FFmpeg.

The upper-right **Simulated Symptom** panel appears as the MRI card unfolds. It names the visual effect, lists the brain regions highlighted by the atlas, and credits the related research. It stays visible once the card is inserted.

Once the skull is parked, open your left hand to show the five fingertip labels. The open left palm pauses rotation and routes the right hand to MRI selection. Close the menu to return to the previous rotation setting. Pinch a label with your right hand and stretch the yellow strand. The text scrolls within the line as it grows. Pull roughly the distance from wrist to middle knuckle and hold briefly to unfold the MRI card, which shows the full title. **MRI Pull Distance** under **Perception** adjusts that reach. Keep pinching, move the card to the brain, and release when its outline turns yellow. The lower-right card shows the MRI slice and 3D brain side by side with the study citation underneath. Both views share the palette and anatomy labels used by the main skull. The perception effects use the Mac camera. **Self-Face Distortion** follows the tracked face. **Clear Study** returns to the reference view while keeping the skull in position. **Study Card** also provides direct preview.

The five studies illustrate visual phenomena discussed in schizophrenia research. The image effects are artistic simulations, and the colored annotations show atlas proxies for the networks studied. The MRI cards use a structural reference template. Each card and its corresponding 3D mesh use the same CerebrA parcel labels.

| Finger | Study | Atlas annotation |
| --- | --- | --- |
| Thumb | Visual Fragmentation | Lateral occipital and superior parietal parcels represent regions that showed increased activity alongside poorer contour integration in the study. [Silverstein et al.](https://doi.org/10.1016/j.neuropsychologia.2015.07.003) |
| Index | Contrast Fade | Pericalcarine cortex as a proxy for early visual responses to contrast and spatial frequency. [Martínez et al.](https://doi.org/10.1523/JNEUROSCI.1852-08.2008) |
| Middle | Motion Trails | Middle temporal parcels as a proxy for motion-sensitive MT+. The video treatment uses delayed live frames. [Martínez et al.](https://doi.org/10.1176/appi.ajp.2018.18010072) |
| Ring | Depth-Cue Conflict | Pericalcarine and lateral occipital parcels illustrate two of the visual areas in a hollow-mask study that modeled connectivity across a wider network, including the intraparietal sulcus. The video treatment sets luminance-based layers against each other. [Dima et al.](https://doi.org/10.1016/j.neuroimage.2009.03.033) |
| Little | Self-Face Distortion | The amygdala and lingual parcel illustrate the related amygdala–visual cortex connection studied in visual hallucinations. The lingual parcel is an anatomical proxy in the artwork. The live effect draws on interviews about changes in own-face perception. [Ford et al.](https://doi.org/10.1093/schbul/sbu031) · [Keane et al.](https://doi.org/10.3389/fpsyt.2018.00069) |

The Day21 **Micropsia** study remains available in the manual **Study Card** menu. Its occipital and parietal overlays draw on a single-child fMRI study during an episode of micropsia. [Brumm et al.](https://doi.org/10.1016/j.jaapos.2010.03.007)

### Visual references

- **Changes in self-face perception.** Keane and colleagues included changes in the appearance of one's own face and changes in perceived color in their interview study. The project interprets altered self-face perception through local deformation, soft color separation, and brief edge shifts. The anatomy beside it depicts related atlas parcels from a separate group study on visual hallucinations. [Keane et al., 2018](https://doi.org/10.3389/fpsyt.2018.00069) · [Ford et al., 2015](https://doi.org/10.1093/schbul/sbu031)
- **Visual fragmentation.** Subtle bends and local softening illustrate difficulty grouping contours in an experimental task. [Silverstein et al., 2015](https://doi.org/10.1016/j.neuropsychologia.2015.07.003)
- **Contrast Fade.** A light veil compresses contrasts and spreads existing camera highlights. The bloom is a design interpretation of altered brightness and contrast perception. [Phillipson & Harris, questionnaire study](https://doi.org/10.1017/S0033291700005092) · [James Turrell, *Lunette*](https://www.guggenheim.org/artwork/4090)
- **Words and lived experience.** Susan Aldworth’s *Dreaming Voices* uses the spoken words of two participating artists. Oxford’s Health Experiences Research Group also records one participant seeing letters on signs as messages. [*Reassembling the Self*](https://susanaldworth.com/exhibitions/reassembling-the-self-2012/) · [Healthtalk interviews](https://hexi.ox.ac.uk/mental-health-ethnic-minority-experiences/hallucinations-delusions)

Build the skull project with `python3 skull_cycle/build.py`. It uses native render operators and materials from the published Day20 project at commit `0cc7f4d`. Clone the repository to keep Day20 beside Day22 for the original meshes. The Day21 micropsia assets are included under `assets/micropsia`. Regenerate the five study cards and meshes with `python3 reality/prepare.py` using the Day19 template and atlas. The prepared skull points and Apple Vision helper are included with the project.

## MRI Folio study

A head-tracked TouchDesigner piece that uses the Day20 skull and MRI reference template. The bone surface curls away into dust and leaves a brain made of 23 axial MRI films.

## Play

Open `Day22-MRI-Folio.toe` in TouchDesigner 2025.33230 on macOS. View the output at `/project1/seeing_brain/out_scan` or press **F1** for Perform Mode. On `seeing_brain`, the **MRI Folio** page includes **Source**, **Head Fit**, **Head Offset X/Y**, **Skull Opacity**, **MRI Layer Spacing**, **Particle Spread**, **Dissolve Skull**, and **Reset Skull**.

1. Face the Mac camera until the skull fits over your face. Translation and scale follow the eye landmarks, with approximate yaw, pitch and roll from Apple Vision. The default skull opacity is 94 percent.
2. Open one palm for a moment. The bone surfels detach in successive folds and float away. The grayscale film stack appears after the dust clears.
3. Bring the thumb and index finger to the visible edge of a layer and pinch. Pull sideways. Open the fingers outside the stack to leave the film floating. Pinch the floating film and release near its original layer to return it.
4. Use **Reset Skull** to start again. **Dissolve Skull** triggers the transition manually when a face is tracked. **Demo Loop** plays the sequence on a studio background with scripted gestures.

The webcam and gesture landmarks use the same mirrored crop. Head tracking uses the most prominent visible face and estimates its pose from a single camera. The Swift Vision helper processes frames locally. The project expects permission for the Mac camera and works without Neon.

## Assets and build

- The surfels are area-weighted samples of Day20’s `assets/meshes/skull.obj`, with interpolated normals. The source skull attribution is in Day20’s `assets/manifest.json` and `assets/License.txt`.
- The axial pages use ICBM152 2009c reference MRI and CerebrA anatomical masks from Day20. Each continuous grayscale film follows its anatomical outline and includes a visible acetate edge. A pulled sheet displays its grayscale atlas texture and slice index. The atlas licence is in `assets/MRI-LICENSE.txt`. [Template and atlas](https://github.com/templateflow/tpl-MNI152NLin2009cSym)
- `folio/track.swift` extends Day20’s Vision byte-stream approach to return face and hand landmarks together. [Apple Vision](https://developer.apple.com/documentation/vision/vndetectfacelandmarksrequest)

The packaged project contains the TouchDesigner callbacks and loads the adjacent prepared asset and macOS helper. Rebuild with NumPy, OpenCV, Swift, and TouchDesigner’s macOS command-line tools. Keep Day20 next to Day22 when regenerating.

```sh
python3 folio/prepare_assets.py
swiftc -O folio/track.swift -o folio/track
python3 folio/build.py
python3 -m unittest discover -s tests
```
