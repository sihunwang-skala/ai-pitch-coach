"""Concurrency and cleanup at the multipart and parser boundaries, using generated documents."""
import asyncio
import io
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import httpx
import starlette.formparsers

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from test_extract_docx import BODY, make_docx
from test_slides_replace import make_pdf, make_pptx


class DocumentIntakeTest(unittest.IsolatedAsyncioTestCase):
    async def test_four_mixed_documents_then_another_and_health(self):
        all_reserved = asyncio.Event()
        started = threading.Event()
        finish = threading.Event()
        reserve = server.DocumentSlots.reserve
        parse = server._run_document_worker
        calls = []
        worker_lock = threading.Lock()

        def observe(slots):
            ticket = reserve(slots)
            if slots.capacity == 2 and len(slots.waiting) == 2:
                all_reserved.set()
            return ticket

        def worker(kind, path):
            self.assertTrue(worker_lock.acquire(blocking=False), "two simultaneous parsers")
            try:
                calls.append(path.suffix)
                if len(calls) == 1:
                    started.set()
                    self.assertTrue(finish.wait(5))
                return parse(kind, path)
            finally:
                worker_lock.release()

        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "PROJECTS", Path(tmp)), \
                patch.object(server, "MEDIA_TMP", Path(tmp) / "spool"), \
                patch.object(server.DocumentSlots, "reserve", observe), \
                patch.object(server, "_run_document_worker", worker):
            server.save_project({"id": "1234abcd"})
            slides = "/api/projects/1234abcd/slides"
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app),
                                         base_url="http://engine") as client:
                def submit(path, name, data):
                    return asyncio.create_task(client.post(path, files={"file": (name, data)}))

                tasks = [submit("/api/extract", "document.docx", make_docx(BODY))]
                try:
                    self.assertTrue(await asyncio.to_thread(started.wait, 3))
                    tasks.extend([submit("/api/extract", "note.txt", b"normal document"),
                                  submit(slides, "slides.pdf", make_pdf()),
                                  submit(slides, "deck.pptx", make_pptx([("test slide", None)]))])
                    await asyncio.wait_for(all_reserved.wait(), 3)
                    overflow = await asyncio.wait_for(submit("/api/extract", "extra.txt", b"next"), 2)
                    self.assertEqual((overflow.status_code, overflow.headers["Retry-After"]), (503, "5"))
                    probe = await asyncio.wait_for(client.get("/api/rubric"), 2)
                    self.assertEqual(probe.status_code, 200)
                finally:
                    finish.set()
                    replies = await asyncio.gather(*tasks)
                self.assertEqual([reply.status_code for reply in replies], [200] * 4)
                self.assertCountEqual(calls, [".docx", ".txt", ".pdf", ".pptx"])
                followup = await submit("/api/extract", "next.txt", b"subsequent upload")
                self.assertEqual(followup.json()["text"], "subsequent upload")
                self.assertEqual(list(server.MEDIA_TMP.iterdir()), [])

    async def test_fifo_and_cancellation_before_and_after_handoff(self):
        entered = asyncio.Event()
        reads = []

        async def handler(scope, receive, send):
            await receive()
            reads.append(scope["name"])
            entered.set()
            await asyncio.Event().wait()

        async def receive():
            return {"type": "http.request", "body": b"document"}

        async def send(message):
            self.fail(f"unexpected rejection: {message}")

        gate = server.DocumentIntake(handler)
        first, second = gate.slots.reserve(), gate.slots.reserve()

        def start(name):
            scope = {"type": "http", "method": "POST", "path": "/api/extract", "headers": [], "name": name}
            return asyncio.create_task(gate(scope, receive, send))

        cancelled, next_in_line = start("cancelled"), start("oldest")
        await asyncio.sleep(0)
        self.assertEqual(len(gate.slots.waiting), 2)
        self.assertEqual(reads, [])
        cancelled.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await cancelled
        last = start("cancelled on handoff")
        await asyncio.sleep(0)
        gate.slots.release(first)
        await asyncio.wait_for(entered.wait(), 2)
        self.assertEqual(reads, ["oldest"])
        gate.slots.release(second)
        last.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await last
        next_in_line.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await next_in_line
        self.assertEqual(reads, ["oldest"])
        self.assertFalse(gate.slots.active)
        self.assertFalse(gate.slots.waiting)

    async def test_expired_queue_does_not_read_or_occupy_a_slot(self):
        async def unexpected(*_):
            self.fail("queued body consumed")

        sent = []
        async def send(message):
            sent.append(message)

        gate = server.DocumentIntake(unexpected)
        first, second = gate.slots.reserve(), gate.slots.reserve()
        scope = {"type": "http", "method": "POST", "path": "/api/extract", "headers": []}
        with patch.object(server, "DOCUMENT_WAIT_SECONDS", .03):
            await gate(scope, unexpected, send)
        self.assertEqual(sent[0]["status"], 503)
        self.assertIn((b"retry-after", b"5"), sent[0]["headers"])
        self.assertFalse(gate.slots.waiting)
        gate.slots.release(first)
        gate.slots.release(second)

    async def test_admission_project_and_parser_share_only_wait_time(self):
        clock = Mock()
        clock.monotonic.return_value = 100
        project_lock = Mock()
        parser_slots = Mock()
        parser_ticket = parser_slots.reserve.return_value
        parser_ticket.wait.return_value = False

        def lock_project(timeout):
            self.assertEqual(timeout, 30)  # 20 seconds in the intake queue
            clock.monotonic.return_value += 10
            return True

        project_lock.acquire.side_effect = lock_project

        async def body():
            clock.monotonic.return_value += 40  # slow but valid transfer
            return {"type": "http.request", "body": b"document"}

        async def handler(scope, receive, send):
            await receive()
            file = server.UploadFile(filename="deck.pdf", file=io.BytesIO(b"sample"))
            with self.assertRaises(server.HTTPException) as failure:
                await asyncio.to_thread(server.upload_slides, "1234abcd", file)
            self.assertEqual(failure.exception.status_code, 503)

        gate = server.DocumentIntake(handler)
        first, second = gate.slots.reserve(), gate.slots.reserve()
        scope = {"type": "http", "method": "POST", "path": "/api/projects/1234abcd/slides", "headers": []}
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "MEDIA_TMP", Path(tmp)), \
                patch.object(server, "time", clock), patch.object(server, "_document_slot", parser_slots), \
                patch.object(server, "project_lock", return_value=project_lock), \
                patch.object(server, "get_project", return_value={"id": "1234abcd"}):
            pending = asyncio.create_task(gate(scope, body, None))
            await asyncio.sleep(0)
            clock.monotonic.return_value += 20
            gate.slots.release(first)
            await asyncio.wait_for(pending, 2)
        gate.slots.release(second)
        project_lock.release.assert_called_once()
        parser_ticket.wait.assert_called_once_with(20)
        parser_slots.release.assert_called_once_with(parser_ticket)

    async def test_slow_and_interrupted_uploads_close_spools(self):
        files = []
        create_spool = starlette.formparsers.SpooledTemporaryFile

        def spool(*args, **kwargs):
            file = create_spool(*args, **kwargs)
            files.append(file)
            return file

        req = httpx.Request("POST", "http://engine/api/extract", files={"file": ("test.txt", b"document text")})
        body = req.read()
        async def chunks(stalled):
            yield body[:-10]
            if stalled:
                await asyncio.Event().wait()
            else:
                await asyncio.sleep(.06)
                yield body[-10:]

        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "MEDIA_TMP", Path(tmp)), \
                patch.object(starlette.formparsers, "SpooledTemporaryFile", spool), \
                patch.object(server, "DOCUMENT_WAIT_SECONDS", .02):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app),
                                         base_url="http://engine") as client:
                with patch.object(server, "DOCUMENT_RECEIVE_SECONDS", .05):
                    bad = await client.post("/api/extract", headers=req.headers, content=chunks(True))
                    self.assertEqual((bad.status_code, bad.headers["Retry-After"]), (503, "5"))
                good = await client.post("/api/extract", headers=req.headers, content=chunks(False))
                self.assertEqual(good.json()["text"], "document text")
        self.assertEqual(len(files), 2)
        self.assertTrue(all(file.closed for file in files))


if __name__ == "__main__":
    unittest.main()
