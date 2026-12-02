"""[E5] 칸 나눔(|) 표의 구역 칸 읽기 시험 (구현기록 200). LLM 안 씀.

왜: docx 표를 글로 뽑으면 칸 합치기(rowspan)한 구역 칸이 첫 줄에만 붙고("정성적 평가 (65) | 사업 이해도 | 10 | …") 다음 줄은
    첫 칸이 빈다(" | 기술 방안 | 30 | …"). 예전에는 구역 배점 65를 항목 배점으로 읽고 이름이 한 칸씩 밀렸다(데모 한빛시 RFP 12/2).
무엇을
  1. 정성 4 · 정량 2 · 가격 1 항목을 이름·배점·종류 그대로, 합계 100 = 계 100 → trust True
  2. 구역 칸 없는 예전 모양(사업 이해도 | 15 | …)은 그대로 읽음
  3. 항목 하나를 빼서 합계가 안 맞으면 trust False(fail-closed 유지)
판정: assert 모두 통과 / 실행: .venv/bin/python tools/test_score_table_pipe.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import strategy  # noqa: E402

TABLE = """5. 평가 기준 (100점)
평가 구분 | 평가 항목 | 배점 | 주요 평가 내용
정성적 평가 (65) | 사업 이해도 | 10 | 현황·문제와 사업 목표 이해
 | 기술 방안 | 30 | 다채널 응대, 근거 표시, 오답 방지, 보안
 | 수행 계획 | 15 | 일정의 실현 가능성, 시범 운영과 확대 기준
 | 기대 효과 | 10 | 대기 시간·상담 건수 개선의 구체성
정량적 평가 (15) | 유사 사업 수행 실적 | 10 | 최근 3년 공공 AI 상담 구축 실적
 | 투입 인력 | 5 | 사업 책임자와 핵심 인력의 경력
입찰가격 (20) | 입찰가격 | 20 | 가격 평가 산식에 따름
합계 | 100 |
6. 제안 발표
제안 발표 15분"""

OLD = """5. 평가 기준 (기술 80점)
평가 항목 | 배점 | 주요 평가 내용
사업 이해도 | 15 | 현황·문제와 사업 목표 이해
기술 방안 | 30 | 다채널 응대, 근거 표시, 오답 방지, 보안
수행 계획 | 20 | 일정의 실현 가능성
기대 효과 | 15 | 대기 시간 개선의 구체성
6. 제안 발표"""


def main():
    st = strategy.score_table(TABLE)
    got = [(i["name"], i["points"], i["kind"]) for i in st["items"]]
    assert got == [("사업 이해도", 10.0, "정성"), ("기술 방안", 30.0, "정성"), ("수행 계획", 15.0, "정성"),
                   ("기대 효과", 10.0, "정성"), ("유사 사업 수행 실적", 10.0, "정량"), ("투입 인력", 5.0, "정량"),
                   ("입찰가격", 20.0, "가격")], got
    assert st["trust"] is True and st["sum_doc"] == 100.0, st["warnings"]
    old = strategy.score_table(OLD)
    assert [(i["name"], i["points"]) for i in old["items"]] == [("사업 이해도", 15.0), ("기술 방안", 30.0),
                                                                ("수행 계획", 20.0), ("기대 효과", 15.0)]
    cut = strategy.score_table(TABLE.replace(" | 투입 인력 | 5 | 사업 책임자와 핵심 인력의 경력\n", ""))
    assert cut["trust"] is False, "합계가 안 맞으면 믿지 않아야 함"
    print("칸 나눔 표 구역 칸 시험 통과 3/3")


if __name__ == "__main__":
    main()
