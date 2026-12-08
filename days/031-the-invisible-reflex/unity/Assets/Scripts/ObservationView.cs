using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace RotationGaze
{
    public sealed partial class Station
    {
        private EyeBands bands;
        private SignalMonitorPlot pupilPlot, gazePlot;
        private ReflexAnatomy reflexAnatomy;
        private TMP_Text leftAngle, rightAngle, pupilNumbers, gazeNumbers, reflexStatus, opacityLabel, axesStatus, poseInput;
        private readonly TMP_Text[] pupilAxis = new TMP_Text[3];
        private readonly TMP_Text[] gazeAxis = new TMP_Text[4];
        private readonly EyeBaseline eyeZeroL = new EyeBaseline(), eyeZeroR = new EyeBaseline();
        private readonly HeadHistory headHistory = new HeadHistory();
        private bool hasPoseZero, headWasTracked, paired;
        private Quaternion poseZero, modelHead;
        private long axesEpoch = -1;
        private float leftYaw, rightYaw, leftPitch, rightPitch, activeTissue;
        private float direction, oldLeft, oldRight, eyeSpeedL, eyeSpeedR, pairedHeadSpeed;
        private double lastAxesTime = -1, nextGraph;
        private long wornAxisPairs, matchedDisplays;
        private static readonly Color32 Coral = new Color32(255, 101, 76, 255);
        private static readonly Color32 Peach = new Color32(245, 174, 120, 255);

        private void BuildObservation()
        {
            Segment(body, 36, 142, 736, 244);
            TextAt(body, "Paired infrared video", 57, 155, 340, 34, 24, Ink, true);
            sourceText = TextAt(body, "", 414, 160, 337, 23, 14, Aqua, true, TextAnchor.UpperRight);
            leftName = TextAt(body, "LEFT EYE", 57, 180, 335, 22, 14, Quiet, true, TextAnchor.UpperCenter);
            rightName = TextAt(body, "RIGHT EYE", 416, 180, 335, 22, 14, Quiet, true, TextAnchor.UpperCenter);
            Bar(body, 57, 200, 335, 152, Well);
            Bar(body, 416, 200, 335, 152, Well);
            eyeA = RawAt(body, 148, 200, 152, 152);
            eyeB = RawAt(body, 507, 200, 152, 152);
            leftBlank = TextAt(body, "Waiting for video", 57, 247, 335, 59, 17, Quiet, false, TextAnchor.MiddleCenter);
            rightBlank = TextAt(body, "Waiting for video", 416, 247, 335, 59, 17, Quiet, false, TextAnchor.MiddleCenter);
            videoText = TextAt(body, "", 57, 363, 554, 20, 13, Quiet);
            ButtonAt(body, "Eye order", 631, 355, 120, 25, CycleEyeOrder, 13);

            Segment(body, 36, 403, 736, 235);
            TextAt(body, "Horizontal eye motion", 57, 417, 360, 34, 24, Ink, true);
            axesStatus = TextAt(body, "", 429, 422, 322, 24, 13, Quiet, false, TextAnchor.UpperRight);
            bands = RectAt(body, "Independent wearer-left and wearer-right angle bands", 166, 455, 444, 150)
                .gameObject.AddComponent<EyeBands>();
            bands.raycastTarget = false;
            poseInput = TextAt(body, "HEAD", 57, 465, 108, 22, 15, Coral, true);
            TextAt(body, "WEARER L", 57, 505, 106, 26, 15, Aqua, true);
            TextAt(body, "WEARER R", 57, 557, 106, 26, 15, Aqua, true);
            headText = TextAt(body, "—", 622, 458, 128, 37, 23, Coral, true, TextAnchor.UpperRight);
            leftAngle = TextAt(body, "—", 622, 494, 128, 45, 33, Ink, true, TextAnchor.UpperRight);
            rightAngle = TextAt(body, "—", 622, 546, 128, 45, 33, Ink, true, TextAnchor.UpperRight);
            for (int i = 0; i <= 6; i++)
            {
                float x = 166 + 444 * i / 6f;
                string scale = i == 3 ? "0°" : (i > 3 ? "+" : "−") + Mathf.Abs(i - 3) * 10 + "°";
                TextAt(body, scale, x - 27, 610, 54, 18, 13, Quiet, false, TextAnchor.UpperCenter);
            }

            Segment(body, 36, 652, 359, 209);
            TextAt(body, "Pupil size", 55, 666, 181, 26, 20, Ink, true);
            pupilNumbers = TextAt(body, "", 177, 671, 201, 20, 13, Quiet, false, TextAnchor.UpperRight);
            pupilPlot = RectAt(body, "Left and right pupil history", 100, 710, 277, 116).gameObject.AddComponent<SignalMonitorPlot>();
            pupilPlot.raycastTarget = false;
            pupilPlot.Configure(false);
            for (int i = 0; i < pupilAxis.Length; i++)
                pupilAxis[i] = TextAt(body, "—", 56, 703 + i * 58, 36, 17, 12, Quiet, false, TextAnchor.UpperRight);
            TextAt(body, "L", 56, 837, 40, 19, 13, Aqua, true);
            TextAt(body, "R", 79, 837, 40, 19, 13, Peach, true);
            TextAt(body, "mm  •  6 s window", 183, 837, 194, 19, 13, Quiet, false, TextAnchor.UpperRight);
            Segment(body, 410, 652, 362, 209);
            TextAt(body, "Gaze X / Y", 430, 666, 166, 26, 20, Ink, true);
            gazeNumbers = TextAt(body, "", 568, 671, 182, 20, 13, Quiet, false, TextAnchor.UpperRight);
            gazePlot = RectAt(body, "Raw scene-camera gaze history", 475, 710, 276, 116).gameObject.AddComponent<SignalMonitorPlot>();
            gazePlot.raycastTarget = false;
            gazePlot.Configure(true);
            int[] gazeTickYs = { 703, 751, 769, 819 };
            for (int i = 0; i < gazeAxis.Length; i++)
                gazeAxis[i] = TextAt(body, "—", 430, gazeTickYs[i], 37, 17, 12, i < 2 ? Aqua : Peach, false, TextAnchor.UpperRight);
            TextAt(body, "X", 431, 837, 38, 19, 13, Aqua, true);
            TextAt(body, "Y", 455, 837, 38, 19, 13, Peach, true);
            TextAt(body, "px  •  6 s window", 555, 837, 195, 19, 13, Quiet, false, TextAnchor.UpperRight);

            Segment(body, 790, 142, 534, 547);
            TextAt(body, "Live anatomy", 809, 155, 278, 39, 25, Ink, true);
            reflexAnatomy = gameObject.AddComponent<ReflexAnatomy>();
            RawAt(body, 808, 194, 498, 449).texture = reflexAnatomy.Image;
            var skullOpacity = ButtonAt(body, "Skull 44%", 1181, 155, 127, 31, () => reflexAnatomy.CycleOpacity(), 13);
            opacityLabel = skullOpacity.GetComponentInChildren<TMP_Text>();
            reflexStatus = TextAt(body, "", 809, 650, 498, 28, 13, Aqua, true);

            Segment(body, 790, 703, 534, 158);
            TextAt(body, "Operator", 808, 714, 177, 28, 20, Ink, true);
            stageText = TextAt(body, "", 1042, 719, 264, 21, 13, Quiet, true, TextAnchor.UpperRight);
            cueButton = ButtonAt(body, "Hide white dot", 808, 747, 187, 37, ToggleCue, 15);
            ButtonAt(body, "Zero eye bars", 1005, 747, 158, 37, ZeroEyeBars, 14);
            captureButton = ButtonAt(body, "Record", 1174, 747, 132, 37, ToggleRecording, 14);
            cueText = TextAt(body, "", 809, 792, 492, 19, 13, Ink);
            recordText = TextAt(body, "", 809, 811, 492, 19, 13, Quiet);
            feedbackText = TextAt(body, "", 809, 832, 492, 19, 12, Quiet);
            neonText = TextAt(desk, "", 460, 873, 578, 22, 13, Quiet, false, TextAnchor.UpperCenter);
            syncText = TextAt(desk, "", 1050, 873, 275, 22, 13, Quiet, false, TextAnchor.UpperRight);
            TextAt(desk, "T  White dot    C  Zero eyes    Z  Zero head    SPACE  Record", 38, 873, 470, 22, 13, Quiet);
        }

        private void ResetObservation()
        {
            pupilPlot.Clear();
            gazePlot.Clear();
            headHistory.Reset();
            eyeZeroL.Reset();
            eyeZeroR.Reset();
            hasPoseZero = headWasTracked = paired = false;
            modelHead = Quaternion.identity;
            lastAxesTime = -1;
            eyeSpeedL = eyeSpeedR = activeTissue = 0;
            nextGraph = 0;
            axesEpoch = -1;
            leftYaw = rightYaw = float.NaN;
            wornAxisPairs = matchedDisplays = 0;
            reflexAnatomy.ResetMotion();
        }

        private void ZeroEyeBars()
        {
            eyeZeroL.Reset();
            eyeZeroR.Reset();
            lastAxesTime = -1;
            if (mode == RunMode.Live)
                feedback = "Look at the white dot while holding the head still to zero.";
        }

        private void UpdateAxisLabels()
        {
            Vector2 pupil = pupilPlot.FirstRange;
            bool pupilReady = pupil.y > pupil.x;
            pupilAxis[0].text = pupilReady ? pupil.y.ToString("0.00") : "—";
            pupilAxis[1].text = pupilReady ? ((pupil.y + pupil.x) * .5f).ToString("0.00") : "—";
            pupilAxis[2].text = pupilReady ? pupil.x.ToString("0.00") : "—";
            Vector2 x = gazePlot.FirstRange, y = gazePlot.SecondRange;
            gazeAxis[0].text = x.y > x.x ? x.y.ToString("0") : "—";
            gazeAxis[1].text = x.y > x.x ? x.x.ToString("0") : "—";
            gazeAxis[2].text = y.y > y.x ? y.y.ToString("0") : "—";
            gazeAxis[3].text = y.y > y.x ? y.x.ToString("0") : "—";
        }

        private void ObserveEye(EyeReading reading)
        {
            if (reading.axisLeftValid && reading.axisRightValid) wornAxisPairs++;
            if (reading.epoch != axesEpoch)
            {
                axesEpoch = reading.epoch;
                eyeZeroL.Reset();
                eyeZeroR.Reset();
                lastAxesTime = -1;
            }
            double stamp = reading.estimated ? reading.stamp : reading.received;
            bool steady = head.Available && Mathf.Abs(head.Velocity) < 6f;
            eyeZeroL.Observe(reading.axisLeft, stamp, reading.axisLeftValid && steady);
            eyeZeroR.Observe(reading.axisRight, stamp, reading.axisRightValid && steady);
            eyeZeroL.TryRelative(reading.axisLeft, reading.axisLeftValid, out leftYaw, out leftPitch);
            eyeZeroR.TryRelative(reading.axisRight, reading.axisRightValid, out rightYaw, out rightPitch);
        }

        private void UpdateObservationPose(bool fresh)
        {
            if (mode == RunMode.Simulation)
            {
                SimObservation(secondsSimulated, out float h, out float l, out float r, out float velocity);
                leftYaw = l; rightYaw = r;
                reflexAnatomy.Pose(Quaternion.Euler(0, h, 0), l, 0, r, 0);
                reflexAnatomy.Reveal(velocity);
                direction = velocity;
                activeTissue = Mathf.Clamp01(Mathf.Abs(velocity) / 21f);
                reflexAnatomy.Tissue(direction, activeTissue);
                paired = true;
                return;
            }

            Quaternion pose = headset.Pose;
            Quaternion aligned = pose;
            double stamp = lastEye.stamp;
            paired = headset.Tracked && fresh && lastEye.estimated && headHistory.TryAt(stamp, out aligned);
            if (paired) { pose = aligned; matchedDisplays++; }
            if (hasPoseZero && headset.Tracked) modelHead = Quaternion.Inverse(poseZero) * pose;
            bool showLeft = paired && !float.IsNaN(leftYaw) && lastEye.axisLeftValid;
            bool showRight = paired && !float.IsNaN(rightYaw) && lastEye.axisRightValid;
            reflexAnatomy.Pose(modelHead, showLeft ? leftYaw : float.NaN, leftPitch, showRight ? rightYaw : float.NaN, rightPitch);
            reflexAnatomy.Reveal(head.Available ? head.Velocity : 0f);
            float target = 0;
            if (showLeft && showRight && headHistory.TryAt(stamp - .08, out Quaternion prior))
            {
                pairedHeadSpeed = Mathf.DeltaAngle(Yaw(prior * Vector3.forward), Yaw(pose * Vector3.forward)) / .08f;
                if (lastAxesTime < 0 || stamp - lastAxesTime > .3)
                {
                    lastAxesTime = stamp;
                    oldLeft = leftYaw; oldRight = rightYaw; eyeSpeedL = eyeSpeedR = 0;
                }
                else if (stamp - lastAxesTime >= .07)
                {
                    float duration = (float)(stamp - lastAxesTime);
                    eyeSpeedL = Mathf.DeltaAngle(oldLeft, leftYaw) / duration;
                    eyeSpeedR = Mathf.DeltaAngle(oldRight, rightYaw) / duration;
                    lastAxesTime = stamp;
                    oldLeft = leftYaw; oldRight = rightYaw;
                }
                if (Mathf.Abs(pairedHeadSpeed) > 8 && eyeSpeedL * pairedHeadSpeed < -24 && eyeSpeedR * pairedHeadSpeed < -24)
                {
                    direction = pairedHeadSpeed;
                    target = Mathf.Clamp01(Mathf.Abs(pairedHeadSpeed) / 28);
                }
            }
            else lastAxesTime = -1;
            activeTissue = Mathf.MoveTowards(activeTissue, target, Time.unscaledDeltaTime * (target > activeTissue ? 6 : 2.8f));
            reflexAnatomy.Tissue(direction, activeTissue);
        }

        private static void SimObservation(double time, out float yaw, out float left, out float right, out float velocity)
        {
            float phase = (float)time * 1.15f;
            yaw = Mathf.Sin(phase) * -17;
            velocity = Mathf.Cos(phase) * -17 * 1.15f;
            left = -yaw * .96f + .57f * Mathf.Sin(phase * 2.2f);
            right = -yaw * .87f - .37f * Mathf.Sin(phase * 1.9f);
        }

        private static EyeReading SimReading(double time, double received)
        {
            SimObservation(time, out _, out float left, out float right, out _);
            float t = (float)time;
            return new EyeReading
            {
                stamp = received, received = received, valid = true, worn = true, calibrated = true,
                yaw = (left + right) * .5f,
                pixels = new Vector2(806 + left * 12, 580 + 35 * Mathf.Sin(t * 1.7f)),
                pupilL = 3.38f + .19f * Mathf.Sin(t * .88f) + .16f * Mathf.Sin(t * 2.2f),
                pupilR = 3.24f + .14f * Mathf.Sin(t * .95f + .6f) + .12f * Mathf.Sin(t * 2.5f + .53f)
            };
        }

        private void SeedSimulation()
        {
            for (int i = 150; i > 0; i--)
            {
                double age = i * .04;
                var sample = SimReading(12 - age, simStart - age);
                pupilPlot.Add(sample.received, sample.pupilL, sample.pupilR);
                gazePlot.Add(sample.received, sample.pixels.x, sample.pixels.y);
            }
        }

        private static float Yaw(Vector3 forward) => Mathf.Atan2(forward.x, forward.z) * Mathf.Rad2Deg;
        private static string Needle(float angle) => float.IsNaN(angle) ? "—" : angle.ToString("+0.0;-0.0;0.0") + "°";
        private static float ValidPupil(float value) => value > 0 && !float.IsInfinity(value) ? value : float.NaN;
    }
}

