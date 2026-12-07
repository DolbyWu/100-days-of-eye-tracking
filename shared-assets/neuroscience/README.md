# Shared neuroscience assets

Use this catalog before gathering materials for a new Day project. It covers human anatomy at the scale of the brain, eye and visual pathways, plus microscope and connectomics material at the scale of cells and synapses. [Catalog](catalog.json) · [Source and access notes](sources.md) · [License notices](licenses/README.md)

## Find and prepare an asset

Run these commands from the repository root with Python 3.9 or newer. Search, info, download, validation and attribution use the standard library. Use Python 3.11 or 3.12 for the processing dependencies.

```bash
python3 shared-assets/neuroscience/asset.py search neuron
python3 shared-assets/neuroscience/asset.py search visual-pathway
python3 shared-assets/neuroscience/asset.py list --category mri
python3 shared-assets/neuroscience/asset.py info day20-chiasm
python3 shared-assets/neuroscience/asset.py download microns-v661-example-skeleton
python3 shared-assets/neuroscience/asset.py validate
```

```bash
python3 -m venv shared-assets/neuroscience/.venv
source shared-assets/neuroscience/.venv/bin/activate
python -m pip install -r shared-assets/neuroscience/requirements.txt

python shared-assets/neuroscience/asset.py prepare mni152-2009c-t1w --target touchdesigner --axis coronal --step 8
python shared-assets/neuroscience/asset.py prepare day20-chiasm --target blender --points 10000
python shared-assets/neuroscience/asset.py prepare microns-v661-example-skeleton --target unity
python shared-assets/neuroscience/asset.py preview rat-cortex-microglia-confocal
```

Each prepared directory includes attribution and metadata with coordinates, source fingerprints and display transformations. Choose a fresh `--output` to regenerate without overwriting an existing derivative. Add `--json` to search or list for machine-readable results.

## Processing formats

| Input | Output and use |
| --- | --- |
| Triangle OBJ, STL, PLY and GLB | OBJ for TouchDesigner and GLB for Blender or a Unity project with a glTF importer. The standalone converter also exports STL and triangle PLY. Optional `--faces` decimates geometry. `--points` adds a sampled PLY in the unified CLI and supports CSV or XYZ in the standalone converter. `--normalize` writes the display transform in a JSON sidecar. |
| SWC, seven-column CSV, node JSON and MICrONS meshwork HDF5 | The skeleton tool exports SWC, CSV or JSON with parent links and unbranched paths between branch points and tips. Provide `h5py` to extract a stored HDF5 skeleton. Catalog SWC preparation produces node and edge tables and a graph. Blender and Unity targets add a GLB tube display. |
| NIfTI, single regular DICOM series and monochrome TIFF stacks | 16-bit PNG sections, float32 NPZ volume, NIfTI where an affine exists. TouchDesigner also receives packed texture pages capped at 1280 pixels per side when slices fit. Unity also receives a little-endian display R16 volume and dimensions. Use `--frame` for a 4D NIfTI. The display image orientation and voxel-to-world matrix are recorded. The PNG textures are for presentation. |
| MICrONS synapse excerpt | PLY points, original CSV rows and native coordinate metadata. Source identifiers are exact text in the CSV. Use the dedicated meshwork extractor to obtain a bounded excerpt. |
| PNG, JPEG, TIFF and MP4 | Preview PNG. Multichannel monochrome TIFF defaults to channel 0, selectable with `asset.py preview ID --frame N`. MP4 requires `ffmpeg` on PATH. The animation example generates MP4 with FFmpeg and libx264. |

Standalone utilities support their own `--help`. They include `scripts/convert_mesh.py`, `scripts/convert_skeleton.py`, `scripts/process_mri.py`, `scripts/generate_preview.py`, `scripts/validate_catalog.py`, `scripts/search_assets.py`, and `scripts/download_asset.py`. The optional meshwork extractor needs `h5py` in the separate environment.

FBX, EXR, multi-frame DICOM, MRtrix MIF/TCK, Neuroglancer precomputed blocks, and NWB are referred to their native tools. Frame extraction and PNG atlases preserve voxel samples and orientation metadata. Full atlas registration, DICOM gantry corrections, streamline inference and morphology extraction directly from raw EM are outside this pipeline. For a DICOM series, use a flat directory of one regular series and provide any required pydicom decoder for its compression.

## Project integration

Use `asset.py info ID` to find an existing repo-relative file or cached download. New days can reference that shared data and use a generated derivative when their runtime needs a specific format. Keep source coordinate space, units, species, source revision and consent or access conditions in any project-specific derivative.

From the repository root, replace the example directory with your own Day folder:

```bash
python3 shared-assets/neuroscience/asset.py attribute --day days/025-your-project mni152-2009c-t1w day20-chiasm
python3 shared-assets/neuroscience/asset.py attribute --day days/025-your-project
```

The first command creates `asset-uses.json` and `ASSET-ATTRIBUTION.md`. Edit each manifest entry's `use` to describe your transformations and run the second command to refresh the attribution.

[Eight interactive examples and the TouchDesigner input recipe](examples/README.md) cover Neon gaze, fixation, screen AOIs, blink, trajectories, hand controls and mouse and keyboard substitutes. The examples label simulated pulse animations separately from recordings and reconstructed anatomy.

## Register a new asset

1. Find the original release and its per-asset license. Record verified commercial and redistribution terms, citations, species, source version and coordinate system. Use null for unknown values.
2. Add a unique catalog ID. Use `local` for an existing repository file or small explicitly licensed sample. Use `http` for a verified HTTPS file with exact size and SHA-256. Use `manual` or `reference` when access requires official tooling, authentication, item-level review or a large remote dataset.
3. Preserve raw originals in the local cache or use existing repo assets in place. Store derivatives in `processed/` and previews in `previews/`. The cache and generated directories are gitignored. Reserve Git LFS for a demonstrated need and the repository's agreed storage budget.
4. Run validation and add the source to [sources.md](sources.md) when useful. Validation checks catalog requirements, local file fingerprints and cached files that exist. Downloads enforce a 32 MiB single-file limit and validate bytes before installing into the cache.

Run `python -m unittest discover -s shared-assets/neuroscience/tests -v` from the repository root to check the catalog, converters and interaction adapter.
