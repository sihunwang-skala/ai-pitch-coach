"""이 문장 다시 말하기 — 부분 연습 한 건 분석 (W-E3, 12/3 작업문서 C6·F5·F15).

왜: 리포트에서 고칠 문장을 찾은 뒤, 전체 리허설을 다시 찍지 않고 그 문장만 다시 말해 원래 발언과 비교하게 한다
    (한빛시 2:41 "90%에 미치지 못하면" → "95% 이상, 미달 항목 확대 제외"를 다시 말해 보기).
무엇을: 짧은 음성(최대 60초)의 받아 적기 + 세 가지 비교. 전체 점수·누락·findings는 만들지 않는다(F5)
  ① content    — 그 회차에 백엔드가 고정한 원문 근거(timeline.coaching_plans[].source_quote) 대 실제 발언 (meaning_guard.compare)
  ② line_check — 사용자가 읽으려 한 대사 대 실제 발언. 대사를 "95% 달성"으로 바꾸고 그대로 읽으면 ①은 false, ②는 true
  ③ 쉼·속도    — 문장 경계의 쉼, 말 빠르기. 원래 회차의 같은 메시지 구간과 같은 의미 경계가 양쪽에 있을 때만 쉼을 비교(F15)
근거: 편집한 대사·메시지 글·지금 발표 건 문서로 정답을 바꾸지 않는다. 그 회차 스냅샷의 원문만 — 옛 회차에 근거가 없으면 보류(null)
시각: 원래 영상과 새 녹음은 각자 0초에서 시작한다(섞지 않음)
"""
import re

from . import audio as A, coaching_plan, llm, meaning_guard

MAX_SEC = 60.0  # 부분 연습 녹음 최대 길이(F5). 백엔드·화면도 60초에서 멈춤
PAUSE_MIN = 0.3  # 쉼 목록에 넣는 최소 간격(초) — W-J2 계약값(작업문서 W5)

# ── 클립 측정 (W-J2 지원 님 analysis/clip_measure.py 계약과 같은 모양) ─────────────────────────────
# W-J2가 머지되면 그 함수를 쓰고, 아래 임시 구현은 그 전까지만(작업문서 W5 "선행 전에는 계약대로 목으로 시작")
_SENT_WORD_END = re.compile(r"([.?!]|[다요까])[\"'”’)\]]*$")


def _is_sentence_end(word):
    return bool(_SENT_WORD_END.search((word or "").strip()))


def _local_measure_words(words):
    """W-J2 measure_words 계약: {rate_sps, pauses[{after_text, sec}]}.
    문장 경계 = 단어가 .?! 또는 '다·요·까'로 끝남, 0.3초 이상 쉼만 목록에, 음절은 audio.syllables, 1초 이상 쉼은 속도에서 뺌."""
    words = [w for w in words or [] if (w.get("word") or "").strip()]
    if not words:
        return {"rate_sps": None, "pauses": []}
    syl = sum(A.syllables(w["word"]) for w in words)
    span = words[-1]["end"] - words[0]["start"]
    long_gaps = sum(g for g in (b["start"] - a["end"] for a, b in zip(words, words[1:])) if g >= 1.0)
    talk = span - long_gaps
    pauses, sent = [], []
    for a, b in zip(words, words[1:]):
        sent.append(a["word"].strip())
        if _is_sentence_end(a["word"]):
            gap = b["start"] - a["end"]
            if gap >= PAUSE_MIN:
                pauses.append({"after_text": " ".join(sent), "sec": round(gap, 2)})
            sent = []
    return {"rate_sps": round(syl / talk, 2) if talk > 0 and syl else None, "pauses": pauses}


try:  # W-J2가 들어오면 그쪽(지원 님 소유)을 쓴다
    from .clip_measure import measure_words  # type: ignore
except ImportError:  # pragma: no cover — 머지 전
    measure_words = _local_measure_words


# ── 원래 회차의 같은 메시지 구간 ─────────────────────────────
def message_check(report, message_id):
    for c in (report.get("messages") or {}).get("checks") or []:
        if c.get("id") == message_id:
            return c
    return None


SPAN_SENTS = 4  # 인용을 찾아볼 문장 수(t의 문장부터) [설계값: 메시지 하나는 한두 문장, 받아 적기가 잘게 끊는 것까지]


# [설계값] 고른 쉼 두 대사를 원래 녹화에서 찾아볼 범위(메시지 시각 앞뒤 초) — plans.SEARCH_BEFORE·SEARCH_AFTER와 같은 값
PLAN_BEFORE, PLAN_AFTER = 5.0, 20.0


def plan_of(timeline, message_id):
    """그 회차 스냅샷에서 이 메시지에 고른 쉼 목표(PAUSE)의 두 대사(anchor_text). 없으면 ""."""
    for p in (timeline or {}).get("coaching_plans") or []:
        if (isinstance(p, dict) and str(p.get("message_id")) == message_id and p.get("kind") == "PAUSE"
                and str(p.get("anchor_text") or "").strip()):
            return str(p["anchor_text"])
    return ""


def _overlaps(found, span, t):
    """찾은 두 대사(첫 단어, 끝 단어)가 메시지 구간(span, 없으면 메시지 시각 t)과 겹치나."""
    p0, p1 = found[0]["start"], found[1]["end"]
    t0, t1 = (span["t0"], span["t1"]) if span else (t, t)
    return not (p0 > t1 + 0.05 or p1 < t0 - 0.05)


def _with_plan(report, c, span, anchor):
    """메시지 구간(span)을 고른 쉼 두 대사의 구간까지 넓힘 — 두 대사가 메시지 구간과 겹치고 한 군데에서만 확인될 때만.

    왜: 다시 말하기 기본 대사가 고른 쉼의 두 줄이 됐는데(#379), 원래 구간은 메시지 인용 문장까지라 두 줄 사이 경계가 원래 쪽에
        없어 늘 NO_COMMON_BOUNDARY였다(#379 지원 님 리뷰). 못 찾거나 두 군데면 넓히지 않고 메시지 구간 그대로."""
    t = c["t"]
    near = [w for w in report.get("words") or [] if t - PLAN_BEFORE <= w["start"] <= t + PLAN_AFTER]
    found = coaching_plan.locate_pair(anchor, near)
    if found is None:
        return span
    if not _overlaps(found, span, t):
        return span  # 메시지 구간과 떨어진 곳의 같은 두 대사 — 이 메시지 경계로 쓰지 않음
    p0, p1 = found[0]["start"], found[1]["end"]
    t0, t1 = (span["t0"], span["t1"]) if span else (t, t)
    lo, hi = min(t0, p0), max(t1, p1)
    words = [w for w in report.get("words") or [] if lo - 0.01 <= w["start"] and w["end"] <= hi + 0.01]
    return {"quote": (span or {}).get("quote") or c.get("quote") or "", "t0": round(lo, 2), "t1": round(hi, 2), "words": words}


def _plan_pause(report, message_id, anchor, cur_words):
    """고른 쉼 두 대사(anchor)의 경계를 원래 녹화·이번 녹음 양쪽에서 coaching_plan.observe_pause로 재서 비교. 못 쓰면 None(→ 문장 끝 방식).

    왜: 문장 끝 표시(마침표·'다')로 경계를 찾는 pause_comparison은 대본 두 줄이 줄바꿈으로만 나뉘면("…업무 처리" / "다음은…")
        받아쓰기에 문장 끝이 없어 UNAVAILABLE·NO_COMMON_BOUNDARY였다(#381 지원 님 리뷰). 고른 두 대사로 자리를 찾으면 문장 끝 표시와
        상관없이 같은 경계를 양쪽에서 잰다. 한쪽만 재지면 NO_COMMON_BOUNDARY(잰 쪽 초만), 둘 다 못 재면 None"""
    if not anchor:
        return None
    c = message_check(report, message_id)
    if not c or c.get("t") is None:
        return None
    plan = {"kind": "PAUSE", "anchor_text": anchor}
    # 원래 쪽은 _with_plan과 같은 조건 — 두 대사가 메시지 구간과 겹칠 때만 잰다. 떨어진 곳(8초 뒤)의 같은 두 대사 쉼을
    # 이 메시지 비교에 넣지 않음(#381 지원 님 리뷰 2)
    near = [w for w in report.get("words") or [] if c["t"] - PLAN_BEFORE <= w["start"] <= c["t"] + PLAN_AFTER]
    found = coaching_plan.locate_pair(anchor, near)
    orig = None
    if found is not None and _overlaps(found, _quote_span(report, c), c["t"]):
        pair = [w for w in near if found[0]["start"] - 0.01 <= w["start"] and w["end"] <= found[1]["end"] + 0.01]
        orig = coaching_plan.observe_pause(plan, pair)["value"]
    cur = coaching_plan.observe_pause(plan, cur_words)["value"]
    if orig is not None and cur is not None:
        return {"status": "COMPARABLE", "original_sec": round(orig, 2), "current_sec": round(cur, 2),
                "delta_sec": round(cur - orig, 2)}
    if orig is None and cur is None:
        return None
    return {"status": "NO_COMMON_BOUNDARY", "original_sec": None if orig is None else round(orig, 2),
            "current_sec": None if cur is None else round(cur, 2), "delta_sec": None}


def original_span(report, message_id, anchor=""):
    """그 회차의 같은 메시지 구간: messages.checks의 quote·t로 찾는다. 출력 {quote, t0, t1, words} 또는 None.

    인용 **전체**(llm.norm)가 t의 문장에서 시작해 이어진 문장(최대 SPAN_SENTS개) 안에서 끝나야 하고, 그 문장들을 구간으로 쓴다. 끝 몇 글자만 맞추면 "…않습니다"처럼 어미가 같은 다른 문장을 열었다(#332 지원 님 리뷰 2) — 못 찾으면 None(보류).
    """
    c = message_check(report, message_id)
    if not c or c.get("t") is None:
        return None
    span = _quote_span(report, c)
    return _with_plan(report, c, span, anchor) if anchor else span


def _quote_span(report, c):
    """메시지 인용 문장들의 구간(original_span 설명 참고). 못 찾으면 None."""
    want = llm.norm(c.get("quote") or "")
    if len(want) < 4:
        return None
    sents = [s for s in A.sentences(report.get("words") or []) if s]
    start = next((i for i, s in enumerate(sents) if s[0]["start"] - 0.05 <= c["t"] <= s[-1]["end"]), None)
    if start is None:
        return None
    texts = [llm.norm("".join(w["word"] for w in s)) for s in sents[start:start + SPAN_SENTS]]
    for b in range(len(texts)):
        if want in "".join(texts[:b + 1]):
            if b > 0 and want in "".join(texts[1:b + 1]):
                return None  # 인용이 t의 문장이 아니라 뒤 문장에서 시작 — 시각과 인용이 어긋남(보류)
            span = [w for s in sents[start:start + b + 1] for w in s]
            return {"quote": c["quote"], "t0": round(span[0]["start"], 2), "t1": round(span[-1]["end"], 2), "words": span}
    return None


# ── 같은 의미 경계의 쉼 비교 ─────────────────────────────
def _boundaries(words):
    """문장 경계 목록: [((앞 낱말 norm, 다음 낱말 norm), 간격 초)] — 0.3초 미만도 단어 시각이 있으면 실제 간격(C6).
    경계는 양쪽 낱말로 식별한다 — 다음 낱말만 보면 "그"처럼 흔한 낱말에서 다른 경계끼리 비교했다(#332 지원 님 리뷰 3)."""
    out = []
    for a, b in zip(words, words[1:]):
        if _is_sentence_end(a["word"]):
            out.append(((llm.norm(a["word"]), llm.norm(b["word"])), round(max(0.0, b["start"] - a["end"]), 2)))
    return out


def _unique(bounds):
    """한 녹음에 같은 열쇠의 경계가 두 번 이상이면 어느 쪽인지 알 수 없어 뺀다(보류)."""
    keys = [k for k, _ in bounds]
    return [(k, sec) for k, sec in bounds if keys.count(k) == 1 and all(k)]


def pause_comparison(orig_words, cur_words):
    """이번 녹음의 문장 경계 중 원래 구간에도 같은 의미 경계(다음 문장 첫 낱말이 같은 문장 경계)가 있는 첫 경계를 비교.

    출력: {status, original_sec, current_sec, delta_sec}
      COMPARABLE: 양쪽에 같은 경계 → delta = 이번 − 원래
      NO_COMMON_BOUNDARY: 한쪽에만 경계 → 확인할 수 있는 쪽 초만(1차 한 문장 · 2차 두 문장)
      UNAVAILABLE: 원래 구간을 못 찾았거나 이번 녹음에 경계가 없음
    """
    cur = _unique(_boundaries(cur_words))
    if orig_words is None:
        return {"status": "UNAVAILABLE", "original_sec": None, "current_sec": cur[0][1] if cur else None, "delta_sec": None}
    orig = dict(_unique(_boundaries(orig_words)))
    for key, sec in cur:
        if key and key in orig:
            return {"status": "COMPARABLE", "original_sec": orig[key], "current_sec": sec,
                    "delta_sec": round(sec - orig[key], 2)}
    if cur or orig:
        return {"status": "NO_COMMON_BOUNDARY", "original_sec": None if cur else next(iter(orig.values())),
                "current_sec": cur[0][1] if cur else None, "delta_sec": None}
    return {"status": "UNAVAILABLE", "original_sec": None, "current_sec": None, "delta_sec": None}


def _check(r):
    return {"ok": r["ok"], "missing": r["missing"], "changed": r["changed"]}


def source_of(timeline, message_id):
    """그 회차에 백엔드가 고정한 원문 근거(timeline.coaching_plans[].source_quote, W-B8 스냅샷). 없으면 ""(→ content 보류).

    메시지 글(사용자가 적은 메시지)은 원문이 아니라서 쓰지 않는다 — 메시지를 "95% 달성"으로 적고 그대로 읽으면 content가 통과했다
    (#332 지원 님 리뷰 1). 행동을 고르지 않았어도 근거가 있는 메시지는 스냅샷에 들어온다(C9)."""
    for p in (timeline or {}).get("coaching_plans") or []:
        if isinstance(p, dict) and str(p.get("message_id")) == message_id and str(p.get("source_quote") or "").strip():
            return str(p["source_quote"])
    return ""


# [설계값] 받아쓰기가 원문 근거 문장을 못 찾았어도(고유명사 오인식 "한빛시"→"3bc") 발언이 메시지 글과 이만큼 비슷하면
# 메시지가 이미 맞게 담은 원문 사실은 말한 것으로 본다. 글자 2-gram 겹침(meaning_guard._score) — W9 1번 녹음 0.6대, 엉뚱한 문장은 0.2 아래
SAID_LIKE_MESSAGE = 0.5


def _aspect(item):
    """meaning_guard 결과 한 줄의 종류 — '부정: "원문" → "새 글"'은 '부정', '95% 미만 → 90% 미만'은 '95% 미만'."""
    head = item.split(" → ")[0]
    return head.split(":")[0] if head.startswith(("부정:", "범위:", "시점:", "지표:")) else head


def content_check(source, message, said):
    """원문 근거(source) 대 발언(said) — 단, 메시지 글(message)이 원래 담지 않은 원문 사실은 요구하지 않는다.

    왜: content가 원문 근거 문장 전체를 요구해서, 메시지("모든 처리는 한빛시 전산실 안에서 합니다")를 그대로 말해도 메시지에 없는
        원문의 부정("…외부로 개인정보를 보내지 않는다")이 빠졌다고 ok=false였다(12/4 W9 배포 시험, 사용자 결정).
    어떻게 (원문 문장마다 따로 — 한 문장에서 면제한 종류를 다른 문장에 넓히지 않음, #377 지원 님 리뷰 1):
      ① 메시지가 그 원문 문장을 아예 담지 않으면(compare(문장, message)가 문장째 missing) 그 문장은 요구하지 않음
      ② 담았으면 compare(문장, message)에서 걸리는 것 중 '빠진 조각'과 부정·범위·시점 종류는 그 문장 안에서만 면제.
         숫자·경계가 바뀐 것은 면제하지 않음 — 메시지를 "95% 달성"처럼 틀리게 적고 그대로 읽어도 false(#332 리뷰 1)
      ③ 받아쓰기가 원문 문장을 통째로 못 찾았어도 발언이 메시지와 SAID_LIKE_MESSAGE 이상 비슷하면 메시지 판정을 따름
      ④ 원문 문장이 모두 ①로 빠져 확인한 사실이 하나도 없으면, 발언이 메시지와 비슷한지로만 판정(엉뚱한 말은 false, #377 리뷰 2)
    한계: 메시지에 없는 원문 부정을 발언이 반대로 말한 경우("…개인정보를 보냅니다")는 이 확인에서 잡지 않는다(메시지 밖 내용).
    """
    base = meaning_guard.compare(source or "", said)
    if base["ok"] is None or not (message or "").strip():
        return base
    like_message = meaning_guard._score(message, said) >= SAID_LIKE_MESSAGE
    missing, changed, checked = [], [], 0
    for f in meaning_guard.facts(source):
        sent = f["sent"]
        ref = meaning_guard.compare(sent, message)
        if sent in ref["missing"]:
            continue  # ① 메시지가 이 원문 문장을 담지 않음
        checked += 1
        got = meaning_guard.compare(sent, said)
        kinds = {_aspect(c) for c in ref["changed"] if _aspect(c) in ("부정", "범위", "시점")}
        whole = sent in got["missing"]
        for m in got["missing"]:
            if m in ref["missing"] or _aspect(m) in kinds:
                continue
            if m == sent and like_message:
                continue  # ③ 받아쓰기가 문장을 못 찾았지만 발언이 메시지와 같음
            missing.append(m)
        changed += [c for c in got["changed"] if _aspect(c) not in kinds]
        if whole and like_message:
            changed += [c for c in ref["changed"] if _aspect(c) not in kinds and c not in changed]
    if checked == 0:  # ④
        return {**base, "ok": like_message, "missing": [] if like_message else [message], "changed": []}
    return {**base, "ok": not missing and not changed, "missing": missing, "changed": changed}


def analyze(report, message_id, line, words, duration_sec, source="", anchor=""):
    """부분 연습 결과 (C6 PracticeView.result와 같은 내용, snake_case).

    입력: report 그 회차 리포트, message_id, line 읽으려 한 대사, words 이번 녹음 받아 적기 단어, duration_sec 녹음 길이,
          source 그 회차에 고정한 원문 근거(source_of). 없으면 content는 ok null(보류)
          anchor 그 회차에 고른 쉼 목표의 두 대사(plan_of). 있으면 원래 구간을 그 경계까지 넓혀 쉼을 비교
    출력: {said_text, duration_sec, content, line_check, pause_comparison, pauses, rate_sps, gesture, original}
    """
    said = " ".join((w.get("word") or "").strip() for w in words).strip()
    message = (message_check(report, message_id) or {}).get("text") or ""
    content = content_check(source, message, said)  # 근거 없음 → ok None. 메시지가 담지 않은 원문 사실은 요구 안 함
    line_check = meaning_guard.compare(line or "", said)
    m = measure_words(words)
    span = original_span(report, message_id, anchor)  # 고른 쉼 두 대사가 있으면 그 경계까지 포함(#379 리뷰)
    original = None
    if span:
        om = measure_words(span["words"])
        original = {"quote": span["quote"], "t0": span["t0"], "t1": span["t1"], "rate_sps": om["rate_sps"],
                    "pauses": om["pauses"]}
    return {
        "said_text": said,
        "duration_sec": round(float(duration_sec), 2),
        "content": _check(content),
        "line_check": _check(line_check),
        "pause_comparison": _plan_pause(report, message_id, anchor, words) or pause_comparison(span["words"] if span else None, words),
        "pauses": m["pauses"],
        "rate_sps": m["rate_sps"],
        "gesture": "NOT_MEASURED",  # 음성만 녹음 — 손짓·시선은 확인하지 않음(F5)
        "original": original,
    }
