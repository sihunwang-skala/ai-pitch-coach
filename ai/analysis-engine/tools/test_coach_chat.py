"""AI 코치 대화창(POST /api/reports/{sid}/ask, analysis/coach_chat.py) 시험 — 팀 요청(승민), 11/30.

무엇
  ① 리포트 요약에 점수·고칠 점·메시지(전달·빠뜨림)·숫자 다름·장별 시간(장 번호 모름 포함)·목표가 들어가는지
  ② 인용: 전사문에 그대로 있는 것만 남고 시각은 코드가 찾는지, 지어낸 인용은 버리는지
  ③ 답 속 숫자가 리포트·전사문·질문에 없으면 unverified_numbers로 알리는지
  ④ 긴 전사문은 한도 안으로 줄이고(transcript_trimmed), 요약·질문만으로 넘치면 413
  ⑤ 엔드포인트: 빈 질문·긴 질문 400, 없는 리포트 404, 실패한 회차 409, LLM 실패 503, 저장 안 함(세션 폴더 그대로)
  ⑥ 엔진 토큰: 서버에 ENGINE_TOKEN이 없으면 꺼짐(403), 요청 토큰이 없거나 다르면 401 — 모두 LLM 0번, 맞는 토큰만 200
  ⑦ 발표 건 자료·추천 문장(결정기록 42, 12/1): 스크립트 원문 장 나누기, after를 원문 문장으로 맞춤, 없는 장·이미 있는 문장은 null,
     메시지 연속 빠짐(글로 같은 메시지 찾기), 리포트 질문에 자료가 들어감, 리허설 전 질문(POST /api/projects/{pid}/ask)
  ⑧ 12/2 인서 3·5번(구현기록 198): 장 표시 없는 스크립트도 코치 근거에 들어가는지, 메시지마다 스크립트에 있나(화면과 같은
     공백 뺀 글자 기준)를 요약에 넣는지, 빠진 메시지 넣을 장 추천이 장 스크립트로 맞춰지는지
방법: 실제 LLM 없이 — llm.call_llm을 정해진 답을 돌려주는 대역으로 바꾼다. 리포트는 시험용으로 만든다
실행: .venv/bin/python tools/test_coach_chat.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
from analysis import coach_chat, llm  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


SENTS = [{"start": 12.0, "end": 15.0, "text": "하루 전화 상담이 삼백 통 감소합니다."},
         {"start": 40.0, "end": 44.0, "text": "정답률이 충분하면 전 분야로 넓히겠습니다."}]
REPORT = {
    "title": "한빛시 민원 AI", "duration": 180.0, "total_100": 72,
    "items": {"speech_rate": {"label": "발화 속도", "score_100": 60, "tip": "5장에서 천천히",
                              "focus": {"label": "말 속도", "value_text": "339음절/분", "target": "300음절/분 이하면 만점"}},
              "gaze": {"label": "시선·안정감", "score_100": None}},
    "findings": [{"type": "improve", "start": 40.0, "end": 50.0, "slide": 5, "text": "말이 빨라졌어요"},
                 {"type": "good", "start": 0.0, "end": 10.0, "text": "청중을 보며 시작했어요"}],
    "messages": {"checks": [{"id": "M1", "text": "하루 상담 370통 감소", "pass": True, "t": 12.0},
                            {"id": "M5", "text": "정답률 90% 못 미치면 확대 안 함", "pass": False, "t": None}]},
    "crosscheck": {"mismatches": [{"t": 12.0, "said": "삼백 통", "doc_frag": "370통", "source": "제안서", "kind": "틀림",
                                   "doc": "하루 상담 370통이 줄어듭니다."}]},
    "time": {"limit_sec": 210.0, "used_ratio": 0.86, "over_sec": 0.0},
    "slide_totals": [{"slide_id": 2, "page": 5, "visits": [2, 4], "dur": 60.0, "spm": 339},
                     {"slide_id": 3, "page": None, "visits": [3], "dur": 20.0, "spm": 300}],
    "goals": [{"text": "메시지 M5 전달하기"}],
    "transcript": SENTS,
    "slides": [{"n": 1, "start": 0.0, "end": 30.0}, {"n": 5, "start": 30.0, "end": 60.0}],
}

# ① 요약 (리포트 딕셔너리를 고치지 않는지도)
snapshot = json.dumps(REPORT, sort_keys=True, ensure_ascii=False)
s = coach_chat.summary(REPORT)
check("요약이 리포트를 고치지 않음", json.dumps(REPORT, sort_keys=True, ensure_ascii=False) == snapshot, True)
for want in ("종합 점수: 72점", "발화 속도: 60점", "시선·안정감: 측정 불가", "40~50초 (5장): 말이 빨라졌어요",
             "M1 전달함 (12초)", "M5 빠뜨림", "\"삼백 통\" ↔ 제안서 \"370통\"", "5장: 60초, 339음절/분, 2번 봄",
             "화면 3(장 번호 모름)", "메시지 M5 전달하기",
             "가장 빠른 장: 5장 339음절/분 / 가장 느린 장: 화면 3(장 번호 모름) 300음절/분", "가장 오래 머문 장: 5장 60초"):
    check(f"요약에 '{want}'", want in s, True)
# 시간 순서 장(slide_totals 없음)은 구간 초를 같이
s2 = coach_chat.summary({**REPORT, "slide_totals": [], "slides": [{"n": 1, "start": 0.0, "end": 30.0, "dur": 30.0, "spm": 310},
                                                                  {"n": 5, "start": 30.0, "end": 60.0, "dur": 30.0, "spm": 339}]})
for want in ("1장: 30초, 310음절/분, 0~30초 구간", "가장 빠른 장: 5장 339음절/분"):
    check(f"시간 순서 요약에 '{want}'", want in s2, True)

# ② ③ 인용·숫자 (대역 LLM)
seen = {}


def fake_llm(system, user, schema, **k):
    seen["system"], seen["user"] = system, user
    return {"answerable": True,
            "answer": "12초에 삼백 통이라고 했지만 제안서는 370통입니다. 정답률 99%라고 말한 적은 없습니다.",
            "refs": [{"quote": "[1장] 하루 전화 상담이 삼백 통 감소합니다."},   # 전사문에 있음(장 표시를 같이 베낌)
                     {"quote": "저희는 업계 1위입니다."}]}                # 지어낸 인용


real_call = llm.call_llm
llm.call_llm = fake_llm
try:
    out = coach_chat.ask(REPORT, "숫자 틀린 곳이 있나요?")
    check("질문이 [질문] 칸에", "[질문]\n숫자 틀린 곳이 있나요?" in seen["user"], True)
    check("전사문이 들어감", "삼백 통 감소합니다" in seen["user"], True)
    check("전사문에 있는 인용만 남음(앞 장 표시는 뗌)", [r["quote"] for r in out["refs"]], ["하루 전화 상담이 삼백 통 감소합니다."])
    check("인용 시각은 코드가 전사문에서 찾음", out["refs"][0]["t"], 12.0)
    check("지어낸 인용 1개 버림", out["dropped_refs"], 1)
    check("인용의 장은 코드가 붙임(12초 → 1장)", out["refs"][0]["slide"], 1)
    check("전사문 줄에 장 표시", "[5장] 정답률이 충분하면" in seen["user"], True)
    check("리포트·전사문에 없는 숫자(99) 알림 — 대상·값·단위 글로(구현기록 217)", out["unverified_numbers"], ["정답률 99%"])
    check("짧은 전사문은 줄이지 않음", out["transcript_trimmed"], False)
    # 전사문 줄 시각("(40초)")을 말한 답은 '확인 필요'가 아님
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "40초 문장에서 정답률 기준을 빼고 말했습니다.", "refs": []}
    check("전사문 시각(40초)은 확인된 숫자", coach_chat.ask(REPORT, "M5는요?")["unverified_numbers"], [])
    # 답은 "5장"이라고 했는데 인용은 1장(12초)의 말 → slide_in_answer False
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "가장 빠른 5장에서 이렇게 말했습니다.",
                                    "refs": [{"quote": "하루 전화 상담이 삼백 통 감소합니다."}]}
    check("답이 말한 장(5)과 다른 장(1)의 인용은 표시", coach_chat.ask(REPORT, "빠른 곳?")["refs"][0]["slide_in_answer"], False)
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "1장에서 이렇게 말했습니다.",
                                    "refs": [{"quote": "하루 전화 상담이 삼백 통 감소합니다."}]}
    check("같은 장이면 True", coach_chat.ask(REPORT, "1장?")["refs"][0]["slide_in_answer"], True)
    # 답이 장을 둘 이상 말하면 인용별 대조를 못 하므로 None(#125 리뷰 사례: "5장에서 A라고 했고 1장에서는 빨랐다", A는 실제 1장 말)
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "5장에서 이렇게 말했고 1장에서는 말이 빨랐습니다.",
                                    "refs": [{"quote": "하루 전화 상담이 삼백 통 감소합니다."}]}
    got = coach_chat.ask(REPORT, "?")["refs"][0]
    check("장을 둘 이상 말하면 slide_in_answer None", got["slide_in_answer"], None)
    check("그때도 코드가 찾은 장은 그대로", got["slide"], 1)
    # 답 글의 따옴표 인용: 전사문·리포트에 없으면 알림, 메시지 문장(리포트 요약)·전사문이면 통과
    llm.call_llm = lambda *a, **k: {"answerable": True, "refs": [],
                                    "answer": '발표자는 "정답률 기준을 반드시 지키겠습니다"라고 했고 "정답률 90% 못 미치면 확대 안 함"이 빠졌으며 "하루 전화 상담이 삼백 통 감소합니다"라고 했습니다.'}
    check("지어낸 따옴표 인용만 알림", coach_chat.ask(REPORT, "M5?")["unverified_quotes"], ["정답률 기준을 반드시 지키겠습니다"])
    llm.call_llm = fake_llm

    # ④ 긴 전사문: 한도를 작게 해서 줄여 넣는지, 보낸 입력이 한도 안인지
    long_rep = {**REPORT, "transcript": [{"start": float(i), "end": i + 1.0, "text": f"{i}번째 문장은 충분히 긴 설명을 담고 있습니다"}
                                         for i in range(600)]}
    real_ctx = llm.CTX_TOKENS
    llm.CTX_TOKENS = 4000
    try:
        out = coach_chat.ask(long_rep, "어디를 고치면 되나요?")
        check("긴 전사문은 줄임", out["transcript_trimmed"], True)
        need = llm.est_tokens(seen["system"]) + llm.est_tokens(seen["user"]) + coach_chat.OUT_TOKENS
        check("보낸 입력이 한도 안", need <= llm.CTX_TOKENS, True)
        llm.CTX_TOKENS = 300  # 요약·질문만으로도 넘침
        try:
            coach_chat.ask(REPORT, "어디를 고치면 되나요?")
            got = "통과"
        except llm.InputTooLong:
            got = "InputTooLong"
        check("요약·질문만으로 넘치면 InputTooLong", got, "InputTooLong")
    finally:
        llm.CTX_TOKENS = real_ctx

    # ⑤ 엔드포인트
    orig = server.DATA, getattr(server, "ENGINE_TOKEN", "")
    with tempfile.TemporaryDirectory() as d:
        server.DATA = Path(d)
        server.ENGINE_TOKEN = "s3cret"
        H = {"X-Engine-Token": "s3cret"}
        (server.DATA / "ok").mkdir()
        (server.DATA / "ok" / "report.json").write_text(json.dumps(REPORT, ensure_ascii=False))
        (server.DATA / "bad").mkdir()
        (server.DATA / "bad" / "error.json").write_text("{}")
        before = sorted(p.name for p in (server.DATA / "ok").iterdir())
        r = c.post("/api/reports/ok/ask", headers=H, json={"question": "숫자 틀린 곳이 있나요?"})
        check("정상 200", r.status_code, 200)
        check("응답 칸", sorted(r.json()), sorted(["answerable", "answer", "refs", "dropped_refs", "unverified_numbers",
                                                   "unverified_quotes", "transcript_trimmed", "suggestion", "message_streaks",
                                                   "materials_trimmed", "model", "suggestion_held"]))
        check("저장 안 함(세션 폴더 그대로)", sorted(p.name for p in (server.DATA / "ok").iterdir()), before)
        check("빈 질문 400", c.post("/api/reports/ok/ask", headers=H, json={"question": "  "}).status_code, 400)
        check("질문 아님(숫자) 400", c.post("/api/reports/ok/ask", headers=H, json={"question": 3}).status_code, 400)
        check("501자 400", c.post("/api/reports/ok/ask", headers=H, json={"question": "가" * 501}).status_code, 400)
        check("없는 리포트 404", c.post("/api/reports/none/ask", headers=H, json={"question": "왜요?"}).status_code, 404)
        check("실패한 회차 409", c.post("/api/reports/bad/ask", headers=H, json={"question": "왜요?"}).status_code, 409)

        # 엔진 토큰: 서버에 없으면 꺼짐(403), 요청에 없거나 다르면 401 — 셋 다 LLM 0번. 맞으면 200(#125 리뷰)
        calls = []
        llm.call_llm = lambda *a, **k: calls.append(1) or {"answerable": True, "answer": "답", "refs": []}
        for name, token, hdr, want in (("서버 토큰 없음", None, H, 403), ("요청 토큰 없음", "s3cret", {}, 401),
                                       ("요청 토큰 다름", "s3cret", {"X-Engine-Token": "wrong"}, 401)):
            server.ENGINE_TOKEN = token
            calls.clear()
            code = c.post("/api/reports/ok/ask", headers=hdr, json={"question": "왜요?"}).status_code
            check(f"{name} → {want}", code, want)
            check(f"{name} → LLM 0번", len(calls), 0)
        server.ENGINE_TOKEN = "s3cret"
        calls.clear()
        check("맞는 토큰 → 200", c.post("/api/reports/ok/ask", headers=H, json={"question": "왜요?"}).status_code, 200)
        check("맞는 토큰 → LLM 1번", len(calls), 1)

        def boom(*a, **k):
            raise ConnectionError("LLM 꺼짐")
        llm.call_llm = boom
        check("LLM 실패 503", c.post("/api/reports/ok/ask", headers=H, json={"question": "왜요?"}).status_code, 503)

        def too_long(*a, **k):
            raise llm.InputTooLong("넘침")
        llm.call_llm = too_long
        check("입력 넘침 413", c.post("/api/reports/ok/ask", headers=H, json={"question": "왜요?"}).status_code, 413)
    server.DATA, server.ENGINE_TOKEN = orig
finally:
    llm.call_llm = real_call

# ⑦ 발표 건 자료·추천 문장 (결정기록 42)
SCRIPT = "[슬라이드 1] 인사\n안녕하십니까, 한빛시 민원 AI를 발표하겠습니다.\n[슬라이드 5] 효과\n[손바닥 펼침] 하루 상담이 370통 줄어듭니다. / 정답률이 90%를 넘으면 전 분야로 넓힙니다.\n상담사는 어려운 민원에 집중합니다."
PROJECT = {"id": "abcd1234", "title": "한빛시 민원 AI", "bid_type": "공공", "time_limit_min": 3.5,
           "messages": [{"id": "M1", "text": "하루 상담 370통 감소"}, {"id": "M2", "text": "정답률 90% 못 미치면 확대 안 함"}],
           "slides_text": "[슬라이드 1]\n한빛시 민원 AI\n\n[슬라이드 5]\n효과 370통", "slide_titles": ["한빛시 민원 AI", "", "", "", "효과"],
           "script_text": SCRIPT, "rfp_text": "제안사는 정답률 목표를 제시하여야 한다.\n개인정보는 암호화하여 저장한다.",
           "proposal_text": "정답률 90% 미만이면 확대하지 않는다."}
raw = coach_chat.script_raw(SCRIPT)
check("스크립트 장 나누기(원문 그대로, 태그·/ 남김)", raw[5].startswith("[손바닥 펼침] 하루 상담이 370통 줄어듭니다. /"), True)
check("장 번호 = 슬라이드 ∪ 스크립트", coach_chat.slide_numbers(PROJECT), {1, 5})
check("after: 조사 바뀐 문장도 원문으로", coach_chat._snap_after("상담사는 어려운 민원에 집중해요", raw[5]), "상담사는 어려운 민원에 집중합니다.")
check("after: 원문에 그대로 있음", coach_chat._snap_after("상담사는 어려운 민원에 집중해요", raw[5]) in SCRIPT, True)
check("after: 없는 문장은 None(장 끝)", coach_chat._snap_after("예산은 10억입니다", raw[5]), None)
# 리뷰 반영: 숫자·주소 마침표에서 안 자름, 두 문장이면 뒤 문장, 같은 장 머리 줄 두 번은 이어 붙임
check("after: 3.5% 가운데서 안 자름", coach_chat._snap_after("총 사업비 120억 중 3.5%를 절감합니다.", "총 사업비 120억 중 3.5%를 절감합니다. 다음은 일정입니다."),
      "총 사업비 120억 중 3.5%를 절감합니다.")
check("after: 주소 마침표에서 안 자름", coach_chat.sentences_of("자세한 내용은 www.skala.co.kr 에서 봅니다. 끝입니다."),
      ["자세한 내용은 www.skala.co.kr 에서 봅니다.", "끝입니다."])
check("after: 두 문장이면 뒤 문장 뒤", coach_chat._snap_after("첫째 우리는 품질을 높였습니다. 둘째 우리는 비용을 줄였습니다.",
                                                         "첫째 우리는 품질을 높였습니다. 둘째 우리는 비용을 줄였습니다. 셋째 끝."),
      "둘째 우리는 비용을 줄였습니다.")
check("같은 장 머리 줄 두 번 → 이어 붙임", coach_chat.script_raw("[슬라이드 3]\n안녕하세요.\n[슬라이드 3]\n두번째 블록입니다."),
      {3: "안녕하세요.\n두번째 블록입니다."})
sug = coach_chat._fix_suggestion({"slide": 5, "sentence": "\"정답률이 90%에 못 미치면 확대하지 않겠습니다.\"",
                                  "after": "하루 상담이 370통 줄어듭니다."}, PROJECT)
check("추천 문장 정리(따옴표 뗌)", sug["sentence"], "정답률이 90%에 못 미치면 확대하지 않겠습니다.")
check("추천 after = 원문 문장", sug["after"], "[손바닥 펼침] 하루 상담이 370통 줄어듭니다.")
check("추천에 seconds 없음(백엔드가 셈)", sorted(sug), ["after", "sentence", "slide"])
check("없는 장 → None", coach_chat._fix_suggestion({"slide": 9, "sentence": "새 문장을 넣어요", "after": ""}, PROJECT), None)
check("slide 0 → None", coach_chat._fix_suggestion({"slide": 0, "sentence": "", "after": ""}, PROJECT), None)
check("이미 있는 문장 → None", coach_chat._fix_suggestion({"slide": 5, "sentence": "상담사는 어려운 민원에 집중합니다", "after": ""}, PROJECT), None)
check("발표 건 없으면 → None", coach_chat._fix_suggestion({"slide": 5, "sentence": "새 문장을 넣어요", "after": ""}, None), None)
check("after 빈 글 → None(장 끝)", coach_chat._fix_suggestion({"slide": 5, "sentence": "새 문장을 넣어요", "after": ""}, PROJECT)["after"], None)
# 메시지 연속 빠짐: 번호가 바뀌어도 글로 같은 메시지를 찾음
R1 = {"messages": {"checks": [{"id": "M2", "text": "정답률 90% 못 미치면 확대 안 함", "pass": True}]}}
R2 = {"messages": {"checks": [{"id": "M3", "text": "정답률 90% 못 미치면 확대 안 함", "pass": False}]}}
R3 = {"messages": {"checks": [{"id": "M2", "text": "정답률 90% 못 미치면 확대 안 함", "pass": False},
                              {"id": "M1", "text": "하루 상담 370통 감소", "pass": True}]}}
st = {x["id"]: x for x in coach_chat.message_streaks([R1, R2, R3], PROJECT["messages"])}
check("M2 최근 2회차 연속 빠짐(번호 바뀌어도)", (st["M2"]["missed_in_a_row"], st["M2"]["passed"], st["M2"]["judged"]), (2, 1, 3))
check("M1 판정 1회차", (st["M1"]["missed_in_a_row"], st["M1"]["judged"]), (0, 1))
check("요약 줄은 2회차 이상 판정된 것만", coach_chat._history_lines(list(st.values())),
      ["같은 발표 건 회차별 메시지 전달:", "- M2 \"정답률 90% 못 미치면 확대 안 함\": 최근 2회차 연속 빠짐 (판정된 3회차 중 1번 전달)"])

check("첫 말: 빠진 것 없으면 None", coach_chat.opener([{"id": "M1", "text": "x", "missed_in_a_row": 0, "passed": 2, "judged": 2}]), None)
check("첫 말: 한 번도 말 안 함", coach_chat.opener([{"id": "M3", "text": "ISMS-P 인증 보유", "missed_in_a_row": 2, "passed": 0, "judged": 2}])["text"],
      "2회차까지 'ISMS-P 인증 보유' 메시지를 한 번도 말하지 않았어요")
check("첫 말: 지난 회차만", coach_chat.opener([{"id": "M1", "text": "가", "missed_in_a_row": 1, "passed": 1, "judged": 2}])["text"],
      "지난 회차에 '가' 메시지를 빠뜨렸어요")
check("첫 말: 같은 길이면 앞 메시지", coach_chat.opener([{"id": "M1", "text": "가", "missed_in_a_row": 2, "passed": 1, "judged": 3},
                                                  {"id": "M2", "text": "나", "missed_in_a_row": 2, "passed": 1, "judged": 3}])["message_id"], "M1")
check("첫 말: 긴 메시지는 자름", coach_chat.opener([{"id": "M1", "text": "가" * 60, "missed_in_a_row": 1, "passed": 0, "judged": 1}])["text"],
      "지난 회차에 '" + "가" * 40 + "…' 메시지를 빠뜨렸어요")

llm.call_llm = lambda s_, u, *a, **k: seen.update(system=s_, user=u) or {
    "answerable": True, "answer": "5장에 정답률 조건을 넣으세요.", "refs": [],
    "suggestion": {"slide": 5, "sentence": "정답률이 90%에 못 미치면 확대하지 않겠습니다.", "after": "하루 상담이 370통 줄어듭니다"}}
try:
    out = coach_chat.ask(REPORT, "M5를 어디에 넣을까요?", project=PROJECT, history=[R1, R2, R3])
    check("리포트 질문에 발표 자료가 들어감", "[5장 효과] 스크립트:" in seen["user"] and "꼭 전달할 메시지:" in seen["user"], True)
    check("리포트 질문에 연속 빠짐 줄", "최근 2회차 연속 빠짐" in seen["user"], True)
    check("리포트 질문 suggestion", out["suggestion"], {"slide": 5, "sentence": "정답률이 90%에 못 미치면 확대하지 않겠습니다.",
                                                      "after": "[손바닥 펼침] 하루 상담이 370통 줄어듭니다."})
    check("자료 숫자(90)는 확인된 숫자", out["unverified_numbers"], [])
    check("발표 건 없으면 suggestion None(예전 리포트)", coach_chat.ask(REPORT, "M5?")["suggestion"], None)
    # RFP 조각: 질문과 겹치는 조각만
    out = coach_chat.ask_project(PROJECT, "정답률 목표는 어떻게 말하죠?", history=[R1, R2, R3])
    check("리허설 전: 전사문 없이 자료만", "[전사문]" not in seen["user"] and "[발표 건 요약]" in seen["user"], True)
    check("리허설 전: 질문과 가까운 RFP 조각", "[RFP] 제안사는 정답률 목표를 제시하여야 한다." in seen["user"], True)
    check("리허설 전: 시스템 프롬프트가 리허설 전용", "리허설을 하기 전" in seen["system"], True)
    check("리허설 전 suggestion", out["suggestion"]["after"], "[손바닥 펼침] 하루 상담이 370통 줄어듭니다.")
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "3장에서 이 말을 쓰세요.",
                                    "refs": [{"quote": "[5장] 상담사는 어려운 민원에 집중합니다."}, {"quote": "지어낸 자료 문장입니다"}],
                                    "suggestion": {"slide": 0, "sentence": "", "after": ""}}
    out = coach_chat.ask_project(PROJECT, "인용?")
    check("리허설 전 인용: 자료에 있는 것만, 출처·장은 코드가", [(r["quote"], r["source"], r["page"], r["slide"], r["t"]) for r in out["refs"]],
          [("상담사는 어려운 민원에 집중합니다.", "SCRIPT", 5, 5, None)])
    # 리포트 질문: 전사문 인용은 TRANSCRIPT(page = 그때 장), 전사문에 없고 자료에 있으면 자료 출처(인서 12/1)
    llm.call_llm = lambda *a, **k: {"answerable": True, "answer": "답", "suggestion": {"slide": 0, "sentence": "", "after": ""},
                                    "refs": [{"quote": "하루 전화 상담이 삼백 통 감소합니다."}, {"quote": "제안사는 정답률 목표를 제시하여야 한다."},
                                             {"quote": "어디에도 없는 문장입니다"}]}
    out = coach_chat.ask(REPORT, "정답률 목표?", project=PROJECT)
    check("리포트 질문 refs: 전사문·자료 모양 같음", [(r["source"], r["page"], r["t"], r["slide"]) for r in out["refs"]],
          [("TRANSCRIPT", 1, 12.0, 1), ("RFP", None, None, None)])
    check("리포트 질문 refs 칸", sorted(out["refs"][1]), ["page", "quote", "slide", "slide_in_answer", "source", "t"])
    check("리포트 질문: 어디에도 없는 인용 버림", out["dropped_refs"], 1)
    # RFP 쪽: 원문에 쪽 나눔(\f)이 있으면 page
    paged = {**PROJECT, "rfp_text": "표지\f제안사는 정답률 목표를 제시하여야 한다."}
    out = coach_chat.ask(REPORT, "정답률 목표?", project=paged)
    check("RFP 쪽 번호(쪽 나눔 있을 때)", [(r["source"], r["page"]) for r in out["refs"] if r["source"] == "RFP"], [("RFP", 2)])
    check("리허설 전 지어낸 인용 버림", out["dropped_refs"], 1)
    check("리허설 전 추천 없음 → None", out["suggestion"], None)

    # 엔드포인트: 리포트 질문이 발표 건·회차 기록을 불러옴, 리허설 전 질문
    orig = server.DATA, server.PROJECTS, getattr(server, "ENGINE_TOKEN", "")
    with tempfile.TemporaryDirectory() as d:
        server.DATA, server.PROJECTS = Path(d) / "s", Path(d) / "p"
        server.DATA.mkdir(); server.PROJECTS.mkdir()
        server.ENGINE_TOKEN = "s3cret"
        H = {"X-Engine-Token": "s3cret"}
        (server.PROJECTS / "abcd1234.json").write_text(json.dumps(PROJECT, ensure_ascii=False))
        for sid, rep, at in (("a", R1, "2026-12-01T10:00:00+09:00"), ("b", R2, "2026-12-01T11:00:00+09:00"),
                             ("c", {**REPORT, **R3}, "2026-12-01T12:00:00+09:00"), ("z", R2, "2026-12-01T13:00:00+09:00")):
            (server.DATA / sid).mkdir()
            (server.DATA / sid / "report.json").write_text(json.dumps({**rep, "id": sid, "title": "t", "project_id": "abcd1234",
                                                                       "created": at}, ensure_ascii=False))
        llm.call_llm = lambda s_, u, *a, **k: seen.update(user=u) or {"answerable": True, "answer": "답", "refs": [],
                                                                      "suggestion": {"slide": 0, "sentence": "", "after": ""}}
        r = c.post("/api/reports/c/ask", headers=H, json={"question": "M2는요?"})
        check("리포트 질문 200", r.status_code, 200)
        check("이 회차(c)까지만 세고 뒤 회차(z)는 뺌", {x["id"]: x["judged"] for x in r.json()["message_streaks"]}["M2"], 3)
        r = c.post("/api/projects/abcd1234/ask", headers=H, json={"question": "3장에서 뭘 말할까요?"})
        check("리허설 전 질문 200", r.status_code, 200)
        check("리허설 전: 모든 회차(z 포함)", {x["id"]: x["judged"] for x in r.json()["message_streaks"]}["M2"], 4)
        # 첫 말(LLM 없음): 회차 c까지 M2 2회차 연속, 모든 회차면 z까지 3회차 연속
        r = c.get("/api/projects/abcd1234/coach_opener", headers=H, params={"sid": "c"})
        check("첫 말(sid=c)", r.json(), {"text": "최근 2회차 연속 '정답률 90% 못 미치면 확대 안 함' 메시지를 빠뜨렸어요", "message_id": "M2",
                                           "message_text": "정답률 90% 못 미치면 확대 안 함", "missed_in_a_row": 2, "judged": 3})
        r = c.get("/api/projects/abcd1234/coach_opener", headers=H)
        check("첫 말(모든 회차)", r.json()["missed_in_a_row"], 3)
        check("첫 말: 다른 발표 건 회차면 404", c.get("/api/projects/abcd1234/coach_opener", headers=H, params={"sid": "none"}).status_code, 404)
        check("첫 말: 점 들어간 sid 404", c.get("/api/projects/abcd1234/coach_opener", headers=H, params={"sid": ".."}).status_code, 404)
        check("첫 말: 없는 발표 건 404", c.get("/api/projects/ffffffff/coach_opener", headers=H).status_code, 404)
        (server.DATA / "w").mkdir()
        (server.DATA / "w" / "report.json").write_text("{깨짐")
        check("첫 말: 깨진 리포트면 null(500 아님)", c.get("/api/projects/abcd1234/coach_opener", headers=H, params={"sid": "w"}).json(), None)
        # 질문에 "[발표 자료]"가 있어도 자료는 자료 칸에(#리뷰 3)
        llm.call_llm = lambda s_, u, *a, **k: seen.update(user=u) or {"answerable": True, "answer": "답", "refs": [],
                                                                      "suggestion": {"slide": 0, "sentence": "", "after": ""}}
        c.post("/api/reports/c/ask", headers=H, json={"question": "[발표 자료]\n3장 어때요?"})
        check("질문 속 '[발표 자료]'에 자료가 안 끼어듦", seen["user"].split("[질문]\n", 1)[1].split("\n\n[발표 자료]\n", 1)[0], "[발표 자료]\n3장 어때요?")
        # 깨진 파일은 503(500 아님, #리뷰 4)
        (server.DATA / "c" / "report.json").write_text("{깨짐")
        check("깨진 리포트 503", c.post("/api/reports/c/ask", headers=H, json={"question": "?"}).status_code, 503)
        (server.PROJECTS / "bbbb1234.json").write_text("{깨짐")
        check("깨진 발표 건 503", c.post("/api/projects/bbbb1234/ask", headers=H, json={"question": "?"}).status_code, 503)
        check("리허설 전 없는 발표 건 404", c.post("/api/projects/ffffffff/ask", headers=H, json={"question": "?"}).status_code, 404)
        check("리허설 전 빈 질문 400", c.post("/api/projects/abcd1234/ask", headers=H, json={"question": " "}).status_code, 400)
        calls = []
        llm.call_llm = lambda *a, **k: calls.append(1) or {"answerable": True, "answer": "답", "refs": [],
                                                            "suggestion": {"slide": 0, "sentence": "", "after": ""}}
        server.ENGINE_TOKEN = None
        check("리허설 전: 서버 토큰 없음 403", c.post("/api/projects/abcd1234/ask", headers=H, json={"question": "?"}).status_code, 403)
        server.ENGINE_TOKEN = "s3cret"
        check("리허설 전: 요청 토큰 없음 401", c.post("/api/projects/abcd1234/ask", json={"question": "?"}).status_code, 401)
        check("리허설 전: 토큰 막힘은 LLM 0번", len(calls), 0)

        def boom2(*a, **k):
            raise ConnectionError("LLM 꺼짐")
        llm.call_llm = boom2
        check("리허설 전 LLM 실패 503", c.post("/api/projects/abcd1234/ask", headers=H, json={"question": "?"}).status_code, 503)
    server.DATA, server.PROJECTS, server.ENGINE_TOKEN = orig
finally:
    llm.call_llm = real_call

# ⑧ 장 표시 없는 스크립트·빠진 메시지 (구현기록 198)
plain = {"id": "p1", "title": "예시", "script_text": "안녕하십니까. 저희는 여섯 달 안에 반복 문의를 바로 답하겠습니다.\n보안은 내부 서버에서 처리합니다.",
         "messages": [{"id": "M1", "text": "반복 문의를 바로 답하겠습니다"}, {"id": "M2", "text": "상담사 검토 시간을 주십시오"}]}
mat, _, src = coach_chat.materials(plain, "어디를 먼저 고칠까요?", 5000)
check("⑧ 장 표시 없는 스크립트도 근거에 들어감", "보안은 내부 서버에서 처리합니다" in mat, True)
check("⑧ 그 인용의 장 번호는 모름(None)", [s[1] for s in src if s[0] == "SCRIPT"], [None])
check("⑧ 표시 없는 스크립트 인용도 확인됨", coach_chat._material_ref("보안은 내부 서버에서 처리합니다", coach_chat._quote_source("보안은 내부 서버에서 처리합니다", src))["source"], "SCRIPT")
marked = {**plain, "script_text": "[슬라이드 1]\n안녕하십니까.\n\n[슬라이드 2]\n반복 문의를  바로\n답하겠습니다.\n\n[슬라이드 3]\n상담사 두 분이 매주 검토합니다."}
rows = coach_chat.message_in_script(marked)
check("⑧ 공백·줄바꿈 달라도 있음(화면 기준과 같음)", [(r["id"], r["slides"], r["in_script"]) for r in rows], [("M1", [2], True), ("M2", [], False)])
head = coach_chat.project_summary(marked, [])
check("⑧ 요약에 빠진 메시지 표시", '- M2 "상담사 검토 시간을 주십시오": 스크립트에 없음(빠진 메시지)' in head, True)
check("⑧ 요약에 있는 장 표시", '- M1 "반복 문의를 바로 답하겠습니다": 2장에 있음' in head, True)
check("⑧ 메시지·스크립트 없으면 줄 없음", coach_chat.message_in_script({"messages": [], "script_text": "x"}), [])
seen = {}
def fake_missing(system, user, schema, **k):
    seen["system"], seen["user"] = system, user
    return {"answerable": True, "answer": "M2가 빠졌어요. 3장에 넣으세요.", "refs": [],
            "suggestion": {"slide": 3, "sentence": "상담사 검토 시간을 매주 두 시간씩 주십시오.", "after": "상담사 두 분이 매주 검토합니다"}}
real = llm.call_llm
llm.call_llm = fake_missing
try:
    a = coach_chat.ask_project(marked, "빠진 키워드를 어디에 넣으면 좋을까요?")
finally:
    llm.call_llm = real
check("⑧ 시스템 규칙에 빠진 메시지 넣기 규칙", "스크립트에 없음" in seen["system"], True)
check("⑧ 질문에 빠진 메시지 요약이 들어감", "스크립트에 없음(빠진 메시지)" in seen["user"], True)
check("⑧ 추천 문장 장·after가 원문으로 맞춰짐", (a["suggestion"] or {}).get("slide"), 3)
check("⑧ after 원문", (a["suggestion"] or {}).get("after"), "상담사 두 분이 매주 검토합니다.")
slashed = {**marked, "script_text": "[슬라이드 1]\n[손 들기] 반복 문의를 / 바로 답하겠습니다.\n\n[슬라이드 3]\n상담사 두 분이 매주 검토합니다."}
check("⑧ 낭독 표시(/·[동작])가 있어도 있음", [(r["id"], r["slides"]) for r in coach_chat.message_in_script(slashed)], [("M1", [1]), ("M2", [])])
check("⑧ 다른 장에 이미 있는 문장은 추천 안 함", coach_chat._fix_suggestion({"slide": 3, "sentence": "반복 문의를 바로 답하겠습니다.", "after": ""}, slashed), None)
iso = {**marked, "script_text": "[슬라이드 1]\n보안은 [ISO 27001] 기준을 준수합니다.", "messages": [{"id": "M1", "text": "[ISO 27001] 기준"}, {"id": "M2", "text": "ISO 27001"}]}
check("⑧ 등록 안 된 대괄호 글(공식 용어)은 지우지 않음", [(r["id"], r["slides"]) for r in coach_chat.message_in_script(iso)], [("M1", [1]), ("M2", [1])])
check("⑧ 영어 키 동작 태그도 지움", coach_chat._compact("[raise] 반복 / 문의"), "반복문의")
longplain = {"id": "p2", "script_text": "가나다라마바사 " * 800, "messages": []}
mat2, trimmed2, src2 = coach_chat.materials(longplain, "질문", 300)
check("⑧ 예산이 작아도 장 구분 없는 스크립트 앞부분은 남음", bool(mat2) and any(s[0] == "SCRIPT" for s in src2), True)
check("⑧ 그때 줄였다고 표시", trimmed2, True)

# ⑨ 지원 님 12/3(구현기록 217): 숫자만 같은 다른 수치(지연 시간 30초)를 근거로 "정확도 30%"를 통과시키지 않음, 추천 문장은 보류
DOC = "응답 지연 시간은 평균 30초 이내로 유지합니다. 목표 정답률 90% 이상, 하루 상담 370통 감소."
check("⑨ 정확도 30%는 근거 없음", coach_chat.unsupported_claims("정확도 30%를 달성합니다", DOC), ["정확도 30%"])
check("⑨ 지연 시간 30초는 근거 있음", coach_chat.unsupported_claims("지연 시간을 30초로 줄입니다", DOC), [])
check("⑨ 단위가 다르면 근거 아님(30분)", coach_chat.unsupported_claims("평균 30분 안에 답합니다", DOC), ["30분"])
check("⑨ 대상 없이 값·단위만 같으면 통과", coach_chat.unsupported_claims("90% 이상이면 확대합니다", DOC), [])
check("⑨ 꾸밈말(약·하루)은 대상으로 안 봄", coach_chat.unsupported_claims("하루 370통이 줄어요", DOC), [])
sug = {"slide": 5, "sentence": "정확도 30%를 보장하겠습니다.", "after": None}
got, held = coach_chat._hold_suggestion(sug, DOC)
check("⑨ 근거 없는 수치가 든 추천은 보류", (got, held), (None, {"reason": "근거를 확인하지 못한 수치", "numbers": ["정확도 30%"]}))
check("⑨ 근거 있는 추천은 그대로", coach_chat._hold_suggestion({"slide": 5, "sentence": "정답률 90% 이상이면 확대합니다.", "after": None}, DOC),
      ({"slide": 5, "sentence": "정답률 90% 이상이면 확대합니다.", "after": None}, None))

# ⑩ 값과 단위가 같아도 그 수치에 붙은 대상이 다르면 근거가 아니다.
RATES = "정확도 90%, 재현율 30%입니다."
check("⑩ 같은 단위 다른 대상은 근거 없음", coach_chat.unsupported_claims("정확도 30%입니다.", RATES), ["정확도 30%"])
check("⑩ 줄바꿈 뒤 다른 대상은 근거 없음",
      coach_chat.unsupported_claims("정확도 30%입니다.", "정확도 90%이며\n재현율 30%입니다."), ["정확도 30%"])
check("⑩ 꾸밈말이 있어도 대상 비교", coach_chat.unsupported_claims("정확도 약 30%입니다.", RATES), ["정확도 30%"])
check("⑩ 같은 대상에 조사와 꾸밈말이 있는 경우는 근거 있음",
      coach_chat.unsupported_claims("정확도를 90%로 높입니다.", "정확도는 약 90%입니다."), [])
check("⑩ 인접한 다른 대상의 수치가 든 추천은 보류", coach_chat._hold_suggestion(sug, RATES),
      (None, {"reason": "근거를 확인하지 못한 수치", "numbers": ["정확도 30%"]}))

# ⑪ 12/4 QA: 넣을 문장 추천이 자주 "찾지 못했어요" — 모델이 스크립트에 이미 있는 문장을 옮겨 적어 중복 검사에서 버려졌다
DUP = {"slides_text": "[슬라이드 3] 기대 효과\n상담사", "script_text": "[슬라이드 3]\n둘째, 대기가 줄어듭니다.\n셋째, 상담사의 일을 덜어 드립니다."}
check("⑪ 옮겨 적은 문장은 다시 물을 대상", coach_chat._repeats_script({"sentence": "셋째, 상담사의 일을 덜어 드립니다."}, DUP), True)
check("⑪ 새 문장은 다시 묻지 않음", coach_chat._repeats_script({"sentence": "상담사분들은 복잡한 민원에 시간을 더 씁니다."}, DUP), False)
check("⑪ 추천 안의 옮겨 적은 앞 문장만 뺌",
      coach_chat._fix_suggestion({"slide": 3, "sentence": "셋째, 상담사의 일을 덜어 드립니다. 상담사분들은 복잡한 민원에 시간을 더 쓰실 수 있습니다.", "after": ""}, DUP),
      {"slide": 3, "sentence": "상담사분들은 복잡한 민원에 시간을 더 쓰실 수 있습니다.", "after": None})
check("⑪ 공백 없이 붙은 두 문장도 옮긴 문장만 뺌",
      coach_chat._fix_suggestion({"slide": 3, "sentence": "셋째, 상담사의 일을 덜어 드립니다.상담사분들은 3.5배 더 복잡한 민원을 맡습니다.", "after": ""}, DUP),
      {"slide": 3, "sentence": "상담사분들은 3.5배 더 복잡한 민원을 맡습니다.", "after": None})
calls = []
def _again(system, prompt):
    calls.append(prompt)
    return {"suggestion": {"slide": 3, "sentence": "상담사분들은 복잡한 민원에 시간을 더 쓰실 수 있습니다.", "after": ""}}
first = {"suggestion": {"slide": 3, "sentence": "셋째, 상담사의 일을 덜어 드립니다.", "after": ""}}
again = coach_chat._retry_new_sentence(_again, "S", "P", first, DUP)
check("⑪ 옮겨 적었으면 한 번만 다시 묻고 그 답을 씀", (len(calls), again["suggestion"]["sentence"], "이미 있다" in calls[0]),
      (1, "상담사분들은 복잡한 민원에 시간을 더 쓰실 수 있습니다.", True))
check("⑪ 새 문장이면 다시 묻지 않음", coach_chat._retry_new_sentence(_again, "S", "P", again, DUP) is again, True)
# ⑫ 말하는 사람(저희·우리)은 수치의 대상이 아님 — "저희는 6개월 안에"가 자료의 "6개월 안에"로 근거 있음
check("⑫ 저희는 6개월", coach_chat.unsupported_claims("저희는 6개월 안에 반복 문의를 바꾸겠습니다.", "6개월 안에, 반복 문의를 24시간 서비스로"), [])
check("⑫ 다른 대상은 여전히 근거 없음", coach_chat.unsupported_claims("정확도 30%를 달성합니다.", "지연 시간 30초"), ["정확도 30%"])

# ⑬ 키워드 넣기(12/4 인서 님): 300자를 넘는 추천은 문장 끝에서 자름 · 질문에 적힌 키워드로만 · 키워드 글자는 그대로
long_sug = "첫 문장입니다. " * 40 + "끝"
cut = coach_chat._cut_sentences(long_sug, coach_chat.MAX_SUGGESTION)
check("⑬ 300자를 넘으면 문장 끝에서 자름", (len(cut) <= coach_chat.MAX_SUGGESTION, cut.endswith("입니다.")), (True, True))
check("⑬ 짧으면 그대로", coach_chat._cut_sentences("짧은 문장입니다.", 300), "짧은 문장입니다.")
check("⑬ 소수점에서는 자르지 않음", coach_chat._cut_sentences("비율은 3.5%입니다. 다음 문장입니다.", 12), "비율은 3.5%입니다.")
check("⑬ 규칙 8: 질문에 적힌 키워드로만", "질문에 적힌 그 메시지·키워드로만" in coach_chat.SYSTEM_PROJECT, True)
check("⑬ 규칙 7: 키워드 글자는 그대로, 문장이면 이어 받아", ("한 글자도 바꾸지 말고 sentence 안에 그대로" in coach_chat.SYSTEM,
      "그대로 붙인 글은 쓰지 않는다" in coach_chat.SYSTEM), (True, False))

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
