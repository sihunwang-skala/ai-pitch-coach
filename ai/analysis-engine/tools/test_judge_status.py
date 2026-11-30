"""숫자·용어 판정 상태 시험 (구현기록 130·131: T4 ②③ 숫자 상식·고쳐 말함, T8 판정 불가, QM1 ① 질문 재료). LLM 없이 돈다.

무엇을: ① 숫자 상식 검사 — 셈 대상 낱말 뒤 기간 단위("질문 300개월")는 "틀림" 대신 "확인해 보세요",
           제안서 값과 소리가 비슷한 값("삼백" ↔ "사백")도 "확인해 보세요"
        ② 고쳐 말함 — 같은 문장에서 같은 종류 숫자 둘을 바로 이어 말하면("2시간 24시간", "2분이 2시간씩") 앞 값(철회한 값)만
           "고쳐 말함 — 확인해 보세요". "1년 6개월"처럼 큰 → 작은 단위로 나눠 말한 것은 아님.
           고친 뒤 값은 문서와 그대로 대조: 제안서 370통에 "200통, 아니 300통"이면 300통은 틀림 → 질문 재료에 남고,
           "200통, 아니 370통"이면 질문 재료 없음 (PR #126 리뷰 2, 구현기록 167)
        ③ 판정 불가 — 숫자 단어 확신값 < 0.70 이고 ①이 걸리면 "판정 불가 — 사람 확인". 확신값만 낮으면 그대로 "틀림"
        ④ 용어 — 다른 이름 단어의 확신값이 낮으면 "판정 불가", 높으면 "다른 이름". 예전 칸(used·variants) 그대로
        ⑤ 질문 재료 — 제안서와 다른 숫자("틀림")가 재료에 들어가고, 보류한 숫자는 안 들어감. 데모 "300통 ↔ 370통"은 계속 "틀림"
입력: 이 파일이 만든 가상 한빛시 문장(11/27 촬영 대본·녹화05·06의 문장 꼴), 가짜 단어 확신값, 가짜 call_llm. 실제 자료 없음
판정: 아래 assert 모두 통과
실행: .venv/bin/python tools/test_judge_status.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck as C, llm, pipeline  # noqa: E402

PROPOSAL = ("하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)\n"
            "1~2개월 | 자주 묻는 질문 300개와 근거 문서 정리\n"
            "상담 인력 400명이 함께 씁니다.\n"
            "평일 오후 대기 시간 | 7분 | 3분 이내")
RFP = "민원 안내는 24시간 운영해야 한다."


def sent(text, start=0.0, end=8.0):
    return {"start": start, "end": end, "text": text}


def words_of(text, start=0.0, end=8.0, low=None, low_prob=0.5):
    """문장을 빈칸으로 나눠 가짜 단어 목록을 만든다. low에 든 글자를 포함한 단어만 확신값 low_prob, 나머지 0.95."""
    ws = text.split()
    step = (end - start) / len(ws)
    return [{"start": start + i * step, "end": start + (i + 1) * step, "word": w,
             "prob": low_prob if low and low in w else 0.95} for i, w in enumerate(ws)]


def check(text, low=None, low_prob=0.5, with_words=True):
    s = sent(text)
    w = words_of(text, low=low, low_prob=low_prob) if with_words else None
    return C.check_numbers([s], PROPOSAL, RFP, words=w)["mismatches"]


def numbers():
    # ① 숫자 상식 검사: 녹화06 "질문과 300개월" (확신값 0.735 — 기준보다 높아 판정 불가는 아님)
    for text in ("첫 두 달은 자주 묻는 질문과 300개월 근거 문서를 정리합니다.",
                 "첫 두 달은 자주 묻는 질문 300개월 근거 문서를 정리합니다."):
        m = check(text, low="300개월", low_prob=0.735)
        assert [x["kind"] for x in m] == [C.ST_CHECK], m
        assert m[0]["base_kind"] == C.ST_WRONG and m[0]["status"] == C.ST_CHECK and "질문" in m[0]["checks"][0], m
        assert m[0]["prob"] == 0.735
    print("① 통과: '질문(과) 300개월' → 확인해 보세요 —", m[0]["checks"][0])
    # 소리가 비슷한 값: 300명 "삼백" ↔ 제안서 400명 "사백"
    m = check("상담 인력 300명이 함께 씁니다.")
    assert [x["kind"] for x in m] == [C.ST_CHECK] and "사백" in m[0]["checks"][0], m
    print("   소리 비슷: '300명'(삼백) ↔ 제안서 400명(사백) → 확인해 보세요")
    # 데모 숫자는 계속 틀림 (삼백 ↔ 삼백칠십은 글자 수가 달라 소리 비슷 아님), 52%(오십이) ↔ 62%(육십이)도 아님
    m = check("반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다.")
    assert [(x["said"], x["kind"]) for x in m] == [("300통", C.ST_WRONG)] and m[0]["checks"] == [], m
    assert C._sound_alike_value(52, 62) is None and C._sound_alike_value(300, 370) is None
    print("   데모 '300통' ↔ 370통 → 틀림 그대로")

    # ② 고쳐 말함: 녹화05 "2시간 24시간"(RFP 24시간) · "매주 2분이 2시간씩"(제안서 대기 7분과 짝지어짐)
    m = check("밤낮 없이 바로 답할 수 있는 2시간 24시간 안내 서비스로 운영합니다.")
    assert [(x["said"], x["kind"], x["base_kind"]) for x in m] == [("2시간", C.ST_CORRECTED, C.ST_RFP)], m
    # (녹화05 문장 앞의 "상담사 2분의"는 뺌 — 이 시험의 제안서 "상담 인력 400명"과 짝지어져 고쳐 말함과 상관없는 틀림이 섞임)
    m = check("검토 시간을 매주 2분이 2시간씩만 내어주시면 대기 시간이 줄어듭니다.")
    assert [(x["said"], x["kind"]) for x in m] == [("2분", C.ST_CORRECTED)], m
    print("② 통과: '2시간 24시간'·'2분이 2시간씩' → 고쳐 말함 —", m[0]["checks"][0])
    nums = C._said_numbers("사업 기간은 1년 6개월 동안입니다")
    assert C._correction("사업 기간은 1년 6개월 동안입니다", nums, 0) is None
    nums = C._said_numbers("1단계 3개월, 2단계 6개월")
    assert C._correction("1단계 3개월, 2단계 6개월", nums, 0) is None
    print("   '1년 6개월'(나눠 말함)·'1단계 3개월, 2단계 6개월'(사이에 낱말)은 고쳐 말함 아님")

    # ③ 판정 불가: 확신값 낮음 + 상식 검사 / 소리 비교
    m = check("첫 두 달은 자주 묻는 질문 300개월 근거 문서를 정리합니다.", low="300개월", low_prob=0.41)
    assert [x["kind"] for x in m] == [C.ST_UNSURE] and m[0]["prob"] == 0.41, m
    m = check("상담 인력 300명이 함께 씁니다.", low="300명", low_prob=0.6)
    assert [x["kind"] for x in m] == [C.ST_UNSURE], m
    # 확신값만 낮고 상식·소리 검사는 안 걸림 → 그대로 틀림 (확신값 단독으로는 상태를 안 바꿈, 기준 0.70 [설계값])
    m = check("반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다.", low="300통", low_prob=0.3)
    assert [x["kind"] for x in m] == [C.ST_WRONG], m
    # 단어가 없으면(SRT·옛 호출) 확신값을 몰라 판정 불가가 되지 않음
    m = check("첫 두 달은 자주 묻는 질문 300개월 근거 문서를 정리합니다.", with_words=False)
    assert [x["kind"] for x in m] == [C.ST_CHECK] and m[0]["prob"] is None, m
    assert C.number_status(C.ST_WRONG, 0.69, odd="x") == C.ST_UNSURE and C.number_status(C.ST_WRONG, 0.70, odd="x") == C.ST_CHECK
    print("③ 통과: 확신값 0.41·0.6 + 상식/소리 → 판정 불가, 0.3 + 아무 검사 안 걸림 → 틀림, 단어 없음 → 확인해 보세요, 0.69/0.70 경계")


def terms():
    """④ 용어 판정 상태. 가짜 call_llm이 '민원봇'을 다른 이름으로 낸다."""
    text = "저희 민원봇은 밤낮 없이 바로 답합니다."
    s = [sent(text)]

    def run(prob):
        def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
            return {"terms": [{"term": "AI 민원 안내 서비스", "variants": [{"name": "민원봇", "quote": "저희 민원봇은 밤낮 없이"}]}]}
        orig = llm.call_llm
        llm.call_llm = fake
        try:
            return C.check_terms(s, ["AI 민원 안내 서비스"], warn=[], words=words_of(text, low="민원봇", low_prob=prob))["terms"][0]
        finally:
            llm.call_llm = orig
    r = run(0.45)
    assert r["used"] is False and r["status"] == C.ST_UNSURE and r["variants"][0]["status"] == C.ST_UNSURE, r
    assert r["variants"][0]["prob"] == 0.45 and set(r["variants"][0]) >= {"name", "quote", "t"}
    r = run(0.92)
    assert r["status"] == C.TERM_NOT_USED and r["variants"][0]["status"] == C.TERM_VARIANT, r
    print("④ 통과: 다른 이름 '민원봇' 확신값 0.45 → 판정 불가(용어도), 0.92 → 다른 이름·안 씀. 예전 칸 그대로")


def materials():
    """⑤ 질문 재료 (QM1 ①). 실제 check_numbers 결과로 만든다"""
    texts = ["반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다.",      # 틀림
             "첫 두 달은 자주 묻는 질문 300개월 근거 문서를 정리합니다.",              # 확인해 보세요
             "밤낮 없이 바로 답할 수 있는 2시간 24시간 안내 서비스로 운영합니다.",       # 고쳐 말함
             "상담 인력 300명이 함께 씁니다.",                                       # 판정 불가 (확신값 0.5)
             "민원 안내는 12시간 운영합니다."]                                        # 질문 나올 수 있음 (RFP 24시간)
    ss = [sent(t, i * 10.0 + 200, i * 10.0 + 208) for i, t in enumerate(texts)]
    ws = sum((words_of(t, i * 10.0 + 200, i * 10.0 + 208, low="300명") for i, t in enumerate(texts)), [])
    cross = C.check_numbers(ss, PROPOSAL, RFP, words=ws)
    kinds = [(x["said"], x["kind"]) for x in cross["mismatches"]]
    assert kinds == [("300통", C.ST_WRONG), ("300개월", C.ST_CHECK), ("2시간", C.ST_CORRECTED),
                     ("300명", C.ST_UNSURE), ("12시간", C.ST_RFP)], kinds
    m = pipeline.coach_materials({}, None, cross)
    assert len(m) == 2, m
    assert "370통" in m[0] and "'300통'" in m[0] and "3분 20초" in m[0] and m[0].startswith("제안서"), m[0]
    assert "12시간" in m[1] and "RFP" in m[1], m[1]
    assert not any("300개월" in x or "'2시간'" in x or "300명" in x for x in m), m
    print("⑤ 통과: 재료 =", m)
    # 제안서가 없을 때(우리 문서 = 발표 자료·스크립트)는 그 이름으로
    cross["ours"] = "발표 자료·스크립트"
    assert pipeline.coach_materials({}, None, cross)[0].startswith("발표 자료·스크립트"), cross
    # 예전 리포트(상태 칸 없음, kind 두 값뿐)도 그대로 재료가 된다
    old = {"mismatches": [{"t": 10.0, "said": "300통", "kind": "틀림", "source": "제안서", "doc": "하루 370통 감소",
                           "doc_frag": "370통"}]}
    assert len(pipeline.coach_materials({}, None, old)) == 1
    print("   우리 문서 이름 따라감, 예전 리포트 칸으로도 재료 생김")


def corrected_final():
    """② 뒤: 고쳐 말한 최종 값은 문서와 다시 대조한다 (PR #126 리뷰 2, 구현기록 167)."""
    doc = "하루 처리량은 370통입니다."
    cross = C.check_numbers([sent("하루 처리량은 200통, 아니 300통입니다.", 30.0, 36.0)], doc)
    kinds = [(x["said"], x["kind"]) for x in cross["mismatches"]]
    assert kinds == [("200통", C.ST_CORRECTED), ("300통", C.ST_WRONG)], kinds
    m = pipeline.coach_materials({}, None, cross)
    assert len(m) == 1 and "'300통'" in m[0] and "370통" in m[0] and "200통" not in m[0], m
    cross = C.check_numbers([sent("하루 처리량은 200통, 아니 370통입니다.", 30.0, 36.0)], doc)
    kinds = [(x["said"], x["kind"]) for x in cross["mismatches"]]
    assert kinds == [("200통", C.ST_CORRECTED)], kinds
    assert pipeline.coach_materials({}, None, cross) == [], cross
    print("②' 통과: '200통, 아니 300통' → 200통만 고쳐 말함, 300통 틀림 → 재료 =", m[0])
    print("    '200통, 아니 370통' → 최종 값이 맞아 재료 없음")


if __name__ == "__main__":
    numbers()
    corrected_final()
    terms()
    materials()
    print("모두 통과")
