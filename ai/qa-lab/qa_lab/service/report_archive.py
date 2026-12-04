"""Short-lived handoff to PostgreSQL for Q&A reports the backend has not fetched yet."""
import asyncio
from contextlib import closing, contextmanager
import json
import logging
import os
import sqlite3
import time

log = logging.getLogger(__name__)
KEEP_REPORTS = 20
RETENTION_S = 6 * 3600
MAX_PAYLOAD_BYTES = 2 * 1024 * 1024
MAX_PAGES = 16_384  # 64 MiB of 4 KiB pages, plus SQLite's rollback journal on the 1 GiB volume.


class ReportArchive:
    def __init__(self, path: str):
        self.path = path
        self._operation_lock = asyncio.Lock()

    async def run(self, operation, *args):
        """Run one SQLite operation at a time off the event loop."""
        await self._operation_lock.acquire()
        job = asyncio.create_task(asyncio.to_thread(operation, *args))

        def finished(task):
            # Cancelling the caller cannot stop a thread already writing to SQLite.
            # Keep the lock until the worker exits so a later delete wins.
            self._operation_lock.release()
            if not task.cancelled():
                task.exception()

        job.add_done_callback(finished)
        return await asyncio.shield(job)

    @contextmanager
    def _connect(self, *, write=False):
        os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.path, timeout=0.25)) as db, db:
            if write:
                db.execute("PRAGMA page_size=4096")
                db.execute(f"PRAGMA max_page_count={MAX_PAGES}")
                db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS reports (
                talk_id TEXT NOT NULL, practice INTEGER NOT NULL, practiced_at TEXT NOT NULL,
                expires_at REAL NOT NULL, payload BLOB NOT NULL, PRIMARY KEY (talk_id, practice))""")
            db.execute("""CREATE TABLE IF NOT EXISTS review_states (
                talk_id TEXT PRIMARY KEY, owner TEXT NOT NULL, expires_at REAL NOT NULL, payload BLOB NOT NULL)""")
            yield db

    @staticmethod
    def _encode(value):
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError("Q&A report archive payload exceeds its size limit")
        return raw

    def save_report(self, talk_id, practice, practiced_at, report, owner, review=None):
        """Write the grade and any updated review state together."""
        raw = self._encode(report)
        review_raw = self._encode(review) if review is not None else None
        expires = time.time() + RETENTION_S
        with self._connect(write=True) as db:
            db.execute("""INSERT INTO reports VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(talk_id, practice) DO UPDATE SET expires_at=excluded.expires_at,
                payload=excluded.payload""", (talk_id, practice, practiced_at, expires, raw))
            if review_raw is not None:
                self._save_review(db, talk_id, owner, expires, review_raw)
            elif report["status"] == "grading":
                # Claim the talk even when its first grade has not finished.
                db.execute("INSERT OR IGNORE INTO review_states VALUES (?, ?, ?, ?)",
                           (talk_id, owner, expires, b"{}"))
                db.execute("UPDATE review_states SET expires_at = ? WHERE talk_id = ?", (expires, talk_id))
            db.execute("""DELETE FROM reports WHERE talk_id = ? AND practice < (
                SELECT practice FROM reports WHERE talk_id = ? ORDER BY practice DESC LIMIT 1 OFFSET ?)""",
                       (talk_id, talk_id, KEEP_REPORTS - 1))

    @staticmethod
    def _save_review(db, talk_id, owner, expires, raw):
        db.execute("""INSERT INTO review_states VALUES (?, ?, ?, ?)
            ON CONFLICT(talk_id) DO UPDATE SET expires_at=excluded.expires_at, payload=excluded.payload""",
                   (talk_id, owner, expires, raw))

    def update_review(self, talk_id, owner, review):
        raw = self._encode(review)
        with self._connect(write=True) as db:
            db.execute("""UPDATE review_states SET payload = ?
                WHERE talk_id = ? AND owner = ? AND expires_at > ?""", (raw, talk_id, owner, time.time()))

    def practice_dates(self, talk_id):
        with self._connect() as db:
            return dict(db.execute("""SELECT practice, practiced_at FROM reports
                WHERE talk_id = ? AND expires_at > ? ORDER BY practice DESC LIMIT ?""",
                                   (talk_id, time.time(), KEEP_REPORTS)))

    def load_report(self, talk_id, practice):
        with self._connect() as db:
            row = db.execute("SELECT payload FROM reports WHERE talk_id = ? AND practice = ? AND expires_at > ?",
                             (talk_id, practice, time.time())).fetchone()
        if row is None:
            return None
        report = json.loads(row[0])
        # A stored grading marker without a live task was interrupted by a restart.
        return {"status": "failed"} if report["status"] == "grading" else report

    def load_review(self, talk_id):
        with self._connect() as db:
            row = db.execute("SELECT owner, payload FROM review_states WHERE talk_id = ? AND expires_at > ?",
                             (talk_id, time.time())).fetchone()
        return (row[0], json.loads(row[1])) if row is not None else (None, {})

    def delete(self, talk_id):
        with self._connect(write=True) as db:
            deleted = db.execute("DELETE FROM reports WHERE talk_id = ?", (talk_id,)).rowcount
            db.execute("DELETE FROM review_states WHERE talk_id = ?", (talk_id,))
        return bool(deleted)

    def expire(self):
        now = time.time()
        try:
            with self._connect(write=True) as db:
                db.execute("DELETE FROM reports WHERE expires_at <= ?", (now,))
                db.execute("DELETE FROM review_states WHERE expires_at <= ?", (now,))
        except (OSError, sqlite3.Error) as error:
            log.warning("Q&A report archive cleanup failed (%s)", type(error).__name__)
