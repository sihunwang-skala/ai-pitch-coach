"""백엔드↔엔진 공유 토큰(ENGINE_TOKEN, X-Engine-Token) 시험 — 고도화 25번.

무엇: 토큰을 켰을 때 /api 요청이 헤더 없이·틀린 값으로는 401, 맞는 값이면 통과하는지.
      k8s 확인 경로(GET /api/rubric)는 토큰 없이 통과, 기존 화면 경로는 404, 토큰을 끄면 예전과 같음.
실행: .venv/bin/python tools/test_engine_token.py
"""
import os
import sys
from unittest.mock import patch
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402

c = TestClient(server.app)
orig = server.ENGINE_TOKEN, server.PROJECTS, server.DATA
fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


try:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # 실제 리포트·발표 건을 건드리지 않게 빈 임시 폴더로
        server.PROJECTS, server.DATA = tmp / "projects", tmp / "sessions"
        server.PROJECTS.mkdir()
        server.DATA.mkdir()

        server.ENGINE_TOKEN = "s3cret-token"
        check("헤더 없이 리포트 목록", c.get("/api/reports").status_code, 401)
        check("틀린 토큰", c.get("/api/reports", headers={"X-Engine-Token": "wrong"}).status_code, 401)
        check("맞는 토큰", c.get("/api/reports", headers={"X-Engine-Token": "s3cret-token"}).status_code, 200)
        check("헤더 없이 지우기", c.delete("/api/reports/abc").status_code, 401)
        check("헤더 없이 발표 건 만들기", c.post("/api/projects", json={"title": "t"}).status_code, 401)
        check("k8s 확인 GET /api/rubric은 토큰 없이", c.get("/api/rubric").status_code, 200)
        check("POST /api/rubric은 예외 아님", c.post("/api/rubric").status_code, 401)
        check("HEAD /api/rubric도 예외 아님(probe는 GET만)", c.head("/api/rubric").status_code, 401)
        check("기존 문서 경로 제거", c.get("/docs-files/x.md").status_code, 404)
        check("기존 화면 경로 제거", c.get("/web/index.html").status_code, 404)
        check("401 본문", c.get("/api/reports").json(), {"detail": "엔진 토큰 필요"})

        server.ENGINE_TOKEN = None
        with patch.dict(os.environ, {"ENGINE_LOCAL_NO_AUTH": ""}):
            check("토큰 누락 시 접근 차단", c.get("/api/reports").status_code, 503)
            try:
                with TestClient(server.app):
                    pass
            except RuntimeError as ex:
                check("토큰 누락 시 기동 중지", "ENGINE_TOKEN" in str(ex), True)
            else:
                fails.append("토큰 없이 기동됨")
        with patch.dict(os.environ, {"ENGINE_LOCAL_NO_AUTH": "1"}):
            os.environ.pop("KUBERNETES_SERVICE_HOST", None)
            check("명시한 로컬 개발 모드", c.get("/api/reports").status_code, 200)
            os.environ["KUBERNETES_SERVICE_HOST"] = "cluster"
            check("클러스터에서는 개발 모드 거절", c.get("/api/reports").status_code, 503)
finally:
    server.ENGINE_TOKEN, server.PROJECTS, server.DATA = orig

print("통과" if not fails else f"실패 {len(fails)}개: {fails}")
sys.exit(1 if fails else 0)
