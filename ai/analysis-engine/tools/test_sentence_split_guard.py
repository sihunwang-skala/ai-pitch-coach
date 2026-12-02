"""숫자 대조(crosscheck)와 화면·말·문서 대조(slide_check)가 제안서를 같은 문장으로 나누는지 지키는 시험.

왜: 팀 앱(#238, ReportEvidenceReader)은 crosscheck.mismatches[].doc 와 slide_check findings[].proposal_ref.quote 가
    글자 그대로 같을 때만 화면 근거(영상 속 장표)를 숫자 대조 카드에 붙인다. 두 쪽 문장 나누기가 갈라지면 오류 없이 근거만
    조용히 사라진다 → 한쪽을 바꾸면 이 시험이 먼저 깨지게 한다 (12/2 #238 리뷰)
무엇을: 마침표·물음표 뒤 빈칸, 줄바꿈, 표 줄(" | "), 문장 앞뒤 빈칸이 섞인 제안서 글에서 숫자가 든 문장이 두 쪽에서 같다
실행: .venv/bin/python tools/test_sentence_split_guard.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck, slide_check  # noqa: E402

TEXT = ("기대 효과입니다. 하루 전화 상담은 약 830통으로 줄어 하루 370통이 감소합니다.  대기는 3분 이내로 줄입니까? 네.\n"
        "하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)\n\n"
        "   시범 운영은 1개 부서에서 4개월 합니다.   ")


def main():
    cc = {d["text"] for d in crosscheck.doc_sentences(TEXT, "제안서")}
    sc = {c.quote for c in slide_check._claims(TEXT)}
    assert sc <= cc, f"slide_check 문장이 crosscheck에 없음: {sorted(sc - cc)}"
    assert cc == sc, f"숫자 문장이 한쪽에만 있음: {sorted(cc ^ sc)}"
    print(f"문장 나누기 일치 {len(cc)}문장 — 통과")


if __name__ == "__main__":
    main()
