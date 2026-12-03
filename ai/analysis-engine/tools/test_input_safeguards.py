"""Small, ordinary files exercise input budgets, worker isolation and deletion ordering."""
import asyncio
import io
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch
from zipfile import ZipFile

from fastapi import HTTPException
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server
from analysis import audio, document_limits, document_worker, hwp, messages, timeline


class InputSafeguardsTest(unittest.TestCase):
    def test_document_worker_timeout_keeps_document_retryable(self):
        path = Path("source.pdf")
        with patch.object(server.subprocess, "Popen") as start, patch.object(server.os, "killpg") as kill:
            proc = start.return_value
            proc.wait.return_value = -signal.SIGXCPU
            with self.assertRaises(HTTPException) as exhausted:
                server._run_document_worker("extract", path)
            self.assertEqual(504, exhausted.exception.status_code)
            self.assertFalse(exhausted.exception.headers)
            kill.assert_not_called()

            proc.wait.side_effect = [subprocess.TimeoutExpired("document", 60), 0]
            with self.assertRaises(HTTPException) as timed_out:
                server._run_document_worker("extract", path)
            self.assertEqual(504, timed_out.exception.status_code)
            kill.assert_called_once_with(proc.pid, signal.SIGKILL)

    def test_frame_and_slide_clocks(self):
        rows = [{"t": i / 10} for i in range(12)]
        self.assertEqual(timeline.normalize({"frames": rows}, 2), {"frames": rows})
        for data in ({"frames": [{"t": 1}, {"t": 0}]}, {"frames": [{"t": float("nan")}]},
                     {"slides": [{"t": 4, "end": float("inf")}]}, {"frames": [{"t": 7201, "hd": [1]}]},
                     {"slides": [{"t": 4, "end": 7201}]}, {"slides": [{"t": 4, "end": 3}]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                timeline.normalize(data, 1)
        # Even rows dropped for their shape or for being past EOF count towards admission.
        crowded = [{"t": 3 + i / 10, "ls": [1]} for i in range(3)]
        with patch.object(timeline, "MAX_FRAMES_PER_SECOND", 2), self.assertRaises(ValueError):
            timeline.normalize({"frames": crowded}, 1)
        with patch.object(timeline, "MAX_FRAMES", 2), self.assertRaises(ValueError):
            timeline.normalize({"frames": crowded}, 1)
        client = TestClient(server.app, raise_server_exceptions=False)
        with patch.object(server, "_queue") as submit:
            response = client.post("/api/analyze", files={"file": ("audio.wav", b"x")},
                                       data={"timeline": json.dumps({"slides": [{"t": -1}]})})
            self.assertEqual(response.status_code, 400)
            submit.assert_not_called()

    def test_camera_shapes_and_recording_tail_are_local_adjustments(self):
        hand = [.1, .2, .3, .4, .5]
        first = {"t": 0, "hd": [hand] * 3}
        last = {"t": 2, "hd": [hand] * 4}
        slides = [{"t": 0, "n": 1, "end": 2.5}, {"t": 2.2, "n": 2}]
        raw = {"frames": [first, {"t": .5, "hd": [hand] * 5},
                          {"t": 1, "ls": ["private-coordinate", 1]}, {"t": 1.5, "hd": [[1, 2]]},
                          last, {"t": 2.1}], "slides": slides, "script": "대본"}
        client = TestClient(server.app)
        with patch.object(server, "_queue", return_value="sid") as submit:
            response = client.post("/api/analyze", files={"file": ("audio.wav", b"x")},
                                   data={"timeline": json.dumps(raw)})
        self.assertEqual(response.status_code, 200)
        accepted = submit.call_args.args[2]
        self.assertEqual(accepted["frames"], [first, last, {"t": 2.1}])
        self.assertEqual(accepted["slides"], slides)
        measured = timeline.normalize(accepted, 2, stored=True)
        self.assertEqual(measured["frames"], [first, last])
        self.assertEqual(measured["slides"], [{"t": 0, "n": 1, "end": 2}])
        self.assertEqual(measured["script"], "대본")
        self.assertTrue(measured[timeline.ADJUSTED])
        self.assertEqual(timeline.normalize(measured, 2, stored=True), measured)
        self.assertEqual(slides[0]["end"], 2.5)  # retrying does not mutate the source
        self.assertNotIn(timeline.ADJUSTED, timeline.normalize({timeline.ADJUSTED: True}))

    def test_decoder_exact_boundary_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"MEDIA_TMP_DIR": tmp}):
            path = Path(tmp) / "clip.wav"
            with wave.open(str(path), "wb") as out:
                out.setparams((1, 2, audio.SR, 0, "NONE", ""))
                out.writeframes(b"\0\0" * audio.SR)
            self.assertEqual(len(audio.load_audio(path, max_seconds=1)), audio.SR)
            with self.assertRaises(audio.AudioTooLong):
                audio.load_audio(path, max_seconds=0.5)
            with patch.object(server.practice, "MAX_SEC", 0.25):
                with self.assertRaises(HTTPException):
                    server._probe_audio(path)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_archive_metadata_and_cumulative_xml_budget(self):
        stream = io.BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("Contents/section0.xml", "<section/>")
            archive.writestr("META-INF/manifest.xml", "<manifest/>")
        with patch.object(document_limits, "MAX_ARCHIVE_BYTES", 16):
            with self.assertRaisesRegex(ValueError, "해제량"):
                hwp.hwpx_text(stream.getvalue())
        with patch.object(document_limits, "MAX_ENTRIES", 1):
            with self.assertRaisesRegex(ValueError, "항목 수"):
                messages.pptx_slides(stream)

    def test_document_output_and_page_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hello.txt"
            path.write_text("hello")
            self.assertEqual(server._run_document_worker("extract", path)["result"]["text"], "hello")
            with patch.object(document_limits, "MAX_TEXT_CHARS", 4):
                self.assertIn("error", document_worker.process("extract", path))
            from pypdf import PdfWriter
            writer = PdfWriter()
            writer.add_blank_page(10, 10)
            writer.add_blank_page(10, 10)
            path = Path(tmp) / "hello.pdf"
            writer.write(path)
            with patch.object(document_limits, "MAX_PAGES", 1):
                self.assertIn("쪽", document_worker.process("extract", path)["error"])
                self.assertIn("쪽", document_worker.process("slides", path)["error"])

    def test_chunked_document_intake_and_capacity(self):
        async def check():
            messages_received = []
            async def read_body(scope, receive, send):
                from starlette.formparsers import MultiPartException
                with self.assertRaises(MultiPartException):
                    await receive()
                    await receive()

            async def receive():
                return {"type": "http.request", "body": bytes(33 * 1024), "more_body": True}
            async def send(message):
                messages_received.append(message)

            gate = server.DocumentIntake(read_body)
            scope = {"type": "http", "method": "POST", "path": "/api/extract", "headers": []}
            with patch.object(server, "EXTRACT_MAX_MB", 0):
                await gate(scope, receive, send)
            tickets = [gate.slots.reserve() for _ in range(4)]
            try:
                await gate(scope, receive, send)
                self.assertEqual(messages_received[0]["status"], 503)
                self.assertIn((b"retry-after", b"5"), messages_received[0]["headers"])
            finally:
                for ticket in tickets:
                    gate.slots.release(ticket)
        asyncio.run(check())

    def test_deleted_practice_cannot_recreate_recording(self):
        sid = "20261201-123456-abcd"
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, "DATA", Path(tmp)), \
                patch.object(server, "MEDIA_TMP", Path(tmp) / "media"):
            folder = Path(tmp) / sid
            folder.mkdir()
            (folder / "report.json").write_text(json.dumps({"messages": {"checks": [{"id": "M1"}]}}))
            body = {"message_id": "M1", "practice_id": "p", "audio_url":
                    f"https://{server.MEDIA_BUCKET}.s3.amazonaws.com/practices/1/test.wav"}

            def finish_after_deletion(*args):
                self.assertTrue(server.delete_session(sid)["ok"])
                return {"said_text": "다시 말한 문장"}

            with patch.object(server, "_download"), patch.object(server, "_probe_audio", return_value=True), \
                    patch.object(audio, "load_audio", return_value=[0] * 10), \
                    patch.object(audio, "transcribe", return_value=[]), \
                    patch.object(server.practice, "analyze", side_effect=finish_after_deletion):
                with self.assertRaises(HTTPException) as err:
                    server.practice_clip(sid, body)
            self.assertEqual(err.exception.status_code, 404)
            self.assertFalse(folder.exists())
            self.assertTrue(server.delete_session(sid)["ok"])
            with patch.object(server, "PROJECTS", Path(tmp)):
                self.assertTrue(server.delete_project("1234abcd")["ok"])


if __name__ == "__main__":
    unittest.main()
