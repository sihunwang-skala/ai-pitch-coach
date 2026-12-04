"""로컬 서버: 화면(web/) 제공 + 분석 작업 접수 + 리포트 저장.

실행: .venv/bin/uvicorn server:app --port 8000   →  http://localhost:8000
"""
import asyncio
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
import heapq
import hmac
import json
import logging
import math
import os
import queue
import re
import secrets
import shutil
import signal
import sys
import subprocess
import tempfile
import media_archive as archive
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from itertools import islice
from typing import Annotated
from urllib.parse import unquote, urlsplit

import httpx
import numpy as np
from fastapi import Body, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.formparsers import MultiPartException

from analysis import audio as A
from analysis import clock, timeline as timeline_schema
from analysis.clock import KST, kst
from analysis import coach_chat, llm, qa, rules, strategy  # rules: 이름 목록 칸 나누기(규정 점검 입력칸, 구현기록 140)
from analysis import qa_materials as QM  # 발표 전 문서끼리 질문 재료 API (구현기록 184)
from analysis import coverage  # 리허설 전 배점 지도 API (구현기록 196)
from analysis import script_rewrite  # 스크립트 한 장 AI로 고치기 (12/2 인서 요청)
from analysis import messages as M, plans, practice
from analysis.document_limits import MAX_RESULT_BYTES
from analysis.document_worker import pdf_text, pdf_text_pages  # offline evaluation tools
from analysis.pipeline import RUBRIC_PATH, SCHEMA_VERSION, analyze
from analysis import scoring  # 목록 행의 total_100 계산 (구현기록 100)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "sessions"
PROJECTS = ROOT / "data" / "projects"
QA = ROOT / "data" / "qa"
for d in (DATA, PROJECTS, QA):
    d.mkdir(parents=True, exist_ok=True)
# 영상 보관 기간(일). 지나면 영상만 지우고 수치·전사문은 남긴다 (과제 설명서 진행 가이드: 촬영 동의·보관·삭제)
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30"))
RETENTION_CHECK_SECONDS = 3600
# 영상 주소로 받기 (백엔드가 발급한 S3 presigned GET, 구현기록 60). 아무 주소나 받으면 엔진이 내부망을 대신 열어 주게 되므로
# 팀 버킷의 정해진 경로만 받는다: <버킷>.s3[.<리전>].amazonaws.com/<접두어>… 또는 s3[.<리전>].amazonaws.com/<버킷>/<접두어>…
MEDIA_BUCKET = os.environ.get("MEDIA_BUCKET", "skala-gj-finalproj-g3-1")
MEDIA_PREFIX = os.environ.get("MEDIA_PREFIX", "videos/")
# 부분 연습 녹음 경로(W-E3, 작업문서 C6: practices/{attemptId}/{practiceId}.{webm|ogg|m4a|wav}). 엔진 읽기 권한은 지원 님 W-J6
PRACTICE_PREFIX = os.environ.get("PRACTICE_PREFIX", "practices/")
MEDIA_URL_HOSTS = [h.strip().lower() for h in os.environ.get("MEDIA_URL_HOSTS", "").split(",") if h.strip()]  # 로컬 시험용: 정확히 같은 호스트면 버킷 검사 생략
MEDIA_URL_ALLOW_HTTP = os.environ.get("MEDIA_URL_ALLOW_HTTP") == "1"  # 로컬 시험용. 배포는 https만
# 영상 크기 한도(MB). 3584 = 백엔드·화면 영상 한도 3GiB(3072MB, VideoService.MAX_SIZE_BYTES, #294) + 여유 512MB.
# 엔진은 늘 백엔드보다 조금 크게 둔다: 크기 초과는 백엔드가 먼저 막아 사용자에게 알맞은 문구("3GB까지")가 나가고,
# 엔진에서 막히는 일(뒤늦은 분석 실패)이 없게. 예전 2048은 백엔드 1GiB보다 컸는데, #294로 백엔드가 올라가며 거꾸로 됨(12/3).
# 임시 디스크(MEDIA_TMP_DIR emptyDir)도 이보다 넉넉해야 함: 받기는 분석 lock 밖이라 두 건(백엔드 동시 분석 2)이 같이 받으면 2배 →
# 배포 engine-media를 8Gi 이상으로 늘린 뒤에 이 기본값을 올린다(#295 인서 님 리뷰 P1). 디스크가 작은 환경은 MEDIA_MAX_MB를 낮춰 둔다
# 단위: 여기 MB는 모두 MiB(× 1024 × 1024) — 백엔드도 같은 단위라 그대로 비교된다
MEDIA_MAX_MB = int(os.environ.get("MEDIA_MAX_MB", "3584"))
# RFP·제안서 글 뽑기(/api/extract) 크기 한도(MB). 320 = 백엔드 문서 한도 300MB + 여유 20MB (영상과 같은 이유로 백엔드보다 조금 크게).
# 백엔드는 #294에서 RFP·제안서(MAX_TEXT_DOCUMENT_BYTES)를 우선 80MiB로 두고, 이 엔진이 배포된 뒤 300MiB로 올린다(인서 님 #295 댓글).
# 발표 자료(MAX_SLIDES_BYTES 300MB)는 /slides로 와서 이 한도와 상관없다. 예전 80MB면 80~300MB 문서가 엔진 400 → 백엔드가 "사용자 파일 문제"로 보고
# 빈 글을 넣어, 숫자 대조·질의응답에 글이 안 들어갔다(12/3)
EXTRACT_MAX_MB = int(os.environ.get("EXTRACT_MAX_MB", "320"))
# 영상 길이 상한(분). 넘으면 받아 적기·AI 판정 전에 실패로 끝낸다 — 긴 영상 한 건이 GPU·OpenAI 비용을 크게 쓰지 않게(팀 사용량 제한 2번, 11/30).
# 20분: 팀 시험 영상은 15분까지(결정기록 27)이고 실제 제안 발표는 그보다 짧아, 여유를 두고 20분. 0이면 확인하지 않는다
MAX_VIDEO_MIN = float(os.environ.get("MAX_VIDEO_MIN", "20"))
# 받은 영상은 PVC가 아니라 임시 디스크(emptyDir)에 두고, 분석 성공·실패와 관계없이 지운다. 리포트·전사문·감지 결과는 PVC(DATA)
MEDIA_TMP = Path(os.environ.get("MEDIA_TMP_DIR", "/tmp/engine-media"))
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx INFO 로그는 요청 주소 전체(서명 포함)를 찍는다
MEDIA_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".m4a", ".mp3", ".wav", ".ogg"}  # .ogg: 부분 연습 녹음(W-E3)

import api_docs as D  # noqa: E402  Swagger 문서용 (응답은 바꾸지 않음, 구현기록 42)


@asynccontextmanager
async def lifespan(app):
    if not ENGINE_TOKEN and not local_without_token():
        raise RuntimeError("ENGINE_TOKEN must be configured before starting the analysis engine")
    # 첫 정리를 끝낸 뒤 복구 작업이 분석 잠금을 잡도록 한다.
    purge_old_media()
    _resume_unfinished()
    stop = asyncio.Event()

    async def maintain_retention():
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=RETENTION_CHECK_SECONDS)
            except asyncio.TimeoutError:
                await asyncio.to_thread(purge_old_media)

    task = asyncio.create_task(maintain_retention())
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(lifespan=lifespan, title="발표 코칭 분석 엔진 API", version=f"report 형식 {SCHEMA_VERSION}", openapi_tags=D.TAGS,
              description="영상·발표 자료·스크립트로 발표를 분석해 report.json을 만든다. 기본 흐름: "
                          "POST /api/analyze → GET /api/jobs/{id}가 done → GET /api/reports/{id}. "
                          "칸 설명: docs/report_json_형식_1.0.md, 인계 문서 부록 B·C")
jobs: dict[str, dict] = {}
lock = threading.Lock()  # Whisper·LLM을 동시에 두 개 돌리지 않는다


@app.exception_handler(archive.ArchiveUnavailable)
async def archive_unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "영상 저장소 연결 실패. 잠시 뒤 다시 시도해 주세요."})


def _safe_url(url):
    """기록용 주소: presigned 주소의 ?뒤(서명·자격 증명)는 남기지 않는다."""
    u = urlsplit(url)
    return f"{u.scheme}://{u.hostname or ''}{u.path}"


S3_HOST = re.compile(r"s3([.-][a-z0-9-]+)?\.amazonaws\.com")


def _media_key(u):
    """팀 버킷 주소면 객체 키, 아니면 None."""
    host, path = (u.hostname or "").lower(), unquote(u.path)
    if host.startswith(MEDIA_BUCKET + ".") and S3_HOST.fullmatch(host[len(MEDIA_BUCKET) + 1:]):
        return path.lstrip("/")
    if S3_HOST.fullmatch(host) and path.startswith(f"/{MEDIA_BUCKET}/"):
        return path[len(MEDIA_BUCKET) + 2:]
    return None


def _check_media_url(url, prefix=None):
    """받을 수 있는 영상 주소인지 보고 확장자를 돌려준다. 안 되면 400.
    prefix: 버킷 안 허용 경로(기본 MEDIA_PREFIX "videos/"). 부분 연습 녹음은 PRACTICE_PREFIX "practices/"(W-E3, C6 S3 키)"""
    prefix = prefix or MEDIA_PREFIX
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower()
    except ValueError:
        raise HTTPException(400, "영상 주소가 잘못됨")
    if u.scheme != "https" and not (MEDIA_URL_ALLOW_HTTP and u.scheme == "http"):
        raise HTTPException(400, "영상 주소는 https만 받음")
    if host not in MEDIA_URL_HOSTS:
        key = _media_key(u)
        if key is None or not key.startswith(prefix) or ".." in key.split("/"):
            raise HTTPException(400, f"팀 버킷({MEDIA_BUCKET}/{prefix}) 주소만 받음: {_safe_url(url)}")
    ext = Path(unquote(u.path)).suffix.lower()
    return ext if ext in MEDIA_EXTS else ".mp4"


class VideoTooLong(RuntimeError):
    """영상이 MAX_VIDEO_MIN분을 넘음. error.json의 code가 이 이름이라 백엔드가 다른 실패와 나눌 수 있다(다시 요청해도 같은 결과)."""


class VideoLengthUnknown(RuntimeError):
    """상한이 켜져 있는데 영상 길이를 확인하지 못함. 비용 상한이 뚫리지 않게 분석하지 않고 끝낸다(#118 리뷰, 지원)."""


def _media_seconds(media, stop_after=None, timeout=300):
    """영상 길이(초) = 모든 트랙(소리·화면) 중 가장 늦게 끝나는 시각. 모르면 None.
    ① ffprobe의 컨테이너 길이(mp4·mov 등은 바로 나옴. 컨테이너 길이는 트랙 중 가장 긴 것)
    ② 없으면(브라우저 MediaRecorder로 찍은 webm은 길이 칸이 비어 있는 경우가 많다) 패킷 시각을 처음부터 흘려 읽어
       패킷 끝(pts + duration)의 최댓값. 디코딩 없이 패킷 머리만 읽어 빠르다(실제 5.5분 녹화 0.2초).
       - stop_after(초)를 넘는 패킷이 나오면 그 자리에서 ffprobe를 끝내고 그 값을 돌려준다(상한 초과만 알면 됨)
       - 넘지 않았으면 정상 EOF(종료 상태 0)까지 읽었을 때만 길이로 인정한다
       #118 리뷰(지원) 고침 이력: 소리만 디코딩 → 화면이 더 길거나 소리 없는 영상을 짧게 잡음 / -read_intervals로 잘라 읽기 →
       녹화 일시정지로 시각이 크게 빈 파일(0~1초, 9~10초)을 범위 안 마지막 패킷(1초)으로 짧게 판정. 그래서 흘려 읽기로 바꿈.
       패킷 목록을 메모리에 모으지 않는다(한 줄씩 읽고 버림)
    프로세스가 0이 아닌 상태로 끝나면(깨진 파일) 또는 timeout초가 지나면 중간까지 읽은 값을 쓰지 않고 None"""
    import subprocess
    try:
        r = subprocess.run(["ffprobe", "-v", "error", *A.MEDIA_INPUT_OPTIONS, "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
                           capture_output=True, text=True, timeout=60)
        out = r.stdout.strip()
        if r.returncode == 0 and out and out != "N/A" and float(out) > 0:
            return float(out)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    try:
        proc = subprocess.Popen(["ffprobe", "-v", "error", *A.MEDIA_INPUT_OPTIONS, "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0",
                                 str(media)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return None
    # 시간 초과: 읽는 동안 멈춘 ffprobe를 타이머가 끝낸다(끝내면 stdout이 닫혀 아래 반복이 끝나고, 종료 상태가 0이 아니라 None)
    timed_out = threading.Event()

    def _kill():
        timed_out.set()
        proc.kill()
    timer = threading.Timer(timeout, _kill)
    timer.start()
    end = None
    try:
        for line in proc.stdout:
            pts, _, dur = line.strip().partition(",")
            try:
                t = float(pts) + (float(dur) if dur and dur != "N/A" else 0.0)
            except ValueError:
                continue  # pts가 N/A인 패킷
            end = t if end is None or t > end else end
            if stop_after is not None and end > stop_after:
                return end  # 상한 초과 확정: 나머지는 읽지 않는다(finally에서 프로세스 정리)
        return end if proc.wait() == 0 and not timed_out.is_set() and end and end > 0 else None
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdout.close()


def _check_length(media):
    """MAX_VIDEO_MIN을 넘으면 VideoTooLong, 길이를 못 재면 VideoLengthUnknown. 0이면 확인하지 않는다."""
    if MAX_VIDEO_MIN <= 0:
        return None
    limit = MAX_VIDEO_MIN * 60
    sec = _media_seconds(media, stop_after=limit)
    if sec is None:
        raise VideoLengthUnknown("영상 길이를 확인하지 못함 — 파일이 깨졌거나 읽을 수 없는 형식(mp4로 다시 올려 주세요)")
    if sec > limit:
        # 패킷을 흘려 읽을 때는 상한을 넘는 순간 멈춰 실제 길이를 모르므로 "넘음"만 적는다
        raise VideoTooLong(f"영상이 {limit / 60:g}분을 넘음 — {limit / 60:g}분 이하로 올려 주세요")
    return sec


class MediaUrlExpired(RuntimeError):
    """presigned 주소 만료(또는 거부). 백엔드는 저장한 객체 키로 주소를 다시 발급해 새로 요청한다."""


class MediaRejected(RuntimeError):
    """받은 파일 자체가 쓸 수 없음(크기 한도 초과·빈 파일) — 같은 파일로 다시 해도 같다(확정 실패).
    RuntimeError를 상속해 예전처럼 RuntimeError로 잡는 곳(리허설 분석 _run 등)은 그대로 동작한다.
    다시 말하기(practice_clip)는 문구가 아니라 이 형식으로 400을 나눈다(#353 승민 님 리뷰)"""


def _url_expired(url):
    """presigned 주소의 X-Amz-Date + X-Amz-Expires가 지났나. 표시가 없으면 False(받아 보고 403으로 판단)."""
    from urllib.parse import parse_qs
    q = {k.lower(): v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    try:
        t = datetime.strptime(q["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= t + timedelta(seconds=int(q["x-amz-expires"]))
    except (KeyError, ValueError):
        return False


def _download(url, dest, max_mb=None):
    """주소에서 영상을 받아 dest에 쓴다. 넘겨주기(redirect)는 따라가지 않는다(허용 호스트 밖으로 새지 않게).
    오류 문구에 주소의 ?뒤가 들어가지 않게 직접 만든다."""
    max_mb = MEDIA_MAX_MB if max_mb is None else max_mb
    limit = max_mb * 1024 * 1024
    got = 0
    if _url_expired(url):
        raise MediaUrlExpired(f"영상 주소 만료(대기 중) ({_safe_url(url)})")
    try:
        with httpx.stream("GET", url, follow_redirects=False, timeout=httpx.Timeout(60.0, connect=10.0)) as r:
            if r.status_code == 403:
                raise MediaUrlExpired(f"영상 주소 거부(HTTP 403, 만료 가능) ({_safe_url(url)})")
            if r.status_code != 200:
                raise RuntimeError(f"영상 받기 실패: HTTP {r.status_code} ({_safe_url(url)})")
            # 크기를 미리 알려 주면(S3는 늘 줌) 받기 전에 막는다 — 한도 넘는 영상을 수 GB 받아 임시 디스크를 쓰지 않게(#295 인서 님 리뷰).
            # 알려 주지 않거나 거짓이어도 아래에서 받은 양으로 다시 막는다
            try:
                declared = int(r.headers.get("content-length") or 0)
            except ValueError:
                declared = 0
            if declared > limit:
                raise MediaRejected(f"영상이 {max_mb}MB를 넘음")
            with dest.open("wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    got += len(chunk)
                    if got > limit:
                        raise MediaRejected(f"영상이 {max_mb}MB를 넘음")
                    f.write(chunk)
    except httpx.HTTPError as e:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"영상 받기 실패: {type(e).__name__} ({_safe_url(url)})") from None
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if got == 0:
        dest.unlink(missing_ok=True)
        raise MediaRejected(f"받은 영상이 비어 있음 ({_safe_url(url)})")


# 리포트 전송의 백엔드 상한(EngineClient.MAX_REPORT_BYTES)과 같이 조정한다.
MAX_REPORT_BYTES = 32 * 1024 * 1024


class ReportSizeExceeded(ValueError):
    def __init__(self):
        super().__init__("리포트가 저장·조회할 수 있는 크기 한도를 넘었어요.")


class _ReportWriter:
    def __init__(self, stream):
        self.stream = stream
        self.count = 0

    def write(self, chunk):
        data = chunk.encode("utf-8")
        self.count += len(data)
        if self.count > MAX_REPORT_BYTES:
            raise ReportSizeExceeded()
        self.stream.write(data)

    def flush(self):
        self.stream.flush()


def _read_report_text(path, budget=None):
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > MAX_REPORT_BYTES:
            raise ReportSizeExceeded()
        if budget is not None:
            budget.reserve(size + 1)
        raw = stream.read(size + 1)
        if len(raw) > MAX_REPORT_BYTES:
            raise ReportSizeExceeded()
        if len(raw) != size:
            raise ValueError("읽는 중에 리포트의 크기가 바뀌었어요.")
    return raw.decode("utf-8")


def _write_result(path, result):
    """같은 디렉터리의 임시 파일에 저장을 마친 뒤 결과를 한 번에 공개한다."""
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent,
                                         prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            writer = _ReportWriter(stream)
            json.dump(result, writer, ensure_ascii=False, allow_nan=False)
            writer.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _read_saved_timeline(path):
    saved = json.loads(path.read_text())
    if not isinstance(saved, dict):
        raise ValueError("timeline.json 형식 오류")
    return saved


def _run(sid, media, timeline, title, url=None):
    job = jobs[sid]
    srt = DATA / sid / "srt_words.json"  # 사람이 고친 자막이 있으면 전사 대신 쓴다
    live_f = DATA / sid / "live_words.json"  # 녹화 중 받아 적은 단어가 있으면 그것을 쓰고 빠진 구간만 다시 (2단계 A)
    archived_name = None
    temporary_media = None
    try:
        if isinstance(timeline, Path):
            saved_path = timeline
            timeline = {}
            timeline = _read_saved_timeline(saved_path)
        archived_name = archive.archived(DATA / sid)
        if archived_name:
            url = archive.download_url(DATA / sid, archived_name)
        if url:
            MEDIA_TMP.mkdir(parents=True, exist_ok=True)
            media = MEDIA_TMP / f"{sid}{media.suffix}"
            temporary_media = media
        if url:  # 분석 lock 밖에서 받는다. 받는 동안 다른 요청(실시간 자막 등)이 막히지 않게
            job.update(step="영상 받는 중", stage="TRANSCRIBING")  # 영상 받기도 화면에서는 "받아쓰기" 단계 (구현기록 87)
            _download(url, media)
        # 길이 확인은 lock 밖·받아 적기 전에: 긴 영상이 앞 작업을 기다리게 하거나 GPU·LLM을 쓰기 전에 끝낸다
        job.update(step="영상 길이 확인 중")
        duration = _check_length(media)
        project = load_project(timeline.get("project_id"))
        with lock:
            # 앞 회차는 lock 안에서 찾는다: 두 회차를 한꺼번에 넣으면 앞 회차 리포트가 저장되기 전에 찾게 된다 (구현기록 15)
            prev = previous(sid, timeline.get("project_id"), title, job["created"])
            rep = analyze(media, timeline, title, video_seconds=duration, log=lambda s: job.update(step=s), stage=lambda s: job.update(stage=s),
                          words=json.loads(srt.read_text()) if srt.exists() else None, project=project, prev=prev,
                          live=json.loads(live_f.read_text()) if live_f.exists() and not srt.exists() else None)
        rep["id"] = sid
        rep["created"] = job["created"]  # 회차 순서는 분석이 끝난 시각이 아니라 접수 시각
        rep["media"] = media.name if not url else f"media{media.suffix}"
        rep["sample"] = timeline.get("sample", False)
        _write_result(DATA / sid / "report.json", rep)
        job.update(status="done", step="완료", stage=None)  # stage는 running일 때만 값이 있다
    except Exception as e:
        traceback.print_exc()
        job.update(status="error", step=str(e), stage=None)
        # 실패도 파일로 남긴다: 서버를 다시 켜도 백엔드가 실패 이유를 받을 수 있게 (팀 요청 3절, 구현기록 35)
        # report.json이 아니라 error.json에 쓴다 — report.json을 읽는 다른 곳(목록·비교·도구)이 깨지지 않게
        _write_result(DATA / sid / "error.json", _failed(sid, title, job["created"], timeline, e))
    finally:
        if temporary_media:
            temporary_media.unlink(missing_ok=True)
        if url and not archived_name:
            _delete_media(DATA / sid, "원본은 S3에 있음(엔진은 분석 동안만 임시 디스크에 둠)", research=False)


def _failed(sid, title, created, timeline, e):
    """분석 실패 리포트: report.json과 같은 맨 위 칸 + error. GET /api/reports/{id}가 report.json 대신 돌려준다."""
    return {"schemaVersion": SCHEMA_VERSION, "status": "FAILED",
            "error": {"code": type(e).__name__, "message": str(e)[:500]},
            "attemptId": timeline.get("attempt_id"), "id": sid, "title": title, "created": created,
            "project_id": timeline.get("project_id")}


def _new_sid():
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]


# ── 같은 접수를 두 번 받지 않기: 멱등 키 (#133 지원 리뷰 → 승민 요청 11/30, 구현기록 174) ─────────────────
# 왜: 엔진이 접수했는데 응답만 사라지면 백엔드가 같은 요청을 다시 보낸다. 예전엔 그때마다 새 작업이 생겨 같은 회차를
#     두 번 분석했다(GPU·시간 두 배, 리포트 두 개).
# 방법: POST /api/analyze의 폼 칸 idempotency_key(백엔드는 attempt-{회차}-video-{영상}-{번호}(11/30 20:01 승민), 영상 주소
#     만료로 새로 접수하면 번호가 바뀌어 다른 키). 엔진은 모양을 보지 않고 글자 그대로 비교만 한다. 같은 키가 다시 오면 새 작업을 만들지 않고 처음 작업 id를 돌려준다(상태가 실패여도 —
#     다시 분석할지는 백엔드가 새 키로 정함). 키가 없으면 예전처럼 매번 새 작업.
# 저장: 세션 폴더를 만들자마자 IDEM_FILE에 키를 쓴다(meta.json은 영상 복사 뒤에 써서, 그 사이에 엔진이 죽으면 키를 잃음).
#     엔진을 다시 켜면 처음 쓸 때 세션 폴더들을 한 번 읽어 키 → id 표를 다시 만든다. 세션을 지우면(DELETE) 폴더가 없으니
#     그 키는 새 작업으로 받는다.
# 동시에 같은 키 두 개: idem_lock 안에서 표를 보고 id를 먼저 정해 표에 넣은 뒤 lock을 푼다 → 둘째 요청은 같은 id를 받는다.
#     영상 복사(최대 수백 MB)는 lock 밖이라 다른 키의 접수를 막지 않는다. 접수가 실패하면 표에서 뺀다.
#     복사가 끝나기 전 둘째 요청이 받은 id는 잠깐(복사하는 동안) GET /api/jobs에서 404일 수 있다. 첫 요청이 그 뒤 실패하면
#     둘째가 받은 id는 끝내 404 — 첫 요청이 실패 응답을 받은 백엔드가 같은 키로 다시 보내면 새로 접수된다(드묾, 리뷰 3).
IDEM_FILE = "idempotency_key.txt"
IDEM_MAX = 200  # 키 길이 상한[설계값]. 백엔드 키는 "attempt-{회차}-video-{영상}-{번호}"(예 "attempt-5-video-15-1") 꼴로 짧다. 넘으면 자르지 않고 400(잘라서 다른 키가 같아지지 않게)
idem_lock = threading.Lock()
idem_ids: dict | None = None  # 키 → 세션 id. None = 아직 안 읽음(엔진 켠 뒤 처음 쓸 때 DATA에서 다시 만듦)
idem_pending: set = set()  # id는 정했지만 접수(폴더 만들기·영상 복사)가 아직 안 끝난 세션. 이 사이 같은 키도 같은 id로


def _idem_index():
    """키 → 세션 id 표. idem_lock 안에서 부른다. 같은 키가 폴더 둘에 있으면(있으면 안 되지만) 접수를 끝낸 회차 중 먼저 만든 것."""
    global idem_ids
    if idem_ids is None:
        idem_ids = {}
        for d in sorted(DATA.iterdir()):
            try:
                if not (d / IDEM_FILE).is_file():
                    continue
                with (d / IDEM_FILE).open(encoding="utf-8", newline="") as f:
                    k = f.read()
            except (OSError, UnicodeDecodeError):
                continue  # 키 파일 하나가 깨져도 나머지 회차는 읽는다
            # 같은 키가 둘이면 접수를 끝낸(meta.json 있는) 회차를 고른다 — 접수 중 엔진이 죽어 남은 반쪽 폴더보다 (리뷰 1)
            old = idem_ids.get(k)
            if k and (old is None or (not (DATA / old / "meta.json").exists() and (d / "meta.json").exists())):
                idem_ids[k] = d.name
    return idem_ids


def _idem_claim(key):
    """(세션 id, 새로 정했나). 같은 키의 회차가 남아 있으면 그 id와 False, 없으면 새 id를 표에 넣고 True."""
    with idem_lock:
        ids = _idem_index()
        sid = ids.get(key)
        if sid and (sid in idem_pending or (DATA / sid).is_dir()):
            return sid, False
        sid = ids[key] = _new_sid()
        idem_pending.add(sid)
        return sid, True


def _idem_done(key, sid, ok):
    """접수가 끝나면 진행 중 표시를 풀고, 실패했으면 키도 표에서 뺀다 — 같은 키로 다시 보내면 새로 접수되게."""
    with idem_lock:
        idem_pending.discard(sid)
        if not ok and idem_ids is not None and idem_ids.get(key) == sid:
            del idem_ids[key]


def _queue(media_src: Path | None, upload: UploadFile | None, timeline: dict, title: str, url: str | None = None,
           research: UploadFile | None = None, sid: str | None = None, idem_key: str | None = None):
    if not _analysis_intake.acquire(blocking=False):
        raise HTTPException(503, "영상 접수가 바빠요. 잠시 뒤 다시 시도해 주세요.")
    try:
        return _stage_analysis(media_src, upload, timeline, title, url, research, sid, idem_key)
    finally:
        _analysis_intake.release()


def _stage_analysis(media_src: Path | None, upload: UploadFile | None, timeline: dict, title: str, url: str | None = None,
           research: UploadFile | None = None, sid: str | None = None, idem_key: str | None = None):
    sid = sid or _new_sid()
    d = DATA / sid
    d.mkdir()
    try:
        # 구현기록 174: 접수 키를 먼저 남기고 실패한 세션은 제거해 같은 키로 재시도할 수 있게 한다.
        if idem_key:
            _write_text(d / IDEM_FILE, idem_key)
        return _queue_files(d, sid, media_src, upload, timeline, title, url, research)
    except Exception:
        try:
            name = archive.archived(d)
            if name:
                archive.request("DELETE", d, name)
        except OSError:
            logging.warning("접수 실패 후 보관 객체 정리 확인 필요: %s", sid)
        finally:
            shutil.rmtree(d)

        raise


def _write_text(p, text):
    """키 파일 쓰기·읽기는 utf-8·줄바꿈 그대로(newline="") — 다시 켰을 때 글자가 바뀌면 같은 키를 못 알아봄"""
    with p.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def _save_live_words(d, timeline):
    """녹화 중 받아 적은 단어를 회차 폴더 live_words.json으로 옮긴다(서버를 다시 켜도 다시 분석할 수 있게). 옮겼으면 True.
    만료(LIVE_TTL_SEC 넘게 안 쓰인) 세션은 청소가 아직 안 돌았어도 복사하지 않는다 — 접수 전에 청소부터(지원 님 #269 재리뷰:
    2시간 1초 지난 세션을 접수하면 전사가 다시 저장됐음, 구현기록 212)"""
    _sweep_live()
    live = live_sessions.get(str((timeline.get("live_caption") or {}).get("live_id") or ""))
    if not (live and live["covered"]):
        return False
    (d / "live_words.json").write_text(json.dumps({"words": live["words"], "covered": live["covered"]}, ensure_ascii=False))
    return True


def _queue_files(d, sid, media_src, upload, timeline, title, url, research):
    if url:  # 받기는 작업 줄에서, 임시 디스크로 한다(접수는 바로 돌려줌, 실패는 error.json으로). 여기서는 확장자만 정함
        media = d / f"media{_check_media_url(url)}"
    elif upload is not None:
        ext = Path(upload.filename or "media.webm").suffix or ".webm"
        media = d / f"media{ext}"
        if archive.TOKEN:
            ext = ext.lower()
            if ext not in MEDIA_EXTS:
                raise HTTPException(400, "지원하지 않는 미디어 확장자")
            media = d / f"media{ext}"
            archive.save(d, media.name, upload.file)
            try:
                (d / archive.MARKER).write_text(media.name)
            except OSError:
                archive.request("DELETE", d, media.name)
                raise
        else:
            with media.open("wb") as f:
                shutil.copyfileobj(upload.file, f)
    else:
        media = d / f"media{media_src.suffix}"
        shutil.copy(media_src, media)
    (d / "timeline.json").write_text(json.dumps(timeline))
    if research is not None:  # 연구 모드 원자료. 영상과 같은 보관 기간에 같이 지운다(_delete_media)
        with (d / RESEARCH_FILE).open("wb") as f:
            shutil.copyfileobj(research.file, f)
    # 녹화 중 받아 적은 단어를 세션 폴더에 옮겨 둔다(서버를 다시 켜도 다시 분석할 수 있게).
    # 세션은 메모리에 남겨 둔다(예전엔 여기서 지웠음): 꼬리 질문(Q&A)이 영상 업로드·분석 접수 뒤에도 최종 전사를
    # GET /api/live/sessions/{id}/transcript?final=1로 받을 수 있게 (구현기록 186). 2시간 안 쓰이면 live_session()이 지운다
    # 만료(LIVE_TTL_SEC 넘게 안 쓰인) 세션은 청소가 아직 안 돌았어도 복사하지 않는다(지원 님 #269 재리뷰 — 2시간 1초 지난 세션을
    #   접수하면 전사가 live_words.json에 다시 저장됐음, 구현기록 212). 접수 전에 청소부터
    _save_live_words(d, timeline)
    created = clock.now()
    meta = {"title": title, "created": created, "project_id": timeline.get("project_id"), "consent": timeline.get("consent")}
    if url:
        meta["source_url"] = _safe_url(url)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
    _start(sid, media, timeline, title, created, url)
    return sid


# 분석 작업은 접수 순서대로 하나씩 한다. 작업마다 스레드를 띄우면 lock을 먼저 잡는 순서가 정해지지 않아,
# 2회차가 1회차보다 먼저 분석되면 "지난 회차"를 찾지 못한다 (구현기록 15)
# 새 접수만 대기 ANALYSIS_QUEUE_LIMIT개까지 받는다(#397). 작업 줄 자체는 크기 제한을 두지 않는다 —
# 재시작 복구(_resume_unfinished)는 원본이 엔진 디스크에만 있는 직접 업로드라, 한도에 걸려 실패로 적으면
# error.json 때문에 다음 재시작에도 다시 잡지 않아 영영 분석할 길이 없어진다(#397 인서 님 리뷰). 복구는 요청을 받기 전에
# 한 번만 도는 내부 경로라 바깥 요청을 막는 한도가 필요 없다. 복구한 작업도 qsize에 들어가서, 그동안 새 접수는 503을 받는다
ANALYSIS_QUEUE_LIMIT = 4
_analysis_intake = threading.BoundedSemaphore(2)
_queue_admit = threading.Lock()  # qsize 확인과 넣기를 한 번에(동시 접수 2개가 둘 다 마지막 자리를 보고 넘치지 않게)
work_q: "queue.Queue" = queue.Queue()


def _worker():
    while True:
        args = work_q.get()
        try:
            _run(*args)
        except Exception:
            # 결과 기록이나 임시 파일 정리까지 실패한 회차 뒤에도 다음 요청을 처리한다.
            logging.exception("리허설 작업 처리 실패: %s", args[0])
        finally:
            work_q.task_done()


threading.Thread(target=_worker, daemon=True).start()


def _start(sid, media, timeline, title, created, url=None, recovery=False):
    # stage: 화면용 단계 코드(pipeline.STAGES). 작업 줄에 넣은 때는 QUEUED — 엔진은 한 번에 하나씩 분석한다 (구현기록 87)
    # 직접 업로드 복구는 파일 경로만 전달한다. 워커가 차례가 됐을 때 타임라인을 읽는다.
    # recovery=True: 복구 대상만 신규 접수 한도와 별개로 줄 세운다.
    with _queue_admit:
        if not recovery and work_q.qsize() >= ANALYSIS_QUEUE_LIMIT:
            raise HTTPException(503, "분석 대기가 가득 찼어요. 잠시 뒤 다시 시도해 주세요.")
        jobs[sid] = {"status": "running", "step": "대기 중", "stage": "QUEUED", "created": created}
        work_q.put((sid, media, timeline, title, url))


def _resume_unfinished():
    """직접 업로드는 복구하고, 새 주소가 필요한 회차는 재분석할 수 있는 실패로 기록한다."""
    for d in sorted(DATA.iterdir()):
        title, created, timeline = "제목 없음", clock.now(), {}
        try:
            if not d.is_dir() or (d / "report.json").exists() or (d / "error.json").exists():
                continue
            meta = _meta(d)
            if not isinstance(meta, dict):
                raise ValueError("meta.json 형식 오류")
            saved_title = meta.get("title")
            if isinstance(saved_title, str) and saved_title:
                saved_title.encode("utf-8")
                title = saved_title
            created = _session_created(d, meta)
            timeline_path = d / "timeline.json"
            if meta.get("source_url"):
                timeline = _read_saved_timeline(timeline_path)
                # The backend reissues a signed URL for this attempt on MediaUrlExpired.
                raise MediaUrlExpired("엔진 재시작으로 새 영상 주소가 필요해요.")
            media = next(d.glob("media.*"), None)
            name = archive.archived(d)
            if name:
                media = d / name
            elif not media or not media.is_file() or media.stat().st_size == 0:
                raise ValueError("복구할 영상 없음")
            _start(d.name, media, timeline_path, title, created, recovery=True)
        except (MediaUrlExpired, ValueError, OverflowError, RecursionError, OSError) as exc:
            logging.warning("리허설 회차 복구 실패: %s (%s)", d.name, type(exc).__name__)
            failure = _failed(d.name, title, created, timeline, exc)
            try:
                _write_result(d / "error.json", failure)
            except (OSError, ValueError, TypeError, RecursionError):
                logging.exception("리허설 복구 실패 기록 저장 불가: %s", d.name)


def _session_created(d, meta):
    value = meta.get("created")
    if isinstance(value, str):
        try:
            datetime.fromisoformat(value)
            return kst(value)
        except ValueError:
            pass
    return kst(datetime.strptime(d.name[:15], "%Y%m%d-%H%M%S").isoformat())


# ── 발표 건 ─────────────────────────────────────────────────
SLIDE_EXTRACTOR_VERSION = 2  # 기존 PDF에도 다음 동기화에서 장별 비교 이미지를 만든다.
_project_locks = [threading.Lock() for _ in range(64)]


def project_lock(pid):
    # 같은 프로젝트의 문서 갱신과 보정을 직렬화하되 프로젝트 수만큼 lock을 보관하지 않는다.
    return _project_locks[hash(pid) % len(_project_locks)]


def needs_slide_refresh(pr):
    version = pr.get("slide_extractor_version")
    return type(version) is not int or version < SLIDE_EXTRACTOR_VERSION


def project_response(pr):
    public = {key: value for key, value in pr.items() if key != "slide_visual_refs"}
    return {**public, "slides_reextract_required": needs_slide_refresh(pr)}


def load_project(pid):
    if not pid or not re.fullmatch(r"[0-9a-f]{8}", str(pid)):
        return None
    p = PROJECTS / f"{pid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def save_project(pr):
    pr["updated"] = clock.now()
    with tempfile.NamedTemporaryFile(dir=PROJECTS, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        path.write_text(json.dumps(pr, ensure_ascii=False, indent=1))
        path.replace(PROJECTS / f"{pr['id']}.json")
    finally:
        path.unlink(missing_ok=True)


def _meta(d):
    m = d / "meta.json"
    return json.loads(m.read_text()) if m.exists() else {}


def previous(sid, project_id, title, created):
    """같은 발표 건(없으면 같은 제목)의 바로 앞 회차 리포트와 그 회차의 채점."""
    best = None
    best_time = None
    cutoff = datetime.fromisoformat(kst(created))
    for d in DATA.iterdir():
        p = d / "report.json"
        if d.name == sid or not p.exists():
            continue
        try:
            r = json.loads(_read_report_text(p))
            if not isinstance(r, dict) or r.get("id") != d.name:
                raise ValueError("회차 리포트 ID 오류")
            same = (r.get("project_id") == project_id) if project_id else (r["title"] == title and not r.get("project_id"))
            if not same:
                continue
            report_time = datetime.fromisoformat(kst(r["created"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError, RecursionError) as exc:
            logging.warning("이전 회차 리포트 건너뜀: %s (%s)", d.name, type(exc).__name__)
            continue
        if report_time < cutoff and (best_time is None or report_time > best_time):
            best, best_time = r, report_time
    if not best:
        return None
    rd = DATA / best["id"] / "ratings"
    ratings = []
    for f in sorted(rd.glob("*.json")):
        try:
            rating = json.loads(f.read_text())
            if not isinstance(rating, dict):
                raise ValueError("채점 형식 오류")
            ratings.append(rating)
        except (ValueError, OSError, RecursionError) as exc:
            logging.warning("이전 회차 채점 건너뜀: %s/%s (%s)", best["id"], f.name, type(exc).__name__)
    return {"report": best, "ratings": ratings}


def purge_old_media():
    """보관 기간이 지난 영상을 지운다. 리포트(수치·전사문)는 남는다."""
    if RETENTION_DAYS <= 0:
        return
    now = datetime.now(KST)
    for d in DATA.iterdir():
        try:
            if jobs.get(d.name, {}).get("status") == "running":
                continue
            if not ((d / "report.json").is_file() or (d / "error.json").is_file()):
                continue
            if not (next(d.glob("media.*"), None) or archive.archived(d) or (d / RESEARCH_FILE).is_file()):
                continue
            try:
                meta = _meta(d)
            except (ValueError, RecursionError):
                meta = {}  # 복구 실패 회차도 회차 번호의 접수 시각으로 보관 기간을 계산한다.
            created = _session_created(d, meta if isinstance(meta, dict) else {})
            if (now - datetime.fromisoformat(created)).days >= RETENTION_DAYS:
                _delete_media(d, f"보관 기간 {RETENTION_DAYS}일이 지나 자동 삭제")
        except (ValueError, OverflowError, RecursionError, OSError):
            logging.exception("리허설 보관 기간 정리 실패: %s", d.name)


RESEARCH_FILE = "research.json.gz"  # 연구 모드 원자료(몸 3D·손가락 점·얼굴 계수, 구현기록 75)


def _delete_media(d, why, research=True):
    """영상(과 연구 모드 원자료)을 지운다. research=False는 S3 영상 임시 파일만 지울 때(원자료는 보관 기간까지 남김)."""
    name = archive.archived(d)
    if name:
        archive.request("DELETE", d, name)
        (d / archive.MARKER).unlink(missing_ok=True)
    for m in d.glob("media.*"):
        m.unlink(missing_ok=True)
    if research:
        (d / RESEARCH_FILE).unlink(missing_ok=True)
    p = d / "report.json"
    if p.exists():
        with lock:  # 주기 정리와 대본 재채점이 서로의 리포트 변경을 덮어쓰지 않도록 한다.
            r = json.loads(_read_report_text(p))
            if not isinstance(r, dict):
                raise ValueError("report.json 형식 오류")
            r["media_deleted"] = {"at": clock.now(), "why": why}
            _write_result(p, r)


# 백엔드는 엔진 내부 API를 호출할 때 같은 토큰을 X-Engine-Token에 넣는다.
ENGINE_TOKEN = (os.environ.get("ENGINE_TOKEN") or "").strip() or None
# GET만: k8s probe(startup·readiness·liveness)는 httpGet = GET. 처음엔 HEAD도 넣었는데 /api/rubric은 GET 라우트만 있어
# HEAD는 토큰과 상관없이 405 → 예외에 둘 이유가 없어 뺌(#113 리뷰, 구현기록 120)
TOKEN_FREE = {("GET", "/api/rubric")}


def local_without_token():
    return os.environ.get("ENGINE_LOCAL_NO_AUTH") == "1" and "KUBERNETES_SERVICE_HOST" not in os.environ


def _needs_token(request: Request) -> bool:
    path = request.url.path
    if not path.startswith("/api/"):
        return False
    return (request.method, path) not in TOKEN_FREE


DOCUMENT_WAIT_SECONDS = 50
DOCUMENT_WORKER_SECONDS = 60
DOCUMENT_RECEIVE_SECONDS = 180
_document_wait_remaining = ContextVar("document_wait_remaining", default=None)


@contextmanager
def _document_wait():
    # Capacity and project-lock waits share one budget. Receiving a large file has its own clock.
    budget = _document_wait_remaining.get()
    started = time.monotonic()
    try:
        yield DOCUMENT_WAIT_SECONDS if budget is None else budget
    finally:
        if budget is not None:
            _document_wait_remaining.set(max(0, budget - (time.monotonic() - started)))


def _document_busy(detail="다른 문서를 처리 중입니다"):
    return HTTPException(503, detail, headers={"Retry-After": "5"})


class DocumentSlots:
    """Reserve before waiting. Each release hands its slot directly to the oldest waiter."""

    def __init__(self, active, waiting):
        self.capacity = active
        self.max_waiting = waiting
        self.active = set()
        self.waiting = deque()
        self.lock = threading.Lock()

    def reserve(self):
        with self.lock:
            if len(self.active) == self.capacity and len(self.waiting) == self.max_waiting:
                return None
            ticket = threading.Event()
            if len(self.active) < self.capacity:
                self.active.add(ticket)
                ticket.set()
            else:
                self.waiting.append(ticket)
            return ticket

    def release(self, ticket):
        with self.lock:
            if ticket in self.active:
                self.active.remove(ticket)
                if self.waiting:
                    oldest = self.waiting.popleft()
                    self.active.add(oldest)
                    oldest.set()
            else:
                self.waiting.remove(ticket)
                ticket.set()  # wake a cancelled request's background wait


class DocumentIntake:
    """Bound multipart spooling before FastAPI constructs UploadFile objects."""

    def __init__(self, app):
        self.app = app
        self.slots = DocumentSlots(active=2, waiting=2)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (scope["type"] != "http" or scope["method"] != "POST" or
                not (path == "/api/extract" or re.fullmatch(r"/api/projects/[^/]+/slides", path))):
            return await self.app(scope, receive, send)
        limit = EXTRACT_MAX_MB * 1024 * 1024 + 64 * 1024  # multipart headers/boundary
        detail = f"{EXTRACT_MAX_MB}MB 넘는 파일은 받지 않음"
        size = dict(scope["headers"]).get(b"content-length")
        if size and (len(size) > 20 or not size.isdigit() or int(size) > limit):
            return await JSONResponse({"detail": detail}, 400)(scope, receive, send)
        received = 0

        async def bounded_receive():
            nonlocal received
            try:
                message = await asyncio.wait_for(receive(), timeout=min(30, receive_deadline - time.monotonic()))
            except asyncio.TimeoutError as exc:
                # Starlette closes partial files on stream errors. Spring can retry interrupted transfers.
                raise _document_busy("문서 수신 시간 한도를 넘습니다") from exc
            if message["type"] == "http.disconnect":
                raise _document_busy("문서 수신 중 연결이 끊겼습니다")
            received += len(message.get("body", b""))
            if received > limit:
                # Starlette closes all multipart spools when this exception is raised.
                raise MultiPartException(detail)
            return message

        async def busy_response():
            error = _document_busy()
            await JSONResponse({"detail": error.detail}, error.status_code,
                               headers=error.headers)(scope, receive, send)

        ticket = self.slots.reserve()
        if ticket is None:
            return await busy_response()
        token = _document_wait_remaining.set(DOCUMENT_WAIT_SECONDS)
        try:
            if not ticket.is_set():
                # Only the two queued requests can wait here. Never read a queued body.
                with _document_wait() as remaining:
                    try:
                        granted = await asyncio.wait_for(asyncio.to_thread(ticket.wait, remaining), remaining)
                    except asyncio.TimeoutError:
                        granted = False
                if not granted:
                    return await busy_response()
            receive_deadline = time.monotonic() + DOCUMENT_RECEIVE_SECONDS
            await self.app(scope, bounded_receive, send)
        finally:
            _document_wait_remaining.reset(token)
            self.slots.release(ticket)


app.add_middleware(DocumentIntake)
_document_slot = DocumentSlots(active=1, waiting=1)


@app.middleware("http")
async def protect(request: Request, call_next):
    if _needs_token(request):
        if not ENGINE_TOKEN and not local_without_token():
            return JSONResponse({"detail": "엔진 인증 설정 필요"}, 503)
        given = request.headers.get("x-engine-token", "")
        if ENGINE_TOKEN and not hmac.compare_digest(given.encode(), ENGINE_TOKEN.encode()):
            return JSONResponse({"detail": "엔진 토큰 필요"}, 401)
    # 다른 사이트가 이 서버로 요청을 보내지 못하게, 바꾸는 요청은 같은 출처만 받는다
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and origin.split("//")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "허용되지 않은 출처"}, 403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/rubric")
def rubric():
    return json.loads(RUBRIC_PATH.read_text())


@app.post("/api/analyze", tags=["분석"], summary="영상 분석 접수", responses={200: {"model": D.AnalyzeAccepted}}, openapi_extra=D.ANALYZE_FORM,
          description="영상과 브라우저 감지 결과(timeline)를 받아 작업 줄에 넣고 세션 id를 돌려준다. 분석은 접수 순서대로 하나씩")
async def analyze_upload(request: Request):
    # timeline(10Hz 감지 결과)은 파일이 아닌 글자 칸이라 Starlette 기본 한도 1MB에 걸린다.
    # 4분 넘는 영상이면 넘으므로 한도를 올린다 (구현기록 26)
    async with request.form(max_part_size=64 * 1024 * 1024, max_files=2, max_fields=12) as form:
        return await _accept_analysis(form)


async def _accept_analysis(form):
    file = form.get("file")
    url = str(form.get("video_url") or "").strip() or None  # S3 presigned GET 등. 있으면 파일 대신 이 주소에서 받는다
    if url:
        if hasattr(file, "file"):
            raise HTTPException(400, "file과 video_url 중 하나만 보냄")
        _check_media_url(url)  # 접수 전에 거른다
        file = None
    elif not hasattr(file, "file"):
        raise HTTPException(400, "영상 파일이 없음")
    title = str(form.get("title") or "").strip() or "제목 없음"
    try:
        timeline = json.loads(str(form.get("timeline") or "{}"))
        timeline = timeline_schema.normalize(timeline)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(400, f"timeline 입력 오류: {str(exc)[:120]}") from exc
    if form.get("attempt_id"):  # 백엔드의 연습 ID. 리포트의 attemptId로 그대로 돌려준다 (팀 요청 3절)
        timeline["attempt_id"] = str(form.get("attempt_id"))[:100]
    # 연구 모드 원자료(구현기록 75): 브라우저가 gzip JSON 파일로 보낸다. 열어 보지 않고 세션 폴더에 그대로 둔다(리포트에 안 넣음)
    research = form.get("research")
    research = research if hasattr(research, "file") else None
    from starlette.concurrency import run_in_threadpool
    # 멱등 키 (위 _idem_claim 설명, 구현기록 174). 입력 검사(영상·주소)를 다 통과한 뒤에 본다
    raw_key = form.get("idempotency_key")
    if raw_key is not None and not isinstance(raw_key, str):  # 파일로 온 칸: str()은 객체 주소라 매번 다른 키가 됨 → 막음
        raise HTTPException(400, "idempotency_key는 글자 칸이어야 함")
    key = (raw_key or "").strip() or None
    if not key:
        return {"id": await run_in_threadpool(_queue, None, file, timeline, title, url, research)}
    if len(key) > IDEM_MAX:
        raise HTTPException(400, f"idempotency_key가 {IDEM_MAX}자를 넘음")
    if any(ord(c) < 32 or ord(c) == 127 for c in key):  # 줄바꿈 등 제어 문자: 파일에 남겼다 읽을 때 바뀔 수 있어 막음 (리뷰 4)
        raise HTTPException(400, "idempotency_key에 제어 문자가 있음")
    # 첫 호출은 세션 폴더를 다 읽으므로 이벤트 루프 밖에서 (리뷰 5)
    sid, new = await run_in_threadpool(_idem_claim, key)
    if not new:
        logging.info("같은 멱등 키로 다시 접수: %s → %s (새 작업 안 만듦)", key, sid)
        return {"id": sid}
    # 접수 실패(예외)일 때만 키를 놓는다. 요청이 취소돼도(클라이언트 끊김·종료) run_in_threadpool은 스레드를 끝까지 돌려
    # 작업이 이미 줄에 들어갔을 수 있으니 키를 붙잡아 둔다 — 놓으면 백엔드 재시도가 같은 회차를 또 접수함 (리뷰 2)
    try:
        await run_in_threadpool(_queue, None, file, timeline, title, url, research, sid, key)
    except Exception:
        _idem_done(key, sid, ok=False)
        raise
    finally:
        _idem_done(key, sid, ok=True)  # 진행 중 표시만 푼다(이미 뺀 키는 그대로)
    return {"id": sid}


def _report_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("리포트에 유한하지 않은 숫자가 있음")
    return number


def _list_meta(d):
    try:
        with (d / "meta.json").open("rb") as file:
            data = file.read(64 * 1024 + 1)
        if len(data) > 64 * 1024:
            return {}
        meta = json.loads(data)
        if isinstance(meta, dict):
            json.dumps(meta, ensure_ascii=False, allow_nan=False).encode("utf-8")
            return meta
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def _failed_row(result):
    return {k: result.get(k) for k in ("id", "title", "created", "project_id", "status", "error")}


def _success_row(r):
    if (r.get("status") or "DONE") != "DONE":
        raise ValueError("성공 리포트 상태 오류")
    messages = r.get("messages") or {}
    goals = r.get("goal_results") or []
    return {"id": r["id"], "status": "DONE", "attemptId": r.get("attemptId"),
            "title": r["title"], "created": r["created"], "duration": r["duration"],
            "total": r["total"], "total_100": r["total_100"], "sample": r.get("sample", False),
            "project_id": r.get("project_id"),
            "messages": [messages["delivered"], messages["total"]] if messages else None,
            "goals": [sum(g["status"] == "달성" for g in goals), len(goals)] if goals else None,
            "media_deleted": bool(r.get("media_deleted")),
            "items": {k: v["score"] for k, v in r["items"].items()}}


class ReportCorrupted(ValueError):
    """저장된 회차 결과를 읽을 수 없음."""


def _saved_result(d, budget=None, meta=None):
    """결과와 목록 행을 검증한다. 정상 실패 기록이 있으면 손상된 성공 리포트보다 우선한다."""
    damage = None
    for filename in ("report.json", "error.json"):
        try:
            raw = _read_report_text(d / filename, budget)
            r = json.loads(raw, parse_float=_report_number, parse_constant=_report_number)
            # JSON 문자열의 고립된 서로게이트는 읽히지만 응답을 UTF-8로 내보낼 수 없다.
            if re.search(r"\\u[dD][89a-fA-F][0-9a-fA-F]{2}", raw):
                json.dumps(r, ensure_ascii=False).encode("utf-8")
            if not isinstance(r, dict) or r.get("id") != d.name:
                raise ValueError("리포트 회차 ID 오류")
            _times(r)
            if datetime.fromisoformat(r["created"]).tzinfo is None:
                raise ValueError("리포트 접수 시각에 시간대가 없음")
            if filename == "report.json":
                # 1.3 이전 리포트는 읽을 때 저장된 점수로 100점 칸을 채운다.
                if "total_100" not in r:
                    r["total_100"] = scoring.total_100(r["total"])
                    scoring.add_score_100(r["items"])
                row = _success_row(r)
            else:
                if r["status"] != "FAILED" or not {"code", "message"} <= r["error"].keys():
                    raise ValueError("실패 리포트 형식 오류")
                row = _failed_row(r)
            D.ReportRow.model_validate(row, strict=True)
            return r, row
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
            if isinstance(exc, ReportSizeExceeded):
                damage = exc
            elif damage is None:
                damage = ReportCorrupted("저장된 리포트를 읽을 수 없어요.")
            logging.warning("저장된 리허설 결과를 읽을 수 없음: %s/%s (%s)", d.name, filename, type(exc).__name__)
    if damage is not None:
        meta = _list_meta(d) if meta is None else meta
        title = meta.get("title")
        try:
            created = _session_created(d, meta)
        except (ValueError, OverflowError, OSError):
            created = clock.now()
        failure = _failed(d.name, title if isinstance(title, str) and title else "제목 없음", created, {},
                          damage)
        return failure, _failed_row(failure)
    return None


@app.get("/api/jobs/{sid}", tags=["분석"], summary="분석 진행 상태", responses={200: {"model": D.Job}},
         description="done이 되면 GET /api/reports/{id}로 받는다. 실패하면 error와 이유. "
                     "stage는 화면용 단계 코드: running이면 QUEUED / TRANSCRIBING / MEASURING / REPORTING, done·error면 null")
def job(sid: str):
    active = jobs.get(sid)
    if active and active["status"] == "running":
        return active
    saved = _saved_result(DATA / sid)
    if saved is not None:
        _, row = saved
        if row["status"] == "FAILED":
            return {"status": "error", "step": row["error"]["message"], "stage": None}
        if active and active["status"] == "done":
            return active
        return {"status": "done", "step": "완료", "stage": None}
    if active and active["status"] == "error":
        return active
    raise HTTPException(404)


REPORT_LIST_LIMIT = 50
REPORT_LIST_MAX_LIMIT = 100
REPORT_LIST_SCAN_LIMIT = 256
REPORT_LIST_READ_BYTES = 2 * (MAX_REPORT_BYTES + 1)
REPORT_LIST_CURSOR_HEADER = "X-Next-Report-Cursor"
_report_cursor_secret = secrets.token_bytes(32)


class ReportPageBudgetReached(RuntimeError):
    """Finish the current page before reading more report files."""


class ReportPageBudget:
    def __init__(self):
        self.remaining = REPORT_LIST_READ_BYTES

    def reserve(self, length):
        if length > self.remaining:
            raise ReportPageBudgetReached()
        self.remaining -= length


def _report_cursor(pid, name):
    key = ENGINE_TOKEN.encode() if ENGINE_TOKEN else _report_cursor_secret
    scope = f"report-list\0{pid or ''}\0{name}".encode("utf-8")
    return hmac.digest(key, scope, "sha256").hex()


def _report_list_row(d, pid, budget):
    meta = _list_meta(d)
    if pid is not None and meta.get("project_id") not in (None, pid):
        return None
    saved = _saved_result(d, budget, meta)
    if saved is None:
        active = jobs.get(d.name)
        if pid is None and active and active["status"] == "running":
            return {"id": d.name, "status": "RUNNING", "running": True,
                    "step": active["step"][:500], "stage": active.get("stage")}
        return None
    _, row = saved
    if pid is not None and row.get("project_id") != pid:
        return None
    row["title"] = row["title"][:300]
    if row.get("project_id") is not None:
        row["project_id"] = row["project_id"][:128]
    if row["status"] == "DONE":
        split = meta.get("split")
        row["split"] = split[:80] if isinstance(split, str) else None
        row["items"] = {key[:64]: value for key, value in islice(row["items"].items(), 32)}
        if row.get("attemptId") is not None:
            row["attemptId"] = row["attemptId"][:100]
    else:
        row["error"] = {"code": row["error"]["code"][:100], "message": row["error"]["message"][:500]}
    return row


def _report_rows(response, limit, cursor=None, pid=None):
    before = None
    if cursor is not None:
        before = next((d.name for d in DATA.iterdir() if d.is_dir()
                       and hmac.compare_digest(_report_cursor(pid, d.name), cursor)), None)
        if before is None:
            raise HTTPException(400, "목록 위치가 만료됐어요. 첫 페이지부터 다시 조회해 주세요.")
    directories = (d for d in DATA.iterdir() if (before is None or d.name < before) and d.is_dir())
    candidates = heapq.nlargest(REPORT_LIST_SCAN_LIMIT + 1, directories, key=lambda d: d.name)
    rows = []
    budget = ReportPageBudget()
    processed = 0
    for d in candidates[:REPORT_LIST_SCAN_LIMIT]:
        try:
            row = _report_list_row(d, pid, budget)
        except ReportPageBudgetReached:
            break
        processed += 1
        if row is not None:
            rows.append(row)
            if len(rows) == limit:
                break
    if 0 < processed < len(candidates):
        response.headers[REPORT_LIST_CURSOR_HEADER] = _report_cursor(pid, candidates[processed - 1].name)
    return rows


ReportListLimit = Annotated[int, Query(ge=1, le=REPORT_LIST_MAX_LIMIT)]
ReportListCursor = Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")]


@app.get("/api/reports", tags=["리포트"], summary="최근 리포트 목록(요약)",
         description="최신 회차부터 반환. X-Next-Report-Cursor가 있으면 응답이 비어도 다음 cursor로 조회할 수 있음.")
def reports(response: Response, limit: ReportListLimit = REPORT_LIST_LIMIT, cursor: ReportListCursor = None):
    return _report_rows(response, limit, cursor)


@app.get("/api/projects/{pid}/reports", tags=["리포트"], summary="발표 건의 최근 리포트 목록",
         description="최신 회차부터 반환. X-Next-Report-Cursor를 같은 발표 건의 다음 cursor로 사용.")
def project_reports(pid: str, response: Response, limit: ReportListLimit = REPORT_LIST_LIMIT,
                    cursor: ReportListCursor = None):
    return _report_rows(response, limit, cursor, pid)


@app.get("/api/reports/{sid}", tags=["리포트"], summary="리포트 전체(report.json)",
         responses={200: {"model": D.Report | D.FailedReport, "description": "성공이면 report.json 전체(Report), 실패한 분석이면 FailedReport"},
                    404: {"description": "없는 세션"}})
def report(sid: str):
    saved = _saved_result(DATA / sid)
    if saved is None:
        raise HTTPException(404)
    return saved[0]


@app.get("/api/projects/{pid}/reports/{sid}", tags=["리포트"], summary="해당 발표 건의 리포트 조회")
def project_report(pid: str, sid: str):
    result = report(sid)
    if result.get("project_id") != pid or result.get("id") != sid:
        raise HTTPException(404)
    return result


def _times(r):
    """돌려주는 리포트의 시각 칸(created, media_deleted.at)을 한국 시간 + "+09:00"으로"""
    r["created"] = kst(r.get("created"))
    if isinstance(r.get("media_deleted"), dict):
        r["media_deleted"]["at"] = kst(r["media_deleted"].get("at"))
    return r


# 녹화 중 실시간 받아 적기 세션 (2단계 A, 결정기록 23): live_id → {"words", "covered", "t"}. 메모리에만 두고,
# 분석 접수(_queue) 때 세션 폴더의 live_words.json으로 옮긴다. 2시간 넘게 안 쓰인 세션은 지운다
live_sessions: dict[str, dict] = {}
LIVE_TTL_SEC = 7200  # 안 쓰인 세션을 지우는 시간(초) [설계값: 녹화 15분 + 업로드·분석·질의응답 최종 전사까지 넉넉히]


def _sweep_live(now=None):
    """오래 안 쓰인 실시간 세션을 메모리에서 지운다. 예전엔 새 세션을 열 때만 돌아서, 새 녹화가 없으면 엔진을 다시 켤 때까지
    전사가 메모리에 남았다(보안 점검표 3번 "삭제 뒤에도 전사가 남을 수 있음", 승민 님 12/2 → 구현기록 209). 세션 요청마다 돈다"""
    now = now or time.time()
    for k in [k for k, v in live_sessions.items() if now - v["t"] > LIVE_TTL_SEC]:
        live_sessions.pop(k, None)


@app.post("/api/live/sessions", tags=["분석"], summary="실시간 받아 적기 세션 열기",
          description="녹화를 시작할 때 부른다. 돌려준 live_id를 /api/live/transcribe에 붙이면 받아 적은 단어가 쌓이고, "
                      "분석을 올릴 때 timeline.live_caption.live_id로 넘기면 최종 분석이 그 단어를 다시 쓴다")
def live_session(request_id: uuid.UUID | None = None):
    now = time.time()
    _sweep_live(now)
    lid = str(request_id) if request_id is not None else uuid.uuid4().hex[:12]
    live_sessions.setdefault(lid, {"words": [], "covered": [], "t": now})
    return {"live_id": lid}


@app.post("/api/live/transcribe")
async def live_transcribe(request: Request, offset: float = 0.0, live_id: str = ""):
    """리허설 중 실시간 자막: 브라우저가 자른 16kHz 모노 PCM16 구간(0.2~34초)을 받아 단어 시각을 돌려준다.
    음성은 파일로 저장하지 않는다. live_id가 있으면 단어와 받아 적은 구간을 세션에 쌓는다. (방식 출처: Cue의 /api/live/transcriptions)"""
    pcm_limit = 34 * 32000
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > pcm_limit - len(body):
            raise HTTPException(400, "0.2~34초 PCM16 음성만 받음")
        body.extend(chunk)
    if len(body) < 6400 or len(body) % 2 or not 0 <= offset <= 3600:
        raise HTTPException(400, "0.2~34초 PCM16 음성만 받음")  # 조각 30초 + 앞 조각과 겹친 2.5초 (구현기록 56)
    audio = np.frombuffer(body, dtype="<i2").astype(np.float32) / 32768.0
    _sweep_live()
    t0 = time.time()
    from starlette.concurrency import run_in_threadpool
    words = await run_in_threadpool(lambda: A.transcribe(audio, A.STT_MODEL, offset, live=True))  # 실시간 대기 시간(구현기록 220)
    sess = live_sessions.get(live_id)
    if sess is not None:
        end = offset + len(audio) / A.SR
        prev_end = max((b for _, b in sess["covered"]), default=None)
        sess["words"] = A.splice_words(sess["words"], words, offset, end, prev_end)
        sess["covered"].append([round(offset, 2), round(end, 2)])
        sess["t"] = time.time()
        sess["last_ms"] = round((time.time() - t0) * 1000)  # 마지막 조각 받아 적기에 걸린 시간 — 녹화 끝~최종 전사 시간 어림용 (구현기록 186)
    return {"words": words, "ms": round((time.time() - t0) * 1000)}


# ── 녹화 중 받아 적은 글 꺼내기 (구현기록 186, 꼬리 질문 연동 12/1) ──────────────────────────────
# 왜: 꼬리 질문(qa-lab)은 발표 중에 질문을 만들어서, 녹화 중 15~30초마다 새로 확정된 글(/api/talk/chunk)과 녹화가 끝나자마자
#     최종 전사(/api/talk/end)가 필요하다. 엔진은 조각마다 그 조각 단어만 돌려주고, 겹친 2.5초를 정리해 쌓은 세션 글은 꺼낼 길이 없었다.
# 확정: 다음 조각이 앞 조각 끝 LIVE_OVERLAP초를 겹쳐 받아 그 안 단어는 바뀔 수 있다(A.splice_words가 뒤 조각 단어로 바꿈).
#      그래서 받은 끝 − 2.5초보다 먼저 끝난 문장만, 그리고 마지막 문장은 다음 말이 이어질 수 있어 빼고 "확정"으로 낸다.
#      final이면(녹화 끝, 마지막 조각까지 받은 뒤) 남은 문장을 모두 낸다.
# 이어 받기: 응답의 next_since(낸 마지막 문장 끝 초)를 다음 호출의 since로 넘기면 새로 확정된 문장만 온다(문장이 since를 걸치지 않게
#      확정 경계를 문장 끝에 둠). 단어 시각은 녹화 시작 기준 초.
LIVE_OVERLAP = 2.5   # 조각 겹침(초) — 프론트 SpeechChunks overlap과 같은 값 (구현기록 56)
LIVE_GAP_MIN = 0.5   # 받지 못한 구간으로 볼 최소 길이(초) [설계값: 조각 경계 반올림(0.01초)·짧은 끊김은 빼려고]
LIVE_QUIET = 8.0     # 받아 적었는데 단어가 하나도 없는 구간이 이보다 길면 알려 줌(초) [설계값: 발표 중 8초 넘는 침묵은 드묾 —
                     # 말이 있었는데 받아 적기가 건너뛴 것일 수 있음(11/16 영상 1에서 10초 건너뜀, 구현기록 56). 침묵인지는 엔진이 모름]


def _merge_spans(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


@app.delete("/api/live/sessions/{live_id}", tags=["분석"], summary="실시간 받아 적기 세션 지우기(메모리의 녹화 중 전사)",
            responses={200: {"description": "{live_id, deleted} — 없던 세션이어도 200(deleted false), 여러 번 불러도 됨"}})
def delete_live_session(live_id: str):
    """제안·회차를 지울 때 백엔드가 부른다(보안 점검표 3번, 승민 님 질문·#256 제안 삭제 정리 — 구현기록 209).

    녹화 중 받아 적은 전사는 메모리 세션에만 있고, 분석 접수 때 회차 폴더 live_words.json으로 복사된다. 회차(리포트)를 지우면
    폴더째 지워지지만 메모리 세션은 남았다(질의응답이 업로드 뒤에도 최종 전사를 받아 가도록 일부러 남김, 구현기록 186).
    이 주소가 그 메모리 세션을 바로 지운다. 음성은 원래 저장하지 않는다."""
    return {"live_id": live_id, "deleted": live_sessions.pop(live_id, None) is not None}


@app.get("/api/live/sessions/{live_id}/transcript", tags=["분석"], summary="녹화 중 받아 적은 글 꺼내기(확정된 문장, 최종 전사)",
         responses={404: {"description": "없는 세션(2시간 안 쓰여 지워졌거나 엔진을 다시 켬)"}})
def live_transcript(live_id: str, since: float = 0.0, final: bool = False):
    """세션에 쌓인 단어(겹침 정리됨)를 문장으로 묶어 돌려준다.

    since: 이 초 이후에 시작한 문장만(앞 응답의 next_since). final: 녹화가 끝나 마지막 조각까지 받았으면 true → 남은 문장 모두.
    응답: {live_id, final, text(새 문장들을 이은 글), sentences[{start, end, text}], next_since, received_until(받은 음성의 끝 초),
           confirmed_until(확정 경계 초), chunks(받은 조각 수), missing[[시작, 끝]](조각이 오지 않은 구간 — 화면 SpeechChunks는 말소리 구간만 보내므로 긴 침묵이거나
           전송 실패. 둘은 엔진이 구분 못 함 → 전송 실패 수는 보내는 쪽이 셈, 승민 #154 리뷰 12/1),
           quiet[[시작, 끝]](받았는데 LIVE_QUIET초 넘게 단어가 없는 구간 — 침묵이거나 받아 적기가 건너뜀), last_chunk_ms}
    final에서 녹화 길이를 엔진은 모른다: 녹화 끝부분 조각이 아예 안 왔으면 received_until이 녹화 길이보다 짧다 → 부르는 쪽이 비교."""
    _sweep_live()
    sess = live_sessions.get(live_id)
    if sess is None:
        raise HTTPException(404, "없는 실시간 세션")
    words = list(sess["words"])
    covered = _merge_spans([tuple(x) for x in sess["covered"]])
    received = covered[-1][1] if covered else 0.0
    confirmed = received if final else max(0.0, received - LIVE_OVERLAP)
    sents = [{"start": g[0]["start"], "end": g[-1]["end"], "text": " ".join(w["word"] for w in g).strip()}
             for g in A.sentences(words)]
    if not final and sents:
        sents = sents[:-1]  # 마지막 문장은 다음 조각에서 이어질 수 있음
    new = [x for x in sents if x["start"] >= since - 1e-6 and (final or x["end"] <= confirmed)]
    missing = [[round(a, 2), round(b, 2)] for (_, a), (b, _) in zip(covered, covered[1:]) if b - a >= LIVE_GAP_MIN]
    if covered and covered[0][0] >= LIVE_GAP_MIN:
        missing.insert(0, [0.0, round(covered[0][0], 2)])
    quiet = []  # 받은 구간 안에서만 본다(받지 못한 구간은 missing에 이미 있음)
    for a, b in covered:
        last = a
        for w in [w for w in words if a <= w["start"] < b] + [{"start": b, "end": b}]:
            if w["start"] - last >= LIVE_QUIET:
                quiet.append([round(last, 2), round(w["start"], 2)])
            last = max(last, w["end"])
    return {"live_id": live_id, "final": final, "text": " ".join(x["text"] for x in new),
            "sentences": [{**x, "start": round(x["start"], 2), "end": round(x["end"], 2)} for x in new],
            # 내림(0.01초): 올림하면 앞 문장 끝(예 5.006→5.01)과 다음 문장 시작(5.006) 사이가 since에 걸려 다음 문장이 영영 안 나감
            # (12/1 #157 연동 점검에서 찾음, 구현기록 187). 다음 호출은 start >= since로 고르니 내림은 빠뜨리지 않음
            "next_since": math.floor(new[-1]["end"] * 100 + 1e-6) / 100 if new else since,
            "received_until": round(received, 2), "confirmed_until": round(confirmed, 2), "chunks": len(sess["covered"]),
            "missing": missing, "quiet": quiet, "last_chunk_ms": sess.get("last_ms")}


def _report(sid):
    p = DATA / sid / "report.json"
    if not p.exists():
        raise HTTPException(404)
    return json.loads(_read_report_text(p))


@app.post("/api/reports/{sid}/ask", tags=["리포트"], summary="AI 코치에게 묻기(리포트 근거, 질문 하나에 답 하나, 저장 안 함)",
          responses={400: {"description": "질문이 비었거나 너무 김"}, 401: {"description": "엔진 토큰이 없거나 다름"},
                     403: {"description": "엔진 토큰(ENGINE_TOKEN)이 설정되지 않아 꺼져 있음"}, 404: {"description": "없는 리포트"},
                     409: {"description": "분석이 실패한 회차(리포트 없음)"}, 413: {"description": "입력이 모델 한도를 넘음"},
                     503: {"description": "AI(LLM)가 지금 답하지 못함 — 잠시 뒤 다시"}})
def ask_coach(sid: str, body: dict = Body(..., examples=[{"question": "어디를 먼저 고치면 좋을까요?"}])):
    """리포트 하나를 근거로 발표자 질문 하나에 답한다(analysis/coach_chat.py). 대화는 저장하지 않는다.

    요청: {"question": "1~500자"}
    응답: {"answerable": 리포트로 답할 수 있었나, "answer": 답, "refs": [{"quote": 발표자가 한 말(전사문에 그대로 있는 것만), "t": 초, "slide": 그때 장 번호(모르면 null), "slide_in_answer": 답이 장을 하나만 말했을 때 그 장과 같은가(false면 다른 장의 말, 장을 둘 이상 말하면 null)}],
           "dropped_refs": 전사문에 없어 버린 인용 수, "unverified_numbers": 리포트·전사문·질문에 없는 숫자(화면이 '확인 필요' 표시에 씀),
           "unverified_quotes": 답 글에 따옴표로 쓴 말 중 전사문·리포트에 없는 것,
           "transcript_trimmed": 전사문을 줄여 넣었나, "model"}
    분석 lock은 잡지 않는다: 분석이 도는 동안에도 답하게(LLM 동시 요청은 llm의 LLM_MAX_CONCURRENCY가 막음).
    사용량 한도는 백엔드가 센다(팀 결정 11/30).
    ENGINE_TOKEN이 없으면 꺼져 있다(403): 토큰이 없으면 Ingress를 지난 요청이 백엔드(회차 소유권·사용량 한도)를 거치지 않고
    유료 LLM을 부를 수 있다(#125 리뷰). 토큰이 있으면 위 엔진 토큰 확인(401)을 지난 요청만 여기 온다"""
    if not ENGINE_TOKEN:  # 질문 확인·LLM 호출 전에 막는다
        raise HTTPException(403, "AI 코치 대화창은 백엔드를 거칠 때만 열립니다(엔진 토큰 ENGINE_TOKEN이 설정되지 않음)")
    q = _question(body)
    p = DATA / sid / "report.json"
    if not p.exists():
        if (DATA / sid / "error.json").exists():
            raise HTTPException(409, "분석이 실패한 회차라 답할 리포트가 없습니다")
        raise HTTPException(404)
    try:
        # 읽기도 try 안(#리뷰 4): 깨진 report.json·발표 건 파일이면 예전처럼 503(처리 안 된 500이 아니게)
        report = json.loads(_read_report_text(p))
        if not isinstance(report, dict):
            raise ValueError("리포트 형식 오류")
        # 발표 건 자료(메시지·장별 스크립트·RFP·제안서)와 같은 발표 건의 이 회차까지 리포트(메시지 연속 빠짐)를 같이 넣는다(결정기록 42).
        # 발표 건이 없거나 지워졌으면 예전처럼 리포트만으로 답한다
        pid = report.get("project_id")
        project = load_project(pid)
        try:  # 회차 기록을 못 세도 답은 한다(리포트 한 회차만으로)
            history = _project_reports(pid, until=report.get("created"), sid=sid) if project and report.get("created") else None
        except (TypeError, ValueError, OverflowError) as exc:
            logging.warning("코치 회차 기록 건너뜀: %s (%s)", sid, type(exc).__name__)
            history = None
        return coach_chat.ask(report, q, project=project, history=history)
    except ReportSizeExceeded as exc:
        raise HTTPException(413, str(exc)) from None
    except llm.InputTooLong as e:
        raise HTTPException(413, f"리포트와 질문이 AI 입력 한도를 넘었습니다. 질문을 줄여 주세요 ({e})"[:300])
    except Exception as e:  # 연결 실패·시간 초과·응답 형식 오류: 사용자는 다시 물으면 됨. 원인은 로그에
        traceback.print_exc()
        raise HTTPException(503, f"AI 코치가 지금 답하지 못했습니다. 잠시 뒤 다시 물어봐 주세요 ({type(e).__name__})")


def _probe_audio(path):
    """소리 흐름이 있는 음원으로 해석되나(ffprobe, 파일을 쓰지 않음). ffprobe 자체를 못 돌리면(서버 문제) True — 변환 단계가 503으로 가린다."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", *A.MEDIA_INPUT_OPTIONS, "-select_streams", "a:0",
                            "-show_entries", "stream=codec_type:format=duration", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return True  # the independent bounded decoder can still process a legitimate recording
    if r.returncode:
        return False
    probe = json.loads(r.stdout)
    if not any(stream.get("codec_type") == "audio" for stream in probe.get("streams", [])):
        return False
    duration = probe.get("format", {}).get("duration")
    if duration not in (None, "N/A") and float(duration) > practice.MAX_SEC + 0.5:
        raise HTTPException(400, f"녹음이 {practice.MAX_SEC:g}초를 넘음")
    return True



PRACTICE_ID = re.compile(r"[0-9A-Za-z_-]{1,64}")
PRACTICE_LINE_MAX = 300  # 읽을 대사 상한 = 백엔드 practice.line varchar(300) (C6)


@app.post("/api/reports/{sid}/practice", tags=["리포트"], summary="이 문장 다시 말하기 — 부분 연습 음성 한 건 분석(W-E3)",
          responses={400: {"description": "입력 오류·주소 오류·60초 초과·크기 초과·빈 파일·못 읽는 음원(확정 실패)"},
                     404: {"description": "리포트 또는 메시지 없음"},
                     503: {"description": "엔진이 분석 중(Retry-After 30) 또는 녹음 받기 일시 실패·주소 만료(Retry-After 5) — 새 주소·같은 practice_id로 다시"}})
def practice_clip(sid: str, body: dict = Body(..., examples=[{
        "audio_url": "https://skala-gj-finalproj-g3-1.s3.ap-northeast-2.amazonaws.com/practices/12/123.webm?X-Amz-…",
        "message_id": "M1", "line": "시범 운영의 답변 정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다.",
        "practice_id": "123", "idempotency_key": "practice-123"}])):
    """짧은 음성(최대 60초)을 받아 적어 그 회차 같은 메시지와 비교한다(analysis/practice.py, 작업문서 C6).

    요청: {audio_url(팀 버킷 practices/ 서명 주소), message_id, line(읽으려 한 대사 0~300자), practice_id, idempotency_key}
    응답: {said_text, duration_sec, content{ok,missing,changed}, line_check{…}, pause_comparison{status, original_sec,
           current_sec, delta_sec}, pauses[{after_text, sec}], rate_sps, gesture "NOT_MEASURED", original{quote,t0,t1,rate_sps,pauses}|null,
           practice_id, idempotency_key}
    규칙: 같은 practice_id는 저장된 결과(data/sessions/{sid}/practice/{practice_id}.json)를 그대로 — 받아 적기를 다시 하지 않음.
          리포트·findings·총점은 바꾸지 않는다. 분석 lock이 바쁘면 503 + Retry-After 30(원래 회차는 그대로)"""
    b = body if isinstance(body, dict) else {}
    if not re.fullmatch(r"[\w-]+", sid):
        raise HTTPException(404)
    pid = str(b.get("practice_id") or "")
    if not PRACTICE_ID.fullmatch(pid):
        raise HTTPException(400, "practice_id는 영문·숫자·-·_ 1~64자")
    mid = str(b.get("message_id") or "")
    line = b.get("line") if b.get("line") is not None else ""
    if not isinstance(line, str) or len(line) > PRACTICE_LINE_MAX:
        raise HTTPException(400, f"line은 {PRACTICE_LINE_MAX}자 이하 글")
    url = str(b.get("audio_url") or "").strip()
    if not url:
        raise HTTPException(400, "audio_url이 없음")
    rp = DATA / sid / "report.json"
    out = DATA / sid / "practice" / f"{pid}.json"
    with project_lock(sid):
        if not rp.is_file():
            raise HTTPException(404, "리포트 없음")
        try:
            report = json.loads(_read_report_text(rp))
        except ReportSizeExceeded as exc:
            raise HTTPException(400, str(exc)) from None
        if practice.message_check(report, mid) is None:
            raise HTTPException(404, "그 회차 리포트에 없는 메시지")
        if out.exists():
            return json.loads(out.read_text())
    ext = _check_media_url(url, PRACTICE_PREFIX)
    busy = any(j.get("status") == "running" and j.get("stage") not in (None, "QUEUED") for j in jobs.values())
    if busy or not lock.acquire(blocking=False):
        raise HTTPException(503, "엔진이 리허설 분석 중이라 지금은 다시 말하기를 확인하지 못합니다. 잠시 뒤 다시 시도해 주세요",
                            headers={"Retry-After": "30"})
    try:
        with project_lock(sid):
            if not rp.is_file():
                raise HTTPException(404, "회차가 삭제됨")
            if out.exists():
                return json.loads(out.read_text())
        MEDIA_TMP.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=MEDIA_TMP) as d:
            clip = Path(d) / f"clip{ext}"
            # 받기 실패는 둘로 나눈다(#350 승민 님 W-B5 연결): 같은 녹음으로 다시 하면 되는 실패(주소 만료·네트워크·S3 일시 오류)는
            # 503 — 백엔드가 UPLOADING으로 되돌리고 새 받기 주소로 다시 부른다. 녹음 자체 문제(크기 초과·빈 파일·못 읽는 음원)는 400(확정 실패).
            # 예전엔 모두 400이라 주소가 만료되기만 해도 연습이 FAILED로 끝났고, 망가진 음원은 500이라 다시 시도로 돌았다
            try:
                _download(url, clip, max_mb=10)
            except MediaUrlExpired as e:
                raise HTTPException(503, f"녹음 주소가 만료됨 — 새 주소로 다시 ({e})"[:300], headers={"Retry-After": "5"})
            except MediaRejected as e:  # 크기 초과·빈 파일 — 문구가 아니라 형식으로 나눔(#353 승민 님)
                raise HTTPException(400, str(e)[:300])
            except (RuntimeError, OSError) as e:  # 네트워크·S3 일시 오류, 임시 파일 쓰기 실패 — 다시 하면 됨
                raise HTTPException(503, f"녹음을 받지 못함 — 잠시 뒤 다시 ({type(e).__name__})", headers={"Retry-After": "5"})
            # 400은 ffprobe가 "소리 흐름이 있는 음원으로 해석할 수 없음"을 확인한 경우만. ffprobe는 파일을 쓰지 않아 디스크 문제와 섞이지 않는다.
            # 해석은 되는데 변환(load_audio — ffmpeg가 임시 wav를 씀)이 실패하면 서버 입출력 문제로 보고 503(#353 지원 님 리뷰 1·2차:
            # CalledProcessError는 입력 해석 실패와 임시 wav 쓰기 실패 양쪽에서 나서 그것만으로는 나눌 수 없다)
            if not _probe_audio(clip):
                raise HTTPException(400, "녹음 파일을 읽지 못함 (해석할 수 없는 음원)")
            try:
                audio = A.load_audio(clip, max_seconds=practice.MAX_SEC + 0.5)
            except A.AudioTooLong as e:
                raise HTTPException(400, str(e))
            except Exception as e:
                raise HTTPException(503, f"녹음을 읽는 중 서버 오류 — 잠시 뒤 다시 ({type(e).__name__})", headers={"Retry-After": "5"})
        dur = len(audio) / A.SR
        if dur > practice.MAX_SEC + 0.5:  # 0.5초: 녹음기가 60초에서 멈출 때 생기는 여유
            raise HTTPException(400, f"녹음이 {practice.MAX_SEC:g}초를 넘음({dur:.1f}초)")
        words = A.transcribe(audio)
        try:  # 그 회차에 고정한 원문 근거(W-B8 스냅샷) — 없거나 못 읽으면 content 보류
            tl = json.loads((DATA / sid / "timeline.json").read_text())
        except (OSError, ValueError):
            tl = {}
        result = practice.analyze(report, mid, line, words, dur, practice.source_of(tl, mid), practice.plan_of(tl, mid))
        result.update(practice_id=pid, idempotency_key=str(b.get("idempotency_key") or "")[:200])
        with project_lock(sid):
            if not rp.is_file():
                raise HTTPException(404, "회차가 삭제됨")
            out.parent.mkdir(exist_ok=True)
            _write_result(out, result)
        return result
    finally:
        lock.release()


def _question(body):
    """코치 질문 칸 확인(두 엔드포인트 공통): 글이 아니거나 비었으면 400, MAX_QUESTION자 넘으면 400."""
    q = (body.get("question") if isinstance(body, dict) else None) or ""
    q = q.strip() if isinstance(q, str) else ""
    if not q:
        raise HTTPException(400, "질문을 적어 주세요")
    if len(q) > coach_chat.MAX_QUESTION:
        raise HTTPException(400, f"질문은 {coach_chat.MAX_QUESTION}자 이하로 적어 주세요")
    return q


def _project_reports(pid, until=None, sid=None):
    """같은 발표 건의 리포트 목록(오래된 → 최근). until(리포트 created)이 있으면 그 시각 전 회차 + sid 회차 자신.

    같은 초에 만들어진 다른 회차는 넣지 않는다(#리뷰 5: kst()가 초 단위로 잘라 뒤 회차가 "같은 시각"으로 들어올 수 있음).

    메시지 연속 빠짐(coach_chat.message_streaks)에 쓴다. 읽지 못하는 리포트는 건너뛴다(previous와 같은 방식)
    """
    if not pid:
        return []
    rows = []
    cutoff = datetime.fromisoformat(kst(until)) if until else None
    for d in DATA.iterdir():
        p = d / "report.json"
        if not p.exists():
            continue
        try:
            r = json.loads(_read_report_text(p))
            if not isinstance(r, dict) or r.get("project_id") != pid:
                continue
            at = datetime.fromisoformat(kst(r["created"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError, RecursionError) as exc:
            logging.warning("발표 건 회차 리포트 건너뜀: %s (%s)", d.name, type(exc).__name__)
            continue
        if cutoff is None or at < cutoff or (sid is not None and r.get("id") == sid):
            rows.append((at, {"messages": r.get("messages")}))
    return [r for _, r in sorted(rows, key=lambda x: x[0])]


@app.post("/api/projects/{pid}/ask", tags=["발표 건"], summary="AI 코치에게 묻기(리허설 전, 발표 건 자료 근거, 저장 안 함)",
          responses={400: {"description": "질문이 비었거나 너무 김"}, 401: {"description": "엔진 토큰이 없거나 다름"},
                     403: {"description": "엔진 토큰(ENGINE_TOKEN)이 설정되지 않아 꺼져 있음"}, 404: {"description": "없는 발표 건"},
                     413: {"description": "입력이 모델 한도를 넘음"}, 503: {"description": "AI(LLM)가 지금 답하지 못함 — 잠시 뒤 다시"}})
def ask_coach_project(pid: str, body: dict = Body(..., examples=[{"question": "3장에서 무엇을 더 말하면 좋을까요?"}])):
    """리허설 전에 발표 건 자료만으로 질문 하나에 답한다(coach_chat.ask_project, 결정기록 42 — 12/1 인서·승민 요청).

    백엔드 흐름(승민 12/1): POST /api/proposals/{id}/coach → attemptId가 있으면 /api/reports/{sid}/ask, 없으면 ensureProject로
    자료·고친 스크립트를 맞춘 뒤 이 주소. 스크립트(script_text)는 "[슬라이드 N]" 머리 줄로 장을 나눈 글이어야 장·after를 맞출 수 있다.
    요청: {"question": "1~500자"}
    응답: /api/reports/{sid}/ask와 같은 칸. refs[]는 자료 인용({quote, t: null, slide, source}), transcript_trimmed는 false,
          suggestion {slide, sentence, after} 또는 null (예상 초는 백엔드가 셈), message_streaks(같은 발표 건 지난 회차), materials_trimmed
    엔진 토큰·사용량 한도·lock은 /api/reports/{sid}/ask와 같다(ENGINE_TOKEN이 없으면 403)"""
    if not ENGINE_TOKEN:  # 질문 확인·LLM 호출 전에 막는다(리포트 코치와 같은 이유, #125 리뷰)
        raise HTTPException(403, "AI 코치 대화창은 백엔드를 거칠 때만 열립니다(엔진 토큰 ENGINE_TOKEN이 설정되지 않음)")
    q = _question(body)
    try:
        project = load_project(pid)
    except (ValueError, OSError) as e:  # 깨진 발표 건 파일 → 503(#리뷰 4)
        traceback.print_exc()
        raise HTTPException(503, f"AI 코치가 지금 답하지 못했습니다. 잠시 뒤 다시 물어봐 주세요 ({type(e).__name__})")
    if not isinstance(project, dict):
        raise HTTPException(404)
    try:
        return coach_chat.ask_project(project, q, history=_project_reports(pid))
    except llm.InputTooLong as e:
        raise HTTPException(413, f"발표 건 요약과 질문이 AI 입력 한도를 넘었습니다. 질문을 줄여 주세요 ({e})"[:300])
    except Exception as e:  # 리포트 코치와 같음: 다시 물으면 됨, 원인은 로그에
        traceback.print_exc()
        raise HTTPException(503, f"AI 코치가 지금 답하지 못했습니다. 잠시 뒤 다시 물어봐 주세요 ({type(e).__name__})")


@app.get("/api/projects/{pid}/coach_opener", tags=["발표 건"], summary="AI 코치 첫 말(창을 열 때, LLM 없음 — 코치 한도 안 씀)",
         responses={404: {"description": "없는 발표 건, 또는 sid가 이 발표 건의 회차가 아님"}})
def coach_opener(pid: str, sid: str | None = None):
    """창을 열 때 코치가 먼저 거는 한 줄(coach_chat.opener, 인서 12/1). 같은 발표 건 회차들의 메시지 연속 빠짐으로 코드가 만든다.

    sid가 있으면(리포트 화면에서 열 때) 그 회차까지만 센다. 없으면 모든 회차.
    응답: {"text": "2회차까지 '…' 메시지를 한 번도 말하지 않았어요", "message_id", "message_text", "missed_in_a_row", "judged"}
          또는 null(리허설 전이거나 빠진 메시지가 없음 → 화면 기본 인사)
    LLM을 부르지 않아 ENGINE_TOKEN 꺼짐(403) 규칙은 두지 않는다(다른 발표 건 GET과 같음, 엔진 토큰 확인은 미들웨어가 함)"""
    project = load_project(pid)
    if not isinstance(project, dict):
        raise HTTPException(404)
    until = None
    if sid is not None:
        # 회차 id 모양만(점 없음 — ".."로 data 밖 파일을 읽지 않게)
        p = DATA / sid / "report.json" if re.fullmatch(r"[\w-]+", sid) else None
        try:
            report = json.loads(_read_report_text(p)) if p and p.exists() else None
        except (ValueError, OSError):  # 깨진 리포트 → 첫 말 없이(화면 기본 인사). 첫 말은 없어도 되는 기능이라 오류로 안 막음
            return None
        if not isinstance(report, dict) or report.get("project_id") != pid:
            raise HTTPException(404)
        until = report.get("created")
    try:
        history = _project_reports(pid, until=until, sid=sid)
    except (TypeError, ValueError, OverflowError):  # 회차 시각을 못 읽으면 첫 말 없이(화면 기본 인사)
        return None
    return coach_chat.opener(coach_chat.message_streaks(history, project.get("messages") or []))


@app.post("/api/projects/{pid}/script/rewrite", tags=["발표 건"], summary="스크립트 한 장을 AI로 고치기(다시 쓰기·더 짧게·말투 바꾸기, 저장 안 함)",
          responses={400: {"description": "장 번호·mode·글이 잘못됨"}, 401: {"description": "엔진 토큰이 없거나 다름"},
                     403: {"description": "엔진 토큰(ENGINE_TOKEN)이 설정되지 않아 꺼져 있음"}, 404: {"description": "없는 발표 건"},
                     413: {"description": "입력이 모델 한도를 넘음"}, 503: {"description": "AI(LLM)가 지금 고치지 못함 — 잠시 뒤 다시"}})
def rewrite_script_slide(pid: str, body: dict = Body(..., examples=[{"slide_no": 3, "text": "현행 시스템은 유지 비용이 해마다 늘고 있습니다.", "mode": "SHORTER"}])):
    """스크립트 화면 'AI로 고치기' 버튼(analysis/script_rewrite.py). 발표 건 자료(그 장 슬라이드 글·메시지·RFP·제안서)를 근거로 고친다.

    백엔드 흐름: POST /api/proposals/{id}/script/slides/{n}/rewrite → ensureProject로 자료를 맞춘 뒤 저장된 그 장 글을 이 주소로.
    요청: {"slide_no": 1부터, "text": 그 장의 지금 글(0~5000자, REWRITE만 빈 글 가능 — 슬라이드 글로 새로 씀), "mode": "REWRITE"|"SHORTER"|"TONE"}
    응답: {"text": 고친 글, "unverified_numbers": 근거 글에 없는 숫자 조각, "missing_marks": 빠진 [동작]·끊어 읽기 표시,
          "changed_conditions": 숫자의 조건·뜻이 바뀌거나 조건 문장이 빠진 조각(W-E2·작업문서 C7, 없으면 [] — 백엔드가 비어 있지 않으면 거절),
          "shortened_ratio": SHORTER일 때 고친 글 ÷ 지금 글 길이(그 밖 null), "retried", "materials_trimmed", "model"}
          (숫자·표시·뜻·덜 줄어듦은 한 번 다시 고친 뒤에도 남은 것)
    엔진 토큰·사용량 한도·lock은 /api/projects/{pid}/ask와 같다(ENGINE_TOKEN이 없으면 403, 한도는 백엔드가 셈)"""
    if not ENGINE_TOKEN:  # 유료 LLM을 백엔드(소유권·한도)를 거치지 않고 부르지 못하게(코치와 같은 이유, #125 리뷰)
        raise HTTPException(403, "AI로 고치기는 백엔드를 거칠 때만 열립니다(엔진 토큰 ENGINE_TOKEN이 설정되지 않음)")
    b = body if isinstance(body, dict) else {}
    mode, text, n = b.get("mode"), b.get("text"), b.get("slide_no")
    if mode not in script_rewrite.MODES:
        raise HTTPException(400, f"mode는 {', '.join(script_rewrite.MODES)} 중 하나여야 합니다")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise HTTPException(400, "slide_no는 1 이상의 정수여야 합니다")
    if text is None:
        text = ""
    if not isinstance(text, str) or len(text) > script_rewrite.MAX_TEXT:
        raise HTTPException(400, f"text는 {script_rewrite.MAX_TEXT}자 이하의 글이어야 합니다")
    if not text.strip() and mode != "REWRITE":
        raise HTTPException(400, "고칠 글이 비어 있습니다")
    try:
        project = load_project(pid)
    except (ValueError, OSError) as e:  # 깨진 발표 건 파일 → 503(코치와 같음)
        traceback.print_exc()
        raise HTTPException(503, f"AI가 지금 스크립트를 고치지 못했습니다. 잠시 뒤 다시 시도해 주세요 ({type(e).__name__})")
    if not isinstance(project, dict):
        raise HTTPException(404)
    try:
        return script_rewrite.rewrite(project, n, text, mode)
    except llm.InputTooLong as e:
        raise HTTPException(413, f"스크립트가 AI 입력 한도를 넘었습니다. 글을 줄여 주세요 ({e})"[:300])
    except Exception as e:  # 연결 실패·시간 초과·빈 답: 다시 누르면 됨, 원인은 로그에
        traceback.print_exc()
        raise HTTPException(503, f"AI가 지금 스크립트를 고치지 못했습니다. 잠시 뒤 다시 시도해 주세요 ({type(e).__name__})")


@app.get("/api/media/{sid}", tags=["리포트"], summary="영상 파일", responses={200: {"content": {"video/mp4": {}}}, 404: {"description": "영상이 지워졌거나 없음"}})
async def media(sid: str, request: Request):
    d = _sid_dir(sid)
    name = archive.archived(d)
    if name:
        return await archive.playback(d, name, request.headers.get("range"))
    m = next(d.glob("media.*"), None)
    if not m:
        raise HTTPException(404, "영상이 지워졌거나 없음")
    return FileResponse(m)


def _sid_dir(sid):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}", sid) or not (DATA / sid).is_dir():
        raise HTTPException(404)
    return DATA / sid


@app.delete("/api/reports/{sid}/media", tags=["리포트"], summary="영상만 지우기(점수·전사문은 남김)")
def delete_media(sid: str):
    """영상(과 연구 모드 원자료)만 지운다. 점수·전사문·그래프는 남는다."""
    _delete_media(_sid_dir(sid), "사용자가 삭제")
    return {"ok": True}


@app.delete("/api/reports/{sid}", tags=["리포트"], summary="회차 전체 지우기")
def delete_session(sid: str):
    """리허설 하나를 통째로 지운다 (영상, 리포트, 채점)."""
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}", sid):
        raise HTTPException(404)
    with project_lock(sid):
        d = DATA / sid
        if jobs.get(sid, {}).get("status") == "running":
            raise HTTPException(409, "분석 중에는 지울 수 없음")
        if d.is_dir():
            name = archive.archived(d)
            if name:
                archive.request("DELETE", d, name)
            shutil.rmtree(d)
        jobs.pop(sid, None)
    return {"ok": True}


# ── 발표 건 API ──────────────────────────────────────────────
PROJECT_FIELDS = ("title", "bid_type", "domain", "time_limit_min", "rfp_text", "company_text", "competitor_text",
                  "proposal_text", "terms", "slide_titles", "messages", "slides_text", "script_text",
                  # 규정 점검 입력칸 (구현기록 140, 결정기록 35 — 엔진 API·저장만, 입력 화면은 프론트 몫)
                  # presenter_name·presenter_role·pm_name: RC1 PM 발표(엔진은 얼굴·목소리로 PM인지 모름 → 입력끼리 대조)
                  # company_names: RC3 회사 식별(회사명·약칭·제품명·대표자명), competitor_names: RC4 경쟁사 실명
                  # qa_time_limit_min: RC2 질의응답 시간(분). 발표 제한(time_limit_min)과 나눠 넣음
                  "presenter_name", "presenter_role", "pm_name", "company_names", "competitor_names", "qa_time_limit_min",
                  # score_items: 사람이 넣는 배점표(글, "평가 항목 | 서류 배점 | 발표 배점" 한 줄씩) — RFP 표를 코드가 확실히 못 읽을 때(trust false) 대신 씀
                  # (strategy.manual_score_table, 구현기록 132). 실제 RFP 3개 중 3개가 표를 못 읽어 필요
                  "score_items")
PERSON_FIELDS = ("presenter_name", "presenter_role", "pm_name")
NAME_LIST_FIELDS = ("company_names", "competitor_names")
NAME_MAX, NAME_LIST_MAX = 60, 30  # 이름 한 개 글자 수·목록 개수 상한 (저장 파일이 커지지 않게, 설계값)


@app.get("/api/projects", tags=["발표 건"], summary="발표 건 목록")
def projects():
    out = []
    for p in sorted(PROJECTS.glob("*.json")):
        pr = json.loads(p.read_text())
        out.append({k: pr.get(k) for k in ("id", "title", "created", "updated", "bid_type", "time_limit_min",
                                           "strategy_status")} | {"messages": len(pr.get("messages", [])),
                                                                  "created": kst(pr.get("created")), "updated": kst(pr.get("updated"))})
    return out


@app.post("/api/projects", tags=["발표 건"], summary="발표 건 만들기", responses={200: {"model": D.Project}})
def create_project(body: dict = Body(..., examples=[D.PROJECT_BODY_EXAMPLE])):
    pr = {"id": uuid.uuid4().hex[:8], "created": clock.now(),
          "title": "새 발표", "bid_type": "모름", "messages": []}
    _apply_project(pr, body)
    save_project(pr)
    return project_response(pr)


def _apply_project(pr, body):
    if "slides_text" in body and body["slides_text"] != pr.get("slides_text"):
        pr.pop("slide_visual_refs", None)
        pr.pop("slide_tables", None)  # 발표 자료 글을 직접 바꾸면 파일에서 읽은 표와 어긋남(W-E6)
    for k in PROJECT_FIELDS:
        if k not in body:
            continue
        v = body[k]
        if k == "messages":
            v = [{"text": str(m.get("text", ""))[:300], "source": m.get("source", "직접 입력"),
                  "why": m.get("why", "")} for m in v or [] if str(m.get("text", "")).strip()][:10]
            # ID 고정(W-E1, 작업문서 F4): 같은 글이면 지난 ID, 새 글이면 새 번호, 지운 번호는 다시 안 씀 — 순서대로 다시 매기면
            # 지난 회차와 맞추는 resolved_cards·goals·부분 연습이 다른 메시지에 붙음. 보낸 id는 무시(엔진이 정함)
            v, pr["message_id_seq"] = M.assign_ids(pr.get("messages"), v, pr.get("message_id_seq"))
        elif k in ("time_limit_min", "qa_time_limit_min"):
            v = float(v) if v not in (None, "") else None
            if v is not None and v <= 0:
                v = None  # 0·음수 분은 "제한 없음"으로 (RC2가 0으로 나누지 않게)
        elif k in PERSON_FIELDS:
            v = str(v or "").strip()[:NAME_MAX]
        elif k in NAME_LIST_FIELDS:
            # 목록(["큐랩", "QLab"])이든 쉼표·줄바꿈 글("큐랩, QLab")이든 받아 목록으로 저장 — 나누는 규칙은 rules.names_list와 같음
            v = [x[:NAME_MAX] for x in rules.names_list(v)][:NAME_LIST_MAX]
        elif k == "bid_type":
            v = v if v in qa.load_personas()["bid_types"] else "모름"
        elif k == "domain":
            v = v if v in qa.load_personas().get("domains", {}) else None
        else:
            v = str(v or "")[:200000]
        pr[k] = v


def get_project(pid: str):
    pr = load_project(pid)
    if not pr:
        raise HTTPException(404)
    return pr


@app.get("/api/projects/{pid}", name="get_project", tags=["발표 건"], summary="발표 건 조회", responses={200: {"model": D.Project}})
def read_project(pid: str):
    return project_response(get_project(pid))


@app.get("/api/projects/{pid}/qa_materials", tags=["발표 건"], summary="발표 전 문서끼리 질문 재료(꼬리 질문 먼저 시작용)",
         responses={200: {"model": D.DocQaMaterials}, 404: {"description": "발표 건 없음"}})
def project_qa_materials(pid: str):
    """RFP·제안서·슬라이드만으로 만든 질문 재료를 바로 돌려준다 (구현기록 184, 꼬리 질문 담당 요청 12/1).

    왜: 리포트의 qa_materials는 영상 받아 적기가 끝나야(4~5분 영상에 약 100초) 나온다. 사용자가 리포트를 안 보고 바로 꼬리 질문으로
        가면 그때까지 재료가 없다. 요건 경계·RFP와 다른 제안·산술·위험한 곳은 발표 말이 필요 없어 자료를 올린 직후 만들 수 있다.
    매번 계산한다(저장 안 함, LLM 없음, 1초 이내 — 디새 RFP 6만 자 0.3초) → 자료를 고치면 다음 호출에 바로 반영.
    speech_ref·said_at·qa_cards[].speech는 null(아직 발표 전). 발화 재료(숫자 차이·빠뜨린 메시지·용어 바뀜)는 리포트에만 있다.
    리포트가 오면 같은 key의 행이 리포트에도 있으므로 key로 합치면 된다(id·rank는 리포트에서 다시 매겨짐).
    """
    pr = get_project(pid)
    return QM.build_documents(pr)


@app.post("/api/projects/{pid}/coverage", tags=["발표 건"], summary="리허설 전 배점 지도(영상 없이 자료만, LLM 없음, 저장 안 함)",
          responses={200: {"model": D.CoverageMap}, 400: {"description": "RFP(또는 배점표)가 없음"},
                     404: {"description": "발표 건 없음"}})
def project_coverage(pid: str):
    """그 발표 건 자료(RFP·제안서·슬라이드·스크립트)만으로 평가 항목별 배점 지도를 돌려준다 (구현기록 196, 개선계획 9-2).

    왜: 배점 지도는 리허설 전(자료 올리기 화면)과 리허설 후(리포트 coverage.map) 두 곳에 같은 표로 나온다. 리포트 쪽은 영상
        분석이 끝나야 나오므로, 자료만 올린 단계에서 "배점 큰 항목이 슬라이드·스크립트에 빠졌나"를 바로 보려면 영상 없는 API가 필요하다.
    방법: coverage.build_map — 칸 판정은 코드(낱말 겹침, LLM 안 씀), 예상 시간 = 항목에 이어진 스크립트 글자(공백 뺌) ÷ 5 올림(결정기록 42).
    매번 계산한다(저장 안 함, 1초 안 목표) → 자료를 고치면 다음 호출에 바로 반영. 리포트의 coverage.map과 같은 모양이고
    cells.speech·spoken_sec·evidence_points만 null(아직 발화 없음). 엔진 토큰 확인은 미들웨어가 한다(다른 발표 건 API와 같음).
    POST인 이유: 개선계획 9-2 명세와 프론트 호출 약속(계산을 시키는 요청). 발표 건은 바꾸지 않는다.
    """
    pr = get_project(pid)
    out = coverage.build_map(pr)
    if out is None:  # RFP도 사람이 넣은 배점표도 없음 → 평가 항목이 없어 지도를 못 만든다
        raise HTTPException(400, "RFP(또는 배점표)를 먼저 넣으세요")
    return out


@app.put("/api/projects/{pid}", tags=["발표 건"], summary="발표 건 고치기(보낸 칸만)", responses={200: {"model": D.Project}})
def update_project(pid: str, body: dict = Body(..., examples=[D.PROJECT_BODY_EXAMPLE])):
    with project_lock(pid):
        pr = get_project(pid)
        _apply_project(pr, body)
        if body.get("slides_text") == "" and body.get("slide_titles") == "":
            pr["slide_extractor_version"] = SLIDE_EXTRACTOR_VERSION
        save_project(pr)
        return project_response(pr)


@app.post("/api/projects/{pid}/slides", tags=["발표 건"], summary="발표 자료(pptx·pdf) 올리기 → 슬라이드 글자·제목, pptx 노트로 스크립트",
          responses={200: {"model": D.SlidesUploaded}, 204: {"description": "이미 현 버전으로 처리한 자료"}, 400: {"description": "장표 본문·노트를 읽을 수 없는 파일"}})
def upload_slides(pid: str, file: UploadFile = File(...), replace_script: bool = False, refresh_only: bool = False):
    """발표 자료(pptx 또는 pdf)를 올리면 슬라이드별 글자와 제목을 채운다 (결정기록 13).

    pptx에 발표자 노트가 있으면 "[슬라이드 N]" 모양 대본으로 만들어 스크립트 칸에 넣는다. 스크립트를 이미 적었으면
    그대로 두고 script_kept를 돌려준다(?replace_script=true면 노트로 바꿈). ?replace_script=true인데 노트가 없으면
    (pdf, 노트 없는 pptx) 예전 스크립트를 비우고 script_cleared=true. 숨긴 슬라이드는 빼고 번호를 다시 매긴다.
    출력: {slides, titles, pages_without_text(본문이 빈 장 번호), hidden(숨긴 장 수), notes_slides, script_from_notes, script_kept, script_cleared}
    refresh_only=true는 같은 원본을 새 추출기로 한 번 다시 읽는다. 이미 처리했으면 204, 저장된 대본은 보존한다.
    보정 중 원본을 판독할 수 없으면 오래된 본문·제목을 비우고 400을 돌려준다. 일시적인 처리 실패는 다음 회차에 재시도한다.
    """
    lock = project_lock(pid)
    with _document_wait() as remaining:
        if not lock.acquire(timeout=remaining):
            raise _document_busy()
    try:
        pr = get_project(pid)
        if refresh_only and not needs_slide_refresh(pr):
            return Response(status_code=204)
        try:
            return _extract_project_slides(pr, file, replace_script, refresh_only)
        except HTTPException as exc:
            if refresh_only and exc.status_code == 400:
                pr.pop("slide_visual_refs", None)
                pr.update(slides_text="", slide_titles="", slide_extractor_version=SLIDE_EXTRACTOR_VERSION)
                save_project(pr)
            raise
    finally:
        lock.release()


def _extract_project_slides(pr, file, replace_script, refresh_only):
    suffix = Path(file.filename or "slides.pptx").suffix.lower()
    if suffix not in (".pptx", ".pdf"):
        raise HTTPException(400, "pptx 또는 pdf만 받음")
    slides, hidden, refs = _parse_upload("slides", file)
    # 발표 자료 PDF도 깨진 글꼴이면 슬라이드 글자가 엉뚱한 한글 → 슬라이드 시점·메시지 추출이 틀린다. 저장하기 전에 막는다 (구현기록 106)
    pages_without_text = [s["n"] for s in slides if not s["text"].strip()]
    if len(pages_without_text) == len(slides) and not any(s.get("notes") for s in slides):
        raise HTTPException(400, "발표 자료에서 본문이나 발표자 노트를 읽을 수 없습니다. 이미지로 된 장표는 글자가 포함된 PDF나 PPTX로 올려 주세요.")
    bad = M.hangul_garbled("\n".join(x["text"] for x in slides)) if suffix == ".pdf" else None
    if bad:
        raise HTTPException(400, f"PDF 글자가 엉뚱한 한글로 깨져서 나옴 (가장 많은 글자 3개가 {bad:.0%}). 글꼴 정보가 깨진 PDF입니다. pptx로 올리거나 원본에서 PDF를 다시 만들어 주세요")
    if refs:
        pr["slide_visual_refs"] = refs
    else:
        pr.pop("slide_visual_refs", None)
    pr["slides_text"] = "\n\n".join(f"[슬라이드 {x['n']}]\n{x['text']}" for x in slides)
    # 장별 표(W-E6, 작업문서 F8 — 지원 님 W-J4가 PPTX 표만 읽음). 대본 다시 쓰기 재료에 그 장의 표를 따로 넣으려고 저장.
    # 엔진이 만드는 칸이라 PROJECT_FIELDS에 없음(백엔드가 보내지 않음). PDF·표 없는 자료면 지움
    tables = {str(x["n"]): x["tables"] for x in slides if x.get("tables")}
    if tables:
        pr["slide_tables"] = tables
    else:
        pr.pop("slide_tables", None)
    titles = M.slide_titles(slides)
    pr["slide_titles"] = "\n".join(titles)
    # 발표자 노트를 대본으로 (팀 요청 5절 3번, 구현기록 38). 이미 적은 스크립트는 덮어쓰지 않는다 — replace_script=1이면 덮어씀
    notes = M.notes_script(slides)
    had_script = bool((pr.get("script_text") or "").strip())
    kept = bool(notes) and had_script and (refresh_only or not replace_script)
    # replace_script=1 = "스크립트는 이 파일 노트를 따른다" (구현기록 96, PR #93). 팀 앱은 스크립트를 노트에서만 받아서,
    # 노트 없는 새 버전(pdf, 노트 없는 pptx)을 올리면 예전 버전 노트가 남아 슬라이드와 어긋났다 → 이때는 비운다
    cleared = not refresh_only and replace_script and not notes and had_script
    from_notes = bool(notes) and not kept and not refresh_only
    if from_notes:
        pr["script_text"] = notes
    elif cleared:
        pr["script_text"] = ""
    pr["slide_extractor_version"] = SLIDE_EXTRACTOR_VERSION
    save_project(pr)
    return {"slides": len(slides), "titles": titles, "pages_without_text": pages_without_text, "hidden": hidden,
            "notes_slides": sum(1 for x in slides if x.get("notes")),
            "script_from_notes": from_notes, "script_kept": kept, "script_cleared": cleared}


@app.post("/api/projects/{pid}/messages/auto", tags=["발표 건"], summary="꼭 전달할 메시지 자동 추출(근거 없으면 버림)")
def auto_messages(pid: str, save: bool = False, runs: int = 1):
    """슬라이드·스크립트·제안서에서 꼭 전달할 메시지 3~5개를 자동으로 뽑는다. 근거 구절이 없거나 자료에 없는 숫자·기한이 있으면 버린다.

    제안서·RFP(11/30, 자료 올리기 화면 요청): 제안서(proposal_text)는 슬라이드처럼 근거로 쓰고(그 메시지는 slide null, doc "제안서"),
      RFP(rfp_text)는 평가 항목 참고로만 넣는다(RFP 문장 인용 후보는 버려짐). 발표 자료·스크립트가 없어도 제안서가 있으면 뽑는다.
      RFP만 있으면 400 — 우리 주장(제안서·발표 자료)이 없어 메시지가 될 근거가 없다

    출력: {messages, dropped, model, warn, saved, quality}. warn = 경고 문장 목록(화면에 그대로 보여도 되는 말, 없으면 []) — 구현기록 127
      예: "발표 자료가 길어 2묶음으로 나눠서 뽑았습니다 …", "대본에 [슬라이드 N] 표시가 없어 대본을 장 없이 넣었습니다 …"
      quality = 후보마다 품질 경고(msgquality, 점수 밖 "확인해 보세요", 구현기록 156)
    ?save: 기본 false = 후보만 돌려주고 발표 건 메시지는 그대로 둔다. 저장은 사용자가 고른 것만 PUT /api/projects/{pid}로
      (백엔드 key-messages, 엔진 개발 화면은 '저장' 버튼). 예전엔 누를 때마다 저장된 메시지(사용자가 고친 것 포함)를 후보로 덮어썼고,
      백엔드가 2분에 끊어도 엔진은 끝까지 돌아 저장했다(#107 리뷰). ?save=true면 예전처럼 저장. saved 칸에 저장했는지
    ?runs=N(1~5, 기본 1): N번 시드를 바꿔 뽑아 2번 이상 나온 메시지만(messages.extract_multi, 구현기록 158). 메시지마다 count·confidence.
      LLM 호출이 N배라 오래 걸린다 — 백엔드 2분 제한을 넘을 수 있어 화면에서 고를 때만
    503: 엔진이 리허설 분석(또는 다른 LLM·받아 적기 작업) 중이면 기다리지 않고 바로 돌려준다(구현기록 159). 예전엔 분석 lock을
         기다려 몇 분 걸렸고 백엔드 2분 제한에 끊겼다. Retry-After 30초. 발표 건 메시지는 바뀌지 않는다
    413: 나눠도 모델 입력 한도에 못 넣음(llm.InputTooLong). 예전엔 잡지 않아 500이었다 — Ollama 8,192토큰에서 15~20분 발표 (구현기록 127)
         같은 자료로 다시 보내도 같은 413이니 다시 시도하지 말고 사용자에게 문구를 보여 준다. 발표 건 메시지는 바뀌지 않는다
    """
    pr = get_project(pid)
    slides = M.parse_slides_text(pr.get("slides_text", ""), pr.get("slide_titles"))
    proposal, rfp = (pr.get("proposal_text") or "").strip(), (pr.get("rfp_text") or "").strip()
    if not slides and not (pr.get("script_text") or "").strip() and not proposal:
        if rfp:
            raise HTTPException(400, "RFP만으로는 우리 메시지를 뽑을 수 없습니다. 제안서나 발표 자료를 올려 주세요")
        raise HTTPException(400, "발표 자료·스크립트·제안서 중 하나를 먼저 넣으세요")
    if not 1 <= runs <= M.MULTI_RUNS:
        raise HTTPException(400, f"runs는 1~{M.MULTI_RUNS}")
    warn = []
    # 분석 중이면 즉시 503: 접수 뒤 영상 받기·받아 적기 단계(QUEUED가 아닌 running)이거나 lock을 누가 쥐고 있으면.
    # lock은 기다리지 않고 잡아 본다(blocking=False) — 잡았으면 끝날 때 반드시 놓는다
    busy = any(j.get("status") == "running" and j.get("stage") not in (None, "QUEUED") for j in jobs.values())
    if busy or not lock.acquire(blocking=False):
        raise HTTPException(503, "엔진이 리허설 분석 중이라 지금은 메시지를 뽑지 못합니다. 분석이 끝난 뒤 다시 눌러 주세요",
                            headers={"Retry-After": "30"})
    try:
        if runs > 1:
            r = M.extract_multi(slides, pr.get("script_text", ""), runs=runs, warn=warn, proposal=proposal, rfp=rfp)
        else:
            r = M.extract(slides, pr.get("script_text", ""), warn=warn, proposal=proposal, rfp=rfp)
    except llm.InputTooLong as e:
        # 413 Content Too Large: 요청(발표 자료)이 커서 처리 못 함. 문장은 사용자에게 그대로 보여도 되는 말
        raise HTTPException(413, f"발표 자료가 길어 나눠서 뽑으려 했지만 한 묶음도 모델 입력 한도에 넣지 못했습니다. 슬라이드·대본·제안서를 줄여 다시 올려 주세요 ({e})"[:300])
    finally:
        lock.release()
    from analysis import msgquality  # 후보 품질 경고(점수 밖, 구현기록 156)
    r["quality"] = msgquality.for_messages(r["messages"], pr.get("slides_text", ""), pr.get("script_text", ""), pr.get("slide_titles"))
    r["saved"] = save
    if save:
        with project_lock(pid):
            current = get_project(pid)
            # 자동 추출로 저장할 때도 같은 ID 고정 규칙(W-E1) — 예전 메시지와 같은 글이면 그 ID를 이어 씀
            current["messages"], current["message_id_seq"] = M.assign_ids(
                current.get("messages"), [{k: v for k, v in m.items() if k != "id"} for m in r["messages"]],
                current.get("message_id_seq"))
            save_project(current)
            # 응답에도 저장한 ID를 그대로 — 응답과 다음 발표 건 조회의 ID가 같게(#325 지원 님 리뷰 2)
            r["messages"] = [{**m, "id": c["id"]} for m, c in zip(r["messages"], current["messages"])]
    return r


@app.post("/api/projects/{pid}/coaching-plan/suggest", tags=["발표 건"], summary="문장별 사전 코칭 — 메시지 하나의 행동 후보(W-E8)",
          responses={400: {"description": "입력 오류"}, 404: {"description": "발표 건 또는 메시지 없음"}})
def coaching_plan_suggest(pid: str, body: dict = Body(..., examples=[{
        "message_id": "M1", "message_text": "정답률 95% 이상, 미달 항목 확대 제외", "slide_no": 4, "revision": "r-12",
        "script_text": "시범 운영의 답변 정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다.",
        "source_text": "정답률 95% 이상 항목만 확대"}])):
    """메시지 하나에 고를 수 있는 전달 행동 후보와 근거 인용(작업문서 C9). 이번 시연 범위는 PAUSE(두 대사 사이 쉼).

    백엔드(W-B8 #347)가 소유권을 확인한 뒤 그 판본을 보낸다. 엔진은 저장하지 않는다(선택 저장·회차 스냅샷은 백엔드).
    요청: {message_id(W-E1 고정 ID), message_text, slide_no, revision, script_text(그 장 대본 ≤5000자),
           source_text(그 장 장표 글, 참고만 — 근거는 발표 건에 등록된 문서에서 고름)}
          예전 모양 script_quote·source_quote(근거 구절을 직접 지정)도 받는다
    응답: {message_id, slide_no, revision, candidates: [{kind, instruction, anchor_text}], source_quote, script_quote}
          근거가 발표 건 문서에 없으면 candidates [] · source_quote·script_quote null"""
    b_ = body if isinstance(body, dict) else {}
    mid = str(b_.get("message_id") or "")
    script_t = b_.get("script_text") if b_.get("script_text") is not None else (b_.get("script_quote") or "")
    source_q = b_.get("source_quote") or ""
    msg_t = b_.get("message_text") or ""
    for v, limit in ((script_t, 5000), (source_q, 2000), (msg_t, 300), (b_.get("source_text") or "", 5000)):
        if not isinstance(v, str) or len(v) > limit:
            raise HTTPException(400, "script_text 5000자·source_quote 2000자·message_text 300자·source_text 5000자 이하 글")
    pr = get_project(pid)
    got = plans.suggest(pr, mid, script_t, source_q, msg_t)
    if got is None:
        raise HTTPException(404, "발표 건에 없는 메시지")
    return {"message_id": mid, "slide_no": b_.get("slide_no"), "revision": b_.get("revision"), **got}


@app.delete("/api/projects/{pid}", tags=["발표 건"], summary="발표 건 지우기")
def delete_project(pid: str):
    if not re.fullmatch(r"[0-9a-f]{8}", pid):
        raise HTTPException(404)
    with project_lock(pid):
        (PROJECTS / f"{pid}.json").unlink(missing_ok=True)
    return {"ok": True}


@app.post("/api/projects/{pid}/strategy")
def make_strategy(pid: str):
    """발표 전략을 만든다 (LLM, 수십 초~몇 분). 상태는 GET /api/projects/{pid}의 strategy_status."""
    with project_lock(pid):
        pr = get_project(pid)
        if pr.get("strategy_status") == "running":
            raise HTTPException(409, "이미 만드는 중")
        pr["strategy_status"] = "running"
        save_project(pr)

    def work():
        warn = []
        try:
            with lock:
                st = strategy.build(pr.get("rfp_text", ""), pr.get("company_text", ""),
                                    pr.get("competitor_text", ""), pr.get("proposal_text", ""), warn)
            result = dict(strategy=st, strategy_status="done", strategy_error="")
        except Exception as e:
            traceback.print_exc()
            result = dict(strategy_status="error", strategy_error=f"{e}" + (f" ({'; '.join(warn)})" if warn else ""))
        with project_lock(pid):
            cur = load_project(pid)
            if cur is not None:
                cur.update(result)
                save_project(cur)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


def _run_document_worker(kind, path):
    output = path.parent / "result.json"
    worker_env = {
        "PATH": os.defpath,
        "HOME": str(path.parent),
        "TMPDIR": str(path.parent),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "DOCUMENT_WORKER_REQUIRE_FILESYSTEM_SANDBOX": os.environ.get("DOCUMENT_WORKER_REQUIRE_FILESYSTEM_SANDBOX", "0"),
    }
    proc = subprocess.Popen([sys.executable, "-m", "analysis.document_worker", kind, str(path), str(output)],
                            cwd=ROOT, env=worker_env, start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        status = proc.wait(timeout=DOCUMENT_WORKER_SECONDS)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        raise HTTPException(504, "문서를 읽는 시간이 초과됐습니다")
    if status == -signal.SIGXCPU:
        raise HTTPException(400, "문서 처리 CPU 한도를 초과했습니다")
    if status > 0:
        raise HTTPException(503, "문서 처리 워커에서 오류가 발생했습니다")
    if status < 0 or not output.is_file() or output.stat().st_size > MAX_RESULT_BYTES:
        raise HTTPException(400, "문서 처리 자원 한도를 넘습니다")
    return json.loads(output.read_bytes())


def _parse_upload(kind, file):
    src = file.file
    src.seek(0, 2)
    if src.tell() > EXTRACT_MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"{EXTRACT_MAX_MB}MB 넘는 파일은 받지 않음")
    src.seek(0)
    MEDIA_TMP.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".pptx", ".doc", ".docx", ".hwp", ".hwpx", ".txt", ".md"}:
        suffix = ".txt"  # legacy plain-text uploads without a recognized suffix
    ticket = _document_slot.reserve()
    if ticket is None:
        raise _document_busy()
    try:
        with _document_wait() as remaining:
            if not ticket.wait(remaining):
                raise _document_busy()
        with tempfile.TemporaryDirectory(dir=MEDIA_TMP) as tmp:
            path = Path(tmp) / ("source" + suffix)
            with path.open("wb") as dest:
                shutil.copyfileobj(src, dest, 256 * 1024)
            reply = _run_document_worker(kind, path)
            if "error" in reply:
                raise HTTPException(reply["status"], reply["error"])
            return reply["result"]
    finally:
        _document_slot.release(ticket)


@app.post("/api/extract")
def extract_text(file: UploadFile = File(...)):
    """RFP·제안서 파일(PDF, DOCX, HWP, HWPX, TXT, MD)에서 글자를 뽑는다. 파일은 저장하지 않는다. 스캔 PDF(이미지)는 글자가 없어 안 된다.

    출력: {text, pages(PDF 쪽 수, 그 밖은 null), chars, skipped_pages(PDF에서 글을 못 읽어 건너뛴 쪽 번호, 그 밖은 없음)}. 못 읽으면 400과 이유 문장.
    PDF는 쪽마다 따로 읽어 실패한 쪽만 건너뛴다(12/3). 건너뛴 쪽이 절반을 넘으면 400.
    PDF 400 이유: 글자가 거의 없음(스캔), 정상 글자 70% 미만, 엉뚱한 한글 몇 개로 몰림(깨진 글꼴 PDF, 구현기록 106)
    DOCX는 구현기록 95(백엔드에 글 뽑기가 없어 엔진 한 곳에서 읽기, 백엔드 요청 11/25).
    HWP·HWPX(구현기록 189, 12/1): 공공 RFP는 대부분 한글 파일이라 엔진에서 읽는다(analysis/hwp.py). docx와 같은 모양(문단 한 줄,
      표는 행마다 " | "). 400 이유: 암호·배포용 문서, 깨진 파일, hwp 3.0 이하. 예전엔 hwp·hwpx를 400으로 막아 PDF·docx로 다시 저장하게 했다.
    DOC(예전 워드)는 여전히 400 — 예전엔 확장자가 pdf가 아니면 모두 글자로 풀어서 깨진 글자가 그대로 rfp_text에 들어갈 수 있었다.
    """
    return _parse_upload("extract", file)
