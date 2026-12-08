using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using NeonResearch;
using PupilLabs;
using UnityEngine;
using Stopwatch = System.Diagnostics.Stopwatch;

namespace RotationGaze
{
    [Serializable]
    public sealed class NeonSettings
    {
        public bool enabled;
        public string companionIp = "";
        public int companionApiPort = 8080;
        public int rtspPort = 8086;
        public int websocketPort = 8686;
        public bool mountCalibrationVerified;
        public string calibrationId = "";
        public Vector3 mountPositionMeters, mountRotationDegrees;
        public string decoderPath = "";
        public string mediaFfmpegExecutable = "";
        public string eyeVideoTransport = "udp";
        public bool showEyeVideo = true;
        public string firstEye = "unknown";

        public bool HasEndpoint => IPAddress.TryParse(companionIp, out var address) &&
            address.AddressFamily == AddressFamily.InterNetwork &&
            companionApiPort is > 0 and <= 65535 && rtspPort is > 0 and <= 65535 && websocketPort is > 0 and <= 65535;
    }

    internal sealed class NeonInput : IDisposable
    {
        private const int QueueLimit = 4096;
        private readonly ConcurrentQueue<(byte[] data, long deviceMs, bool rtcp, long time, long epoch)> queue =
            new ConcurrentQueue<(byte[], long, bool, long, long)>();
        private readonly CancellationTokenSource cancel = new CancellationTokenSource();
        private readonly NeonSettings settings;
        private readonly NeonClockSync clock;
        private readonly CameraIntrinsics intrinsics;
        private long count, dropped, connectionEpoch, lastStamp;
        private volatile string status = "Connecting";

        public bool Calibrated => intrinsics != null;
        public long Count => Interlocked.Read(ref count);
        public long Dropped => Interlocked.Read(ref dropped);
        public bool TimeEchoReady => clock.HasFreshAnchor;
        public string Status => status;

        public NeonInput(NeonSettings settings, string folder)
        {
            this.settings = settings;
            string path = Path.Combine(folder, "calibration.bin");
            if (File.Exists(path) && settings.mountCalibrationVerified)
                TryCalibration(File.ReadAllBytes(path), settings, out intrinsics);
            clock = new NeonClockSync(settings.companionIp, settings.companionApiPort);
            _ = Connect(cancel.Token);
        }

        // Reuse EscapeRoom-Neon's per-module intrinsics validation and headset-local mount convention.
        public static bool TryCalibration(byte[] bytes, NeonSettings setup, out CameraIntrinsics result)
        {
            result = null;
            if (bytes == null || bytes.Length < 143 || !setup.mountCalibrationVerified ||
                string.IsNullOrWhiteSpace(setup.calibrationId) || !Finite(setup.mountPositionMeters) ||
                !Finite(setup.mountRotationDegrees)) return false;
            var prepared = new CameraIntrinsics();
            DataUtils.ParseCalibrationBytes(bytes, prepared);
            if (Array.Exists(prepared.cameraMatrix, n => !Finite(n)) ||
                Array.Exists(prepared.distortionCoefficients, n => !Finite(n)) ||
                prepared.cameraMatrix[0] <= 0 || prepared.cameraMatrix[4] <= 0) return false;
            result = prepared;
            return true;
        }

        private async Task Connect(CancellationToken token)
        {
            while (!token.IsCancellationRequested)
            {
                try
                {
                    long epoch = Interlocked.Increment(ref connectionEpoch);
                    if (epoch == 1) status = "Connecting over WebSocket";
                    using var receiver = new NeonTcpGazeClient(settings.companionIp, settings.websocketPort, (bytes, stamp, rtcp) =>
                    {
                        if (token.IsCancellationRequested) return;
                        long arrived = Stopwatch.GetTimestamp();
                        Interlocked.Increment(ref count);
                        if (queue.Count < QueueLimit) queue.Enqueue((bytes, stamp, rtcp, arrived, epoch));
                        else Interlocked.Increment(ref dropped);
                        status = "Receiving";
                    }, _ => { if (!token.IsCancellationRequested) status = "Connected · waiting for gaze"; });
                    using var stop = token.Register(receiver.Dispose);
                    await receiver.RunAsync();
                    status = "Disconnected · retrying";
                }
                catch (Exception ex)
                {
                    status = "WebSocket " + ex.GetType().Name + " · retrying";
                }
                try { await Task.Delay(3000, token); }
                catch (OperationCanceledException) { return; }
            }
        }

        private long drainedEpoch;

        public bool Read(out EyeReading value)
        {
            value = default;
            if (!queue.TryDequeue(out var item)) return false;
            var data = NeonWireDecoder.Decode(item.data);
            if (item.epoch != drainedEpoch) { lastStamp = 0; drainedEpoch = item.epoch; }
            bool ordered = !item.rtcp || item.deviceMs > lastStamp;
            if (item.rtcp && ordered) lastStamp = item.deviceMs;
            bool valid = ordered && data.worn && data.supported && data.binocular && Finite(data.x) && Finite(data.y);
            bool byEye = ordered && data.worn && data.dualMonocular &&
                Finite(data.leftX) && Finite(data.leftY) && Finite(data.rightX) && Finite(data.rightY);
            bool eyeState = data.worn && ordered && data.eyeState;
            value = new EyeReading
            {
                deviceMs = item.deviceMs, received = MonoTime.At(item.time), epoch = item.epoch,
                rtcp = item.rtcp, worn = data.worn, valid = valid, byEye = byEye,
                pixels = new Vector2(data.x, data.y), leftPixels = new Vector2(data.leftX, data.leftY),
                rightPixels = new Vector2(data.rightX, data.rightY),
                pupilL = eyeState ? data.leftPupil : float.NaN,
                pupilR = eyeState ? data.rightPupil : float.NaN
            };
            long now = Stopwatch.GetTimestamp();
            double age = 0, uncertainty = 0;
            value.estimated = ordered && item.rtcp && clock.TryAge(item.deviceMs, item.time, now, out age, out uncertainty);
            if (value.estimated)
            {
                // Kept separate from received. Exact historical headset pose is not reconstructed.
                value.stamp = MonoTime.At(now) - age;
                value.uncertainty = uncertainty;
            }
            if (intrinsics != null && valid)
            {
                var ray = CameraUtils.ImgPointToDir(value.pixels, intrinsics.cameraMatrix, intrinsics.distortionCoefficients);
                var direction = Quaternion.Euler(settings.mountRotationDegrees) * ray;
                if (Finite(direction) && direction.sqrMagnitude > .5f)
                {
                    value.calibrated = true;
                    value.yaw = Mathf.Atan2(direction.x, direction.z) * Mathf.Rad2Deg;
                    value.pitch = Mathf.Atan2(direction.y, new Vector2(direction.x, direction.z).magnitude) * Mathf.Rad2Deg;
                }
            }
            if (eyeState)
            {
                Quaternion mount = Calibrated ? Quaternion.Euler(settings.mountRotationDegrees) : Quaternion.identity;
                value.axisLeftValid = ConvertAxis(data.opticalLx, data.opticalLy, data.opticalLz, mount, out value.axisLeft);
                value.axisRightValid = ConvertAxis(data.opticalRx, data.opticalRy, data.opticalRz, mount, out value.axisRight);
            }
            return true;
        }

        public static bool ConvertAxis(float x, float y, float z, Quaternion mount, out Vector3 axis)
        {
            // Neon scene-camera frame is x right, y down, z forward. Transform once into Unity.
            axis = new Vector3(x, -y, z);
            if (!Finite(axis) || axis.sqrMagnitude < .01f) return false;
            axis = mount * axis.normalized;
            return axis.z > 0;
        }

        private static bool Finite(float value) => !float.IsInfinity(value) && !float.IsNaN(value);
        private static bool Finite(Vector3 value) => Finite(value.x) && Finite(value.y) && Finite(value.z);

        public void Dispose() { cancel.Cancel(); clock.Dispose(); }
    }
}

