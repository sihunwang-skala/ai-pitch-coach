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
- 웹캠 값이 빈 시간(상반신·양쪽 어깨·몸 방향 tw가 없는 장면)도 따로 센다 (#197 지원 님 리뷰 1). 그 시간의 LiDAR 돌림은
  엔진이 볼 수 없었으니 놓침이 아니라 "웹캠 판단 불가"로 빼고, 겹침 비율의 분모에서도 뺀다. 상반신 장면이 20장 미만이면
  엔진이 몸 돌림 판정 자체를 하지 않으므로(motion.analyze_motion의 len(pose) >= 20) 전 구간 웹캠 값 없음 → "측정 불가"
- LiDAR 기준값은 웹캠 기준값과 따로 고정할 수 있다(--lidar-deg, 기본 20°, #197 지원 님 리뷰 2). 웹캠 15·20·25°를 같은 LiDAR
  돌림(같은 동작)에 대해 비교하려는 것 — 기준을 같이 바꾸면 표의 행마다 평가하는 동작이 달라진다
- 검증하는 것은 엔진의 "어깨로 본 몸 돌림"(slide_events의 turns)이다. 얼굴 방향까지 보는 looks(슬라이드를 봄)는 이 표 밖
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
WEB_GAP = 0.5        # 웹캠 유효 장면 사이가 이만큼 비면 그 사이는 웹캠 값 없음(엔진 감지 0.1초의 5배). 설계값
MIN_POSE = 20        # 엔진이 상반신 판정을 하는 최소 장면 수 = motion.analyze_motion의 len(pose) >= 20
LIDAR_DEG = 20.0     # LiDAR 기준값 기본(고정). 엔진 지금 slide_turn_deg와 같은 값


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


def _pose_frames(timeline):
    """엔진 motion.analyze_motion이 상반신 판정에 쓰는 장면과 같은 것(pose·ls·rs가 있는 것)."""
    return [f for f in timeline.get("frames") or [] if f.get("pose") and f.get("ls") and f.get("rs")]


def webcam_missing(timeline, end):
    """웹캠 값이 없는 시간 구간: 몸 방향 tw까지 있는 유효 장면 사이가 WEB_GAP 넘게 빈 곳, 첫 장면 전·마지막 장면 뒤.
    상반신 장면이 MIN_POSE 미만이면 엔진이 판정을 안 하므로 전 구간."""
    pose = _pose_frames(timeline)
    if len(pose) < MIN_POSE:
        return [(0.0, end)]
    ts = sorted(f["t"] for f in pose if finite(f.get("t")) and f.get("tw") is not None)
    if not ts:
        return [(0.0, end)]
    out, prev = [], 0.0
    for t in ts:
        if t - prev > WEB_GAP:
            out.append((prev, t))
        prev = t
    if end - prev > WEB_GAP:
        out.append((prev, end))
    return out


def engine_turns(timeline, deg, rules):
    """엔진 판정 그대로: motion.analyze_motion이 slide_events에 넘기는 것과 같은 장면(pose·ls·rs가 있는 것)으로
    slide_turn_deg만 deg로 바꿔 부른다. 상반신 장면이 MIN_POSE 미만이면 엔진처럼 부르지 않는다.
    돌려주는 값: (turns 구간, 엔진 기준 tw 중앙값, 고른 쪽)"""
    frames = _pose_frames(timeline)
    if len(frames) < MIN_POSE:
        return [], None, None
    r = {**rules, "slide_turn_deg": deg}
    sl = motion.slide_events(frames, r)
    if not sl:
        return [], None, None
    tw = sorted(f["tw"] for f in frames if f.get("tw") is not None)
    return sl["turns"], tw[len(tw) // 2] if tw else None, sl["side"]


def _overlap(a, b, slack=MATCH_SLACK):
    return a["start"] - slack < b["end"] and b["start"] - slack < a["end"]


def _merge(spans):
    """겹치거나 맞닿은 (시작, 끝) 구간을 합친다. lidar_missing은 None 조회 ±0.25초와 조회 사이 빈 곳이 서로 겹칠 수 있다."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _covered(seg, spans):
    """seg 시간의 절반 이상이 spans(값 없음)에 덮였나 → 판단 불가.
    겹치는 결측 구간을 먼저 합친다 (#197 지원 님 재현: 2.6초 돌림 중 실제 결측 1.25초(48%)가 두 번 더해져 1.50초(58%)로
    50%를 넘어 판단 불가로 잘못 갈림)."""
    span = max(seg["end"] - seg["start"], 1e-6)
    cut = sum(max(0.0, min(seg["end"], b) - max(seg["start"], a)) for a, b in _merge(spans))
    return cut >= 0.5 * span


def _pieces(seg, spans):
    """seg에서 spans(값 없음)를 뺀 나머지 = 실제로 관측한 조각들."""
    out, a = [], seg["start"]
    for x, y in _merge(spans):
        if y <= a or x >= seg["end"]:
            continue
        if x > a:
            out.append({"start": a, "end": x})
        a = max(a, y)
    if a < seg["end"]:
        out.append({"start": a, "end": seg["end"]})
    return out


def _seen_overlap(a, b, gaps, slack=MATCH_SLACK):
    """두 구간이 양쪽 센서가 실제로 관측한 시간에서 겹치나 (#197 지원 님 리뷰 3).
    엔진 돌림은 추적을 놓친 장면을 건너 이어지므로(5~9초인데 5.5~8.5초는 웹캠이 못 봄) 원래 구간끼리 겹침을 세면 못 본 시간에 1/1 포착이 된다.
    → 결측(웹캠·LiDAR)을 뺀 조각끼리만 본다. MATCH_SLACK 여유는 조각 사이 틈이 결측과 겹치지 않을 때만 쓴다(결측을 건너 맞추지 않음)."""
    for pa in _pieces(a, gaps):
        for pb in _pieces(b, gaps):
            if pa["start"] < pb["end"] and pb["start"] < pa["end"]:
                return True
            lo, hi = min(pa["end"], pb["end"]), max(pa["start"], pb["start"])
            if hi - lo < slack and not any(x < hi and lo < y for x, y in gaps):
                return True
    return False


def compare(timeline, experiment, deg, rules, lidar_deg=None):
    """웹캠(엔진) 기준값 deg 하나의 결과 딕셔너리. lidar_deg가 없으면 LiDAR도 deg로 자른다(예전 동작)."""
    series = lidar_series(experiment)
    end = (experiment.get("duration_ms") or 0) / 1000 or (series[-1][0] if series else 0.0)
    lid = lidar_runs(series, deg if lidar_deg is None else lidar_deg)
    miss = lidar_missing(series, end)
    wmiss = webcam_missing(timeline, end)
    eng, base, side = engine_turns(timeline, deg, rules)
    # 겹침 = LiDAR 돌림 중 엔진 돌림과 일부라도(MATCH_SLACK 여유) 겹친 것 — 양쪽이 실제로 관측한 시간에서만 (_seen_overlap).
    # 겹친 길이까지는 안 본다 → 시간 표가 그 차이를 보여 줌
    gaps = _merge(miss + wmiss)
    caught = [x for x in lid if any(_seen_overlap(x, e, gaps) for e in eng)]
    # 엔진이 못 잡았는데 그 시간 절반 이상 웹캠 값이 없었으면 놓침이 아니라 웹캠 판단 불가 → 분모에서 뺀다
    web_unknown = [x for x in lid if x not in caught and _covered(x, wmiss)]
    missed = [x for x in lid if x not in caught and x not in web_unknown]
    unknown = [e for e in eng if not any(_seen_overlap(e, x, gaps) for x in lid) and _covered(e, miss)]
    wrong = [e for e in eng if not any(_seen_overlap(e, x, gaps) for x in lid) and not _covered(e, miss)]
    # 시간 표: GRID초 칸마다 엔진 돌림·LiDAR 돌림·LiDAR 값 없음
    def inside(t, spans):
        return any(s["start"] <= t < s["end"] for s in spans)
    cells = {"both": 0, "engine_only": 0, "lidar_only": 0, "neither": 0, "lidar_missing": 0, "webcam_missing": 0}
    n = int(end / GRID)
    for i in range(n):
        t = (i + 0.5) * GRID
        if any(a <= t < b for a, b in miss):
            cells["lidar_missing"] += 1
            continue
        if any(a <= t < b for a, b in wmiss):  # 웹캠이 못 본 시간은 둘 다·LiDAR만 어디에도 넣지 않는다
            cells["webcam_missing"] += 1
            continue
        e, l = inside(t, eng), inside(t, lid)
        cells["both" if e and l else "engine_only" if e else "lidar_only" if l else "neither"] += 1
    judged = len(lid) - len(web_unknown)  # 겹침 비율의 분모. 0이면 측정 불가
    return {"deg": deg, "lidar_deg": deg if lidar_deg is None else lidar_deg, "lidar_turns": lid, "engine_turns": eng,
            "caught": caught, "missed": missed, "web_unknown": web_unknown, "judged": judged, "wrong": wrong, "unknown": unknown,
            "engine_base_tw": base, "engine_side": side, "seconds": {k: round(v * GRID, 1) for k, v in cells.items()},
            "lidar_samples": len(series), "lidar_valid": sum(1 for _, y in series if y is not None)}


def _fmt(spans):
    return ", ".join(f"{s['start']:.1f}–{s['end']:.1f}" for s in spans) or "—"


def check_same_recording(timeline, experiment):
    """두 파일이 같은 녹화인지 (#197 지원 님 재현: recording_id가 다른 두 파일도 경고 없이 비교됨).
    양쪽에 녹화 ID가 있고 다르면 ValueError로 멈춘다. 한쪽이라도 없으면(구형 파일) 안내 줄을 돌려준다 — compare_trial.align과 같은 규칙.
    엔진 timeline에는 녹화 ID가 없고, 세션 폴더의 연구 모드 원자료(research.json.gz)에 있다 → _load_timeline이 붙여 준다."""
    a, b = experiment.get("recording_id"), timeline.get("recording_id")
    if a and b and a != b:
        raise ValueError(f"두 파일의 녹화 ID가 다릅니다(LiDAR {a} / 엔진 {b}). 같은 회차의 파일을 고르세요.")
    if not (a and b):
        return ["녹화 ID가 한쪽 또는 양쪽에 없는 구형 파일입니다. 녹화 시각·길이로 같은 회차인지 확인하세요."]
    return []


def report(timeline, experiment, degrees, rules, lidar_deg=LIDAR_DEG):
    """Markdown 줄 목록. lidar_deg=None이면 LiDAR도 행마다 그 기준값으로 자른다. 다른 녹화끼리면 ValueError."""
    warn = check_same_recording(timeline, experiment)
    rows = [compare(timeline, experiment, d, rules, lidar_deg) for d in degrees]
    first = rows[0]
    fixed = f"LiDAR 기준 {lidar_deg:g}° 고정" if lidar_deg is not None else "LiDAR 기준 = 행의 기준값"
    lines = warn + [f"검증 대상: 엔진의 어깨로 본 몸 돌림(slide_events turns) · {fixed}",
             f"LiDAR 조회 {first['lidar_samples']}회 중 값 있음 {first['lidar_valid']}회 · "
             f"엔진 몸 방향 기준(tw 중앙값) {first['engine_base_tw']}° · 엔진이 고른 슬라이드 쪽 {first['engine_side'] or '—'}",
             "", "| 웹캠 기준값 | LiDAR 돌림 | 엔진 돌림 | 일부라도 겹친 LiDAR 구간 | 웹캠 판단 불가 | 잘못 잡음 | LiDAR 판단 불가 | "
             "시간(초): 둘 다 · 엔진만 · LiDAR만 · 웹캠 값 없음 · LiDAR 값 없음 |",
             "|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        n, j = len(r["lidar_turns"]), r["judged"]
        # 분모 = LiDAR 돌림 중 웹캠이 볼 수 있었던 것. 0이면 측정 불가(전 구간 웹캠 결측 등)
        rate = f"{len(r['caught'])}/{j} ({100 * len(r['caught']) / j:.0f}%)" if j else ("측정 불가" if n else "—")
        s = r["seconds"]
        lines.append(f"| {r['deg']:g}° | {n} | {len(r['engine_turns'])} | {rate} | {len(r['web_unknown'])} | {len(r['wrong'])} | "
                     f"{len(r['unknown'])} | {s['both']} · {s['engine_only']} · {s['lidar_only']} · {s['webcam_missing']} · "
                     f"{s['lidar_missing']} |")
    lines += ["", "구간(초)"]
    for r in rows:
        lines.append(f"- {r['deg']:g}° LiDAR: {_fmt(r['lidar_turns'])} / 엔진: {_fmt(r['engine_turns'])} / "
                     f"잘못 잡음: {_fmt(r['wrong'])} / 웹캠 판단 불가: {_fmt(r['web_unknown'])}")
    lines += ["", "LiDAR 돌림은 방향을 보지 않고(|어깨 회전|), 엔진은 고른 슬라이드 쪽 돌림만 셉니다. "
              "'일부라도 겹친'은 겹친 길이를 보지 않습니다 — 얼마나 겹쳤는지는 시간 표의 둘 다·LiDAR만을 보세요. "
              "잘못 잡음은 LiDAR 값이 있는 시간에서만, 겹침 비율은 웹캠이 볼 수 있었던 LiDAR 돌림에서만 셉니다."]
    return lines


def _load_timeline(path):
    """timeline.json을 읽는다. 세션 폴더를 주면 연구 모드 원자료(research.json.gz)의 녹화 ID를 붙여 같은 녹화인지 확인하게 한다."""
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    if p.is_dir():
        p = p / "timeline.json"
    timeline = json.loads(p.read_text(encoding="utf-8"))
    raw = folder / "research.json.gz"
    if not timeline.get("recording_id") and raw.is_file():
        import gzip
        timeline["recording_id"] = json.loads(gzip.decompress(raw.read_bytes())).get("recording_id")
    return timeline


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("experiment", type=Path, help="lidar-experiment-*.json")
    parser.add_argument("timeline", type=Path, help="엔진 세션 폴더 또는 그 안의 timeline.json")
    parser.add_argument("--deg", type=float, nargs="+", default=[15, 20, 25], help="비교할 웹캠(엔진) 기준값(°), 기본 15 20 25")
    parser.add_argument("--lidar-deg", type=float, default=LIDAR_DEG,
                        help=f"LiDAR 기준값(°) 고정, 기본 {LIDAR_DEG:g}. 0 이하면 행마다 웹캠 기준값과 같게")
    a = parser.parse_args()
    try:
        rules = json.loads((ENGINE / "rubric.json").read_text(encoding="utf-8"))["motion_rules"]
        lidar_deg = a.lidar_deg if a.lidar_deg > 0 else None
        print("\n".join(report(_load_timeline(a.timeline), json.loads(a.experiment.read_text(encoding="utf-8")), a.deg, rules,
                                lidar_deg)))
    except (OSError, ValueError, KeyError) as e:
        parser.exit(2, f"{e}\n")
