# Brain point cloud

`brain_cloud.npz` samples the left and right cerebral hemisphere meshes from
Day 19's `assets/atlas_meshes`. That project extracted the hemisphere surfaces
from the CerebrA anatomical labels on the MNI152 2009c symmetric group template
and excluded the cerebellum and brainstem. The point cloud retains the main
connected surface of each hemisphere, restores RAS axes and samples the faces
by area. It provides an anatomical display surface for the point cloud effect.
The Tiny feature distribution on the cloud is a visual mapping.

CerebrA by Ana Manera, Mahsa Dadar, Vladimir Fonov and D. Louis Collins (2020).
[G-Node release, CC0 1.0](https://doi.org/10.12751/g-node.be5e62) ·
[Methods paper](https://doi.org/10.1038/s41597-020-0557-9).

[ICBM 152 Nonlinear atlases 2009](https://www.bic.mni.mcgill.ca/ServicesAtlases/ICBM152NLin2009)
Copyright (C) 1993–2004 Louis Collins, McConnell Brain Imaging Centre, Montreal
Neurological Institute, McGill University. Permission to use, copy, modify,
and distribute this software and its documentation for any purpose and without
fee is hereby granted, provided that the above copyright notice appear in all
copies. The authors and McGill University make no representations about the
suitability of this software for any purpose. It is provided “as is” without
express or implied warranty. The authors are not responsible for any data loss,
equipment damage, property loss, or injury to subjects or patients resulting
from the use or misuse of this software package.

## Head and denser cortex layers

`head_layers.npz` adds 24,000 samples of the same CerebrA hemisphere meshes.
Each added sample takes the display feature of the nearest original point
in its hemisphere. The original 18,000 samples and the three probe feature
sets retain their existing assignments.

The 10,000 points on the head outline sample the approximate FreeSurfer
`fsaverage` scalp triangulation supplied by MNE-Python as
`mne/data/fsaverage/fsaverage-head.fif`. The sampled copy uses the head's RAS
millimeter coordinates as an approximate MNI152 placement, applies the same
Day 19 scene transform and cortex normalization, and trims the lower neck.
This is a display fit of two group templates.

[MNE average-head documentation](https://nmr.mgh.harvard.edu/mne/0.14/manual/gui/analyze.html#working-with-the-average-brain) ·
[MNE-Python license](https://github.com/mne-tools/mne-python/blob/main/LICENSE.txt) ·
[FreeSurfer source license](https://surfer.nmr.mgh.harvard.edu/fswiki/FreeSurferSoftwareLicense).
Source file from MNE-Python 1.13.2, SHA-256
`b28eb40828f71b9f2255b4bafcdfdcca7b4dcd9c0e56781a46dddc3c14afdbf2`.

The redistributed head point cloud is a modified sampling of the FreeSurfer surface. See the [FreeSurfer license reproduced with this project](../licenses/FreeSurfer-LICENSE.txt).
