"""Display-only motion estimates from surface depth, in a fixed level camera."""

from dataclasses import dataclass
from math import acos, atan2, degrees

import numpy as np


@dataclass(frozen=True)
class Torso:
    shoulder_z: float
    hip_z: float
    lean_deg: float
    left: np.ndarray
    front: np.ndarray

    @property
    def baseline(self):
        return (self.shoulder_z, self.hip_z, self.lean_deg)


def torso_from(joints):
    names = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")
    if any(k not in joints or joints[k].xyz is None for k in names):
        return None
    ls, rs, lh, rh = (np.asarray(joints[k].xyz, dtype=float) for k in names)
    shoulders, hips = (ls + rs) / 2, (lh + rh) / 2
    up = shoulders - hips
    left = ls - rs
    width = np.linalg.norm(left)
    pelvis = lh - rh
    pelvis_width = np.hypot(pelvis[0], pelvis[2])
    if width < 0.08 or pelvis_width < 0.08 or -up[1] < 0.12 or np.linalg.norm(up) > 0.85:
        return None
    left /= width
    front = np.cross(left, up)
    length = np.linalg.norm(front)
    if length < 0.12:
        return None
    # Forward tilt is measured against vertical, using the pelvis heading on the floor.
    forward_offset = (up[0] * pelvis[2] - up[2] * pelvis[0]) / pelvis_width
    return Torso(shoulders[2], hips[2], degrees(atan2(forward_offset, -up[1])), left, front / length)


def arm_motion(joints, side, torso):
    positions = []
    for joint in ("shoulder", "elbow", "wrist"):
        sample = joints[f"{side}_{joint}"]
        if sample.xyz is None:
            return None, {"joint": joint, "reason": sample.quality}
        positions.append(np.asarray(sample.xyz))
    shoulder, elbow, wrist = positions
    upper, lower = elbow - shoulder, wrist - elbow
    upper_length, lower_length = np.linalg.norm(upper), np.linalg.norm(lower)
    # Reject collapsed segments and common foreground/background depth swaps.
    if not (0.10 <= upper_length <= 0.50 and 0.10 <= lower_length <= 0.50
            and 0.5 <= upper_length / lower_length <= 2):
        return None, {"reason": "inconsistent_length"}
    cosine = np.dot(-upper, lower) / (upper_length * lower_length)
    elbow_deg = degrees(acos(float(np.clip(cosine, -1, 1))))
    if torso is None:
        return {"elbow_deg": round(elbow_deg, 1), "reach": None}, {"reason": "torso_unavailable"}
    offset = wrist - shoulder
    forward = float(np.dot(offset, torso.front))
    outward = float(np.dot(offset, torso.left)) * (1 if side == "left" else -1)
    reach = None
    # Provisional demo thresholds, scaled to the observed arm length.
    vertical = abs(float(np.dot(offset, np.cross(torso.front, torso.left))))
    if elbow_deg >= 145 and max(forward, outward) >= vertical:
        threshold = 0.55 * (upper_length + lower_length)
        if forward >= threshold and outward >= threshold:
            reach = "diagonal"
        elif forward >= threshold:
            reach = "forward"
        elif outward >= threshold:
            reach = "side"
    return {"elbow_deg": round(elbow_deg, 1), "forward_cm": round(forward * 100, 1),
            "outward_cm": round(outward * 100, 1), "reach": reach}, None


def measure_motion(estimate, reference):
    if reference is None:
        return None
    joints = estimate.joints
    hip_advance = None
    if estimate.hip is not None:
        hip_z = (joints["left_hip"].xyz[2] + joints["right_hip"].xyz[2]) / 2
        hip_advance = round(float(reference[1] - hip_z) * 100, 1)
    torso = None
    if estimate.shoulder is not None and estimate.hip is not None:
        torso = torso_from(joints)
    left_arm, left_issue = arm_motion(joints, "left", torso)
    right_arm, right_issue = arm_motion(joints, "right", torso)
    return {
        "hip_advance_cm": hip_advance,
        "advance_cm": hip_advance,  # Older rehearsal pages read this key.
        "lean_deg": round(torso.lean_deg - reference[2], 1) if torso else None,
        "left_arm": left_arm, "right_arm": right_arm,
        "arm_issues": {"left": left_issue, "right": right_issue},
    }
