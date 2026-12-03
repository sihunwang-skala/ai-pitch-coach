"""Validate the input budget before removing unusable observations from a recording."""
from collections import deque
import math


MAX_SECONDS = 2 * 3600
MAX_FRAMES = 72_001
MAX_FRAMES_PER_SECOND = 20
MAX_SLIDES = 2_000
MAX_HANDS = 4  # vision.worker.js can return four detections without a presenter wrist hint.
ADJUSTED = "_timeline_adjusted"
WARNING = "일부 모션 프레임이나 장표 시각을 보정해 분석했습니다."


def number(value):
    return type(value) in (int, float) and -1e12 <= value <= 1e12 and math.isfinite(value)


def _point(value, size):
    return isinstance(value, (list, tuple)) and len(value) == size and all(number(n) for n in value)


def _frame_measurements_ok(row):
    for field in ("yaw", "pitch", "smile", "people", "faces", "lwVis", "rwVis", "gQ", "hy", "tw"):
        if row.get(field) is not None and not number(row[field]):
            return False
    if row.get("face") and any(not number(row.get(field)) for field in ("yaw", "pitch", "smile")):
        return False
    for field in ("nose", "ls", "rs", "lw", "rw"):
        if row.get(field) is not None and not _point(row[field], 2):
            return False
    hands = row.get("hd")
    if hands is not None and (not isinstance(hands, list) or len(hands) > MAX_HANDS or
                              not all(_point(hand, 5) for hand in hands)):
        return False
    for field in ("fc", "hs"):
        scores = row.get(field)
        if scores is not None and (not isinstance(scores, dict) or len(scores) > 64 or
                                   not all(number(n) for n in scores.values())):
            return False
    kinds = row.get("hk")
    return kinds is None or (isinstance(kinds, list) and len(kinds) <= 16 and
                             all(isinstance(k, str) and len(k) <= 64 for k in kinds))


def normalize(timeline, duration=None, *, stored=False):
    """Keep absolute validation independent of file length, camera quality and dropped rows."""
    if not isinstance(timeline, dict):
        raise ValueError("timeline은 JSON 객체여야 합니다")
    if duration is not None and (not number(duration) or duration < 0):
        raise ValueError("녹화 길이가 유효하지 않습니다")
    result = timeline.copy()
    # Intake always derives the marker. Queued and saved inputs carry it into the report.
    adjusted = result.pop(ADJUSTED, None) is True and stored
    for key, cap in (("frames", MAX_FRAMES), ("slides", MAX_SLIDES)):
        rows = timeline.get(key)
        if rows is None:
            continue
        if not isinstance(rows, list) or len(rows) > cap:
            raise ValueError(f"{key}는 최대 {cap}개까지 가능합니다")
        previous = -1
        recent = deque(maxlen=MAX_FRAMES_PER_SECOND)
        kept = []
        for row in rows:
            t = row.get("t") if isinstance(row, dict) else None
            if stored and key == "frames" and not isinstance(t, (int, float)):
                # Older recordings can contain observations with no numeric clock.
                adjusted = True
                continue
            if not number(t) or not 0 <= t <= MAX_SECONDS or previous > t:
                raise ValueError(f"{key} 시각은 허용 범위 안에서 증가해야 합니다")
            previous = t
            if key == "frames":
                if len(recent) == MAX_FRAMES_PER_SECOND and t - recent[0] < 1 - 1e-9:
                    raise ValueError("초당 모션 프레임 수가 허용 범위를 넘습니다")
                recent.append(t)
                if not _frame_measurements_ok(row):
                    adjusted = True
                    continue
            else:
                end = row.get("end", t)
                if not number(end) or not t <= end <= MAX_SECONDS:
                    raise ValueError("장표 종료 시각이 허용 범위를 벗어났습니다")
                for field in ("n", "page"):
                    if field in row and (field == "n" or row[field] is not None):
                        if type(row[field]) is not int or not 1 <= row[field] <= MAX_SLIDES:
                            raise ValueError("장표 번호가 허용 범위를 벗어났습니다")
                if duration is not None and t <= duration < end:
                    row = {**row, "end": duration}
                    adjusted = True
            if duration is not None and t > duration:
                adjusted = True
                continue
            kept.append(row)
        result[key] = kept
    if adjusted:
        result[ADJUSTED] = True
    return result


def valid_frames(raw_frames):
    """Kept for offline callers that only have a saved frame list."""
    return normalize({"frames": raw_frames or []}, stored=True)["frames"]
