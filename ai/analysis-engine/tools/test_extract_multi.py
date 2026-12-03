"""메시지 다회 추출 집계(핵심메시지 S5, 구현기록 158) + 자동 추출 API "후보만"·분석 중 503·runs(구현기록 159) 시험.
가짜 call_llm, 실제 LLM 안 부름.

무엇을
  1. extract_multi 5회: 회차 시드 7·17·27·37·47(시드 묶음), 5번 중 2번 이상 나온 묶음만 채택, 나온 횟수 = count·confidence,
     비슷한 문장(_similar)은 한 묶음(variants), 1번만 나온 메시지는 dropped에 "5번 중 1번만", 순서는 횟수 많은 순
  2. 대표 문장의 근거 구절 확인: 이미 회차 안 _check를 통과하므로 정상 자료에선 그대로 — quote_in이 거짓이면 버리는지 확인
  3. LLM_SEED=off(SEED None) → 모든 회차 시드 None, extract(seed=…) 기본값은 llm.SEED 그대로(test_extract_seed와 같은 뜻)
  4. 서버 기본·?save=false: 후보를 돌려주고 발표 건 메시지는 그대로, saved false, quality 칸 / ?save=true만 저장
  5. 서버 503: 분석 lock을 누가 쥐고 있거나 분석 작업이 받아 적는 중이면 기다리지 않고 바로 503(+Retry-After), 메시지 그대로.
     lock은 503 뒤에도·정상 뒤에도 풀려 있음
  6. 서버 ?runs=3: extract_multi로, 메시지에 count. runs=9는 400
판정: assert 모두 통과
실행: .venv/bin/python tools/test_extract_multi.py (엔진 폴더에서)
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm, messages  # noqa: E402

# 가상 한빛시 슬라이드 4장(데모 꼴). 메시지 후보는 근거 구절이 원문에 있게 만든다
SLIDES = [{"n": 1, "text": "한빛시 통합 민원 상담"},
          {"n": 2, "text": "하루 전화 1,200통 중 370통을 AI 상담이 받습니다"},
          {"n": 3, "text": "대기 시간 7분에서 3분 안쪽으로 줄입니다"},
          {"n": 4, "text": "전화 누리집 메신저 세 곳에서 같은 답을 드립니다"}]
A = {"text": "하루 전화 370통을 AI 상담이 받습니다", "slide": 2, "quote": "1,200통 중 370통을 AI 상담이 받습니다", "why": "약속"}
A2 = {**A, "text": "하루 전화 370통을 AI 상담이 받아 줍니다"}  # A와 거의 같은 문장(한 묶음이어야 함)
B = {"text": "대기 시간을 7분에서 3분 안쪽으로 줄입니다", "slide": 3, "quote": "대기 시간 7분에서 3분 안쪽으로 줄입니다", "why": "약속"}
C = {"text": "세 곳에서 같은 답을 드립니다", "slide": 4, "quote": "세 곳에서 같은 답을 드립니다", "why": "차별점"}
# 회차(시드)마다 줄 답: A는 5번(한 번은 A2), B는 3번, C는 1번
PLAN = {7: [A, B], 17: [A2, B, C], 27: [A, B], 37: [A], 47: [A]}
calls = []


def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
    calls.append(seed)
    if seed is None:
        return {"messages": [A, B]}
    return {"messages": [dict(m) for m in PLAN.get(seed, [])]}  # 다시 묻기(시드 +1)는 빈 답


orig = (llm.call_llm, llm.SEED)


def setup(seed=7):
    llm.call_llm, llm.SEED = fake, seed
    calls.clear()


def t1_multi():
    setup()
    r = messages.extract_multi(SLIDES, "", runs=5)
    assert r["seeds"] == [7, 17, 27, 37, 47], r["seeds"]
    assert [c for c in calls if c % 10 == 7] == [7, 17, 27, 37, 47], calls  # 1번째 질문 시드 = 회차 시드
    got = [(m["text"], m["count"], m["confidence"]) for m in r["messages"]]
    assert got == [(A["text"], 5, 1.0), (B["text"], 3, 0.6)], got
    assert r["messages"][0]["variants"] == [A2["text"]], r["messages"][0]
    assert len(r["dropped"]) == 1 and r["dropped"][0]["text"] == C["text"] and "5번 중 1번만" in r["dropped"][0]["reason"], r["dropped"]
    print("1 통과: 5회 시드 7·17·27·37·47, A 5/5·B 3/5 채택, C 1/5 버림, 비슷한 문장 한 묶음")


def t2_quote_recheck():
    setup()
    real_q, real_x = messages.quote_in, messages.extract
    agg = {"on": False}  # 회차 추출(extract)이 끝난 뒤 = 집계 단계에서만 B의 근거 구절 확인을 거짓으로

    def wrapped(*a, **k):
        agg["on"] = False
        try:
            return real_x(*a, **k)
        finally:
            agg["on"] = True
    try:
        messages.quote_in = lambda q, t: False if agg["on"] and q == B["quote"] else real_q(q, t)
        messages.extract = wrapped
        r = messages.extract_multi(SLIDES, "", runs=5)
    finally:
        messages.quote_in, messages.extract = real_q, real_x
    assert [m["text"] for m in r["messages"]] == [A["text"]], r["messages"]
    assert any("다회 집계 확인" in d["reason"] for d in r["dropped"]), r["dropped"]
    print("2 통과: 대표 근거 구절 확인이 거짓이면 버림")


def t3_seed_off():
    setup(None)
    r = messages.extract_multi(SLIDES, "", runs=3)
    assert r["seeds"] == [None, None, None] and set(calls) == {None}, (r["seeds"], calls)
    assert [m["count"] for m in r["messages"]] == [3, 3], r["messages"]
    setup(7)
    messages.extract(SLIDES, "")
    assert calls[0] == 7, calls
    setup(7)
    messages.extract(SLIDES, "", seed=27)
    assert calls[0] == 27, calls
    print("3 통과: 시드 끔 → 모두 None, extract 기본 시드 llm.SEED, seed= 주면 그 값")


def _client():
    from fastapi.testclient import TestClient
    import server
    tmp = tempfile.TemporaryDirectory()
    server.PROJECTS = Path(tmp.name)  # 시험 발표 건이 data/projects에 남지 않게
    c = TestClient(server.app)
    pid = c.post("/api/projects", json={"title": "다회 추출 시험"}).json()["id"]
    c.put(f"/api/projects/{pid}", json={"slides_text": "\n\n".join(f"[슬라이드 {s['n']}]\n{s['text']}" for s in SLIDES),
                                        "messages": [{"id": "M1", "text": "사용자가 직접 넣은 메시지"}]})
    return server, c, pid, tmp


def t4_save_false():
    setup()
    server, c, pid, tmp = _client()
    r = c.post(f"/api/projects/{pid}/messages/auto?save=false")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["saved"] is False and [m["text"] for m in j["messages"]] == [A["text"], B["text"]], j
    assert j["quality"] and len(j["quality"]["messages"]) == 2, j["quality"]
    assert [m["text"] for m in c.get(f"/api/projects/{pid}").json()["messages"]] == ["사용자가 직접 넣은 메시지"]
    # 기본(save 없음)도 저장하지 않는다 — 사용자가 정한 메시지를 덮어쓰지 않게(#123·#129 리뷰). 저장은 ?save=true일 때만
    r = c.post(f"/api/projects/{pid}/messages/auto")
    assert r.json()["saved"] is False and [m["text"] for m in c.get(f"/api/projects/{pid}").json()["messages"]] == ["사용자가 직접 넣은 메시지"]
    r = c.post(f"/api/projects/{pid}/messages/auto?save=true")
    # ID 고정(W-E1): 직접 넣은 M1과 다른 글이라 새 번호 M2·M3 — 지운 M1은 다시 쓰지 않음(예전엔 순서대로 M1·M2)
    assert r.json()["saved"] is True and [m["id"] for m in c.get(f"/api/projects/{pid}").json()["messages"]] == ["M2", "M3"]
    print("4 통과: 기본·save=false는 후보만(저장 그대로), save=true만 저장, quality 칸")
    return server, c, pid, tmp


def t5_busy(server, c, pid):
    before = c.get(f"/api/projects/{pid}").json()["messages"]
    assert server.lock.acquire(blocking=False)
    try:
        t0 = time.time()
        r = c.post(f"/api/projects/{pid}/messages/auto?save=false")
        assert r.status_code == 503 and r.headers.get("retry-after") == "30" and time.time() - t0 < 2, (r.status_code, r.text)
    finally:
        server.lock.release()
    server.jobs["시험작업"] = {"status": "running", "step": "전사 중", "stage": "TRANSCRIBING", "created": ""}
    try:
        r = c.post(f"/api/projects/{pid}/messages/auto")
        assert r.status_code == 503 and "분석 중" in r.json()["detail"], r.text
        server.jobs["시험작업"]["stage"] = "QUEUED"  # 줄만 서 있으면 막지 않음
        assert c.post(f"/api/projects/{pid}/messages/auto?save=false").status_code == 200
    finally:
        server.jobs.pop("시험작업", None)
    assert c.get(f"/api/projects/{pid}").json()["messages"] == before
    assert server.lock.acquire(blocking=False), "503·정상 뒤에도 lock이 풀려 있어야 함"
    server.lock.release()
    print("5 통과: lock 쥠·받아 적는 중 → 즉시 503(Retry-After 30), 줄 서기만은 통과, lock 풀림")


def t6_runs(c, pid):
    setup()
    r = c.post(f"/api/projects/{pid}/messages/auto?save=false&runs=3")
    j = r.json()
    assert r.status_code == 200 and [m["count"] for m in j["messages"]] == [3, 3] and j["runs"] == 3, j
    assert c.post(f"/api/projects/{pid}/messages/auto?runs=9").status_code == 400
    print("6 통과: runs=3 → 다회 집계(count), runs=9 → 400")


if __name__ == "__main__":
    try:
        t1_multi()
        t2_quote_recheck()
        t3_seed_off()
        server, c, pid, tmp = t4_save_false()
        t5_busy(server, c, pid)
        t6_runs(c, pid)
    finally:
        llm.call_llm, llm.SEED = orig
    print("모두 통과 (6개)")
