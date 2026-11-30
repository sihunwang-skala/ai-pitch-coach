"""메시지 품질 경고(핵심메시지 S9, 구현기록 156) 시험. 규칙 코드만, LLM 안 부름.

무엇을
  1. 사전: analysis/cliches_ko.txt가 정확히 100개, 겹치는 줄 없음
  2. 경고가 나와야 하는 메시지(가상 한빛시 꼴) → 기대한 code가 나옴
  3. 경고가 나오면 안 되는 메시지(데모 메시지 꼴: 숫자·기준·혜택 먼저) → 경고 없음
  4. 장 제목 흐름: 목차 낱말뿐인 덱 → 경고, 주장형 제목 덱 → 없음, 제목 3개 미만 → None
  5. for_messages: 발표 건 글(slides_text·script_text)에서 근거 장을 찾아 no_evidence를 판단, 경고 수·제목 흐름 칸
판정: assert 모두 통과
실행: .venv/bin/python tools/test_msg_quality.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import msgquality as Q  # noqa: E402


def codes(text, ev=None):
    return sorted(w["code"] for w in Q.check_message(text, ev))


def t1_dictionary():
    c = Q.cliches()
    assert len(c) == 100, len(c)
    assert len({k for _, k in c}) == 100, "띄어쓰기를 뺀 문구가 겹침"
    print("1 통과: 상투 문구 100개, 겹침 없음")


BAD = [
    ("한빛시 민원 응대를 하나의 창구로 모으고 상담 기록을 모두 남기며 담당 부서 연결 시간도 크게 줄이는 통합 플랫폼을 구축합니다", ["long", "two_claims"]),
    ("한빛시 민원 응대를 하나의 창구로 모읍니다. 그리고 상담 기록도 남깁니다", ["two_claims"]),
    ("AI 상담을 도입해 하루 전화 370통을 줄입니다", ["means_first"]),
    ("정답률 90에 못 미치는 항목은 확대하지 않습니다", ["bare_number"]),
    ("민원 처리 시간을 30% 단축합니다", ["no_baseline"]),
    ("고객 중심의 최고의 서비스로 효율성 극대화를 이룹니다", ["cliche", "no_evidence"]),
]
GOOD = [
    "하루 전화 1,200통 중 370통을 AI 상담이 대신 받습니다",
    "대기 시간을 7분에서 3분 안쪽으로 줄입니다",
    "전화·누리집·메신저 세 곳에서 같은 답을 드립니다",
    "2026년 6월까지 3단계로 나눠 엽니다",
    "정답률 90%에 못 미치는 항목은 확대하지 않습니다",
]


def t2_bad():
    for text, want in BAD:
        ev = "고객 서비스 개편" if "cliche" in want else None
        got = codes(text, ev)
        assert all(w in got for w in want), (text, got, want)
    hit = Q.check_message("고객 중심의 최고의 서비스로 효율성 극대화를 이룹니다")
    t = next(w["text"] for w in hit if w["code"] == "cliche")
    assert "효율성 극대화" in t and "“극대화”" not in t, t  # 긴 문구에 든 짧은 문구는 한 번만
    assert all(w["status"] == "확인해 보세요" for w in hit)
    print(f"2 통과: 경고가 나와야 하는 {len(BAD)}개 모두 기대 code")


def t3_good():
    for text in GOOD:
        got = codes(text, "하루 1,200통, 실적 3건")
        assert got == [], (text, got)
    print(f"3 통과: 좋은 메시지 {len(GOOD)}개 경고 없음")


def t4_titles():
    r = Q.check_titles(["표지", "목차", "사업 이해", "추진 전략", "기술 방안", "기대 효과", "감사합니다"])
    assert r and not r["ok"] and r["checked"] == 4 and r["warning"]["code"] == "title_flow", r
    r2 = Q.check_titles(["표지", "하루 전화 370통을 줄입니다", "대기 7분을 3분으로 줄입니다", "세 곳에서 같은 답을 드립니다", "추진 일정"])
    assert r2["ok"] and r2["warning"] is None, r2
    assert Q.check_titles(["표지", "개요", "결론"]) is None
    print("4 통과: 목차 낱말뿐인 덱 경고, 주장형 덱 없음, 제목 부족 None")


def t5_for_messages():
    slides = "[슬라이드 1]\n표지\n\n[슬라이드 2]\n최고의 상담\n고객 감동\n\n[슬라이드 3]\n하루 1,200통 중 370통 감소\n시범 운영 실적"
    msgs = [{"id": "M1", "text": "가장 빠른 상담으로 민원을 줄입니다", "slide": 2},
            {"id": "M2", "text": "가장 빠른 상담으로 민원을 줄입니다", "slide": 3},
            {"id": "M3", "text": "하루 전화 370통을 줄입니다"}]
    r = Q.for_messages(msgs, slides, "[슬라이드 2]\n저희 상담은 빠릅니다")
    by = {m["id"]: [w["code"] for w in m["warnings"]] for m in r["messages"]}
    assert "no_evidence" in by["M1"] and "no_evidence" not in by["M2"] and by["M3"] == [], by
    assert r["warned"] == 1 and r["status"] == "확인해 보세요" and r["title_flow"] is None, r
    assert Q.for_messages([], "", "") is None
    print("5 통과: 근거 장 증거 유무로 no_evidence, 경고 메시지 수 1")


if __name__ == "__main__":
    for f in (t1_dictionary, t2_bad, t3_good, t4_titles, t5_for_messages):
        f()
    print("모두 통과 (5개)")
