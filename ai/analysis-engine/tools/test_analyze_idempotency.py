"""POST /api/analyze 멱등 키 시험 (#133 지원 리뷰 → 승민 요청 11/30, 구현기록 174). 실제 분석은 돌리지 않는다.

무엇을
  ① 지원 님 요청: 엔진 접수 성공 → 첫 응답 유실 → 같은 키로 다시 보내면 작업 수 1개, 돌려준 id = 처음 id
  ② 키가 없으면 예전처럼 매번 새 작업, 다른 키(영상 주소 만료로 새 접수 attempt-5-video-15-2)도 새 작업
  ③ 엔진을 다시 켜도(키 표를 비우고 세션 폴더에서 다시 읽음) 같은 키 → 처음 id
  ④ 같은 키 두 요청이 동시에 와도(첫 요청이 아직 폴더도 못 만듦) 작업 1개, 같은 id
  ⑤ 접수가 실패하면 키를 붙잡지 않고 반쪽 폴더도 지움 → 같은 키로 다시 보내면 새로 접수, 다시 켜도 그 회차 id
  ⑥ 200자 넘는 키·파일로 온 키·제어 문자 든 키는 400, 빈 키는 키 없음과 같음, 세션을 지운 뒤 같은 키는 새 작업
입력: 임시 DATA 폴더, 가짜 영상 바이트. _start(작업 줄에 넣기)는 대역으로 바꿔 몇 번 불렸는지만 센다
판정: 아래 assert 모두 통과
실행: 엔진 폴더에서 python tools/test_analyze_idempotency.py
"""
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.update({"ENGINE_TOKEN": "", "LAN_PASSWORD": "", "LAN_HOSTS": ""})
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


class IdempotencyTest(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server, "DATA", self.data))
        self.enterContext(patch.object(server, "jobs", {}))
        self.enterContext(patch.object(server, "idem_ids", None))
        self.enterContext(patch.object(server, "idem_pending", set()))
        self.started = []
        self.enterContext(patch.object(server, "_start", lambda sid, *a, **kw: self.started.append(sid)))
        self.client = TestClient(server.app, raise_server_exceptions=False)  # with 없이: lifespan(복구·정리)은 안 돌림

    def post(self, key=None, attempt="5"):
        data = {"title": "멱등 시험", "timeline": "{}", "attempt_id": attempt}
        if key is not None:
            data["idempotency_key"] = key
        return self.client.post("/api/analyze", data=data, files={"file": ("a.webm", b"video", "video/webm")})

    def sessions(self):
        return sorted(d.name for d in self.data.iterdir() if d.is_dir())

    def test_lost_response_retry(self):
        """① 첫 응답을 받았다고 치지 않고(버림) 같은 키로 다시"""
        first = self.post("attempt-5-video-15-1")
        self.assertEqual(first.status_code, 200)
        retry = self.post("attempt-5-video-15-1")
        self.assertEqual(retry.json()["id"], first.json()["id"])
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.sessions(), [first.json()["id"]])

    def test_no_key_and_new_key(self):
        """② 키 없음 → 매번 새 작업, attempt-5-video-15-2 → 새 작업"""
        a, b = self.post().json()["id"], self.post().json()["id"]
        self.assertNotEqual(a, b)
        k1, k2 = self.post("attempt-5-video-15-1").json()["id"], self.post("attempt-5-video-15-2").json()["id"]
        self.assertNotEqual(k1, k2)
        self.assertEqual(len(self.started), 4)
        self.assertEqual(len(self.sessions()), 4)

    def test_restart_remembers(self):
        """③ 엔진을 다시 켬 = 메모리의 키 표가 비고, 작업 기록(jobs)도 빔"""
        sid = self.post("attempt-7-video-17-1").json()["id"]
        server.idem_ids = None
        server.jobs.clear()
        self.assertEqual(self.post("attempt-7-video-17-1").json()["id"], sid)
        self.assertEqual(len(self.started), 1)
        # 키 파일이 깨진(읽을 수 없는) 회차가 있어도 나머지 키는 읽는다
        broken = self.data / "20000101-000000-dead"
        (broken / server.IDEM_FILE).mkdir(parents=True)  # 파일 자리에 폴더 → 읽기 OSError
        server.idem_ids = None
        self.assertEqual(self.post("attempt-7-video-17-1").json()["id"], sid)

    def test_concurrent_same_key(self):
        """④ 첫 요청이 id를 받고 아직 세션 폴더도 못 만든 사이(접수 대기)에 같은 키가 또 옴.
        폴더가 생긴 뒤(영상 복사 중)는 폴더로 알아보지만, 그 전에는 idem_pending으로만 알아본다 — 이 틈을 일부러 멈춰 본다"""
        entered, release = threading.Event(), threading.Event()
        real_queue = server._queue

        def slow_queue(*a, **kw):
            entered.set()
            release.wait(5)
            return real_queue(*a, **kw)

        out = {}
        with patch.object(server, "_queue", slow_queue):
            t = threading.Thread(target=lambda: out.setdefault("first", self.post("attempt-9-video-19-1")))
            t.start()
            self.assertTrue(entered.wait(5))
            self.assertEqual(self.sessions(), [])  # 아직 폴더 없음
            second = self.post("attempt-9-video-19-1")
            release.set()
            t.join(5)
        self.assertEqual(second.json()["id"], out["first"].json()["id"])
        self.assertEqual(len(self.started), 1)
        self.assertEqual(len(self.sessions()), 1)

    def test_failed_queue_releases_key(self):
        """⑤ 접수 중 오류(디스크 등) → 500. 같은 키로 다시 보내면 새로 접수된다"""
        def boom(*a, **kw):
            raise OSError("disk full")

        with patch.object(server.shutil, "copyfileobj", boom):
            self.assertEqual(self.post("attempt-3-video-13-1").status_code, 500)
        self.assertEqual(self.started, [])
        self.assertEqual(self.sessions(), [])  # 반쪽 폴더(키 파일 든)를 남기지 않음 (독립 리뷰 1)
        again = self.post("attempt-3-video-13-1")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(self.started, [again.json()["id"]])
        self.assertEqual(server.idem_pending, set())
        # 엔진을 다시 켜도 실패한 접수가 아니라 다시 접수한 회차 id
        server.idem_ids = None
        self.assertEqual(self.post("attempt-3-video-13-1").json()["id"], again.json()["id"])
        # 접수 중 엔진이 죽어 남은 반쪽 폴더(키 파일만, meta.json 없음, 더 먼저 만든 것)가 있어도 접수를 끝낸 회차를 고름
        orphan = self.data / "20000101-000000-0bad"
        orphan.mkdir()
        (orphan / server.IDEM_FILE).write_text("attempt-3-video-13-1")
        server.idem_ids = None
        self.assertEqual(self.post("attempt-3-video-13-1").json()["id"], again.json()["id"])
        self.assertEqual(len(self.started), 1)

    def test_too_long_and_deleted(self):
        """⑥ 200자 넘는 키 400(작업 없음), 세션을 지운 뒤 같은 키는 새 작업"""
        r = self.post("a" * (server.IDEM_MAX + 1))
        self.assertEqual(r.status_code, 400)
        # 키를 파일 칸으로 보냄 → 400 (글자로 바꾸면 매번 다른 키가 됨)
        r = self.client.post("/api/analyze", data={"timeline": "{}"},
                             files={"file": ("a.webm", b"video", "video/webm"), "idempotency_key": ("k.txt", b"attempt-1-video-11-1")})
        self.assertEqual(r.status_code, 400)
        # 제어 문자(줄바꿈 등)가 든 키 → 400 (파일에 남겼다 읽으면 바뀔 수 있음, 독립 리뷰 4)
        self.assertEqual(self.post("attempt-1-video-11\r\n-1").status_code, 400)
        self.assertEqual(self.started, [])
        # 빈 키·빈칸 키는 키 없음과 같음(새 작업)
        self.assertNotEqual(self.post("  ").json()["id"], self.post("").json()["id"])
        self.started.clear()
        sid = self.post("attempt-4-video-14-1").json()["id"]
        shutil.rmtree(self.data / sid)
        time.sleep(1.1)  # 세션 id가 초 단위라 같은 초에 만들면 우연히 같을 수 있음 — 새 id인지 확실히 보려고
        self.assertNotEqual(self.post("attempt-4-video-14-1").json()["id"], sid)
        self.assertEqual(len(self.started), 2)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    print("실패:", "없음" if r.wasSuccessful() else len(r.failures) + len(r.errors))
    sys.exit(0 if r.wasSuccessful() else 1)
