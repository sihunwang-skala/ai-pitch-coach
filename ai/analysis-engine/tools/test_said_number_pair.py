"""발화 ↔ 문서 숫자 짝짓기 보강 시험 (구현기록 185).

왜: 12/1 디지털새싹 가상 세트에서 발표 숫자 대조(crosscheck.check_numbers)가 세 가지로 틀렸다.
  ① 합계: "…체계로 총 5,000명을 교육합니다"가 문장 낱말이 안 겹치는 "총 목표 인원은 6,000명" 대신 '교육' 하나 겹친 3,750명과 짝
  ② RFP와 같은 값: 제안서 "강사료는 시간당 12만원"인데 발표 "10만원"(RFP 상한과 같음)을 '맞음'으로 넘김
  ③ 한 문장 두 숫자: "기존 강사풀 100명과 1만 2천여 명 교육 실적"에서 두 숫자가 모두 제안서 "강사풀 120명"과 짝 → 교육 실적까지 '틀림'
그리고 예전에 잡던 것(11/30 데모 "하루 삼백 통" ↔ 표 "하루 370통")과 맞는 값은 그대로인지 함께 본다.
판정: 아래 기대(말한 조각 → 문서 조각, 없으면 None)와 같으면 통과.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck as C  # noqa: E402

bad = []
PROP = ("총 목표 인원은 6,000명(방과후 4,000명 포함)으로, 최소 목표 4,200명 대비 약 143% 수준이다.\n"
        "과정별로 AI 특화 2,250명, 새싹B 기본·특화 3,750명을 교육한다.\n"
        "기존 강사풀 120명을 우선 재배치하고, 신규 강사 350명을 선발해 연수한다.\n"
        "강사료는 시간당 12만원으로 책정한다.\n"
        "하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)\n")
RFP = "○ (강사료 지급 기준) 강사료 지급 기준은 시간당 10만원 이내 한도,\n"


def pairs(text):
    r = C.check_numbers([{"start": 0.0, "end": 5.0, "text": text}], PROP, RFP)
    return {m["said"]: (m["doc_frag"], m["kind"], m.get("same_as_rfp")) for m in r["mismatches"]}


cases = [
    ("① 합계 5,000 ↔ 6,000", "본부, 5개 권역 사무국, 19개 지역거점의 3단계 체계로 총 5,000명을 교육합니다.", "5,000명", "6,000명"),
    ("② RFP와 같아도 제안서와 다르면", "강사료는 시간당 10만원으로 책정했습니다.", "10만원", "12만원"),
    ("③ 강사풀 100 ↔ 120 남음", "기존 강사풀 100명과 1만 2천여 명 교육 실적이 사업 수행을 뒷받침합니다.", "100명", "120명"),
    ("③ 교육 실적은 강사풀과 짝 안 함", "기존 강사풀 100명과 1만 2천여 명 교육 실적이 사업 수행을 뒷받침합니다.", "1만 2천여 명", None),
    ("기존: 하루 삼백 통 ↔ 370통", "반복 문의의 절반만 AI가 맡아도 하루 삼백 통의 통화가 줄어듭니다.", "삼백 통", "370통"),
    ("기존: 맞는 값은 그대로", "강사료는 시간당 12만원으로 책정했습니다.", "12만원", None),
    ("기존: 합계가 맞으면 맞음", "총 6,000명을 교육합니다.", "6,000명", None),
]
for name, text, said, want in cases:
    got = pairs(text).get(said)
    ok = (got is None) if want is None else (got is not None and got[0] == want)
    print(("✓" if ok else "✗"), name, "→", got)
    if not ok:
        bad.append(name)
got = pairs("강사료는 시간당 10만원으로 책정했습니다.").get("10만원")
check = bool(got and got[2])
print(("✓" if check else "✗"), "② same_as_rfp 표시 →", got)
if not check:
    bad.append("same_as_rfp")
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
