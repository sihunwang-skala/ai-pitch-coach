"""Bounds shared by intake and the worker that knows the actual recording length."""
import math


MAX_SECONDS = 2 * 3600
MAX_FRAMES = 72_001
MAX_FRAMES_PER_SECOND = 20
MAX_SLIDES = 2_000
CLOCK_TOLERANCE = 1.0


def number(value):
    return type(value) in (int, float) and -1e12 <= value <= 1e12 and math.isfinite(value)


def _point(value, size):
    return isinstance(value, (list, tuple)) and len(value) == size and all(number(n) for n in value)


def valid_frames(raw_frames):
    """시각(t)이 숫자이고 인원(people)이 없거나 숫자인 프레임만. analyze·rescore가 같은 프레임을 보게 (구현기록 218)."""
    return [f for f in raw_frames or [] if isinstance(f, dict) and isinstance(f.get("t"), (int, float))
            and (f.get("people") is None or isinstance(f["people"], (int, float)))]


def validate(timeline, duration=None, *, stored=False):
    if not isinstance(timeline, dict):
        raise ValueError("timeline은 JSON 객체여야 합니다")
    limit = MAX_SECONDS if duration is None else min(MAX_SECONDS, duration + CLOCK_TOLERANCE)
    for key, cap in (("frames", MAX_FRAMES), ("slides", MAX_SLIDES)):
        rows = timeline.get(key)
        if rows is None:
            continue
        if not isinstance(rows, list) or len(rows) > cap:
            raise ValueError(f"{key}는 최대 {cap}개까지 가능합니다")
        if stored and key == "frames":
            rows = valid_frames(rows)  # previous engine releases skipped malformed frame records
        previous = -1
        for i, row in enumerate(rows):
            t = row.get("t") if isinstance(row, dict) else None
            if not number(t) or not 0 <= t <= limit or previous > t:
                raise ValueError(f"{key} 시각은 영상 범위 안에서 증가해야 합니다")
            previous = t
            if key == "slides":
                end = row.get("end", t)
                if not number(end) or not t <= end <= limit:
                    raise ValueError("장표 종료 시각이 영상 범위를 벗어났습니다")
                for field in ("n", "page"):
                    if field in row and (field == "n" or row[field] is not None) and (type(row[field]) is not int or not 1 <= row[field] <= MAX_SLIDES):
                        raise ValueError("장표 번호가 허용 범위를 벗어났습니다")
                continue
            if i >= MAX_FRAMES_PER_SECOND and t - rows[i - MAX_FRAMES_PER_SECOND]["t"] < 1 - 1e-9:
                raise ValueError("초당 모션 프레임 수가 허용 범위를 넘습니다")
            for field in ("yaw", "pitch", "smile", "people", "faces", "lwVis", "rwVis", "gQ", "hy", "tw"):
                if row.get(field) is not None and not number(row[field]):
                    raise ValueError("모션 측정값은 유한한 수여야 합니다")
            if row.get("face") and any(not number(row.get(field)) for field in ("yaw", "pitch", "smile")):
                raise ValueError("얼굴을 감지한 프레임에 얼굴 측정값이 없습니다")
            for field in ("nose", "ls", "rs", "lw", "rw"):
                if row.get(field) is not None and not _point(row[field], 2):
                    raise ValueError("모션 좌표 형식이 올바르지 않습니다")
            hands = row.get("hd")
            if hands is not None and (not isinstance(hands, list) or len(hands) > 2 or
                                      not all(_point(hand, 5) for hand in hands)):
                raise ValueError("손 좌표 형식이 올바르지 않습니다")
            for field in ("fc", "hs"):
                scores = row.get(field)
                if scores is not None and (not isinstance(scores, dict) or len(scores) > 64 or
                                           not all(number(n) for n in scores.values())):
                    raise ValueError("모션 점수 형식이 올바르지 않습니다")
            kinds = row.get("hk")
            if kinds is not None and (not isinstance(kinds, list) or len(kinds) > 16 or
                                      not all(isinstance(k, str) and len(k) <= 64 for k in kinds)):
                raise ValueError("손 모양 형식이 올바르지 않습니다")
