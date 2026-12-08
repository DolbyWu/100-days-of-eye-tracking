using UnityEngine;

namespace RotationGaze
{
    public sealed class SignalMonitorPlot : TraceTexture
    {
        private const int Capacity = 400;
        private const double WindowSeconds = 6;
        private readonly Point[] points = new Point[Capacity];
        private int next, count;
        private double now, nextFit;
        private bool split;
        private struct Point { public double time; public float first, second; }
        public Vector2 FirstRange { get; private set; }
        public Vector2 SecondRange { get; private set; }

        public void Configure(bool independentScales) => split = independentScales;

        public void Clear()
        {
            next = count = 0;
            nextFit = 0;
            FirstRange = SecondRange = Vector2.zero;
            Draw();
        }

        public void Add(double time, float a, float b)
        {
            points[next] = new Point { time = time, first = a, second = b };
            next = (next + 1) % Capacity;
            count = Mathf.Min(count + 1, Capacity);
        }

        public void Show(double time)
        {
            now = time;
            if (now >= nextFit)
            {
                FitVisible();
                nextFit = now + .5;
            }
            Draw();
        }

        private void FitVisible()
        {
            float minA = float.PositiveInfinity, maxA = float.NegativeInfinity;
            float minB = float.PositiveInfinity, maxB = float.NegativeInfinity;
            for (int i = count; i > 0; i--)
            {
                var point = points[(next + Capacity - i) % Capacity];
                if (point.time < now - WindowSeconds || point.time > now) continue;
                Observe(point.first, ref minA, ref maxA);
                Observe(point.second, ref minB, ref maxB);
            }
            if (split)
            {
                FirstRange = FitRange(minA, maxA, 30, 10, FirstRange);
                SecondRange = FitRange(minB, maxB, 30, 10, SecondRange);
            }
            else
            {
                FirstRange = FitRange(Mathf.Min(minA, minB), Mathf.Max(maxA, maxB), .45f, .1f, FirstRange);
                SecondRange = FirstRange;
            }
        }

        private static void Observe(float sample, ref float min, ref float max)
        {
            if (float.IsNaN(sample) || float.IsInfinity(sample)) return;
            min = Mathf.Min(min, sample);
            max = Mathf.Max(max, sample);
        }

        public static Vector2 FitRange(float min, float max, float minSpan, float step, Vector2 current)
        {
            if (float.IsInfinity(min) || float.IsInfinity(max) || max < min) return Vector2.zero;
            float span = Mathf.Max(minSpan, (max - min) * 1.22f);
            float center = (min + max) * .5f;
            var goal = new Vector2(Mathf.Floor((center - span * .5f) / step) * step,
                Mathf.Ceil((center + span * .5f) / step) * step);
            float currentSpan = current.y - current.x;
            float goalSpan = goal.y - goal.x;
            if (currentSpan > 0 && min >= current.x && max <= current.y && goalSpan >= currentSpan * .68f)
                return current;
            return goal;
        }

        private void Draw()
        {
            Rect bounds = BeginTrace();
            Rect upper = bounds, lower = bounds;
            if (split)
            {
                const float gap = 9;
                float band = (bounds.height - gap) / 2;
                upper = new Rect(bounds.xMin, bounds.yMin + band + gap, bounds.width, band);
                lower = new Rect(bounds.xMin, bounds.yMin, bounds.width, band);
            }

            Grid(upper, split ? 2 : 4);
            if (split) Grid(lower, 2);
            DrawSignal(upper, FirstRange, true, Station.Aqua);
            DrawSignal(lower, SecondRange, false, new Color32(245, 174, 120, 255));
            PublishTrace();
        }

        private void Grid(Rect r, int major)
        {
            Color32 grid = new Color32(54, 72, 77, 255);
            for (int i = 0; i <= 6; i++)
            {
                float x = r.xMin + 1 + (r.width - 2) * i / 6;
                TraceLine(new Vector2(x, r.yMin), new Vector2(x, r.yMax), .7f, grid);
            }
            for (int i = 0; i <= major; i++)
            {
                float y = r.yMin + 1 + (r.height - 2) * i / major;
                TraceLine(new Vector2(r.xMin, y), new Vector2(r.xMax, y), .75f, grid);
            }
        }

        private void DrawSignal(Rect r, Vector2 scale, bool first, Color32 color)
        {
            if (scale.y <= scale.x) return;
            bool previous = false;
            Vector2 old = default;
            double oldTime = 0;
            for (int i = count; i > 0; i--)
            {
                Point point = points[(next + Capacity - i) % Capacity];
                float value = first ? point.first : point.second;
                if (point.time < now - WindowSeconds || point.time > now || float.IsNaN(value) || float.IsInfinity(value))
                { previous = false; continue; }
                Vector2 nextPoint = new Vector2(r.xMin + (float)((point.time - now + WindowSeconds) / WindowSeconds) * r.width,
                    r.yMin + 2 + Mathf.InverseLerp(scale.x, scale.y, value) * (r.height - 4));
                if (previous && point.time - oldTime <= .27 && point.time > oldTime)
                    TraceLine(old, nextPoint, 1.9f, color);
                old = nextPoint;
                oldTime = point.time;
                previous = true;
            }
        }
    }
}

