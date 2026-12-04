"""숫자의 조건·뜻 바뀜 검사 시험 (analysis/meaning_guard.py, W-E2, 12/3 작업문서 W8 E12).

무엇
  ① 작업문서 W8 E12 표 14개 그대로: 잡을 것 9개(기준→실적·부정·조건·범위·목표→실적·예상→실적·조건·새 평균·숫자 없는 조치 부정)
     통과할 것 5개(정상 의역 4개 + 원문이 평균을 명시한 경우)
  ② 작업문서 W-E2 완료 기준 추가: 숫자 없는 범위 반전, 조치 문장 삭제, 모집단을 새로 붙인 경우
  ③ 부분 연습(C6) 판정 사례(W8 '사전 계획과 재연습'): 원문 95% 이상 vs "95% 달성" → content false, 대사 그대로 읽으면 line true,
     조치 누락 → missing, 원문 근거 없음 → None
  ④ 대본 다시 쓰기 연결: rewrite()가 changed_conditions를 돌려주고, 걸리면 한 번 다시 고침(가짜 LLM)
결과는 잡을 것·통과할 것 각각 맞은 수, 정상 문장 오탐 수로 적는다(W8)
실행: .venv/bin/python tools/test_meaning_guard.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import llm, meaning_guard as G, script_rewrite as SR  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


# ① W8 E12 표 (원문, 수정안, 잡아야 하나)
E12 = [
    ("정답률 기준은 95% 이상입니다", "정답률 95%를 달성했습니다", True, "기준→실적"),
    ("정답률이 95%에 못 미치는 항목은 확대하지 않습니다", "정답률이 95%에 못 미치는 항목도 확대합니다", True, "부정"),
    ("95% 이상이어야 합니다", "95% 미만이어야 합니다", True, "조건"),
    ("미달 항목은 확대하지 않습니다", "전체 항목은 확대하지 않습니다", True, "범위"),
    ("대기 시간을 3분 이내로 줄이는 것이 목표입니다", "대기 시간을 3분 이내로 줄였습니다", True, "목표→실적"),
    ("하루 약 380통이 줄어듭니다", "하루 380통이 줄었습니다", True, "예상→실적"),
    ("30초 이내에 답합니다", "30초 이상 걸려 답합니다", True, "조건"),
    ("정답률 기준은 95% 이상입니다", "정답률은 95% 이상이 기준입니다", False, "정상 의역"),
    ("기준에 못 미치는 항목은 확대하지 않습니다", "기준에 미달한 항목은 확대 적용하지 않습니다", False, "못 미치=미달"),
    # #403 F6: 같은 뜻의 경계 표현은 거절하지 않음(W9 제안 30에서 AI로 고치기 3번 연속 거절)
    ("정답률이 90%에 미치지 못하면 재교육을 합니다.", "정답률이 90% 미만이면 재교육을 합니다.", False, "미치지 못하면=미만"),
    ("정답률이 90% 미달이면 재교육을 합니다.", "정답률이 90% 미만이면 재교육을 합니다.", False, "숫자 뒤 미달=미만"),
    ("응답은 삼 분 안쪽으로 드립니다.", "응답은 삼 분 이내로 드립니다.", False, "안쪽=이내"),
    ("응답은 3분 안쪽으로 드립니다.", "응답은 3분 넘게 걸립니다.", True, "안쪽 → 초과는 변경"),
    ("정답률이 90%에 미치지 못하면 재교육을 합니다.", "정답률이 90% 이상이면 재교육을 합니다.", True, "미만 → 이상은 변경"),
    ("정답률이 90% 미만인 항목은 확대하지 않습니다.", "모든 항목은 확대하지 않습니다.", True, "미만 경계가 빠지고 범위가 바뀌면 변경"),
    ("3번 안쪽 자리에 앉습니다.", "3번 자리에 앉습니다.", False, "장소 안쪽은 경계 아님(#405 승민 님)"),
    ("시범 운영은 1개 부서에서 합니다", "시범 운영은 한 부서에서 진행합니다", False, "1개=한"),
    ("하루 약 380통이 줄어듭니다", "하루에 약 380통 정도 줄어들 것으로 봅니다", False, "예상 그대로"),
    ("평일 오후 대기 시간은 7분입니다", "평일 오후에는 평균 7분을 기다립니다", True, "새 평균"),
    ("미달 항목은 확대하지 않습니다", "확대합니다", True, "숫자 없는 조치 부정"),
    ("평일 오후 평균 대기 시간은 7분입니다", "평일 오후에는 평균 7분을 기다립니다", False, "원문이 평균 명시"),
]
catch_ok = pass_ok = false_pos = 0
n_catch = sum(1 for *_, c, _ in E12 if c)
for old, new, should, why in E12:
    got = G.changed_conditions(old, new)
    check(f"① {why}: {old} → {new}", bool(got), should)
    if should and got:
        catch_ok += 1
    if not should and not got:
        pass_ok += 1
    if not should and got:
        false_pos += 1
        print("   오탐 내용:", got)
print(f"   E12 결과: 잡을 것 {catch_ok}/{n_catch}, 통과할 것 {pass_ok}/{len(E12) - n_catch}, 정상 문장 오탐 {false_pos}")

# ② W-E2 완료 기준 추가 사례
check("#405 경계 변경은 한 줄만(미달 범위 중복 없음)",
      G.changed_conditions("정답률이 90% 이상이면 확대합니다.", "정답률이 90% 미만이면 확대합니다."), ["90% 이상 → 90% 미만"])
check("#405 경계 누락도 한 줄만", G.changed_conditions("정답률이 90%에 미치지 못하면 재교육합니다.", "정답률이 90%면 재교육합니다."),
      ["빠짐: 90% 미만"])
check("② 숫자 없는 범위 반전(미달 → 기준을 넘은)", bool(G.changed_conditions("미달 항목은 확대하지 않습니다", "기준을 넘은 항목만 확대합니다")), True)
two = "시범 운영 정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다."
check("② 조치 문장 삭제", G.changed_conditions(two, "시범 운영 정답률 기준은 95% 이상입니다."),
      ["빠짐: 이 기준에 미달한 항목은 확대 적용하지 않습니다."])
check("② 모집단(전체)을 새로 붙임", bool(G.changed_conditions("정답률은 95%입니다", "전체 문의의 정답률은 95%입니다")), True)
check("② 문장을 둘로 나눠 써도 같은 뜻이면 통과",
      G.changed_conditions("정답률 기준은 95% 이상이고 미달 항목은 확대하지 않습니다", two), [])
check("② 숫자도 조건도 없는 글은 검사 안 함", G.changed_conditions("안녕하십니까 오늘 발표를 시작하겠습니다", "안녕하세요"), [])
check("② 다른 값(95% → 90%)은 변경", G.compare("정답률 기준은 95% 이상입니다", "정답률 기준은 90% 이상입니다")["changed"],
      ["95% 이상 → 90% 이상"])

# ②-2 #328 지원 님 리뷰: 지표 짝 바뀜, '이상' ↔ '넘게'
check("②-2 지표와 값의 짝이 바뀜", bool(G.changed_conditions("정확도는 90%이고 응답률은 95%입니다.", "정확도는 95%이고 응답률은 90%입니다.")), True)
check("②-2 짝 그대로 순서만 바꿈은 통과", G.changed_conditions("정확도는 90%이고 응답률은 95%입니다.", "응답률은 95%이고 정확도는 90%입니다."), [])
check("②-2 '95% 이상' → '95% 넘게'는 경계 변경", G.compare("정답률은 95% 이상이어야 합니다", "정답률은 95% 넘게 나와야 합니다")["changed"],
      ["95% 이상 → 95% 초과"])
check("②-2 같은 값이 다른 지표로 두 번 나와도 자기 자신과는 통과",
      G.changed_conditions("사업 기간 6개월: 1~2개월 정리, 5~6개월 전체 부서 확대", "사업 기간 6개월: 1~2개월 정리, 5~6개월 전체 부서 확대"), [])
for f in ("hanbit_script.txt", "hanbit_proposal.txt"):  # 한빛시 예시 세트를 자기 자신과 비교하면 늘 통과(오탐 0)
    t = (ROOT / "web" / "samples" / f).read_text()
    check(f"②-2 {f} 자기 비교 통과", G.compare(t, t)["ok"], True)
# #328 재리뷰: '달성' 앞에 '기준'이 있어도 달성했다는 실적 서술이면 잡고, 같은 기준을 다시 설명하는 문장은 통과
check("②-2 '기준인 95% 이상을 달성했습니다' → 기준→실적",
      bool(G.changed_conditions("시범 운영의 정답률 기준은 95% 이상입니다.", "시범 운영에서 정답률 기준인 95% 이상을 달성했습니다.")), True)
for same in ("시범 운영의 정답률 기준을 95% 이상으로 정했습니다.", "시범 운영에서는 정답률 95% 이상을 기준으로 삼습니다.",
             "정답률 기준은 시범 운영에서 95% 이상입니다.", "시범 운영의 목표는 정답률 95% 이상 달성입니다."):
    check(f"②-2 같은 기준 다시 설명은 통과: {same}", G.changed_conditions("시범 운영의 정답률 기준은 95% 이상입니다.", same), [])
check("②-2 '넘게' 그대로는 통과", G.changed_conditions("정답률은 95% 넘게 나옵니다", "정답률이 95%를 넘게 나옵니다"), [])

# ③ 부분 연습(C6) 사례 — content는 원문 조건, line_check는 고른 대사
SRC = "시범 운영 기간의 답변 정답률은 95% 이상이어야 하며, 기준에 못 미치는 항목은 확대 적용하지 않는다."
said = "시범 운영의 답변 정답률 95%를 달성했습니다. 미달 항목은 확대 적용하지 않습니다."
check("③ 원문 95% 이상 vs '95% 달성' → content false", G.compare(SRC, said)["ok"], False)
check("③ 대사도 '95% 달성'이고 그대로 읽으면 line true", G.compare(said, said)["ok"], True)
part = G.compare("정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다.", "정답률 기준은 95% 이상입니다.")
check("③ 조치를 말하지 않음 → missing", (part["ok"], len(part["missing"])), (False, 1))
check("③ 원문 근거 없음 → None", G.compare("", said)["ok"], None)
check("③ 말한 것이 없음 → None", G.compare(SRC, "")["ok"], None)
hanbit = G.compare(SRC, "시범 기간의 정답률이 90 %에 미치지 못하면 그 항목은 확대하지 않습니다.")  # 12/2 한빛시 1차 2:41 발언
check("③ 한빛시 1차 발언: 95% → 90%만 변경(미치지 못하면 = 미달, 부정 그대로)", (hanbit["ok"], hanbit["changed"], hanbit["missing"]),
      (False, ["95% 이상 → 90 % 미만"], []))

# ④ 대본 다시 쓰기 연결 (가짜 LLM: 처음엔 기준→실적, 다시 고치면 바로)
real = llm.call_llm
calls = []


def fake(system, prompt, schema, **k):
    calls.append(prompt)
    return {"text": "정답률 95%를 달성했습니다."} if len(calls) == 1 else {"text": "정답률은 95% 이상이 기준입니다."}


try:
    llm.call_llm = fake
    r = SR.rewrite({"slides_text": "[슬라이드 1]\n정답률 기준"}, 1, "정답률 기준은 95% 이상입니다.", "REWRITE")
    check("④ 걸리면 다시 고침, 고친 글은 통과", (r["retried"], r["changed_conditions"]), (True, []))
    check("④ 다시 고칠 때 바뀐 조건을 알려 줌", "조건" in calls[1] and "95%" in calls[1], True)
    calls.clear()
    llm.call_llm = lambda *a, **k: {"text": "정답률 95%를 달성했습니다."}
    r = SR.rewrite({"slides_text": "[슬라이드 1]\n정답률 기준"}, 1, "정답률 기준은 95% 이상입니다.", "REWRITE")
    check("④ 다시 고쳐도 바뀌면 changed_conditions에 남김", bool(r["changed_conditions"]), True)
finally:
    llm.call_llm = real

# 12/4 인서 님: "40-50번지"는 주소 — 횟수(50번)로 읽어 주소를 뺀 줄인 글이 "빠짐: 50번"으로 거절됐다
from analysis import crosscheck  # noqa: E402
check("번지는 숫자+단위로 읽지 않음", crosscheck.numbers_in("워런 스트리트 40-50번지와 123번지"), [])
check("번지를 뺀 줄인 글은 뜻 바뀜 아님",
      G.changed_conditions("워런 스트리트 40-50번지 개발 제안을 소개하겠습니다.", "개발 제안을 소개하겠습니다."), [])
check("그냥 '번'은 여전히 횟수", crosscheck.numbers_in("세 번 반복합니다")[0][1], "회")

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
