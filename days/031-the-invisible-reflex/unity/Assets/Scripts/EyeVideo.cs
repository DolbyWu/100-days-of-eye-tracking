using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;

namespace RotationGaze
{
    internal sealed class EyeVideo : IDisposable
    {
        public const int Width = 384, Height = 192;
        private const int Bytes = Width * Height * 3;
        private readonly CancellationTokenSource cancellation = new CancellationTokenSource();
        private readonly object gate = new object();
        private byte[] incoming = new byte[Bytes], upload = new byte[Bytes];
        private readonly string decoder, address;
        private readonly string transport;
        private readonly bool fixture;
        private bool updated;
        private double lastFrame;
        public int Frames { get; private set; }
        public string Status { get; private set; } = "Waiting for eye video";
        public Texture2D Texture { get; }

        public EyeVideo(string executable, string address, bool fixture = false, string transport = "udp")
        {
            decoder = executable;
            this.address = address;
            this.fixture = fixture;
            this.transport = string.Equals(transport, "tcp", StringComparison.OrdinalIgnoreCase) ? "tcp" : "udp";
            Texture = new Texture2D(Width, Height, TextureFormat.RGB24, false)
                { name = "Neon paired eye video", filterMode = FilterMode.Bilinear };
            _ = Task.Run(() => Run(cancellation.Token));
        }

        public static string ResolveExecutable(string configured, string programFolder)
        {
            if (!string.IsNullOrWhiteSpace(configured))
            {
                string full = Path.GetFullPath(Path.IsPathRooted(configured) ? configured : Path.Combine(programFolder, configured));
                return File.Exists(full) ? full : null;
            }
            string bundled = Path.Combine(programFolder, "ffmpeg.exe");
            if (File.Exists(bundled)) return bundled;
            foreach (string directory in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(Path.PathSeparator))
            {
                if (string.IsNullOrWhiteSpace(directory)) continue;
                string candidate = Path.Combine(directory.Trim('"'), "ffmpeg.exe");
                if (File.Exists(candidate)) return candidate;
            }
            return null;
        }

        public bool Refresh(double now)
        {
            bool frame = false;
            lock (gate)
            {
                if (updated)
                {
                    Array.Copy(incoming, upload, Bytes);
                    updated = false;
                    frame = true;
                }
            }
            if (frame)
            {
                Texture.LoadRawTextureData(upload);
                Texture.Apply(false, false);
                lastFrame = now;
                Frames++;
            }
            return Frames > 0 && now - lastFrame < .9;
        }

        private async Task Run(CancellationToken token)
        {
            while (!token.IsCancellationRequested)
            {
                try
                {
                    var start = new ProcessStartInfo
                    {
                        FileName = decoder, CreateNoWindow = true, UseShellExecute = false,
                        RedirectStandardOutput = true, RedirectStandardError = true
                    };
                    string input = fixture ? "-stream_loop -1 -re" :
                        $"-rtsp_transport {transport} -timeout 3500000 -allowed_media_types video -flags low_delay";
                    if (address.IndexOf('"') >= 0) throw new IOException("Invalid video input path");
                    start.Arguments = $"-hide_banner -nostdin -loglevel error {input} -i \"{address}\" " +
                        "-map 0:v:0 -an -sn -vf fps=30,scale=384:192,vflip -pix_fmt rgb24 -f rawvideo -threads 1 pipe:1";
                    using var process = Process.Start(start);
                    if (process == null) throw new IOException("FFmpeg did not start");
                    process.ErrorDataReceived += (_, _) => { };
                    process.BeginErrorReadLine();
                    using var stop = token.Register(() => StopProcess(process));
                    var bytes = new byte[Bytes];
                    var stream = process.StandardOutput.BaseStream;
                    Status = "Waiting for frames";
                    while (!token.IsCancellationRequested)
                    {
                        for (int position = 0; position < bytes.Length;)
                        {
                            int read = await stream.ReadAsync(bytes, position, bytes.Length - position, token);
                            if (read == 0) throw new EndOfStreamException();
                            position += read;
                        }
                        lock (gate)
                        {
                            (incoming, bytes) = (bytes, incoming);
                            updated = true;
                        }
                        Status = "Receiving · independent video delay";
                    }
                    StopProcess(process);
                }
                catch (Exception ex) when (ex is IOException || ex is InvalidOperationException ||
                    ex is OperationCanceledException || ex is System.ComponentModel.Win32Exception)
                {
                    if (!token.IsCancellationRequested) Status = "IR video unavailable · retrying";
                }
                try { await Task.Delay(2000, token); }
                catch (OperationCanceledException) { return; }
            }
        }

        private static void StopProcess(Process process)
        {
            try { if (!process.HasExited) process.Kill(); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
        }

        public void Dispose()
        {
            cancellation.Cancel();
            UnityEngine.Object.Destroy(Texture);
        }
    }
}

