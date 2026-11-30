"""메시지 자동 추출(POST /api/projects/{pid}/messages/auto)이 발표 건에 저장하지 않는지 시험 — 팀 요청(승민·#107 인서 리뷰), 11/30.

무엇: 후보는 응답으로만 돌려주고 발표 건의 messages(사용자가 정한 것)는 그대로인지.
      저장은 PUT /api/projects/{pid}로 사용자가 고른 것만 들어가는지, 자료가 없으면 400인지.
방법: LLM 없이 — messages.extract를 정해진 후보를 돌려주는 대역으로 바꾼다. 발표 건은 빈 임시 폴더에
실행: .venv/bin/python tools/test_auto_messages.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


CANDIDATES = {"messages": [{"text": "대기 시간을 3분으로 줄인다", "slide": 2, "quote": "3분", "why": "핵심 수치",
                            "source": "자동 추출", "support": 1}],
              "dropped": [], "model": "가짜"}
orig = server.PROJECTS, server.M.extract, server.ENGINE_TOKEN
try:
    with tempfile.TemporaryDirectory() as d:
        server.PROJECTS = Path(d)
        server.ENGINE_TOKEN = ""
        server.M.extract = lambda *a, **k: CANDIDATES
        mine = [{"id": "M1", "text": "사용자가 직접 정한 메시지", "source": "직접 입력"}]
        pid = c.post("/api/projects", json={"title": "시험", "script_text": "대기 시간을 3분으로 줄입니다.",
                                            "messages": mine}).json()["id"]
        before = c.get(f"/api/projects/{pid}").json()["messages"]

        r = c.post(f"/api/projects/{pid}/messages/auto")
        check("자동 추출 200", r.status_code, 200)
        check("응답에 후보", [m["text"] for m in r.json()["messages"]], ["대기 시간을 3분으로 줄인다"])
        check("발표 건 messages는 그대로(덮어쓰지 않음)", c.get(f"/api/projects/{pid}").json()["messages"], before)

        # 저장은 사용자가 고른 것만 PUT으로
        c.put(f"/api/projects/{pid}", json={"messages": [{"text": "대기 시간을 3분으로 줄인다", "source": "자동 추출"}]})
        check("PUT으로 고른 것만 저장", [m["text"] for m in c.get(f"/api/projects/{pid}").json()["messages"]],
              ["대기 시간을 3분으로 줄인다"])

        empty = c.post("/api/projects", json={"title": "자료 없음"}).json()["id"]
        check("자료·스크립트 없으면 400", c.post(f"/api/projects/{empty}/messages/auto").status_code, 400)
finally:
    server.PROJECTS, server.M.extract, server.ENGINE_TOKEN = orig

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
