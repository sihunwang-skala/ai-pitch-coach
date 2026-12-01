import math
import unittest

from compare_trial import align, difference, middle, report, webcam_yaw


def camera(t, yaw):
    pose = [[0.5, 0.5, 0, 0.9] for _ in range(33)]
    world = [[0, 0, 0] for _ in pose]
    for left, right in ((11, 12), (23, 24)):
        world[left] = [0.2 * math.cos(math.radians(yaw)), 0, -0.2 * math.sin(math.radians(yaw))]
        world[right] = [-v for v in world[left]]
    return {"t": t, "pose": pose, "pose_world": world}


def sample(t, seq, angle):
    return {"t_ms": t + 10, "frame_t_ms_est": t, "frame_seq": seq,
            "source": "cable", "connection": "connected", "calibration": "ready",
            "angles": {"shoulder": angle, "hip": angle, "twist": 0}}


def experiment(samples, holds=()):
    return {"format": "captainq-lidar-experiment-v1", "duration_ms": 1500,
            "samples": samples, "holds": list(holds)}


class CompareTrialTest(unittest.TestCase):
    def test_right_positive_and_wraparound(self):
        for n in (-170, -15, 0, 45, 150):
            self.assertAlmostEqual(webcam_yaw(camera(0, n), 11, 12), n)
        self.assertEqual(abs(middle([179, -179])), 180)
        self.assertEqual(difference(179, -179), -2)

    def test_missing_depth_is_independent_of_webcam_visibility(self):
        cam = camera(0.2, 0)
        cam["pose"][24][1] = 1.1
        s = sample(200, 2, 0)
        s["angles"].update(shoulder=None, twist=None)
        row, = align(experiment([s]), {"schema": "research-1", "frames": [cam]})
        self.assertEqual(row, (200, (0, None), (None, 0, None)))

    def test_prestart_duplicates_misses_and_timestamp_tolerance(self):
        samples = [sample(-5, 1, 20), sample(200, 2, 0),
                   dict(sample(200, 2, 0), t_ms=300), dict(sample(700, 3, 45), calibration="needed")]
        times = {"schema": "research-1", "frames": [camera(0.2, 0)]}
        rows = align(experiment(samples), times)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1], (300, (0, 0), (None, None, None)))
        self.assertEqual(rows[2], (700, (None, None), (None, None, None)))

    def test_same_frame_numbers_after_receiver_restart(self):
        first = dict(sample(200, 13, 5), receiver_run_id="first")
        second = dict(sample(900, 13, 40), receiver_run_id="second")
        samples = [first, dict(first, t_ms=280), dict(sample(330, 15, 7), receiver_run_id="first"),
                   {"t_ms": 500, "connection": "unreachable"},
                   second, dict(sample(1200, 15, 48), receiver_run_id="second"),
                   dict(second, t_ms=1350)]
        rows = align(experiment(samples), {"schema": "research-1", "frames": []})
        self.assertEqual([(t, lidar[0]) for t, _, lidar in rows],
                         [(200, 5), (280, None), (330, 7), (500, None),
                          (900, 40), (1200, 48), (1350, None)])

    def test_same_pose_after_neutral_has_zero_sensor_difference(self):
        holds = [{"target_deg": 0, "start_ms": 0, "end_ms": 500},
                 {"target_deg": 30, "start_ms": 700, "end_ms": 1200}]
        cam = {"schema": "research-1", "frames": [camera(0.2, 10), camera(0.9, 40)]}
        doc = experiment([sample(200, 1, 0), sample(900, 2, 30)], holds)
        self.assertIn("| 0.70–1.20 | 30° | 어깨 | 1 | 1 (100%) | 1 (100%) | 1 | 30.0° | 30.0° | 0.0° |", report(doc, cam))
        doc["samples"][0]["source"] = "demo"
        with self.assertRaises(ValueError):
            report(doc, cam)

    def test_matching_recordings_and_legacy_exports(self):
        cam = {"schema": "research-1", "frames": []}
        doc = experiment([])
        self.assertTrue(any("구형 파일" in line for line in report(doc, cam)))
        doc["recording_id"] = "a"
        for other in (None, "b"):
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, "녹화 ID"):
                report(doc, dict(cam, recording_id=other))
        self.assertFalse(any("구형 파일" in line for line in report(doc, dict(cam, recording_id="a"))))

    def test_manual_windows_and_missing_neutral(self):
        cam = {"schema": "research-1", "frames": [camera(0.9, 40)]}
        doc = experiment([sample(200, 1, 0), sample(900, 2, 30)])
        holds = [{"target_deg": 0, "start_ms": 0, "end_ms": 500},
                 {"target_deg": 45, "start_ms": 700, "end_ms": 1200}]
        lines = report(doc, cam, holds)
        self.assertTrue(any("영상에서 지정" in line for line in lines))
        self.assertIn("| 0.70–1.20 | 45° | 어깨 | 1 | 1 (100%) | 1 (100%) | 0 | — | 30.0° | — |", lines)
        for start, end in ((300, 1000), (800, 700), (700, 1600), (float("nan"), 900)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                report(doc, cam, [holds[0], dict(holds[1], start_ms=start, end_ms=end)])
