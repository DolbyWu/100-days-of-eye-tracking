# Day 019 · Atlas Alignment

![Axial MRI with a CerebrA region overlay](media/alignment-test.png)

Open **Day19-Atlas-Alignment.toe** in TouchDesigner 2025.33230 on macOS.
Choose `/project1/seeing_brain → Slice Mode` and view `out_scan`.
The Day18 eye inset, left archive, hand interaction, dashboard, and double-blink
capture are inherited. **Seeing Brain → Mock** enables synthetic input.
The Neon bridge uses port 9000. Live eye video uses FFmpeg.

MRI and label volumes use the same verified voxel grid and affine. Each paired
3D highlight surface is generated from the same integer CerebrA labels used in
the MRI overlay. The selected plane favors a substantial cross-section of the
strongest captured paired region. Labels use nearest-neighbor resizing. The
overlay uses a colored boundary and translucent fill over the grayscale MRI.

CerebrA supplies anatomical labels. The FEF, V1, IPS and MT/MST channels use
caudal middle frontal, pericalcarine, superior parietal and middle temporal
proxies respectively. These are approximate anatomical illustrations of the
functional channels. LGN and SC have no separate labels in this atlas and are
excluded from the paired 3D display; their existing readouts remain. The skull
and eye models retain their scene placement, with the atlas brain uniformly
scaled and positioned within them. The atlas brain and paired highlights use
the same transform.

Data: [TemplateFlow symmetric ICBM152 2009c and CerebrA](https://github.com/templateflow/tpl-MNI152NLin2009cSym).
The input files and license are in `assets/mri/`. See also the
[CerebrA paper](https://www.nature.com/articles/s41597-020-0557-9).

Build with NumPy, NiBabel and scikit-image using `python3 slice/atlas.py`, then
`python3 slice/build_day19.py ../018-blink-to-slice/Day18-MRI-Activation.toe`.
The runtime uses the included cached slice images and labels with NumPy and
OpenCV. The offline render check uses Pillow in addition to those dependencies
and runs with `python3 slice/check_render.py`.

Neuroscience-informed simulation · Not measured brain activity.

Hold your right hand open and turn your palm over in frame. A stable view
of either side establishes the starting pose. Each subsequent flip advances
one emotion, including the transition from Neutral back to Surprise.
The first gesture selects Surprise when Manual mode is inactive. The sequence
then cycles through Happiness, Sadness, Fear, Anger, Disgust, and Neutral.
The gesture uses the Mac camera hand landmarks and pauses during skull separation.

## References

- Vytal, K., & Hamann, S. (2010). *Neuroimaging support for discrete neural correlates of basic emotions: A voxel-based meta-analysis*. Journal of Cognitive Neuroscience. The project draws on this analysis for happiness, sadness, fear, anger, and disgust. [DOI: 10.1162/jocn.2009.21366](https://doi.org/10.1162/jocn.2009.21366)
- Saarimäki, H., et al. (2018). *Distributed affective space represents multiple emotion categories across the human brain*. Social Cognitive and Affective Neuroscience. The guided imagery and fMRI study informs the project's surprise visualization. [DOI: 10.1093/scan/nsy018](https://doi.org/10.1093/scan/nsy018)
- Kragel, P. A., & LaBar, K. S. (2015). *Multivariate neural biomarkers of emotional states are categorically distinct*. Social Cognitive and Affective Neuroscience. This music- and film-evoked fMRI study informs the broader visual concept. Its seven experimental categories differ from the project's gesture menu. [DOI: 10.1093/scan/nsv032](https://doi.org/10.1093/scan/nsv032)
- Manera, A. L., et al. (2020). *CerebrA, registration and manual label correction of Mindboggle-101 atlas for MNI-ICBM152 template*. Scientific Data. The atlas provides the matching anatomical labels for the 3D highlights and MRI overlays. [DOI: 10.1038/s41597-020-0557-9](https://doi.org/10.1038/s41597-020-0557-9)
