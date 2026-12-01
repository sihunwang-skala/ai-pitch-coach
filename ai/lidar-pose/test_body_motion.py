import time
import unittest

import numpy as np

from body_motion import measure_motion
from pose_angles import JointSample, NeutralCalibration, estimate_yaw
from viewer import Session, synthetic_input


def pose(yaw=0, pitch=0, advance=0, left_arm="relaxed", right_arm="relaxed"):
    """Independent articulated 3D fixture, before pinhole projection or depth noise."""
    a, b = np.radians([yaw, pitch])
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    tilt = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    hips = np.array([0, 0, 2.1 - advance])
    joints = {}
    for side, sign, gesture in (("left", 1, left_arm), ("right", -1, right_arm)):
        shoulder = np.array([sign * .2, -.50, 0])
        upper = lower = np.array([sign * .05, .24, 0])
        if gesture == "forward":
            upper = lower = np.array([sign * .04, .03, -.24])
        elif gesture == "side":
            upper = lower = np.array([sign * .24, .04, 0])
        elif gesture == "diagonal":
            upper = lower = np.array([sign * .18, 0, -.18])
        elif gesture == "bent":
            upper, lower = np.array([0, .23, 0]), np.array([0, 0, -.24])
        elif gesture == "raised":
            upper = lower = np.array([0, -.20, -.15])
        for name, local in (("hip", [sign * .15, 0, 0]), ("shoulder", shoulder),
                            ("elbow", shoulder + upper), ("wrist", shoulder + upper + lower)):
            joints[f"{side}_{name}"] = JointSample(tuple(hips + turn @ tilt @ local), "ok")
    return joints


class BodyMotionTests(unittest.TestCase):
    neutral = (2.1, 2.1, 0)

    def test_translation_and_lean_are_independent(self):
        for yaw in (-40, 0, 45):
            for advance, pitch in ((.20, 0), (-.18, 0), (0, 20), (0, -15), (.20, 20)):
                with self.subTest(yaw=yaw, advance=advance, pitch=pitch):
                    m = measure_motion(pose(yaw, pitch, advance), self.neutral)
                    self.assertAlmostEqual(m["advance_cm"], advance * 100)
                    self.assertAlmostEqual(m["lean_deg"], pitch)
                    self.assertIsNone(m["left_arm"]["reach"])

    def test_reach_uses_body_axes_and_elbow_extension(self):
        for side in ("left", "right"):
            for gesture in ("forward", "side", "diagonal", "bent"):
                for yaw in (-45, 0, 50):
                    with self.subTest(side=side, gesture=gesture, yaw=yaw):
                        m = measure_motion(pose(yaw, 18, .15, **{f"{side}_arm": gesture}), self.neutral)
                        arm = m[f"{side}_arm"]
                        self.assertEqual(arm["reach"], None if gesture == "bent" else gesture)
                        self.assertAlmostEqual(arm["elbow_deg"], 90 if gesture == "bent" else 180)
                        if gesture == "forward":
                            self.assertAlmostEqual(arm["forward_cm"], 48)

    def test_raising_an_arm_does_not_count_as_forward_reach(self):
        for yaw in (-40, 0, 45):
            m = measure_motion(pose(yaw, left_arm="raised"), self.neutral)
            self.assertAlmostEqual(m["left_arm"]["elbow_deg"], 180)
            self.assertIsNone(m["left_arm"]["reach"])

    def test_invalid_arm_does_not_invalidate_other_arm_or_torso(self):
        for bad in (JointSample(None, "low_visibility"), JointSample((0, 0, 4), "ok")):
            joints = pose(left_arm="forward", right_arm="side")
            joints["left_wrist"] = bad
            m = measure_motion(joints, self.neutral)
            self.assertIsNone(m["left_arm"])
            self.assertEqual(m["right_arm"]["reach"], "side")
            self.assertEqual(m["advance_cm"], 0)

    def test_demo_rgbd_exercises_all_four_phases_and_reset(self):
        session = Session("demo")
        def send(seconds):
            session.update(*synthetic_input(seconds))
            return session.status()["movement"]
        send(0)
        self.assertTrue(session.command("calibrate"))
        for _ in range(12):
            neutral = send(0)
        self.assertEqual(neutral["advance_cm"], 0)
        self.assertAlmostEqual(send(2)["advance_cm"], 22, delta=.3)
        self.assertGreater(send(6)["lean_deg"], 15)
        self.assertEqual(send(10)["left_arm"]["reach"], "forward")
        self.assertEqual(send(14)["right_arm"]["reach"], "side")
        frame, points = synthetic_input(10)
        points["left_wrist"]["visibility"] = 0
        session.update(frame, points)
        self.assertIsNone(session.status()["movement"]["left_arm"])
        self.assertIsNotNone(session.status()["angles"])
        session.captured = time.monotonic() - 2
        self.assertIsNone(session.status()["movement"])
        send(0)
        self.assertTrue(session.command("reset"))
        self.assertIsNone(session.status()["movement"])

    def test_camera_depth_motion_interrupts_neutral_calibration(self):
        ref = NeutralCalibration(required=3)
        def observe(seconds):
            frame, points = synthetic_input(seconds)
            estimate = estimate_yaw(points, frame.depth, frame.intrinsics)
            # Isolate depth changes from the demo's simultaneous yaw.
            return ref.observe(type(estimate)(0., 0., estimate.joints))
        observe(0)
        observe(0)
        self.assertFalse(observe(2))
        self.assertEqual(ref.progress, 1)
        observe(2)
        self.assertTrue(observe(2))
        self.assertAlmostEqual(ref.motion_reference[1], 1.73, places=2)
