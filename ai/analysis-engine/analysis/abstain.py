"""T2 모르면 말하지 않는 판정 — 판정마다 확신 등급(confidence)을 매기고, 기준 밑이면 "판정 보류"로 표시한다.

왜 (계획 문서 2-0c T2, 담당표 E2, 결정기록 47·48):
    엔진의 가장 해로운 오류는 "말 안 한 것을 했다고"(잘못 전달)와 "말한 것을 안 했다고" 단정하는 것이다.
    LLM 다수결·인용 확인·숫자 확인을 통과했어도 근거가 약한 판정이 있다(표가 갈림, 숫자를 먼 곳에서 찾음,
    코드가 LLM 답을 뒤집음, 형식이 틀려 다시 물음). 그런 칸은 단정하지 않고 "판정 보류"로 내리면,
    화면에 남는 판정의 정확도가 올라간다 — 선택적 판정(selective prediction). 얼마를 보류하고 정확도가 얼마나
    오르는지는 위험-범위 곡선(tools/abstain_curve.py)으로 잰다.

방법:
    판정을 만든 신호만 쓴다(새 LLM 호출 없음, 비용 0). 신호마다 약점 점수를 더해 score(0~1, 높을수록 확신)를 낸다.
    level: 상(약점 없음) · 중(약점이 작음) · 하(표가 갈렸거나 약점이 큼). reasons = 사람이 읽는 약점 목록.

스위치:
    confidence 칸은 늘 붙는다(칸 더하기만 — 기존 pass·level·점수는 그대로).
    ABSTAIN=1 일 때만 level 하 칸에 abstain=True를 붙이고, judge_messages 결과에 abstained(보류 수)를 단다.
    기본 꺼짐: 곡선으로 "보류해도 빠뜨림이 늘지 않고 정확도가 오른다"를 확인한 뒤 켠다(계획 0-1 규칙 6).

기준값 근거:
    처음 값은 판단으로 정한 순서다(측정 전) — 표 갈림 > LLM·코드 불일치 > 숫자를 발표 전체에서 찾음 = 다시 물음
    > 낱말 겹침 낮음 = 부분 판정. 하 기준(score < 0.6)은 "표 갈림" 하나만으로 하가 되도록 둔 값.
    미사용 세트(디지털새싹 전사 3개 × 메시지 5개, 정답 15칸)의 위험-범위 곡선을 본 뒤 바꾸면 이 주석과 구현기록을 같이 고친다.
"""
import os

ABSTAIN = os.environ.get("ABSTAIN", "").strip() in ("1", "true", "on")

# 약점 점수 (1에서 뺌). 위 "기준값 근거" 참고
W_SPLIT = 0.45       # 다수결 표가 갈림 (예: 2/3)
W_LLM_CODE = 0.25    # LLM은 "전달"이라 했는데 코드가 인용·숫자로 뒤집은 표가 섞임
W_FAR_NUMBER = 0.15  # 메시지 숫자를 인용 주변이 아니라 발표 전체에서 찾음(같은 숫자가 다른 뜻일 수 있음)
W_RETRIED = 0.15     # 형식을 어겨 다시 물은 답
W_LOW_OVERLAP = 0.10  # 인용과 메시지 낱말 겹침이 LOW_OVERLAP 미만
W_PARTIAL = 0.10     # '부분' 판정 — 숫자 빠짐 판단은 받아 적기 오류(숫자 오인식)에 약함
LOW_OVERLAP = 0.15
CUT_HIGH, CUT_LOW = 0.85, 0.6  # score ≥ 0.85 상, ≥ 0.6 중, 그 밑 하


W_MISSING = 0.25     # 표 일부가 이 메시지에 답하지 않음(ID 빠뜨림) — 과반이 빠지면 바로 하 (지원 님 #228 리뷰, 구현기록 203)


def message_confidence(check, llm_yes, retried=False, answered=None):
    """메시지 판정 한 칸의 확신.

    입력: check = judge_messages의 칸(votes·level·overlap·numbers_found·pass 사용),
          llm_yes = LLM이 "전달"이라고 답한 표 수(코드 확인 전), retried = 다시 물은 답인가,
          answered = 이 메시지 ID를 실제로 돌려준 표 수(None이면 모두 답한 것으로 봄). 답을 빠뜨린 표는 votes에서 False로 채워져
          "3표 모두 미전달 = 상"처럼 보이므로 따로 깎는다
    출력: {"level": 상/중/하, "score": 0~1, "reasons": [..]}
    """
    votes = check.get("votes") or []
    n = len(votes)
    score, reasons = 1.0, []
    if not n:
        return {"level": "하", "score": 0.0, "reasons": ["LLM 응답 없음"]}
    yes = sum(1 for v in votes if v)
    got = n if answered is None else answered
    if got < n:
        score -= W_MISSING
        reasons.append(f"{n}번 중 {got}번만 이 메시지에 답함")
        if got * 2 <= n:
            score = min(score, CUT_LOW - 0.01)  # 과반이 답하지 않았으면 근거가 실제 표 하나뿐 → 하
    if 0 < yes < n:
        score -= W_SPLIT
        reasons.append(f"다수결 표가 갈림 ({yes}/{n})")
    # LLM이 전달이라 했는데 코드가 뒤집은 표: 미전달·부분 판정에서만 의미가 있다(전달 판정은 통과한 표가 과반)
    flipped = llm_yes - yes
    if flipped > 0 and check.get("level") != "전달":
        score -= W_LLM_CODE
        reasons.append(f"LLM은 전달이라 했으나 코드 확인에서 뒤집힘 ({flipped}표)")
    found = check.get("numbers_found") or {}
    far = [k for k, v in found.items() if isinstance(v, dict) and v.get("how") == "발표 전체"]
    if far and check.get("level") == "전달":
        score -= W_FAR_NUMBER
        reasons.append(f"숫자 {', '.join(far)}를 인용 주변이 아닌 발표 전체에서 찾음")
    if retried:
        score -= W_RETRIED
        reasons.append("형식 오류로 다시 물은 답")
    ov = check.get("overlap")
    if check.get("level") == "전달" and isinstance(ov, (int, float)) and ov < LOW_OVERLAP:
        score -= W_LOW_OVERLAP
        reasons.append(f"인용과 메시지 낱말 겹침이 낮음 ({ov:.0%})")
    if check.get("level") == "부분":
        score -= W_PARTIAL
        reasons.append("숫자 빠짐 판정 — 받아 적기 숫자 오류에 약함")
    score = round(max(0.0, score), 2)
    level = "상" if score >= CUT_HIGH else "중" if score >= CUT_LOW else "하"
    return {"level": level, "score": score, "reasons": reasons}


def apply_messages(result, llm_yes_by_id, retried=False, answered=None):
    """judge_messages 결과에 칸마다 confidence를 붙이고, ABSTAIN이 켜져 있으면 하 칸을 보류로 표시한다.

    기존 칸(pass·level·delivered·partial)은 바꾸지 않는다 — 점수·리포트가 그대로라 끈 상태와 결과가 같다.
    """
    if not result:
        return result
    held = 0
    for c in result.get("checks", []):
        c["confidence"] = message_confidence(c, llm_yes_by_id.get(c["id"], 0), retried,
                                             None if answered is None else answered.get(c["id"], 0))
        if ABSTAIN and c["confidence"]["level"] == "하":
            c["abstain"] = True
            held += 1
    if ABSTAIN:
        result["abstained"] = held
    return result
