"""청중 참여형 확인 항목 P1·P2 시험 (W-E7, 12/3 작업문서 F1·F16·C5·W8).

무엇
  ① 기준표: engagement → 구성 체크에 P1·P2가 더해짐, 지표 비중은 그대로, rubric_version "1.2+engagement+msg", 모르는 상황은 무시
  ② P2는 LLM에 묻지 않고 늘 판단 보류(pass None) → 통과 비율 분모에서 빠짐(적중·누락 수·점수 분모 영향 0)
  ③ P1 질문 뒤 쉼(wait_after_sec): 실제 2초 / 바로 이어 말함 0초 / 마지막 문장(영상 끝) null / 겹침 null / P1 불통과 null
  ④ 꼭 전달할 메시지가 있을 때(merge_messages)도 P2는 분모에서 빠짐, 근거 문장은 '판단 보류'
  ⑤ request·apology에는 wait_after_sec 칸이 없음(C5: P1만)
방법: LLM 대신 정해진 판정(llm.judge_structure를 바꿔 끼움)
실행: .venv/bin/python tools/test_engagement_checks.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import llm, pipeline as P, scoring  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


PROJ = {"messages": [{"id": "M1", "text": "핵심"}]}

# ① 기준표
base = P.rubric_for([], PROJ)
eng = P.rubric_for(["engagement"], PROJ)
ids = [c["id"] for c in eng["items"]["structure"]["checks"]]
check("① P1·P2가 구성 체크에 더해짐", ids[-2:], ["P1", "P2"])
check("① 지표 비중은 그대로", {k: [p.get("weight") for p in v.get("parts", [])] for k, v in eng["items"].items()},
      {k: [p.get("weight") for p in v.get("parts", [])] for k, v in base["items"].items()})
check("① rubric_version", P.score_version(eng), "1.2+engagement+msg")
check("① 모르는 상황은 무시", P.score_version(P.rubric_for(["lecture", "foo"], PROJ)), "1.2+msg")
check("① CONTEXTS에 engagement", "engagement" in scoring.CONTEXTS, True)
check("① 설득형과 같이 고르면 둘 다", P.score_version(P.rubric_for(["request", "engagement"], PROJ)), "1.2+request+engagement+msg")

# ② ③ 구성 판정 (가짜 LLM)
SENTS = [{"start": 0.0, "end": 4.0, "text": "오늘은 민원 응답을 줄이는 방법을 같이 보겠습니다."},
         {"start": 5.0, "end": 8.0, "text": "여러분 부서에서는 하루에 몇 통쯤 받으시나요?"},
         {"start": 10.0, "end": 14.0, "text": "네 대부분 수백 통이라고 하시네요."},
         {"start": 14.0, "end": 18.0, "text": "그럼 이 표의 두 값을 비교해 보세요."}]
real = llm.judge_structure
asked = []


def fake_for(p1_t, p1_pass=True):
    def fake(sents, checks, dur, title, warn=None, votes=None):
        asked.extend(c["id"] for c in checks)
        out = []
        for c in checks:
            ok = c["id"] == "P1" and p1_pass
            out.append({"id": c["id"], "label": c["label"], "pass": ok if c["id"] == "P1" else True,
                        "quote": "몇 통쯤 받으시나요" if ok else "", "t": p1_t if ok else None, "rejected": ""})
        return {"checks": out, "rate": 0}
    return fake


try:
    llm.judge_structure = fake_for(5.0)
    st = P.judge_structure(SENTS, P.rubric_for(["engagement"], None), 18.0, "t", [], log=lambda s: None)
    by = {c["id"]: c for c in st["checks"]}
    check("② P2는 LLM에 묻지 않음", "P2" in asked, False)
    check("② P2 판단 보류", (by["P2"]["pass"], by["P2"]["method"]), (None, "hold"))
    judged = [c for c in st["checks"] if c["id"] != "P2"]
    check("② 통과 비율 분모에서 P2 뺌", round(st["rate"], 4), round(sum(bool(c["pass"]) for c in judged) / len(judged), 4))
    check("③ P1 뒤 실제 2초", by["P1"]["wait_after_sec"], 2.0)
    check("③ P2에는 쉼 칸 없음", "wait_after_sec" in by["P2"], False)

    check("③ 바로 이어 말함 → 0초", P.wait_after(10.0, SENTS), 0.0)
    check("③ 마지막 문장(영상 끝) → null", P.wait_after(14.0, SENTS), None)
    check("③ 겹침 → null", P.wait_after(0.0, [{"start": 0, "end": 4}, {"start": 3.5, "end": 6}]), None)
    check("③ 문장을 못 찾음 → null", P.wait_after(99.0, SENTS), None)

    llm.judge_structure = fake_for(5.0, p1_pass=False)
    st = P.judge_structure(SENTS, P.rubric_for(["engagement"], None), 18.0, "t", [], log=lambda s: None)
    check("③ P1 불통과면 쉼 null", {c["id"]: c for c in st["checks"]}["P1"]["wait_after_sec"], None)

    # ④ 메시지가 있을 때
    llm.judge_structure = fake_for(5.0)
    rub = P.rubric_for(["engagement"], PROJ)
    st = P.judge_structure(SENTS, rub, 18.0, "t", [], log=lambda s: None)
    merged = P.merge_messages(st, {"delivered": 1, "total": 2}, rub, [])
    judged = [c for c in merged["checks"] if c["pass"] is not None or c["id"] == "S1"]
    want = (sum(1 for c in judged if c["id"] != "S1" and c["pass"]) + 0.5) / len(judged)
    check("④ 메시지 있을 때도 P2는 분모에서 뺌", round(merged["rate"], 4), round(want, 4))
    items = {"structure": {"evidence": []}}
    P.attach_structure(items, merged)
    check("④ 근거 문장 '판단 보류'", any(e.startswith("P2 반응을 받아 이어감: 판단 보류") for e in items["structure"]["evidence"]), True)

    # ⑤ request에는 쉼 칸 없음
    st = P.judge_structure(SENTS, P.rubric_for(["request"], None), 18.0, "t", [], log=lambda s: None)
    check("⑤ request 체크엔 wait_after_sec 없음", any("wait_after_sec" in c for c in st["checks"]), False)
finally:
    llm.judge_structure = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
