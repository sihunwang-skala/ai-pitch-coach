"""실시간 받아 적기 세션 지우기·오래된 세션 청소 시험 (보안 점검표 3번, 승민 님 질문·#256 제안 삭제 정리 — 구현기록 209). LLM·받아 적기 안 씀.

무엇을
  1. DELETE /api/live/sessions/{id} → 200 {deleted: true}, 그 뒤 transcript는 404
  2. 없는 세션 지우기도 200 {deleted: false}(백엔드가 여러 번 불러도 됨)
  3. 오래된 세션 청소가 새 세션을 열 때만이 아니라 transcript 요청 때도 돈다(2시간 넘은 세션 → 404)
판정: assert 모두 통과 / 실행: .venv/bin/python tools/test_live_session_delete.py (엔진 폴더에서)
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402


def main():
    c = TestClient(server.app)
    from uuid import uuid4
    key = str(uuid4())
    response = c.post("/api/live/sessions", params={"request_id": key})
    assert response.json() == {"live_id": key}
    server.live_sessions[key]["words"].append({"word": "보존"})
    assert c.post("/api/live/sessions", params={"request_id": key}).json() == response.json()
    assert server.live_sessions[key]["words"] == [{"word": "보존"}]
    lid = c.post("/api/live/sessions").json()["live_id"]
    server.live_sessions[lid]["words"] = [{"word": "안녕하십니까", "start": 0.0, "end": 1.0}]
    server.live_sessions[lid]["covered"] = [[0.0, 1.0]]
    assert c.get(f"/api/live/sessions/{lid}/transcript", params={"final": True}).status_code == 200
    r = c.delete(f"/api/live/sessions/{lid}")
    assert r.status_code == 200 and r.json() == {"live_id": lid, "deleted": True}, r.json()
    assert c.get(f"/api/live/sessions/{lid}/transcript").status_code == 404
    r = c.delete("/api/live/sessions/없는세션")
    assert r.status_code == 200 and r.json()["deleted"] is False

    old = c.post("/api/live/sessions").json()["live_id"]
    server.live_sessions[old]["t"] = time.time() - server.LIVE_TTL_SEC - 1
    assert c.get(f"/api/live/sessions/{old}/transcript").status_code == 404, "transcript 요청 때도 오래된 세션을 지워야 함"
    assert old not in server.live_sessions
    # 4. 지원 님 재리뷰(구현기록 212): 만료된 세션을 분석에 접수해도 전사를 회차 폴더에 복사하지 않음 / 살아 있는 세션은 복사
    import tempfile
    for age, want in ((server.LIVE_TTL_SEC + 1, False), (10, True)):
        lid = c.post("/api/live/sessions").json()["live_id"]
        server.live_sessions[lid].update(words=[{"word": "안녕", "start": 0.0, "end": 1.0}], covered=[[0.0, 1.0]], t=time.time() - age)
        with tempfile.TemporaryDirectory() as d:
            got = server._save_live_words(Path(d), {"live_caption": {"live_id": lid}})
            assert got is want and (Path(d) / "live_words.json").exists() is want, (age, got)
    print("실시간 세션 지우기·청소 시험 통과 4/4")


if __name__ == "__main__":
    main()
