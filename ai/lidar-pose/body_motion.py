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
    samples = [joints.get(f"{side}_{joint}") for joint in ("shoulder", "elbow", "wrist")]
    if any(sample is None or sample.xyz is None for sample in samples):
        return None
    shoulder, elbow, wrist = (np.asarray(sample.xyz) for sample in samples)
    upper, lower = elbow - shoulder, wrist - elbow
    upper_length, lower_length = np.linalg.norm(upper), np.linalg.norm(lower)
    # Reject collapsed segments and common foreground/background depth swaps.
    if not (0.10 <= upper_length <= 0.50 and 0.10 <= lower_length <= 0.50
            and 0.5 <= upper_length / lower_length <= 2):
        return None
    cosine = np.dot(-upper, lower) / (upper_length * lower_length)
    elbow_deg = degrees(acos(float(np.clip(cosine, -1, 1))))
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
            "outward_cm": round(outward * 100, 1), "reach": reach}


def measure_motion(joints, reference):
    torso = torso_from(joints)
    if torso is None or reference is None:
        return None
    shoulder_delta = reference[0] - torso.shoulder_z
    hip_delta = reference[1] - torso.hip_z
    # Only the depth displacement shared by shoulders and hips counts as translation.
    common = 0.0
    if shoulder_delta * hip_delta > 0:
        common = float(np.copysign(min(abs(shoulder_delta), abs(hip_delta)), hip_delta))
    return {"advance_cm": round(common * 100, 1), "lean_deg": round(torso.lean_deg - reference[2], 1),
            "left_arm": arm_motion(joints, "left", torso), "right_arm": arm_motion(joints, "right", torso)}
