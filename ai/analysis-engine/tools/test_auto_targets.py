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
    print("자동 후보 시험 통과 4/4")


if __name__ == "__main__":
    main()
