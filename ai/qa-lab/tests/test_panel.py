"""Six evaluator agents and the supervisor."""
import asyncio
from qa_lab.core import panel as P
from qa_lab.core.evaluators import ALL
from qa_lab.core.live_questions import LiveQuestions
from qa_lab.core.engine import QAEngine

PROP = "구축 기간은 8개월이며 단계별로 검수한다. 개인정보는 AES-256으로 암호화해 저장한다. 투입 인력은 총 7명이며 교육은 두 번 진행한다."

def make(seen: list, fail: str = ""):
    async def ask(system, user):
        if "진행자다" in system: return {"items": [{"n": 1, "key": "people"}, {"n": 2, "key": "nobody"}, {"n": 99, "key": "tech"}]}
        if "[평가위원]" not in system: return {}
        name = system.split("당신은 ")[-1].split("이다. 보는 것")[0]; seen.append(name)
        if fail and fail in name: raise RuntimeError("down")
        quote = {"보안": "개인정보는 AES-256으로 암호화해 저장한다", "인력": "투입 인력은 총 7명이며 교육은 두 번 진행한다"}.get(name[:2])
        if not quote: return {"questions": []}
        text = {"보안": "암호화 키가 유출되면 어떤 절차로 막으시겠습니까?", "인력": "교육 담당자가 갑자기 빠지면 일정은 누가 이어받습니까?"}[name[:2]]
        return {"questions": [{"kind": "위험대응", "question": text, "proposal_quote": quote, "lens": "정보보안"},
                              {"kind": "요건위반", "question": "이것은 틀린 점이라고 주장하는 질문입니까?", "proposal_quote": quote}]}
    return ask

def test_six_agents_each_make_their_own_questions_and_never_call_anything_wrong():
    seen: list = []; lq = LiveQuestions("", PROP, make(seen, fail="기술"), make(seen)); lq.panel = True
    asyncio.run(P.all_agents(lq))
    assert len(set(seen)) == 6                                                  # every agent was asked, one of them failing
    rows = lq.pool.live()
    assert {r["made_by"] for r in rows} == {"security", "people"} and all(r["evaluator"] == r["made_by"] for r in rows)
    assert not [r for r in rows if r["kind"] in P.WRONG_KINDS]
    assert {r["made_by"]: r.get("lens") for r in rows} == {"security": "정보보안", "people": None}          # a viewpoint of another agent is not taken

def test_the_supervisor_owns_the_shared_questions_and_the_words_decide_until_then():
    lq = LiveQuestions("", PROP, make([]), make([]))
    lq.pool.add({"questions": [{"kind": "핵심주장", "question": "단계별 검수는 어떤 방식으로 진행하나요?", "proposal_quote": "구축 기간은 8개월이며 단계별로 검수한다"},
                               {"kind": "위험대응", "question": "개인정보 암호화 키는 어떻게 관리하나요?", "proposal_quote": "개인정보는 AES-256으로 암호화해 저장한다"}]}, 0.0, "발표 전")
    a, b = lq.pool.live()
    assert P.owner_of(b) == "security"
    asyncio.run(P.supervise(lq))
    assert a["evaluator"] == "people" and "evaluator" not in b          # an unknown name is not taken

def test_one_examiner_does_not_take_over_but_rank_order_stays():
    rows = [{"id": i, "rank": r, "evaluator": e} for i, (r, e) in enumerate([(2, "tech"), (2, "tech"), (2, "tech"), (2, "price"), (3, "tech"), (3, "tech"), (3, "tech"), (4, "people")])]
    got = P.spread(rows)
    assert [x["id"] for x in got][:4] == [0, 1, 3, 2] and [x["rank"] for x in got] == sorted(x["rank"] for x in got) and len(got) == 8

def test_each_agent_has_its_own_brief():
    briefs = {P.brief(e.key) for e in ALL}
    assert len(briefs) == 6 and all(e.name in P.brief(e.key) for e in ALL)

def test_the_follow_up_is_written_from_the_asking_evaluators_viewpoint():
    seen = []
    class LLM:
        async def json(self, system, user, n=0): seen.append(system); return {}
    eng = QAEngine(LLM(), [], strategy="two_track", interjection="rule"); eng.reqs = []; eng.persona = P.brief("price")
    class Q: id = "q1"; text = "비용은 어떻게 산정했나요?"
    asyncio.run(eng._spec_gap(LLM(), "작년 단가를 기준으로 했습니다", Q()))
    assert "가격·구매 평가위원" in seen[0]

def test_the_tools_are_plain_code_and_return_only_what_is_there():
    prop = "- 개인정보는 AES-256으로 암호화해 저장한다.\n- 투입 인력은 총 7명이며 교육은 2회 진행한다.\n- 구축 기간은 8개월이다."
    got = P.find_sentences(prop, "people")
    assert got and "7명" in got[0] and not [x for x in got if "암호화" in x]
    assert {"7명", "2회"} <= set(P.figures_in(got)) and P.find_sentences("- 해당 없음.", "price") == []

def test_all_six_have_viewpoints_and_a_temper():
    assert set(P.LENSES) == set(P.TEMPER) == {e.key for e in ALL}
