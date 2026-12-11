# StudyForrest gaze comparison

This panel scores three within-viewer encoding models against the same held-out BOLD samples from the StudyForrest audiovisual experiment. The source recordings are the phase-2 movie sessions. The published visual features replace access to the exact movie frames in this run. The models use regularized linear regression, and the companion TRIBE v2 player has its own prediction track.

## Inputs and alignment

- [StudyForrest phase-2 release](https://github.com/psychoinformatics-de/studyforrest-data-phase2) and [acquisition paper](https://www.nature.com/articles/sdata201692) provide the real eye recordings, 2-second scanner grid and per-subject frame events. The presentation clock uses the published 100 ms DVI delay. Each run is aligned separately.
- The [Shen aggregate derivative](https://github.com/psychoinformatics-de/studyforrest-data-aggregate/tree/9f0f805d39506f89aabbb51bee831799b1f37136) supplies measured BOLD by parcel. The released derivative regresses head-motion covariates and detrends each run. Match its header by parcel ID, as some subjects lack a parcel.
- [Published frame-wise visuals](https://github.com/psychoinformatics-de/studyforrest-data-confoundsannotation) and [shot cuts](https://github.com/psychoinformatics-de/studyforrest-data-phase2/tree/master/code/stimulus/movie) supply spatial pHash bits, brightness, adjacent-frame difference and shot timings. Features are averaged or summarized in scanner TR bins using the actual presented frame IDs. There are no audio features.
- The parcel centroids are from the derivative's original Shen volume. The anatomical names describe largest overlap with FSL's [Harvard–Oxford and cerebellar reference atlases](https://fsl.fmrib.ox.ac.uk/fsl/docs/other/datasets.html). Use the Shen parcel ID for exact identification.

## Fit and scoring

- Conditions use visual features alone, the same features plus synchronized gaze, and the same features plus gaze from 60 seconds earlier in that run. Gaze covariates are x/y position, x/y spread and log speed. The shifted condition preserves the recorded eye dynamics. All three conditions are matched on rows with sufficient recorded eye coverage in the aligned and shifted windows, without wraparound.
- Per-participant ridge models use features from 4, 6 and 8 seconds before each BOLD sample, by TR start. The same candidate ridge strengths are selected separately for each condition via leave-one-run-out validation on runs 1–6. Scaling and regularization selection happen inside those folds. Runs 7–8 are held out and scored separately.
- The displayed value is Pearson correlation averaged over the two held-out runs and then the included participants. An asterisk requires aligned gaze to beat both the video baseline and the shifted control, using one-sided paired participant sign flips, an intersection–union test, and Benjamini–Hochberg correction over eligible parcels. The displayed interval is a descriptive paired bootstrap interval for aligned minus video. People with any run below 120 matched TRs and parcels with fewer than 10 matched people are excluded. The output records the counts and selected penalties.
- Results apply to the tested movie, model and measured participants. Eye movements can track stimulus features that the baseline misses. A better score does not establish a causal effect of gaze or measure any current viewer's brain.

## Recorded result

The dashboard highlights the right intracalcarine cortex (Shen parcel 53). Across 13 participants, held-out Pearson r was 0.155 with frame features, 0.406 with synchronized gaze added, and 0.158 with shifted gaze added. The displayed parcel is one example. The full [aggregate results](studyforrest_comparison.json) include every tested parcel and the analysis settings. Individual BOLD traces are omitted from the public bundle.

## Reproduce

Run these commands from the Day 34 directory with Python 3.12 and NumPy, SciPy, pandas and NiBabel. Use a data directory outside this repository.

~~~sh
python research/studyforrest/fetch_inputs.py /data/studyforrest
python research/studyforrest/prepare_aligned.py /data/studyforrest
python research/studyforrest/verify_aligned.py /data/studyforrest
~~~

Download the five per-segment visual TSVs (`brmean`, `brlr`, `brud`, `normdiff`, and `phash`) from the pinned [visual annotations directory](https://github.com/psychoinformatics-de/studyforrest-data-confoundsannotation/tree/7a1c44edf0f91bfedb56af7ec2acd0041feb5e00/annotation/visual). Put them together under `/data/studyforrest/visual`. The Phase 2 checkout made by the fetch script already contains the matching shot cuts. The packaged [parcel label map](parcel_labels.json) links the integer Shen IDs to atlas annotations.

~~~sh
python research/studyforrest/run_comparison.py \
  --aligned /data/studyforrest/aligned.npz \
  --events /data/studyforrest/openneuro \
  --frames /data/studyforrest/visual \
  --cuts /data/studyforrest/phase2/code/stimulus/movie \
  --labels research/studyforrest/parcel_labels.json \
  --output /data/studyforrest/studyforrest-local.json
~~~

The local analysis export includes a single participant example trace for diagnostic use. Read the public aggregate result for the headline figures and selected penalties. To regenerate the parcel label map, use `label_parcels.py` with the original Shen 2 mm volume and matching FSL atlases described by the script. [Shen aggregation repository](https://github.com/psychoinformatics-de/studyforrest-data-aggregate/tree/9f0f805d39506f89aabbb51bee831799b1f37136) · [FSL atlases](https://fsl.fmrib.ox.ac.uk/fsl/docs/other/datasets.html)

Open `touchdesigner/Day34-Media-Brain.toe` and select StudyForrest on the dashboard's public fMRI evidence card for the shifted-gaze control and corrected q-value.
