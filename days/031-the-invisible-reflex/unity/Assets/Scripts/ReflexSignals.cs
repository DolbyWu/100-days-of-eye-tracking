using System;
using UnityEngine;

namespace RotationGaze
{
    internal sealed class HeadHistory
    {
        private struct Frame { public double time; public Quaternion pose; }
        private readonly Frame[] frames = new Frame[512];
        private int next, count;

        public void Reset() { next = count = 0; }

        public void Add(double time, Quaternion pose)
        {
            if (count != 0 && time <= frames[(next + frames.Length - 1) % frames.Length].time) return;
            frames[next] = new Frame { time = time, pose = pose };
            next = (next + 1) % frames.Length;
            count = Mathf.Min(count + 1, frames.Length);
        }

        public bool TryAt(double time, out Quaternion pose)
        {
            pose = Quaternion.identity;
            for (int i = 1; i < count; i++)
            {
                int index = (next + frames.Length - i) % frames.Length;
                Frame after = frames[index];
                Frame before = frames[(index + frames.Length - 1) % frames.Length];
                if (time > after.time) return false;
                if (time < before.time) continue;
                if (after.time - before.time > .06) return false;
                pose = Quaternion.Slerp(before.pose, after.pose, (float)((time - before.time) / (after.time - before.time)));
                return true;
            }
            return false;
        }
    }

    internal sealed class EyeBaseline
    {
        private Vector3 sum;
        private Vector3 neutral;
        private int count;
        private double start;
        public bool Ready { get; private set; }
        public void Reset() { Ready = false; start = 0; sum = Vector3.zero; count = 0; }

        public void Observe(Vector3 axis, double now, bool accept)
        {
            if (Ready) return;
            if (!accept) { Reset(); return; }
            if (count == 0) start = now;
            sum += axis;
            count++;
            if (count < 12 || now - start < .60) return;
            neutral = sum.normalized;
            Ready = true;
        }

        public bool TryRelative(Vector3 axis, bool valid, out float yaw, out float pitch)
        {
            yaw = pitch = float.NaN;
            if (!Ready || !valid) return false;
            yaw = Mathf.DeltaAngle(Yaw(neutral), Yaw(axis));
            pitch = Mathf.DeltaAngle(Pitch(neutral), Pitch(axis));
            return true;
        }

        private static float Yaw(Vector3 value) => Mathf.Atan2(value.x, value.z) * Mathf.Rad2Deg;
        private static float Pitch(Vector3 value) =>
            Mathf.Atan2(value.y, Mathf.Sqrt(value.x * value.x + value.z * value.z)) * Mathf.Rad2Deg;
    }
}

