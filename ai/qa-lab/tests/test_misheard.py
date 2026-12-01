"""A word that only sounds different is the transcription's mistake: not asked about. Figures and real differences still are. Made-up names."""
from qa_lab.core.live_questions import Pool
from qa_lab.core.misheard import Vocabulary, sounds_like

DOCS = "달빛시 민원 창구를 운영합니다. 달빛시 전산실 내부 서버에서 처리합니다. 상담사 두 명이 검토합니다. 상담사 교육을 진행합니다. 주강사와 보조강사를 둡니다. 보조강사 교육을 합니다."

def test_only_words_that_sound_alike_count_as_misheard():
    v = Vocabulary(DOCS)
    for heard in ("달비치", "달비씨"): assert v.misheard(f"{heard}에서 운영합니다") == {heard: "달빛시"}, heard
    for fine in ("달빛시의 창구", "주강사를 늘립니다", "외부 클라우드 서버에서", "상담원이 받습니다만", "교육생에게 안내합니다"):
        assert "달빛시" not in v.misheard(fine).values() and not {"클라우드", "교육생"} & set(v.misheard(fine)), fine
    assert not sounds_like("보조강사", "주강사") and not sounds_like("내부", "외부")

def test_ordinary_wording_is_never_taken_for_a_mishearing():
    docs = "근거를 연결한 자료입니다. 근거를 연결한 문서입니다. 답변하는 창구입니다. 답변하는 방식입니다."
    v = Vocabulary(docs)
    assert v.misheard("모든 질문에 근거를 연결할 계획이고 답변하겠다는 약속입니다") == {}
    q = "모든 질문에 근거를 연결할 인력은 어떻게 산정했으며 연결한 근거는 누가 확인합니까?"
    assert v.clean_question(q, "근거를 모두 연결합니다") == q                        # not in the transcript: never judged

def test_a_question_about_the_mishearing_is_dropped_and_a_figure_question_gets_the_right_spelling():
    v = Vocabulary(DOCS)
    said = "달비치 민원 창구를 운영합니다"
    assert v.clean_question("발표에서는 달비치라고 하셨는데 제안서의 달빛시와 어느 쪽이 맞습니까?", said) == ""
    assert v.clean_question("달비치 창구는 언제부터 운영하십니까?", said) == "달빛시 창구는 언제부터 운영하십니까?"
    got = v.clean_question("달비치 상담사는 6명이라 하셨는데 달빛시 제안서에는 2명입니다. 어느 쪽입니까?", said)
    assert got.startswith("달빛시 상담사는 6명") and "달비치" not in got

def test_the_pool_keeps_real_differences_and_drops_the_spelling_one():
    talk = "달비치 민원 창구를 운영합니다. 상담사 여섯 명이 검토합니다."
    pool = Pool([], "", DOCS, talk)
    def add(question, kind="불일치"): return pool.add({"questions": [{"kind": kind, "talk_quote": talk.split(". ")[0], "proposal_quote": "달빛시 민원 창구를 운영합니다.", "question": question}]}, 0.0, "검수")
    assert add("발표의 달비치와 제안서의 달빛시 가운데 어느 이름이 맞습니까?") == 0 and "받아쓰기" in pool.rejected[-1]["why"]
    assert add("발표에서는 상담사 6명, 제안서에서는 2명인데 어느 쪽이 맞습니까?") == 1
