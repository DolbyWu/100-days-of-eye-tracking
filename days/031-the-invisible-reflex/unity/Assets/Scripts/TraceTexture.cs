using System;
using UnityEngine;
using UnityEngine.UI;

namespace RotationGaze
{
    public abstract class TraceTexture : RawImage
    {
        private const int Resolution = 2;
        private Texture2D pixelsTexture;
        private Color32[] pixels;
        private int width, height;
        private Rect area;

        protected Rect BeginTrace()
        {
            area = rectTransform.rect;
            int newWidth = Mathf.Max(1, Mathf.CeilToInt(area.width * Resolution));
            int newHeight = Mathf.Max(1, Mathf.CeilToInt(area.height * Resolution));
            if (pixelsTexture == null || width != newWidth || height != newHeight)
            {
                if (pixelsTexture != null) Destroy(pixelsTexture);
                width = newWidth;
                height = newHeight;
                pixels = new Color32[width * height];
                pixelsTexture = new Texture2D(width, height, TextureFormat.RGBA32, false)
                    { name = gameObject.name, filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp };
                texture = pixelsTexture;
            }
            Array.Clear(pixels, 0, pixels.Length);
            return area;
        }

        protected void TraceRect(float x, float y, float w, float h, Color32 color)
        {
            if (w <= 0 || h <= 0 || area.width <= 0 || area.height <= 0) return;
            int left = Mathf.Clamp(Mathf.CeilToInt((x - area.xMin) * Resolution), 0, width);
            int right = Mathf.Clamp(Mathf.CeilToInt((x + w - area.xMin) * Resolution - .50f), 0, width);
            if (right == left && w >= .9f) right = Mathf.Min(width, left + 1);
            int bottom = Mathf.Clamp(Mathf.CeilToInt((y - area.yMin) * Resolution), 0, height);
            int top = Mathf.Clamp(Mathf.CeilToInt((y + h - area.yMin) * Resolution - .50f), 0, height);
            if (left >= right) return;
            for (int row = bottom; row < top; row++)
                Array.Fill(pixels, color, row * width + left, right - left);
        }

        protected void TraceLine(Vector2 start, Vector2 end, float thickness, Color32 color)
        {
            Vector2 step = end - start;
            int length = Mathf.Max(1, Mathf.CeilToInt(Mathf.Max(Mathf.Abs(step.x), Mathf.Abs(step.y)) * Resolution));
            for (int i = 0; i <= length; i++)
            {
                Vector2 item = start + step * (i / (float)length);
                TraceRect(item.x - thickness * .5f, item.y - thickness * .5f, thickness, thickness, color);
            }
        }

        protected void PublishTrace()
        {
            pixelsTexture.SetPixels32(pixels);
            pixelsTexture.Apply(false, false);
        }

        protected override void OnDestroy()
        {
            if (pixelsTexture != null) Destroy(pixelsTexture);
            base.OnDestroy();
        }
    }
}

