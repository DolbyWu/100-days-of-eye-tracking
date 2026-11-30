# Day 020 · Visual Pathways

Open [Day20-MRI-Insert.toe](Day20-MRI-Insert.toe) in TouchDesigner 2025.33230
on macOS. Select `/project1/seeing_brain` and open **Visual Pathways**.
View `out_scan`. Use the existing [Neon bridge](../012-gaze-fluid/) on OSC
port 9000. FFmpeg decodes the scene stream once. The two eye previews use
copies of that single front-facing camera.

The project can derive the scene stream from the existing Neon eye-video
address. If needed, paste the bridge's **Scene RTSP** address into **Neon
Scene RTSP URL**. Enable macOS camera access to use hand tracking.

Open your left hand to reveal five labels. Pinch a fingertip dot with your
right thumb and index finger, pull out the MRI, then release it inside the
brain outline. The MRI slides into the brain and the yellow pathway
highlight and field masks update together. The scene holds the skull pose
while the menu or insertion is active. Choose **Intact** to clear the effect.
**Mask Opacity** controls the black overlay. **Perceptual Echo** is a separate
artistic mode inspired by research on hallucinations.

## Five lesion cards

| Illustrative site | Simulated field pattern |
| --- | --- |
| Left central visual pathway | Central scotoma in the left eye |
| Optic chiasm | Temporal half of each eye, on opposite sides on screen |
| Right optic tract | Left hemifield in both eyes |
| Right Meyer loop | Left upper quadrant in both eyes |
| Right parietal optic radiation | Left lower quadrant in both eyes |

The patterns are teaching examples. A central scotoma can have multiple
causes. The MRI comes from a public anatomical template. Yellow markers locate
illustrative sites approximately. The reconstructed pathway fibers are
schematic. The scene uses black to make field loss visible. It does not measure
brain activity, diagnose an individual, or reproduce their subjective vision.

- [Clinical assessment of visual fields and localization](https://www.ncbi.nlm.nih.gov/books/NBK220/)
- [MRI and visual field loss in chiasmal compression](https://doi.org/10.1097/WNO.0000000000000763)
- [Zhang et al., 904 cases of homonymous hemianopia](https://doi.org/10.1212/01.wnl.0000203913.12088.93)
- [Yogarajah et al., Meyer loop, tractography and visual field deficits](https://doi.org/10.1093/brain/awp114)
- [Wong and Sharpe, occipital MRI and perimetry](https://doi.org/10.1001/archopht.117.2.208)
- [Waters et al., visual hallucinations across conditions](https://doi.org/10.1093/schbul/sbu036)
- [Opportunities and limitations of gaze-contingent visual field simulation](https://pmc.ncbi.nlm.nih.gov/articles/PMC10790882/)

The [Human visual pathway illustration](https://commons.wikimedia.org/wiki/File:Human_visual_pathway.svg)
is by Miquel Perello Nieto, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The original SVG and Wikimedia rasterization are bundled. Day20 renders the
original with transparency and overlays video and highlights separately.
See [anatomical asset credits](assets/README.md) and
[TemplateFlow CerebrA and ICBM152 data](https://github.com/templateflow/tpl-MNI152NLin2009cSym).

To regenerate the schematic meshes and package the project, run
`python3 vision/pathway_geometry.py` and
`python3 vision/package.py ../019-atlas-alignment/Day19-Atlas-Alignment.toe`
from this directory. The tools require NumPy and the specified TouchDesigner
build. Runtime Python uses NumPy and OpenCV. Run
`python3 -m unittest discover -s tests` for automated checks.
