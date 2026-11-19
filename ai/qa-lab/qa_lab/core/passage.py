"""Passage mode: the user supplies a text (e.g. about AI agents); the AI asks about it aloud, the user answers, follow-ups adapt.
The passage replaces the built-in RFP: its sentences become the 'requirements' used for coverage, contradiction and interjection checks."""
from __future__ import annotations
import re
from ..contracts import Question, Requirement, Action
from .answer_analyzer import AnswerAnalyzer
from .coverage import Coverage
from .interjection import make_policy

PSYS = """당신은 발표 평가위원이다. 아래 [지문]을 읽고 발표자에게 구두로 할 첫 질문 후보를 만든다.
JSON만: {"questions":[{"text":"한국어 1문장, 말로 읽기 쉽게 40자 안팎","priority":0~1}]}
규칙: 지문의 내용에 근거할 것. 서로 다른 관점(개념, 근거·수치, 한계·위험, 적용 방법)으로 4개. 지문에 없는 사실을 단정하지 말 것."""

def split_passage(text: str, max_n: int = 14) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?。])\s+|\n+", text) if len(p.strip()) >= 10]
    return parts[:max_n]

async def apply_passage(eng, text: str) -> int:
    """Re-point an existing QAEngine at the passage. Returns number of queued questions."""
    reqs = [Requirement(f"P{i+1}", s, 2) for i, s in enumerate(split_passage(text))]
    eng.reqs = reqs; eng.cov = Coverage(reqs); eng.analyzer = AnswerAnalyzer(eng.fast, reqs)
    eng.policy = make_policy(eng.interjection_name, eng.fast, reqs); eng.rfp_title = "사용자 지문"
    n = 0
    try:
        d = await eng.fast.json(PSYS, f"[지문]\n{text[:4000]}", 500)
        for q in d.get("questions", []) or []:
            t = str(q.get("text", "")).strip()
            if len(t) < 6: continue
            try: pr = float(q.get("priority", .5))
            except Exception: pr = .5
            if eng.queue.add(Question(t, Action.DEEPEN, None, pr, "passage", "")): n += 1
    except Exception: pass
    if n == 0: eng.queue.add(Question("이 글의 핵심 내용을 본인의 말로 설명해 주시겠어요?", Action.DEEPEN, None, .5, "passage", "")); n = 1
    return n
