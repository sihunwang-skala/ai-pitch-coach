"""Compare a local USB LiDAR experiment export with the same rehearsal's webcam landmarks."""

import argparse
from bisect import bisect_left
from collections import Counter
import gzip
import json
from math import atan2, degrees, hypot, isfinite
from pathlib import Path
from statistics import median


METRICS = ("어깨", "골반", "비틀림")
KEYS = ("shoulder", "hip", "twist")


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def difference(angle, reference):
    return (angle - reference + 180) % 360 - 180


def middle(values):
    if not values:
        return None
    anchor = values[0]
    return difference(anchor + median(difference(v, anchor) for v in values), 0)


def webcam_yaw(frame, left, right):
    pose, world = frame.get("pose") or [], frame.get("pose_world") or []
    if min(len(pose), len(world)) <= right:
        return None
    for i in (left, right):
        p, w = pose[i], world[i]
        if not p or not w or len(p) < 4 or len(w) < 3:
            return None
        if not all(finite(n) for n in (p[0], p[1], p[3], w[0], w[2])):
            return None
        if not (0 <= p[0] < 1 and 0 <= p[1] < 1 and p[3] >= 0.6):
            return None
    dx, dz = world[left][0] - world[right][0], world[right][2] - world[left][2]
    return degrees(atan2(dz, dx)) if 0.08 <= hypot(dx, dz) <= 0.85 else None


def nearest_frame(frames, times, t):
    pos = bisect_left(times, t)
    candidates = range(max(0, pos - 1), min(len(times), pos + 1))
    near = min(candidates, key=lambda i: abs(times[i] - t), default=None)
    return frames[near] if near is not None and abs(times[near] - t) <= 150 else None


def align(experiment, research):
    if experiment.get("format") != "captainq-lidar-experiment-v1" or research.get("schema") != "research-1":
        raise ValueError("지원하는 LiDAR 실험 파일과 같은 회차의 연구 모드 파일이 필요합니다.")
    if any(s.get("source") not in ("cable", None) for s in experiment["samples"]):
        raise ValueError("아이폰 USB 실측 파일만 비교할 수 있습니다.")
    if experiment.get("recording_id") != research.get("recording_id"):
        raise ValueError("두 파일의 녹화 ID가 일치하지 않습니다. 같은 회차의 파일을 선택하세요.")
    frames = sorted((f for f in research["frames"] if finite(f.get("t"))), key=lambda f: f["t"])
    times = [1000 * f["t"] for f in frames]
    seen, rows = set(), []
    for s in experiment["samples"]:
        # Use the poll time for misses, so disconnections and stale frames count in coverage.
        t, frame_t, seq = s["t_ms"], s.get("frame_t_ms_est"), s.get("frame_seq")
        frame_key = (s.get("receiver_run_id"), seq)
        fresh = finite(frame_t) and seq is not None and frame_key not in seen
        if fresh:
            seen.add(frame_key)
            if frame_t < 0:
                continue
            t = frame_t
        if not finite(t) or not 0 <= t <= experiment["duration_ms"]:
            continue
        frame = nearest_frame(frames, times, t)
        cam = (None, None)
        if frame is not None:
            cam = webcam_yaw(frame, 11, 12), webcam_yaw(frame, 23, 24)
        angles = (s.get("angles") or {}) if fresh and s.get("connection") == "connected" and s.get("calibration") == "ready" else {}
        lidar = tuple(angles.get(k) if finite(angles.get(k)) else None for k in KEYS)
        rows.append((t, cam, lidar))
    return rows


def coverage(n, total):
    return f"{n} ({100*n/total:.0f}%)" if total else "—"


def report(experiment, research, manual_holds=None):
    rows = align(experiment, research)
    states = Counter(s.get("calibration") or "연결 없음" for s in experiment["samples"])
    lines = [f'녹화 {experiment["duration_ms"] / 1000:.1f}초 · 웹캠 원자료 {len(research["frames"])}프레임 · LiDAR 조회 {len(experiment["samples"])}회',
             "LiDAR 보정 상태 " + ", ".join(f"{k} {v}회" for k, v in states.items())]
    lines.append("동시 비교 후보 %d시점 · 어깨값 웹캠 %d / LiDAR %d" %
                 (len(rows), sum(c[0] is not None for _, c, _ in rows), sum(l[0] is not None for _, _, l in rows)))
    if not experiment.get("recording_id"):
        lines.append("녹화 ID가 없는 구형 파일입니다. 녹화 시각·길이로 같은 회차인지 확인하세요.")
    holds = experiment.get("holds", []) if manual_holds is None else manual_holds
    if not holds:
        return lines + ["유지 구간을 확인하려면 녹화 영상을 보고 --hold 목표각 시작초 종료초를 입력하세요."]
    last = 0
    for h in holds:
        if not (finite(h.get("target_deg")) and finite(h.get("start_ms")) and finite(h.get("end_ms"))
                and last <= h["start_ms"] < h["end_ms"] <= experiment["duration_ms"]):
            raise ValueError("유지 구간의 시각과 순서를 확인하세요.")
        last = h["end_ms"]
    if holds[0]["target_deg"] != 0:
        raise ValueError("웹캠 정면 기준을 구할 첫 0° 유지 구간이 필요합니다.")
    def window(h):
        return [(c, l) for t, c, l in rows if h["start_ms"] <= t < h["end_ms"]]
    neutral = [middle([c[i] for c, _ in window(holds[0]) if c[i] is not None]) for i in range(2)]
    origin = "영상에서 지정한 유지 구간" if manual_holds is not None else "화면의 유지 안내 구간"
    if None in neutral:
        lines.append("0° 구간에서 웹캠 영점을 구하지 못한 부위는 각도·센서 간 차이를 비웁니다.")
    lines.extend(["", f"구간 출처는 {origin}입니다. 표의 목표는 발 방향이며 실제 관절 각도는 별도로 확인해야 합니다.", "",
                  "| 녹화 시각(초) | 발 방향 목표 | 부위 | 비교 시점 | 웹캠 관측 | LiDAR 관측 | 비교 가능한 쌍 | 웹캠 중앙값 | LiDAR 중앙값 | 동시 절대차 중앙값 |",
                  "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"])
    for h in holds:
        time_range = f'{h["start_ms"] / 1000:.2f}–{h["end_ms"] / 1000:.2f}'
        segment = window(h)
        calibrated = []
        cam_counts = [0, 0, 0]
        for pair, lidar in segment:
            for i, present in enumerate((pair[0] is not None, pair[1] is not None, None not in pair)):
                cam_counts[i] += present
            cam = [difference(y, b) if y is not None and b is not None else None for y, b in zip(pair, neutral)]
            cam.append(difference(*cam) if None not in cam else None)
            calibrated.append((cam, lidar))
        for i, name in enumerate(METRICS):
            cv = [c[i] for c, _ in calibrated if c[i] is not None]
            lv = [l[i] for _, l in calibrated if l[i] is not None]
            gaps = [abs(difference(c[i], l[i])) for c, l in calibrated if c[i] is not None and l[i] is not None]
            values = [middle(cv), middle(lv), median(gaps) if gaps else None]
            count = len(segment)
            cells = [time_range, f'{h["target_deg"]:g}°', name, str(count), coverage(cam_counts[i], count),
                     coverage(len(lv), count), str(len(gaps))]
            cells += [f"{v:.1f}°" if v is not None else "—" for v in values]
            lines.append("| " + " | ".join(cells) + " |")
    return lines


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("research", type=Path)
    parser.add_argument("--hold", type=float, nargs=3, action="append", metavar=("DEGREES", "START_SEC", "END_SEC"),
                        help="영상에서 확인한 발 방향 목표와 유지 시작·종료 시각(초). 처음 정면부터 구간마다 반복")
    paths = parser.parse_args()
    try:
        manual = None
        if paths.hold:
            manual = [dict(target_deg=deg, start_ms=start * 1000, end_ms=end * 1000) for deg, start, end in paths.hold]
        with gzip.open(paths.research, "rt", encoding="utf-8") as source:
            result = report(json.loads(paths.experiment.read_text(encoding="utf-8")), json.load(source), manual)
        print("\n".join(result))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"{error}\n")
