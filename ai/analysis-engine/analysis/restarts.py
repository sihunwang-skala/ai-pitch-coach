""""잠깐, 다시" 구간 찾기 (검토 M5).

리허설은 한 번에 잘하는 사람이 없고 중간에 다시 시작한다(멘토링 11/4). 지금 규칙으로는 그 구간이 머뭇거림·군말로 감점된다.
전사문에서 다시 시작한 곳을 찾아 표시하고, 고르면 그 구간의 머뭇거림·군말을 점수에서 뺀다.

찾는 방법 (규칙 코드)
1. 다시 말하기: 뒤 문장이 앞 문장(20초 안)과 같은 말로 시작한다. 앞 문장 앞부분 8글자 이상이 같거나, 앞 문장 전체가 뒤 문장의 앞부분이다.
2. 다시 하겠다는 말: "다시 하겠습니다", "잠깐만요", "죄송합니다 다시" 같은 짧은 문장.

기본으로 점수에서 빼고, 리포트에서 되돌릴 수 있다 (결정기록 8). AI(LLM)는 쓰지 않는다.
"""
from .llm import norm

CUES = ("다시하겠", "다시할게", "다시시작", "처음부터다시", "잠깐만", "잠시만요", "죄송합니다다시", "아니다시", "다시말씀드리겠")
NOT_RESTART = ("다시말씀드리면", "다시한번말씀", "다시강조")  # 강조를 위해 되풀이하는 말


def detect(sentences, window=20.0):
    """전사문 문장에서 "잠깐, 다시" 구간을 찾는다.

    입력: sentences = [{start, end(초), text}] 문장 목록, window = 다시 말하기로 볼 앞뒤 문장 간격 한도(초)
    출력: [{start, end, reason}] 시간순, 겹치거나 0.5초 안으로 붙은 구간은 하나로 합침
    규칙:
      1) 다시 하겠다는 말: 띄어쓰기 뺀 25글자 이하 문장에 CUES가 있고 NOT_RESTART(강조용 되풀이)가 없으면.
         구간 = (바로 앞 문장이 3초 안이면 그 앞 문장부터) ~ 다음 문장 시작
      2) 같은 말로 다시 시작: 다음 1~2문장이 window초 안에 시작하고, 앞 8글자가 같거나 앞 문장 전체가 뒤 문장의 앞부분이면.
         구간 = 앞 문장 시작 ~ 다시 시작한 문장 시작
    기준값: 25글자, 8글자, 4글자, 3초, 20초, 0.5초 — 근거 기록 없음(설계값, 멘토링 11/4 "리허설은 중간에 다시 시작한다"에서 출발)
    """
    out = []
    for i, s in enumerate(sentences):
        n = norm(s["text"])
        if len(n) <= 25 and any(c in n for c in CUES) and not any(x in n for x in NOT_RESTART):
            nxt = sentences[i + 1] if i + 1 < len(sentences) else None
            start = sentences[i - 1]["start"] if i > 0 and s["start"] - sentences[i - 1]["end"] < 3 else s["start"]
            out.append({"start": start, "end": nxt["start"] if nxt else s["end"], "reason": f"다시 하겠다는 말: \"{s['text']}\""})
        for j in (i + 1, i + 2):
            if j >= len(sentences):
                break
            t = sentences[j]
            if t["start"] - s["end"] > window:
                break
            a, b = n, norm(t["text"])
            same_head = len(a) >= 8 and len(b) >= 8 and a[:8] == b[:8]
            prefix = 4 <= len(a) < len(b) and b.startswith(a)
            if (same_head or prefix) and not any(x in b for x in NOT_RESTART):
                out.append({"start": s["start"], "end": t["start"],
                            "reason": f"같은 말로 다시 시작: \"{s['text'][:30]}\" → \"{t['text'][:30]}\""})
                break
    out.sort(key=lambda r: r["start"])
    merged = []
    for r in out:
        if merged and r["start"] <= merged[-1]["end"] + 0.5:
            merged[-1]["end"] = max(merged[-1]["end"], r["end"])
            merged[-1]["reason"] += " / " + r["reason"]
        else:
            merged.append(dict(r))
    for r in merged:
        r["start"], r["end"] = round(r["start"], 2), round(r["end"], 2)
    return merged


def _inside(t, ranges):
    """시각 t(초)가 구간 중 하나 안에 있는지(앞뒤 0.3초 여유)."""
    return any(r["start"] - 0.3 <= t <= r["end"] + 0.3 for r in ranges)


def exclude(metrics, events, findings, restarts, duration):
    """다시 하기 구간의 머뭇거림·군말을 빼고 분당 횟수를 다시 낸다. 바뀐 값과 뺀 개수를 돌려준다.

    입력: metrics = 지표, events = 음성 사건(fillers, hesitations), findings = 구간 지적 목록,
          restarts = detect 결과, duration = 길이(초)
    출력: (바뀐 지표 사본, 군말·멈춤 지적(FILLER·MID_PAUSE·LONG_SILENCE) 중 다시 하기 구간과 겹치는 것을 뺀 지적 목록,
           {fillers: 뺀 군말 수, hesitations: 뺀 멈춤 수, seconds: 뺀 시간 초})
    분당 횟수는 다시 하기 구간 시간을 뺀 길이로 나눈다(최소 1초).
    """
    if not restarts:
        return metrics, findings, {"fillers": 0, "hesitations": 0, "seconds": 0}
    cut = sum(r["end"] - r["start"] for r in restarts)
    minutes = max((duration - cut) / 60, 1 / 60)
    fil = [f for f in events.get("fillers", []) if not _inside(f["t"], restarts)]
    hes = [h for h in events.get("hesitations", []) if not _inside(h["start"], restarts)]
    m = dict(metrics)
    if m.get("filler_per_min") is not None:
        m["filler_per_min"] = len(fil) / minutes
    if m.get("filler_count") is not None:  # "다시" 구간 군말을 뺀 총횟수 (구현기록 48)
        m["filler_count"] = len(fil)
    if m.get("hesitation_per_min") is not None:
        m["hesitation_per_min"] = len(hes) / minutes
    # 군말·멈춤 지적만 뺀다. code가 없는 예전 리포트는 문구("머뭇거림")로 알아본다 (구현기록 35)
    pause = lambda f: f.get("code") in ("FILLER", "MID_PAUSE", "LONG_SILENCE") or f["text"].startswith("머뭇거림")  # LONG_SILENCE: 구현기록 69
    keep = [f for f in findings if not (pause(f) and
                                        any(f["start"] < r["end"] and r["start"] < f["end"] for r in restarts))]
    return m, keep, {"fillers": len(events.get("fillers", [])) - len(fil),
                     "hesitations": len(events.get("hesitations", [])) - len(hes), "seconds": round(cut, 1)}
