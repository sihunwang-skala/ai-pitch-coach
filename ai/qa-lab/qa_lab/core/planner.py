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
이미 한 질문과 같은 질문은 하지 않는다. 직전 질문과 같은 문장 틀·같은 끝맺음(예: '~설명해 주시겠어요?')을 반복하지 말고, 방금 답변에서 새로 나온 구체적인 말(숫자·용어·주장)을 짚어 새 관점으로 묻는다. 'Action', '초점' 같은 라벨이나 설명 없이 질문 문장만 출력한다. 한국어(한글)로만 쓰고, 질문은 한 문장·70자 안팎으로 짧고 문법에 맞게 쓴다. 답변자가 한 말을 그대로 인용하거나 이어 붙이지 않는다(받아쓰기 오류가 섞여 있다). 지문의 개념어로 새로 쓴다. 일본어·중국어·한자를 절대 쓰지 말고 영어는 고유명사·약어만 쓴다. 문장은 '~무엇인가요?', '~설명해 주시겠어요?'처럼 존댓말로 끝낸다(반말·'설명해?' 금지).
새 영역(SWITCH)이면 직전 질문과 다른 주제를 처음부터 묻는다. 직전 답변 판정이 '맞음'이면 한 단계 더 깊은 질문, '부분 맞음'이면 빠진 부분을 묻는 질문을 한다."""

ANGLES = ["수치·근거", "한계·위험", "실제 적용 방법", "대안과 비교", "측정·검증 방법", "가정이 틀렸을 때"]

PASSAGE_GEN_SYS = GEN_SYS.replace("까다롭지만 공정한 RFP 평가위원", "까다롭지만 공정한 면접관") + "\n지문 면접이다: '발표', '발표자', '제안서', 'RFP'라는 단어는 쓰지 않는다. 지문 내용과 답변자가 방금 한 말에 대해서만 묻는다."

def gen_prompt(action: Action, last_q: str, answer: str, a: Assessment, evidence: str, asked: list[str], seed: str | None = None, verdict: str = "", ref: str = "") -> str:
    prev = "\n".join("- " + q for q in asked[-6:]) or "- (없음)"
    if action == Action.SWITCH and seed:               # new area: do NOT anchor on the previous topic
        return (f"Action: SWITCH\n새 영역(이 문장의 내용만으로 질문한다): {seed}\n질문 문장 한 개만 출력한다.\n")
    focus = "; ".join(a.contradictions or a.unsupported_claims or [a.summary])[:200]
    return (f"Action: {action.value}\n초점: {focus}\n근거: {evidence or '없음'}\n직전 질문: {last_q}\n답변 요지(받아쓰기 오류가 많을 수 있음, 문장을 베끼지 말 것): {answer[-160:]}\n"+(f"참고 지문(정확한 내용): {ref}\n" if ref else "")+f""
            + (f"직전 답변 판정: {verdict}\n" if verdict else "") + f"이번 질문의 관점: {ANGLES[len(asked) % len(ANGLES)]}\n이미 한 질문(이와 다른 관점으로):\n{prev}\n"
            + (f"다음 주제 힌트: {seed}\n" if seed else "") + "질문 문장 한 개만 출력한다.\n")

IJ_WHY = {"contradiction_rfp": "방금 말한 숫자가 지문과 다름", "contradiction_prior": "앞서 말한 내용과 모순됨", "repetition": "같은 설명을 반복함", "off_topic": "질문과 상관없는 말이 길게 이어짐", "overlong": "너무 길게 말함", "unsupported": "근거 없이 단정함"}

def interject_prompt(kind: str, partial: str, last_q: str, asked: list[str]) -> str:
    """Interjection: react to what the person is saying right now, in one short polite sentence."""
    prev = "\n".join("- " + q for q in asked[-4:]) or "- (없음)"
    return (f"끼어드는 이유: {IJ_WHY.get(kind, '확인이 필요함')}\n원래 질문: {last_q}\n답변자가 지금 하고 있는 말: {partial[-300:]}\n이미 한 질문(같은 질문 금지):\n{prev}\n"
            "규칙: 답변자의 말에서 한 가지를 구체적으로 짚어 짧게(40자 안팎) 되묻는 질문 한 문장만 쓴다. 반드시 '잠깐만요,'로 시작하고 '~무엇인가요?', '~어떻게 되나요?'처럼 존댓말 의문문으로 끝낸다.\n"
            "예시: 잠깐만요, 방금 재시도를 세 번까지 허용한다고 하셨는데 그 기준은 무엇인가요?\n")

def is_repeat(text: str, asked: list[str], th=0.6) -> bool: return any(similarity(text, q) >= th for q in asked)

import re as _re
REPEAT_RX = _re.compile(r"(다시|한 ?번 ?더).{0,8}(말씀|질문|들려|설명해 ?주)|못 ?들었|잘 ?안 ?들|무슨 ?질문")
def is_repeat_request(text: str) -> bool: return bool(REPEAT_RX.search(text)) and len(text) < 60
