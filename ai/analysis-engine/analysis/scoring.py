"""기준표(rubric.json)로 측정값을 점수로 바꾸고, 구간별 잘한 점·고칠 점을 뽑는다. 전부 규칙 코드.

점수 순서: 지표 값 → part_score(지표 점수 1~5) → score_items(비중대로 섞어 항목 점수) → total(항목 평균 = 종합)
AI(LLM)는 여기서 점수를 내지 않는다. 항목 점수 ±1 조정은 llm.coach가 나중에 한다.
구간 지적: find_segments가 10초 창마다 규칙에 걸리는 곳을 찾는다.
기준표 이력: v0.1~v0.5 (rubric.json의 changes, 결정기록 3·11)
"""
import copy
import re

import numpy as np

CONTEXTS = ("request", "apology")  # 발표 상황: 결정·승인·예산 요청 / 사과·해명 (결정기록 5)


def apply_context(rubric, context):
    """발표자가 고른 상황(여러 개 가능)의 조정·구성 체크를 기준표에 더한 사본. 없으면 그대로.

    입력: rubric = rubric.json 전체, context = 고른 상황 목록(예: ["request"])
    출력: 바뀐 기준표 사본(원본은 그대로). applied_context에 적용한 상황을 적는다.
    하는 일: 상황별 adjust(지표 비중·기준 바꾸기, basis 앞에 "[상황 이름]"), checks(구성 체크 추가),
             skip_checks(맞지 않는 체크 빼기, 예: 사과에는 "결론 먼저(S2)"를 뺌)
    상황은 AI가 짐작하지 않고 발표자가 고른다 — 짐작이 틀리면 기준 전체가 틀어지므로 (결정기록 5)
    """
    ctx = [c for c in CONTEXTS if c in (context or [])]
    if not ctx:
        return rubric
    r = copy.deepcopy(rubric)
    skip = set()
    for c in ctx:
        conf = r["contexts"][c]
        for a in conf.get("adjust", []):
            part = next(p for p in r["items"][a["item"]]["parts"] if p["metric"] == a["metric"])
            for f in a.get("drop", []):
                part.pop(f, None)
            part.update({k: v for k, v in a.items() if k not in ("item", "metric", "drop", "basis")})
            part["basis"] = f"[{conf['label']}] {a['basis']}"
        if "structure" in r["items"]:
            r["items"]["structure"]["checks"] += conf.get("checks", [])
        skip |= set(conf.get("skip_checks", []))
    if "structure" in r["items"]:
        r["items"]["structure"]["checks"] = [x for x in r["items"]["structure"]["checks"] if x["id"] not in skip]
    r["applied_context"] = ctx
    return r


def part_score(value, p):
    """지표 값 하나를 1~5점으로 바꾼다(기준표의 지표 설정 p대로). 값이 없으면 None(측정 불가).

    방식(p["type"]):
      - higher(클수록 좋음): x1이면 1점, x5면 5점, 그 사이는 직선
      - lower(작을수록 좋음): x5 이하면 5점, x1 이상이면 1점, 그 사이는 직선
      - range(범위 안이 좋음): ideal 범위 안이면 5점, 벗어난 만큼 tol당 4점씩 깎음(tol은 아래·위 따로 줄 수 있음)
    출력: 1.0~5.0 사이로 자른 점수(소수 2자리)
    """
    if value is None:
        return None
    t = p["type"]
    if t == "higher":
        x1, x5 = p["x1"], p["x5"]
        s = 1 + 4 * (value - x1) / (x5 - x1)
    elif t == "lower":
        x5, x1 = p["x5"], p["x1"]
        s = 1 + 4 * (x1 - value) / (x1 - x5)
    else:  # range
        lo, hi = p["ideal"]
        tol_lo, tol_hi = p["tol"] if isinstance(p["tol"], list) else (p["tol"], p["tol"])
        off = (lo - value) / tol_lo if value < lo else (value - hi) / tol_hi if value > hi else 0
        s = 5 - 4 * off
    return round(max(1.0, min(5.0, s)), 2)


def fmt(rubric, key, v):
    """지표 값을 리포트에 보일 글자로(예: "336음절/분", "97%"). 값이 없으면 "측정 불가"."""
    if v is None:
        return "측정 불가"
    meta = rubric["metrics"][key]
    if meta.get("pct"):
        return f"{v * 100:.{meta['fmt']}f}%"
    return f"{v:.{meta['fmt']}f}{meta['unit']}"


def target_text(rubric, key, p):
    """지표의 만점 기준을 글자로(예: "기준 260음절/분~350음절/분", "85% 이상이면 만점")."""
    f = lambda v: fmt(rubric, key, v)
    if p["type"] == "range":
        return f"기준 {f(p['ideal'][0])}~{f(p['ideal'][1])}"
    if p["type"] == "higher":
        return f"{f(p['x5'])} 이상이면 만점"
    return f"{f(p['x5'])} 이하면 만점"


def score_items(metrics, rubric):
    """지표 값들로 항목 점수(발화 속도·전달력·자신감·톤앤매너, 구성)를 낸다.

    입력: metrics = {지표 이름: 값}(audio·motion 등에서 모은 것), rubric = 기준표(상황 적용 뒤)
    출력: {항목 id: {label, desc, rule_score(규칙 점수), score(최종, 처음엔 규칙 점수와 같음), llm_adjust(0),
                    parts(지표별 값·점수·비중·기준·출처), evidence(근거 문장), missing(못 잰 지표), coverage(잰 비중 합),
                    in_total(종합에 넣는지), status}}
    항목 점수 = 잰 지표들의 비중 가중 평균(못 잰 지표는 빼고 남은 비중으로 나눔), 소수 1자리.
    기준값: 비중 합 0.5 미만만 쟀으면 항목 점수를 내지 않음(남은 지표만으로 만점이 나오는 것 방지) — 근거 기록 없음(설계값)
    """
    items = {}
    for iid, item in rubric["items"].items():
        parts, wsum, ssum = [], 0, 0
        for p in item["parts"]:
            v = metrics.get(p["metric"])
            s = part_score(v, p)
            parts.append({"metric": p["metric"], "label": rubric["metrics"][p["metric"]]["label"],
                          "value": v, "value_text": fmt(rubric, p["metric"], v), "score": s,
                          "weight": p["weight"], "target": target_text(rubric, p["metric"], p),
                          "source": rubric["metrics"][p["metric"]]["source"]})
            if s is not None:
                wsum += p["weight"]
                ssum += p["weight"] * s
        # 가중치 절반 이상을 못 쟀으면 점수를 내지 않는다 (남은 지표만으로 만점이 나오는 것 방지)
        rule = round(ssum / wsum, 1) if wsum >= 0.5 else None
        evidence = [f"{x['label']} {x['value_text']} ({x['target']}) → {x['score']:.1f}점"
                    for x in parts if x["score"] is not None]
        missing = [x["label"] for x in parts if x["score"] is None]
        items[iid] = {"label": item["label"], "desc": item["desc"], "rule_score": rule,
                      "score": rule, "llm_adjust": 0, "parts": parts, "evidence": evidence,
                      "missing": missing, "coverage": round(wsum, 2),
                      "in_total": item.get("in_total", True), "status": item.get("status")}
    return items


def total(items, rubric):
    """총점 = 총점에 넣는 항목(in_total이 false가 아닌 것) 점수의 평균."""
    xs = [it["score"] for k, it in items.items()
          if it["score"] is not None and rubric["items"].get(k, {}).get("in_total", True)]
    return round(sum(xs) / len(xs), 1) if xs else None


def _overlap(a0, a1, b0, b1):
    """두 구간 [a0, a1]과 [b0, b1]이 겹치는 길이(초). 안 겹치면 0."""
    return max(0, min(a1, b1) - max(a0, b0))


def find_segments(audio_ev, motion_ev, duration, rubric):
    """10초 창마다 기준을 벗어난 것을 찾고, 이웃한 같은 문제는 하나로 묶는다.

    입력: audio_ev = analyze_audio의 사건, motion_ev = analyze_motion의 사건, duration = 길이(초), rubric = 기준표
    출력: [{item(어느 항목), type(improve 고칠 점 / good 잘한 점 / hold 판단 보류), start, end(초), text}] 시간순
    규칙(창 하나에서):
      - 말이 빨라요: 창 속도 > 본인 평소(10초 창 중앙값) × fast_rel 1.25, 단 450(fast_abs_max)은 늘 넘으면 지적
        [실영상] 기준표 v0.5, ×1.15/1.20/1.25/1.30 비교 후 고름(결정기록 11: 잡음 3/3, 오탐 14).
        창이 6개(1분) 미만이면 예전 절대값 fast_spm 380
      - 말이 느려요: 창 속도 < slow_spm 200 — 근거 기록 없음
      - 판단 보류: 창의 50% 이상 얼굴이 안 보임 → 시선을 탓하지 않음 (구현기록 27)
      - 시선이 벗어나 있어요: 창의 gaze_away_ratio 0.5 이상 시선 벗어남 — 근거 기록 없음
      - 머뭇거림: 문장 중간 긴 멈춤이 있거나 군말 2개 이상 — 2개는 근거 기록 없음
      - 말끝이 작아져요: 말끝 감소 > 8dB(기준표 trailing_drop_db의 x1과 같은 값) — [근거 없음] 사람 채점으로 보정 필요
      - 목소리가 작아졌어요: 작은 문장이 그 창에서 시작(기준 3.5dB는 audio.quiet_sentences)
      - 얼굴을 만졌어요: 얼굴 만지기가 그 창에서 시작
      - 잘한 점(손짓): 고칠 점이 없고 손짓 2회 이상, 속도 270~360 — 근거 기록 없음
    묶기: 같은 항목·같은 종류·같은 문구가 바로 이어지면 하나로 합치고 "(N초)"·"(손짓 N회)"는 더한다
          (예전에는 첫 창 값만 남았다, 구현기록 27)
    관련 기록: 구현기록 27, 28 / 결정기록 11
    """
    seg = rubric["segments"]
    win = seg["window_sec"]
    found = []
    rate = {round(w["start"]): w for w in audio_ev.get("rate_windows", [])}
    # "말이 빨라요"는 본인 평소 속도(10초 창 중앙값) 대비로 본다. 절대값 380은 평소 빠른 사람에게
    # 정상 구간에도 계속 떴다(실영상 A에서 6~7번). 창이 적으면(1분 미만) 예전 절대 기준 (구현기록 28)
    spms = [w["spm"] for w in rate.values()]
    if len(spms) >= 6 and seg.get("fast_rel"):
        base = float(np.median(spms))
        fast_thr = min(base * seg["fast_rel"], seg.get("fast_abs_max", 1e9))
    else:
        base, fast_thr = None, seg["fast_spm"]
    # ── 10초 창을 차례로 보며 규칙에 걸리는 것을 모은다: (항목, 종류, 시작, 끝, 문구)
    t = 0.0
    while t < duration:
        a, b = t, min(t + win, duration)
        rw = rate.get(round(a))
        if rw and rw["spm"] > fast_thr:
            note = f", 평소 {base:.0f}" if base else ""
            found.append(("speech_rate", "improve", a, b, f"말이 빨라요 (약 {rw['spm']:.0f}음절/분{note})"))
        elif rw and rw["spm"] < seg["slow_spm"]:
            found.append(("speech_rate", "improve", a, b, f"말이 느려요 (약 {rw['spm']:.0f}음절/분)"))
        away = sum(_overlap(a, b, x["start"], x["end"]) for x in motion_ev.get("gaze_away", []))
        lost = sum(_overlap(a, b, x["start"], x["end"]) for x in motion_ev.get("unobserved", []))
        if lost / (b - a) >= 0.5:
            found.append(("confidence", "hold", a, b, f"얼굴이 화면에 안 보여요 ({lost:.0f}초): 이 구간 시선·표정은 판단 보류"))
        elif away / (b - a) >= seg["gaze_away_ratio"]:
            found.append(("confidence", "improve", a, b, f"시선이 청중에게서 벗어나 있어요 ({away:.0f}초)"))
        hes = [h for h in audio_ev.get("hesitations", []) if a <= h["start"] < b]
        fil = [f for f in audio_ev.get("fillers", []) if a <= f["t"] < b]
        if hes or len(fil) >= 2:
            bits = []
            if hes:
                bits.append(f"문장 중간에 {max(h['end'] - h['start'] for h in hes):.1f}초 멈춤")
            if fil:
                bits.append("군말 " + ", ".join(sorted({f['word'].strip(',. ') for f in fil})))
            found.append(("confidence", "improve", a, b, "머뭇거림: " + " · ".join(bits)))
        for d in audio_ev.get("trailing", []):
            if a <= d["t"] < b and d["drop"] > 8:
                found.append(("delivery", "improve", a, b, f"말끝이 작아져요 ({d['drop']:.0f}dB 감소)"))
                break
        for q in audio_ev.get("quiet", []):
            if a <= q["start"] < b:
                found.append(("delivery", "improve", a, b, f"목소리가 작아졌어요 (평소보다 {q['below']:.0f}dB 작음)"))
                break
        for x in motion_ev.get("face_touches", []):
            if a <= x["start"] < b:
                found.append(("confidence", "improve", a, b, "손으로 얼굴을 만졌어요"))
                break
        g = [x for x in motion_ev.get("gestures", []) if a <= x["t"] < b]
        has_issue = any(f[2] == a and f[1] == "improve" for f in found)
        if not has_issue and len(g) >= 2 and (not rw or 270 <= rw["spm"] <= 360):
            found.append(("tone_manner", "good", a, b, f"청중을 보며 손짓을 섞어 설명했어요 (손짓 {len(g)}회)"))
        t += win

    # ── 이웃한 같은 지적을 하나로 묶는다
    merged = []
    for f in found:
        last = next((m for m in reversed(merged) if m["item"] == f[0] and m["type"] == f[1]
                     and m["text"].split(" (")[0] == f[4].split(" (")[0]), None)
        if last and abs(last["end"] - f[2]) < 0.01:
            last["end"] = f[3]
            m0, m1 = re.search(r"\((\d+)초\)", last["text"]), re.search(r"\((\d+)초\)", f[4])
            if m0 and m1:  # 이어 붙인 구간은 초를 더한다 (예전에는 첫 10초 창의 값만 남았다)
                last["text"] = last["text"].replace(m0.group(0), f"({int(m0.group(1)) + int(m1.group(1))}초)")
            if last["type"] == "good":
                n0 = int(last["text"].rsplit(" ", 1)[1][:-2]) + int(f[4].rsplit(" ", 1)[1][:-2])
                last["text"] = f"{last['text'].rsplit('(손짓', 1)[0]}(손짓 {n0}회)"
        else:
            merged.append({"item": f[0], "type": f[1], "start": f[2], "end": f[3], "text": f[4]})
    merged.sort(key=lambda m: m["start"])
    return merged
