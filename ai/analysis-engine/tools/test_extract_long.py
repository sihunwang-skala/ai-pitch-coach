"""긴 발표 메시지 자동 추출 나눠 뽑기·장 없는 대본 시험 (구현기록 127, 핵심메시지 S0). 실제 LLM을 부르지 않는다.

무엇을
  1. 한도 안(OpenAI 128k 모양): 예전과 같은 입력 한 번, 경고 없음 — 배포 경로 동작 그대로
  2. 한도 밖(Ollama 8,192 모양, 30장 ≈ 1만 8천 토큰): 묶음으로 나눠 묻고, 묶음마다 입력이 한도 안,
     시드 규칙(1번째 SEED, 다시 물을 때 SEED+1) 그대로, 묶음끼리 거의 같은 메시지는 _similar로 버림,
     합친 개수 ≤ n[1], 묶음을 돌아가며 고름, warn에 "나눠서 뽑았습니다"
  3. 한 장이 혼자 한도를 넘어도 그 장을 "(나눔 i/m)"으로 쪼개 오류 없이 뽑음
  4. [슬라이드 N] 표시 없는 대본 → 경고 + "[대본 · 장 없음]"으로 넣고 그 대본에서 뽑은 메시지는 slide 0으로 남음
  5. 슬라이드 없이 대본만 → 경고 + 장 없이 넣어 뽑음 (예전엔 빈 입력으로 물어 모두 버려짐)
  6. 대본의 첫 표시 앞 글·발표 자료에 없는 장 번호 대본 → 장 없음으로 넣고 경고
  7. 서버 POST /messages/auto: 응답에 warn, 한도가 너무 작으면 413(예전엔 500)
입력: 이 파일이 만든 가상 슬라이드·대본(무작위 한글, 시드 고정) + 가짜 call_llm(진짜 call_llm과 같은 한도 확인을 해 InputTooLong을 냄)
판정: 아래 assert 모두 통과
실행: .venv/bin/python tools/test_extract_long.py (엔진 폴더에서)
"""
import random
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm, messages  # noqa: E402

rng = random.Random(1130)
SYL = [chr(0xAC00 + i) for i in range(0, 11172, 37)]  # 고르게 흩어진 한글 음절(같은 낱말이 우연히 겹치지 않게)


def word(n=4):
    return "".join(rng.choice(SYL) for _ in range(n))


def deck(count, filler=550):
    """슬라이드 count장. 장마다 '핵심 문장'(메시지로 쓸 낱말 넷) + 무작위 한글 채움 글(약 filler자)."""
    out = []
    for i in range(1, count + 1):
        key = " ".join(word() for _ in range(4))
        fill = " ".join(word() for _ in range(filler // 5)) + "."
        out.append({"n": i, "text": f"{key}.\n{fill}", "key": key})
    return out


calls = []


def make_fake(respond):
    """respond(user, attempt_no) → messages 목록. 진짜 call_llm처럼 보내기 전에 한도를 확인한다."""
    def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
        need = llm.est_tokens(system) + llm.est_tokens(user) + out_tokens
        if need > llm.CTX_TOKENS:
            raise llm.InputTooLong(f"입력 약 {need}토큰 > 한도 {llm.CTX_TOKENS}토큰")
        calls.append({"user": user, "temperature": temperature, "seed": seed, "need": need})
        return {"messages": respond(user, temperature)}
    return fake


def msg_for(slide):
    return {"text": slide["key"], "slide": slide["n"], "quote": slide["key"], "why": "결론"}


def slides_in(user):
    return [int(x) for x in re.findall(r"\[슬라이드 (\d+)\]", user)]


orig = (llm.call_llm, llm.CTX_TOKENS, llm.SEED)


def setup(ctx, respond, seed=7):
    calls.clear()
    llm.call_llm, llm.CTX_TOKENS, llm.SEED = make_fake(respond), ctx, seed


def t1_fits():
    d = deck(6)
    setup(128000, lambda u, t: [msg_for(s) for s in d[:4]])
    w = []
    r = messages.extract(d, "", warn=w)
    # 예전 extract가 만들던 입력 그대로 (구현기록 125 시점 코드의 base)
    by = messages.script_by_slide("")
    old = "메시지 개수: 3~5개\n\n" + "\n\n".join(f"[슬라이드 {s['n']}]\n{s['text']}\n(대본) {by.get(s['n'], '')}" for s in d)
    assert len(calls) == 1 and calls[0]["user"] == old, "한도 안이면 예전과 같은 입력 한 번"
    assert (calls[0]["temperature"], calls[0]["seed"]) == (0.2, 7)
    assert [m["slide"] for m in r["messages"]] == [1, 2, 3, 4] and w == [] and r["warn"] is w
    print("1 통과: 한도 안(128k) → 예전과 같은 입력 1번, 경고 없음, 메시지 4개")


def t2_split():
    d = deck(30)
    full = llm.est_tokens("\n\n".join(s["text"] for s in d))

    def respond(u, t):
        ns = slides_in(u)
        out = [msg_for(d[n - 1]) for n in ns[:2]]  # 묶음마다 앞 두 장
        if ns[0] != 1:
            out.append(msg_for(d[0]))  # 1장 메시지를 다른 묶음에서 또 냄 → 거의 같음으로 버려야 함
        if ns[0] == ns[-1]:
            return []
        if "묶음 2/" in u and t == 0.2:
            return out[:0]  # 2번째 묶음은 1번째 질문에서 아무것도 안 냄 → 다시 묻기(0.4, SEED+1)
        return out
    setup(8192, respond)
    w = []
    r = messages.extract(d, "", warn=w)
    groups = sorted({int(m) for c in calls for m in re.findall(r"묶음 \d+/(\d+)", c["user"])})
    k = groups[0]
    assert full > 8192 and k >= 2, (full, k)
    assert all(c["need"] <= 8192 for c in calls), "묶음마다 입력이 한도 안"
    firsts = [c for c in calls if c["temperature"] == 0.2]
    retries = [c for c in calls if c["temperature"] == 0.4]
    assert len(firsts) == k and all(c["seed"] == 7 for c in firsts), "묶음마다 1번째는 SEED"
    assert retries and all(c["seed"] == 8 for c in retries) and all("묶음 2/" in c["user"] for c in retries), "다시 묻기는 SEED+1"
    # 1장 메시지는 한 번만 남고 나머지는 '앞 메시지와 거의 같음'
    assert sum(m["slide"] == 1 for m in r["messages"]) <= 1
    assert sum(x["reason"] == "앞 메시지와 거의 같음" for x in r["dropped"]) >= k - 1
    assert len(r["messages"]) == 5, r["messages"]
    # 돌아가며 고름: 앞 묶음 하나가 5개를 다 채우지 않음 — 서로 다른 묶음의 슬라이드가 섞여 있어야 함
    group_of = {}
    for c in firsts:
        gi = int(re.search(r"묶음 (\d+)/", c["user"]).group(1))
        for n in slides_in(c["user"]):
            group_of[n] = gi
    picked = [group_of[m["slide"]] for m in r["messages"]]
    assert len(set(picked)) >= min(k, 3), picked
    assert any("나눠서 뽑았습니다" in x for x in w), w
    print(f"2 통과: 30장 약 {full}토큰 → {k}묶음, 묶음마다 ≤8192, 시드 7·다시 묻기 8, 중복 버림, 5개(묶음 {picked})")
    print("   경고:", w[0])


def t3_one_huge_slide():
    d = deck(3)
    d[1]["text"] = d[1]["key"] + ".\n" + " ".join(word() for _ in range(3000)) + "."  # 이 장 하나가 약 1만 5천 토큰
    setup(8192, lambda u, t: [msg_for(d[n - 1]) for n in sorted(set(slides_in(u)))])
    w = []
    r = messages.extract(d, "", warn=w)
    assert any("(나눔 " in c["user"] for c in calls) and all(c["need"] <= 8192 for c in calls)
    assert {m["slide"] for m in r["messages"]} == {1, 2, 3}, r["messages"]
    print(f"3 통과: 한 장이 한도를 넘어도 (나눔 i/m)으로 쪼개 {len(calls)}번 물음, 오류 없음")


SCRIPT_KEY = "누리 상담 창구 하나로 모든 민원 답변을 즉시 안내합니다"


def script_msg(slide=0):
    return {"text": "누리 상담 창구 하나로 민원 답변을 즉시 안내한다", "slide": slide, "quote": "누리 상담 창구 하나로 모든 민원", "why": "약속"}


def t4_unmarked_script():
    d = deck(3)
    script = f"안녕하십니까.\n{SCRIPT_KEY}.\n감사합니다."
    setup(128000, lambda u, t: [msg_for(d[0]), script_msg(2)])  # LLM이 장 번호를 틀리게 2라고 함 → _check가 0으로 고침
    w = []
    r = messages.extract(d, script, warn=w)
    assert "[대본 · 장 없음]" in calls[0]["user"] and SCRIPT_KEY in calls[0]["user"]
    assert any("[슬라이드 N] 표시가 없어" in x for x in w), w
    got = [m for m in r["messages"] if m["quote"].startswith("누리")]
    assert got and got[0]["slide"] == 0, r
    print("4 통과: 표시 없는 대본 → 장 없음으로 넣음, 메시지 slide 0, 경고:", w[0])


def t5_script_only():
    script = f"[슬라이드 1]\n{SCRIPT_KEY}.\n[슬라이드 2]\n마무리 인사입니다."
    setup(128000, lambda u, t: [script_msg(0)])
    w = []
    r = messages.extract([], script, warn=w)
    assert "[대본 · 장 없음]" in calls[0]["user"] and SCRIPT_KEY in calls[0]["user"]
    assert any("슬라이드 없이 대본만" in x for x in w), w
    assert len(r["messages"]) == 1 and r["messages"][0]["slide"] == 0, r
    print("5 통과: 대본만 → 장 없이 넣어 1개 뽑음, 경고:", w[0])


def t6_orphan():
    d = deck(2)
    script = f"여는 말입니다.\n[슬라이드 1]\n첫 장 대본입니다.\n[슬라이드 9]\n{SCRIPT_KEY}."
    setup(128000, lambda u, t: [script_msg(9)])
    w = []
    r = messages.extract(d, script, warn=w)
    assert any("첫 [슬라이드 N] 표시 앞 글" in x and "장 번호 9" in x for x in w), w
    assert r["messages"] and r["messages"][0]["slide"] == 0, r
    print("6 통과: 표시 앞 글·없는 장 번호 대본 → 장 없음, 경고:", w[0])


def t7_server():
    from fastapi.testclient import TestClient
    import server
    tmp = tempfile.TemporaryDirectory()
    server.PROJECTS = Path(tmp.name)  # 시험 발표 건이 data/projects에 남지 않게
    c = TestClient(server.app)
    pid = c.post("/api/projects", json={"title": "긴 발표 시험"}).json()["id"]
    d = deck(30)
    c.put(f"/api/projects/{pid}", json={"slides_text": "\n\n".join(f"[슬라이드 {s['n']}]\n{s['text']}" for s in d),
                                        "script_text": SCRIPT_KEY})
    setup(8192, lambda u, t: [msg_for(d[n - 1]) for n in slides_in(u)[:2]])
    r = c.post(f"/api/projects/{pid}/messages/auto?save=true")  # 저장은 기본이 아니라 ?save=true일 때만(#123 리뷰)
    assert r.status_code == 200, r.text
    j = r.json()
    assert any("나눠서 뽑았습니다" in x for x in j["warn"]) and any("장 없이" in x for x in j["warn"]), j["warn"]
    assert len(c.get(f"/api/projects/{pid}").json()["messages"]) == len(j["messages"]) > 0
    before = c.get(f"/api/projects/{pid}").json()["messages"]
    setup(1500, lambda u, t: [])  # 한 번에 넣을 몫이 MIN_ROOM보다 작은 모델
    r = c.post(f"/api/projects/{pid}/messages/auto")
    assert r.status_code == 413 and "발표 자료가 길어" in r.json()["detail"], (r.status_code, r.text)
    assert c.get(f"/api/projects/{pid}").json()["messages"] == before, "413이면 저장된 메시지 그대로"
    print(f"7 통과: 서버 200 + warn {len(j['warn'])}개, 한도 너무 작음 → 413 (저장 메시지 그대로)")


if __name__ == "__main__":
    try:
        for f in (t1_fits, t2_split, t3_one_huge_slide, t4_unmarked_script, t5_script_only, t6_orphan, t7_server):
            f()
    finally:
        llm.call_llm, llm.CTX_TOKENS, llm.SEED = orig
    print("모두 통과 (7개)")
