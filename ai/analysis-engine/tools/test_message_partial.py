"""메시지 '부분' 판정 칸 + 다음 회차 목표 연결 시험 (핵심메시지 S10 ①, 구현기록 157). 가짜 call_llm, 실제 LLM 안 부름.

무엇을
  1. 숫자만 빠지게 말함(3표 모두 "말함" + 인용 맞음, 메시지의 90%가 앞뒤 3문장에 없음) → pass False(예전 그대로), level "부분",
     missing_numbers ["90%"], 인용은 그 판단의 것, partial 1
  2. 숫자까지 말함 → level "전달", missing_numbers []
  3. AI가 "안 말함" → "미전달" / 인용이 전사문에 없음 → "미전달"(부분 아님)
  4. 표가 갈림: 1표 전달 + 1표 숫자만 빠짐 + 1표 안 말함 → 전달 과반 아님, (전달+부분) 2/3 과반 → "부분"
  5. goals.make: '부분' 메시지면 목표 문장에 빠진 숫자 + level·missing 칸 / 예전 리포트(level 없음)는 예전 문장 그대로
  6. goals.evaluate: 지난번 빠뜨림 → 이번 부분 = 나아짐, 지난번 부분 [90%] → 이번 부분 [90%] = 그대로,
     이번 전달 = 달성, 예전 목표(missing 없음) → 이번 부분 = 나아짐
판정: assert 모두 통과
실행: .venv/bin/python tools/test_message_partial.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import goals, llm  # noqa: E402

# 가상 한빛시 발표(데모 대본 꼴). 실제 자료 없음
SENTS = [{"start": 0.0, "end": 4.0, "text": "한빛시 통합 민원 상담 발표를 시작하겠습니다"},
         {"start": 5.0, "end": 9.0, "text": "기대에 못 미치는 항목은 확대하지 않습니다"},
         {"start": 10.0, "end": 14.0, "text": "정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다"},
         {"start": 15.0, "end": 18.0, "text": "감사합니다"}]
MSG = [{"id": "M5", "text": "정답률 90%에 못 미치는 항목은 확대하지 않는다"}]
PART_Q, FULL_Q = "기대에 못 미치는 항목은 확대하지 않습니다", "정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다"


def judge(answers, sents=SENTS):
    """answers: 표마다 줄 답(차례대로). 숫자가 들어간 문장을 앞뒤 3문장 밖으로 빼려고 sents를 바꿔 넘길 수 있다."""
    it = iter(answers)

    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        return {"checks": [next(it)]}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        return llm.judge_messages(sents, MSG, "가상 발표", warn=[], votes=3)
    finally:
        llm.call_llm = orig


# 숫자 문장이 인용 앞뒤 3문장 안에 있으면 _missing_numbers가 찾아 버리므로, 숫자 없는 판 전사문을 따로 둔다
NO_NUM = SENTS[:2] + [SENTS[3]]
said = lambda q: {"id": "M5", "pass": True, "quote": q, "reason": "말함"}  # noqa: E731
no = {"id": "M5", "pass": False, "quote": "", "reason": "안 말함"}


def t1_partial():
    r = judge([said(PART_Q)] * 3, NO_NUM)
    c = r["checks"][0]
    assert c["pass"] is False and c["level"] == "부분" and c["missing_numbers"] == ["90%"], c
    assert c["quote"] == PART_Q and "일부만 전달" in c["rejected"] and r["partial"] == 1, (c, r)
    print("1 통과: 숫자만 빠짐 → pass False, level 부분, 빠진 숫자 90%")
    return r


def t2_full():
    c = judge([said(FULL_Q)] * 3)["checks"][0]
    assert c["pass"] and c["level"] == "전달" and c["missing_numbers"] == [], c
    print("2 통과: 숫자까지 말함 → 전달")


def t3_missing():
    c = judge([no] * 3)["checks"][0]
    assert c["level"] == "미전달" and c["missing_numbers"] == [], c
    c = judge([said("이 문장은 전사문에 없습니다 아무 데도")] * 6)["checks"][0]  # 절반 넘게 인용 없음 → 한 번 더 물음(3표 더)
    assert c["level"] == "미전달" and c["rejected"] == "인용이 전사문에 없음", c
    print("3 통과: 안 말함·인용 없음 → 미전달")


def t4_split():
    # 숫자를 말한 문장을 PART_Q 인용의 앞뒤 3문장 밖(4문장 뒤)에 두려고 사이를 채운다
    # 그 문장은 메시지의 90% 주변 낱말(정답률·미치는·항목…)을 공유하지 않게 쓴다: 공유하면 창 밖이라도 발표 전체 길로
    # "말함"이 되어(구현기록 197) 2표째도 전달이 된다. 이 시험은 '숫자만 빠진 표'가 섞인 다수결을 보려는 것
    full = {"start": 40.0, "end": 44.0, "text": "다시 말씀드리면 기준선은 구십 퍼센트로 잡았습니다"}
    sents = NO_NUM + [{"start": 20.0 + i, "end": 20.5 + i, "text": f"다른 이야기 {i}번입니다 이어서"} for i in range(4)] + [full]
    r = judge([said(sents[-1]["text"]), said(PART_Q), no], sents)
    c = r["checks"][0]
    assert c["pass"] is False and c["votes"] == [True, False, False] and c["level"] == "부분", c
    assert c["missing_numbers"] == ["90%"], c
    print("4 통과: 1표 전달·1표 부분·1표 안 말함 → 부분")


def _report(checks):
    return {"messages": {"checks": checks}, "time": {}, "items": {}, "duration": 600}


def t5_make(r):
    g = goals.make(_report(r["checks"]))
    assert g[0]["level"] == "부분" and g[0]["missing"] == ["90%"] and "숫자(90%)까지 말하기" in g[0]["text"], g
    old = [{k: v for k, v in r["checks"][0].items() if k not in ("level", "missing_numbers")}]
    g2 = goals.make(_report(old))
    assert g2[0]["text"] == f"메시지 M5 전달하기: {MSG[0]['text']}" and "level" not in g2[0], g2
    print("5 통과: 부분 → 목표에 빠진 숫자, 예전 리포트 → 예전 문장")
    return g[0], g2[0]


def t6_evaluate(goal_part, goal_old):
    part_now = {"id": "M5", "text": MSG[0]["text"], "pass": False, "quote": PART_Q, "level": "부분", "missing_numbers": ["90%"]}
    full_now = {"id": "M5", "text": MSG[0]["text"], "pass": True, "quote": FULL_Q, "level": "전달", "missing_numbers": []}
    miss_now = {"id": "M5", "text": MSG[0]["text"], "pass": False, "quote": "", "level": "미전달", "missing_numbers": []}
    missed_goal = {"id": "msg-M5", "kind": "message", "mid": "M5", "text": "메시지 M5 전달하기"}
    ev = lambda g, c: goals.evaluate([g], _report([c]))[0]  # noqa: E731
    assert ev(missed_goal, part_now)["status"] == "나아짐" and "90%" in ev(missed_goal, part_now)["now"]
    assert ev(goal_part, part_now)["status"] == "그대로"
    assert ev(goal_part, full_now)["status"] == "달성"
    assert ev(goal_part, miss_now)["status"] == "그대로" and ev(goal_part, miss_now)["now"] == "이번에도 빠뜨림"
    assert ev(goal_old, part_now)["status"] == "나아짐"
    two = {**goal_part, "missing": ["90%", "3분"]}
    assert ev(two, part_now)["status"] == "나아짐", "빠진 숫자가 2개 → 1개면 나아짐"
    print("6 통과: 빠뜨림 → 부분 나아짐, 부분 → 같은 부분 그대로, 부분 → 전달 달성")


if __name__ == "__main__":
    r = t1_partial()
    t2_full()
    t3_missing()
    t4_split()
    gp, go = t5_make(r)
    t6_evaluate(gp, go)
    print("모두 통과 (6개)")
