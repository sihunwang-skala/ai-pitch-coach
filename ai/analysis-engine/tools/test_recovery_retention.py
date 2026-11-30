"""실행: 엔진 폴더에서 python tools/test_recovery_retention.py. 임시 폴더의 회차만 사용한다."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


class RecoveryRetentionTest(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server, "DATA", self.data))
        self.enterContext(patch.object(server, "RETENTION_DAYS", 30))
        self.enterContext(patch.object(server, "jobs", {}))

    def session(self, days, index):
        created = datetime.now().astimezone() - timedelta(days=days)
        d = self.data / (created.strftime("%Y%m%d-%H%M%S") + f"-{index:04x}")
        d.mkdir()
        (d / "meta.json").write_text(json.dumps({"created": created.isoformat()}))
        (d / "timeline.json").write_text("{}")
        (d / "media.wav").write_bytes(b"test")
        return d

    def test_restart_two_processes(self):
        damaged = self.session(2, 1)
        (damaged / "timeline.json").unlink()
        malformed = self.session(2, 2)
        (malformed / "meta.json").write_text("{")
        empty = self.session(2, 3)
        (empty / "media.wav").write_bytes(b"")
        corrupt_report = self.session(3, 5)
        (corrupt_report / "report.json").write_text("{")
        healthy = self.session(1, 4)
        with wave.open(str(healthy / "media.wav"), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(bytes(32000))
        # 새 인터프리터마다 실제 FastAPI lifespan과 작업 큐를 시작한다. 모델 추론만 대역으로 바꾼다.
        code = """
import json, sys
from pathlib import Path
from fastapi.testclient import TestClient
import server
server.DATA = Path(sys.argv[1])
server.analyze = lambda *a, **kw: {"status": "DONE"}
with TestClient(server.app) as client:
    assert client.get("/api/rubric").status_code == 200
    server.work_q.join()
    for sid in sys.argv[2:-1]:
        assert client.get(f"/api/jobs/{sid}").json()["status"] == "error"
        assert client.get(f"/api/reports/{sid}").json()["status"] == "FAILED"
    assert client.get("/api/jobs/"+sys.argv[-1]).json()["status"] == "done"
"""
        args = [sys.executable, "-c", code, str(self.data), damaged.name, malformed.name, empty.name, healthy.name]
        env = {**os.environ, "ENGINE_TOKEN": "", "LAN_PASSWORD": "", "LAN_HOSTS": "", "RETENTION_DAYS": "30"}
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=30)
        files = [d / "error.json" for d in (damaged, malformed, empty)] + [healthy / "report.json"]
        stamps = [p.stat().st_mtime_ns for p in files]
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=30)
        self.assertEqual(stamps, [p.stat().st_mtime_ns for p in files])

    def test_startup_ready_while_recovery_holds_analysis_lock(self):
        expired = self.session(31, 1)
        (expired / "report.json").write_text("{}")
        entered, release = threading.Event(), threading.Event()

        def slow_analysis():
            with server.lock:
                entered.set()
                self.released_early = not release.wait(5)

        worker = threading.Thread(target=slow_analysis)

        def resume():
            worker.start()
            self.assertTrue(entered.wait(5))

        try:
            with patch.object(server, "_resume_unfinished", resume), TestClient(server.app) as client:
                self.assertTrue(worker.is_alive())
                self.assertEqual(client.get("/api/rubric").status_code, 200)
                self.assertFalse((expired / "media.wav").exists())
                release.set()
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(self.released_early)

    def test_expiry(self):
        failed, success, recent, running, research = [self.session(days, i) for i, days in
                                                     enumerate((31, 31, 1, 31, 31))]
        for d in (failed, recent, running, research):
            (d / "error.json").write_text('{"status":"FAILED"}')
            (d / server.RESEARCH_FILE).write_bytes(b"test")
        (research / "media.wav").unlink()
        (failed / "meta.json").write_text("{")
        (success / "report.json").write_text('{"transcript":[1]}')
        server.jobs[running.name] = {"status": "running"}
        with patch.object(server, "RETENTION_DAYS", 0):
            server.purge_old_media()
        self.assertTrue((failed / "media.wav").exists())
        server.purge_old_media()
        server.purge_old_media()
        for d in (failed, research, success):
            self.assertFalse((d / "media.wav").exists())
            self.assertFalse((d / server.RESEARCH_FILE).exists())
            self.assertTrue((d / "timeline.json").exists())
        self.assertEqual((failed / "error.json").read_text(), '{"status":"FAILED"}')
        self.assertEqual(json.loads((success / "report.json").read_text())["transcript"], [1])
        for d in (recent, running):
            self.assertTrue((d / "media.wav").exists())
            self.assertTrue((d / server.RESEARCH_FILE).exists())

    def test_expiry_while_running(self):
        with patch.object(server, "RETENTION_CHECK_SECONDS", 0.03), TestClient(server.app):
            d = self.session(31, 1)
            (d / "error.json").write_text("{}")
            deadline = time.monotonic() + 3
            while (d / "media.wav").exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse((d / "media.wav").exists())


if __name__ == "__main__":
    unittest.main()
