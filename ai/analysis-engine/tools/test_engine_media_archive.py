"""Verify legacy engine media playback, seeking, and expiry with an archive marker."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import server
import media_archive as archive

sid = "20261116-065631-479a"
with tempfile.TemporaryDirectory() as root:
    data = Path(root)
    session = data / sid
    session.mkdir()
    (session / "media.mov").write_bytes(b"old local copy")
    marker = session / archive.MARKER
    marker.write_text("media.mov")
    calls = []

    async def read(d, name, byte_range):
        from starlette.responses import Response
        calls.append((d, name, byte_range))
        return Response(b"12", status_code=206, headers={"Content-Range": "bytes 1-2/4"})

    with patch.object(server, "DATA", data), patch.object(archive, "playback", read):
        client = TestClient(server.app)
        result = client.get(f"/api/media/{sid}", headers={"Range": "bytes=1-2"})
        assert result.status_code == 206 and result.content == b"12"
        assert calls == [(session, "media.mov", "bytes=1-2")]
        with patch.object(archive, "request", side_effect=OSError("unavailable")):
            try:
                server._delete_media(session, "expiry")
            except OSError:
                pass
            else:
                raise AssertionError("storage failure must be retried")
        assert marker.exists() and (session / "media.mov").exists()
        with patch.object(archive, "request") as delete:
            server._delete_media(session, "expiry")
            delete.assert_called_once_with("DELETE", session, "media.mov")
        assert not marker.exists() and not (session / "media.mov").exists()

# A storage outage cannot leave an idempotency key or a recoverable session behind.
with tempfile.TemporaryDirectory() as root, patch.object(server, "DATA", Path(root)), \
        patch.object(server, "idem_ids", {}), patch.object(archive, "TOKEN", "test"), \
        patch.object(archive, "request", side_effect=archive.ArchiveUnavailable("offline")) as signer:
    client = TestClient(server.app)
    for _ in range(2):
        res = client.post("/api/analyze", files={"file": ("recording.mov", b"clip")},
                          data={"idempotency_key": "same-upload"})
        assert res.status_code == 503
        assert not list(Path(root).iterdir()) and not server.idem_ids
    assert [call.args[0] for call in signer.call_args_list] == ["POST", "POST"]
    server._resume_unfinished()
    assert not list(Path(root).iterdir())

    # Even when a later enqueue failure needs a DELETE and that DELETE fails,
    # the incomplete directory is removed and the original error is preserved.
    with patch.object(archive, "save"), patch.object(server, "_start", side_effect=ValueError("enqueue")):
        import io
        from starlette.datastructures import UploadFile
        try:
            server._queue(None, UploadFile(io.BytesIO(b"clip"), filename="v.mov"), {}, "test")
        except ValueError as exc:
            assert str(exc) == "enqueue"
        else:
            raise AssertionError("enqueue failure expected")
    assert signer.call_args.args[0] == "DELETE" and not list(Path(root).iterdir())

# If a delete already holds the lock, answer persistence must wait on a worker.
# (12/2) 엔진 자체 질의응답(/api/qa) 저장 잠금 확인은 그 주소를 지우며 뺌 — 질의응답은 ai/qa-lab
