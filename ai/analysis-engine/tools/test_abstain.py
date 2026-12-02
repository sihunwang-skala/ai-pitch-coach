"""[E2] T2 모르면 말하지 않는 판정 — 메시지 판정 확신 등급(confidence)·보류(abstain) 시험. 가짜 call_llm, 실제 LLM 안 부름.

무엇을
  1. 3표 모두 전달 + 숫자를 인용 주변에서 찾음 → confidence 상, reasons 없음, abstain 칸 없음(스위치 꺼짐)
  2. 표가 갈림(전달 2 · 안 말함 1) → 전달이지만 confidence 하, reasons에 "표가 갈림"
  3. LLM 3표 모두 "말함"인데 인용이 전사문에 없어 코드가 뒤집음 → 미전달, confidence에 "코드 확인에서 뒤집힘"+"다시 물은 답", 중(0.6)
  4. 모두 "안 말함" → 미전달 상(확실히 안 말함)
  5. ABSTAIN 켬 → 하 칸에만 abstain True, 결과에 abstained 수 / 끈 상태와 pass·level·delivered가 같음(점수 안 바뀜)
  6. 다시 물은 답(형식 오류로 retry) → "다시 물은 답" 이유
판정: assert 모두 통과
실행: .venv/bin/python tools/test_abstain.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import abstain, llm  # noqa: E402

# 가상 한빛시 발표(데모 대본 꼴). 실제 자료 없음
SENTS = [{"start": 0.0, "end": 4.0, "text": "한빛시 통합 민원 상담 발표를 시작하겠습니다"},
         {"start": 5.0, "end": 9.0, "text": "정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다"},
         {"start": 10.0, "end": 14.0, "text": "감사합니다"}]
MSG = [{"id": "M1", "text": "정답률 90%에 못 미치는 항목은 확대하지 않는다"}]
Q = "정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다"
said = {"id": "M1", "pass": True, "quote": Q, "reason": "말함"}
fake_q = {"id": "M1", "pass": True, "quote": "전사문에 없는 지어낸 문장입니다 정말로", "reason": "말함"}
no = {"id": "M1", "pass": False, "quote": "", "reason": "안 말함"}


def judge(answers):
    it = iter(answers)

    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        return {"checks": [next(it)]}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        return llm.judge_messages(SENTS, MSG, "가상 발표", warn=[], votes=3)
    finally:
        llm.call_llm = orig


def main():
    abstain.ABSTAIN = False
    r = judge([said, said, said])
    c = r["checks"][0]
    assert c["level"] == "전달" and c["confidence"]["level"] == "상" and not c["confidence"]["reasons"], c["confidence"]
    assert "abstain" not in c and "abstained" not in r

    c = judge([said, said, no])["checks"][0]
    assert c["level"] == "전달" and c["confidence"]["level"] == "하", c["confidence"]
    assert any("표가 갈림" in x for x in c["confidence"]["reasons"])

    # 3표 모두 지어낸 인용 → 형식 오류로 한 번 더 묻는다(절반 이상 "인용이 전사문에 없음"). 다시 물어도 같으면 미전달
    c = judge([fake_q] * 6)["checks"][0]
    assert c["level"] == "미전달", c
    rs = c["confidence"]["reasons"]
    assert any("뒤집힘" in x for x in rs) and any("다시 물은" in x for x in rs) and c["confidence"]["level"] == "중", rs

    c = judge([no, no, no])["checks"][0]
    assert c["level"] == "미전달" and c["confidence"]["level"] == "상", c["confidence"]

    off = judge([said, said, no])
    abstain.ABSTAIN = True
    try:
        on = judge([said, said, no])
        on_sure = judge([said, said, said])
    finally:
        abstain.ABSTAIN = False
    assert on["checks"][0].get("abstain") is True and on["abstained"] == 1
    assert "abstain" not in on_sure["checks"][0] and on_sure["abstained"] == 0
    keep = lambda x: [(k["pass"], k["level"]) for k in x["checks"]] + [x["delivered"], x["partial"]]  # noqa: E731
    assert keep(on) == keep(off), "보류를 켜도 판정·점수 칸은 그대로여야 함"
    # 7. 지원 님 #228 리뷰: 3번 중 1번만 이 메시지에 "미전달"로 답하고 2번은 ID를 빠뜨림 → 만장일치 상이 아니라 하
    other = {"id": "M9", "pass": False, "quote": "", "reason": "다른 메시지"}
    c = judge([no, other, other])["checks"][0]
    assert c["level"] == "미전달" and c["confidence"]["level"] == "하", c["confidence"]
    assert any("1번만" in x for x in c["confidence"]["reasons"])
    print("T2 확신 등급·보류 시험 통과 7/7")


if __name__ == "__main__":
    main()
