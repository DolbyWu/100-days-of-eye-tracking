using System;
using UnityEngine;

namespace RotationGaze
{
    internal sealed class Simulation : IDisposable
    {
        private const int Size = 192;
        private readonly Color32[] pixels = new Color32[Size * Size * 2];
        private readonly byte[] grain = new byte[Size * Size * 2];
        public Texture2D Pair { get; }

        public Simulation()
        {
            var random = new System.Random(29813);
            random.NextBytes(grain);
            Pair = new Texture2D(Size * 2, Size, TextureFormat.RGBA32, false)
                { name = "Synthetic IR view", filterMode = FilterMode.Bilinear };
        }

        public static (float head, float eye) At(double seconds)
        {
            // Illustrative trace for rehearsing capture and markers. This is a programmatic signal.
            float t = Mathf.Clamp((float)seconds, 0, 24);
            if (t < 3) return (0, .65f * Mathf.Sin(t * 2.1f));
            if (t < 12)
            {
                float phase = Mathf.Repeat((t - 3) * 1.58f, 1);
                return (22f * (t - 3), -17f * phase + 7);
            }
            float recovery = t - 12;
            float saw = Mathf.Repeat(recovery * 1.18f, 1) * 2 - 1;
            return (198, 14f * Mathf.Exp(-recovery / 3) * saw);
        }

        public void UpdateImage(float eyeYaw, double time)
        {
            float openness = Mathf.Repeat((float)time, 6.4f);
            openness = openness < .12f ? .25f + Mathf.Abs(openness - .06f) * 12.5f : 1;
            for (int side = 0; side < 2; side++)
            for (int y = 0; y < Size; y++)
            for (int x = 0; x < Size; x++)
            {
                int index = y * Size * 2 + side * Size + x;
                float xx = (x - 96f) / 96f, yy = (y - 96f) / 96f;
                float lidCenter = (side == 0 ? 1 : -1) * xx * .05f - .04f;
                float aperture = Mathf.Pow(Mathf.Max(0, 1 - Mathf.Pow(Mathf.Abs(xx) / .92f, 1.75f)), .9f) * .34f * openness;
                float lid = Mathf.Abs(yy - lidCenter) - aperture;
                float background = .34f + .29f * (1 - .63f * (xx * xx + yy * yy)) +
                    .07f * Mathf.Sin(xx * 3 + yy * 4.2f) + (grain[index] / 255f - .5f) * .096f;
                float value = background;
                if (lid < 0 && aperture > .005f)
                {
                    value = .57f + .16f * (1 - Mathf.Abs(xx)) + (grain[index] / 255f - .5f) * .16f;
                    float dx = xx - (side == 0 ? -.03f : .03f) - eyeYaw * .024f;
                    float dy = (yy + .015f) * 1.04f;
                    float distance = Mathf.Sqrt(dx * dx + dy * dy);
                    if (distance < .295f)
                    {
                        float radial = Mathf.Atan2(dy, dx);
                        value = .27f + .07f * Mathf.Sin(radial * 48 + distance * 26) +
                            .041f * Mathf.Sin(radial * 73);
                        if (distance > .265f) value *= .54f;
                        if (distance < .148f) value = .073f + (grain[index] / 255f) * .04f;
                    }
                    if ((dx + .056f) * (dx + .056f) + (dy - .073f) * (dy - .073f) < .00047f ||
                        (dx - .037f) * (dx - .037f) + (dy - .104f) * (dy - .104f) < .00031f) value = .97f;
                }
                if (Mathf.Abs(lid) < .017f && Mathf.Abs(xx) < .89f) value *= .49f;
                value *= 1 - Mathf.Clamp01((xx * xx + yy * yy) * .29f) * .52f;
                byte gray = (byte)Mathf.RoundToInt(Mathf.Clamp01(value) * 255);
                pixels[index] = new Color32(gray, gray, gray, 255);
            }
            Pair.SetPixels32(pixels);
            Pair.Apply(false, false);
        }

        public void Dispose() => UnityEngine.Object.Destroy(Pair);
    }
}

