"""메시지 자동 추출의 지어낸 숫자·기한 거르기 시험 (구현기록 128, 핵심메시지 S6 ①). 실제 LLM을 부르지 않는다.

무엇을
  ① made_up_numbers: 근거 장(슬라이드 글자 + 그 장 대본)에 없는 숫자·기한만 잡고, crosscheck 규칙(단위 묶기·한자어·고유어 수·
     어림 ±5%)으로 같은 값은 통과시키는지 — 오탐 사례 위주
  ② extract 안에서: 지어낸 숫자 메시지는 dropped에 "자료에 없는 숫자 …"로 남고, 다시 묻기 입력에 그 이유가 들어가며,
     다른 장에만 있는 숫자는 근거 장에 없으니 버리는지
입력: 이 파일이 만든 가상 한빛시 슬라이드 문장 + 가짜 call_llm
판정: 아래 assert 모두 통과
실행: .venv/bin/python tools/test_extract_numbers.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm, messages  # noqa: E402

made = messages.made_up_numbers


def unit_cases():
    # 잡아야 함 (지어낸 숫자·기한)
    bad = [
        ("착수 3개월 안에 MVP를 시연한다", "6개월, 세 단계로 운영합니다", ["3개월"]),
        ("반복 문의의 80%를 AI가 맡는다", "반복 문의 62%를 AI가 맡습니다", ["80%"]),
        ("12월까지 전 부서로 확대한다", "6월 시범 운영, 이후 전 부서 확대", ["12월"]),
        ("3분기 안에 정식 개통한다", "2분기 시범 개통", ["3분기"]),
        ("약 300통의 전화를 줄인다", "하루 370통 감소", ["300통"]),  # 어림이어도 ±5% 밖
        ("상담 대기 시간을 2분으로 줄인다", "대기 시간 7분 → 3분 이내", ["2분"]),
    ]
    for msg, ev, want in bad:
        got = made(msg, ev)
        assert got == want, (msg, ev, got)
    print(f"① 잡음 {len(bad)}개: 3개월(자료 6개월)·80%·12월·3분기·약 300통(370통)·2분")
    # 통과해야 함 (같은 값 — 오탐 주의)
    ok = [
        ("착수 3개월 안에 시범 운영을 마친다", "3~4개월 | 민원여권과 한 곳 시범 운영"),  # 범위 앞 숫자
        ("하루 1200통의 전화를 처리한다", "하루 전화 상담 건수 | 1,200건"),  # 통 = 건, 쉼표
        ("여섯 달 안에 세 단계를 마친다", "6개월, 세 단계로 운영합니다"),  # 고유어 수 + 달 = 6개월
        ("정답률 구십 퍼센트를 넘긴다", "정답률 90% 이상"),  # 한자어 수 + 퍼센트
        ("반복 문의 약 60%를 AI가 맡는다", "그중 62%가 반복 문의입니다"),  # 어림 ±5%
        ("세 곳의 창구를 하나로 묶는다", "전화·누리집·메신저 창구 통합"),  # 곳·개는 보지 않음(ENUM_UNITS)
        ("한 곳에서 시범 운영한다", "민원여권과에서 시범 운영"),  # 값 1은 보지 않음
        ("모든 통화를 100% 기록한다", "통화 기록"),  # 100%는 보지 않음
        ("상담사가 수십 번 반복하던 답을 맡는다", "같은 답을 반복합니다"),  # 어림수는 숫자로 안 읽음
        ("월요일마다 정답률을 점검한다", "매주 정답률 점검"),  # 요일은 기한 아님
        ("6월까지 시범을 마친다", "2026년 6월 시범 종료"),
        ("3분기 안에 개통한다", "3분기 정식 개통"),  # '3분'(시간)으로 따로 읽지 않음
    ]
    for msg, ev in ok:
        got = made(msg, ev)
        assert got == [], (msg, ev, got)
    print(f"① 통과 {len(ok)}개: 범위 3~4개월·통=건·여섯 달·구십 퍼센트·약 60%(62%)·세 곳·한 곳·100%·수십·월요일·6월·3분기")


SLIDES = [
    {"n": 1, "text": "한빛시 AI 민원 안내 서비스"},
    {"n": 2, "text": "6개월, 세 단계로 운영합니다\n반복 문의 62%를 AI 상담이 맡습니다"},
    {"n": 3, "text": "하루 전화 370통 감소\n상담사 업무 부담 완화"},
]
SCRIPT = "[슬라이드 3]\n상담사는 대기 시간 7분을 3분 이내로 줄입니다."


def M(text, slide, quote):
    return {"text": text, "slide": slide, "quote": quote, "why": "약속"}


def extract_cases():
    calls = []
    first = [
        M("6개월 세 단계로 운영한다", 2, "6개월, 세 단계로 운영합니다"),  # 남음
        M("AI 상담이 반복 문의를 3개월 단계로 운영한다", 2, "6개월, 세 단계로 운영합니다"),  # 낱말 비율은 통과(0.86), 지어낸 기한 → 버림
        M("하루 전화 370통 감소, 상담사 부담 완화", 3, "하루 전화 370통 감소"),  # 남음
        M("반복 문의 62% AI 상담으로 370통", 2, "반복 문의 62%를 AI 상담이 맡습니다"),  # 낱말 비율 통과, 370통은 근거 장(2장)에 없음 → 버림
    ]
    second = [M("대기 시간 7분을 3분 이내로 줄인다", 3, "대기 시간 7분을 3분 이내로")]  # 대본에 있는 숫자 → 남음

    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        calls.append(user)
        return {"messages": first if len(calls) == 1 else second}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        r = messages.extract(SLIDES, SCRIPT, n=(3, 5))
    finally:
        llm.call_llm = orig
    texts = [m["text"] for m in r["messages"]]
    reasons = {d["text"]: d["reason"] for d in r["dropped"]}
    assert "AI 상담이 반복 문의를 3개월 단계로 운영한다" not in texts
    assert reasons["AI 상담이 반복 문의를 3개월 단계로 운영한다"] == "자료에 없는 숫자 3개월", reasons
    assert reasons["반복 문의 62% AI 상담으로 370통"] == "자료에 없는 숫자 370통", reasons
    assert len(calls) == 2 and "자료에 없는 숫자 3개월" in calls[1], "다시 묻기 입력에 버린 이유가 들어감"
    assert texts == ["6개월 세 단계로 운영한다", "하루 전화 370통 감소, 상담사 부담 완화", "대기 시간 7분을 3분 이내로 줄인다"], texts
    print("② 통과: 지어낸 3개월·다른 장에만 있는 370통 버림(이유 남김), 대본에 있는 7분·3분 통과, 다시 묻기에 이유 전달")


if __name__ == "__main__":
    unit_cases()
    extract_cases()
    print("모두 통과")
