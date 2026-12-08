using System;
using UnityEngine;
using UnityEngine.UI;

namespace RotationGaze
{
    public sealed class MonitorPlot : MaskableGraphic
    {
        private const int Capacity = 1024;
        private readonly Point[] head = new Point[Capacity], eye = new Point[Capacity], marks = new Point[64];
        private int headNext, eyeNext, markerNext;
        public double TimeRight { get; set; }
        public bool EyeIsDegrees { get; set; }
        public int HeadLimit => Limit(head, headNext, 90);
        public int EyeLimit => Limit(eye, eyeNext, EyeIsDegrees ? 30 : 100);

        private struct Point { public double time; public float value; }

        public void Clear()
        {
            Array.Clear(head, 0, head.Length);
            Array.Clear(eye, 0, eye.Length);
            Array.Clear(marks, 0, marks.Length);
            headNext = eyeNext = markerNext = 0;
            SetVerticesDirty();
        }

        public void Head(double time, float value) => Add(head, ref headNext, time, value);
        public void Eye(double time, float value) => Add(eye, ref eyeNext, time, value);
        public void Mark(double time, TrialStage stage) => Add(marks, ref markerNext, time, (float)stage);

        private static void Add(Point[] list, ref int next, double time, float value)
        {
            list[next % list.Length] = new Point { time = time, value = value };
            next++;
        }

        protected override void OnPopulateMesh(VertexHelper helper)
        {
            helper.Clear();
            Rect rect = rectTransform.rect;
            Color32 grid = new Color32(49, 63, 68, 255);
            for (int i = 0; i <= 12; i++)
            {
                float x = rect.x + rect.width * i / 12;
                Segment(helper, new Vector2(x, rect.yMin), new Vector2(x, rect.yMax), i % 3 == 0 ? 1 : .6f, grid);
            }
            for (int i = 0; i <= 4; i++)
            {
                float y = rect.y + rect.height * i / 4;
                Segment(helper, new Vector2(rect.xMin, y), new Vector2(rect.xMax, y), 1, grid);
            }
            for (int i = Mathf.Max(0, markerNext - marks.Length); i < markerNext; i++)
            {
                var marker = marks[i % marks.Length];
                if (marker.time < TimeRight - 12 || marker.time > TimeRight) continue;
                float xx = X(rect, marker.time);
                Color color = marker.value == 1 ? Station.Lime : marker.value == 2 ? Station.Aqua : Station.Ink;
                Segment(helper, new Vector2(xx, rect.yMin), new Vector2(xx, rect.yMax), 1.4f, color);
            }
            // Separate bands use different units and scales. Gaps remain visible.
            Trace(helper, rect, head, headNext, .75f, HeadLimit, Station.Lime);
            Trace(helper, rect, eye, eyeNext, .25f, EyeLimit, Station.Aqua);
        }

        private int Limit(Point[] points, int next, int step)
        {
            float peak = step;
            for (int i = Mathf.Max(0, next - points.Length); i < next; i++)
            {
                var point = points[i % points.Length];
                if (point.time >= TimeRight - 12 && point.time <= TimeRight && !float.IsNaN(point.value))
                    peak = Mathf.Max(peak, Mathf.Abs(point.value));
            }
            return Mathf.CeilToInt(peak / step) * step;
        }

        private float X(Rect rect, double time) => rect.x + Mathf.Clamp01((float)((time - TimeRight + 12) / 12)) * rect.width;

        private void Trace(VertexHelper mesh, Rect rect, Point[] data, int next, float vertical, float range, Color color)
        {
            bool hasPrevious = false;
            Point last = default;
            Vector2 previous = default;
            for (int i = Mathf.Max(0, next - data.Length); i < next; i++)
            {
                Point point = data[i % data.Length];
                if (point.time < TimeRight - 12 || point.time > TimeRight + .03 || float.IsNaN(point.value)) { hasPrevious = false; continue; }
                float y = rect.y + rect.height * (vertical + .205f * Mathf.Clamp(point.value / range, -1, 1));
                Vector2 position = new Vector2(X(rect, point.time), y);
                if (hasPrevious && point.time - last.time <= .24 && point.time > last.time)
                    Segment(mesh, previous, position, 2.2f, color);
                previous = position;
                last = point;
                hasPrevious = true;
            }
        }

        private static void Segment(VertexHelper mesh, Vector2 from, Vector2 to, float width, Color32 color)
        {
            Vector2 delta = to - from;
            if (delta.sqrMagnitude < .00001f) return;
            Vector2 perpendicular = new Vector2(-delta.y, delta.x).normalized * width * .5f;
            int i = mesh.currentVertCount;
            mesh.AddVert(from + perpendicular, color, Vector2.zero);
            mesh.AddVert(to + perpendicular, color, Vector2.zero);
            mesh.AddVert(to - perpendicular, color, Vector2.zero);
            mesh.AddVert(from - perpendicular, color, Vector2.zero);
            mesh.AddTriangle(i, i + 1, i + 2);
            mesh.AddTriangle(i, i + 2, i + 3);
        }
    }
}

