using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace RotationGaze
{
    public sealed class ReflexAnatomy : MonoBehaviour
    {
        private const int Layer = 25;
        private static readonly Vector3 CameraOffset = new Vector3(2.18f, .56f, 3.80f);
        private Transform turn, leftEye, rightEye;
        private Camera anatomyCamera;
        private Material translucentBone, pathwayMaterial;
        private readonly List<Bone> bones = new List<Bone>();
        private Vector3 cameraTarget;
        private Renderer[] stem;
        private Bounds stemBounds;
        private readonly Vector3[] tissueSites = new Vector3[6];
        private MaterialPropertyBlock glow, pathAppearance;
        private readonly LineRenderer[][] paths = new LineRenderer[2][];
        private readonly float[] pathStrength = new float[2];
        private readonly float[] opacitySteps = { .44f, .63f, .26f };
        private int opacity;
        public RenderTexture Image { get; private set; }
        public bool Ready { get; private set; }
        public float SkullOpacity => opacitySteps[opacity];
        internal float Expansion { get; private set; }
        internal int BoneCount => bones.Count;

        [Serializable] private sealed class BoneOffsets { public BoneOffset[] parts; }
        [Serializable] private struct BoneOffset { public string name; public Vector3 offset; }
        private struct Bone
        {
            public Transform node;
            public Vector3 rest, offset;
            public Quaternion rotation;
        }

        private void Awake()
        {
            glow = new MaterialPropertyBlock();
            pathAppearance = new MaterialPropertyBlock();
            var stage = new GameObject("Reflex anatomical stage");
            stage.transform.SetParent(transform, false);
            stage.transform.localPosition = new Vector3(65, 65, 65);
            turn = new GameObject("Head rotation in shared Day 20 coordinates").transform;
            turn.SetParent(stage.transform, false);

            var skull = Resources.Load<Material>("ReflexSkull");
            translucentBone = skull != null ? new Material(skull) : new Material(Shader.Find("RotationGaze/PorousSkull"));
            translucentBone.SetFloat("_BodyOpacity", SkullOpacity);
            bool skullReady = LoadBones();
            bool brainLeft = Load("z-brain-L", Resources.Load<Material>("ReflexBrain")).Length > 0;
            bool brainRight = Load("z-brain-R", Resources.Load<Material>("ReflexBrain")).Length > 0;
            Load("z-cerebellum", Resources.Load<Material>("ReflexCerebellum"));
            stem = Load("z-brainstem", Resources.Load<Material>("ReflexBrainstem"));
            if (stem.Length > 0)
            {
                Bounds bounds = stem[0].bounds;
                foreach (var renderer in stem) bounds.Encapsulate(renderer.bounds);
                stemBounds = new Bounds(turn.InverseTransformPoint(bounds.center), bounds.size);
            }
            leftEye = Eye("L");
            rightEye = Eye("R");
            if (stem.Length > 0 && leftEye != null && rightEye != null)
            {
                LocateTissueOnMesh();
                CreatePathways();
            }

            anatomyCamera = new GameObject("External screen 3D anatomy camera", typeof(Camera)).GetComponent<Camera>();
            anatomyCamera.transform.SetParent(stage.transform, false);
            anatomyCamera.cullingMask = 1 << Layer;
            anatomyCamera.stereoTargetEye = StereoTargetEyeMask.None;
            anatomyCamera.clearFlags = CameraClearFlags.SolidColor;
            anatomyCamera.backgroundColor = new Color32(7, 13, 19, 255);
            anatomyCamera.nearClipPlane = .05f;
            anatomyCamera.farClipPlane = 20f;
            Image = new RenderTexture(996, 898, 24)
                { name = "Independent real-time skull and brain", antiAliasing = 2 };
            anatomyCamera.targetTexture = Image;
            cameraTarget = stage.transform.position + new Vector3(0, -.075f, .02f);
            SetExpansion(0f);

            Light(stage.transform, "Cold skull key", new Vector3(37, 154, 17), new Color(.84f, .94f, 1), 1.26f);
            Light(stage.transform, "Rose fill", new Vector3(8, -115, 0), new Color(.80f, .62f, .81f), .48f);
            Ready = skullReady && brainLeft && brainRight && leftEye != null && rightEye != null;
        }

        private bool LoadBones()
        {
            const string offsetKey = "Models/skull-bone-offsets";
            var layout = Resources.Load<TextAsset>(offsetKey);
            if (layout != null)
            {
                var parts = JsonUtility.FromJson<BoneOffsets>(layout.text)?.parts ?? Array.Empty<BoneOffset>();
                foreach (var part in parts)
                {
                    var node = new GameObject(part.name).transform;
                    node.SetParent(turn, false);
                    Renderer[] pieces = Load("SkullBones/" + part.name, translucentBone, node);
                    if (pieces.Length == 0)
                    {
                        Destroy(node.gameObject);
                        continue;
                    }
                    Bounds bounds = pieces[0].bounds;
                    foreach (var renderer in pieces) bounds.Encapsulate(renderer.bounds);
                    Vector3 offset = part.offset;
                    // Use the imported model's lateral sign after OBJ handedness conversion.
                    offset.x = Mathf.Abs(offset.x) * Mathf.Sign(turn.InverseTransformPoint(bounds.center).x);
                    bones.Add(new Bone { node = node, rest = node.localPosition, rotation = node.localRotation, offset = offset });
                }
                if (parts.Length > 0 && bones.Count == parts.Length) return true;
                foreach (var bone in bones) Destroy(bone.node.gameObject);
                bones.Clear();
            }
            return Load("z-skull", translucentBone).Length > 0;
        }

        public void Reveal(float headYawSpeed)
        {
            float speed = Mathf.Abs(headYawSpeed);
            float target = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(7f, 19f, speed));
            float rate = target > Expansion ? 4.5f : 1.65f;
            float expansion = Mathf.MoveTowards(Expansion, target, Time.unscaledDeltaTime * rate);
            if (expansion != Expansion) SetExpansion(expansion);
        }

        public void ResetMotion()
        {
            SetExpansion(0f);
            ApplyPathStrength(0, 0f);
            ApplyPathStrength(1, 0f);
        }

        private void SetExpansion(float amount)
        {
            Expansion = amount;
            foreach (var bone in bones)
            {
                Vector3 offset = bone.offset;
                float stagger = offset.y < 0f ? .08f : 0f;
                float spread = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(stagger, 1f, amount));
                bone.node.localPosition = bone.rest + Vector3.Scale(offset, new Vector3(.90f, .66f, .64f)) * spread;
                bone.node.localRotation = bone.rotation *
                    Quaternion.Euler(-offset.z * 13f * spread, offset.x * 11f * spread, -offset.x * 16f * spread);
            }
            anatomyCamera.fieldOfView = Mathf.Lerp(30f, 34f, amount);
            anatomyCamera.transform.position = cameraTarget + CameraOffset * Mathf.Lerp(1f, 1.19f, amount);
            anatomyCamera.transform.LookAt(cameraTarget);
        }

        private static void Light(Transform parent, string label, Vector3 euler, Color color, float power)
        {
            var light = new GameObject(label, typeof(Light)).GetComponent<Light>();
            light.transform.SetParent(parent, false);
            light.transform.localEulerAngles = euler;
            light.type = LightType.Directional;
            light.color = color;
            light.intensity = power;
            light.cullingMask = 1 << Layer;
        }

        private Renderer[] Load(string key, Material material, Transform parent = null)
        {
            var model = Resources.Load<GameObject>("Models/" + key);
            if (model == null) { Debug.LogWarning("Model missing: " + key); return System.Array.Empty<Renderer>(); }
            var node = Instantiate(model, parent == null ? turn : parent, false);
            foreach (Transform child in node.GetComponentsInChildren<Transform>()) child.gameObject.layer = Layer;
            var renderers = node.GetComponentsInChildren<Renderer>();
            foreach (var renderer in renderers) if (material != null) renderer.sharedMaterial = material;
            return renderers;
        }

        private Transform Eye(string side)
        {
            var globe = Load("z-eye-" + side, Resources.Load<Material>("ReflexEye"));
            var iris = Load("z-iris-" + side, Resources.Load<Material>("ReflexIris"));
            if (globe.Length == 0 || iris.Length == 0) return null;
            Bounds bounds = globe[0].bounds;
            foreach (var r in globe) bounds.Encapsulate(r.bounds);
            var pivot = new GameObject("Eye pivot · wearer " + side).transform;
            pivot.SetParent(turn, false);
            pivot.position = bounds.center;
            foreach (var renderer in globe) renderer.transform.SetParent(pivot, true);
            foreach (var renderer in iris) renderer.transform.SetParent(pivot, true);
            return pivot;
        }

        public void Pose(Quaternion head, float leftYaw, float leftPitch, float rightYaw, float rightPitch)
        {
            turn.localRotation = head;
            ApplyEye(leftEye, leftYaw, leftPitch);
            ApplyEye(rightEye, rightYaw, rightPitch);
        }

        private static void ApplyEye(Transform node, float yaw, float pitch)
        {
            if (node == null) return;
            node.gameObject.SetActive(!float.IsNaN(yaw));
            if (node.gameObject.activeSelf)
                node.localRotation = Quaternion.Euler(-pitch, yaw, 0);
        }

        public void SetVisible(bool visible) { if (anatomyCamera != null) anatomyCamera.enabled = visible; }

        public void Tissue(float signedTurn, float strength)
        {
            // Regional teaching anchors on the brainstem mesh. They are not segmented nuclei.
            int direction = signedTurn >= 0 ? 0 : 1;
            int region = direction * 3;
            Vector3 extent = stemBounds.extents;
            glow.SetFloat("_ModelStrength", strength);
            glow.SetVector("_VN", Anchor(tissueSites[region], extent.x * .70f));
            glow.SetVector("_VI", Anchor(tissueSites[region + 1], extent.x * .60f));
            glow.SetVector("_III", Anchor(tissueSites[region + 2], extent.x * .55f));
            foreach (var renderer in stem) renderer.SetPropertyBlock(glow);
            for (int i = 0; i < paths.Length; i++)
            {
                float target = i == direction ? strength : 0f;
                ApplyPathStrength(i, Mathf.MoveTowards(pathStrength[i], target, Time.unscaledDeltaTime * 8f));
            }
        }

        private void LocateTissueOnMesh()
        {
            Vector3 c = stemBounds.center;
            Vector3 e = stemBounds.extents;
            var distances = new float[tissueSites.Length];
            var targets = new Vector3[tissueSites.Length];
            for (int i = 0; i < tissueSites.Length; i++) distances[i] = float.PositiveInfinity;
            for (int i = 0; i < 2; i++)
            {
                float side = Mathf.Sign(i == 0 ? rightEye.localPosition.x : leftEye.localPosition.x);
                targets[i * 3] = c + new Vector3(side * .65f * e.x, -.17f * e.y, .88f * e.z);
                targets[i * 3 + 1] = c + new Vector3(-side * .44f * e.x, .25f * e.y, .92f * e.z);
                targets[i * 3 + 2] = c + new Vector3(side * .37f * e.x, .76f * e.y, .68f * e.z);
            }
            Array.Copy(targets, tissueSites, tissueSites.Length);
            foreach (var renderer in stem)
            {
                var mesh = renderer.GetComponent<MeshFilter>()?.sharedMesh;
                if (mesh == null || !mesh.isReadable) continue;
                Matrix4x4 toHead = turn.worldToLocalMatrix * renderer.localToWorldMatrix;
                foreach (Vector3 vertex in mesh.vertices)
                {
                    Vector3 point = toHead.MultiplyPoint3x4(vertex);
                    for (int i = 0; i < targets.Length; i++)
                    {
                        float distance = (point - targets[i]).sqrMagnitude;
                        if (distance >= distances[i]) continue;
                        distances[i] = distance;
                        tissueSites[i] = point;
                    }
                }
            }
        }

        private void CreatePathways()
        {
            var shader = Resources.Load<Shader>("ReflexPathway");
            if (shader == null) return;
            pathwayMaterial = new Material(shader);
            for (int i = 0; i < paths.Length; i++)
            {
                Vector3 vn = tissueSites[i * 3];
                Vector3 vi = tissueSites[i * 3 + 1];
                Vector3 iii = tissueSites[i * 3 + 2];
                Vector3 crossover = Vector3.Lerp(vn, vi, .52f);
                crossover.x = stemBounds.center.x;
                crossover.z += .05f;
                Vector3 oppositeEye = (i == 0 ? leftEye : rightEye).localPosition + new Vector3(0, -.045f, -.095f);
                Vector3 sameEye = (i == 0 ? rightEye : leftEye).localPosition + new Vector3(0, -.045f, -.095f);
                paths[i] = new[] {
                    Path("Vestibular nucleus to opposite VI", .049f, vn, crossover, vi),
                    Path("VI to lateral rectus", .034f, vi, Vector3.Lerp(vi, oppositeEye, .62f) + Vector3.down * .07f, oppositeEye),
                    Path("VI across the MLF to III and medial rectus", .034f, vi,
                        new Vector3(stemBounds.center.x, Mathf.Lerp(vi.y, iii.y, .42f), iii.z + .04f), iii,
                        Vector3.Lerp(iii, sameEye, .60f) + Vector3.up * .055f, sameEye)
                };
            }
        }

        private LineRenderer Path(string name, float width, params Vector3[] knots)
        {
            var line = new GameObject(name, typeof(LineRenderer)).GetComponent<LineRenderer>();
            line.transform.SetParent(turn, false);
            line.gameObject.layer = Layer;
            line.useWorldSpace = false;
            line.sharedMaterial = pathwayMaterial;
            line.widthMultiplier = width;
            line.numCapVertices = 4;
            line.shadowCastingMode = ShadowCastingMode.Off;
            line.receiveShadows = false;
            const int steps = 14;
            line.positionCount = (knots.Length - 1) * steps + 1;
            for (int segment = 0; segment < knots.Length - 1; segment++)
            {
                Vector3 p0 = knots[Mathf.Max(0, segment - 1)], p1 = knots[segment];
                Vector3 p2 = knots[segment + 1], p3 = knots[Mathf.Min(knots.Length - 1, segment + 2)];
                for (int j = 0; j < steps; j++)
                {
                    float t = j / (float)steps;
                    Vector3 point = p1 + .5f * t * ((p2 - p0) + t *
                        ((2 * p0 - 5 * p1 + 4 * p2 - p3) + t * (-p0 + 3 * p1 - 3 * p2 + p3)));
                    line.SetPosition(segment * steps + j, point);
                }
            }
            line.SetPosition(line.positionCount - 1, knots[knots.Length - 1]);
            line.enabled = false;
            return line;
        }

        private void ApplyPathStrength(int direction, float strength)
        {
            pathStrength[direction] = strength;
            if (paths[direction] == null) return;
            for (int i = 0; i < paths[direction].Length; i++)
            {
                var line = paths[direction][i];
                line.enabled = strength > .025f;
                if (!line.enabled) continue;
                pathAppearance.SetFloat("_PathStrength", strength);
                pathAppearance.SetFloat("_TravelDelay", i == 0 ? 0f : .30f);
                line.SetPropertyBlock(pathAppearance);
            }
        }

        internal bool PathCrossesMidline(int direction)
        {
            var line = paths[direction]?[0];
            if (line == null) return false;
            float x = stemBounds.center.x;
            return (line.GetPosition(0).x - x) * (line.GetPosition(line.positionCount - 1).x - x) < 0f;
        }

        internal bool PathVisible(int direction) => paths[direction]?[0].enabled == true;

        private Vector4 Anchor(Vector3 point, float radius)
        {
            Vector3 world = turn.TransformPoint(point);
            return new Vector4(world.x, world.y, world.z, radius);
        }

        public void CycleOpacity()
        {
            opacity = (opacity + 1) % opacitySteps.Length;
            translucentBone.SetFloat("_BodyOpacity", SkullOpacity);
        }

        private void OnDestroy()
        {
            if (Image != null) { Image.Release(); Destroy(Image); }
            if (translucentBone != null) Destroy(translucentBone);
            if (pathwayMaterial != null) Destroy(pathwayMaterial);
        }
    }
}

