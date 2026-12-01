import time
import unittest

import numpy as np

from body_motion import measure_motion
from pose_angles import JointSample, NeutralCalibration, YawEstimate, estimate_yaw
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

    def measure(self, joints):
        return measure_motion(YawEstimate.from_joints(joints), self.neutral)

    def test_translation_and_lean_are_independent(self):
        for yaw in (-40, 0, 45):
            for advance, pitch in ((.20, 0), (-.18, 0), (0, 20), (0, -15), (.20, 20), (.20, -20), (-.20, 20)):
                with self.subTest(yaw=yaw, advance=advance, pitch=pitch):
                    m = self.measure(pose(yaw, pitch, advance))
                    self.assertAlmostEqual(m["hip_advance_cm"], advance * 100)
                    self.assertEqual(m["advance_cm"], m["hip_advance_cm"])
                    self.assertAlmostEqual(m["lean_deg"], pitch)
                    self.assertIsNone(m["left_arm"]["reach"])

    def test_reach_uses_body_axes_and_elbow_extension(self):
        for side in ("left", "right"):
            for gesture in ("forward", "side", "diagonal", "bent"):
                for yaw in (-45, 0, 50):
                    with self.subTest(side=side, gesture=gesture, yaw=yaw):
                        m = self.measure(pose(yaw, 18, .15, **{f"{side}_arm": gesture}))
                        arm = m[f"{side}_arm"]
                        self.assertEqual(arm["reach"], None if gesture == "bent" else gesture)
                        self.assertAlmostEqual(arm["elbow_deg"], 90 if gesture == "bent" else 180)
                        if gesture == "forward":
                            self.assertAlmostEqual(arm["forward_cm"], 48)

    def test_raising_an_arm_does_not_count_as_forward_reach(self):
        for yaw in (-40, 0, 45):
            m = self.measure(pose(yaw, left_arm="raised"))
            self.assertAlmostEqual(m["left_arm"]["elbow_deg"], 180)
            self.assertIsNone(m["left_arm"]["reach"])

    def test_equal_shoulder_wrist_depth_can_mean_straight_or_bent_elbows(self):
        for side in ("left", "right"):
            for bent in (False, True):
                with self.subTest(side=side, bent=bent):
                    joints = pose()
                    shoulder = np.array(joints[f"{side}_shoulder"].xyz)
                    elbow = shoulder + [0, .17, -.18]
                    wrist = elbow + [0, -.17 if bent else .17, -.18]
                    joints[f"{side}_elbow"] = JointSample(elbow, "ok")
                    joints[f"{side}_wrist"] = JointSample(wrist, "ok")
                    arm = self.measure(joints)[f"{side}_arm"]
                    self.assertAlmostEqual(arm["forward_cm"], 36)
                    self.assertEqual(arm["reach"], None if bent else "forward")
                    joints[f"{side}_elbow"] = JointSample(wrist, "ok")
                    motion = self.measure(joints)
                    self.assertIsNone(motion[f"{side}_arm"])
                    self.assertEqual(motion["arm_issues"][side], {"reason": "inconsistent_length"})

    def test_invalid_arm_does_not_invalidate_other_arm_or_torso(self):
        cases = [(JointSample(None, reason), {"joint": "wrist", "reason": reason})
                 for reason in ("low_visibility", "out_of_frame", "missing_landmark", "missing_depth", "depth_edge")]
        cases.append((JointSample((0, 0, 4), "ok"), {"reason": "inconsistent_length"}))
        for bad, issue in cases:
            joints = pose(left_arm="forward", right_arm="side")
            joints["left_wrist"] = bad
            m = self.measure(joints)
            self.assertIsNone(m["left_arm"])
            self.assertEqual(m["arm_issues"], {"left": issue, "right": None})
            self.assertEqual(m["right_arm"]["reach"], "side")
            self.assertEqual(m["advance_cm"], 0)

    def test_partial_tracking_after_calibration_uses_only_current_frame(self):
        session = Session("cable")
        for _ in range(12):
            session.update(*synthetic_input(0))
        self.assertTrue(session.command("calibrate"))
        for _ in range(12):
            session.update(*synthetic_input(0))
        for joint, available, missing in (("left_hip", "shoulder", "hip"),
                                          ("right_shoulder", "hip", "shoulder")):
            with self.subTest(joint=joint):
                frame, points = synthetic_input(2)
                points[joint]["visibility"] = 0
                session.update(frame, points)
                state = session.status()
                self.assertFalse(state["tracking"])
                self.assertFalse(session.command("calibrate"))
                self.assertEqual(state["calibration"], "ready")
                self.assertIsNotNone(state["angles"][available])
                self.assertIsNone(state["angles"][missing])
                self.assertIsNone(state["angles"]["twist"])
                movement = state["movement"]
                self.assertIsNone(movement["lean_deg"])
                if missing == "hip":
                    self.assertIsNone(movement["hip_advance_cm"])
                else:
                    self.assertAlmostEqual(movement["hip_advance_cm"], 22, delta=.3)
                self.assertIn("elbow_deg", movement["left_arm"])
                self.assertIsNone(movement["left_arm"]["reach"])
                self.assertEqual(movement["arm_issues"]["left"], {"reason": "torso_unavailable"})
        session.update(frame, {})
        self.assertIsNone(session.status()["angles"])
        self.assertIsNone(session.status()["movement"])
        session.update(*synthetic_input(10))
        self.assertEqual(session.status()["movement"]["left_arm"]["reach"], "forward")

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
        self.assertEqual(session.status()["movement"]["arm_issues"]["left"],
                         {"joint": "wrist", "reason": "low_visibility"})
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
