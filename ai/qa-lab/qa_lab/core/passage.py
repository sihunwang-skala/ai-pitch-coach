"""Passage mode: the user supplies a text (e.g. about AI agents); the AI asks about it aloud, the user answers, follow-ups adapt.
The passage replaces the built-in RFP: its sentences become the 'requirements' used for coverage, contradiction and interjection checks.
Long passages are normalised (hard line breaks joined) and sampled evenly so the whole text is covered, not just the beginning."""
from __future__ import annotations
import asyncio, re
from ..contracts import Question, Requirement, Action
from .answer_analyzer import AnswerAnalyzer
from .coverage import Coverage
from .interjection import make_policy
from .planner import PASSAGE_GEN_SYS

MAX_CHARS = 30000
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

async def apply_passage(eng, text: str) -> int:
    """Re-point an existing QAEngine at the passage. Returns number of queued questions."""
    text = text[:MAX_CHARS]
    reqs = [Requirement(f"P{i+1}", s[:300], 2) for i, s in enumerate(split_passage(text))]
    eng.reqs = reqs; eng.cov = Coverage(reqs); eng.analyzer = AnswerAnalyzer(eng.fast, reqs)
    eng.policy = make_policy(eng.interjection_name, eng.fast, reqs); eng.rfp_title = "사용자 지문"; eng.gen_sys = PASSAGE_GEN_SYS
    async def one(c):
        try:
            d = await eng.fast.json(PSYS, f"[지문 일부]\n{c}", 400)
            return (d.get("questions", []) if isinstance(d, dict) else d) or []
        except Exception: return []
    n = 0
    for qs in await asyncio.gather(*[one(c) for c in chunks(text)]):
        for q in qs:
            if isinstance(q, str): q = {"text": q}
            if not isinstance(q, dict): continue
            t = str(q.get("text", "")).strip()
            if len(t) < 6: continue
            try: pr = float(q.get("priority", .5))
            except Exception: pr = .5
            if eng.queue.add(Question(t, Action.DEEPEN, None, pr, "passage", "")): n += 1
    if n == 0: eng.queue.add(Question("이 글의 핵심 내용을 본인의 말로 설명해 주시겠어요?", Action.DEEPEN, None, .5, "passage", "")); n = 1
    return n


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
