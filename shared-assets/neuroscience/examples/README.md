# Interaction examples

From the repository root, install the dependencies in the library README and run:

```bash
python shared-assets/neuroscience/examples/serve_demo.py
```

Open the printed local URL. The launcher fetches a single pinned MICrONS SWC if needed and builds the demo in the ignored cache. The browser examples use mouse, click, keyboard and a spread control to replay interaction ideas. They load an ICBM152 T1 template, anatomical teaching surfaces and one mouse visual cortex reconstruction. Use `--build-only` to prepare the files without starting the server.

| Example | Browser interaction | TouchDesigner mapping |
| --- | --- | --- |
| Anatomical region selection | Hold the pointer over a hemisphere AOI. | Use `aoi` to switch material on the left/right Day 20 geometry. Replace the sample two-way screen partition with calibrated region polygons when needed. |
| Blink-triggered signals | Click or press Space to animate a simulated pulse. | Use `blink` or `pulse_age` to drive a Timer CHOP or an animated emissive ramp along an edge. The bundled MP4 is a simulated pulse on an anatomical reconstruction. |
| Branch highlighting | Move near a projected mouse neuron branch. | Project skeleton vertices to the gaze surface, use point-to-polyline distance and color the winning branch ID from `skeleton.json`. |
| Skeleton exploration | Drag to orbit and scroll to zoom. | Drive a Camera COMP from a trackball or hand mapper. Import `nodes.csv` and `edges.csv` for branch selection. |
| Brain rotation and exploded views | Drag horizontally and set the spread slider. | Use `yaw_degrees` and `explode` from hand CHOP channels, applying spread to both aligned meshes. |
| MRI slice extraction | Move horizontally and click or press Space. | Use `slice_index` to index an image sequence or atlas tile. Map the index through the volume sidecar to label the actual plane. |
| Macro-to-micro navigation | Click to switch from a human brain view to a mouse neuron. | Use a Switch TOP or COMP between stages. Identify both species. The interaction crosses scales and specimens for illustration. |
| Handheld-style exploration | Use arrow keys and Space to collect landmarks. | Use a low-resolution Render TOP, nearest filtering and a branch or anatomical map for checkpoints. |

## Live TouchDesigner input

1. Start the project’s [Day 23 Neon surface bridge](../../../days/023-unfolding-neural-film/README.md) with its calibration layout and put its AprilTags on the actual display being tracked. Add an OSC In CHOP named `neon`. Point it to the same OSC port as the bridge.
2. Add a Script DAT and place the following two lines in its callbacks DAT. Use the absolute path to this examples directory.

   ```python
   import sys
   sys.path.insert(0, '/absolute/path/to/shared-assets/neuroscience/examples')
   from touchdesigner_callbacks import onCook
   ```

3. Cook the Script DAT continuously from your render/Execute DAT. The callback reads mapped `gx` and `gy`, surface validity, timestamps and a monotonically increasing blink counter. It converts bottom-up OSC gaze into top-down display coordinates. Optionally supply a CHOP called `hand_controls` with `yaw` in degrees and `spread` from 0 through 1 from your hand tracker.
4. Parse the Script DAT text with `json.loads(op('your_script_dat').text)`. Connect the fields above to your operators. The callback supplies a short mapped trajectory, an interaction fixation and a screen AOI. Use the browser demo to exercise the visual mappings without hardware.

The sample fixation rule uses a short radius and dwell threshold for artwork. The pulse, bloom and other visual responses are authored mappings. MICrONS calcium imaging is a separate scientific dataset.
