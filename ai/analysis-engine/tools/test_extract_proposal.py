"""메시지 자동 추출이 제안서·RFP도 보는지 시험 — 팀 요청(자료 올리기 화면, 11/30), 사용자 결정: 제안서 = 근거, RFP = 참고.

무엇
  ① 제안서·RFP가 없으면 LLM 입력·프롬프트가 예전과 똑같은지(배포 동작 그대로)
  ② 제안서만 있어도 뽑고, 제안서에서 고른 메시지는 slide None + doc "제안서" + section
  ③ RFP는 [참고: RFP] 머리에만(배점표를 읽으면 항목·배점 줄) — RFP 문장을 인용한 후보는 버림
  ④ 제안서 메시지도 지어낸 숫자 거르기, 장 번호를 틀려도 인용 위치로 고침, 다회 추출에서도 남음
  ⑤ API: RFP만 → 400(안내 문구), 아무것도 없음 → 400, 제안서만 → 200, 발표 자료만 → 예전처럼
방법: 실제 LLM 없이 — llm.call_llm을 정해진 답을 돌려주는 대역으로. RFP는 web/samples/hanbit_rfp.txt(가상 한빛시)
실행: .venv/bin/python tools/test_extract_proposal.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import llm, messages as M  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


SLIDES = [{"n": 1, "text": "한빛시 민원 AI 상담"}, {"n": 2, "text": "하루 상담 370통을 AI가 맡아 대기 시간을 3분으로 줄입니다"}]
SCRIPT = "[슬라이드 2] 하루 370통의 반복 문의를 AI가 바로 답합니다."
PROPOSAL = ("본 사업은 6개월 안에 반복 민원 문의의 절반을 AI 상담으로 전환합니다. "
            "모든 답변에는 조례와 안내문 근거를 함께 제시하며 근거가 없으면 상담사에게 즉시 연결합니다.")
RFP = (ROOT / "web" / "samples" / "hanbit_rfp.txt").read_text()
calls = []


def fake(answer):
    def f(system, user, schema, **k):
        calls.append({"system": system, "user": user})
        return answer
    return f


real = llm.call_llm
try:
    # ① 제안서·RFP 없음 → 예전과 같은 입력
    llm.call_llm = fake({"messages": []})
    calls.clear(); M.extract(SLIDES, SCRIPT)
    old = dict(calls[0])
    calls.clear(); M.extract(SLIDES, SCRIPT, proposal="", rfp="")
    check("제안서·RFP 없으면 프롬프트 그대로", calls[0]["system"] == M.SYSTEM, True)
    check("제안서·RFP 없으면 입력 글 그대로", calls[0]["user"] == old["user"], True)

    # ② ③ 제안서만(+RFP): 제안서 인용 후보는 남고, RFP 인용 후보는 버림
    rfp_line = next(x for x in RFP.splitlines() if len(x.strip()) > 15).strip()[:30]
    llm.call_llm = fake({"messages": [
        {"text": "모든 답변에 조례와 안내문 근거를 함께 제시한다", "slide": 1001,
         "quote": "모든 답변에는 조례와 안내문 근거를 함께 제시하며", "why": "신뢰"},
        {"text": "RFP 요구를 그대로 옮긴 문장", "slide": 1001, "quote": rfp_line, "why": "요구"}]})
    calls.clear()
    r = M.extract([], "", proposal=PROPOSAL, rfp=RFP)
    m = r["messages"][0] if r["messages"] else {}
    check("제안서만으로 뽑음", len(r["messages"]), 1)
    check("제안서 메시지 slide None", m.get("slide"), None)
    check("제안서 메시지 doc·section", (m.get("doc"), m.get("section")), ("제안서", 1))
    # 남은 게 3개보다 적어 한 번 더 묻는다(대역이 같은 답) → 버린 목록엔 겹침도 있음. RFP 후보가 '근거 없음'으로 버려졌는지만 본다
    rfp_drop = {d["reason"] for d in r["dropped"] if d["text"] == "RFP 요구를 그대로 옮긴 문장"}
    check("RFP 인용 후보는 근거 없음으로 버림", any("근거 구절" in x for x in rfp_drop), True)
    u = calls[0]["user"]
    check("입력에 [제안서 1001] 조각", "[제안서 1001]" in u, True)
    check("입력 맨 앞쪽에 RFP 참고(배점표 항목)", "[참고: RFP — 인용하지 않음]\n평가 항목(배점): 서비스 채널(15.0점)" in u, True)
    check("RFP 원문은 통째로 넣지 않음", RFP[:200] in u, False)
    check("제안서·RFP 안내가 프롬프트에", calls[0]["system"] == M.SYSTEM + M.SYSTEM_DOCS, True)

    # 배점표를 못 읽는 RFP → 앞부분만 참고
    calls.clear(); M.extract([], "", proposal=PROPOSAL, rfp="이 사업은 민원 상담을 개선하려는 것이다. 표는 없다.")
    check("배점표 없는 RFP는 앞부분을 참고로", "[참고: RFP — 인용하지 않음]\n이 사업은 민원 상담을" in calls[0]["user"], True)

    # ④ 지어낸 숫자 거르기, 장 번호 고치기
    llm.call_llm = fake({"messages": [
        {"text": "9개월 안에 반복 문의의 절반을 AI로 전환한다", "slide": 1001,
         "quote": "반복 민원 문의의 절반을 AI 상담으로 전환합니다", "why": "약속"},
        {"text": "6개월 안에 반복 민원 문의의 절반을 AI 상담으로 전환한다", "slide": 2,
         "quote": "6개월 안에 반복 민원 문의의 절반을", "why": "약속"}]})
    r = M.extract(SLIDES, SCRIPT, proposal=PROPOSAL)
    check("제안서에 없는 숫자(9개월)는 버림", any("자료에 없는 숫자" in d["reason"] for d in r["dropped"]), True)
    kept = [x for x in r["messages"] if x["text"].startswith("6개월")]
    check("장 번호를 2로 잘못 말해도 인용 위치로 제안서", (kept[0].get("slide"), kept[0].get("doc")) if kept else None, (None, "제안서"))

    # 다회 추출에서도 제안서 메시지가 남음(다시 확인할 때 제안서도 근거로 봄)
    llm.call_llm = fake({"messages": [
        {"text": "모든 답변에 조례와 안내문 근거를 함께 제시한다", "slide": 1001,
         "quote": "모든 답변에는 조례와 안내문 근거를 함께 제시하며", "why": "신뢰"}]})
    r = M.extract_multi([], "", runs=3, min_count=2, proposal=PROPOSAL)
    check("다회 추출에서 제안서 메시지 남음", [x.get("doc") for x in r["messages"]], ["제안서"])

    # ⑤ API
    import server
    from fastapi.testclient import TestClient
    c = TestClient(server.app)
    orig = server.PROJECTS, getattr(server, "ENGINE_TOKEN", None)
    with tempfile.TemporaryDirectory() as d:
        server.PROJECTS = Path(d)
        if hasattr(server, "ENGINE_TOKEN"):
            server.ENGINE_TOKEN = None
        def mk(**kw):
            return c.post("/api/projects", json={"title": "시험", **kw}).json()["id"]
        r1 = c.post(f"/api/projects/{mk(rfp_text=RFP)}/messages/auto?save=false")
        check("RFP만 → 400", r1.status_code, 400)
        check("RFP만 → 안내 문구", "RFP만으로는" in r1.json().get("detail", ""), True)
        check("아무것도 없음 → 400", c.post(f"/api/projects/{mk()}/messages/auto?save=false").status_code, 400)
        calls.clear()
        r3 = c.post(f"/api/projects/{mk(proposal_text=PROPOSAL, rfp_text=RFP)}/messages/auto?save=false")
        check("제안서(+RFP) → 200", r3.status_code, 200)
        check("API가 제안서를 넘김", "[제안서 1001]" in calls[0]["user"], True)
        calls.clear()
        only_slides = mk(slides_text="[슬라이드 1]\n한빛시 민원 AI 상담")
        r4 = c.post(f"/api/projects/{only_slides}/messages/auto?save=false")
        check("발표 자료만 → 200, 예전 프롬프트", (r4.status_code, calls[0]["system"] == M.SYSTEM), (200, True))
    server.PROJECTS = orig[0]
    if hasattr(server, "ENGINE_TOKEN"):
        server.ENGINE_TOKEN = orig[1]
finally:
    llm.call_llm = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
