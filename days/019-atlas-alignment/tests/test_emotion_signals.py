import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from signals import EMOTIONS, EyeSample, TemporalEye, read_replay


class EmotionSignalsTest(unittest.TestCase):
    def setUp(self):
        self.eye = TemporalEye(dict(still_uv_s=.18, saccade_on_uv_s=1.7,
                                    saccade_off_uv_s=.85, fixation_s=.13, stale_s=.4))

    def test_events_quality_and_missing_measurements(self):
        for i in range(31):
            t = i / 10
            gaze = (.2, .5) if i < 15 else (.8, .5)
            self.eye.add(EyeSample(t, gaze, 3 + t / 10, int(i >= 23)))
        values = self.eye.summary()
        self.assertGreater(values["fixation_ms"], 500)
        self.assertAlmostEqual(values["saccade_uv"], .6)
        self.assertAlmostEqual(values["saccade_uv_s"], 6)
        self.assertAlmostEqual(values["blinks_min"], 20)
        self.assertAlmostEqual(values["dilation_mm_s"], .1)
        self.assertLess(values["coverage"], 1)
        self.assertIsNone(values["pupil_delta_mm"])

    def test_baseline_is_causal_and_gap_resets_it(self):
        for i in range(121):
            self.eye.add(EyeSample(i / 10, (.5, .5), 4 + int(i >= 71), None))
        self.assertAlmostEqual(self.eye.summary()["pupil_delta_mm"], 50 / 51)
        self.assertFalse(self.eye.add(EyeSample(12., (.5, .5), 4, 0)))
        self.eye.add(EyeSample(14., (.5, .5), 4, 0))
        self.assertIsNone(self.eye.summary()["pupil_delta_mm"])
        self.assertIsNone(self.eye.summary()["blinks_min"])

    def test_invalid_capture_and_synthetic_fixture(self):
        sample = EyeSample.from_packet(dict(gaze_t=1, valid=0, gx=.5, gy=.5,
                                            pupil_l=3.8, pupil_r=-1, blink=2))
        self.assertEqual(sample, EyeSample(1, None, None, 2))
        self.assertEqual({label for _, label in read_replay(ROOT / "assets/emotion_demo.csv")}, set(EMOTIONS))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "replay.csv"
            path.write_text("timestamp_s,emotion,valid,gx,gy,pupil_l,pupil_r,blink\n0,Neutrality,1,.5,.5,3,3,0\n0,Fear,1,.5,.5,3,3,0\n")
            rows = read_replay(path)
            self.assertEqual(next(rows)[1], "Neutral")
            with self.assertRaisesRegex(ValueError, "Non-increasing"):
                next(rows)


if __name__ == "__main__":
    unittest.main()
