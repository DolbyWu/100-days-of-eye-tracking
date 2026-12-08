using System;
using System.Collections;
using System.IO;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace RotationGaze
{
    public sealed partial class Station : MonoBehaviour
    {
        private const int Width = 1360, Height = 900;
        internal static readonly Color32 Ion = new Color32(11, 17, 20, 255);
        internal static readonly Color32 Panel = new Color32(19, 29, 33, 255);
        internal static readonly Color32 Well = new Color32(11, 24, 28, 255);
        internal static readonly Color32 Border = new Color32(46, 63, 67, 255);
        internal static readonly Color32 Lime = new Color32(223, 240, 158, 255);
        internal static readonly Color32 Aqua = new Color32(134, 223, 213, 255);
        internal static readonly Color32 Ink = new Color32(232, 241, 236, 255);
        internal static readonly Color32 Quiet = new Color32(153, 178, 176, 255);
        internal static readonly Color32 Rose = new Color32(241, 154, 145, 255);

        private TMP_FontAsset font;
        private RectTransform desk, body;
        private TMP_Text sourceText, headText, neonText, videoText, syncText, stageText, recordText, cueText,
            leftName, rightName, feedbackText, leftBlank, rightBlank;
        private Image simButton, liveButton, captureButton, cueButton;
        private RawImage eyeA, eyeB;
        private HeadsetView headset;
        private Simulation sim;
        private NeonInput neon;
        private NeonSettings config;
        private EyeVideo video;
        private TrialRecorder recording;
        private readonly HeadSignal head = new HeadSignal();
        private RunMode mode;
        private TrialStage stage;
        private EyeReading lastEye;
        private double screenNow, nextVideo, nextTrace, simStart, eyeSeen = -1;
        private int cameraOrder;
        private bool showCue, viewingReference, seedPreview;
        private string directory, configStatus = "", videoStatus = "", lastOutput, feedback = "";
        private double secondsSimulated;
        private ReferencePanel reference;

        private void Start()
        {
            Application.targetFrameRate = 60;
            font = Resources.Load<TMP_FontAsset>("Fonts & Materials/LiberationSans SDF");
            headset = FindFirstObjectByType<HeadsetView>();
            directory = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
            sim = new Simulation();
            CreateDesk();
            ChangeMode(Arg.Has("-live") ? RunMode.Live : RunMode.Simulation);
            string shots = Arg.Get("-stationShots");
            if (!string.IsNullOrEmpty(shots)) StartCoroutine(VerifyAndCapture(shots));
            else if (Arg.Has("-probe")) StartCoroutine(RunProbe());
        }

        private void CreateDesk()
        {
            var cam = Camera.main;
            var canvasObject = new GameObject("Operator display", typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler),
                typeof(GraphicRaycaster));
            canvasObject.layer = 5;
            var canvas = canvasObject.GetComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceCamera;
            canvas.worldCamera = cam;
            canvas.planeDistance = 2;
            canvas.pixelPerfect = false;
            var scaler = canvasObject.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(Width, Height);
            scaler.screenMatchMode = CanvasScaler.ScreenMatchMode.Expand;
            var events = new GameObject("Operator input");
            events.AddComponent<UnityEngine.EventSystems.EventSystem>();
            events.AddComponent<UnityEngine.EventSystems.StandaloneInputModule>();
            desk = RectAt(canvasObject.GetComponent<RectTransform>(), "Dashboard", 0, 0, Width, Height);
            desk.anchorMin = desk.anchorMax = new Vector2(.5f, .5f);
            desk.anchoredPosition = new Vector2(-Width / 2f, Height / 2f);
            var fill = RectAt(canvasObject.GetComponent<RectTransform>(), "Window background", 0, 0, 0, 0);
            fill.anchorMin = Vector2.zero; fill.anchorMax = Vector2.one; fill.sizeDelta = Vector2.zero;
            fill.SetAsFirstSibling();
            var image = fill.gameObject.AddComponent<Image>(); image.color = Ion; image.raycastTarget = false;
            Bar(desk, 36, 32, 39, 39, Lime);
            Bar(desk, 45, 41, 21, 21, Ion);
            Bar(desk, 51, 47, 9, 9, Lime);
            TextAt(desk, "The Invisible Reflex", 88, 25, 650, 64, 44, Ink, true);
            TextAt(desk, "SEATED ROTATION  /  OBSERVATION", 90, 83, 556, 24, 15, Quiet, true);
            simButton = ButtonAt(desk, "Simulation", 865, 37, 145, 45, () => ChangeMode(RunMode.Simulation));
            liveButton = ButtonAt(desk, "Live Neon", 1020, 37, 138, 45, () => ChangeMode(RunMode.Live));
            ButtonAt(desk, "Reference", 1168, 37, 156, 45, ToggleReference);
            Bar(desk, 36, 117, 1288, 1, Border);
            body = RectAt(desk, "Observation", 0, 0, Width, Height);

            BuildObservation();
        }

        private static RectTransform RectAt(RectTransform parent, string name, float x, float y, float w, float h)
        {
            var rect = new GameObject(name, typeof(RectTransform)).GetComponent<RectTransform>();
            rect.gameObject.layer = 5;
            rect.SetParent(parent, false);
            rect.anchorMax = rect.anchorMin = rect.pivot = new Vector2(0, 1);
            rect.anchoredPosition = new Vector2(x, -y);
            rect.sizeDelta = new Vector2(w, h);
            return rect;
        }

        private Image Bar(RectTransform parent, float x, float y, float w, float h, Color color)
        {
            var image = RectAt(parent, "Panel", x, y, w, h).gameObject.AddComponent<Image>();
            image.raycastTarget = false;
            image.color = color;
            return image;
        }

        private RawImage RawAt(RectTransform parent, float x, float y, float w, float h)
        {
            var image = RectAt(parent, "Eye video frame", x, y, w, h).gameObject.AddComponent<RawImage>();
            image.raycastTarget = false;
            return image;
        }

        private void Segment(RectTransform parent, float x, float y, float w, float h)
        {
            Bar(parent, x, y, w, h, Border);
            Bar(parent, x + 1, y + 1, w - 2, h - 2, Panel);
        }

        private TMP_Text TextAt(RectTransform parent, string value, float x, float y, float w, float h, int size, Color color,
            bool bold = false, TextAnchor align = TextAnchor.UpperLeft)
        {
            var label = RectAt(parent, value, x, y, w, h).gameObject.AddComponent<TextMeshProUGUI>();
            label.font = font;
            label.fontSize = size;
            label.color = color;
            label.alignment = align switch
            {
                TextAnchor.UpperRight => TextAlignmentOptions.TopRight,
                TextAnchor.UpperCenter => TextAlignmentOptions.Top,
                TextAnchor.MiddleCenter => TextAlignmentOptions.Center,
                _ => TextAlignmentOptions.TopLeft
            };
            label.fontStyle = bold ? FontStyles.Bold : FontStyles.Normal;
            label.textWrappingMode = TextWrappingModes.Normal;
            label.overflowMode = TextOverflowModes.Truncate;
            label.raycastTarget = false;
            label.text = value;
            return label;
        }

        private Image ButtonAt(RectTransform parent, string label, float x, float y, float w, float h, Action action, int size = 16)
        {
            var area = RectAt(parent, label, x, y, w, h);
            var face = area.gameObject.AddComponent<Image>();
            face.color = Border;
            var button = area.gameObject.AddComponent<Button>();
            button.targetGraphic = face;
            button.navigation = new Navigation { mode = Navigation.Mode.None };
            button.onClick.AddListener(() => action());
            TextAt(area, label, 4, 0, w - 8, h, size, Ink, true, TextAnchor.MiddleCenter);
            return face;
        }

        private void ChangeMode(RunMode next)
        {
            if (recording != null) { feedback = "Stop recording before changing the data source."; return; }
            mode = next;
            reference?.Hide();
            viewingReference = false;
            body.gameObject.SetActive(true);
            neon?.Dispose(); neon = null;
            video?.Dispose(); video = null;
            eyeSeen = -1;
            lastEye = default;
            simStart = MonoTime.Now;
            nextTrace = nextVideo = 0;
            ResetObservation();
            head.SetSimulationZero(0);
            stage = TrialStage.Baseline;
            cameraOrder = 0;
            feedback = "";
            configStatus = "";
            videoStatus = "";
            showCue = next == RunMode.Live;
            seedPreview = next == RunMode.Simulation;
            headset.SetCue(showCue);
            reflexAnatomy.SetVisible(true);
            if (next == RunMode.Live) StartLive();
            simButton.color = next == RunMode.Simulation ? new Color32(75, 97, 65, 255) : Border;
            liveButton.color = next == RunMode.Live ? new Color32(49, 91, 83, 255) : Border;
        }

        private void StartLive()
        {
            if (Application.isEditor) headset.Connect();
            string folder = Arg.Get("-neonConfig") ?? Path.Combine(directory, "NeonConfig");
            string path = Path.Combine(folder, "neon-study.json");
            try
            {
                if (!File.Exists(path))
                {
                    configStatus = "Neon config missing";
                    feedback = "Copy the example config to NeonConfig, then reopen Live Neon.";
                    return;
                }
                config = JsonUtility.FromJson<NeonSettings>(File.ReadAllText(path));
                if (config == null || !config.enabled) { configStatus = "Neon input disabled in config"; return; }
                if (!config.HasEndpoint) { configStatus = "Set Companion IPv4 and ports"; return; }
                neon = new NeonInput(config, folder);
                cameraOrder = string.Equals(config.firstEye, "left", StringComparison.OrdinalIgnoreCase) ? 1 :
                    string.Equals(config.firstEye, "right", StringComparison.OrdinalIgnoreCase) ? 2 : 0;
                if (!config.showEyeVideo) { videoStatus = "Eye video disabled in config"; return; }
                string decoder = EyeVideo.ResolveExecutable(Arg.Get("-decoder") ?? config.decoderPath, directory);
                if (decoder == null && !string.IsNullOrWhiteSpace(config.mediaFfmpegExecutable))
                    decoder = EyeVideo.ResolveExecutable(config.mediaFfmpegExecutable, directory);
                if (decoder == null) { videoStatus = "FFmpeg not found"; return; }
                string url = $"rtsp://{config.companionIp}:{config.rtspPort}/?camera=eyes";
                video = new EyeVideo(decoder, url, transport: config.eyeVideoTransport);
            }
            catch (Exception ex)
            {
                configStatus = "Config error · " + ex.GetType().Name;
                UnityEngine.Debug.LogWarning("[RotationGaze] " + configStatus);
            }
        }

        private void Update()
        {
            if (pupilPlot == null) return;
            screenNow = MonoTime.Now;
            try { PlotAndRecord(); }
            catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException)
            {
                StopRecording();
                feedback = "Recording stopped because the output folder could not be written.";
            }
            RefreshInterface();
            if (Input.GetKeyDown(KeyCode.Space)) ToggleRecording();
            if (Input.GetKeyDown(KeyCode.Alpha1)) Mark(TrialStage.Baseline);
            if (Input.GetKeyDown(KeyCode.Alpha2)) Mark(TrialStage.Turning);
            if (Input.GetKeyDown(KeyCode.Alpha3)) Mark(TrialStage.Recovery);
            if (Input.GetKeyDown(KeyCode.Z)) ZeroHead();
            if (Input.GetKeyDown(KeyCode.C)) ZeroEyeBars();
            if (Input.GetKeyDown(KeyCode.T)) ToggleCue();
        }

        private void PlotAndRecord()
        {
            if (mode == RunMode.Simulation)
            {
                if (seedPreview) { simStart = screenNow; SeedSimulation(); seedPreview = false; }
                secondsSimulated = screenNow - simStart + 12;
                SimObservation(secondsSimulated, out float motion, out _, out _, out _);
                head.UpdateSimulation(motion, screenNow);
                if (screenNow >= nextTrace)
                {
                    var reading = SimReading(secondsSimulated, screenNow);
                    lastEye = reading;
                    eyeSeen = screenNow;
                    recording?.Eye(reading);
                }
            }
            else
            {
                bool tracked = headset.Tracked;
                head.Update(headset.Pose, screenNow, tracked);
                if (tracked)
                {
                    if (!hasPoseZero) { poseZero = headset.Pose; hasPoseZero = true; }
                    headHistory.Add(screenNow, headset.Pose);
                }
                else if (headWasTracked) headHistory.Reset();
                headWasTracked = tracked;
                if (neon != null)
                {
                    int budget = 1024;
                    while (budget-- > 0 && neon.Read(out var reading))
                    {
                        recording?.Eye(reading);
                        if (screenNow - reading.received > .4) continue;
                        lastEye = reading;
                        eyeSeen = screenNow;
                        ObserveEye(reading);
                    }
                }
            }

            bool fresh = eyeSeen >= 0 && screenNow - eyeSeen < .23 && lastEye.worn;
            UpdateObservationPose(fresh);
            if (screenNow >= nextGraph)
            {
                nextGraph = screenNow + .035;
                pupilPlot.Add(screenNow, fresh ? ValidPupil(lastEye.pupilL) : float.NaN,
                    fresh ? ValidPupil(lastEye.pupilR) : float.NaN);
                gazePlot.Add(screenNow, fresh && lastEye.valid ? lastEye.pixels.x : float.NaN,
                    fresh && lastEye.valid ? lastEye.pixels.y : float.NaN);
                pupilPlot.Show(screenNow);
                gazePlot.Show(screenNow);
                UpdateAxisLabels();
            }
            if (screenNow < nextTrace) return;
            nextTrace = screenNow + .033;
            Quaternion current = mode == RunMode.Simulation ? Quaternion.Euler(0, head.Yaw, 0) : headset.Pose;
            recording?.Head(screenNow, head.Available, head.Yaw, head.Velocity, current);
            recording?.Flush(screenNow);
        }

        private void RefreshInterface()
        {
            bool simulated = mode == RunMode.Simulation;
            bool eyeFresh = screenNow - eyeSeen < .23 && eyeSeen >= 0 && lastEye.worn;
            bool irVisible = false;
            if (simulated)
            {
                if (screenNow >= nextVideo)
                {
                    nextVideo = screenNow + .055;
                    sim.UpdateImage(lastEye.yaw, secondsSimulated);
                }
                eyeA.texture = eyeB.texture = sim.Pair;
                irVisible = true;
            }
            else if (video != null)
            {
                irVisible = video.Refresh(screenNow);
                eyeA.texture = eyeB.texture = video.Texture;
            }
            eyeA.enabled = eyeB.enabled = irVisible;
            leftBlank.enabled = rightBlank.enabled = !irVisible;
            int order = simulated ? (cameraOrder == 2 ? 2 : 1) : cameraOrder;
            eyeA.uvRect = order == 2 ? new Rect(.5f, 0, .5f, 1) : new Rect(0, 0, .5f, 1);
            eyeB.uvRect = order == 2 ? new Rect(0, 0, .5f, 1) : new Rect(.5f, 0, .5f, 1);
            leftName.text = order == 0 ? "FEED FRAME A" : "LEFT EYE";
            rightName.text = order == 0 ? "FEED FRAME B" : "RIGHT EYE";
            string v = video != null ? (irVisible ? "Live IR preview · variable decoder delay" : video.Status) : videoStatus;
            videoText.text = simulated ? "Illustrative video · generated in Unity" : string.IsNullOrEmpty(v) ? "Eye video waiting" : v;
            sourceText.text = simulated ? "SYNTHETIC REPLAY" : irVisible ? "NEON IR VIDEO" : "LIVE MODE";
            float left = eyeFresh && (simulated || lastEye.axisLeftValid) ? leftYaw : float.NaN;
            float right = eyeFresh && (simulated || lastEye.axisRightValid) ? rightYaw : float.NaN;
            float heading = head.Available ? head.Yaw : float.NaN;
            bands.Set(heading, left, right);
            headText.text = Needle(heading);
            poseInput.text = simulated ? "HEAD" : "QUEST POSE";
            leftAngle.text = Needle(left);
            rightAngle.text = Needle(right);
            axesStatus.text = simulated ? "SIMULATED  /  INDEPENDENT EYES"
                : !eyeFresh ? "WAITING FOR WORN EYE STATE"
                : !eyeZeroL.Ready && !eyeZeroR.Ready ? "HOLD ON WHITE DOT TO ZERO"
                : neon?.Calibrated == true ? "HEAD-RELATIVE EYE ANGLES" : "NEON FRAME  /  NEUTRAL RELATIVE";
            string EyeSize(float value) => float.IsNaN(value) ? "—" : value.ToString("0.00");
            pupilNumbers.text = eyeFresh ? "L " + EyeSize(ValidPupil(lastEye.pupilL)) + "    R " + EyeSize(ValidPupil(lastEye.pupilR)) : "L —    R —";
            gazeNumbers.text = eyeFresh && lastEye.valid ? $"X {lastEye.pixels.x:0}    Y {lastEye.pixels.y:0}" : "X —    Y —";
            neonText.text = simulated ? "Synthetic eye and head signals" : neon == null ? configStatus :
                $"Neon {neon.Status} · {neon.Count:N0} samples" + (neon.Dropped > 0 ? $" · {neon.Dropped:N0} dropped" : "");
            syncText.text = simulated ? "SIMULATED" :
                (neon?.TimeEchoReady == true ? "Time Echo ready" : "Time Echo pending") +
                (paired ? "  /  Pose paired" : "  /  Pose pending");
            cueText.text = simulated ? "Quest cue available in Live mode" : !showCue ? "Headset  /  black screen" :
                headset.CueVisible ? "Headset  /  room-fixed white dot" : "Headset  /  waiting for tracking";
            string origin = simulated ? "SIMULATED" : "LIVE MOTION";
            string path = activeTissue > .12f ? (direction < 0 ? "LEFT TURN" : "RIGHT TURN") + "  /  MODELED PATHWAYS" : "MODELED PATHWAYS";
            reflexStatus.text = !simulated && !headset.Tracked ? "HEAD TRACKING UNAVAILABLE  /  MODELED ANATOMY" : origin + "  /  " + path;
            opacityLabel.text = $"Skull {reflexAnatomy.SkullOpacity:P0}";
            stageText.text = "MARKER  /  " + stage.ToString().ToUpperInvariant();
            captureButton.color = recording == null ? Border : new Color32(126, 66, 62, 255);
            captureButton.GetComponentInChildren<TMP_Text>().text = recording == null ? "Record" : "Stop";
            cueButton.color = showCue ? new Color32(75, 103, 87, 255) : Border;
            cueButton.GetComponentInChildren<TMP_Text>().text = showCue ? "Hide white dot" : "Show white dot";
            recordText.text = recording == null ? (lastOutput == null ? "Recorder idle" : "Saved  /  " + Path.GetFileName(lastOutput)) :
                $"Recording  /  {screenNow - recording.StartTime:0.0} s  /  {recording.EyeSamples:N0} gaze rows";
            feedbackText.text = feedback;
        }

        private void CycleEyeOrder()
        {
            cameraOrder = mode == RunMode.Simulation ? (cameraOrder == 2 ? 1 : 2) : (cameraOrder + 1) % 3;
            if (mode == RunMode.Live)
                feedback = cameraOrder == 0 ? "Feed frames are unassigned." :
                    (cameraOrder == 1 ? "Frame A marked left." : "Frame A marked right.") + " Verify against the worn device.";
        }

        private void ToggleRecording()
        {
            if (recording != null) { StopRecording(); return; }
            try
            {
                string root = Arg.Get("-captureRoot") ?? Path.Combine(Application.persistentDataPath, "Sessions");
                recording = new TrialRecorder(root, mode, neon?.Calibrated == true ? config.calibrationId : "", showCue);
                recording.Mark(MonoTime.Now, "stage", stage.ToString());
                feedback = "Saving gaze, head pose and markers on this computer.";
            }
            catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException)
            {
                feedback = "Could not open the local recording folder.";
            }
        }

        private void StopRecording()
        {
            if (recording == null) return;
            lastOutput = recording.Folder;
            try
            {
                recording.Mark(MonoTime.Now, "session", "stop");
                recording.Dispose();
                feedback = "Session saved in the local Sessions folder.";
            }
            catch (IOException) { feedback = "The last recording could not be fully written."; }
            finally { recording = null; }
        }

        private void Mark(TrialStage marker)
        {
            stage = marker;
            double time = MonoTime.Now;
            recording?.Mark(time, "stage", marker.ToString());
        }

        private void ZeroHead()
        {
            if (mode == RunMode.Simulation) head.SetSimulationZero(Simulation.At(secondsSimulated).head);
            else head.Zero();
            if (mode == RunMode.Live && headset.Tracked)
            {
                poseZero = headset.Pose;
                headHistory.Reset();
            }
            recording?.Mark(MonoTime.Now, "head_zero", "operator");
        }

        private void ToggleCue()
        {
            if (mode == RunMode.Simulation)
            {
                feedback = "Open Live Neon to control the headset white dot.";
                return;
            }
            showCue = !showCue;
            headset.SetCue(showCue);
            recording?.Mark(MonoTime.Now, "headset_cue", showCue ? "world_target" : "blank");
        }

        private void OnDestroy()
        {
            StopRecording();
            sim?.Dispose();
            neon?.Dispose();
            video?.Dispose();
        }
    }
}

