"""AI 코치 대화창(POST /api/reports/{sid}/ask, analysis/coach_chat.py) 시험 — 팀 요청(승민), 11/30.

무엇
  ① 리포트 요약에 점수·고칠 점·메시지(전달·빠뜨림)·숫자 다름·장별 시간(장 번호 모름 포함)·목표가 들어가는지
  ② 인용: 전사문에 그대로 있는 것만 남고 시각은 코드가 찾는지, 지어낸 인용은 버리는지
  ③ 답 속 숫자가 리포트·전사문·질문에 없으면 unverified_numbers로 알리는지
  ④ 긴 전사문은 한도 안으로 줄이고(transcript_trimmed), 요약·질문만으로 넘치면 413
  ⑤ 엔드포인트: 빈 질문·긴 질문 400, 없는 리포트 404, 실패한 회차 409, LLM 실패 503, 저장 안 함(세션 폴더 그대로)
  ⑥ 엔진 토큰: 서버에 ENGINE_TOKEN이 없으면 꺼짐(403), 요청 토큰이 없거나 다르면 401 — 모두 LLM 0번, 맞는 토큰만 200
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
    check("리포트·전사문에 없는 숫자(99) 알림", out["unverified_numbers"], [99.0])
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
                                                   "unverified_quotes", "transcript_trimmed", "model"]))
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

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
