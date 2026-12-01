"""RFP 조건 ↔ 제안서 숫자 짝짓기 보강 시험 (구현기록 183).

왜: 12/1 디지털새싹 가상 세트(전달_시훈_QA_1201/디지털새싹)에서 짝짓기가 세 가지로 틀렸다.
  ① 한도 낱말("이상") 겹침 때문에 주제가 다른 "운영 희망권역 60% 이상" ↔ "실습·프로젝트 비중 60% 이상"이 짝지어짐
  ② "시간당"이 단위 낱말로 빠져 "강사료 시간당 10만원 이내" ↔ "강사료는 시간당 12만원"을 못 짝지음(한도 초과를 못 잡음)
  ③ "4,200명 이상(방과후 3,800명 포함)" ↔ "6,000명(방과후 4,000명 포함)"에서 4,200 ↔ 4,000(방과후)으로 짝지어짐
  ④ 같은 제안서 값이 비슷한 RFP 조건 두 개와 짝지어져 같은 질문이 두 번 나옴
판정: 아래 기대 짝(frag)과 같으면 통과. ④는 _from_documents 결과에서 같은 제안서 값 질문이 한 번만 나오면 통과.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import qa_materials as Q  # noqa: E402

bad = []
PROP = ("총 목표 인원은 6,000명(방과후 4,000명 포함)으로, 최소 목표 4,200명 대비 약 143% 수준이다.\n"
        "강사료는 시간당 12만원으로 책정한다.\n"
        "AI 특화 프로그램은 16차시 표준 커리큘럼으로 운영하며 실습·프로젝트 비중을 60% 이상으로 둔다.\n"
        "컨소시엄은 주관기관 포함 총 3개 기관으로 구성한다.\n")
R1 = "목표 인원                                        4,200명 이상(방과후 3,800명 포함)"
cases = [
    ("① 주제 다른 60%", {"value": 60.0, "unit": "%", "frag": "60%", "bound": "이상", "text": "운영 희망권역 60% 이상,"}, None),
    ("② 시간당 강사료", {"value": 100000.0, "unit": "원", "frag": "10만원", "bound": "이내",
                    "text": "○ (강사료 지급 기준) 강사료 지급 기준은 시간당 10만원 이내 한도,"}, "12만원"),
    ("③ 목표 인원 4,200", {"value": 4200.0, "unit": "명", "frag": "4,200명", "bound": "이상", "text": R1}, "6,000명"),
    ("③ 방과후 3,800", {"value": 3800.0, "unit": "명", "frag": "3,800명", "bound": None, "text": R1}, "4,000명"),
    ("기존: 컨소시엄 3개", {"value": 3.0, "unit": "개", "frag": "3개", "bound": "이하",
                      "text": "* 컨소시엄 구성은 주관기관 포함 총 3개 이하여야 함"}, "3개"),
]
for name, cond, want in cases:
    got = (Q.match_proposal(cond, PROP) or {}).get("frag")
    print(("✓" if got == want else "✗"), name, "→", got, "(기대", want, ")")
    if got != want:
        bad.append(name)

# ④ 중복: 같은 제안서 문장·값·판정이면 질문 한 번
rfp = "* 컨소시엄 구성은 주관기관 포함 총 3개 이하여야 함\n※ 주관기관별 협력기관은 최대 3개까지 컨소시엄 구성 가능\n"
project = {"rfp_text": rfp, "proposal_text": PROP}
cards = Q.number_cards(project, [], [], {"RFP": rfp, "제안서": PROP})
rows = Q._from_documents(project, [], {"RFP": rfp, "제안서": PROP}, [], cards)
n = sum(1 for r in rows if r["type"] == Q.T_BOUND)
print(("✓" if n == 1 else "✗"), "④ 컨소시엄 3개 경계 질문 수 →", n, "(기대 1)")
if n != 1:
    bad.append("④ 중복")
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
