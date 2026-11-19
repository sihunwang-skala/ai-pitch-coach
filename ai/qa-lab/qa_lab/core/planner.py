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
이미 한 질문과 같은 질문은 하지 않는다. 직전 질문과 같은 문장 틀·같은 끝맺음(예: '~설명해 주시겠어요?')을 반복하지 말고, 방금 답변에서 새로 나온 구체적인 말(숫자·용어·주장)을 짚어 새 관점으로 묻는다. 'Action', '초점' 같은 라벨이나 설명 없이 질문 문장만 출력한다. 한국어(한글)로만 쓴다. 일본어·중국어·한자를 절대 쓰지 말고 영어는 고유명사·약어만 쓴다. 문장은 '~무엇인가요?', '~설명해 주시겠어요?'처럼 존댓말로 끝낸다(반말·'설명해?' 금지).
새 영역(SWITCH)이면 직전 질문과 다른 주제를 처음부터 묻는다. 직전 답변 판정이 '맞음'이면 한 단계 더 깊은 질문, '부분 맞음'이면 빠진 부분을 묻는 질문을 한다."""

ANGLES = ["수치·근거", "한계·위험", "실제 적용 방법", "대안과 비교", "측정·검증 방법", "가정이 틀렸을 때"]

def gen_prompt(action: Action, last_q: str, answer: str, a: Assessment, evidence: str, asked: list[str], seed: str | None = None, verdict: str = "") -> str:
    prev = "\n".join("- " + q for q in asked[-6:]) or "- (없음)"
    if action == Action.SWITCH and seed:               # new area: do NOT anchor on the previous topic
        return (f"Action: SWITCH\n새 영역(이 문장의 내용만으로 질문한다): {seed}\n질문 문장 한 개만 출력한다.\n")
    focus = "; ".join(a.contradictions or a.unsupported_claims or [a.summary])[:200]
    return (f"Action: {action.value}\n초점: {focus}\n근거 RFP: {evidence or '없음'}\n직전 질문: {last_q}\n답변 발췌: {answer[-400:]}\n"
            + (f"직전 답변 판정: {verdict}\n" if verdict else "") + f"이번 질문의 관점: {ANGLES[len(asked) % len(ANGLES)]}\n이미 한 질문(이와 다른 관점으로):\n{prev}\n"
            + (f"다음 주제 힌트: {seed}\n" if seed else "") + "질문 문장 한 개만 출력한다.\n")

def is_repeat(text: str, asked: list[str], th=0.6) -> bool: return any(similarity(text, q) >= th for q in asked)

import re as _re
REPEAT_RX = _re.compile(r"(다시|한 ?번 ?더).{0,8}(말씀|질문|들려|설명해 ?주)|못 ?들었|잘 ?안 ?들|무슨 ?질문")
def is_repeat_request(text: str) -> bool: return bool(REPEAT_RX.search(text)) and len(text) < 60
