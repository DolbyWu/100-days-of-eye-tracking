# The Seeing Brain — Blink to Slice

Every blink captures a moment of seeing.

## Objective
Extend the existing TouchDesigner project, not redesign it:
https://github.com/DolbyWu/100-days-of-eye-tracking/tree/main/days/016-seeing-brain

Preserve the transparent skull, brain anatomy, regional emission, neural particles, hand controls, dashboard, camera composition and live Neon OSC pipeline. Add an independent Slice Mode compatible with existing gaze events and future saccade and emotion modes. Work in a new day folder; never overwrite Day 016.

## Interaction
- Each new native blink event captures one brain cross-section with the regional activation values immediately before the blink.
- Start with coronal slices. Animate the captured slice sliding forward out of the head and into a chronological floating archive. The live brain continues responding to gaze.
- Each successive blink advances the slice plane by an adjustable step. Allow manual depth adjustment and axial/sagittal orientation as optional controls.
- Preserve the captured colors and intensities independently of subsequent live activity. Show slice index and timestamp. Keep the existing visual style.
- Add Slice Mode, Depth, Step, Orientation, Max Slices, Manual Capture and Clear Archive controls. Default to a bounded archive of 24 slices, configurable. Retain existing hand gestures; optional slice manipulation must not interfere with them.

## Anatomy and open resources
- Existing aligned Z-Anatomy OBJ meshes and `assets/manifest.json`: use these first.
- BrainProject: https://github.com/itayinbarr/brainproject — candidate for finer regional anatomy.
- NiiVue: https://github.com/niivue/niivue — reference for volumetric slicing and overlays.
- BigBrain: https://bigbrainproject.org/maps-and-models.html — optional histological volume for a later version.
- Verify asset availability, licenses, affine transforms, orientation and coordinate spaces before importing. Do not assume the existing normalized Z-Anatomy scene is registered to MNI152 or BigBrain.

## Implementation
1. Inspect `The-Seeing-Brain.toe`, `src/signals.py`, `config/activation.json`, `touchdesigner/features.py`, `touchdesigner/build_network.py`, and `docs/validation.md`. Reuse the existing OSC port 9000 and cumulative `blink` counter.
2. Add a slice-capture module. Cache the last valid pre-blink regional emission state (including hemisphere, effective gain and manual emission if available) before the existing blink-triggered brainstem pulse. On a new blink counter increment, freeze that state and the plane position, orientation, source timestamp and active mode. Do not capture on initial connection, counter reset, duplicate packets or stale/invalid cached data. If multiple events are missed, do not fabricate intermediate snapshots.
3. Generate a true cross-section from aligned anatomical geometry using mesh-plane intersections and filled contours where valid. For non-watertight meshes, show verified contours rather than inventing tissue interiors. A clipping plane alone does not create a filled cross-section. Precompute/cache slices if needed for performance. Alternatively, sample a registered MRI volume and regional label volume at the same plane; preserve the affine and use nearest-neighbor sampling for labels.
4. Apply the frozen regional emission values only to the structures intersecting that plane. Do not use a screenshot of the entire brain as a slice. Keep unlit anatomy visible. Preserve the existing amber glow and translucent aesthetic.
5. Add a separate slice render branch and composite it into the existing output. Use Geometry COMPs or textured planes with independent transforms for the extraction animation and archive. Do not disrupt the existing three-pass render, hand input, growth layer or recording.
6. Store slice metadata as JSON and optionally export PNG images. Include capture timestamp, plane, depth, region values, mode and anatomical source. Limit GPU memory with a bounded archive.

## Validation
- Test with existing mock mode and manual capture before connecting Neon.
- One blink increment produces one capture; duplicate packets and session resets produce none.
- Captured activation stays unchanged while live activation changes; the blink pulse does not overwrite the captured state.
- Check anatomical orientation and slice alignment in front, lateral and superior views. Test empty intersections and missing assets.
- Confirm the original gaze, hand controls, dashboard and movie recording still work. Test on the existing macOS TouchDesigner setup and document actual performance.

## Deliverables
A new runnable `.toe`, reproducible build scripts, slice module, tests and a short README with launch instructions. Keep Day 016 intact. If registration or volume data is unavailable, deliver the native mesh contour version first and report the limitation.

## Scientific disclosure
Display: “Neuroscience-informed simulation · Not measured brain activity.”

The blink is an artistic capture trigger, not an MRI acquisition. Regional light represents the existing literature-informed visualization, not measured neural activation. A temporal archive may contain different anatomical depths; it is not a simultaneous volumetric scan. Do not claim clinical or diagnostic validity.
