using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR;
using UnityEngine.XR.Management;

namespace RotationGaze
{
    public sealed class HeadsetView : MonoBehaviour
    {
        public const int CueLayer = 27;
        private readonly List<XRDisplaySubsystem> displays = new List<XRDisplaySubsystem>();
        private Camera view;
        private Transform cue;
        private bool initializedHere, starting;
        private bool cueRequested, cueAnchored;
        private Vector3 cuePosition;
        public bool Running { get; private set; }
        public bool Tracked { get; private set; }
        public bool PositionTracked { get; private set; }
        public bool CueAnchored => cueAnchored;
        public bool CueVisible => cue != null && cue.gameObject.activeSelf;
        public Vector3 CuePoint => cuePosition;
        public Quaternion Pose { get; private set; } = Quaternion.identity;
        public string Status { get; private set; } = "Quest Link inactive";

        private void Awake()
        {
            view = GetComponent<Camera>();
            // While OpenXR is idle the Game view can also render this camera as mono.
            // Let the operator camera draw over it without changing headset output.
            view.depth = -1f;
            view.enabled = false;
        }

        private void Start()
        {
            if (Application.platform == RuntimePlatform.Android || Arg.Has("-quest")) Connect();
        }

        public void Connect()
        {
            if (Running || starting) return;
            StartCoroutine(StartOpenXR());
        }

        private IEnumerator StartOpenXR()
        {
            var manager = XRGeneralSettings.Instance?.Manager;
            if (manager == null) { Status = "OpenXR settings missing"; yield break; }
            starting = true;
            Status = "Starting OpenXR";
            if (manager.activeLoader == null)
            {
                yield return manager.InitializeLoader();
                if (manager.activeLoader == null)
                {
                    starting = false;
                    Status = "OpenXR runtime unavailable";
                    yield break;
                }
                manager.StartSubsystems();
                initializedHere = true;
            }
            starting = false;
            Running = true;
            view.enabled = true;
            SubsystemManager.GetSubsystems(displays);
            foreach (var display in displays) display.SetPreferredMirrorBlitMode(XRMirrorViewBlitMode.None);
            Status = "OpenXR running · waiting for head pose";
            var dot = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            dot.name = "Room-fixed white fixation dot";
            dot.layer = CueLayer;
            dot.transform.localScale = Vector3.one * .020f;
            var material = Resources.Load<Material>("Cue");
            if (material != null) dot.GetComponent<Renderer>().sharedMaterial = material;
            dot.SetActive(false);
            cue = dot.transform;
            ApplyCue();
        }

        private void OnEnable() => Application.onBeforeRender += Track;
        private void OnDisable() => Application.onBeforeRender -= Track;
        private void Update() => Track();

        private void Track()
        {
            if (!Running) return;
            var device = InputDevices.GetDeviceAtXRNode(XRNode.CenterEye);
            bool tracked = device.isValid && (device.TryGetFeatureValue(CommonUsages.isTracked, out bool present) ? present :
                device.TryGetFeatureValue(CommonUsages.trackingState, out InputTrackingState state) &&
                (state & InputTrackingState.Rotation) != 0);
            Tracked = tracked && ReadPose(device);
            if (!Tracked) PositionTracked = false;
            Status = Tracked ? "Quest / OpenXR · pose valid" : "OpenXR running · head pose unavailable";
            if (Tracked && PositionTracked) AnchorOnce(ref cueAnchored, ref cuePosition, transform.position, transform.forward);
            ApplyCue();
        }

        private bool ReadPose(InputDevice device)
        {
            if (!device.TryGetFeatureValue(CommonUsages.centerEyeRotation, out var rotation) &&
                !device.TryGetFeatureValue(CommonUsages.deviceRotation, out rotation)) return false;
            transform.localRotation = rotation;
            Pose = rotation;
            PositionTracked = device.TryGetFeatureValue(CommonUsages.centerEyePosition, out var position) ||
                device.TryGetFeatureValue(CommonUsages.devicePosition, out position);
            if (PositionTracked) transform.localPosition = position;
            return true;
        }

        public void SetCue(bool active)
        {
            cueRequested = active;
            ApplyCue();
        }

        private void ApplyCue()
        {
            if (cue == null) return;
            if (cueAnchored) cue.position = cuePosition;
            bool visible = cueRequested && cueAnchored;
            if (cue.gameObject.activeSelf != visible) cue.gameObject.SetActive(visible);
        }

        public static void AnchorOnce(ref bool anchored, ref Vector3 point, Vector3 eye, Vector3 forwards)
        {
            if (anchored) return;
            point = eye + forwards.normalized * 3f;
            anchored = true;
        }

        private void OnDestroy()
        {
            if (cue != null) Destroy(cue.gameObject);
            if (!initializedHere) return;
            var manager = XRGeneralSettings.Instance?.Manager;
            manager?.StopSubsystems();
            manager?.DeinitializeLoader();
        }
    }

    internal static class Arg
    {
        public static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;
        public static string Get(string name)
        {
            var args = Environment.GetCommandLineArgs();
            int position = Array.IndexOf(args, name);
            return position >= 0 && position + 1 < args.Length ? args[position + 1] : null;
        }
    }
}

