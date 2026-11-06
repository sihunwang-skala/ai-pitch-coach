"""대본 태그 실행 판정: 대본의 [손 들기] 같은 태그가 그 대사를 말할 때 실제로 나왔는가.

출처: 팀원이 만든 gesture-script-demo(Cue)의 src/analysis.js·vision-analysis.js를 파이썬으로 옮김.
판정 규칙과 기준값은 Cue와 같다. 브라우저 쪽(web/js/gestures.js)과 같은 결과를 내야 하므로
둘을 함께 고치고 tools/test_script.py로 대조한다.

프레임 형식(detect.js): g(몸 동작 종류), gObs(양팔이 보임), gQ, hk(손 모양 목록), hObs(양손이 보임), hs
"""
import math
import re
import unicodedata

BODY_GESTURES = {"raise": "손 들기", "spread": "양손 펼치기", "extend": "팔 뻗기"}
HAND_GESTURES = {"open_palm": "손바닥 펼침", "pointing_up": "검지 들기"}
GESTURES = {**BODY_GESTURES, **HAND_GESTURES}
# 판정이 확정된 상태 (점수 계산에 쓰는 것)
DECIDED = ("on_time", "early", "late", "held", "missing")


def parse_script(text):
    aliases = {**{k: k for k in GESTURES}, **{v: k for k, v in GESTURES.items()}}
    lines = [s.strip() for s in text.splitlines()]
    lines = [s for s in lines if s and not s.startswith(("#", ">")) and s != "---"
             and not re.fullmatch(r"\[슬라이드[^\]]*\]", s)]
    plans = []
    for i, line in enumerate(lines):
        m = re.match(r"^\[([^\]]+)\]\s*(.*)$", line)
        key = aliases.get(m.group(1)) if m else None
        plans.append({"id": f"G{i + 1:02d}", "text": re.sub(r"/+", " ", m.group(2) if m else line).strip(),
                      "gesture": key or "none", "invalid": bool(m) and not key})
    return plans


def extract_events(frames, duration=math.inf):
    """프레임 → 동작 구간. 3프레임 이상, 0.25초 이상 이어져야 하고 0.5초 넘게 끊기면 새 동작."""
    out = []

    def collect(lst, typ, channel, present, quality):
        a, n = None, 0
        for f in lst + [None]:
            if a and (f is None or not present(f) or f["t"] - a["last"] > 0.5):
                if a["hits"] >= 3 and a["last"] - a["start"] >= 0.25:
                    n += 1
                    out.append({"id": f"{channel[0].upper()}-{typ}-{n}", "type": typ, "channel": channel,
                                "start": a["start"], "end": min(duration, a["last"] + 0.1),
                                "confidence": round(a["score"] / a["hits"], 3)})
                a = None
            if f is not None and present(f):
                a = a or {"start": f["t"], "last": f["t"], "hits": 0, "score": 0}
                a["last"] = f["t"]
                a["hits"] += 1
                a["score"] += quality(f)

    body = [f for f in frames if "g" in f]
    hand = [f for f in frames if "hk" in f]
    for typ in BODY_GESTURES:
        collect(body, typ, "pose", lambda f, t=typ: f["g"] == t, lambda f: f.get("gQ") or 0)
    for typ in HAND_GESTURES:
        collect(hand, typ, "hand", lambda f, t=typ: t in f["hk"], lambda f, t=typ: (f.get("hs") or {}).get(t, 0))
    return sorted(out, key=lambda e: (e["start"], e["id"]))


def _norm(s):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", s).lower())


def _dice(a, b):
    if a == b:
        return 1.0
    if len(a) < 2 or len(b) < 2:
        return 0.0
    m = {}
    for i in range(len(a) - 1):
        m[a[i:i + 2]] = m.get(a[i:i + 2], 0) + 1
    hit = 0
    for i in range(len(b) - 1):
        s = b[i:i + 2]
        if m.get(s, 0) > 0:
            hit += 1
            m[s] -= 1
    return 2 * hit / (len(a) + len(b) - 2)


def _similarity(a, b):
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        diag, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, diag + (a[i - 1] != b[j - 1]))
            diag = prev
    return 1 - d[len(b)] / max(len(a), len(b), 1)


def align_script(plans, words):
    units = sorted((w for w in words if _norm(w["word"])), key=lambda w: w["start"])
    cursor, out = 0, []
    for plan in plans:
        target = _norm(plan["text"])
        if len(target) < 4:
            out.append({**plan, "match": None, "reason": "대사가 너무 짧아 안정적으로 찾을 수 없습니다."})
            continue
        cands = []
        for i in range(cursor, len(units)):
            text = ""
            for j in range(i, min(len(units), i + 80)):
                text += _norm(units[j]["word"])
                if len(text) > len(target) * 1.6 + 5:
                    break
                if len(text) >= len(target) * 0.65:
                    cands.append({"i": i, "j": j, "rough": _dice(target, text), "normalized": text})
        cands.sort(key=lambda c: (-c["rough"], c["i"]))
        cands = [{**c, "score": _similarity(target, c["normalized"])} for c in cands[:60]]
        cands.sort(key=lambda c: (-c["score"], c["i"]))
        best = cands[0] if cands else None
        if not best or best["score"] < 0.72:
            out.append({**plan, "match": None, "reason": "실제 발언에서 충분히 비슷한 대사를 찾지 못했습니다."})
            continue
        repeats = next((c for c in cands if c["score"] >= best["score"] - 0.025
                        and (c["i"] > best["j"] or c["j"] < best["i"])), None)
        planned_repeats = sum(_norm(p["text"]) == target for p in plans) > 1
        if repeats and not planned_repeats:
            out.append({**plan, "match": None, "ambiguous": True, "reason": "같은 대사가 여러 번 들려 구간이 모호합니다."})
            continue
        chosen = (sorted((c for c in cands if c["score"] >= best["score"] - 0.025), key=lambda c: c["i"])[0]
                  if planned_repeats else best)
        cursor = chosen["j"] + 1
        out.append({**plan, "match": {"start": units[chosen["i"]]["start"], "end": units[chosen["j"]]["end"],
                                      "score": round(chosen["score"], 2),
                                      "text": " ".join(u["word"] for u in units[chosen["i"]:chosen["j"] + 1])}})
    return out


def evaluate_script(plans, words, frames, duration, before=1.0, after=0.7):
    events = extract_events(frames, duration)
    used, results = set(), []
    for p in align_script(plans, words):
        if p["gesture"] == "none":
            continue
        if not p["match"]:
            results.append({**p, "status": "ambiguous" if p.get("ambiguous") else "speech_missing"})
            continue
        start, end = max(0, p["match"]["start"] - before), min(duration, p["match"]["end"] + after)
        hand = p["gesture"] in HAND_GESTURES
        subject = "양손" if hand else "양팔"
        in_win = [f for f in frames if start <= f["t"] <= end]
        obs = sum(bool(f.get("hObs" if hand else "gObs")) for f in in_win)
        coverage = round(min(1, obs / max(1, len(in_win), (end - start) * 5)), 2)
        w = {"coverage": coverage, "window": {"start": start, "end": end}}
        available = [e for e in events if e["type"] == p["gesture"] and e["id"] not in used]
        ontime = sorted((e for e in available if start <= e["start"] <= end),
                        key=lambda e: abs(e["start"] - p["match"]["start"]))
        if ontime:
            used.add(ontime[0]["id"])
            results.append({**p, **w, "status": "on_time", "event": ontime[0], "reason": "대사를 말하는 동안 동작을 시작했습니다."})
            continue
        held = next((e for e in events if e["type"] == p["gesture"] and e["start"] < start < e["end"]), None)
        near = sorted(((e, start - e["start"] if e["start"] < start else e["start"] - end) for e in available),
                      key=lambda x: x[1])
        near = next((e for e, gap in near if gap <= 3), None)
        ev = near or held
        if ev and ev["id"] not in used:
            used.add(ev["id"])
            early = ev["start"] < start
            results.append({**p, **w, "status": "early" if early else "late", "event": ev,
                            "reason": "대사보다 먼저 동작을 시작했습니다." if early else "대사가 끝난 뒤에 동작을 시작했습니다."})
            continue
        if coverage < 0.8:
            results.append({**p, **w, "status": "unknown",
                            "reason": f"{subject}이 화면에 충분히 보이지 않아({coverage:.0%}) 안 했다고 판정하지 않습니다."})
        elif held and held["id"] in used:
            results.append({**p, **w, "status": "held", "event": held, "reason": "앞 대사에서 시작한 동작을 계속 유지했습니다."})
        else:
            results.append({**p, **w, "status": "missing", "reason": f"{subject}이 잘 보였지만 이 대사에서 계획한 동작이 없었습니다."})
    return results, events


def analyze_script(script_text, words, frames, duration):
    """리포트용 묶음과 기준표 지표 두 개를 돌려준다."""
    plans = parse_script(script_text or "")
    results, events = evaluate_script(plans, words, frames, duration) if plans else ([], extract_events(frames, duration))
    decided = [r for r in results if r["status"] in DECIDED]
    lines = [p for p in align_script(plans, words)] if plans else []
    metrics = {
        # 태그 동작을 제때(또는 이어서 유지) 한 비율. 화면에 안 보여 판정 못 한 태그는 빼고 센다
        "script_gesture_rate": (sum(r["status"] in ("on_time", "held") for r in decided) / len(decided)) if decided else None,
        # 대본 줄 중 실제로 말한 것으로 찾은 비율
        "script_spoken_rate": (sum(bool(p["match"]) for p in lines if len(_norm(p["text"])) >= 4)
                               / max(1, sum(len(_norm(p["text"])) >= 4 for p in lines))) if lines else None,
    }
    invalid = [p["text"] for p in plans if p.get("invalid")]
    return {"plans": len(plans), "tags": len(results), "results": results, "invalid": invalid}, events, metrics


def slide_marks(script_text, words):
    """업로드 영상은 슬라이드를 언제 넘겼는지 모른다. 스크립트의 [슬라이드 N] 구분과 전사 정렬로 추정한다 (결정기록 13).
    슬라이드 시작 = 그 슬라이드 대사 중 처음 말한 줄의 시각. 대사를 하나도 말하지 않은 슬라이드는 skipped."""
    slide, line_slide = 0, {}
    for line in (script_text or "").splitlines():
        m = re.match(r"\s*\[슬라이드\s*(\d+)", line)
        if m:
            slide = int(m.group(1))
            continue
        if line.strip():
            line_slide.setdefault(_norm(re.sub(r"\[[^\]]*\]|/+", " ", line)), slide)
    if not slide:
        return None
    plans = parse_script(script_text)
    aligned = align_script(plans, words)
    per = {}
    for p in aligned:
        n = line_slide.get(_norm(p["text"]))
        if n is None or len(_norm(p["text"])) < 4:
            continue
        d = per.setdefault(n, {"lines": 0, "spoken": 0, "t": None})
        d["lines"] += 1
        if p["match"]:
            d["spoken"] += 1
            d["t"] = p["match"]["start"] if d["t"] is None else min(d["t"], p["match"]["start"])
    out = [{"n": n, "t": d["t"], "lines": d["lines"], "spoken": d["spoken"], "skipped": d["spoken"] == 0}
           for n, d in sorted(per.items())]
    # 시각이 앞 슬라이드보다 이르면(대사 순서를 바꿔 말함) 그 슬라이드 시작은 앞 슬라이드 시작으로 맞춘다
    last = 0.0
    for o in out:
        if o["t"] is not None:
            o["t"] = max(o["t"], last)
            last = o["t"]
    return out

