import math
import unittest

import numpy as np

from pose_angles import NeutralCalibration, YawEstimate, estimate_yaw


def synthetic_person(shoulder_angle, hip_angle):
    """Project a torso with a known rotation into a non-square camera."""
    height, width = 180, 320
    fx, fy, cx, cy = 275.0, 263.0, 149.0, 84.0
    depth = np.zeros((height, width), dtype=np.float32)
    landmarks = {}
    for joint, angle, breadth, centre_y in (
        ("shoulder", shoulder_angle, 0.42, -0.19),
        ("hip", hip_angle, 0.31, 0.24),
    ):
        a = math.radians(angle)
        for side, sign in (("left", 1), ("right", -1)):
            x = 0.18 + sign * breadth / 2 * math.cos(a)
            z = 2.30 - sign * breadth / 2 * math.sin(a)
            u, v = cx + fx * x / z, cy + fy * centre_y / z
            px, py = round(u), round(v)
            depth[py-2:py+3, px-2:px+3] = z
            depth[py, px] = np.nan
            landmarks[f"{side}_{joint}"] = dict(x=u / width, y=v / height, visibility=1.0)
    return landmarks, depth, (fx, fy, cx, cy)


class PoseAnglesTests(unittest.TestCase):
    def test_whole_body_rotation_has_no_twist(self):
        calibration = NeutralCalibration(required=1)
        calibration.observe(estimate_yaw(*synthetic_person(0, 0)))
        for angle in (-45, 0, 45):
            with self.subTest(angle=angle):
                moved = estimate_yaw(*synthetic_person(angle, angle))
                np.testing.assert_allclose(calibration.angles(moved), [angle, angle, 0], atol=1e-3)

    def test_signed_yaw_and_relative_torso_twist(self):
        calibration = NeutralCalibration(required=2)
        neutral = estimate_yaw(*synthetic_person(-14, -8))
        self.assertFalse(calibration.observe(neutral))
        self.assertTrue(calibration.observe(neutral))
        moved = estimate_yaw(*synthetic_person(26, -18))
        self.assertAlmostEqual(moved.shoulder, 26, places=3)
        self.assertAlmostEqual(moved.hip, -18, places=3)
        np.testing.assert_allclose(calibration.angles(moved), [40, -10, 50], atol=1e-3)

    def test_low_visibility_and_confidence_do_not_reuse_previous_angles(self):
        lm, depth, intrinsics = synthetic_person(0, 0)
        calibration = NeutralCalibration(required=1)
        calibration.observe(estimate_yaw(lm, depth, intrinsics))
        lm["left_hip"]["visibility"] = 0.1
        estimate = estimate_yaw(lm, depth, intrinsics)
        self.assertEqual(estimate.joints["left_hip"].quality, "low_visibility")
        self.assertAlmostEqual(calibration.angles(estimate)[0], 0)
        self.assertEqual(calibration.angles(estimate)[1:], (None, None))
        low_confidence = np.zeros_like(depth)
        estimate = estimate_yaw(lm, depth, intrinsics, low_confidence)
        self.assertEqual(calibration.angles(estimate), (None, None, None))
        self.assertEqual(estimate.joints["left_shoulder"].quality, "missing_depth")

    def test_unstable_or_missing_frames_restart_calibration(self):
        calc = NeutralCalibration(required=3)
        flat = estimate_yaw(*synthetic_person(0, 0))
        tilted = estimate_yaw(*synthetic_person(12, 2))
        calc.observe(flat)
        calc.observe(flat)
        calc.observe(tilted)
        self.assertEqual(calc.progress, 1)
        self.assertFalse(calc.ready)
        calc.observe(YawEstimate(None, 2.0, {}))
        self.assertEqual(calc.progress, 0)
        calc.observe(tilted)
        calc.observe(tilted)
        self.assertTrue(calc.observe(tilted))
        calc.reset()
        self.assertEqual(calc.angles(tilted), (None, None, None))

    def test_circular_difference(self):
        calc = NeutralCalibration(required=2)
        joints = estimate_yaw(*synthetic_person(179, 178)).joints
        calc.observe(YawEstimate(179.0, 178.0, joints))
        calc.observe(YawEstimate(-179.0, 178.0, joints))
        self.assertEqual(calc.angles(YawEstimate(-177.0, -178.0, {})), (3.0, 4.0, -1.0))

    def test_mixed_depth_and_invalid_calibration_parameters(self):
        lm, depth, intrinsics = synthetic_person(0, 0)
        landmark = lm["right_shoulder"]
        px = round(landmark["x"] * depth.shape[1])
        py = round(landmark["y"] * depth.shape[0])
        patch = depth[py-2:py+3, px-2:px+3]
        patch.flat[:12] = 4.2
        estimate = estimate_yaw(lm, depth, intrinsics)
        self.assertIsNone(estimate.shoulder)
        self.assertEqual(estimate.joints["right_shoulder"].quality, "depth_edge")
        with self.assertRaises(ValueError):
            estimate_yaw(lm, depth, (0.0, 100.0, 20.0, 20.0))


if __name__ == "__main__":
    unittest.main()
