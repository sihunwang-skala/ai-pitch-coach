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
