"""Q&A restart recovery with the on-disk database and a fake model."""
import asyncio
import sqlite3
import time
from contextlib import closing
from copy import deepcopy

from fastapi.testclient import TestClient

from qa_lab.service.app import create_app
from qa_lab.service.report_archive import KEEP_REPORTS, RETENTION_S, ReportArchive
from qa_lab.service.talks import TalkStore

TOKEN = "archive-test-token-123456789"
HEADERS = {"X-QA-Token": TOKEN}
START = {"talk_id": "archive", "account_id": "41", "proposal_text": "보관하지 않는 원문"}
REPORT = "/api/talk/archive/report"


def fake_caller(spec):
    async def ask(system, user):
        return {}
    return ask


def test_restart_serves_completed_report_and_marks_interrupted_grade_failed(monkeypatch, tmp_path):
    db = tmp_path / "reports.sqlite3"
    monkeypatch.setenv("QA_REPORT_ARCHIVE_DB", str(db))
    monkeypatch.setenv("QA_TOKEN", TOKEN)
    monkeypatch.setenv("QA_PANEL", "0")

    async def finish_one_practice():
        store = TalkStore(caller=fake_caller)
        assert store.start(START)[0] == 200
        talk = store.talks["archive"]
        talk.finish_practice([{"question": "기준은 무엇인가요?", "answer": "저장할 답변입니다."}])
        await talk.wait_grading()
        assert store.report("archive")[1]["status"] == "ready"
        status, review = store.next_round("archive", {"add": ["다음 연습에서 물을 질문?"]})
        assert status == 200
        saved_review = deepcopy(review["review_state"])
        assert talk.reserve_report() == 2
        assert store.report("archive")[1]["status"] == "grading"
        talk.close()
        return saved_review

    expected_review = asyncio.run(finish_one_practice())
    assert db.stat().st_mode & 0o777 == 0o600
    assert "보관하지 않는 원문".encode() not in db.read_bytes()
    restarted = TalkStore(caller=fake_caller)
    with TestClient(create_app(restarted)) as client:
        assert client.get(REPORT).status_code == 401
        assert client.get(REPORT, headers=HEADERS).json()["status"] == "failed"
        ready = client.get(REPORT, params={"practice": 1}, headers=HEADERS).json()
        assert ready["status"] == "ready" and ready["practices"] == [1, 2]
        assert ready["practiced_at"] == ready["practice_dates"]["1"]
        assert ready["review_state"] == expected_review
        assert ready["sets"][0]["items"][0]["question"] == "기준은 무엇인가요?"
        assert client.get(REPORT, params={"practice": 9}, headers=HEADERS).status_code == 404
        assert client.post("/api/talk/start", json=START | {"account_id": "42"}, headers=HEADERS).status_code == 409
        assert client.delete("/api/talk/archive", headers=HEADERS).status_code == 200
        assert client.get(REPORT, headers=HEADERS).status_code == 409


def test_restored_talk_does_not_reuse_a_practice_and_deleted_grade_cannot_reappear(monkeypatch, tmp_path):
    monkeypatch.setenv("QA_REPORT_ARCHIVE_DB", str(tmp_path / "reports.sqlite3"))

    async def run():
        store = TalkStore(caller=fake_caller)
        assert store.start(START)[0] == 200
        assert store.start(START | {"talk_id": "other"})[0] == 200
        last_talk = store.talks["archive"]
        assert last_talk.reserve_report() == 1
        store.talks["other"].reserve_report()
        last_talk.used -= store.idle_s + 1
        store._expire()
        assert store.report("archive")[1]["status"] == "failed"
        assert store.start(START)[0] == 200
        restored = store.talks["archive"]
        assert restored.reserve_report() == 2
        assert store.delete("archive")[0] == 200
        restored.set_report(2, {"status": "ready", "sets": []})
        assert store.report("archive")[0] == 409
        assert store.report("other")[1]["status"] == "grading"
        store.delete("other")

    asyncio.run(run())


def test_archive_bounds_reports_and_physically_prunes_after_expiry(monkeypatch, tmp_path):
    db = tmp_path / "reports.sqlite3"
    archive = ReportArchive(str(db))
    now = time.time()
    monkeypatch.setattr("qa_lab.service.report_archive.time.time", lambda: now)
    for practice in range(1, KEEP_REPORTS + 2):
        archive.save_report("talk", practice, "date", {"status": "ready"}, "41", {"review_state": {"practice": practice}})
    assert sorted(archive.practice_dates("talk")) == list(range(2, KEEP_REPORTS + 2))
    assert archive.load_report("talk", 1) is None
    now += RETENTION_S + 1
    assert archive.practice_dates("talk") == {}
    assert archive.load_review("talk") == (None, {})
    archive.expire()
    with closing(sqlite3.connect(db)) as connection:
        assert not connection.execute("SELECT 1 FROM reports").fetchone()
        assert not connection.execute("SELECT 1 FROM review_states").fetchone()


def test_unavailable_archive_preserves_live_report_and_delete_can_retry(monkeypatch, tmp_path):
    path = tmp_path / "archive"
    path.mkdir()
    db = path / "reports.sqlite3"
    monkeypatch.setenv("QA_REPORT_ARCHIVE_DB", str(db))
    monkeypatch.setenv("QA_PANEL", "0")

    async def run():
        store = TalkStore(caller=fake_caller)
        assert store.start(START)[0] == 200
        talk = store.talks["archive"]
        talk.finish_practice([{"question": "질문?", "answer": "답변"}])
        await talk.wait_grading()
        # Simulate a missing mount without deleting any of the archived records.
        offline = path.rename(tmp_path / "offline")
        assert store.report("archive")[1]["status"] == "ready"
        assert store.delete("archive")[0] == 503
        assert talk.deleted
        offline.rename(path)
        assert store.delete("archive")[0] == 200
        assert store.report("archive")[0] == 409

    asyncio.run(run())
