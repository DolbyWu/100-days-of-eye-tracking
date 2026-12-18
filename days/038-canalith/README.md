# Day 038 · Epley Maneuver Illustration

[![Bilateral canal simulation](cover.png)](media/follow.mp4)

## Run on a Mac

Run `./setup-mac.sh`, launch Motion Ears and open `Day38-Follow.toe` in TouchDesigner 2025.33230. Enter Perform mode and face forward. RESET sets a new center and clears the session. Tracking runs independently of music playback. Start with live head tracking. Select LEFT or RIGHT to choose the illustrated ear. Raise your left hand to start. Each step has three actions. Follow the moving white dot toward the gold dots for the active action. First adjust your left thumb–index gap for Y rotation, then your right gap for X rotation. Only the active hand needs to be visible. Finally show both hands and adjust their relative height for Z roll. LEVEL means even hands. R UP and L UP indicate which hand to raise. Hold each match for 0.48 seconds until LOCKED appears. You can relax that hand afterward. Lost tracking clears only the active hold timer. WAIT marks an upcoming action. The mint outline shows the target pose. The skull flashes green for 0.6 seconds before the next step. After SIT UP, wait for SETTLING to change to IN UTRICLE and COMPLETE. The highlighted sequence is TURN HEAD, LIE BACK, TURN ACROSS, ROLL TO SIDE and SIT UP. The small body diagram follows all three axes. Use LIVE or RESET to return to head tracking. AUTO plays the example. HEAD arms a small turn to trigger scripted playback. LIVE restores tracking. The gold timeline also supports mouse scrubbing. AUDIO controls the optional musical layer.

The live Mac camera is mirrored under the head. The recording includes your camera and Neon panel. The example video omits both for privacy. The five postures follow the [Johns Hopkins overview](https://www.hopkinsmedicine.org/health/treatment-tests-and-therapies/home-epley-maneuver) with shortened timing and simplified motion.

The purple loop represents the posterior canal. The moving gold cluster illustrates free particles returning to the utricle. Path, virtual head angles, and timing are artistic choices. This is an interactive illustration only. It cannot detect particles, identify the affected ear, teach a clinical maneuver or assess treatment success. [Mayo Clinic overview](https://www.mayoclinic.org/diseases-conditions/vertigo/diagnosis-treatment/drc-20370060).
 REC and STOP write the composite with stereo audio. The demo movie is intentionally silent.

The head label shows AIRPODS when fresh worn-side motion is available, CAMERA for Apple Vision face angles, or WAITING. The V38 helper writes to ~/Library/Caches/day38-motion.json. Actual pitch availability and camera angle precision depend on hardware and face visibility. The lower-left panel displays live grayscale Neon eye-camera video, including blinks. Start Companion on the same network with eye video enabled. The helper uses pupil-labs-realtime-api and FFmpeg. Use only your own device on the network or set Eyeurl manually. REC includes the eye video. The demo contains no eye-camera footage.

Gravity projected onto the modeled canal nudges a damped particle cluster along the scripted route. This is an illustrative constraint, not a physical prediction. The colored loops illustrate horizontal and paired oblique canal responses. Fluid displacement uses damped angle changes, and the central particles respond to tilt and available acceleration. The drawing is schematic. Neither the response nor VOR gain is measured. [Background on vestibulo-ocular pathways](https://www.ncbi.nlm.nih.gov/books/NBK542281/).

Run `python3 build.py` to rebuild, `python3 verify_axes.py` for a simulated capture and `python3 verify_input.py` to check live input status.

## Sources and credits

- [Day 018](../018-blink-to-slice/) supplies the project base and [anatomical meshes](../018-blink-to-slice/assets/README.md). Derived models and anatomical renders use the applicable [share-alike terms](assets/License.txt). The [MRI](assets/mri/LICENSE) is a public reference template. The added central routes and outer-ear connectors are schematic.
- [EDM Detection Mode by Kevin MacLeod](music/CREDITS.txt), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The soundtrack is optional. The gesture demo is silent.
- [KEMAR measurements](music/KEMAR.txt) by Bill Gardner and Keith Martin, MIT Media Laboratory. The two ear responses are interpolated by direction.
- This project builds on [Day 036](../036-hearing-brain/) and uses a separate motion helper cache. See [pods-control](https://github.com/raulgg/pods-control) for the placement property mapping.

