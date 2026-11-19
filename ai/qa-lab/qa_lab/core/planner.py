"""Question planner: choose the next Action and question. Memory of verified/covered content prevents repeats."""
from __future__ import annotations
from ..contracts import Action, Assessment, Question
from .question_queue import QuestionQueue, similarity

def decide_action(a: Assessment, asked_followups: int, queue_has: bool, max_followups=2, elapsed_ratio=0.0) -> Action:
    if elapsed_ratio >= 1.0: return Action.END
    if a.contradictions: return Action.CHALLENGE
    if a.off_topic > 0.6: return Action.CLARIFY
    if a.unsupported_claims and asked_followups < max_followups: return Action.VERIFY
    if a.sufficiency < 0.5 and asked_followups < max_followups: return Action.CLARIFY
    if a.sufficiency < 0.8 and asked_followups < max_followups: return Action.DEEPEN
    return Action.SWITCH if queue_has else Action.END

GEN_SYS = """당신은 까다롭지만 공정한 RFP 평가위원이다. 한국어로 질문 한 개만, 한두 문장으로, 구어체 존댓말로 말한다.
Action 의미: DEEPEN=더 깊이 / CHALLENGE=모순·충돌 지적 / CLARIFY=불명확한 부분 되묻기 / VERIFY=근거·수치 요구 / SWITCH=다음 주제.
이미 한 질문과 같은 질문은 하지 않는다. 직전 질문과 같은 문장 틀·같은 끝맺음(예: '~설명해 주시겠어요?')을 반복하지 말고, 방금 답변에서 새로 나온 구체적인 말(숫자·용어·주장)을 짚어 새 관점으로 묻는다. 'Action', '초점' 같은 라벨이나 설명 없이 질문 문장만 출력한다. 한국어로만 쓰고 영어 단어(API 같은 약어 제외)를 섞지 않는다."""

ANGLES = ["수치·근거", "한계·위험", "실제 적용 방법", "대안과 비교", "측정·검증 방법", "가정이 틀렸을 때"]

def gen_prompt(action: Action, last_q: str, answer: str, a: Assessment, evidence: str, asked: list[str], seed: str | None = None) -> str:
    focus = "; ".join(a.contradictions or a.unsupported_claims or [a.summary])[:200]
    return (f"Action: {action.value}\n초점: {focus}\n근거 RFP: {evidence or '없음'}\n직전 질문: {last_q}\n답변 발췌: {answer[-400:]}\n"
            f"이번 질문의 관점: {ANGLES[len(asked) % len(ANGLES)]}\n" + f"이미 한 질문(이와 다른 관점으로): {' | '.join(asked[-6:]) or '없음'}\n" + (f"다음 주제 후보 질문: {seed}\n" if seed else ""))

def is_repeat(text: str, asked: list[str], th=0.6) -> bool: return any(similarity(text, q) >= th for q in asked)

import re as _re
REPEAT_RX = _re.compile(r"(다시|한 ?번 ?더).{0,8}(말씀|질문|들려|설명해 ?주)|못 ?들었|잘 ?안 ?들|무슨 ?질문")
def is_repeat_request(text: str) -> bool: return bool(REPEAT_RX.search(text)) and len(text) < 60
