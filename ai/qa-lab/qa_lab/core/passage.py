"""Passage mode: the user supplies a text (e.g. about AI agents); the AI asks about it aloud, the user answers, follow-ups adapt.
The passage replaces the built-in RFP: its sentences become the 'requirements' used for coverage, contradiction and interjection checks.
Long passages are normalised (hard line breaks joined) and sampled evenly so the whole text is covered, not just the beginning."""
from __future__ import annotations
import asyncio, hashlib, re
from ..contracts import Question, Requirement, Action
from .answer_analyzer import AnswerAnalyzer
from .coverage import Coverage
from .interjection import make_policy
from .planner import PASSAGE_GEN_SYS

MAX_CHARS = 30000
BANK: dict = {}                    # key -> {"qs":[{"q":..,"a":..}], "done":bool}   questions (+ model answers) prepared before the session starts
PRIORITY = {"busy": False}         # set while a live answer is being processed: the bank builder pauses so it never slows the live path

def bank_key(text: str, llm: str) -> str: return hashlib.sha1((llm + "|" + text[:MAX_CHARS]).encode()).hexdigest()[:12]
async def _idle():
    while PRIORITY["busy"]: await asyncio.sleep(0.05)
PSYS = """당신은 발표 평가위원이다. 아래 [지문 일부]를 읽고 발표자에게 구두로 할 질문 후보를 만든다.
JSON만: {"questions":[{"text":"한국어 1문장, 말로 읽기 쉽게 50자 안팎","priority":0~1}]}
규칙: 지문의 내용에 근거할 것. 서로 다른 관점(개념, 근거·수치, 한계·위험, 적용 방법)으로 2개. 지문에 없는 사실을 단정하지 말 것."""

def normalize(text: str) -> str:
    t = text.replace("\r", "")
    t = re.sub(r"(?m)^([ \t]*\|.*)$", r"\1\n", t)                                                              # every table row becomes its own paragraph
    t = re.sub(r"(?m)^[ \t]*\|?[ \t\-:|]+\|?[ \t]*$", "", t)                                                       # table separator / empty rows (| --- | --- |, |  |  |)
    t = re.sub(r"\*\*|__|`+", "", t); t = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]*", "", t); t = re.sub(r"[ \t]*\|[ \t]*", " · ", t); t = re.sub(r"^[ \t]*·[ \t]*|[ \t]*·[ \t]*$", "", t, flags=re.M); t = re.sub(r"(·\s*){2,}", "· ", t)      # strip markdown (bold, headings, code ticks, table pipes)
    t = re.sub(r"\n{2,}", "\u0001", t); t = re.sub(r"\s*\n\s*", " ", t); t = t.replace("\u0001", "\n")   # keep blank-line paragraph breaks, join hard wraps
    return re.sub(r"[ \t]{2,}", " ", t).strip()

def split_passage(text: str, max_n: int = 14) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?。])\s+|\n+", normalize(text)) if len(p.strip()) >= 10]
    if len(parts) <= max_n: return parts
    step = len(parts) / max_n
    return [parts[int(i * step)] for i in range(max_n)]            # even sample across the whole passage

def chunks(text: str, size: int = 1600, max_n: int = 4) -> list[str]:
    t = normalize(text)
    if len(t) <= size: return [t]
    n = min(max_n, -(-len(t) // size)); span = len(t) // n
    return [t[i * span:(i + 1) * span][:size * 2] for i in range(n)]   # n equal slices covering start..end

def head_of(text: str, n: int = 700) -> str:
    """First few lines of the passage (cut at a sentence end) - enough to ask the first question without reading everything."""
    t = normalize(text)[:n]
    m = max(t.rfind(". "), t.rfind("다. "), t.rfind("? "), t.rfind("\n"))
    return t[:m + 1] if m > n // 3 else t

async def first_question_text(eng, text: str) -> str:
    head = head_of(text)
    pr = f"[지문 앞부분]\n{head}\n\n이 앞부분의 핵심 개념을 확인하는 첫 질문 한 문장만 출력한다.\n"
    for _ in range(2):
        buf = ""
        try:
            async for tok in eng.fast.stream(PASSAGE_GEN_SYS, pr, 90):
                buf += tok
                if "?" in buf or "？" in buf: break
        except Exception: buf = ""
        q = buf.strip().lstrip(" -•·\n")
        if "?" in q: q = q[:q.index("?") + 1]
        if 8 <= len(q) <= 120: return q
    return "이 글의 핵심 내용을 본인의 말로 설명해 주시겠어요?"

async def apply_passage(eng, text: str) -> int:
    """Re-point an existing QAEngine at the passage and make the FIRST question from just the opening lines (about 1 s).
    The remaining questions are prepared in the background while the person is answering (QAEngine.start_prefetch)."""
    text = text[:MAX_CHARS]
    reqs = [Requirement(f"P{i+1}", s[:300], 2) for i, s in enumerate(split_passage(text))]
    eng.reqs = reqs; eng.cov = Coverage(reqs); eng.analyzer = AnswerAnalyzer(eng.fast, reqs)
    eng.policy = make_policy(eng.interjection_name, eng.fast, reqs); eng.rfp_title = "사용자 지문"; eng.gen_sys = PASSAGE_GEN_SYS
    eng.setup_prefetch(chunks(text)); eng._bank = BANK.get(bank_key(text, getattr(eng.fast, "name", ""))); eng._bank_i = 0
    eng.sync_bank()
    if not eng.queue.pending():                                                  # no bank yet: make just the first question from the opening lines
        q0 = await first_question_text(eng, text)
        eng.queue.add(Question(q0, Action.DEEPEN, None, 1.0, "passage", ""))
    return 1

def stt_terms(text: str, k: int = 24, max_chars: int = 220) -> str:
    """Whisper initial prompt built from the passage's own terms (English / snake_case / CamelCase words) so they are spelled right,
    instead of the built-in RFP vocabulary that Whisper otherwise hallucinates into the transcript."""
    from collections import Counter
    c = Counter(w.strip("._-") for w in re.findall(r"[A-Za-z][A-Za-z0-9_\-.]{2,}", text))
    out, n = [], 0
    for w, _ in c.most_common(k * 2):
        if n + len(w) + 2 > max_chars or len(out) >= k: break
        out.append(w); n += len(w) + 2
    return ", ".join(out)


async def _stream_one(llm, system: str, user: str, n: int = 90) -> str:
    buf = ""
    async for tok in llm.stream(system, user, n):
        buf += tok
        if "?" in buf or "？" in buf: break
    q = buf.strip().lstrip(" -•·\n")
    return q[:q.index("?") + 1] if "?" in q else q

async def build_bank(text: str, llm_spec: str, max_q: int = 14):
    """Prepare many questions (and a model answer for each) in the background as soon as the passage is entered, so that the first question,
    [질문 건너뛰기] and every later question are instant. Pauses whenever a live answer is being processed."""
    from .llm import make_llm
    from .planner import is_repeat, GEN_SYS
    from .interjection import _kw
    key = bank_key(text, llm_spec); b = BANK[key] = {"qs": [], "done": False, "chars": len(text)}
    try:
        llm = make_llm(llm_spec); sents = split_passage(text, 40)
        def add(q):
            q = q.strip()
            if 8 <= len(q) <= 120 and not is_repeat(q, [x["q"] for x in b["qs"]], th=0.5): b["qs"].append({"q": q, "a": None})
        await _idle(); head = head_of(text)
        add(await _stream_one(llm, PASSAGE_GEN_SYS, f"[지문 앞부분]\n{head}\n\n이 앞부분의 핵심 개념을 확인하는 첫 질문 한 문장만 출력한다.\n"))
        for c in chunks(text, 1600, 5):                                          # questions from every part of the passage
            await _idle()
            try:
                d = await llm.json(PSYS, f"[지문 일부]\n{c}", 400)
                for q in (d.get("questions", []) if isinstance(d, dict) else d) or []: add(str(q.get("text", q) if isinstance(q, dict) else q))
            except Exception: pass
            if len(b["qs"]) >= max_q: break
        for sent in sents:                                                       # top up with one question per sentence
            if len(b["qs"]) >= max_q: break
            await _idle()
            try: add(await _stream_one(llm, PASSAGE_GEN_SYS, f"Action: SWITCH\n새 영역(이 문장의 내용만으로 질문한다): {sent}\n질문 문장 한 개만 출력한다.\n"))
            except Exception: pass
        for e in b["qs"]:                                                        # model answers, in question order
            await _idle()
            try:
                kw = _kw(e["q"]); ref = " ".join(x for x in sorted(sents, key=lambda z: -len(kw & _kw(z)))[:3])
                buf = ""
                async for tok in llm.stream("당신은 면접 정답 해설자다. [참고 지문]만 근거로 [질문]에 대한 모범 답안을 한국어 존댓말 두 문장, 120자 이내로 쓴다. 지문에 없는 내용은 쓰지 않는다. 답안 문장만 출력한다.", f"[참고 지문]\n{ref}\n[질문]\n{e['q']}\n모범 답안:", 110): buf += tok
                if len(buf.strip()) >= 10: e["a"] = buf.strip()
            except Exception: pass
    except Exception: pass
    finally: b["done"] = True
