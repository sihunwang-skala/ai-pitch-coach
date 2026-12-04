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

    def test_interrupted_write_leaves_only_the_last_complete_result(self):
        d = self.session(1, 1)
        for name in ("report.json", "error.json"):
            with self.subTest(name=name):
                path = d / name
                old = {"title": "이전 결과"}

                def interrupt_write(result, stream, **kwargs):
                    stream.write('{"title":')
                    stream.flush()
                    current = json.loads(path.read_text()) if path.exists() else None
                    self.assertEqual(current, expected)
                    raise OSError("저장 중단")

                for expected in (None, old):
                    if expected is not None:
                        server._write_result(path, old)
                    with patch.object(server.json, "dump", side_effect=interrupt_write):
                        with self.assertRaisesRegex(OSError, "저장 중단"):
                            server._write_result(path, {"title": "새 결과"})
                    current = json.loads(path.read_text()) if path.exists() else None
                    self.assertEqual(current, expected)
                    self.assertEqual(list(d.glob(".*.tmp")), [])
                server._write_result(path, {"title": "새 결과"})
                self.assertEqual(json.loads(path.read_text()), {"title": "새 결과"})

    def test_report_size_limit_preserves_last_complete_result(self):
        d = self.session(1, 1)
        report = d / "report.json"
        previous = {"title": "이전 결과"}
        server._write_result(report, previous)
        with patch.object(server, "MAX_REPORT_BYTES", 50):
            with self.assertRaises(server.ReportSizeExceeded):
                server._write_result(report, {"title": "큰" * 20})
            self.assertEqual(json.loads(server._read_report_text(report)), previous)
        self.assertEqual(list(d.glob(".*.tmp")), [])

    def test_oversized_historical_report_does_not_hide_normal_reports(self):
        large = self.session(1, 1)
        normal = self.session(1, 2)
        good = {"id": normal.name, "title": "정상 결과", "created": "2026-11-09T14:07:12+09:00",
                "duration": 60.0, "total": 4.0, "items": {}, "project_id": "ours"}
        (normal / "report.json").write_text(json.dumps(good))
        large_report = {"id": large.name, **{k: v for k, v in good.items() if k != "id"},
                        "transcript": ["가" * 1000]}
        large_path = large / "report.json"
        large_path.write_text(json.dumps(large_report))
        original = large_path.read_bytes()

        with patch.object(server, "MAX_REPORT_BYTES", 1024), patch.object(server, "ENGINE_TOKEN", None):
            client = TestClient(server.app)
            rows = {row["id"]: row for row in client.get("/api/reports").json()}
            self.assertEqual(rows[large.name]["error"]["code"], "ReportSizeExceeded")
            self.assertEqual(rows[normal.name]["status"], "DONE")
            detail = client.get(f"/api/reports/{large.name}").json()
            self.assertNotIn("transcript", detail)
            self.assertEqual(client.get(f"/api/reports/{normal.name}").json()["id"], normal.name)
        self.assertEqual(large_path.read_bytes(), original)

    def test_damaged_reports_do_not_break_list_or_mask_a_saved_failure(self):
        valid = self.session(1, 1)
        old_report = {"id": valid.name, "title": "이전 버전 리포트", "created": "2026-11-09T14:07:12+09:00",
                      "duration": 60.0, "total": 4.0, "items": {"delivery": {"score": 4.0}}}
        (valid / "report.json").write_text(json.dumps(old_report))
        (valid / "meta.json").write_text("{")
        bad_json = self.session(1, 2)
        (bad_json / "report.json").write_text("{")
        bad_dates = self.session(1, 3)
        (bad_dates / "report.json").write_text(json.dumps({**old_report, "id": bad_dates.name, "created": "깨진 날짜"}))
        bad_shape = self.session(1, 4)
        (bad_shape / "report.json").write_text(json.dumps({**old_report, "id": bad_shape.name, "items": [1]}))
        bad_error = self.session(1, 5)
        (bad_error / "error.json").write_bytes(b"\xff")
        bad_number = self.session(1, 6)
        (bad_number / "report.json").write_text(json.dumps({**old_report, "id": bad_number.name, "duration": float("nan")}))
        saved_failure = self.session(1, 7)
        (saved_failure / "report.json").write_text("[")
        failure = server._failed(saved_failure.name, "분석 실패", old_report["created"], {}, RuntimeError("전사 실패"))
        (saved_failure / "error.json").write_text(json.dumps(failure))
        pending = self.session(1, 8)
        (pending / ".report.json.abandoned.tmp").write_text('{"title":')
        bad_text = self.session(1, 9)
        (bad_text / "report.json").write_text(json.dumps({**old_report, "id": bad_text.name, "transcript": ["\ud800"]}))

        with patch.object(server, "ENGINE_TOKEN", None):
            client = TestClient(server.app)
            response = client.get("/api/reports")
            self.assertEqual(response.status_code, 200)
            rows = {row["id"]: row for row in response.json()}
            self.assertEqual(rows[valid.name]["status"], "DONE")
            self.assertEqual(rows[valid.name]["total_100"], 75)
            self.assertIsNone(rows[valid.name]["split"])
            self.assertEqual(client.get(f"/api/jobs/{valid.name}").json()["status"], "done")
            detail = client.get(f"/api/reports/{valid.name}").json()
            self.assertEqual(detail["items"]["delivery"]["score_100"], 75)
            for d in (bad_json, bad_dates, bad_shape, bad_error, bad_number, bad_text):
                with self.subTest(sid=d.name):
                    self.assertEqual(rows[d.name]["status"], "FAILED")
                    self.assertEqual(rows[d.name]["error"]["code"], "ReportCorrupted")
                    detail = client.get(f"/api/reports/{d.name}")
                    self.assertEqual(detail.status_code, 200)
                    self.assertEqual(detail.json()["error"], rows[d.name]["error"])
                    self.assertEqual(client.get(f"/api/jobs/{d.name}").json()["status"], "error")
            self.assertEqual(rows[saved_failure.name]["error"], failure["error"])
            self.assertEqual(client.get(f"/api/reports/{saved_failure.name}").json()["error"], failure["error"])
            self.assertNotIn(pending.name, rows)
            self.assertEqual(client.get(f"/api/jobs/{pending.name}").status_code, 404)
            self.assertEqual(client.get(f"/api/reports/{pending.name}").status_code, 404)

        self.assertEqual((bad_json / "report.json").read_text(), "{")
        self.assertEqual((bad_error / "error.json").read_bytes(), b"\xff")

    def test_report_list_cursor_stays_stable_when_new_report_arrives(self):
        def record(index, project):
            d = self.session(1, index)
            result = {"id": d.name, "title": "리포트", "created": "2026-11-09T14:07:12+09:00",
                      "duration": 60.0, "total": 4.0, "items": {}, "project_id": project}
            (d / "report.json").write_text(json.dumps(result))
            return d.name

        oldest = record(1, "ours")
        newer = record(2, "ours")
        newest = record(3, "ours")
        record(5, "other")
        client = TestClient(server.app)
        endpoint = "/api/projects/ours/reports"
        with patch.object(server, "ENGINE_TOKEN", None):
            first = client.get(endpoint, params={"limit": 2})
            self.assertEqual([row["id"] for row in first.json()], [newest, newer])
            cursor = first.headers[server.REPORT_LIST_CURSOR_HEADER]
            record(6, "ours")
            second = client.get(endpoint, params={"limit": 2, "cursor": cursor})
            self.assertEqual([row["id"] for row in second.json()], [oldest])
            self.assertNotIn(server.REPORT_LIST_CURSOR_HEADER, second.headers)
            self.assertEqual(client.get("/api/projects/other/reports", params={"cursor": cursor}).status_code, 400)
            self.assertEqual(client.get(endpoint, params={"limit": 101}).status_code, 422)

    def test_report_list_limits_files_read_before_continuing(self):
        reports = []
        for index in range(1, 4):
            d = self.session(1, index)
            result = {"id": d.name, "title": "리포트", "created": "2026-11-09T14:07:12+09:00",
                      "duration": 60.0, "total": 4.0, "items": {}, "padding": "a" * 200}
            path = d / "report.json"
            path.write_text(json.dumps(result))
            reports.append(path)
        cap = reports[0].stat().st_size + 1
        client = TestClient(server.app)
        with patch.object(server, "REPORT_LIST_READ_BYTES", cap), patch.object(server, "ENGINE_TOKEN", None):
            cursor = None
            actual = []
            for _ in reports:
                query = {"cursor": cursor} if cursor else {}
                response = client.get("/api/reports", params=query)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json()), 1)
                actual.append(response.json()[0]["id"])
                cursor = response.headers.get(server.REPORT_LIST_CURSOR_HEADER)
            self.assertIsNone(cursor)
            self.assertEqual(actual, sorted((p.parent.name for p in reports), reverse=True))

    def test_report_list_returns_cursor_when_scanned_page_is_empty(self):
        legacy = self.session(1, 1)
        (legacy / "report.json").write_text(json.dumps(
            {"id": legacy.name, "title": "과거 리포트", "created": "2026-11-09T14:07:12+09:00",
             "duration": 60.0, "total": 4.0, "items": {}, "project_id": "ours"}))
        foreign = self.session(1, 2)
        (foreign / "meta.json").write_text(json.dumps({"project_id": "other"}))
        client = TestClient(server.app)
        endpoint = "/api/projects/ours/reports"
        with patch.object(server, "REPORT_LIST_SCAN_LIMIT", 1), patch.object(server, "ENGINE_TOKEN", None):
            first = client.get(endpoint)
            self.assertEqual(first.json(), [])
            cursor = first.headers[server.REPORT_LIST_CURSOR_HEADER]
            second = client.get(endpoint, params={"cursor": cursor})
            self.assertEqual([row["id"] for row in second.json()], [legacy.name])
            self.assertNotIn(server.REPORT_LIST_CURSOR_HEADER, second.headers)

    def test_project_reports_exclude_foreign_and_unbound_results(self):
        client = TestClient(server.app)
        sessions = []
        for index, project in enumerate(("ours", "other", None)):
            d = self.session(1, index)
            result = {"id": d.name, "title": "리포트", "created": "2026-11-09T14:07:12+09:00",
                      "duration": 60.0, "total": 4.0, "items": {}, "project_id": project}
            (d / "report.json").write_text(json.dumps(result))
            sessions.append(d.name)
        with patch.object(server, "ENGINE_TOKEN", None):
            path = "/api/projects/ours/reports"
            self.assertEqual([row["id"] for row in client.get(path).json()], sessions[:1])
            self.assertEqual(client.get(f"{path}/{sessions[0]}").json()["id"], sessions[0])
            for sid in sessions[1:]:
                self.assertEqual(client.get(f"{path}/{sid}").status_code, 404)

    def test_restart_two_processes(self):
        damaged = self.session(2, 1)
        (damaged / "timeline.json").unlink()
        malformed = self.session(2, 2)
        (malformed / "meta.json").write_text("{")
        empty = self.session(2, 3)
        (empty / "media.wav").write_bytes(b"")
        (empty / "meta.json").write_text('{"title": NaN}')
        corrupt_report = self.session(3, 5)
        (corrupt_report / "report.json").write_text("{")
        healthy = self.session(1, 4)
        (healthy / ".report.json.abandoned.tmp").write_text("{")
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
server.analyze = lambda *a, **kw: {"status": "DONE", "title": "복구", "duration": 1.0, "total": None, "items": {}}
with TestClient(server.app) as client:
    assert client.get("/api/rubric").status_code == 200
    server.work_q.join()
    for sid in sys.argv[2:-1]:
        assert client.get(f"/api/jobs/{sid}").json()["status"] == "error"
        assert client.get(f"/api/reports/{sid}").json()["status"] == "FAILED"
    assert client.get("/api/jobs/"+sys.argv[-1]).json()["status"] == "done"
"""
        args = [sys.executable, "-c", code, str(self.data), damaged.name, malformed.name, empty.name,
                corrupt_report.name, healthy.name]
        env = {**os.environ, "ENGINE_TOKEN": "", "RETENTION_DAYS": "30"}
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=30)
        files = [d / "error.json" for d in (damaged, malformed, empty)] + [healthy / "report.json"]
        stamps = [p.stat().st_mtime_ns for p in files]
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=30)
        self.assertEqual(stamps, [p.stat().st_mtime_ns for p in files])

    def test_restart_presigned_source_has_a_retryable_result(self):
        session = self.session(1, 10)
        meta = json.loads((session / "meta.json").read_text())
        meta["source_url"] = "https://media.example/rehearsal.webm"
        (session / "meta.json").write_text(json.dumps(meta))
        (session / "timeline.json").write_text('{"attempt_id": "23"}')

        server._resume_unfinished()

        self.assertEqual(server.job(session.name)["status"], "error")
        result = json.loads((session / "error.json").read_text())
        self.assertEqual(result["attemptId"], "23")
        self.assertEqual(result["error"]["code"], "MediaUrlExpired")

    def test_queue_full_does_not_leave_a_job_or_input(self):
        import queue
        waiting = queue.Queue()
        waiting.put(object())
        source = self.data / "input.wav"
        source.write_bytes(b"test")
        with patch.object(server, "work_q", waiting), patch.object(server, "ANALYSIS_QUEUE_LIMIT", 1):
            with self.assertRaises(server.HTTPException) as status:
                server._queue(source, None, {}, "보통 영상", sid="20261204-100000-0001")

        self.assertEqual(status.exception.status_code, 503)
        self.assertEqual(server.jobs, {})
        self.assertFalse((self.data / "20261204-100000-0001").exists())

    def test_restart_recovers_every_direct_upload_beyond_queue_limit(self):
        # #397 인서 님 리뷰: 미완료 직접 업로드가 대기 한도(4)+1을 넘으면 6번째부터 error.json으로 영영 실패하던 것
        import queue
        waiting = queue.Queue()
        sessions = [self.session(1, i) for i in range(1, server.ANALYSIS_QUEUE_LIMIT + 4)]
        with patch.object(server, "work_q", waiting), patch.object(server, "_read_saved_timeline") as load:
            server._resume_unfinished()
            load.assert_not_called()
            self.assertEqual(waiting.qsize(), len(sessions))
            self.assertEqual([args[2] for args in waiting.queue], [d / "timeline.json" for d in sessions])
            self.assertFalse(any((d / "error.json").exists() for d in sessions))
            self.assertTrue(all(server.jobs[d.name]["stage"] == "QUEUED" for d in sessions))
            # 복구한 작업이 대기 자리를 채운 동안 새 접수는 503(바깥 한도는 그대로)
            source = self.data / "input.wav"
            source.write_bytes(b"test")
            with self.assertRaises(server.HTTPException) as status:
                server._queue(source, None, {}, "보통 영상", sid="20261204-110000-0001")
            self.assertEqual(status.exception.status_code, 503)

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
