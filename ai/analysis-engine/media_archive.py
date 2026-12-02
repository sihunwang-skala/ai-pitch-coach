"""Store engine-owned media through the team's internal object-storage signer."""
import mimetypes
import os

import httpx
from fastapi import HTTPException
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

TOKEN = os.environ.get("ENGINE_ARCHIVE_TOKEN", "")
BASE = os.environ.get("ENGINE_ARCHIVE_BASE_URL", "http://backend:8080").rstrip("/")
MARKER = "archive-name"


class ArchiveUnavailable(OSError):
    """A transient error communicating with the signer or object store."""


def request(method, directory, name, **kwargs):
    try:
        response = httpx.request(method, f"{BASE}/internal/engine-archive/{directory.name}/{name}",
                                 headers={"X-Archive-Token": TOKEN}, timeout=15, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError:
        raise ArchiveUnavailable("엔진 영상 저장소 요청 실패") from None
    return response


def save(directory, name, stream):
    size = stream.seek(0, 2)
    stream.seek(0)
    data = request("POST", directory, name, params={"size": size}).json()
    headers = {**data["headers"], "Content-Length": str(size)}
    try:
        with httpx.Client(timeout=180) as client:
            result = client.put(data["url"], headers=headers, content=iter(lambda: stream.read(1024 * 1024), b""))
            result.raise_for_status()
    except httpx.HTTPError:
        raise ArchiveUnavailable("엔진 미디어 S3 업로드 실패") from None


def archived(directory):
    marker = directory / MARKER
    return marker.read_text().strip() if marker.is_file() else None


def download_url(directory, name):
    return request("GET", directory, name).json()["url"]


async def playback(directory, name, byte_range):
    from starlette.concurrency import run_in_threadpool
    url = await run_in_threadpool(download_url, directory, name)
    client = httpx.AsyncClient(timeout=60)
    try:
        response = await client.send(client.build_request("GET", url, headers={"Range": byte_range} if byte_range else {}), stream=True)
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(502, "보관 영상 연결 실패") from None
    if response.status_code not in (200, 206, 416):
        await response.aclose()
        await client.aclose()
        raise HTTPException(502, "보관 영상 조회 실패")
    headers = {k: response.headers[k] for k in ("content-range", "content-length", "accept-ranges") if k in response.headers}
    headers["X-Media-Source"] = "s3"
    async def close():
        await response.aclose()
        await client.aclose()
    async def chunks():
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await close()
    return StreamingResponse(chunks(), status_code=response.status_code, headers=headers,
                             media_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
                             background=BackgroundTask(close))
