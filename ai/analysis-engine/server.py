"""로컬 서버: 화면(web/) 제공 + 분석 작업 접수 + 리포트 저장.

실행: .venv/bin/uvicorn server:app --port 8000   →  http://localhost:8000
"""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import logging
import math
import os
import queue
import re
import shutil
import tempfile
import media_archive as archive
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx
import numpy as np
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from analysis import audio as A
from analysis import clock
from analysis.clock import KST, kst
from analysis import compare as C
from analysis import coach_chat, llm, qa, rules, strategy  # rules: 이름 목록 칸 나누기(규정 점검 입력칸, 구현기록 140)
from analysis import qa_materials as QM  # 발표 전 문서끼리 질문 재료 API (구현기록 184)
from analysis import coverage  # 리허설 전 배점 지도 API (구현기록 196)
from analysis import messages as M
from analysis.pipeline import RUBRIC_PATH, SCHEMA_VERSION, analyze, rescore
from analysis.scoring import CONTEXTS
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
MEDIA_URL_HOSTS = [h.strip().lower() for h in os.environ.get("MEDIA_URL_HOSTS", "").split(",") if h.strip()]  # 로컬 시험용: 정확히 같은 호스트면 버킷 검사 생략
MEDIA_URL_ALLOW_HTTP = os.environ.get("MEDIA_URL_ALLOW_HTTP") == "1"  # 로컬 시험용. 배포는 https만
MEDIA_MAX_MB = int(os.environ.get("MEDIA_MAX_MB", "2048"))
# 영상 길이 상한(분). 넘으면 받아 적기·AI 판정 전에 실패로 끝낸다 — 긴 영상 한 건이 GPU·OpenAI 비용을 크게 쓰지 않게(팀 사용량 제한 2번, 11/30).
# 20분: 팀 시험 영상은 15분까지(결정기록 27)이고 실제 제안 발표는 그보다 짧아, 여유를 두고 20분. 0이면 확인하지 않는다
MAX_VIDEO_MIN = float(os.environ.get("MAX_VIDEO_MIN", "20"))
# 받은 영상은 PVC가 아니라 임시 디스크(emptyDir)에 두고, 분석 성공·실패와 관계없이 지운다. 리포트·전사문·감지 결과는 PVC(DATA)
MEDIA_TMP = Path(os.environ.get("MEDIA_TMP_DIR", "/tmp/engine-media"))
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx INFO 로그는 요청 주소 전체(서명 포함)를 찍는다
MEDIA_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".m4a", ".mp3", ".wav"}

import api_docs as D  # noqa: E402  Swagger 문서용 (응답은 바꾸지 않음, 구현기록 42)


@asynccontextmanager
async def lifespan(app):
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


def _check_media_url(url):
    """받을 수 있는 영상 주소인지 보고 확장자를 돌려준다. 안 되면 400."""
    try:
        u = urlsplit(url)
        host = (u.hostname or "").lower()
    except ValueError:
        raise HTTPException(400, "영상 주소가 잘못됨")
    if u.scheme != "https" and not (MEDIA_URL_ALLOW_HTTP and u.scheme == "http"):
        raise HTTPException(400, "영상 주소는 https만 받음")
    if host not in MEDIA_URL_HOSTS:
        key = _media_key(u)
        if key is None or not key.startswith(MEDIA_PREFIX) or ".." in key.split("/"):
            raise HTTPException(400, f"팀 버킷({MEDIA_BUCKET}/{MEDIA_PREFIX}) 주소만 받음: {_safe_url(url)}")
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
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
                           capture_output=True, text=True, timeout=60)
        out = r.stdout.strip()
        if r.returncode == 0 and out and out != "N/A" and float(out) > 0:
            return float(out)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    try:
        proc = subprocess.Popen(["ffprobe", "-v", "error", "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0",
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
        return
    limit = MAX_VIDEO_MIN * 60
    sec = _media_seconds(media, stop_after=limit)
    if sec is None:
        raise VideoLengthUnknown("영상 길이를 확인하지 못함 — 파일이 깨졌거나 읽을 수 없는 형식(mp4로 다시 올려 주세요)")
    if sec > limit:
        # 패킷을 흘려 읽을 때는 상한을 넘는 순간 멈춰 실제 길이를 모르므로 "넘음"만 적는다
        raise VideoTooLong(f"영상이 {MAX_VIDEO_MIN:g}분을 넘음 — {MAX_VIDEO_MIN:g}분 이하로 올려 주세요")


class MediaUrlExpired(RuntimeError):
    """presigned 주소 만료(또는 거부). 백엔드는 저장한 객체 키로 주소를 다시 발급해 새로 요청한다."""


def _url_expired(url):
    """presigned 주소의 X-Amz-Date + X-Amz-Expires가 지났나. 표시가 없으면 False(받아 보고 403으로 판단)."""
    from urllib.parse import parse_qs
    q = {k.lower(): v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    try:
        t = datetime.strptime(q["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) >= t + timedelta(seconds=int(q["x-amz-expires"]))
    except (KeyError, ValueError):
        return False


def _download(url, dest):
    """주소에서 영상을 받아 dest에 쓴다. 넘겨주기(redirect)는 따라가지 않는다(허용 호스트 밖으로 새지 않게).
    오류 문구에 주소의 ?뒤가 들어가지 않게 직접 만든다."""
    limit = MEDIA_MAX_MB * 1024 * 1024
    got = 0
    if _url_expired(url):
        raise MediaUrlExpired(f"영상 주소 만료(대기 중) ({_safe_url(url)})")
    try:
        with httpx.stream("GET", url, follow_redirects=False, timeout=httpx.Timeout(60.0, connect=10.0)) as r:
            if r.status_code == 403:
                raise MediaUrlExpired(f"영상 주소 거부(HTTP 403, 만료 가능) ({_safe_url(url)})")
            if r.status_code != 200:
                raise RuntimeError(f"영상 받기 실패: HTTP {r.status_code} ({_safe_url(url)})")
            with dest.open("wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    got += len(chunk)
                    if got > limit:
                        raise RuntimeError(f"영상이 {MEDIA_MAX_MB}MB를 넘음")
                    f.write(chunk)
    except httpx.HTTPError as e:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"영상 받기 실패: {type(e).__name__} ({_safe_url(url)})") from None
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if got == 0:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"받은 영상이 비어 있음 ({_safe_url(url)})")


def _run(sid, media, timeline, title, url=None):
    job = jobs[sid]
    srt = DATA / sid / "srt_words.json"  # 사람이 고친 자막이 있으면 전사 대신 쓴다
    live_f = DATA / sid / "live_words.json"  # 녹화 중 받아 적은 단어가 있으면 그것을 쓰고 빠진 구간만 다시 (2단계 A)
    archived_name = archive.archived(DATA / sid)
    temporary_media = None
    try:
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
        _check_length(media)
        project = load_project(timeline.get("project_id"))
        with lock:
            # 앞 회차는 lock 안에서 찾는다: 두 회차를 한꺼번에 넣으면 앞 회차 리포트가 저장되기 전에 찾게 된다 (구현기록 15)
            prev = previous(sid, timeline.get("project_id"), title, job["created"])
            rep = analyze(media, timeline, title, log=lambda s: job.update(step=s), stage=lambda s: job.update(stage=s),
                          words=json.loads(srt.read_text()) if srt.exists() else None, project=project, prev=prev,
                          live=json.loads(live_f.read_text()) if live_f.exists() and not srt.exists() else None)
        rep["id"] = sid
        rep["created"] = job["created"]  # 회차 순서는 분석이 끝난 시각이 아니라 접수 시각
        rep["media"] = media.name if not url else f"media{media.suffix}"
        rep["sample"] = timeline.get("sample", False)
        (DATA / sid / "report.json").write_text(json.dumps(rep, ensure_ascii=False))
        job.update(status="done", step="완료", stage=None)  # stage는 running일 때만 값이 있다
    except Exception as e:
        traceback.print_exc()
        job.update(status="error", step=str(e), stage=None)
        # 실패도 파일로 남긴다: 서버를 다시 켜도 백엔드가 실패 이유를 받을 수 있게 (팀 요청 3절, 구현기록 35)
        # report.json이 아니라 error.json에 쓴다 — report.json을 읽는 다른 곳(목록·비교·도구)이 깨지지 않게
        (DATA / sid / "error.json").write_text(json.dumps(_failed(sid, title, job["created"], timeline, e), ensure_ascii=False))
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
    live = live_sessions.get(str((timeline.get("live_caption") or {}).get("live_id") or ""))
    if live and live["covered"]:
        (d / "live_words.json").write_text(json.dumps({"words": live["words"], "covered": live["covered"]}, ensure_ascii=False))
    created = clock.now()
    meta = {"title": title, "created": created, "project_id": timeline.get("project_id"), "consent": timeline.get("consent")}
    if url:
        meta["source_url"] = _safe_url(url)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
    _start(sid, media, timeline, title, created, url)
    return sid


# 분석 작업은 접수 순서대로 하나씩 한다. 작업마다 스레드를 띄우면 lock을 먼저 잡는 순서가 정해지지 않아,
# 2회차가 1회차보다 먼저 분석되면 "지난 회차"를 찾지 못한다 (구현기록 15)
work_q: "queue.Queue" = queue.Queue()


def _worker():
    while True:
        args = work_q.get()
        try:
            _run(*args)
        finally:
            work_q.task_done()


threading.Thread(target=_worker, daemon=True).start()


def _start(sid, media, timeline, title, created, url=None):
    # stage: 화면용 단계 코드(pipeline.STAGES). 작업 줄에 넣은 때는 QUEUED — 엔진은 한 번에 하나씩 분석한다 (구현기록 87)
    jobs[sid] = {"status": "running", "step": "대기 중", "stage": "QUEUED", "created": created}
    work_q.put((sid, media, timeline, title, url))


def _resume_unfinished():
    """완료되지 않은 직접 업로드를 다시 접수한다. 회차 하나의 손상은 그 회차 안에서 처리한다."""
    for d in sorted(DATA.iterdir()):
        title, created, timeline = "제목 없음", clock.now(), {}
        try:
            if not d.is_dir() or (d / "report.json").exists() or (d / "error.json").exists():
                continue
            meta = _meta(d)
            if not isinstance(meta, dict):
                raise ValueError("meta.json 형식 오류")
            if meta.get("source_url"):
                continue  # S3 다운로드 주소 재발급은 백엔드 담당
            title = meta.get("title") or title
            created = _session_created(d, meta)
            media = next(d.glob("media.*"), None)
            name = archive.archived(d)
            if name:
                media = d / name
            elif not media or not media.is_file() or media.stat().st_size == 0:
                raise ValueError("복구할 영상 없음")
            saved = json.loads((d / "timeline.json").read_text())
            if not isinstance(saved, dict):
                raise ValueError("timeline.json 형식 오류")
            timeline = saved
            _start(d.name, media, timeline, title, created)
        except (ValueError, OverflowError, RecursionError, OSError) as exc:
            logging.warning("리허설 회차 복구 실패: %s (%s)", d.name, type(exc).__name__)
            failure = _failed(d.name, title, created, timeline, exc)
            try:
                tmp = d / "error.json.tmp"
                tmp.write_text(json.dumps(failure, ensure_ascii=False))
                tmp.replace(d / "error.json")
            except OSError:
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
def load_project(pid):
    if not pid or not re.fullmatch(r"[0-9a-f]{8}", str(pid)):
        return None
    p = PROJECTS / f"{pid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def save_project(pr):
    pr["updated"] = clock.now()
    (PROJECTS / f"{pr['id']}.json").write_text(json.dumps(pr, ensure_ascii=False, indent=1))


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
            r = json.loads(p.read_text())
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
            r = json.loads(p.read_text())
            if not isinstance(r, dict):
                raise ValueError("report.json 형식 오류")
            r["media_deleted"] = {"at": clock.now(), "why": why}
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(r, ensure_ascii=False))
            tmp.replace(p)


# ── 같은 와이파이의 팀원 접속 (tools/serve_lan.py가 LAN_PASSWORD를 넣고 HTTPS로 띄울 때만 켜짐) ──
# 방식 출처: gesture-script-demo(Cue)의 팀 테스트 모드 (접속 암호, Host·Origin 확인)
LAN_PASSWORD = os.environ.get("LAN_PASSWORD")
LAN_HOSTS = set(filter(None, os.environ.get("LAN_HOSTS", "").split(",")))
_cookie = hashlib.sha256(f"cue-lan:{LAN_PASSWORD}".encode()).hexdigest() if LAN_PASSWORD else None
LOGIN = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>접속 암호</title><body style="font-family:sans-serif;max-width:360px;margin:15vh auto;padding:0 16px">
<h2>발표 코칭 분석 엔진</h2><p>진행자에게 받은 접속 암호를 넣으세요.</p>
<form method=post action=/lan-login><input name=password type=password autofocus style="width:100%;padding:8px">
<button style="margin-top:10px;padding:8px 16px">들어가기</button></form>{msg}</body>"""


# ── 백엔드↔엔진 공유 토큰 (고도화 25번, 11/29 종합 검토 7-2)
# 왜: 배포에서 Ingress(hello.yaml)가 엔진 /api를 밖으로 그대로 열어 두어, 팀 공용 basic auth만 알면 모든 사용자의
#     리포트·전사문을 읽고 지울 수 있었다. 엔진 인증이 없고 백엔드↔엔진 사이에도 확인이 없었다.
# 방법: ENGINE_TOKEN이 있으면 /api/·/docs-files/ 요청은 X-Engine-Token 헤더가 같아야 한다(다르거나 없으면 401).
#       백엔드는 같은 값을 engine.token(환경 변수 ENGINE_TOKEN)으로 받아 모든 엔진 호출에 붙인다(RestClientConfig).
#       비어 있으면(로컬 8001·8002, 엔진 개발 화면) 예전과 똑같이 확인하지 않는다 → 켜는 시점은 배포 Secret으로 정한다.
# 예외: k8s 확인(startup·readiness·liveness)이 토큰 없이 부르는 GET /api/rubric — 채점 기준표라 사용자 데이터가 없다.
# 주의: 엔진 개발 화면(/web)은 브라우저라 헤더를 못 붙인다 → 토큰을 켠 배포에서는 화면이 API를 못 부른다(의도: 밖에서 못 쓰게).
#       LAN_PASSWORD(같은 와이파이 공유)와 같이 켜지 않는다.
ENGINE_TOKEN = os.environ.get("ENGINE_TOKEN") or None
# GET만: k8s probe(startup·readiness·liveness)는 httpGet = GET. 처음엔 HEAD도 넣었는데 /api/rubric은 GET 라우트만 있어
# HEAD는 토큰과 상관없이 405 → 예외에 둘 이유가 없어 뺌(#113 리뷰, 구현기록 120)
TOKEN_FREE = {("GET", "/api/rubric")}


def _needs_token(request: Request) -> bool:
    path = request.url.path
    if not (path.startswith("/api/") or path.startswith("/docs-files/")):
        return False
    return (request.method, path) not in TOKEN_FREE


@app.middleware("http")
async def protect(request: Request, call_next):
    if ENGINE_TOKEN and _needs_token(request):
        given = request.headers.get("x-engine-token", "")
        if not hmac.compare_digest(given.encode(), ENGINE_TOKEN.encode()):
            return JSONResponse({"detail": "엔진 토큰 필요"}, 401)
    host = request.headers.get("host", "").split(":")[0]
    if LAN_HOSTS and host not in LAN_HOSTS:
        return JSONResponse({"detail": "허용되지 않은 주소"}, 403)
    # 다른 사이트가 이 서버로 요청을 보내지 못하게, 바꾸는 요청은 같은 출처만 받는다
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and origin.split("//")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "허용되지 않은 출처"}, 403)
    if _cookie and request.url.path != "/lan-login" and not hmac.compare_digest(request.cookies.get("cue_lan", ""), _cookie):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "접속 암호 필요"}, 401)
        return HTMLResponse(LOGIN.format(msg=""), 401)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/web/"):
        # 화면 파일은 매번 바뀌었는지 확인한다 (고친 뒤에도 예전 스크립트가 캐시에서 돌던 일이 있었음, 구현기록 17)
        response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.post("/lan-login")
async def lan_login(request: Request):
    form = await request.form()
    if not LAN_PASSWORD or not hmac.compare_digest(str(form.get("password", "")), LAN_PASSWORD):
        return HTMLResponse(LOGIN.format(msg="<p style=color:#c00>암호가 맞지 않습니다</p>"), 401)
    r = RedirectResponse("/", 303)
    r.set_cookie("cue_lan", _cookie, httponly=True, secure=True, samesite="strict")
    return r


@app.get("/")
def home():
    return RedirectResponse("/web/index.html")


@app.get("/api/rubric")
def rubric():
    return json.loads(RUBRIC_PATH.read_text())


@app.post("/api/analyze", tags=["분석"], summary="영상 분석 접수", responses={200: {"model": D.AnalyzeAccepted}}, openapi_extra=D.ANALYZE_FORM,
          description="영상과 브라우저 감지 결과(timeline)를 받아 작업 줄에 넣고 세션 id를 돌려준다. 분석은 접수 순서대로 하나씩")
async def analyze_upload(request: Request):
    # timeline(10Hz 감지 결과)은 파일이 아닌 글자 칸이라 Starlette 기본 한도 1MB에 걸린다.
    # 4분 넘는 영상이면 넘으므로 한도를 올린다 (구현기록 26)
    form = await request.form(max_part_size=64 * 1024 * 1024)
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
    timeline = json.loads(str(form.get("timeline") or "{}"))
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


EXAMPLE_TITLE = "한빛시 AI 민원 안내 제안 (예시)"


def example_project():
    """예시 발표 건 (web/samples/hanbit_*.txt). 이미 있으면 그것을 쓴다."""
    for p in PROJECTS.glob("*.json"):
        pr = json.loads(p.read_text())
        if pr.get("title") == EXAMPLE_TITLE:
            return pr
    rd = lambda f: (ROOT / "web" / "samples" / f).read_text()
    pr = {"id": uuid.uuid4().hex[:8], "created": clock.now(), "messages": []}
    _apply_project(pr, {
        "title": EXAMPLE_TITLE, "bid_type": "조달청", "domain": "공공", "time_limit_min": 3.5,
        "rfp_text": rd("hanbit_rfp.txt"), "company_text": rd("hanbit_company.txt"),
        "competitor_text": rd("hanbit_competitor.txt"), "proposal_text": rd("hanbit_proposal.txt"),
        "terms": "한빛시 AI 민원 안내 서비스",
        "messages": [{"text": t, "source": "예시"} for t in (
            "여섯 달 안에 반복 민원 문의를 24시간 바로 답하는 서비스로 바꾼다",
            "모든 답에 조례·안내문 근거를 붙이고, 근거가 없으면 상담사에게 연결한다",
            "개인정보는 한빛시 전산실 밖으로 보내지 않는다",
            "시범 운영 부서 한 곳과 상담사 두 명의 매주 두 시간 검토를 요청한다")]})
    save_project(pr)
    return pr


@app.post("/api/projects/example")
def make_example_project():
    return example_project()


@app.post("/api/samples")
def analyze_samples(kind: str = ""):
    """예시 데이터(tools/make_sample.py로 만든 1·2회차)를 분석 작업으로 넣는다.
    kind=hanbit: 한빛시 예시 발표 건과 함께 (메시지 전달·숫자 점검·다시 하기·시간·목표·회차 비교를 시연)."""
    ids = []
    names = ("sample_hanbit_first", "sample_hanbit_second") if kind == "hanbit" else ("sample_first", "sample_second")
    pr = example_project() if kind == "hanbit" else None
    for name in names:
        d = ROOT / "samples" / name
        if not (d / "audio.wav").exists():
            raise HTTPException(404, f"{d} 없음: tools/make_sample.py --variant {name[7:]}를 먼저 실행")
    for i, name in enumerate(names):
        if i:
            time.sleep(1.1)  # 접수 시각(회차 순서)이 겹치지 않게
        d = ROOT / "samples" / name
        tl = json.loads((d / "timeline.json").read_text())
        tl.update(sample=True, vision="합성 모션(예시 데이터)")
        if pr:
            tl.update(project_id=pr["id"], exclude_restarts=True,
                      slides=[{"n": k + 2, "t": t} for k, t in enumerate((20, 60, 100, 140, 175))])
        ids.append(_queue(d / "audio.wav", None, tl, pr["title"] if pr else "[예시] 회의록 자동화 제안"))
    return {"ids": ids}


@app.get("/api/jobs/{sid}", tags=["분석"], summary="분석 진행 상태", responses={200: {"model": D.Job}},
         description="done이 되면 GET /api/reports/{id}로 받는다. 실패하면 error와 이유. "
                     "stage는 화면용 단계 코드: running이면 QUEUED / TRANSCRIBING / MEASURING / REPORTING, done·error면 null")
def job(sid: str):
    if sid in jobs:
        return jobs[sid]
    if (DATA / sid / "report.json").exists():
        return {"status": "done", "step": "완료", "stage": None}  # 서버를 다시 켜 메모리에 작업이 없을 때(파일로 판단)
    if (DATA / sid / "error.json").exists():
        return {"status": "error", "step": json.loads((DATA / sid / "error.json").read_text())["error"]["message"], "stage": None}
    raise HTTPException(404)


@app.get("/api/reports", tags=["리포트"], summary="리포트 목록(요약)", responses={200: {"model": list[D.ReportRow]}},
         description="세션마다 한 줄. 모든 행에 status: DONE(성공) / RUNNING(분석 중, id·step·stage만) / FAILED(실패, error). 성공 행에는 attemptId도")
def reports():
    out = []
    for d in sorted(DATA.iterdir()):
        p = d / "report.json"
        if p.exists():
            r = json.loads(p.read_text())
            m = r.get("messages") or {}
            gr = r.get("goal_results") or []
            # status는 모든 행에 넣는다(예전엔 성공 행에 없었음 — "없으면 성공"이 헷갈린다는 팀 요청, 구현기록 48)
            out.append({"id": r["id"], "status": r.get("status") or "DONE", "attemptId": r.get("attemptId"),
                        "title": r["title"], "created": kst(r["created"]),
                        "duration": r["duration"], "total": r["total"], "sample": r.get("sample", False),
                        # 100점 칸(형식 1.4, 구현기록 100). 1.3 이전 리포트는 칸이 없어 총점으로 바로 계산
                        "total_100": r.get("total_100", scoring.total_100(r["total"])),
                        "project_id": r.get("project_id"), "split": _meta(d).get("split"),
                        "messages": [m["delivered"], m["total"]] if m else None,
                        "goals": [sum(g["status"] == "달성" for g in gr), len(gr)] if gr else None,
                        "media_deleted": bool(r.get("media_deleted")),
                        "items": {k: v["score"] for k, v in r["items"].items()}})
        elif d.name in jobs and jobs[d.name]["status"] == "running":
            out.append({"id": d.name, "status": "RUNNING", "running": True, "step": jobs[d.name]["step"],
                        "stage": jobs[d.name].get("stage")})
        elif (d / "error.json").exists():
            f = json.loads((d / "error.json").read_text())
            out.append({k: f.get(k) for k in ("id", "title", "created", "project_id", "status", "error")} | {"created": kst(f.get("created"))})
    return out


@app.get("/api/reports/{sid}", tags=["리포트"], summary="리포트 전체(report.json)",
         responses={200: {"model": D.Report | D.FailedReport, "description": "성공이면 report.json 전체(Report), 실패한 분석이면 FailedReport"},
                    404: {"description": "없는 세션"}})
def report(sid: str):
    p = DATA / sid / "report.json"
    if not p.exists():
        e = DATA / sid / "error.json"
        if e.exists():  # 실패한 분석: status "FAILED"와 error만 든 리포트
            return _times(json.loads(e.read_text()))
        raise HTTPException(404)
    r = json.loads(p.read_text())
    if "total_100" not in r and "total" in r:  # 형식 1.3 이전 리포트: 저장된 점수로 100점 칸만 채움(total_basis는 기준표가 필요해 안 채움, 구현기록 100)
        r["total_100"] = scoring.total_100(r["total"])
        scoring.add_score_100(r.get("items") or {})
    return _times(r)


def _times(r):
    """돌려주는 리포트의 시각 칸(created, media_deleted.at)을 한국 시간 + "+09:00"으로"""
    r["created"] = kst(r.get("created"))
    if isinstance(r.get("media_deleted"), dict):
        r["media_deleted"]["at"] = kst(r["media_deleted"].get("at"))
    return r


# 녹화 중 실시간 받아 적기 세션 (2단계 A, 결정기록 23): live_id → {"words", "covered", "t"}. 메모리에만 두고,
# 분석 접수(_queue) 때 세션 폴더의 live_words.json으로 옮긴다. 2시간 넘게 안 쓰인 세션은 지운다
live_sessions: dict[str, dict] = {}


@app.post("/api/live/sessions", tags=["분석"], summary="실시간 받아 적기 세션 열기",
          description="녹화를 시작할 때 부른다. 돌려준 live_id를 /api/live/transcribe에 붙이면 받아 적은 단어가 쌓이고, "
                      "분석을 올릴 때 timeline.live_caption.live_id로 넘기면 최종 분석이 그 단어를 다시 쓴다")
def live_session():
    now = time.time()
    for k in [k for k, v in live_sessions.items() if now - v["t"] > 7200]:
        live_sessions.pop(k, None)
    lid = uuid.uuid4().hex[:12]
    live_sessions[lid] = {"words": [], "covered": [], "t": now}
    return {"live_id": lid}


@app.post("/api/live/transcribe")
async def live_transcribe(request: Request, offset: float = 0.0, live_id: str = ""):
    """리허설 중 실시간 자막: 브라우저가 자른 16kHz 모노 PCM16 구간(0.2~34초)을 받아 단어 시각을 돌려준다.
    음성은 파일로 저장하지 않는다. live_id가 있으면 단어와 받아 적은 구간을 세션에 쌓는다. (방식 출처: Cue의 /api/live/transcriptions)"""
    body = await request.body()
    if len(body) < 6400 or len(body) > 34 * 32000 or len(body) % 2 or not 0 <= offset <= 3600:
        raise HTTPException(400, "0.2~34초 PCM16 음성만 받음")  # 조각 30초 + 앞 조각과 겹친 2.5초 (구현기록 56)
    audio = np.frombuffer(body, dtype="<i2").astype(np.float32) / 32768.0
    t0 = time.time()
    from starlette.concurrency import run_in_threadpool
    words = await run_in_threadpool(A.transcribe, audio, A.STT_MODEL, offset)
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
    return json.loads(p.read_text())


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
        report = json.loads(p.read_text())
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
    except llm.InputTooLong as e:
        raise HTTPException(413, f"리포트와 질문이 AI 입력 한도를 넘었습니다. 질문을 줄여 주세요 ({e})"[:300])
    except Exception as e:  # 연결 실패·시간 초과·응답 형식 오류: 사용자는 다시 물으면 됨. 원인은 로그에
        traceback.print_exc()
        raise HTTPException(503, f"AI 코치가 지금 답하지 못했습니다. 잠시 뒤 다시 물어봐 주세요 ({type(e).__name__})")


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
            r = json.loads(p.read_text())
            if not isinstance(r, dict) or r.get("project_id") != pid:
                continue
            at = datetime.fromisoformat(kst(r["created"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError, RecursionError) as exc:
            logging.warning("발표 건 회차 리포트 건너뜀: %s (%s)", d.name, type(exc).__name__)
            continue
        if cutoff is None or at < cutoff or (sid is not None and r.get("id") == sid):
            rows.append((at, r))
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
            report = json.loads(p.read_text()) if p and p.exists() else None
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


@app.get("/api/reports/{sid}/srt")
def report_srt(sid: str):
    r = _report(sid)
    return PlainTextResponse(A.to_srt(r["transcript"]), headers={
        "Content-Disposition": f'attachment; filename="{sid}.srt"'})


@app.post("/api/reports/{sid}/srt")
def upload_srt(sid: str, body: dict = Body(...)):
    """사람이 고친 SRT 자막으로 다시 분석한다 (전사만 바꾸고 나머지는 처음부터)."""
    r = _report(sid)
    try:
        words = A.srt_to_words(body.get("srt", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    d = DATA / sid
    name = archive.archived(d)
    source = d / name if name else next(d.glob("media.*"), None)
    if source is None:
        raise HTTPException(404, "원본 영상 없음")
    (d / "srt_words.json").write_text(json.dumps(words, ensure_ascii=False))
    _start(sid, source, json.loads((d / "timeline.json").read_text()), r["title"], r["created"])
    return {"ok": True}


@app.get("/api/reports/{sid}/script")
def get_script(sid: str):
    _report(sid)
    tl = json.loads((DATA / sid / "timeline.json").read_text())
    return {"script": tl.get("script", ""), "context": tl.get("context", [])}


@app.post("/api/reports/{sid}/script", tags=["리포트"], summary="스크립트·발표 상황 바꿔 다시 채점(받아 적기 재사용)")
def update_script(sid: str, body: dict = Body(...)):
    """대본·상황을 바꿔 태그 판정과 점수를 다시 계산한다 (전사·코칭 생략, 새 구성 체크만 LLM)."""
    with lock:
        r = _report(sid)
        d = DATA / sid
        tl = json.loads((d / "timeline.json").read_text())
        if "script" in body:
            tl["script"] = str(body["script"])[:20000]
        if "context" in body:
            tl["context"] = [c for c in CONTEXTS if c in (body["context"] or [])]
        if "exclude_restarts" in body:
            tl["exclude_restarts"] = bool(body["exclude_restarts"])
        (d / "timeline.json").write_text(json.dumps(tl))
        r = rescore(r, tl, project=load_project(r.get("project_id")))
        (d / "report.json").write_text(json.dumps(r, ensure_ascii=False))
    return {"ok": True}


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
    d = _sid_dir(sid)
    if jobs.get(sid, {}).get("status") == "running":
        raise HTTPException(409, "분석 중에는 지울 수 없음")
    if archive.archived(d):
        _delete_media(d, "회차 삭제")
    shutil.rmtree(d)
    jobs.pop(sid, None)
    return {"ok": True}


@app.get("/api/reports/{sid}/ratings")
def report_ratings(sid: str):
    """리포트 화면용: 이 리허설의 전문가(팀원) 채점. 채점 화면(rate.html)은 이 API를 쓰지 않는다."""
    d = _sid_dir(sid) / "ratings"
    return [json.loads(f.read_text()) for f in sorted(d.glob("*.json"))] if d.exists() else []


@app.post("/api/sessions/{sid}/split")
def set_split(sid: str, body: dict = Body(...)):
    """검증 화면: 리허설을 기준표 보정용 / 검증용으로 나눈다."""
    d = _sid_dir(sid)
    m = _meta(d)
    split = body.get("split")
    m["split"] = split if split in ("보정", "검증") else None
    (d / "meta.json").write_text(json.dumps(m, ensure_ascii=False))
    return {"ok": True}


@app.get("/api/compare")
def compare(a: str, b: str):
    return C.align(_times(_report(a)), _times(_report(b)))


@app.get("/api/rubrics")
def rubrics():
    return sorted(p.name for p in ROOT.glob("rubric*.json"))


@app.get("/api/verify")
def verify(rubric: str = ""):
    """검증 결과 화면(기능 5): tools/agreement.py와 같은 계산을 JSON으로."""
    from tools import agreement
    new = None
    if rubric:
        if rubric not in rubrics():
            raise HTTPException(400, "모르는 기준표 파일")
        new = json.loads((ROOT / rubric).read_text())
    sessions, ratings = agreement.load(DATA, None)
    splits = {d.name: _meta(d).get("split") for d in DATA.iterdir()}
    return agreement.compute(sessions, ratings, new, splits)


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
    return pr


def _apply_project(pr, body):
    for k in PROJECT_FIELDS:
        if k not in body:
            continue
        v = body[k]
        if k == "messages":
            v = [{"id": f"M{i + 1}", "text": str(m.get("text", ""))[:300], "source": m.get("source", "직접 입력"),
                  "why": m.get("why", "")} for i, m in enumerate(v or []) if str(m.get("text", "")).strip()][:10]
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


@app.get("/api/projects/{pid}", tags=["발표 건"], summary="발표 건 조회", responses={200: {"model": D.Project}})
def get_project(pid: str):
    pr = load_project(pid)
    if not pr:
        raise HTTPException(404)
    return pr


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
    pr = get_project(pid)
    _apply_project(pr, body)
    save_project(pr)
    return pr


@app.post("/api/projects/{pid}/slides", tags=["발표 건"], summary="발표 자료(pptx·pdf) 올리기 → 슬라이드 글자·제목, pptx 노트로 스크립트",
          responses={200: {"model": D.SlidesUploaded}, 400: {"description": "사용자 파일 문제(다시 보내도 같음): pptx·pdf가 아님, 파일이 망가져 못 읽음, 깨진 글꼴 PDF"}})
def upload_slides(pid: str, file: UploadFile = File(...), replace_script: bool = False):
    """발표 자료(pptx 또는 pdf)를 올리면 슬라이드별 글자와 제목을 채운다 (결정기록 13).

    pptx에 발표자 노트가 있으면 "[슬라이드 N]" 모양 대본으로 만들어 스크립트 칸에 넣는다. 스크립트를 이미 적었으면
    그대로 두고 script_kept를 돌려준다(?replace_script=true면 노트로 바꿈). ?replace_script=true인데 노트가 없으면
    (pdf, 노트 없는 pptx) 예전 스크립트를 비우고 script_cleared=true. 숨긴 슬라이드는 빼고 번호를 다시 매긴다.
    출력: {slides, titles, hidden(뺀 숨긴 슬라이드 수), notes_slides(노트가 있는 슬라이드 수), script_from_notes, script_kept, script_cleared}
    400 이유(모두 사용자 파일 문제 — 같은 파일을 다시 보내도 같은 400, 발표 건은 바뀌지 않음): pptx·pdf가 아님,
    파일이 망가져 못 읽음(zip이 아닌 pptx, 잘린 pdf 등), PDF 글자가 엉뚱한 한글 몇 개로 몰림(깨진 글꼴 PDF, 구현기록 106).
    이 API가 채우는 칸은 slides_text·slide_titles·(pptx 노트가 있으면) script_text 셋뿐이다. 메시지(messages)는
    /messages/auto를 불렀을 때만, 발표 전략은 RFP·회사 글에서 만들어 슬라이드와 무관하다 (구현기록 107)
    """
    pr = get_project(pid)
    suffix = Path(file.filename or "slides.pptx").suffix.lower()
    if suffix not in (".pptx", ".pdf"):
        raise HTTPException(400, "pptx 또는 pdf만 받음")
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp.flush()
        # 망가진 파일은 예전엔 500 → 백엔드가 "엔진 연결 실패"로 보고 분석 때마다 다시 보냄. 사용자 파일 문제이니 400 (PR #100 리뷰, 구현기록 107)
        # zip이 아닌 pptx(BadZipFile), 슬라이드 XML이 빠진 pptx(KeyError), 잘린·암호 pdf(pypdf 오류) 등 읽기 중 나는 오류를 모두 400으로
        try:
            slides = M.load_slides(tmp.name)
            hidden = sum(x["hidden"] for x in M.pptx_slides(tmp.name)) if suffix == ".pptx" else 0
        except Exception as e:
            raise HTTPException(400, f"발표 자료 파일을 읽지 못함 (망가진 {suffix[1:]} 파일): {type(e).__name__} {e}"[:300])
    # 발표 자료 PDF도 깨진 글꼴이면 슬라이드 글자가 엉뚱한 한글 → 슬라이드 시점·메시지 추출이 틀린다. 저장하기 전에 막는다 (구현기록 106)
    bad = M.hangul_garbled("\n".join(x["text"] for x in slides)) if suffix == ".pdf" else None
    if bad:
        raise HTTPException(400, f"PDF 글자가 엉뚱한 한글로 깨져서 나옴 (가장 많은 글자 3개가 {bad:.0%}). 글꼴 정보가 깨진 PDF입니다. pptx로 올리거나 원본에서 PDF를 다시 만들어 주세요")
    pr["slides_text"] = "\n\n".join(f"[슬라이드 {x['n']}]\n{x['text']}" for x in slides)
    pr["slide_titles"] = "\n".join(M.slide_titles(slides))
    # 발표자 노트를 대본으로 (팀 요청 5절 3번, 구현기록 38). 이미 적은 스크립트는 덮어쓰지 않는다 — replace_script=1이면 덮어씀
    notes = M.notes_script(slides)
    had_script = bool((pr.get("script_text") or "").strip())
    kept = bool(notes) and had_script and not replace_script
    # replace_script=1 = "스크립트는 이 파일 노트를 따른다" (구현기록 96, PR #93). 팀 앱은 스크립트를 노트에서만 받아서,
    # 노트 없는 새 버전(pdf, 노트 없는 pptx)을 올리면 예전 버전 노트가 남아 슬라이드와 어긋났다 → 이때는 비운다
    cleared = replace_script and not notes and had_script
    if notes and not kept:
        pr["script_text"] = notes
    elif cleared:
        pr["script_text"] = ""
    save_project(pr)
    return {"slides": len(slides), "titles": pr["slide_titles"].splitlines(), "hidden": hidden,
            "notes_slides": sum(1 for x in slides if x.get("notes")),
            "script_from_notes": bool(notes) and not kept, "script_kept": kept, "script_cleared": cleared}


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
    slides = M.parse_slides_text(pr.get("slides_text", ""))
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
    r["quality"] = msgquality.for_messages(r["messages"], pr.get("slides_text", ""), pr.get("script_text", ""))
    r["saved"] = save
    if save:
        pr["messages"] = [{"id": f"M{i + 1}", **m} for i, m in enumerate(r["messages"])]
        save_project(pr)
    return r


@app.delete("/api/projects/{pid}", tags=["발표 건"], summary="발표 건 지우기")
def delete_project(pid: str):
    get_project(pid)
    (PROJECTS / f"{pid}.json").unlink()
    return {"ok": True}


@app.post("/api/projects/{pid}/strategy")
def make_strategy(pid: str):
    """발표 전략을 만든다 (LLM, 수십 초~몇 분). 상태는 GET /api/projects/{pid}의 strategy_status."""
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
            cur = load_project(pid)
            cur.update(strategy=st, strategy_status="done", strategy_error="")
        except Exception as e:
            traceback.print_exc()
            cur = load_project(pid)
            cur.update(strategy_status="error", strategy_error=f"{e}" + (f" ({'; '.join(warn)})" if warn else ""))
        save_project(cur)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


def pdf_text(reader):
    """PDF 글자 뽑기. 띄어쓰기를 제어 문자(\\x01)로 넣은 PDF는 pypdf가 그 문자를 버려 띄어쓰기가 사라진다
    (Chrome으로 만든 PDF에서 확인, 구현기록 19). 띄어쓰기가 너무 적으면 글자 조각을 직접 모아 제어 문자를 띄어쓰기로 바꾼다."""
    out = []
    for page in reader.pages:
        t = page.extract_text() or ""
        body = re.sub(r"\s", "", t)
        if body and t.count(" ") / len(body) < 0.05 and re.search(r"[가-힣]", t):
            parts, last_y = [], None

            def visit(text, cm, tm, fd, fs):
                nonlocal last_y
                y = round(tm[4] * cm[1] + tm[5] * cm[3] + cm[5], 1)
                if last_y is not None and abs(y - last_y) > 1:
                    parts.append("\n")
                last_y = y
                parts.append(re.sub(r"[\x00-\x08\x0b-\x1f]", " ", text))
            page.extract_text(visitor_text=visit)
            t = re.sub(r"[ \t]+", " ", "".join(parts))
            t = re.sub(r" *\n *", "\n", t)
        out.append(re.sub(r"\n{3,}", "\n\n", t).strip())
    return "\n\n".join(out).strip()


@app.post("/api/extract")
async def extract_text(file: UploadFile = File(...)):
    """RFP·제안서 파일(PDF, DOCX, HWP, HWPX, TXT, MD)에서 글자를 뽑는다. 파일은 저장하지 않는다. 스캔 PDF(이미지)는 글자가 없어 안 된다.

    출력: {text, pages(PDF 쪽 수, 그 밖은 null), chars}. 못 읽으면 400과 이유 문장.
    PDF 400 이유: 글자가 거의 없음(스캔), 정상 글자 70% 미만, 엉뚱한 한글 몇 개로 몰림(깨진 글꼴 PDF, 구현기록 106)
    DOCX는 구현기록 95(백엔드에 글 뽑기가 없어 엔진 한 곳에서 읽기, 백엔드 요청 11/25).
    HWP·HWPX(구현기록 189, 12/1): 공공 RFP는 대부분 한글 파일이라 엔진에서 읽는다(analysis/hwp.py). docx와 같은 모양(문단 한 줄,
      표는 행마다 " | "). 400 이유: 암호·배포용 문서, 깨진 파일, hwp 3.0 이하. 예전엔 hwp·hwpx를 400으로 막아 PDF·docx로 다시 저장하게 했다.
    DOC(예전 워드)는 여전히 400 — 예전엔 확장자가 pdf가 아니면 모두 글자로 풀어서 깨진 글자가 그대로 rfp_text에 들어갈 수 있었다.
    """
    data = await file.read()
    name = (file.filename or "").lower()
    if len(data) > 80 * 1024 * 1024:
        raise HTTPException(400, "80MB 넘는 파일은 받지 않음")
    if name.endswith(".doc"):
        raise HTTPException(400, "예전 워드(doc) 파일은 읽지 못함. PDF나 docx로 저장해서 올려 주세요")
    if name.endswith((".hwp", ".hwpx")):
        # 한글 파일(구현기록 189). 확장자와 속이 달라도(hwpx를 .hwp로 저장 등) 앞 바이트로 형식을 고른다 — zip이면 hwpx
        from analysis import hwp as H
        try:
            text = H.hwpx_text(data) if data[:2] == b"PK" else H.hwp_text(data)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if len(text) < 20:
            raise HTTPException(400, "한글 파일에서 글자를 거의 찾지 못함 (본문이 그림이거나 비어 있음)")
        return {"text": text, "pages": None, "chars": len(text)}
    if name.endswith(".docx"):
        try:
            text = M.docx_text(data)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if len(text) < 20:
            raise HTTPException(400, "docx에서 글자를 거의 찾지 못함 (본문이 그림이거나 비어 있음)")
        return {"text": text, "pages": None, "chars": len(text)}
    if name.endswith(".pdf"):
        import io
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(data))
            text, pages = pdf_text(reader), len(reader.pages)
        except Exception as e:
            raise HTTPException(400, f"PDF를 읽지 못함: {e}")
        if len(text) < 20 * max(1, pages):
            raise HTTPException(400, f"{pages}쪽 PDF에서 글자를 거의 찾지 못함 (스캔한 이미지 PDF일 수 있음)")
        ok = len(re.findall(r"[가-힣A-Za-z0-9.,%()\-:/·]", text)) / max(1, len(re.sub(r"\s", "", text)))
        if ok < 0.7:
            raise HTTPException(400, f"PDF 글자가 깨져서 나옴 (정상 글자 {ok:.0%}). 글꼴 정보가 없는 PDF입니다. 원본(한글·워드)에서 PDF를 다시 만들거나 글을 복사해 붙여 넣으세요")
        # 정상 글자처럼 보여도 엉뚱한 한글 몇 개로 몰린 글(예: "한한한 연연연")은 깨진 글꼴 PDF (구현기록 106)
        bad = M.hangul_garbled(text)
        if bad:
            raise HTTPException(400, f"PDF 글자가 엉뚱한 한글로 깨져서 나옴 (가장 많은 글자 3개가 {bad:.0%}). 글꼴 정보가 깨진 PDF입니다. 원본(한글·워드)에서 PDF를 다시 만들거나 docx로 올려 주세요")
        return {"text": text, "pages": pages, "chars": len(text)}
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("cp949", errors="replace")  # 한글 윈도우 텍스트 파일
    return {"text": text, "pages": None, "chars": len(text)}


@app.get("/api/personas")
def personas():
    return qa.load_personas()


@app.get("/api/llm")
def llm_info():
    return {"provider": llm.PROVIDER, "model": llm.LLM_MODEL, "ctx": llm.CTX_TOKENS, "votes": llm.VOTES,
            "retention_days": RETENTION_DAYS}


# ── 질의응답 연습 ────────────────────────────────────────────
qa_save_lock = threading.Lock()


def _qa_path(qid):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}", qid):
        raise HTTPException(404)
    p = QA / qid / "session.json"
    if not p.exists():
        raise HTTPException(404)
    return p


def _latest_report(pid):
    best = None
    for d in DATA.iterdir():
        p = d / "report.json"
        if p.exists():
            r = json.loads(p.read_text())
            if r.get("project_id") == pid and (best is None or kst(r["created"]) > kst(best["created"])):
                best = r
    return best


@app.get("/api/qa")
def qa_list(project_id: str = ""):
    out = []
    for p in sorted(QA.glob("*/session.json")):
        s = json.loads(p.read_text())
        if project_id and s.get("project_id") != project_id:
            continue
        out.append({"id": s["id"], "project_id": s.get("project_id"), "title": s.get("title"), "created": kst(s["created"]),
                    "done": s.get("done", False), "turns": len(s.get("turns", [])),
                    "overall": (s.get("summary") or {}).get("overall")})
    return out


@app.post("/api/qa")
def qa_start(body: dict = Body(...)):
    """질문 목록을 만들고 연습을 시작한다 (LLM, 수십 초)."""
    pr = get_project(body.get("project_id", ""))
    n = max(3, min(10, int(body.get("n", 6))))
    last = _latest_report(pr["id"])
    warn = []
    with lock:
        made = qa.make_questions(pr, last, n, warn)
    if not made["questions"]:
        raise HTTPException(500, "질문을 만들지 못함: " + "; ".join(warn))
    qid = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    (QA / qid).mkdir()
    s = {"id": qid, "project_id": pr["id"], "title": pr["title"], "created": clock.now(),
         "from_report": (last or {}).get("id"), **made, "turns": [], "done": False}
    (QA / qid / "session.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    return s


@app.get("/api/qa/{qid}")
def qa_get(qid: str):
    s = json.loads(_qa_path(qid).read_text())
    s["created"] = kst(s.get("created"))
    return s


@app.post("/api/qa/{qid}/answer")
async def qa_answer(qid: str, request: Request, qi: int, depth: int = 0, q: str = ""):
    """대답 녹음(브라우저가 질문 읽기를 마친 순간부터 녹음)을 받아 받아쓰고 평가한다. 꼬리 질문이 있으면 함께 돌려준다."""
    p = _qa_path(qid)
    s = json.loads(p.read_text())
    question = next((x for x in s["questions"] if x["i"] == qi), None)
    if question is None or not 0 <= depth <= qa.MAX_DEPTH:
        raise HTTPException(400, "질문 번호가 잘못됨")
    asked = q.strip()[:500] or question["q"]
    body = await request.body()
    if len(body) < 2000 or len(body) > 60 * 1024 * 1024:
        raise HTTPException(400, "녹음이 너무 짧거나 김")
    n = len(s["turns"])
    media = QA / qid / f"answer_{n:02d}.webm"
    from starlette.concurrency import run_in_threadpool

    if archive.TOKEN:
        media = p.parent / f"answer_{uuid.uuid4().hex}.webm"

    def work():
        if archive.TOKEN:
            MEDIA_TMP.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=MEDIA_TMP, suffix=".webm") as tmp:
                tmp.write(body)
                tmp.flush()
                wav = A.load_audio(Path(tmp.name))
        else:
            media.write_bytes(body)
            wav = A.load_audio(media)
        words = A.transcribe(wav)
        history = [{"q": t["q"], "answer": t["eval"]["answer"]} for t in s["turns"] if t["qi"] == qi]
        warn = []
        with lock:
            ev = qa.evaluate({**question, "q": asked}, words, get_project(s["project_id"]), depth, history, warn, audio=wav)
        return words, ev, warn, len(wav) / A.SR
    words, ev, warn, dur = await run_in_threadpool(work)
    turn = {"n": n, "qi": qi, "depth": depth, "q": asked, "persona": question["persona_name"],
            "media": media.name, "duration": round(dur, 1), "words": words, "eval": ev, "warnings": warn}
    if archive.TOKEN:
        import io
        await run_in_threadpool(archive.save, p.parent, media.name, io.BytesIO(body))
    def save_turn():
        with qa_save_lock:
            s = json.loads(p.read_text())
            turn["n"] = len(s["turns"])
            s["turns"].append(turn)
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1))
            tmp.replace(p)

    try:
        await run_in_threadpool(save_turn)
    except Exception:
        if archive.TOKEN:
            await run_in_threadpool(archive.request, "DELETE", p.parent, media.name)
        raise
    return turn


@app.post("/api/qa/{qid}/finish")
def qa_finish(qid: str):
    p = _qa_path(qid)
    s = json.loads(p.read_text())
    s["summary"] = qa.summarize(s)
    s["done"] = True
    p.write_text(json.dumps(s, ensure_ascii=False, indent=1))
    return s


@app.get("/api/qa/{qid}/media/{name}")
async def qa_media(qid: str, name: str, request: Request):
    p = _qa_path(qid)
    if re.fullmatch(r"answer_[0-9a-f]{32}\.webm", name):
        if not any(t.get("media") == name for t in json.loads(p.read_text())["turns"]):
            raise HTTPException(404)
        return await archive.playback(p.parent, name, request.headers.get("range"))
    if not re.fullmatch(r"answer_\d{2}\.webm", name):
        raise HTTPException(404)
    f = _qa_path(qid).parent / name
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f)


@app.get("/api/qa/{qid}/written")
def qa_written(qid: str):
    """연습한 질문·답을 "4-8-1 질의 응답(서면 등)" 답변서 초안(마크다운 파일)으로 내려준다 (결정기록 15)."""
    from urllib.parse import quote
    s = json.loads(_qa_path(qid).read_text())
    name = quote(f"서면답변서_{qid}.md")
    return PlainTextResponse(qa.written_answers(s), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


@app.delete("/api/qa/{qid}")
def qa_delete(qid: str):
    with qa_save_lock:
        p = _qa_path(qid)
        for turn in json.loads(p.read_text())["turns"]:
            name = turn.get("media", "")
            if re.fullmatch(r"answer_[0-9a-f]{32}\.webm", name):
                archive.request("DELETE", p.parent, name)
        shutil.rmtree(p.parent)
    return {"ok": True}


# ── 전문가(팀원) 독립 채점 ──────────────────────────────────────────
# 이 API들은 AI 점수를 절대 돌려주지 않는다. 채점 화면은 report.json을 읽지 않는다.
def item_ids():
    return tuple(json.loads(RUBRIC_PATH.read_text())["items"])


def _rater_file(sid: str, rater: str) -> Path:
    name = re.sub(r"[^0-9A-Za-z가-힣_-]", "", rater)[:30]
    if not name or not (DATA / sid).is_dir():
        raise HTTPException(400, "채점자 이름 또는 세션이 잘못됨")
    return DATA / sid / "ratings" / f"{name}.json"


@app.get("/api/sessions")
def sessions(rater: str = ""):
    """채점할 세션 목록: 제목·길이·누가 채점했는지만 (점수 없음)."""
    out = []
    for d in sorted(DATA.iterdir()):
        p = d / "report.json"
        if not p.exists():
            continue
        r = json.loads(p.read_text())
        raters = sorted(f.stem for f in (d / "ratings").glob("*.json")) if (d / "ratings").exists() else []
        out.append({"id": d.name, "title": r["title"], "created": kst(r["created"]), "duration": r["duration"],
                    "sample": r.get("sample", False), "raters": raters,
                    "mine": bool(rater) and _rater_file(d.name, rater).exists()})
    return out


@app.get("/api/ratings/{sid}/{rater}")
def my_rating(sid: str, rater: str):
    f = _rater_file(sid, rater)
    if not f.exists():
        raise HTTPException(404)
    return json.loads(f.read_text())


@app.post("/api/ratings/{sid}")
def submit_rating(sid: str, body: dict = Body(...)):
    f = _rater_file(sid, body.get("rater", ""))
    if f.exists():
        raise HTTPException(409, "이미 제출함 (제출하면 잠김)")
    scores = body.get("scores", {})
    ids = item_ids()
    if set(scores) != set(ids) or not all(isinstance(v, int) and 1 <= v <= 5 for v in scores.values()):
        raise HTTPException(400, f"{len(ids)}개 항목 모두 1~5 정수로")
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({
        "rater": body["rater"], "scores": scores, "reasons": body.get("reasons", {}),
        "notes": body.get("notes", []), "submitted": clock.now(),
        "rubric_version": json.loads(RUBRIC_PATH.read_text())["version"],
    }, ensure_ascii=False, indent=1))
    return {"ok": True}


if (ROOT / "docs").is_dir():  # 모델 비교 화면이 읽는 문서(docs/모델비교.md·stt_compare.json). 폴더가 없어도 서버는 뜨게
    app.mount("/docs-files", StaticFiles(directory=ROOT / "docs"), name="docs")
app.mount("/web", StaticFiles(directory=ROOT / "web", html=True), name="web")
