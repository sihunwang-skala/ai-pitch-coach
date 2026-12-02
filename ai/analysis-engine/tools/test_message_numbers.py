"""메시지 숫자 확인(llm._missing_numbers) 시험 — 창 안 + 발표 전체(공유 낱말) 두 길 (구현기록 197). LLM 안 부름.

왜: 12/2 재시험(디지털새싹 확장 15칸)에서 "최소 목표 4,200명"은 발표 앞부분, "6,000명·143%"는 뒷부분에 흩어져 있어
    AI가 "전달"이라 답하고 인용도 맞는데 코드가 인용 앞뒤 3문장만 보고 '부분'으로 깎았다(세 모델 4~6칸).
    고친 규칙: 창 밖이라도 같은 값·같은 단위 + 메시지에서 그 숫자 주변 낱말을 하나 이상 공유하는 발표 문장이 있으면 "말함".
무엇을 (모두 가상 문장. 실제 자료 없음)
  1. 흩어진 숫자 인정: 인용은 6,000명 문장, 4,200명은 10문장 앞 "최소 목표인 사천이백 명보다"(한글 숫자) → 빠진 숫자 없음,
     찾은 길 4,200명 = 발표 전체(공유 낱말 최소), 6,000명 = 창 안
  2. 다른 맥락의 같은 숫자는 인정 안 함: 메시지 "사각지대 참여자 비율 20%" ↔ 창 밖 "참여·협업 20%로 평가"(공유 낱말 없음.
     앞 2글자 '참여'는 같지만 낱말 전체 비교라 겹침 아님) → 20% 빠짐
  3. 단위가 다르면 인정 안 함: 메시지 "8시간 기본연수" ↔ 창 밖 "기본연수 8일" → 8시간 빠짐
  4. 고쳐 말한 최종 값: 창 밖 "총 5,000명, 아 죄송합니다 6,000명을 교육합니다" → 메시지 6,000명은 인정, 5,000명은 인정 안 함(철회한 값)
  5. 기존 창 안 동작 그대로: 숫자가 인용 앞뒤 3문장 안이면 공유 낱말이 없어도 인정(찾은 길 = 창 안), 4문장 밖·공유 낱말 없음이면 빠짐
  6. judge_messages: 흩어진 숫자 메시지가 '전달', numbers_found 칸에 찾은 길이 남음 / 다른 맥락 숫자 메시지는 '부분'(잘못 전달 아님)
판정: assert 모두 통과
실행: .venv/bin/python tools/test_message_numbers.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm  # noqa: E402

FILL = "이어서 다음 내용을 말씀드리겠습니다"


def talk(*texts):
    """문장 목록 → 전사문 [{start, end, text}] (문장마다 10초)."""
    return [{"start": i * 10.0, "end": i * 10.0 + 8, "text": t} for i, t in enumerate(texts)]


def t_of(sents, text):
    return next(s["start"] for s in sents if s["text"] == text)


# 가상 교육 사업 발표: 앞부분에 최소 목표, 뒷부분에 6,000명·143%, 그 사이에 채움 문장 10개
S_EARLY = "네 번째는 최소 목표인 사천이백 명보다 훨씬 많은 인원을 교육하는 것입니다"
S_6000 = "총 5,000명, 아 죄송합니다 6,000명을 교육합니다"
S_143 = "최소 목표 대비 약 143% 수준입니다"
S_SCORE = "성과는 역량진단 30%, 산출물 40%, 참여·협업 20%, 만족도 10%로 평가합니다"
S_DAYS = "모든 신규 강사는 기본연수 8일을 받습니다"
SENTS = talk("발표를 시작하겠습니다", S_EARLY, *[FILL] * 10, S_6000, FILL, S_143, *[FILL] * 5, S_SCORE, *[FILL] * 5, S_DAYS)


def t1_scattered():
    msg = "최소 목표 4,200명 대비 143%인 6,000명을 교육한다"
    found = {}
    miss = llm._missing_numbers(msg, S_6000, SENTS, t_of(SENTS, S_6000), found=found)
    assert miss == [], miss
    assert found["4,200명"]["how"] == "발표 전체" and "최소" in found["4,200명"]["shared"], found
    assert found["4,200명"]["t"] == t_of(SENTS, S_EARLY), found
    assert found["6,000명"]["how"] == "창 안" and found["143%"]["how"] == "창 안", found
    print("1 통과: 흩어진 숫자(한글 숫자 사천이백 명) — 공유 낱말 '최소'로 발표 전체에서 인정")


def t2_other_context():
    msg = "사각지대 참여자 비율 20% 이상을 형평성 지표로 관리한다"
    found = {}
    miss = llm._missing_numbers(msg, S_EARLY, SENTS, t_of(SENTS, S_EARLY), found=found)
    assert miss == ["20%"] and "20%" not in found, (miss, found)
    print("2 통과: 다른 맥락의 같은 숫자(참여·협업 20%)는 인정 안 함")


def t3_unit():
    msg = "신규 강사를 뽑아 8시간 기본연수 뒤 현장에 배치한다"
    miss = llm._missing_numbers(msg, S_EARLY, SENTS, t_of(SENTS, S_EARLY))
    assert miss == ["8시간"], miss
    # 같은 문장이 8시간이었다면 인정(공유 낱말 신규·강사·기본연수) — 단위만 다른 것이 원인임을 확인
    s2 = SENTS[:-1] + [{**SENTS[-1], "text": "모든 신규 강사는 8시간 기본연수를 받습니다"}]
    found = {}
    assert llm._missing_numbers(msg, S_EARLY, s2, t_of(s2, S_EARLY), found=found) == [], found
    assert found["8시간"]["how"] == "발표 전체" and "기본연수" in found["8시간"]["shared"], found
    print("3 통과: 단위가 다르면(8일 ↔ 8시간) 인정 안 함, 같은 단위면 인정")


def t4_correction():
    final = "6,000명을 교육한다는 목표를 세웠다"
    withdrawn = "5,000명을 교육한다는 목표를 세웠다"
    q = "발표를 시작하겠습니다"
    found = {}
    assert llm._missing_numbers(final, q, SENTS, 0.0, found=found) == [], found
    assert found["6,000명"]["how"] == "발표 전체" and "교육" in found["6,000명"]["shared"], found
    assert llm._missing_numbers(withdrawn, q, SENTS, 0.0) == ["5,000명"]
    # 숫자 대조와 같은 기존 고쳐 말함 꼴("200통, 아니 300통")도 앞 값은 철회
    s2 = talk(q, *[FILL] * 6, "하루 상담 200통, 아니 300통을 줄입니다")
    assert llm._missing_numbers("하루 상담 300통을 줄인다", q, s2, 0.0) == []
    assert llm._missing_numbers("하루 상담 200통을 줄인다", q, s2, 0.0) == ["200통"]
    print("4 통과: 고쳐 말함은 최종 값만(6,000명 O, 5,000명 X / 300통 O, 200통 X)")


def t5_window_unchanged():
    msg = "대기 시간을 7분에서 3분으로 줄인다"
    near = talk("발표를 시작하겠습니다", "민원인 불만이 많았습니다", "지금은 칠 분이 걸리는데 삼 분 안으로", FILL, FILL, "끝입니다")
    found = {}
    # 인용(0초 문장)에서 2문장 뒤 — 공유 낱말이 없어도 창 안이면 예전처럼 인정
    assert llm._missing_numbers(msg, "발표를 시작하겠습니다", near, 0.0, found=found) == [], found
    assert found == {"7분": {"how": "창 안"}, "3분": {"how": "창 안"}}, found
    far = talk("발표를 시작하겠습니다", FILL, FILL, FILL, FILL, "지금은 칠 분이 걸리는데 삼 분 안으로")
    assert llm._missing_numbers(msg, "발표를 시작하겠습니다", far, 0.0) == ["7분", "3분"]
    # 예전 규칙 그대로: 값 1·100%·곳·개는 보지 않는다
    assert llm._missing_numbers("세 곳에서 모든 통화를 100% 1개 창구로", "x", far, 0.0) == []
    print("5 통과: 창 안(앞뒤 3문장)은 공유 낱말 없이 인정, 창 밖 + 공유 낱말 없음은 빠짐, 값 1·100%·곳·개 무시")


def t6_judge():
    msgs = [{"id": "M1", "text": "최소 목표 4,200명 대비 143%인 6,000명을 교육한다"},
            {"id": "M2", "text": "사각지대 참여자 비율 20% 이상을 형평성 지표로 관리한다"}]
    answers = {"M1": {"id": "M1", "pass": True, "quote": S_6000, "reason": "말함"},
               "M2": {"id": "M2", "pass": True, "quote": S_EARLY, "reason": "말함"}}  # AI가 잘못 "전달"이라 함

    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        return {"checks": list(answers.values())}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        r = llm.judge_messages(SENTS, msgs, "가상 발표", warn=[], votes=3)
    finally:
        llm.call_llm = orig
    c1, c2 = r["checks"]
    assert c1["level"] == "전달" and c1["pass"] and c1["numbers_found"]["4,200명"]["how"] == "발표 전체", c1
    # M2: AI는 "전달"이라 했지만 발표의 20%는 성과 배점(참여·협업 20%)뿐 — 공유 낱말이 없어 '부분'(잘못 전달 아님)
    assert c2["level"] == "부분" and not c2["pass"] and c2["missing_numbers"] == ["20%"], c2
    assert r["delivered"] == 1 and r["partial"] == 1, r
    print("6 통과: judge_messages — 흩어진 숫자 메시지 전달(numbers_found에 찾은 길), 다른 맥락 숫자 메시지는 부분")


if __name__ == "__main__":
    t1_scattered()
    t2_other_context()
    t3_unit()
    t4_correction()
    t5_window_unchanged()
    t6_judge()
    print("모두 통과 (6개)")
