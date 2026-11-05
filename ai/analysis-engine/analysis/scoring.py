"""기준표(rubric.json)로 측정값을 점수로 바꾸고, 구간별 잘한 점·고칠 점을 뽑는다. 전부 규칙 코드."""
import copy
import re

import numpy as np

CONTEXTS = ("request", "apology")


def apply_context(rubric, context):
    """발표자가 고른 상황(여러 개 가능)의 조정·구성 체크를 기준표에 더한 사본. 없으면 그대로."""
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
    if v is None:
        return "측정 불가"
    meta = rubric["metrics"][key]
    if meta.get("pct"):
        return f"{v * 100:.{meta['fmt']}f}%"
    return f"{v:.{meta['fmt']}f}{meta['unit']}"


def target_text(rubric, key, p):
    f = lambda v: fmt(rubric, key, v)
    if p["type"] == "range":
        return f"기준 {f(p['ideal'][0])}~{f(p['ideal'][1])}"
    if p["type"] == "higher":
        return f"{f(p['x5'])} 이상이면 만점"
    return f"{f(p['x5'])} 이하면 만점"


def score_items(metrics, rubric):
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
    return max(0, min(a1, b1) - max(a0, b0))


def find_segments(audio_ev, motion_ev, duration, rubric):
    """10초 창마다 기준을 벗어난 것을 찾고, 이웃한 같은 문제는 하나로 묶는다."""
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
