"""청중 참여형 확인 항목 P1·P2 시험 (W-E7, 12/3 작업문서 F1·F16·C5·W8).

무엇
  ① 기준표: engagement → 구성 체크에 P1·P2가 더해짐, 지표 비중은 그대로, rubric_version "1.3.1+engagement+msg", 모르는 상황은 무시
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
check("① rubric_version", P.score_version(eng), "1.3.1+engagement+msg")
check("① 모르는 상황은 무시", P.score_version(P.rubric_for(["lecture", "foo"], PROJ)), "1.3.1+msg")
check("① CONTEXTS에 engagement", "engagement" in scoring.CONTEXTS, True)
check("① 설득형과 같이 고르면 둘 다", P.score_version(P.rubric_for(["request", "engagement"], PROJ)), "1.3.1+request+engagement+msg")

# ② ③ 구성 판정 (가짜 LLM)
SENTS = [{"start": 0.0, "end": 4.0, "text": "오늘은 민원 응답을 줄이는 방법을 같이 보겠습니다."},
         {"start": 5.0, "end": 8.0, "text": "여러분 부서에서는 하루에 몇 통쯤 받으시나요?"},
         {"start": 10.0, "end": 14.0, "text": "네 대부분 수백 통이라고 하시네요."},
         {"start": 14.0, "end": 18.0, "text": "그럼 이 표의 두 값을 비교해 보세요."}]
# 단어 시각(받아 적기): 질문 "몇 통쯤 받으시나요?" 끝(8.0) → 다음 단어 "네"(10.0) = 2초
WORDS = [{"start": 5.0, "end": 5.5, "word": "여러분"}, {"start": 5.6, "end": 6.0, "word": "부서에서는"},
         {"start": 6.1, "end": 6.5, "word": "하루에"}, {"start": 6.6, "end": 7.0, "word": "몇"}, {"start": 7.1, "end": 7.5, "word": "통쯤"},
         {"start": 7.6, "end": 8.0, "word": "받으시나요?"}, {"start": 10.0, "end": 10.3, "word": "네"},
         {"start": 10.4, "end": 11.0, "word": "대부분"}]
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
    st = P.judge_structure(SENTS, P.rubric_for(["engagement"], None), 18.0, "t", [], log=lambda s: None, words=WORDS)
    by = {c["id"]: c for c in st["checks"]}
    check("② P2는 LLM에 묻지 않음", "P2" in asked, False)
    check("② P2 판단 보류", (by["P2"]["pass"], by["P2"]["method"]), (None, "hold"))
    judged = [c for c in st["checks"] if c["id"] != "P2"]
    check("② 통과 비율 분모에서 P2 뺌", round(st["rate"], 4), round(sum(bool(c["pass"]) for c in judged) / len(judged), 4))
    check("③ P1 뒤 실제 2초", by["P1"]["wait_after_sec"], 2.0)
    check("③ P2에는 쉼 칸 없음", "wait_after_sec" in by["P2"], False)

    # #329 지원 님 리뷰: 한 문장 안에서 질문 뒤 바로 스스로 답함 — 답을 마친 뒤의 4초를 질문 뒤 쉼으로 재면 안 됨
    SELF = [{"start": 1.0, "end": 1.4, "word": "경험이"}, {"start": 1.5, "end": 2.5, "word": "있으신가요?"},
            {"start": 2.5, "end": 2.9, "word": "저는"}, {"start": 3.0, "end": 8.0, "word": "있습니다."},
            {"start": 12.0, "end": 12.5, "word": "다음은"}]
    check("③ 질문 뒤 바로 자답 → 0초(답 뒤 4초가 아님)", P.wait_after("경험이 있으신가요?", 1.0, SELF), 0.0)
    real_pause = [dict(w) for w in SELF[:2]] + [dict(w, start=w["start"] + 2.0, end=w["end"] + 2.0) for w in SELF[2:]]
    check("③ 질문 뒤 실제 2초 쉼", P.wait_after("경험이 있으신가요", 1.0, real_pause), 2.0)
    check("③ 인용 끝이 마지막 단어(영상 끝) → null", P.wait_after("다음은", 12.0, SELF), None)
    check("③ 인용이 단어 중간에서 끝남 → null", P.wait_after("경험이 있으신가", 1.0, SELF), None)
    check("③ 인용을 못 찾음 → null", P.wait_after("전혀 다른 말", 1.0, SELF), None)
    check("③ 다음 단어와 겹침 → null", P.wait_after("경험이", 1.0, [{"start": 1.0, "end": 1.6, "word": "경험이"},
                                                                {"start": 1.5, "end": 2.0, "word": "있나요"}]), None)
    check("③ 단어 시각이 없으면 → null", P.wait_after("몇 통쯤 받으시나요", 5.0, None), None)

    llm.judge_structure = fake_for(5.0, p1_pass=False)
    st = P.judge_structure(SENTS, P.rubric_for(["engagement"], None), 18.0, "t", [], log=lambda s: None, words=WORDS)
    check("③ P1 불통과면 쉼 null", {c["id"]: c for c in st["checks"]}["P1"]["wait_after_sec"], None)

    # ④ 메시지가 있을 때
    llm.judge_structure = fake_for(5.0)
    rub = P.rubric_for(["engagement"], PROJ)
    st = P.judge_structure(SENTS, rub, 18.0, "t", [], log=lambda s: None, words=WORDS)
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
