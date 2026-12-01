"""Torso yaw from aligned RGB landmarks and axial LiDAR depth in metres.

Use an upright, level camera. RGB x increases to the right, y down, and depth
z away from the camera. With an unmirrored image of a person facing the camera,
turning to *their* right brings their left shoulder closer (positive yaw).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import atan2, degrees, hypot, isfinite

import numpy as np
from body_motion import torso_from


LANDMARK_IDS = {
    "left_shoulder": 11,
    "right_shoulder": 12,
    "left_elbow": 13,
    "right_elbow": 14,
    "left_wrist": 15,
    "right_wrist": 16,
    "left_hip": 23,
    "right_hip": 24,
}


@dataclass(frozen=True)
class JointSample:
    xyz: tuple[float, float, float] | None
    quality: str


@dataclass(frozen=True)
class YawEstimate:
    shoulder: float | None
    hip: float | None
    joints: dict[str, JointSample]

    @classmethod
    def from_joints(cls, joints):
        return cls(_pair_yaw(joints["left_shoulder"], joints["right_shoulder"]),
                   _pair_yaw(joints["left_hip"], joints["right_hip"]), joints)


def _field(item, name, default=None):
    if isinstance(item, Mapping):
        return item.get(name, default)
    return getattr(item, name, default)


def _intrinsics_values(intrinsics):
    if _field(intrinsics, "fx") is not None:
        values = tuple(_field(intrinsics, key) for key in ("fx", "fy", "cx", "cy"))
    else:
        matrix = np.asarray(intrinsics)
        if matrix.shape == (3, 3):
            values = (matrix[0, 0], matrix[1, 1], matrix[0, 2], matrix[1, 2])
        else:
            values = tuple(matrix)
    if len(values) != 4 or not all(isfinite(value) for value in values):
        raise ValueError("Expected finite depth-camera intrinsics (fx, fy, cx, cy)")
    if values[0] <= 0 or values[1] <= 0:
        raise ValueError("Camera focal lengths must be positive")
    return values


def _joint_sample(landmark, depth, intrinsics, confidence):
    if landmark is None:
        return JointSample(None, "missing_landmark")
    x, y = _field(landmark, "x"), _field(landmark, "y")
    visibility = _field(landmark, "visibility", 1.0)
    if x is None or y is None or not isfinite(x) or not isfinite(y):
        return JointSample(None, "missing_landmark")
    if not (0 <= x < 1 and 0 <= y < 1):
        return JointSample(None, "out_of_frame")
    if visibility is None or not isfinite(visibility) or visibility < 0.6:
        return JointSample(None, "low_visibility")

    height, width = depth.shape
    u, v = x * width, y * height
    px, py = min(width - 1, round(u)), min(height - 1, round(v))
    radius = max(1, min(4, round(min(width, height) * 0.01)))
    rows = slice(max(0, py - radius), min(height, py + radius + 1))
    cols = slice(max(0, px - radius), min(width, px + radius + 1))
    patch = depth[rows, cols]
    usable = np.isfinite(patch) & (patch > 0)
    if confidence is not None:
        # ARKit confidence map: 0 low, 1 medium, 2 high.
        usable &= confidence[rows, cols] >= 1
    values = patch[usable]
    if values.size < max(3, (patch.size + 2) // 3):
        return JointSample(None, "missing_depth")

    z = float(np.median(values))
    # At a silhouette, half the neighbourhood can belong to the background.
    # Abstain when there is no clearly dominant group of similar depths.
    inliers = values[np.abs(values - z) <= max(0.04, 0.02 * z)]
    if inliers.size < 0.6 * values.size:
        return JointSample(None, "depth_edge")
    z = float(np.median(inliers))
    fx, fy, cx, cy = intrinsics
    return JointSample(((u - cx) * z / fx, (v - cy) * z / fy, z), "ok")


def _pair_yaw(left, right):
    if left.xyz is None or right.xyz is None:
        return None
    lx, _, lz = left.xyz
    rx, _, rz = right.xyz
    # A collapsed pair or a body/background mix has no usable torso direction.
    if not 0.08 <= hypot(lx - rx, rz - lz) <= 0.85:
        return None
    return degrees(atan2(rz - lz, lx - rx))


def estimate_yaw(landmarks, depth, intrinsics, confidence=None):
    """Estimate uncalibrated shoulder and hip headings independently.

    landmarks accepts a 33-point MediaPipe sequence or a mapping keyed by the
    names in LANDMARK_IDS. intrinsics must describe the depth resolution.
    The optional confidence map must match the depth shape and use ARKit levels.
    """
    depth = np.asarray(depth)
    if depth.ndim != 2 or depth.size == 0:
        raise ValueError("Depth must be a nonempty H x W array in metres")
    if confidence is not None:
        confidence = np.asarray(confidence)
        if confidence.shape != depth.shape:
            raise ValueError("Depth and confidence maps must have the same dimensions")
    intrinsics = _intrinsics_values(intrinsics)
    joints = {}
    for name, index in LANDMARK_IDS.items():
        if isinstance(landmarks, Mapping):
            landmark = landmarks.get(name)
        else:
            landmark = landmarks[index] if landmarks is not None and index < len(landmarks) else None
        joints[name] = _joint_sample(landmark, depth, intrinsics, confidence)
    return YawEstimate.from_joints(joints)


def _signed_difference(angle, reference):
    return (angle - reference + 180.0) % 360.0 - 180.0


class NeutralCalibration:
    """Collect a short consecutive stable sequence, then freeze its baseline."""

    def __init__(self, required=12):
        if required < 1:
            raise ValueError("At least one calibration frame is required")
        self.required = required
        self.reset()

    def reset(self):
        self._samples = []
        self._postures = []
        self.motion_reference = None
        self._reference = None

    @property
    def ready(self):
        return self._reference is not None

    @property
    def progress(self):
        return len(self._samples)

    def observe(self, estimate):
        if self.ready:
            return True
        torso = torso_from(estimate.joints)
        if estimate.shoulder is None or estimate.hip is None or torso is None:
            self.reset()
            return False
        pair = (estimate.shoulder, estimate.hip)
        if self._postures:
            first_z, first_hip_z, first_lean = self._postures[0]
            if (abs(torso.shoulder_z - first_z) > 0.05 or abs(torso.hip_z - first_hip_z) > 0.05
                    or abs(torso.lean_deg - first_lean) > 5):
                self.reset()
        if self._samples and any(
            abs(_signed_difference(value, first)) > 5.0
            for value, first in zip(pair, self._samples[0])
        ):
            self.reset()
        self._postures.append(torso.baseline)
        self._samples.append(pair)
        if self.progress == self.required:
            reference = []
            for values in zip(*self._samples):
                offsets = [_signed_difference(value, values[0]) for value in values]
                reference.append(values[0] + float(np.median(offsets)))
            self._reference = tuple(reference)
            self.motion_reference = np.median(self._postures, axis=0)
        return self.ready

    def angles(self, estimate):
        """Relative shoulder yaw, hip yaw, and torso twist in degrees.

        Unavailable headings remain None on the current frame. Twist is valid
        only when both headings are observable during that same frame.
        """
        if not self.ready:
            return None, None, None
        shoulder = None
        hip = None
        if estimate.shoulder is not None:
            shoulder = _signed_difference(estimate.shoulder, self._reference[0])
        if estimate.hip is not None:
            hip = _signed_difference(estimate.hip, self._reference[1])
        twist = None if shoulder is None or hip is None else _signed_difference(shoulder, hip)
        return shoulder, hip, twist
