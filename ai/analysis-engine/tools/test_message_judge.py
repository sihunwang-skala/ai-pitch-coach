"""메시지 전달 판정: 낱말 겹침으로 거르지 않기 시험 (구현기록 104). LLM 없이 정해 둔 답으로 돈다.

무엇을: llm.judge_messages가 ① 낱말이 거의 안 겹치는 바꿔 말한 인용도 AI가 '말함'이면 전달로 보고(예전엔 빠뜨림)
        ② 전사문에 없는 인용은 여전히 막고 ③ AI가 '안 말함'이면 빠뜨림이며 ④ overlap 칸은 참고로 남는지
입력: 가짜 call_llm, 이 파일이 만든 가상 발표 문장(시험 세트의 "바꿔 말함" 사례 구조). 실제 자료 없음
판정: 아래 assert 모두 통과
실행: .venv/bin/python tools/test_message_judge.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm  # noqa: E402

SENTS = [{"start": 0.0, "end": 5.0, "text": "누리물류 재고 수요 예측 시스템 발표를 시작하겠습니다"},
         {"start": 6.0, "end": 12.0, "text": "저희는 팔린 기록에 날씨와 프로모션 일정까지 넣어서 상품마다 앞으로 두 주 동안 얼마나 팔릴지 계산합니다"},
         {"start": 13.0, "end": 18.0, "text": "감사합니다"}]
MSG = [{"id": "M1", "text": "판매·날씨·행사 데이터로 품목별 2주 수요를 예측한다"}]
PARA = "팔린 기록에 날씨와 프로모션 일정까지 넣어서 상품마다 앞으로 두 주 동안 얼마나 팔릴지 계산합니다"


def run(answer):
    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        return {"checks": [answer]}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        return llm.judge_messages(SENTS, MSG, "가상 발표", warn=[])["checks"][0]
    finally:
        llm.call_llm = orig


def main():
    assert llm.MIN_OVERLAP == 0.0, llm.MIN_OVERLAP
    c = run({"id": "M1", "pass": True, "quote": PARA, "reason": "바꿔 말함"})
    assert c["pass"] and c["overlap"] is not None and c["overlap"] < 0.3, c   # 1·4 예전 기준(30%)이면 빠뜨림이던 경우
    print(f"1·4 통과: 바꿔 말함 → 전달 (낱말 겹침 {c['overlap']:.0%}, 참고로 남음)")
    c = run({"id": "M1", "pass": True, "quote": "판매 날씨 행사 데이터로 2주 수요를 예측합니다", "reason": "지어냄"})
    assert not c["pass"] and c["rejected"] == "인용이 전사문에 없음", c        # 2
    print("2 통과: 전사문에 없는 인용은 막음")
    c = run({"id": "M1", "pass": False, "quote": "", "reason": "안 말함"})
    assert not c["pass"], c                                                     # 3
    print("3 통과: AI가 안 말함이면 빠뜨림")
    print("통과")


if __name__ == "__main__":
    main()
