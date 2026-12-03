"""Repair of wrongly heard words in an answer: only clear recognition errors, never a number or a negation, raw text always kept."""
import asyncio
import pytest
from qa_lab.core import stt_fix as F
from qa_lab.core import qa_report as R

RAW = "근거가 없으면 비슷하지 않고 삼단계에 연결하겠습니다. 상담사 두 명이 매주 두 시간 검토하고 점검률 90% 이상인 항목만 확대합니다."
GOOD = "근거가 없으면 추측하지 않고 상담사에게 연결하겠습니다. 상담사 두 명이 매주 두 시간 검토하고 정답률 90% 이상인 항목만 확대합니다."

@pytest.mark.parametrize(("heard", "proposed"), [
    ("30초", "30분"), ("6개월", "6년"), ("삼백 통", "삼천 통"),
    ("두 명", "세 명"), ("30%", "30%p"), ("-3도", "3도"),
    ("8GB", "8Gb"), ("30초 이내", "30초 이상"),
    ("아닙니다", "맞습니다"), ("가능합니다", "불가능합니다"),
    ("안 합니다", "합니다"), ("영하 3도", "영상 3도"),
    ("6분기", "6분"), ("30초", "30 초과"), ("오전 10시", "오후 10시"),
    ("삼십 그램", "삼십 킬로그램"), ("4 큐비트", "4 큐디트"),
    ("나흘", "사흘"), ("사흘", "3개월"), ("사흘째", "3일간"),
    ("닷새이내", "5일이상"), ("이틀간은", "3일간은"),
])
def test_a_change_cannot_rewrite_quantities_limits_or_polarity(heard, proposed):
    assert not F.safe_change(heard, proposed)

@pytest.mark.parametrize(("heard", "proposed"), [
    ("삼십 초", "30초"), ("세 명", "3명"), ("1,200 통", "1200통"),
    ("90퍼센트", "90%"), ("점검률 90%", "정답률 90%"),
    ("40퍼센트포인트", "40%p"), ("삼백", "300"),
    ("사흘", "3일"), ("3일", "사흘"), ("이틀간은", "2일간은"),
    ("사흘째입니다", "3일째입니다"), ("닷새이내", "5일이내"),
])
def test_equivalent_notation_and_term_repair_remain_available(heard, proposed):
    assert F.safe_change(heard, proposed)

def test_day_counts_are_not_extracted_from_compound_words():
    assert F._facts("초하루의 하루살이") == []
    assert F._facts("(하루), 여드레 이후, 열흘간") == [("1", "", "일"), ("8", "", "일"), ("10", "", "일")]


def test_report_grades_the_original_claim_and_only_the_safe_vocabulary_repair():
    raw = "한빛씨 상담 응답은 30초 안에 하고 삼백 통을 처리합니다. 기록은 나흘간 보관하고 연장은 불가능합니다."
    items = R.items_of([{"question": "상담 운영 계획은?", "answer": raw}])
    async def repair(system, user):
        return {"changes": [
            {"from": "한빛씨", "to": "한빛시"},
            {"from": "초 안에", "to": "분 안에"},  # the number is outside the edited span
            {"from": "삼백", "to": "삼천"},
            {"from": "나흘", "to": "사흘"},
            {"from": "불가능", "to": "가능"},
        ]}
    seen = []
    async def judge(system, user):
        seen.append(user.split("[답변]\n")[1])
        return {"verdict": "맞음", "quotes": []}
    async def run():
        await F.fix_all(repair, items, "", "한빛시")
        await R.grade_all(judge, items, lambda q: ("", "", "", ""))
    asyncio.run(run())
    expected = raw.replace("한빛씨", "한빛시")
    assert seen == [expected]
    view = R.build(items)["sets"][0]["items"][0]
    assert view["answer"] == raw and view["answer_fixed"] == expected

def test_previously_produced_bad_repair_is_neither_graded_nor_shown():
    raw = "응답 지연 목표는 30초입니다."
    item, = R.items_of([{"question": "목표가 무엇인가요?", "answer": raw}])
    item["answer_fixed"] = raw.replace("30초", "30분")
    seen = []
    async def ask(system, user):
        seen.append(user.split("[답변]\n")[1])
        return {"verdict": "맞음", "quotes": []}
    item["grade"] = asyncio.run(R.grade(ask, item, "", "", "", ""))
    assert seen == [raw]
    assert R.build([item])["sets"][0]["items"][0]["answer_fixed"] is None

def test_each_repair_is_checked_alone_numbers_negations_and_invented_text_never_get_through():
    assert F.safe_change("점검률", "정답률") and F.safe_change("삼단계에", "상담사에게") and F.safe_change("한빛씨", "한빛시")
    assert not F.safe_change("점검률 90%", "정답률 80%")                 # a number changed
    assert not F.safe_change("추측하지 않고", "추측하고")                  # a negation dropped
    assert not F.safe_change("삼단계에", "SFR-002에")                    # a new figure and Latin text
    assert not F.safe_change("정화소는", "정화소는 문서를 대조하는 상담사 담당자는")  # far longer: invented content
    out = F.apply_changes(RAW, [{"from": "비슷하지 않고 삼단계에", "to": "추측하지 않고 상담사에게"}, {"from": "점검률 90%", "to": "정답률 80%"}, {"from": "없는 구절", "to": "아무 말"}])
    assert out == RAW.replace("비슷하지 않고 삼단계에", "추측하지 않고 상담사에게") and "90%" in out          # the safe one applied, the others skipped

def test_the_repair_is_added_next_to_the_raw_text_and_a_failed_call_changes_nothing():
    item = {"question": "근거가 없을 때 어떻게 하십니까?", "answer": RAW}
    async def ask(system, user):
        assert "[받아쓴 글]" in user and "정답률" in user                       # the documents' own term is in front of the model
        return {"changes": [{"from": "비슷하지 않고 삼단계에", "to": "추측하지 않고 상담사에게"}, {"from": "점검률", "to": "정답률"}], "uncertain": ["삼단계에"]}
    asyncio.run(F.fix_answer(ask, item, "근거가 없으면 상담사에게 연결합니다. 정답률 90% 이상인 항목만 확대합니다.", ["정답률", "상담사"]))
    assert item["answer"] == RAW and item["answer_fixed"] == GOOD and item["stt_uncertain"] == ["삼단계에"]
    broken = {"question": "q", "answer": RAW}
    async def down(system, user): raise RuntimeError("down")
    asyncio.run(F.fix_answer(down, broken, "", [])); assert "answer_fixed" not in broken
    unsafe = {"question": "q", "answer": RAW}
    async def bad(system, user): return {"changes": [{"from": "점검률 90%", "to": "정답률 80%"}], "uncertain": []}
    asyncio.run(F.fix_answer(bad, unsafe, "", [])); assert "answer_fixed" not in unsafe

def test_grading_reads_the_repaired_text_and_is_told_which_parts_are_unsure_and_the_view_keeps_both():
    seen = {}
    async def ask(system, user):
        seen["user"] = user; return {"verdict": "맞음", "good": "좋아요.", "improve": "", "better_answer": "", "proposal_gap": "", "quotes": []}
    item = {"question": "근거가 없을 때?", "answer": RAW, "answer_fixed": GOOD, "stt_uncertain": ["삼단계에"], "evaluator": "business", "kind": "question", "source": "", "seconds": 5, "interrupted": None, "interrupt_kind": None, "unfinished": False, "stt_failed": False, "asked_at": None, "ended_at": None, "lens": None}
    item["grade"] = asyncio.run(R.grade(ask, item, "", "상담사에게 연결", "", ""))
    assert "추측하지 않고 상담사에게" in seen["user"] and "삼단계에" in seen["user"] and "감점하지 않는다" in seen["user"]
    view = R.build([item])["sets"][0]["items"][0]
    assert view["answer"] == RAW and view["answer_fixed"] == GOOD and view["stt_uncertain"] == ["삼단계에"]
