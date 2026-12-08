using System;
using System.Collections;
using System.IO;
using UnityEngine;
using UnityEngine.UI;

namespace RotationGaze
{
    public sealed partial class Station
    {
        private IEnumerator VerifyAndCapture(string folder)
        {
            Directory.CreateDirectory(folder);
            string result = Path.Combine(folder, "runtime-tests.txt");
            if (!CoreChecks(out string report))
            {
                File.WriteAllText(result, report);
                Application.Quit(12);
                yield break;
            }
            yield return new WaitForSecondsRealtime(.8f);
            float brightDeadline = Time.realtimeSinceStartup + 6f;
            while ((activeTissue < .75f || reflexAnatomy.Expansion < .88f) &&
                Time.realtimeSinceStartup < brightDeadline) yield return null;
            yield return SaveShot(folder, "01-observation.png");
            int initialDirection = direction >= 0 ? 0 : 1;
            bool crossesRight = reflexAnatomy.PathCrossesMidline(0);
            bool crossesLeft = reflexAnatomy.PathCrossesMidline(1);
            bool openAnatomy = reflexAnatomy.Expansion >= .88f && reflexAnatomy.BoneCount == 13 &&
                crossesRight && crossesLeft && reflexAnatomy.PathVisible(initialDirection);
            string anatomyState = $"bones={reflexAnatomy.BoneCount}, opening={reflexAnatomy.Expansion:F2}, crossing={crossesRight}/{crossesLeft}";
            float reverseDeadline = Time.realtimeSinceStartup + 6f;
            float smallestOpening = reflexAnatomy.Expansion;
            while ((!reflexAnatomy.PathVisible(1 - initialDirection) || reflexAnatomy.Expansion < .88f) &&
                Time.realtimeSinceStartup < reverseDeadline)
            {
                smallestOpening = Mathf.Min(smallestOpening, reflexAnatomy.Expansion);
                yield return null;
            }
            bool mirroredAnatomy = reflexAnatomy.PathVisible(1 - initialDirection) && reflexAnatomy.Expansion >= .88f;
            yield return SaveShot(folder, "05-observation-reversed.png");
            report += openAnatomy && mirroredAnatomy
                ? "\nPASS 13 imported bones expand and both modeled pathways cross the midline"
                : $"\nFAIL skull expansion or mirrored pathway ({anatomyState}, mirrored visible={mirroredAnatomy})";
            bool slowsAndCloses = smallestOpening < .12f;
            report += slowsAndCloses ? "\nPASS bones close as rotation slows and reopen after reversal"
                : $"\nFAIL bones do not close between turns ({smallestOpening:F2})";
            bool syntheticReady = font != null && eyeA.texture == sim.Pair && eyeA.enabled && eyeB.enabled && head.Available &&
                reflexAnatomy.Ready && reflexAnatomy.Image.IsCreated() && bands.isActiveAndEnabled && !float.IsNaN(leftYaw) &&
                !float.IsNaN(rightYaw) && Mathf.Abs(leftYaw - rightYaw) > .1f;
            if (!syntheticReady) { File.WriteAllText(result, report + "\nFAIL synthetic display"); Application.Quit(13); yield break; }
            ToggleRecording();
            yield return new WaitForSecondsRealtime(.25f);
            Mark(TrialStage.Turning);
            yield return new WaitForSecondsRealtime(.4f);
            Mark(TrialStage.Recovery);
            yield return SaveShot(folder, "02-recording.png");
            StopRecording();
            bool recorded = lastOutput != null &&
                File.ReadAllLines(Path.Combine(lastOutput, "gaze.csv")).Length > 10 &&
                File.ReadAllLines(Path.Combine(lastOutput, "head.csv")).Length > 10 &&
                File.ReadAllText(Path.Combine(lastOutput, "events.csv")).Contains(",stage,Turning") &&
                File.ReadAllText(Path.Combine(lastOutput, "events.csv")).Contains(",stage,Recovery") &&
                File.ReadAllText(Path.Combine(lastOutput, "session.txt")).Contains("source=Simulation");
            report += recorded ? "\nPASS session CSVs contain simulation, pose and manually marked phases" : "\nFAIL session CSV";
            ToggleReference();
            yield return SaveShot(folder, "03-mri-reference.png");
            ToggleReference();
            ChangeMode(RunMode.Live);
            yield return new WaitForSecondsRealtime(.25f);
            bool noFallback = !eyeA.enabled && !eyeB.enabled && !head.Available;
            report += noFallback ? "\nPASS no simulated data appears in disconnected Live mode" : "\nFAIL synthetic source leaked into Live";
            yield return SaveShot(folder, "04-live-disconnected.png");
            bool closedAnatomy = reflexAnatomy.Expansion == 0f &&
                !reflexAnatomy.PathVisible(0) && !reflexAnatomy.PathVisible(1);
            report += closedAnatomy ? "\nPASS skull reassembles and pathway clears on missing live tracking"
                : "\nFAIL anatomy from simulation persists in Live mode";
            string fixture = Arg.Get("-videoFixture");
            bool decoderPassed = true;
            if (!string.IsNullOrEmpty(fixture))
            {
                string decoder = EyeVideo.ResolveExecutable(Arg.Get("-decoder"), directory);
                decoderPassed = false;
                if (decoder != null)
                {
                    video = new EyeVideo(decoder, fixture, true);
                    float deadline = Time.realtimeSinceStartup + 7;
                    while (video.Frames < 4 && Time.realtimeSinceStartup < deadline) yield return null;
                    decoderPassed = video.Frames >= 4 && eyeA.enabled && eyeB.enabled &&
                        video.Texture.GetPixel(84, 84).r > video.Texture.GetPixel(310, 84).r + .2f;
                }
                report += decoderPassed ? "\nPASS FFmpeg frame ingestion and left/right crop from local fixture" :
                    "\nFAIL FFmpeg test fixture";
            }
            bool transportPassed = true;
            if (int.TryParse(Arg.Get("-testGazePort"), out int gazePort) &&
                int.TryParse(Arg.Get("-testStatusPort"), out int statusPort))
            {
                using var loopback = new NeonInput(new NeonSettings { companionIp = "127.0.0.1",
                    websocketPort = gazePort, companionApiPort = statusPort }, folder);
                int aligned = 0;
                float deadline = Time.realtimeSinceStartup + 8;
                while (aligned < 8 && Time.realtimeSinceStartup < deadline)
                {
                    while (loopback.Read(out var reading))
                        if (reading.valid && reading.estimated && reading.rtcp && Mathf.Abs(reading.pixels.x - 812) < .01f) aligned++;
                    yield return null;
                }
                transportPassed = aligned >= 8 && loopback.TimeEchoReady;
                report += transportPassed ? "\nPASS GazeFlow WebSocket/RTP/RTCP + Time Echo over loopback" :
                    "\nFAIL GazeFlow WebSocket / Time Echo loopback";
            }
            File.WriteAllText(result, report + "\n");
            Debug.Log("[RotationGaze] " + report);
            Application.Quit(recorded && noFallback && decoderPassed && transportPassed &&
                openAnatomy && mirroredAnatomy && slowsAndCloses && closedAnatomy ? 0 : 14);
        }

        private static IEnumerator SaveShot(string folder, string name)
        {
            yield return new WaitForEndOfFrame();
            var pixels = ScreenCapture.CaptureScreenshotAsTexture();
            if (pixels.GetPixel(10, 10).a < .5f || pixels.GetPixel(40, 40).a < .5f)
                Debug.LogError("Operator screenshot lacks opaque pixels. Run the player in a visible window.");
            File.WriteAllBytes(Path.Combine(folder, name), pixels.EncodeToPNG());
            Destroy(pixels);
        }

        private IEnumerator RunProbe()
        {
            yield return new WaitForSecondsRealtime(12);
            string cueCheck = "NOT RUN";
            if (Arg.Has("-verifyDot") && headset.CueVisible)
            {
                Vector3 point = headset.CuePoint;
                cueButton.GetComponent<Button>().onClick.Invoke();
                yield return new WaitForSecondsRealtime(.2f);
                bool hidden = !headset.CueVisible;
                cueButton.GetComponent<Button>().onClick.Invoke();
                cueCheck = hidden && headset.CueVisible && (point - headset.CuePoint).sqrMagnitude < .000001f ? "PASS" : "FAIL";
            }
            string result = $"OpenXR={headset.Status}\nHeadTracked={headset.Tracked}\nNeon={neon?.Status ?? configStatus}" +
                $"\nSamples={neon?.Count ?? 0}\nWorn={lastEye.worn}\nRTCP={lastEye.rtcp}" +
                $"\nTimeEcho={neon?.TimeEchoReady == true}\nAlignedGaze={lastEye.estimated}" +
                $"\nMountVerified={neon?.Calibrated == true}\nVideo={video?.Status ?? videoStatus}\nVideoFrames={video?.Frames ?? 0}" +
                $"\nWornAxisPairs={wornAxisPairs}\nPairedHeadFrames={matchedDisplays}\nEyeBaselines={eyeZeroL.Ready}/{eyeZeroR.Ready}" +
                $"\nCueAnchored={headset.CueAnchored}\nCueVisible={headset.CueVisible}\nCueButton={cueCheck}\nAnatomy={reflexAnatomy.Ready}";
            string path = Arg.Get("-probeResult");
            if (path != null) File.WriteAllText(path, result);
            Debug.Log("[RotationGaze] " + result);
            Application.Quit(0);
        }

        private static bool CoreChecks(out string result)
        {
            var yaw = new HeadSignal();
            yaw.Update(Quaternion.Euler(0, 178, 0), 20, true);
            yaw.Update(Quaternion.Euler(0, -178, 0), 21, true);
            bool wrap = Mathf.Abs(yaw.Yaw - 4) < .001f;
            yaw.Update(Quaternion.identity, 22, false);
            yaw.Update(Quaternion.Euler(0, 25, 0), 23, true);
            wrap &= Mathf.Abs(yaw.Yaw - 4) < .001f;
            bool math = Math.Abs(NeonClockSync.Age(10025, 10000, 2000, 2060, 1000) - .035) < 1e-9;
            var setup = new NeonSettings { calibrationId = "test", mountCalibrationVerified = true };
            var bytes = new byte[143];
            BitConverter.GetBytes(600.0).CopyTo(bytes, 7);
            BitConverter.GetBytes(600.0).CopyTo(bytes, 7 + 4 * sizeof(double));
            bool calibrated = NeonInput.TryCalibration(bytes, setup, out _) && !NeonInput.TryCalibration(new byte[3], setup, out _);
            bool anchored = false;
            Vector3 world = Vector3.zero;
            HeadsetView.AnchorOnce(ref anchored, ref world, new Vector3(0, 1.5f, 0), Vector3.forward);
            HeadsetView.AnchorOnce(ref anchored, ref world, new Vector3(2, 1.6f, 0), Vector3.left);
            bool fixedCue = anchored && world == new Vector3(0, 1.5f, 3);
            bool bands = Mathf.Approximately(EyeBands.Ticks(14.5f), 29) && Mathf.Approximately(EyeBands.Ticks(-13), 26) && EyeBands.Ticks(34) == 60;
            var history = new HeadHistory();
            history.Add(10, Quaternion.identity);
            history.Add(10.04, Quaternion.Euler(0, 20, 0));
            bool interpolated = history.TryAt(10.02, out Quaternion midway) && Mathf.Abs(midway.eulerAngles.y - 10) < .01f;
            history.Add(10.2, Quaternion.Euler(0, 30, 0));
            interpolated &= !history.TryAt(10.15, out _);
            Vector2 pupilRange = SignalMonitorPlot.FitRange(3.02f, 3.18f, .45f, .1f, Vector2.zero);
            Vector2 gazeRange = SignalMonitorPlot.FitRange(802, 817, 30, 10, Vector2.zero);
            bool charts = pupilRange.x < 3.02f && pupilRange.y > 3.18f && pupilRange.y - pupilRange.x < .65f &&
                gazeRange.x < 802 && gazeRange.y > 817 && gazeRange.y - gazeRange.x <= 50;
            result = (wrap ? "PASS" : "FAIL") + " signed head yaw unwrap and tracking-gap behavior\n" +
                (math ? "PASS" : "FAIL") + " Time Echo monotonic timestamp arithmetic\n" +
                (calibrated ? "PASS" : "FAIL") + " Pupil intrinsics accepted only when well-formed and verified\n" +
                (fixedCue ? "PASS" : "FAIL") + " World cue does not move when head pose changes\n" +
                (bands ? "PASS" : "FAIL") + " Independent eye bar signs and 29/26-tick fixture\n" +
                (interpolated ? "PASS" : "FAIL") + " Head history interpolation and gap refusal\n" +
                (charts ? "PASS" : "FAIL") + " Auto-ranged pupil millimeters and gaze pixels retain small variations";
            return wrap && math && calibrated && fixedCue && bands && interpolated && charts;
        }
    }
}

