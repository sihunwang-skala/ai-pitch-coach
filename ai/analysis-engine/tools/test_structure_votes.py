"""구성 체크 다수결·인사 거르기 시험 (구현기록 99). LLM 없이 정해 둔 답으로 돈다.

무엇을: llm.judge_structure가 ① 인사·맺음말뿐인 인용을 거르고 ② 표가 갈린 체크만 2표 더 물어 5표로 정하고
        ③ 안 갈리면 더 묻지 않고 ④ 모델이 체크를 빠뜨린 판단은 불통과 1표로 세고 ⑤ 판단마다 다른 시드를 쓰는지
입력: 가짜 call_llm — 시드(판단 번호)마다 정해 둔 답을 돌려줌. 전사문은 이 파일이 만든 5문장(가상 발표). 실제 자료 없음
판정: 아래 assert 모두 통과
  1. S5 인용이 "Thank you for listening." 3표 → 불통과, rejected "인사·맺음말만 있음" 또는 "다수결 0/3", 더 묻지 않음(0:3은 안 갈림)
  2. R1 2:1(예·예·아니오) → 갈린 R1만 넣어 2번 더 물음, 더 물은 2표가 아니오면 5표 중 2 → 불통과
  3. S2 3:0 → 더 묻지 않음, 통과
  4. 한 판단이 S2를 빠뜨리면 그 판단은 불통과 1표 → 2:1로 갈려 S2만 2번 더
  5. 시드: 처음 3번 7·8·9, 더 물은 2번 10·11
  6. quote_must: R1 인용에 요청 표현이 없으면("제가 상주하고 공유합니다") 거절, 있으면 통과
  7. requires: R1이 불통과면 R2는 AI가 통과라 해도 불통과("R1 불통과라 판단하지 않음")
  8. 그때 R2 표가 갈렸어도(통과 2:1이든 불통과 1:2든) unstable은 false, 이유는 "R1 불통과라 판단하지 않음"(판단 자체를 안 함)
  9. 인사 거르기의 "감사"는 인사 꼴만 — "감사 결과 반영"(audit)은 안 거름
실행: .venv/bin/python tools/test_structure_votes.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm, pipeline  # noqa: E402

SENTS = [{"start": 0, "end": 5, "text": "오늘은 AI 민원 안내 서비스의 도입을 제안드립니다"},
         {"start": 5, "end": 20, "text": "현재 민원 응답에 평균 3일이 걸립니다"},
         {"start": 20, "end": 40, "text": "시범 운영에서 정답률 95%를 확인했습니다"},
         {"start": 40, "end": 55, "text": "다음 달까지 예산 2억 원 승인을 요청드립니다"},
         {"start": 55, "end": 60, "text": "Thank you for listening."}]
CHECKS = [{"id": "S2", "label": "앞부분 주제", "rule": "r", "where": "start", "method": "llm"},
          {"id": "S5", "label": "마무리 반복", "rule": "r", "where": "end", "method": "llm"},
          {"id": "R1", "label": "요청", "rule": "r", "where": "any", "method": "llm"}]

YES_S2 = {"id": "S2", "pass": True, "quote": "AI 민원 안내 서비스의 도입을 제안드립니다", "reason": "주제"}
THANKS = {"id": "S5", "pass": True, "quote": "Thank you for listening.", "reason": "마무리"}
YES_R1 = {"id": "R1", "pass": True, "quote": "예산 2억 원 승인을 요청드립니다", "reason": "요청"}
NO = lambda cid: {"id": cid, "pass": False, "quote": "", "reason": "없음"}  # noqa: E731


def run(script):
    """script: {시드: 체크 답 목록}. 부른 (시드, 프롬프트에 든 체크 id) 기록을 함께 돌려준다."""
    calls = []

    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        ids = [c["id"] for c in CHECKS if f"\n{c['id']}. " in user]
        calls.append((seed, ids))
        return {"checks": [x for x in script[seed] if x["id"] in ids]}

    orig = llm.call_llm
    llm.call_llm = fake
    try:
        out = llm.judge_structure(SENTS, CHECKS, 60, "가상 발표", warn=[])
    finally:
        llm.call_llm = orig
    return {c["id"]: c for c in out["checks"]}, calls


def main():
    assert llm.SEED == 7 and llm.EXTRA_VOTES == 2, (llm.SEED, llm.EXTRA_VOTES)
    script = {7: [YES_S2, THANKS, YES_R1], 8: [YES_S2, THANKS, YES_R1], 9: [YES_S2, THANKS, NO("R1")],
              10: [NO("R1")], 11: [NO("R1")]}
    res, calls = run(script)
    # 5. 시드와 더 묻기 대상
    assert [c[0] for c in calls] == [7, 8, 9, 10, 11], calls
    assert calls[3][1] == ["R1"] and calls[4][1] == ["R1"], calls          # 2. 갈린 R1만 더 물음
    # 1. 인사만 있는 인용은 거름(모델은 3번 다 예라고 했지만 코드가 거절 → 0:3이라 안 갈림, 더 안 물음)
    assert res["S5"]["pass"] is False and res["S5"]["votes"] == [False] * 3, res["S5"]
    assert res["S5"]["rejected"] == "인사·맺음말만 있음", res["S5"]
    # 2. R1: 예·예·아니오 + 아니오·아니오 → 2/5 불통과
    assert res["R1"]["votes"] == [True, True, False, False, False] and res["R1"]["pass"] is False, res["R1"]
    assert res["R1"]["unstable"] is True and res["R1"]["rejected"] == "다수결 2/5", res["R1"]
    assert res["S2"]["pass"] and res["S2"]["votes"] == [True] * 3, res["S2"]
    print("1·2·5 통과:", {k: v["votes"] for k, v in res.items()})

    # 4. 모델이 9번 판단에서 S2를 빠뜨림 → 그 판단은 불통과 1표(2:1로 갈림) → S2만 2번 더, 둘 다 예면 4/5 통과
    script = {7: [YES_S2, NO("S5"), YES_R1], 8: [YES_S2, NO("S5"), YES_R1], 9: [NO("S5"), YES_R1],
              10: [YES_S2], 11: [YES_S2]}
    res, calls = run(script)
    assert calls[3][1] == ["S2"], calls
    assert res["S2"]["votes"] == [True, True, False, True, True] and res["S2"]["pass"], res["S2"]
    print("4 통과: 빠뜨린 판단 = 불통과 1표")

    # 3. 안 갈리면 더 묻지 않음
    script = {7: [YES_S2, NO("S5"), YES_R1], 8: [YES_S2, NO("S5"), YES_R1], 9: [YES_S2, NO("S5"), YES_R1]}
    res, calls = run(script)
    assert [c[0] for c in calls] == [7, 8, 9], calls
    assert res["S2"]["pass"] and res["R1"]["pass"] and not res["S5"]["pass"], res
    print("3 통과: 안 갈리면 3번만 물음")
    # 6·7. quote_must·requires (rubric.json R1·R2와 같은 설정)
    import json
    rub = json.loads((Path(__file__).resolve().parent.parent / "rubric.json").read_text())
    r1, r2 = rub["contexts"]["request"]["checks"][:2]
    assert r1.get("quote_must") and r2.get("requires") == "R1", (r1, r2)
    global CHECKS
    saved = CHECKS
    CHECKS = [{**r1, "label": "요청"}, {**r2, "label": "구체적"}]
    SENTS.insert(3, {"start": 38, "end": 40, "text": "사업관리자인 제가 전담 상주하고 진척을 공유합니다"})
    promise = {"id": "R1", "pass": True, "quote": "제가 전담 상주하고 진척을 공유합니다", "reason": "약속"}
    yes_r2 = {"id": "R2", "pass": True, "quote": "제가 전담 상주하고 진척을 공유합니다", "reason": "구체"}
    try:
        res, _ = run({7: [promise, yes_r2], 8: [promise, yes_r2], 9: [promise, yes_r2]})
        assert res["R1"]["pass"] is False and res["R1"]["rejected"].startswith("인용에 요청 표현이 없음"), res["R1"]
        assert res["R2"]["pass"] is None and res["R2"]["rejected"] == "R1 불통과라 판단하지 않음", res["R2"]
        good = {"id": "R1", "pass": True, "quote": "예산 2억 원 승인을 요청드립니다", "reason": "요청"}
        res, _ = run({7: [good, yes_r2], 8: [good, yes_r2], 9: [good, yes_r2]})
        assert res["R1"]["pass"] and res["R2"]["pass"], res
    finally:
        CHECKS = saved
        SENTS.pop(3)
    # 8. R2가 2:1로 갈렸어도 R1 불통과로 판단 안 한 것이면 흔들림 표시 없음 (PR #95 리뷰)
    CHECKS = [{**r1, "label": "요청"}, {**r2, "label": "구체적"}]
    SENTS.insert(3, {"start": 38, "end": 40, "text": "사업관리자인 제가 전담 상주하고 진척을 공유합니다"})
    try:
        no_r2 = {"id": "R2", "pass": False, "quote": "", "reason": "x"}
        res, _ = run({7: [promise, yes_r2], 8: [promise, yes_r2], 9: [promise, no_r2], 10: [yes_r2], 11: [no_r2]})
        assert res["R2"]["pass"] is None and res["R2"]["unstable"] is False, res["R2"]
        # R2가 1:2로 진 경우(불통과지만 갈림)도 R1 불통과면 같은 처리 (PR #99 리뷰)
        res, _ = run({7: [promise, yes_r2], 8: [promise, no_r2], 9: [promise, no_r2], 10: [no_r2], 11: [no_r2]})
        assert res["R2"]["pass"] is None and res["R2"]["unstable"] is False, res["R2"]
        assert res["R2"]["rejected"] == "R1 불통과라 판단하지 않음", res["R2"]
    finally:
        CHECKS = saved
        SENTS.pop(3)
    # 9. "감사"가 감사(audit) 뜻이면 인사로 거르지 않음 (PR #95 리뷰)
    assert llm.closing_only("감사합니다") and llm.closing_only("Thank you for listening.")
    assert not llm.closing_only("보안 감사 결과를 반영합니다") and not llm.closing_only("감사 결과 반영")
    print("6~9 통과: 약속은 요청 아님, R1 불통과면 R2도 불통과(흔들림 표시 없음), 감사(audit)는 거르지 않음")
    # 모델이 모두 통과로 답해도 주제 소개만 담은 인용은 거른다.
    s2 = next(check for check in rub["items"]["structure"]["checks"] if check["id"] == "S2")
    CHECKS = [s2]
    examples = [
        ("워런스트리트 40, 50번째 개발 제안을 소개하겠습니다.", False),
        ("오늘 주제는 워런스트리트 개발입니다.", False),
        ("Today I will introduce the Warren Street proposal.", False),
        ("워런스트리트 개발의 목표는 공공임대 40가구를 확보하는 것입니다.", True),
        ("공공임대 40가구를 확보하기 위한 개발 제안을 소개하겠습니다.", True),
        ("워런스트리트 개발 제안을 소개하겠습니다. 목표는 공공임대 40가구 확보입니다.", True),
    ]
    for quote, expected in examples:
        quote_result = {**YES_S2, "quote": quote}
        SENTS.insert(0, {"start": 0, "end": 2, "text": quote})
        try:
            res, _ = run({seed: [quote_result] for seed in (7, 8, 9)})
            assert res["S2"]["pass"] is expected, (quote, res["S2"])
        finally:
            SENTS.pop(0)
    CHECKS = saved
    saved_quote = examples[0][0]
    cached = {"S2": {**YES_S2, "quote": saved_quote, "votes": [True] * 3}}
    rubric = {"items": {"structure": {"checks": [s2]}}}
    sentences = [{"start": 0, "end": 3, "text": saved_quote}, *SENTS]
    replay = pipeline.judge_structure(sentences, rubric, 60, "가상 발표", [], cached=cached)
    assert replay["checks"][0]["pass"] is False and replay["rate"] == 0, replay
    assert cached["S2"]["pass"] is True  # 저장된 입력 객체를 수정하지 않는다.
    print("통과")


if __name__ == "__main__":
    main()
