using System;
using UnityEngine;

namespace RotationGaze
{
    public sealed partial class Station
    {
        private void ToggleReference()
        {
            viewingReference = !viewingReference;
            body.gameObject.SetActive(!viewingReference);
            if (viewingReference)
            {
                if (reference == null) reference = new ReferencePanel(this);
                reference.Show();
            }
            else reference?.Hide();
        }

        private sealed class ReferencePanel
        {
            [Serializable] private sealed class Volume { public Slice[] views; }
            [Serializable] private sealed class Slice { public string id, edge; public float rasMm; public bool hasOverlay; }
            private readonly Station app;
            private readonly Volume volume;
            private RectTransform layout;
            private string plane = "axial";
            private int level = 1;
            private bool showLabels = true, showModel;
            private ReferenceModels models;

            public ReferencePanel(Station app)
            {
                this.app = app;
                var index = Resources.Load<TextAsset>("Imaging/index");
                if (index != null) volume = JsonUtility.FromJson<Volume>(index.text);
            }

            public void Hide()
            {
                if (layout != null) layout.gameObject.SetActive(false);
                if (models != null) models.Active = false;
            }

            public void Show()
            {
                if (layout != null)
                {
                    layout.gameObject.SetActive(false);
                    Destroy(layout.gameObject);
                }
                if (models != null) models.Active = showModel;
                layout = RectAt(app.desk, "Anatomy reference", 0, 0, Width, Height);
                app.Segment(layout, 36, 143, 875, 663);
                app.Segment(layout, 931, 143, 393, 663);
                app.TextAt(layout, showModel ? "Anatomical models" : "Registered structural MRI",
                    57, 166, 771, 47, 30, Ink, true);
                app.Bar(layout, 58, 220, 831, 526, Well);
                if (showModel)
                {
                    if (models == null) models = app.gameObject.AddComponent<ReferenceModels>();
                    models.Active = true;
                    var shown = app.RawAt(layout, 84, 245, 776, 468);
                    shown.texture = models.View;
                    app.ButtonAt(layout, "Brain surfaces", 952, 270, 351, 44, () => models.Select(false));
                    app.ButtonAt(layout, "Eyes and visual pathway", 952, 323, 351, 44, () => models.Select(true));
                    app.ButtonAt(layout, "Rotate left", 952, 388, 170, 43, () => models.Rotate(-25));
                    app.ButtonAt(layout, "Rotate right", 1133, 388, 170, 43, () => models.Rotate(25));
                    app.TextAt(layout, "Z-Anatomy surfaces are shown in their own reference frame. The Day 019 brain surfaces share the CerebrA label grid.",
                        952, 451, 347, 125, 18, Quiet);
                }
                else
                {
                    string id = plane + "-" + level;
                    var scan = Resources.Load<Texture2D>("Imaging/" + id);
                    Slice slice = volume?.views == null ? null : Array.Find(volume.views, s => s.id == id);
                    if (scan != null && slice != null)
                    {
                        const float height = 493;
                        float width = scan.width * height / scan.height;
                        float x = 473 - width * .5f;
                        app.RawAt(layout, x, 235, width, height).texture = scan;
                        if (showLabels)
                        {
                            foreach (string side in new[] { "-left", "-right" })
                            {
                                var labels = Resources.Load<Texture2D>("Imaging/" + id + side);
                                if (labels != null) app.RawAt(layout, x, 235, width, height).texture = labels;
                            }
                        }
                        string[] edges = slice.edge.Split('/');
                        app.TextAt(layout, edges[0], x - 38, 466, 30, 29, 19, Ink, true, TextAnchor.MiddleCenter);
                        app.TextAt(layout, edges[1], x + width + 8, 466, 30, 29, 19, Ink, true, TextAnchor.MiddleCenter);
                        app.TextAt(layout, edges[2], 463, 227, 20, 28, 19, Ink, true, TextAnchor.MiddleCenter);
                        app.TextAt(layout, $"{plane.ToUpperInvariant()}   /   {slice.rasMm:+0;-0;0} mm RAS   /   ICBM152 T1",
                            58, 765, 823, 25, 15, Quiet, true);
                    }
                    else app.TextAt(layout, "MRI unavailable", 92, 431, 777, 62, 25, Ink, true, TextAnchor.MiddleCenter);
                    app.ButtonAt(layout, "Sagittal", 952, 272, 111, 42, () => Plane("sagittal"), 14);
                    app.ButtonAt(layout, "Coronal", 1070, 272, 111, 42, () => Plane("coronal"), 14);
                    app.ButtonAt(layout, "Axial", 1188, 272, 111, 42, () => Plane("axial"), 14);
                    app.ButtonAt(layout, "Previous slice", 952, 324, 170, 42, () => Step(-1), 14);
                    app.ButtonAt(layout, "Next slice", 1133, 324, 170, 42, () => Step(1), 14);
                    app.ButtonAt(layout, showLabels ? "Hide CerebrA labels" : "Show CerebrA labels", 952, 380, 351, 44,
                        () => { showLabels = !showLabels; Show(); });
                    app.TextAt(layout, slice?.hasOverlay == false && showLabels ? "No pericalcarine label intersects this slice." :
                        "Pericalcarine CerebrA labels appear in gold (left) and cyan (right).",
                        952, 447, 344, 94, 18, Quiet);
                }
                app.TextAt(layout, "100 Days of Eye Tracking", 952, 173, 351, 39, 23, Ink, true);
                app.TextAt(layout, "DAY 019   /   ATLAS ALIGNMENT", 952, 227, 353, 25, 14, Aqua, true);
                app.TextAt(layout, "Supporting anatomy reference. MRI, models and labels depict a template. This view does not link to a participant's live signals.",
                    952, 598, 348, 98, 17, Quiet);
                app.ButtonAt(layout, showModel ? "View MRI" : "View 3D anatomy", 952, 711, 351, 34,
                    () => { showModel = !showModel; Show(); });
                app.ButtonAt(layout, "Back to observation", 952, 754, 351, 34, app.ToggleReference);
            }

            private void Plane(string value) { plane = value; level = 1; Show(); }
            private void Step(int direction) { level = (level + direction + 3) % 3; Show(); }
        }
    }

    public sealed class ReferenceModels : MonoBehaviour
    {
        private const int Layer = 24;
        private GameObject rig;
        private Transform surfaces;
        private Camera cameraView;
        private Vector3 center;
        private float distance, angle;
        public RenderTexture View { get; private set; }
        public bool Active { set { if (cameraView != null) cameraView.enabled = value; } }

        private void Awake()
        {
            rig = new GameObject("Anatomical reference stage");
            rig.transform.SetParent(transform);
            rig.transform.position = new Vector3(100, 100, 100);
            surfaces = new GameObject("Meshes").transform;
            surfaces.SetParent(rig.transform, false);
            cameraView = new GameObject("Reference camera", typeof(Camera)).GetComponent<Camera>();
            cameraView.transform.SetParent(rig.transform);
            cameraView.cullingMask = 1 << Layer;
            cameraView.stereoTargetEye = StereoTargetEyeMask.None;
            cameraView.clearFlags = CameraClearFlags.SolidColor;
            cameraView.backgroundColor = Station.Well;
            cameraView.nearClipPlane = .01f;
            cameraView.fieldOfView = 37;
            View = new RenderTexture(800, 480, 24) { name = "Anatomy turntable" };
            cameraView.targetTexture = View;
            var light = new GameObject("Reference key light", typeof(Light)).GetComponent<Light>();
            light.transform.SetParent(rig.transform);
            light.transform.rotation = Quaternion.Euler(55, -28, 0);
            light.type = LightType.Directional;
            light.intensity = 1.5f;
            light.cullingMask = 1 << Layer;
            Select(false);
        }

        public void Select(bool eyes)
        {
            foreach (Transform child in surfaces) { child.gameObject.SetActive(false); Destroy(child.gameObject); }
            string[] keys = eyes ? new[] { "z-eye-L", "z-eye-R", "z-chiasm", "z-tract-L", "z-tract-R" } :
                new[] { "atlas-brain-L", "atlas-brain-R" };
            var bounds = new Bounds();
            bool ready = false;
            foreach (string key in keys)
            {
                var mesh = Resources.Load<GameObject>("Models/" + key);
                if (mesh == null) continue;
                var item = Instantiate(mesh, surfaces, false);
                foreach (var piece in item.GetComponentsInChildren<Transform>()) piece.gameObject.layer = Layer;
                foreach (var renderer in item.GetComponentsInChildren<Renderer>())
                {
                    var material = Resources.Load<Material>(key.Contains("chiasm") ? "Pathway" : "Anatomy");
                    if (material != null) renderer.sharedMaterial = material;
                    if (ready) bounds.Encapsulate(renderer.bounds); else { bounds = renderer.bounds; ready = true; }
                }
            }
            if (!ready) return;
            center = bounds.center;
            distance = bounds.size.magnitude * 1.34f;
            cameraView.farClipPlane = distance * 6;
            angle = eyes ? 182 : 149;
            Rotate(0);
        }

        public void Rotate(float step)
        {
            angle += step;
            Quaternion q = Quaternion.Euler(28, angle, 0);
            cameraView.transform.SetPositionAndRotation(center - q * Vector3.forward * distance, q);
        }

        private void OnDestroy()
        {
            if (View == null) return;
            View.Release();
            Destroy(View);
        }
    }
}

