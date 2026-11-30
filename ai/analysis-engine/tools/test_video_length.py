"""영상 길이 상한(MAX_VIDEO_MIN) 시험 — 팀 사용량 제한 2번(11/30).

무엇: 상한을 넘는 영상은 받아 적기 전에 실패(error.json code = VideoTooLong)로 끝나고, 짧은 영상은 길이 확인을 통과하는지.
      브라우저 녹화처럼 컨테이너에 길이 칸이 없는 webm도 소리를 끝까지 읽어 길이를 재는지, 0이면 확인을 끄는지.
입력: ffmpeg로 만든 3초·1초 시험 영상(소리+화면). 상한은 0.03분(1.8초)으로 낮춰 시험한다
실행: .venv/bin/python tools/test_video_length.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def make(path, sec, pipe=False):
    """sec초 시험 영상. pipe=True면 표준 출력으로 써서 webm 길이 칸이 비게 한다(브라우저 MediaRecorder 녹화와 같은 모양)."""
    src = ["-f", "lavfi", "-i", f"sine=frequency=440:duration={sec}", "-f", "lavfi", "-i", f"color=c=gray:s=64x64:d={sec}"]
    if pipe:
        out = subprocess.run(["ffmpeg", "-v", "error", "-y", *src, "-c:v", "libvpx", "-c:a", "libopus", "-f", "webm", "pipe:1"],
                             capture_output=True, check=True).stdout
        path.write_bytes(out)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *src, "-shortest", str(path)], check=True)


orig = server.MAX_VIDEO_MIN, server.DATA
try:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        long_mp4, short_mp4, long_webm = tmp / "long.mp4", tmp / "short.mp4", tmp / "long.webm"
        make(long_mp4, 3)
        make(short_mp4, 1)
        make(long_webm, 3, pipe=True)

        # 길이 재기: mp4는 ffprobe 길이, 길이 칸 없는 webm은 소리를 읽어서
        check("mp4 길이 약 3초", round(server._media_seconds(long_mp4)), 3)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(long_webm)],
                               capture_output=True, text=True).stdout.strip()
        check("시험 webm은 길이 칸이 비어 있음(대신 읽는 길 시험)", probe in ("", "N/A"), True)
        check("길이 칸 없는 webm도 약 3초", round(server._media_seconds(long_webm)), 3)
        check("영상이 아닌 파일은 None", server._media_seconds(tmp / "없음.mp4"), None)

        server.MAX_VIDEO_MIN = 0.03  # 1.8초
        for name, media, want in (("3초 mp4", long_mp4, "VideoTooLong"), ("3초 webm(길이 칸 없음)", long_webm, "VideoTooLong"),
                                  ("1초 mp4", short_mp4, None)):
            try:
                server._check_length(media)
                got = None
            except server.VideoTooLong:
                got = "VideoTooLong"
            check(f"상한 1.8초에 {name}", got, want)
        server.MAX_VIDEO_MIN = 0
        server._check_length(long_mp4)
        check("0이면 확인 안 함", True, True)

        # 분석 작업 전체: 받아 적기 전에 실패 리포트(error.json)로 끝나는지 — analyze가 불리면 시험 실패
        server.MAX_VIDEO_MIN = 0.03
        server.DATA = tmp / "sessions"
        sid = "20261130-000000-test"
        (server.DATA / sid).mkdir(parents=True)
        called = []
        real_analyze = server.analyze
        server.analyze = lambda *a, **k: called.append(1) or {}
        server.jobs[sid] = {"status": "running", "step": "대기 중", "stage": "QUEUED", "created": "2026-11-30T00:00:00+09:00"}
        try:
            server._run(sid, long_mp4, {"attempt_id": 7}, "시험", None)
        finally:
            server.analyze = real_analyze
        err = json.loads((server.DATA / sid / "error.json").read_text())
        check("작업 상태", server.jobs[sid]["status"], "error")
        check("실패 코드", err["error"]["code"], "VideoTooLong")
        check("받아 적기·AI 판정 안 부름", called, [])
        print("  실패 문구:", err["error"]["message"])
finally:
    server.MAX_VIDEO_MIN, server.DATA = orig

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
