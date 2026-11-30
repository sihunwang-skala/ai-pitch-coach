"""대본 태그 실행 판정: 대본의 [손 들기] 같은 태그가 그 대사를 말할 때 실제로 나왔는가.

출처: 팀원이 만든 gesture-script-demo(Cue)의 src/analysis.js·vision-analysis.js를 파이썬으로 옮김.
판정 규칙과 기준값은 Cue와 같다. 브라우저 쪽(web/js/gestures.js·vision/gesture-core.js)과 같은 결과를 내야 하므로
둘을 함께 고치고 tools/test_script.py로 대조한다.

프레임 형식(detect.js): g(몸 동작 종류), gObs(양팔이 보임), gQ, hk(손 모양 목록), hObs(양손이 보임), hs

이 파일이 하는 일 세 가지
1. 대본 줄을 실제로 말한 구간 찾기(align_script) — 대본대로 했나, 슬라이드 시점 추정에도 쓴다
2. 대본 태그 동작([손 들기] 등)을 제때 했나(evaluate_script)
3. 업로드 영상의 슬라이드 시작 시각과 "말하지 않은 슬라이드" 추정(slide_marks, 결정기록 13)

기준값 근거: 동작 판정 숫자(3프레임·0.25초·0.5초, 앞 1초·뒤 0.7초, 보인 비율 80%, 3초 안)와
대사 찾기 유사도 0.72는 Cue 데모와 같은 값을 옮긴 것이다. 값 자체를 실험으로 정한 기록은 없다.
간격(0.1초)을 바꾸면 "3프레임" 기준이 흔들린다(결정기록 9).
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
    """대본 글을 줄 단위 계획 목록으로 바꾼다. 줄 맨 앞 [태그]가 있으면 그 줄에서 할 동작으로 본다.

    입력: text 대본 전체 글 ("[손 들기] 안녕하세요" 처럼 태그를 줄 앞에)
    출력: [{"id": "G01", "text": 대사(태그·'/' 뺌), "gesture": 동작 키 또는 "none", "invalid": 모르는 태그면 True}]
    빼는 줄: 빈 줄, '#'·'>'로 시작하는 줄, '---', "[슬라이드 N]" 구분 줄
    태그 이름: 영어 키(raise 등)나 한국어(손 들기 등) 둘 다 받는다
    """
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
    """프레임 → 동작 구간. 3프레임 이상, 0.25초 이상 이어져야 하고 0.5초 넘게 끊기면 새 동작.

    입력: frames 감지 프레임 목록(0.1초마다, 몸 동작 g·손 모양 hk 포함), duration 영상 길이(초)
    출력: [{"id": "P-raise-1", "type": 동작 키, "channel": "pose"/"hand", "start", "end"(초), "confidence": 평균 품질}]
    기준값: 3프레임·0.25초·0.5초 끊김 — Cue 데모와 같은 값(모듈 설명). 실험으로 정한 기록 없음
    """
    out = []

    def collect(lst, typ, channel, present, quality):
        """한 동작 종류에 대해, 그 동작이 보인 프레임이 이어진 구간을 모아 out에 넣는다.
        present(f): 이 프레임에 그 동작이 있나 / quality(f): 그 프레임의 확신도(confidence 평균에 씀)"""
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
    """비교용으로 글자만 남긴다: 유니코드 정규화(NFKC), 소문자, 띄어쓰기·문장부호 삭제."""
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", s).lower())


def _dice(a, b):
    """두 글이 얼마나 비슷한지 빠르게 잰다(글자 2개씩 묶음이 겹치는 비율, Dice 계수 0~1).
    정확한 비교(_similarity) 전에 후보를 추리는 데 쓴다. messages.py·compare 쪽에서도 쓴다."""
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
    """두 글의 정확한 유사도 0~1 = 1 − (편집 거리 / 긴 쪽 길이). 글자를 몇 개 고치면 같아지는지로 잰다."""
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        diag, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, diag + (a[i - 1] != b[j - 1]))
            diag = prev
    return 1 - d[len(b)] / max(len(a), len(b), 1)


def align_script(plans, words):
    """대본 줄마다 받아 적은 단어에서 그 대사를 말한 구간을 찾는다 (대본대로 했나, 슬라이드 시점 추정의 바탕).

    입력: plans parse_script 결과, words 받아 적기 단어 목록 [{"word", "start", "end"}]
    출력: plans와 같은 순서의 목록. 찾았으면 "match": {start, end(초), score(유사도), text(실제로 말한 말)},
          못 찾았으면 "match": None과 "reason"(너무 짧음 / 비슷한 말 없음 / 같은 말이 여러 번이라 모호, ambiguous=True)
    방법: 앞 줄을 찾은 자리(cursor) 뒤에서만 찾는다(대본 순서대로 말한다고 봄).
      단어를 이어 붙인 후보 구간을 만들고 → Dice로 60개 추림 → 편집 거리 유사도로 가장 비슷한 것
    기준값:
    - 대사가 4글자 미만이면 찾지 않는다 (짧으면 아무 데나 맞음)
    - 후보 길이: 대사 길이의 0.65배 이상 ~ 1.6배+5글자 이하, 한 후보는 단어 80개까지
    - 유사도 0.72 미만이면 "말하지 않음". Cue 데모와 같은 값, 실험으로 정한 기록 없음(구현기록 31에서 슬라이드 추정에 그대로 씀)
    - 최고점과 0.025 안의 다른 구간이 있으면 같은 말을 여러 번 한 것 → 대본에도 두 번 있으면 앞의 것, 아니면 모호
    """
    # ── 1) 받아 적은 단어를 시간순으로 (문장부호만 있는 단어는 뺀다)
    units = sorted((w for w in words if _norm(w["word"])), key=lambda w: w["start"])
    cursor, out = 0, []
    for plan in plans:
        target = _norm(plan["text"])
        if len(target) < 4:
            out.append({**plan, "match": None, "reason": "대사가 너무 짧아 안정적으로 찾을 수 없습니다."})
            continue
        # ── 2) 후보 구간: cursor 뒤의 모든 시작점에서 단어를 이어 붙여 대사 길이와 비슷한 구간을 만든다
        cands = []
        for i in range(cursor, len(units)):
            text = ""
            for j in range(i, min(len(units), i + 80)):
                text += _norm(units[j]["word"])
                if len(text) > len(target) * 1.6 + 5:
                    break
                if len(text) >= len(target) * 0.65:
                    cands.append({"i": i, "j": j, "rough": _dice(target, text), "normalized": text})
        # ── 3) 빠른 비교(Dice)로 60개만 남기고, 정확한 유사도로 다시 줄 세운다
        cands.sort(key=lambda c: (-c["rough"], c["i"]))
        cands = [{**c, "score": _similarity(target, c["normalized"])} for c in cands[:60]]
        cands.sort(key=lambda c: (-c["score"], c["i"]))
        best = cands[0] if cands else None
        if not best or best["score"] < 0.72:
            out.append({**plan, "match": None, "reason": "실제 발언에서 충분히 비슷한 대사를 찾지 못했습니다."})
            continue
        # ── 4) 같은 말이 다른 곳에서도 거의 같은 점수로 나오면 어느 쪽인지 모른다
        repeats = next((c for c in cands if c["score"] >= best["score"] - 0.025
                        and (c["i"] > best["j"] or c["j"] < best["i"])), None)
        planned_repeats = sum(_norm(p["text"]) == target for p in plans) > 1
        if repeats and not planned_repeats:
            out.append({**plan, "match": None, "ambiguous": True, "reason": "같은 대사가 여러 번 들려 구간이 모호합니다."})
            continue
        # ── 5) 고른 구간 다음부터 다음 줄을 찾는다
        chosen = (sorted((c for c in cands if c["score"] >= best["score"] - 0.025), key=lambda c: c["i"])[0]
                  if planned_repeats else best)
        cursor = chosen["j"] + 1
        out.append({**plan, "match": {"start": units[chosen["i"]]["start"], "end": units[chosen["j"]]["end"],
                                      "score": round(chosen["score"], 2),
                                      "text": " ".join(u["word"] for u in units[chosen["i"]:chosen["j"] + 1])}})
    return out


def evaluate_script(plans, words, frames, duration, before=1.0, after=0.7):
    """태그가 있는 대본 줄마다, 그 대사를 말할 때 계획한 동작을 했는지 판정한다.

    입력: plans 대본 계획, words 받아 적은 단어, frames 감지 프레임, duration 길이(초),
          before·after 대사 앞 1초 ~ 끝 뒤 0.7초까지를 "제때"로 본다
    출력: (results, events)
      results: 태그 줄마다 {..계획, "status", "reason", "coverage": 그 구간에 팔·손이 보인 비율, "window", "event"}
        status — on_time 제때 / early 먼저 / late 늦게 / held 앞 동작을 이어서 유지 / missing 잘 보였는데 안 함
                 / unknown 잘 안 보여 판정 안 함 / speech_missing 대사를 못 찾음 / ambiguous 대사 위치가 모호
      events: extract_events 결과(모든 동작 구간)
    기준값 (모두 Cue 데모와 같은 값, 실험 기록 없음):
    - 제때 창: 대사 시작 1초 전 ~ 끝 0.7초 뒤
    - 창 밖이라도 3초 안에 시작한 같은 동작은 early/late
    - 팔·손이 보인 비율 80% 미만이면 "안 했다"고 하지 않고 unknown (얼굴 판단 보류와 같은 생각)
    - 동작 하나는 대사 하나에만 쓴다(used)
    """
    events = extract_events(frames, duration)
    used, results = set(), []
    for p in align_script(plans, words):
        if p["gesture"] == "none":
            continue
        if not p["match"]:
            results.append({**p, "status": "ambiguous" if p.get("ambiguous") else "speech_missing"})
            continue
        # ── 1) 이 대사의 "제때" 창과, 그 동안 팔(몸 동작) 또는 손(손 모양)이 보인 비율
        start, end = max(0, p["match"]["start"] - before), min(duration, p["match"]["end"] + after)
        hand = p["gesture"] in HAND_GESTURES
        subject = "양손" if hand else "양팔"
        in_win = [f for f in frames if start <= f["t"] <= end]
        obs = sum(bool(f.get("hObs" if hand else "gObs")) for f in in_win)
        coverage = round(min(1, obs / max(1, len(in_win), (end - start) * 5)), 2)
        w = {"coverage": coverage, "window": {"start": start, "end": end}}
        # ── 2) 창 안에서 시작한 같은 동작이 있으면 제때 (대사 시작에 가장 가까운 것)
        available = [e for e in events if e["type"] == p["gesture"] and e["id"] not in used]
        ontime = sorted((e for e in available if start <= e["start"] <= end),
                        key=lambda e: abs(e["start"] - p["match"]["start"]))
        if ontime:
            used.add(ontime[0]["id"])
            results.append({**p, **w, "status": "on_time", "event": ontime[0], "reason": "대사를 말하는 동안 동작을 시작했습니다."})
            continue
        # ── 3) 없으면: 창 시작 전부터 이어진 동작(held 후보), 창 앞뒤 3초 안의 동작(early/late)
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
        # ── 4) 동작을 못 찾음: 잘 안 보였으면 판정 보류, 앞 대사 동작을 유지 중이면 held, 아니면 missing
        if coverage < 0.8:
            results.append({**p, **w, "status": "unknown",
                            "reason": f"{subject}이 화면에 충분히 보이지 않아({coverage:.0%}) 안 했다고 판정하지 않습니다."})
        elif held and held["id"] in used:
            results.append({**p, **w, "status": "held", "event": held, "reason": "앞 대사에서 시작한 동작을 계속 유지했습니다."})
        else:
            results.append({**p, **w, "status": "missing", "reason": f"{subject}이 잘 보였지만 이 대사에서 계획한 동작이 없었습니다."})
    return results, events


def analyze_script(script_text, words, frames, duration):
    """리포트용 묶음과 기준표 지표 두 개를 돌려준다.

    입력: script_text 대본, words 받아 적은 단어, frames 감지 프레임, duration 길이(초)
    출력: (script, events, metrics)
      script: {"plans": 대본 줄 수, "tags": 태그 줄 수, "results": evaluate_script 결과, "invalid": 모르는 태그가 있는 줄}
      events: 모든 동작 구간
      metrics: script_gesture_rate(태그 동작을 제때·유지한 비율, 톤앤매너의 "스크립트 동작 태그" 지표),
               script_spoken_rate(4글자 이상 대본 줄 중 말한 것으로 찾은 비율)
    대본이 없으면 지표는 None(그 지표는 점수에서 빠짐)
    """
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
    슬라이드 시작 = 그 슬라이드 대사 중 처음 말한 줄의 시각. 대사를 하나도 말하지 않은 슬라이드는 skipped.

    입력: script_text "[슬라이드 N]" 줄로 나뉜 스크립트, words 받아 적은 단어
    출력: [{"n": 슬라이드 번호, "t": 시작(초, 못 찾으면 None), "lines": 대사 줄 수, "spoken": 말한 줄 수, "skipped": 하나도 안 말함}]
          스크립트에 [슬라이드 N] 줄이 없으면 None
    기준값: 대사 찾기는 align_script(유사도 0.72), 4글자 미만 줄은 세지 않는다
    관련 기록: 구현기록 31(만든 기록), 실영상테스트 10·11절(최인서 슬라이드 7을 3번 모두 잡음)
    주의: 슬라이드 시작은 "처음 말한 줄"이라, 앞 슬라이드 대사를 늦게 말하면 시작이 앞당겨 보일 수 있다
    """
    # ── 1) 대사 줄 → 슬라이드 번호 표 (같은 줄이 두 슬라이드에 있으면 앞 슬라이드)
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
    # ── 2) 대본 줄을 말한 구간 찾기, 슬라이드별로 줄 수·말한 줄 수·가장 이른 시각 모으기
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

