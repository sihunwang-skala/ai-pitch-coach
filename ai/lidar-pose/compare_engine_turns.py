"""엔진의 실제 몸 돌림 판정(웹캠)을 같은 녹화의 LiDAR 어깨 회전과 맞대 본다 — 결정기록 41, 고도화 7번 보탬 4 A.

왜: 리포트의 SLIDE_STARE(고칠 점)·SLIDE_REF(잘한 점)는 엔진 motion.slide_events가 웹캠 몸 방향 tw로 낸 몸 돌림 구간에서 나온다.
    기준 slide_turn_deg 20°는 rubric.json에 "[설계값] 정답 없음"이다. LiDAR(깊이로 잰 어깨 회전)를 기준 센서로 두고
    "LiDAR로 20° 넘게 돈 구간을 엔진이 몇 개 잡았나·돌지 않았는데 잡은 것은 몇 개인가"를 재서 기준값의 근거로 쓴다.
왜 compare_trial.py와 따로 두나: compare_trial은 웹캠 각도를 자체 식으로 다시 계산한다(엔진 tw와 부호·기준이 다름, 12/1 지원 님 지적).
    여기서는 엔진 함수를 그대로 불러 실제 판정(turns)을 쓴다 — 엔진 규칙을 고치면 이 비교도 같이 바뀐다.

입력
- LiDAR 실험 파일: 엔진 데모 "녹화 종료 시 LiDAR 실험 파일 다운로드"(lidar-experiment-*.json, captainq-lidar-experiment-v1)
- 같은 녹화의 엔진 timeline: 세션 폴더의 timeline.json(또는 세션 폴더). 둘 다 녹화 시작(t0) 기준 시각이라 바로 맞댈 수 있다
  (timeline frames[].t 초, LiDAR samples[].t_ms·frame_t_ms_est 밀리초 — 엔진 데모 rehearse.js가 같은 t0로 적음)
출력: 기준값(15·20·25° 등)마다 구간 표와 시간 표(Markdown)

규칙(설계값, 이 도구가 정한 것)
- LiDAR 몸 돌림 = 정면 보정 뒤 어깨 회전 |각도| ≥ 기준값인 조회가 1초 이상 이어진 구간(엔진 _runs와 같은 "1초 이상" 규칙).
  방향은 보지 않는다(|각도|): 웹캠과 아이폰은 놓인 자리·부호 규칙이 달라 방향을 맞추려면 따로 보정이 필요하다.
  실험 절차가 한쪽(오른쪽)으로만 돌기라 이 단순화로 충분하다. 엔진은 슬라이드 쪽(sgn) 돌림만 센다
- 겹침 = 두 구간이 MATCH_SLACK초 안으로라도 겹치면 같은 돌림으로 본다(조회 간격 0.5초·전송 지연을 흡수)
- LiDAR 값이 빈 시간(측정 대기·연결 끊김)은 "판단 불가"로 따로 센다 — 엔진만 잡은 돌림이 그 시간에 있으면 잘못 잡음으로 치지 않는다
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "analysis-engine"
sys.path.insert(0, str(ENGINE))
from analysis import motion  # noqa: E402  엔진 판정을 그대로 쓴다(복사하지 않음)

from compare_trial import finite  # noqa: E402

MIN_SEC = 1.0        # 몸 돌림으로 볼 최소 길이(초) = 엔진 slide_events의 _runs(…, 1.0)과 같게
MATCH_SLACK = 0.5    # 겹침 여유(초). LiDAR 조회 간격(약 0.5초)만큼. 설계값
GAP_SEC = 1.5        # LiDAR 조회 사이가 이만큼 비면 그 사이는 값 없음으로 본다(조회 0.5초의 3배). 설계값
GRID = 0.1           # 시간 표를 셀 칸(초) = 엔진 감지 간격


def lidar_series(experiment):
    """LiDAR 실험 파일 → [(시각 초, 어깨 회전 또는 None)] 시간 순. compare_trial.align과 같은 규칙으로 고른다:
    새 프레임(수신기 실행 번호·프레임 번호로 중복 제거)이면 프레임 추정 시각, 아니면 조회 시각에 None(측정 대기로 셈).
    보정 완료·연결됨·USB(cable)일 때만 값으로 쓴다."""
    if experiment.get("format") != "captainq-lidar-experiment-v1":
        raise ValueError("지원하는 LiDAR 실험 파일이 아닙니다(captainq-lidar-experiment-v1)")
    seen, out = set(), []
    for s in experiment.get("samples") or []:
        t, frame_t, seq = s.get("t_ms"), s.get("frame_t_ms_est"), s.get("frame_seq")
        key = (s.get("receiver_run_id"), seq)
        fresh = finite(frame_t) and seq is not None and key not in seen
        if fresh:
            seen.add(key)
            if frame_t < 0:
                continue  # 녹화 전에 받은 프레임
            t = frame_t
        if not finite(t):
            continue
        ok = fresh and s.get("connection") == "connected" and s.get("calibration") == "ready" \
            and s.get("source") in ("cable", None)
        yaw = (s.get("angles") or {}).get("shoulder") if ok else None
        out.append((t / 1000, yaw if finite(yaw) else None))
    return sorted(out)


def lidar_runs(series, deg):
    """|어깨 회전| ≥ deg가 MIN_SEC 이상 이어진 구간. 조회 사이가 GAP_SEC 넘게 비거나 값이 None이면 끊는다."""
    out, a, last = [], None, None
    for t, yaw in series:
        if a is not None and (yaw is None or abs(yaw) < deg or t - last > GAP_SEC):
            # 끝 = 기준 아래로 내려온 첫 조회 시각(엔진 _runs와 같은 규칙). 값이 비었거나 조회가 끊겼으면 마지막으로 잰 시각까지만
            stop = t if yaw is not None and t - last <= GAP_SEC else last
            if stop - a >= MIN_SEC:
                out.append({"start": a, "end": stop})
            a = None
        if yaw is not None and abs(yaw) >= deg and a is None:
            a = t
        last = t
    if a is not None and last - a >= MIN_SEC:
        out.append({"start": a, "end": last})
    return out


def lidar_missing(series, end):
    """LiDAR 값이 없는 시간 구간: None 조회 주변, 조회 사이가 GAP_SEC 넘게 빈 곳, 첫 조회 전·마지막 조회 뒤."""
    out, prev = [], 0.0
    for t, yaw in series:
        if t - prev > GAP_SEC:
            out.append((prev, t))
        if yaw is None:
            out.append((t - 0.25, t + 0.25))  # 조회 간격의 반쪽씩
        prev = t
    if end - prev > GAP_SEC:
        out.append((prev, end))
    return out


def engine_turns(timeline, deg, rules):
    """엔진 판정 그대로: motion.analyze_motion이 slide_events에 넘기는 것과 같은 장면(pose·ls·rs가 있는 것)으로
    slide_turn_deg만 deg로 바꿔 부른다. 돌려주는 값: (turns 구간, 엔진 기준 tw 중앙값, 고른 쪽)"""
    frames = [f for f in timeline.get("frames") or [] if f.get("pose") and f.get("ls") and f.get("rs")]
    r = {**rules, "slide_turn_deg": deg}
    sl = motion.slide_events(frames, r)
    if not sl:
        return [], None, None
    tw = sorted(f["tw"] for f in frames if f.get("tw") is not None)
    return sl["turns"], tw[len(tw) // 2] if tw else None, sl["side"]


def _overlap(a, b, slack=MATCH_SLACK):
    return a["start"] - slack < b["end"] and b["start"] - slack < a["end"]


def _covered(seg, spans):
    """seg 시간의 절반 이상이 spans(값 없음)에 덮였나 → 판단 불가."""
    span = max(seg["end"] - seg["start"], 1e-6)
    cut = sum(max(0.0, min(seg["end"], b) - max(seg["start"], a)) for a, b in spans)
    return cut >= 0.5 * span


def compare(timeline, experiment, deg, rules):
    """기준값 deg 하나의 결과 딕셔너리."""
    series = lidar_series(experiment)
    end = (experiment.get("duration_ms") or 0) / 1000 or (series[-1][0] if series else 0.0)
    lid = lidar_runs(series, deg)
    miss = lidar_missing(series, end)
    eng, base, side = engine_turns(timeline, deg, rules)
    caught = [x for x in lid if any(_overlap(x, e) for e in eng)]
    unknown = [e for e in eng if not any(_overlap(e, x) for x in lid) and _covered(e, miss)]
    wrong = [e for e in eng if not any(_overlap(e, x) for x in lid) and not _covered(e, miss)]
    # 시간 표: GRID초 칸마다 엔진 돌림·LiDAR 돌림·LiDAR 값 없음
    def inside(t, spans):
        return any(s["start"] <= t < s["end"] for s in spans)
    cells = {"both": 0, "engine_only": 0, "lidar_only": 0, "neither": 0, "lidar_missing": 0}
    n = int(end / GRID)
    for i in range(n):
        t = (i + 0.5) * GRID
        if any(a <= t < b for a, b in miss):
            cells["lidar_missing"] += 1
            continue
        e, l = inside(t, eng), inside(t, lid)
        cells["both" if e and l else "engine_only" if e else "lidar_only" if l else "neither"] += 1
    return {"deg": deg, "lidar_turns": lid, "engine_turns": eng, "caught": caught, "wrong": wrong, "unknown": unknown,
            "engine_base_tw": base, "engine_side": side, "seconds": {k: round(v * GRID, 1) for k, v in cells.items()},
            "lidar_samples": len(series), "lidar_valid": sum(1 for _, y in series if y is not None)}


def _fmt(spans):
    return ", ".join(f"{s['start']:.1f}–{s['end']:.1f}" for s in spans) or "—"


def report(timeline, experiment, degrees, rules):
    """Markdown 줄 목록."""
    rows = [compare(timeline, experiment, d, rules) for d in degrees]
    first = rows[0]
    lines = [f"LiDAR 조회 {first['lidar_samples']}회 중 값 있음 {first['lidar_valid']}회 · "
             f"엔진 몸 방향 기준(tw 중앙값) {first['engine_base_tw']}° · 엔진이 고른 슬라이드 쪽 {first['engine_side'] or '—'}",
             "", "| 기준값 | LiDAR 돌림 | 엔진 돌림 | 엔진이 잡음 | 잘못 잡음 | 판단 불가 | 시간(초): 둘 다 · 엔진만 · LiDAR만 · 값 없음 |",
             "|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        n = len(r["lidar_turns"])
        rate = f"{len(r['caught'])}/{n} ({100 * len(r['caught']) / n:.0f}%)" if n else "—"
        s = r["seconds"]
        lines.append(f"| {r['deg']:g}° | {n} | {len(r['engine_turns'])} | {rate} | {len(r['wrong'])} | {len(r['unknown'])} | "
                     f"{s['both']} · {s['engine_only']} · {s['lidar_only']} · {s['lidar_missing']} |")
    lines += ["", "구간(초)"]
    for r in rows:
        lines.append(f"- {r['deg']:g}° LiDAR: {_fmt(r['lidar_turns'])} / 엔진: {_fmt(r['engine_turns'])} / "
                     f"잘못 잡음: {_fmt(r['wrong'])}")
    lines += ["", "LiDAR 돌림은 방향을 보지 않고(|어깨 회전|), 엔진은 고른 슬라이드 쪽 돌림만 셉니다. "
              "잘못 잡음은 LiDAR 값이 있는 시간에서만 셉니다."]
    return lines


def _load_timeline(path):
    p = Path(path)
    if p.is_dir():
        p = p / "timeline.json"
    return json.loads(p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("experiment", type=Path, help="lidar-experiment-*.json")
    parser.add_argument("timeline", type=Path, help="엔진 세션 폴더 또는 그 안의 timeline.json")
    parser.add_argument("--deg", type=float, nargs="+", default=[15, 20, 25], help="비교할 기준값(°), 기본 15 20 25")
    a = parser.parse_args()
    try:
        rules = json.loads((ENGINE / "rubric.json").read_text(encoding="utf-8"))["motion_rules"]
        print("\n".join(report(_load_timeline(a.timeline), json.loads(a.experiment.read_text(encoding="utf-8")), a.deg, rules)))
    except (OSError, ValueError, KeyError) as e:
        parser.exit(2, f"{e}\n")
