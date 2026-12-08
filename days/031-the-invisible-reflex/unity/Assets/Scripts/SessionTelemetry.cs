using System;
using System.Globalization;
using System.IO;
using System.Text;
using System.Diagnostics;
using UnityEngine;

namespace RotationGaze
{
    public enum TrialStage { Baseline, Turning, Recovery }
    public enum RunMode { Simulation, Live }

    public static class MonoTime
    {
        private static readonly long Origin = Stopwatch.GetTimestamp();
        public static double At(long ticks) => (ticks - Origin) / (double)Stopwatch.Frequency;
        public static double Now => At(Stopwatch.GetTimestamp());
    }

    public struct EyeReading
    {
        public double stamp, received, uncertainty;
        public long deviceMs, epoch;
        public Vector2 pixels, leftPixels, rightPixels;
        public bool worn, valid, rtcp, estimated, byEye, calibrated;
        public float yaw, pitch, pupilL, pupilR;
        public bool axisLeftValid, axisRightValid;
        public Vector3 axisLeft, axisRight;
    }

    public sealed class HeadSignal
    {
        private bool primed;
        private float previous;
        private float simulatedZero;
        private double lastTime;
        public bool Available { get; private set; }
        public float Yaw { get; private set; }
        public float Velocity { get; private set; }
        public void Zero() { primed = false; Yaw = Velocity = 0; }

        public void UpdateSimulation(float yaw, double time)
        {
            float relative = yaw - simulatedZero;
            Velocity = primed && time > lastTime ? (relative - Yaw) / (float)(time - lastTime) : 0;
            Yaw = relative;
            Available = primed = true;
            lastTime = time;
        }

        public void SetSimulationZero(float yaw)
        {
            simulatedZero = yaw;
            Zero();
        }

        public void Update(Quaternion rotation, double time, bool tracked)
        {
            Vector3 forward = rotation * Vector3.forward;
            Available = tracked && new Vector2(forward.x, forward.z).sqrMagnitude > .04f;
            if (!Available) { primed = false; Velocity = 0; return; }
            float yaw = Mathf.Atan2(forward.x, forward.z) * Mathf.Rad2Deg;
            if (primed && time > lastTime)
            {
                float delta = Mathf.DeltaAngle(previous, yaw);
                Yaw += delta;
                Velocity = delta / (float)(time - lastTime);
            }
            previous = yaw;
            lastTime = time;
            primed = true;
        }
    }

    public sealed class TrialRecorder : IDisposable
    {
        private readonly StreamWriter eyes, head, markers;
        private double lastFlush;
        public double StartTime { get; }
        public string Folder { get; }
        public int EyeSamples { get; private set; }

        public TrialRecorder(string parent, RunMode mode, string calibration, bool cueVisible)
        {
            StartTime = MonoTime.Now;
            Folder = Path.Combine(parent, DateTime.UtcNow.ToString("yyyyMMddTHHmmssZ") + "-" + Guid.NewGuid().ToString("N").Substring(0, 6));
            Directory.CreateDirectory(Folder);
            try
            {
                eyes = Open("gaze.csv", "receive_s,device_utc_ms,connection_epoch,rtcp,worn,valid,time_echo_s,time_echo_half_rtt_plus_resolution_ms,scene_x_px,scene_y_px,left_scene_x_px,left_scene_y_px,right_scene_x_px,right_scene_y_px,eye_yaw_deg,eye_pitch_deg,pupil_left_sdk,pupil_right_sdk");
                head = Open("head.csv", "host_s,tracking_valid,head_yaw_deg,head_yaw_velocity_deg_s,qx,qy,qz,qw");
                markers = Open("events.csv", "host_s,event,value");
                File.WriteAllText(Path.Combine(Folder, "session.txt"),
                    $"source={mode}\ncalibration_id={calibration}\nopened_utc={DateTimeOffset.UtcNow:O}\n" +
                    "head_yaw=Quest tracking-space heading from operator zero, no chair encoder\n" +
                    "time_echo=nearest recent low-RTT midpoint estimate, receive times retained\n" +
                    "eye_video=preview only, not saved or aligned with signal traces\n");
                Mark(StartTime, "session", "start");
                Mark(StartTime, "headset_cue", cueVisible ? "world_target" : "blank");
            }
            catch { Dispose(); throw; }
        }

        private StreamWriter Open(string name, string header)
        {
            var file = new StreamWriter(Path.Combine(Folder, name), false, new UTF8Encoding(false));
            file.WriteLine(header);
            return file;
        }

        public void Eye(EyeReading value)
        {
            if (value.received < StartTime) return;
            eyes.WriteLine(string.Join(",", F(value.received - StartTime), value.deviceMs.ToString(CultureInfo.InvariantCulture),
                value.epoch.ToString(CultureInfo.InvariantCulture), B(value.rtcp), B(value.worn), B(value.valid),
                value.estimated ? F(value.stamp - StartTime) : "", value.estimated ? F(value.uncertainty) : "",
                value.valid ? F(value.pixels.x) : "", value.valid ? F(value.pixels.y) : "",
                value.byEye ? F(value.leftPixels.x) : "", value.byEye ? F(value.leftPixels.y) : "",
                value.byEye ? F(value.rightPixels.x) : "", value.byEye ? F(value.rightPixels.y) : "",
                value.calibrated ? F(value.yaw) : "", value.calibrated ? F(value.pitch) : "",
                F(value.pupilL), F(value.pupilR)));
            EyeSamples++;
        }

        public void Head(double now, bool valid, float yaw, float velocity, Quaternion pose) =>
            head.WriteLine(string.Join(",", F(now - StartTime), B(valid), valid ? F(yaw) : "", valid ? F(velocity) : "",
                valid ? F(pose.x) : "", valid ? F(pose.y) : "", valid ? F(pose.z) : "", valid ? F(pose.w) : ""));

        public void Mark(double now, string name, string value) =>
            markers?.WriteLine(string.Join(",", F(now - StartTime), name, value));

        public void Flush(double now)
        {
            if (now - lastFlush < 1) return;
            lastFlush = now;
            eyes.Flush();
            head.Flush();
            markers.Flush();
        }

        private static string B(bool value) => value ? "1" : "0";
        private static string F(double number) =>
            double.IsNaN(number) || double.IsInfinity(number) ? "" : number.ToString("0.######", CultureInfo.InvariantCulture);

        public void Dispose()
        {
            eyes?.Dispose();
            head?.Dispose();
            markers?.Dispose();
        }
    }
}

