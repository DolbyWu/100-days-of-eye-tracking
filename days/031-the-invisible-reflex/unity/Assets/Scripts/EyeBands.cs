using UnityEngine;

namespace RotationGaze
{
    public sealed class EyeBands : TraceTexture
    {
        private const int HalfTicks = 60;
        private const float BandHeight = 34f;
        private static readonly Color32 Rail = new Color32(34, 47, 54, 255);
        private static readonly Color32 QuietTick = new Color32(68, 89, 95, 255);
        private static readonly Color32 Start = new Color32(0, 224, 238, 255);
        private static readonly Color32 Middle = new Color32(84, 235, 151, 255);
        private static readonly Color32 End = new Color32(255, 223, 99, 255);

        private float headValue = float.NaN, left = float.NaN, right = float.NaN;

        public void Set(float head, float left, float right)
        {
            if (texture != null && head.Equals(headValue) && left.Equals(this.left) && right.Equals(this.right)) return;
            headValue = head;
            this.left = left;
            this.right = right;
            Draw();
        }

        public static float Ticks(float yaw) => Mathf.Clamp01(Mathf.Abs(yaw) / 30f) * HalfTicks;

        private void Draw()
        {
            Rect r = BeginTrace();
            float center = r.center.x;
            float cell = r.width / (HalfTicks * 2f);
            float top = r.yMax;
            for (int i = -3; i <= 3; i++)
            {
                float x = center + r.width / 6f * i;
                TraceRect(x - .5f, top - 147, 1, 109, QuietTick);
            }
            TraceRect(r.xMin, top - 15, r.width, 1, QuietTick);
            if (!float.IsNaN(headValue))
            {
                float at = center + Mathf.Clamp(headValue / 30, -1, 1) * r.width * .5f;
                var coral = new Color32(255, 101, 76, 255);
                if (Mathf.Abs(headValue) > 30)
                    Overflow(at, top - 16, Mathf.Sign(headValue), coral);
                else
                    for (int row = 0; row < 7; row++) TraceRect(at - row * .65f, top - 22 + row, row * 1.3f + 1, 1, coral);
                TraceRect(Mathf.Min(at, center), top - 17, Mathf.Abs(at - center), 2, coral);
            }
            Track(center, top - 41, cell, left);
            Track(center, top - 93, cell, right);
            TraceRect(center - .5f, top - 141, 1, 104, Station.Ink);
            PublishTrace();
        }

        private void Track(float center, float top, float cell, float value)
        {
            for (int i = -HalfTicks; i < HalfTicks; i++)
                TraceRect(center + i * cell + .4f, top - BandHeight, cell - .8f, BandHeight, Rail);
            if (float.IsNaN(value)) return;
            float ticks = Ticks(value);
            float sign = Mathf.Sign(value);
            for (int i = 0; i < Mathf.CeilToInt(ticks); i++)
            {
                float amplitude = (i + 1) / (float)HalfTicks;
                Color32 color = amplitude < .5f ? Color32.Lerp(Start, Middle, amplitude * 2) :
                    Color32.Lerp(Middle, End, (amplitude - .5f) * 2);
                float coverage = Mathf.Min(1, ticks - i);
                float inside = center + sign * i * cell;
                float width = (cell - .8f) * coverage;
                float x = sign > 0 ? inside + .4f : inside - .4f - width;
                TraceRect(x, top - BandHeight - 1, width, 1, new Color32(color.r, color.g, color.b, 80));
                TraceRect(x, top - BandHeight + 1, width, BandHeight - 2, color);
            }
            float tip = center + sign * ticks * cell;
            TraceRect(tip - 1, top - BandHeight - 1, 2, BandHeight + 2, Station.Ink);
            if (Mathf.Abs(value) > 30)
                Overflow(tip, top - BandHeight * .5f, sign, End);
        }

        private void Overflow(float edge, float centerY, float sign, Color32 color)
        {
            float tip = edge - sign * 2f;
            TraceLine(new Vector2(tip - sign * 6f, centerY + 6f), new Vector2(tip, centerY), 1.7f, color);
            TraceLine(new Vector2(tip, centerY), new Vector2(tip - sign * 6f, centerY - 6f), 1.7f, color);
        }
    }
}

