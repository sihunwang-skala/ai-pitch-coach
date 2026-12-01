"""현황 숫자 오탐·배점표 이름 | 시험 (구현기록 162).

왜: 11/30 한빛시 전체 실행에서 ① RFP "대기 3분 이내" ↔ 제안서 현황 "7분을 넘고"가 짝지어져 "다르게 제안한 근거?" 오탐 질문,
② 배점표 항목 이름이 "사업 이해도 |"로 나왔다.
판정: 현황 숫자(넘고·현재 …)는 짝짓지 않고, 목표 숫자는 그대로 짝짓는다. | 칸 나눔 표의 이름·설명에 |가 남지 않는다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import qa_materials as Q, strategy  # noqa: E402

bad = []
c = {"value": 3.0, "unit": "분", "frag": "3분", "bound": "이내", "text": "민원 전화 평균 대기 시간 3분 이내"}
for text, want in [("민원 전화 평균 대기 시간 2분 이내 달성", "2분"), ("민원 전화 평균 대기 시간은 7분을 넘고", None),
                   ("현재 민원 전화 평균 대기 시간 7분", None), ("현재 7분 걸리던 민원 전화 평균 대기 시간을 2분 이내로", "2분"),
                   ("민원 전화 평균 대기 | 7분 이상 | 3분 이내", "3분")]:
    got = (Q.match_proposal(c, text) or {}).get("frag")
    print(("✓" if got == want else "✗"), text, "→", got)
    if got != want:
        bad.append(text)
rfp = "5. 평가 기준 (기술 80점)\n평가 항목 | 배점 | 내용\n사업 이해도 | 15 | 현황·문제와 사업 목표 이해\n기술 방안 | 30 | 구조\n수행 계획 | 20 | 일정\n기대 효과 | 15 | 효과\n"
items = strategy.score_table(rfp).get("items", [])
names = [i["name"] for i in items]
ok = names == ["사업 이해도", "기술 방안", "수행 계획", "기대 효과"] and not any("|" in (i.get("desc") or "")[:1] for i in items)
print(("✓" if ok else "✗"), "배점표 이름", names)
if not ok:
    bad.append("배점표 이름")
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
