using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using Stopwatch = System.Diagnostics.Stopwatch;

namespace RotationGaze
{
    // Port of EscapeRoom-Neon-6000.3.23f1/Assets/Scripts/NeonClockSync.cs.
    // Time Echo pairs Companion UTC milliseconds with a monotonic host midpoint.
    public sealed class NeonClockSync : IDisposable
    {
        private readonly CancellationTokenSource cancellation = new CancellationTokenSource();
        private readonly object gate = new object();
        private long anchorTicks, phoneMs;
        private double halfRttMs;

        public NeonClockSync(string host, int statusPort) => _ = Task.Run(() => Run(host, statusPort, cancellation.Token));

        public bool HasFreshAnchor
        {
            get { lock (gate) return anchorTicks > 0 && (Stopwatch.GetTimestamp() - anchorTicks) / (double)Stopwatch.Frequency <= 45; }
        }

        public static double Age(long timestampMs, long phoneAtAnchorMs, long anchor, long now, long frequency)
            => (now - anchor) / (double)frequency - (timestampMs - phoneAtAnchorMs) / 1000.0;

        public bool TryAge(long sampleMs, long receive, long now, out double age, out double uncertainty)
        {
            lock (gate)
            {
                age = 0;
                uncertainty = halfRttMs;
                if (anchorTicks <= 0 || sampleMs <= 0 || now < receive ||
                    (now - anchorTicks) / (double)Stopwatch.Frequency > 45) return false;
                double atReceive = Age(sampleMs, phoneMs, anchorTicks, receive, Stopwatch.Frequency);
                age = Age(sampleMs, phoneMs, anchorTicks, now, Stopwatch.Frequency);
                return atReceive >= -.1 && atReceive <= 5;
            }
        }

        private async Task Run(string host, int apiPort, CancellationToken token)
        {
            while (!token.IsCancellationRequested)
            {
                try
                {
                    var request = WebRequest.CreateHttp($"http://{host}:{apiPort}/api/status");
                    request.Timeout = 2000;
                    request.ReadWriteTimeout = 2000;
                    request.Proxy = null;
                    int port;
                    using (token.Register(request.Abort))
                    using (var response = request.GetResponse())
                    using (var reader = new StreamReader(response.GetResponseStream()))
                        port = (int?)JObject.Parse(reader.ReadToEnd()).SelectToken("$..time_echo_port") ?? 0;
                    if (port < 1 || port > 65535) throw new IOException("Time Echo port unavailable");
                    using var tcp = new TcpClient();
                    using var cleanup = token.Register(tcp.Close);
                    Task connect = tcp.ConnectAsync(host, port);
                    if (await Task.WhenAny(connect, Task.Delay(2000, token)) != connect) throw new IOException("Time Echo connection timed out");
                    await connect;
                    tcp.ReceiveTimeout = tcp.SendTimeout = 2000;
                    tcp.NoDelay = true;
                    var stream = tcp.GetStream();
                    var reply = new byte[16];
                    double best = double.MaxValue;
                    for (int i = 0; i < 11 && !token.IsCancellationRequested; i++)
                    {
                        long beforeTicks = Stopwatch.GetTimestamp();
                        long before = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
                        byte[] probe = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(before));
                        stream.Write(probe, 0, probe.Length);
                        for (int offset = 0; offset < reply.Length;)
                        {
                            int read = stream.Read(reply, offset, reply.Length - offset);
                            if (read == 0) throw new EndOfStreamException();
                            offset += read;
                        }
                        long after = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
                        long end = Stopwatch.GetTimestamp();
                        long echo = IPAddress.NetworkToHostOrder(BitConverter.ToInt64(reply, 0));
                        long stamp = IPAddress.NetworkToHostOrder(BitConverter.ToInt64(reply, 8));
                        double rtt = (end - beforeTicks) * 1000.0 / Stopwatch.Frequency;
                        if (i == 0 || echo != before || stamp <= 0 || rtt > 100 || rtt >= best || Math.Abs((after - before) - rtt) > 10) continue;
                        lock (gate)
                        {
                            best = rtt;
                            anchorTicks = beforeTicks + (end - beforeTicks) / 2;
                            phoneMs = stamp;
                            halfRttMs = rtt / 2 + 1;
                        }
                    }
                }
                catch (Exception e) when (e is WebException || e is IOException || e is SocketException ||
                    e is ObjectDisposedException || e is Newtonsoft.Json.JsonException || e is InvalidCastException ||
                    e is FormatException || e is OverflowException || e is OperationCanceledException)
                {
                    // An old anchor expires naturally. Acquisition can continue while clock service retries.
                }
                try { await Task.Delay(15000, token); }
                catch (OperationCanceledException) { return; }
            }
        }

        public void Dispose() => cancellation.Cancel();
    }
}

