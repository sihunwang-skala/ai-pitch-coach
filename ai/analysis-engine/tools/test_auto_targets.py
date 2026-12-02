"""[E3] 공식 용어·규정 대상 자동 후보 시험 (구현기록 201). LLM 안 씀.

왜: 팀 앱은 terms·pm_name·company_names를 보내지 않아 용어 점검(RC6)·RC1·RC3가 늘 "확인 안 함"이었다 → RFP·제안서에서 코드로 후보를 찾는다.
무엇을
  1. auto_terms: 사업명 줄 → 연도·"구축 사업" 뗀 핵심 이름 / 「」 안 시스템 이름 / 「」 안 법령 이름은 뺌 / 목차 줄 건너뜀
  2. auto_targets: "사업 책임자(PM) 김하늘" → PM 김하늘, "주식회사 큐랩" → 회사 [큐랩] / "사업 책임자로 한다" 같은 글은 이름 아님
  3. check_all: 빈 칸이면 후보로 RC1·RC3 점검 + auto 칸·"(제안서에서 찾은 후보)" / 사용자가 넣은 값이 있으면 그것만(auto 없음)
  4. 회사명이 한 곳에 한 번만 잡힘(정식·짧은 이름 이중 세기 없음)
판정: assert 모두 통과 / 실행: .venv/bin/python tools/test_auto_targets.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import rules, strategy  # noqa: E402

RFP = """1. 사업명· · · · · · · · · · 2
1. 사업 개요
사업명 | 2026년 한빛시 AI 민원 안내 서비스 구축 사업
본 사업은 「한빛 민원 도우미」를 만든다. 「개인정보 보호법」을 지킨다."""
PROP = """한빛시 AI 민원 안내 서비스 구축 사업 제안서
2026. 11. · 주식회사 큐랩 · 사업 책임자(PM) 김하늘
발표자는 사업 책임자로 한다."""


def main():
    terms = [x["term"] for x in strategy.auto_terms(RFP)]
    assert terms == ["한빛시 AI 민원 안내 서비스", "한빛 민원 도우미"], terms

    got = rules.auto_targets({"proposal_text": PROP})
    assert got["pm_name"]["value"] == "김하늘" and got["company_names"]["value"] == ["큐랩"], got
    assert rules.auto_targets({"proposal_text": "발표자는 사업 책임자로 한다. PM 직접 발표"})["pm_name"] is None

    sents = [{"start": 1.0, "end": 3.0, "text": "주식회사 큐랩 김하늘입니다"}]
    r = {c["id"]: c for c in rules.check_all({"proposal_text": PROP}, sents, 200)["checks"]}
    assert r["RC1"]["status"] == rules.ST_FLAG and r["RC1"]["auto"]["pm_name"] == "김하늘"
    assert "PM 후보 김하늘" in r["RC1"]["message"] and "(제안서에서 찾은 후보)" in r["RC1"]["message"]
    assert r["RC3"]["status"] == rules.ST_FLAG and r["RC3"]["auto"]["company_names"] == ["큐랩"]
    assert sum(1 for i in r["RC3"]["items"] if i["flag"]) == 1, r["RC3"]["items"]

    mine = {c["id"]: c for c in rules.check_all({"proposal_text": PROP, "pm_name": "박서준", "presenter_name": "박서준",
                                                  "company_names": "다른회사"}, sents, 200)["checks"]}
    assert "auto" not in mine["RC1"] and mine["RC1"]["status"] == rules.ST_CLEAR
    assert "auto" not in mine["RC3"] and mine["RC3"]["status"] == rules.ST_CLEAR
    # 5. 지원 님 #231 리뷰: 협력사가 먼저 나와도 역할 말("제안사")이 붙은 회사를 고름 / 역할 말 없이 회사가 여럿이면 확정하지 않음
    two = "협력사: 주식회사 나무솔\n제안사: 주식회사 큐랩\n사업 책임자(PM) 김하늘"
    got = rules.auto_targets({"proposal_text": two})
    assert got["company_names"]["value"] == ["큐랩"], got
    r = {c["id"]: c for c in rules.check_all({"proposal_text": two}, [{"start": 1.0, "end": 3.0, "text": "제안사 큐랩입니다"}], 200)["checks"]}
    assert r["RC3"]["status"] == rules.ST_FLAG, r["RC3"]
    vague = "주식회사 나무솔과 주식회사 큐랩이 함께합니다"
    got = rules.auto_targets({"proposal_text": vague})
    assert got["company_names"] is None and got["company_candidates"] == ["나무솔", "큐랩"], got
    r = {c["id"]: c for c in rules.check_all({"proposal_text": vague}, [{"start": 1.0, "end": 3.0, "text": "큐랩입니다"}], 200)["checks"]}
    assert r["RC3"]["status"] == rules.ST_SKIP and r["RC3"]["candidates"] == ["나무솔", "큐랩"], r["RC3"]
    only_partner = "협력사: 주식회사 나무솔\n주식회사 큐랩 제안서"
    assert rules.auto_targets({"proposal_text": only_partner})["company_names"]["value"] == ["큐랩"]
    # 6. 독립 RFP에서 깨진 꼴(구현기록 205): 숫자가 밀린 사업명 줄, 실적 표 머리글, 과업명
    assert [x["term"] for x in strategy.auto_terms("사업명 년 년 정보시스템 자원 통합 유지관리 사업 : 2027 ~2028 □")] == ["정보시스템 자원 통합 유지관리"]
    assert strategy.auto_terms("사업명 사업개요 용역금액(천원) 참여기간 발주처 비고") == []
    assert [x["term"] for x in strategy.auto_terms("1. 과 업 명 : 2026년 어업고용인력 실태조사 연구")] == ["어업고용인력 실태조사 연구"]
    # 7. 배점표 구역 끝 "소 계 100"(부문 소계 "소 계 20"과 가름)
    assert strategy._grand_subtotal("소 계 100") and not strategy._grand_subtotal("소 계 20")
    # 8. 지원 님 재리뷰(구현기록 206): 제안사 역할이 서로 다른 회사 둘이면 확정 안 함 + RC3 확인 안 함 / 같은 회사 반복은 하나로 /
    #    한 줄 표에서 협력사가 앞 칸의 제안사 역할을 물려받지 않음
    two_own = "제안사: 주식회사 큐랩\n주관사: 주식회사 나무솔"
    got = rules.auto_targets({"proposal_text": two_own})
    assert got["company_names"] is None and got["company_candidates"] == ["큐랩", "나무솔"], got
    r = {c["id"]: c for c in rules.check_all({"proposal_text": two_own}, [{"start": 1.0, "end": 3.0, "text": "나무솔입니다"}], 200)["checks"]}
    assert r["RC3"]["status"] == rules.ST_SKIP, r["RC3"]
    assert rules.auto_targets({"proposal_text": "제안사: 주식회사 큐랩\n대표사: 주식회사 큐랩"})["company_names"]["value"] == ["큐랩"]
    one_line = "제안사: 주식회사 큐랩 | 협력사: 주식회사 나무솔"
    assert rules.auto_targets({"proposal_text": one_line})["company_names"]["value"] == ["큐랩"]
    assert rules.auto_targets({"proposal_text": "협력사: 주식회사 나무솔 | 제안사: 주식회사 큐랩"})["company_names"]["value"] == ["큐랩"]
    # 9. PM은 이름이라는 근거가 있을 때만: 직책 요건 문장은 이름 아님, 칸 끝·직함은 이름
    assert rules.auto_targets({"proposal_text": "사업 책임자(PM) 자격 요건을 충족하는 자"})["pm_name"] is None
    for t in ("사업 책임자(PM) 김하늘\n1. 사업 이해", "사업책임자(PM) | 홍길동 | 수석", "PM 김민준 책임", "사업 책임자: 이서연, 부책임자: 박지훈"):
        got = rules.auto_targets({"proposal_text": t})["pm_name"]
        assert got and got["value"] in ("김하늘", "홍길동", "김민준", "이서연"), (t, got)
    # 10. 지원 님 재리뷰 3(구현기록 207): 줄바꿈·표 칸 끝에 온 요건 제목은 이름 아님, 첫 후보가 걸러지면 뒤의 진짜 이름을 고름
    assert rules.auto_targets({"proposal_text": "사업 책임자(PM) 자격\n요건을 충족하는 자"})["pm_name"] is None
    assert rules.auto_targets({"proposal_text": "사업 책임자(PM) | 자격 | 제출 서류"})["pm_name"] is None
    got = rules.auto_targets({"proposal_text": "사업 책임자(PM) 자격\n사업 책임자(PM) 김하늘"})["pm_name"]
    assert got and got["value"] == "김하늘", got
    # 11. 지원 님 재리뷰 4(구현기록 208): 성씨 글자로 시작하는 PM 문단 낱말("권한"·"부재")은 이름 아님, 다음 줄의 진짜 이름을 고름
    for t in ("사업 책임자(PM) 권한\n사업 책임자(PM) 김하늘", "사업 책임자(PM) 부재\n사업 책임자(PM) 김하늘",
              "사업 책임자(PM) | 권한 | 범위\n사업 책임자(PM) | 김하늘 | 수석"):
        got = rules.auto_targets({"proposal_text": t})["pm_name"]
        assert got and got["value"] == "김하늘", (t, got)
    for t in ("사업 책임자(PM) 권한", "사업 책임자(PM) 부재 시 대리인 지정", "사업 책임자(PM) | 공석 |"):
        assert rules.auto_targets({"proposal_text": t})["pm_name"] is None, t
    # 12. 지원 님 재리뷰 5(구현기록 210): 문단 제목 "PM 인수인계"·"PM 현장투입" 뒤에 역할+이름이 있으면 그 이름 /
    #     약한 근거만 있으면 칸 구분·직함이 있을 때만 / 서로 다른 센 근거 둘이면 확정 안 함
    for t in ("PM 인수인계\n사업 책임자(PM) 김하늘", "PM 현장투입\n사업 책임자(PM) 김하늘"):
        got = rules.auto_targets({"proposal_text": t})["pm_name"]
        assert got and got["value"] == "김하늘", (t, got)
    r = {c["id"]: c for c in rules.check_all({"proposal_text": "PM 인수인계\n사업 책임자(PM) 김하늘", "presenter_name": "김하늘"}, [], 200)["checks"]}
    assert r["RC1"]["status"] == rules.ST_CLEAR, r["RC1"]
    assert rules.auto_targets({"proposal_text": "PM 인수인계 계획"})["pm_name"] is None
    assert rules.auto_targets({"proposal_text": "PM 현장투입"})["pm_name"] is None
    assert rules.auto_targets({"proposal_text": "PM: 김하늘"})["pm_name"]["value"] == "김하늘"
    assert rules.auto_targets({"proposal_text": "PM 김민준 책임"})["pm_name"]["value"] == "김민준"
    assert rules.auto_targets({"proposal_text": "사업 책임자(PM) 김하늘\n총괄 책임자 박서준"})["pm_name"] is None
    assert rules.auto_targets({"proposal_text": "사업 책임자(PM) 남궁민수\n"})["pm_name"]["value"] == "남궁민수"
    print("자동 후보 시험 통과 12/12")


if __name__ == "__main__":
    main()
