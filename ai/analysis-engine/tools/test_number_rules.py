"""숫자 대조 오탐 줄이기 + 메시지 속 숫자 확인 시험 (구현기록 114). LLM 없이 돈다.

무엇을: ① crosscheck.check_numbers가 11/27 녹화 6편에서 오탐을 낸 다섯 꼴(통/건, 수십, 약 N, 사람 '분', 다음 N달)을
           더는 '틀림'으로 내지 않고 ② 일부러 틀린 숫자(300통 ↔ 370통)는 여전히 잡는지
        ③ llm.judge_messages가 메시지의 숫자를 빼고 말한 인용(M5 '90%' 뺌)을 빠뜨림으로, 숫자를 한글로 말한 인용은
           전달로 보는지
입력: 이 파일이 만든 가상 한빛시 문장(11/27 촬영 대본의 문장 꼴), 가짜 call_llm. 실제 자료 없음
판정: 아래 assert 모두 통과
실행: .venv/bin/python tools/test_number_rules.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck, llm  # noqa: E402

PROPOSAL = ("한빛시 민원 콜센터에는 하루 평균 1,200건의 전화가 들어오고, 그중 62%(약 744건)가 답이 정해진 반복 문의입니다.\n"
            "하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)\n"
            "상담사는 같은 답을 하루에 두 번 이상 반복합니다.\n"
            "평일 오후 대기 시간 | 7분 | 3분 이내\n"
            "3~4개월 | 민원여권과 한 곳 시범 운영 | 정답률 90%")


def sents(*texts):
    return [{"start": float(i * 10), "end": float(i * 10 + 8), "text": t} for i, t in enumerate(texts)]


def flagged(text):
    out = crosscheck.check_numbers(sents(text), PROPOSAL, "")
    return [m["said"] for m in out["mismatches"]]


def numbers():
    # ① 오탐이던 꼴 → 틀림 없음
    ok_cases = {
        "통/건": "한빛시 민원 콜센터에는 하루 평균 1200통의 전화가 들어옵니다.",
        "수십": "상담사는 같은 답을 하루에 수십 번 반복하고 있습니다.",
        "약 N": "그중 약 60%가 답이 정해진 반복 문의입니다.",
        "사람 분": "상담사 2분의 검토 시간을 매주 내어 주십시오. 대기 시간은 지금 7분입니다.",
        "다음 N달": "다음 두 달은 민원여권과 한 곳에서 시범 운영을 합니다.",
    }
    for name, text in ok_cases.items():
        got = flagged(text)
        assert not got, (name, got)
        print(f"① 통과 ({name}): 틀림 없음")
    # ② 진짜 틀린 숫자는 그대로 잡는다 — 어림으로 말해도 5%를 넘으면 틀림
    assert flagged("반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다.") == ["300통"]
    assert flagged("반복 문의 절반을 AI가 맡으면 하루 약 300통의 전화 상담이 감소합니다.") == ["300통"]
    assert flagged("그중 52%가 답이 정해진 반복 문의입니다.") == ["52%"]
    print("② 통과: 300통(370통)·약 300통·52%(62%)는 틀림으로 잡음")
    # 어림수·사람 분 읽기 자체
    assert crosscheck.numbers_in("수십 번") == [] and crosscheck.numbers_in("몇백 명") == []
    assert crosscheck.numbers_in("상담사 2분")[0][1] == "명" and crosscheck.numbers_in("대기 7분")[0][1] == "분"
    print("   어림수 건너뜀, '상담사 2분' = 명, '대기 7분' = 분")
    # PR #111 리뷰 2~4: 띄어 쓴 어림수는 건너뛰고, 아라비아 숫자는 앞이 '수'여도 읽고, 뒤 낱말 첫 글자 '여'는 어림 아님
    assert crosscheck.numbers_in("몇 백 명") == [] and crosscheck.numbers_in("수 십 번") == []
    assert [x[0] for x in crosscheck.numbers_in("점수90점")] == [90.0]
    assert crosscheck.numbers_at("120명 여러분께")[0][3] is False and crosscheck.numbers_at("6개월 여정")[0][3] is False
    assert crosscheck.numbers_at("300통 정도")[0][3] is True and crosscheck.numbers_at("50여 명")[0][3] is True
    print("   리뷰 반영: '몇 백 명'·'수 십 번' 건너뜀, '점수90점' = 90, '120명 여러분'·'6개월 여정'은 어림 아님")


def mixed():
    """④ 섞인 표기·띄어 쓴 큰 수 읽기 (구현기록 129, T4 ①). 예전 값은 설계 문서 T4 ① 표: 100·100·7000·6000·3000·없음·없음"""
    want = {"3백 통": (300, "건"), "천 2백 통": (1200, "건"), "3천5백 명": (3500, "명"), "2만 7천 명": (27000, "명"),
            "만 육천 명": (16000, "명"), "만 삼천 명": (13000, "명"), "일 점 오 배": (1.5, "배"), "20인": (20, "명"),
            # 예전부터 맞던 것은 그대로
            "만육천 명": (16000, "명"), "천이백 통": (1200, "건"), "3천 명": (3000, "명"), "삼백 통": (300, "건"),
            "1,200건": (1200, "건"), "삼 점 오 배": (3.5, "배"), "1,200만 원": (12000000, "원"), "천만 원": (10000000, "원"),
            "천 이백 삼십 명": (1230, "명"), "상담원 20인 이상": (20, "명")}
    for text, (v, u) in want.items():
        got = crosscheck.numbers_in(text)
        assert len(got) == 1 and got[0][0] == v and got[0][1] == u, (text, got)
    print(f"④ 통과: 섞인 표기 {len(want)}개 모두 맞는 값 (3백 통 = 300, 2만 7천 명 = 27000, 일 점 오 배 = 1.5배, 20인 = 20명 …)")
    # 잘못 이어 읽지 않기: 조사 '만'을 1만으로, '인'이 든 낱말을 사람 수로, 자릿수 순서가 틀린 것을 숫자로
    assert [x[0] for x in crosscheck.numbers_in("이것만 3천 명")] == [3000.0]
    assert crosscheck.numbers_in("오인식 확인") == [] and crosscheck.numbers_in("백인") == []
    assert crosscheck.numbers_in("이 분야") == [] and crosscheck.numbers_in("수백 명") == []
    assert crosscheck.numbers_at("3백여 명")[0][3] is True
    print("   조사 '만'·'오인식'·'백인'·'이 분야'·'수백'은 숫자로 안 읽음, '3백여 명'은 어림")
    # 대조까지: 섞인 표기로 받아 적힌 데모 숫자도 틀림으로 잡고(설계 E1), 같은 값은 맞음으로
    assert flagged("반복 문의 절반을 AI가 맡으면 하루 3백 통의 전화 상담이 감소합니다.") == ["3백 통"]
    assert not flagged("한빛시 민원 콜센터에는 하루 평균 천 2백 통의 전화가 들어옵니다.")
    print("   대조: '3백 통'(제안서 370통) 틀림, '천 2백 통'(1,200건) 맞음")
    assert [crosscheck.sino_read(x) for x in (300, 400, 370, 1200, 16000, 10000)] == [
        "삼백", "사백", "삼백칠십", "천이백", "만육천", "만"]
    print("   sino_read: 300 삼백, 1200 천이백, 16000 만육천")


def judge(answer, transcript):
    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        return {"checks": [answer]}
    orig = llm.call_llm
    llm.call_llm = fake
    try:
        return llm.judge_messages(transcript, [MSG], "가상 발표", warn=[])["checks"][0]
    finally:
        llm.call_llm = orig


MSG = {"id": "M5", "text": "시범 운영에서 정답률 90%에 못 미치는 항목은 확대하지 않는다"}


def messages():
    # ③-1 숫자를 빼고 말함 → 빠뜨림 (녹화01 M5와 같은 꼴)
    t = sents("시범 기간에는 상담사 두 분이 AI의 답을 매주 검토합니다.", "시범 운영 결과가 기대에 못 미치는 항목은 확대하지 않습니다.")
    c = judge({"id": "M5", "pass": True, "quote": "시범 운영 결과가 기대에 못 미치는 항목은 확대하지 않습니다", "reason": "말함"}, t)
    assert not c["pass"] and "90%" in c["rejected"], c
    print("③-1 통과: '90%' 없이 말함 → 빠뜨림 —", c["rejected"])
    # ③-2 숫자를 한글로 말함 → 전달
    t = sents("시범 운영에서 정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다.")
    c = judge({"id": "M5", "pass": True, "quote": "정답률 구십 퍼센트에 못 미치는 항목은 확대하지 않습니다", "reason": "말함"}, t)
    assert c["pass"], c
    print("③-2 통과: '구십 퍼센트' = 90% → 전달")
    # ③-3 숫자를 인용 바로 다음 문장에서 말함 → 전달 (문맥 앞뒤 1문장)
    t = sents("못 미치는 항목은 넓히지 않겠습니다.", "기준은 정답률 90%입니다.")
    c = judge({"id": "M5", "pass": True, "quote": "못 미치는 항목은 넓히지 않겠습니다", "reason": "말함"}, t)
    assert c["pass"], c
    print("③-3 통과: 숫자를 다음 문장에서 말함 → 전달")
    assert llm.MIN_OVERLAP == 0.0
    print("③ 통과: 낱말 겹침 기준 0 (결정 104)")


if __name__ == "__main__":
    numbers()
    mixed()
    messages()
    print("모두 통과")
