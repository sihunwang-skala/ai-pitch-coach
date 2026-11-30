"""영상 길이 상한(MAX_VIDEO_MIN) 시험 — 팀 사용량 제한 2번(11/30).

무엇: 상한을 넘는 영상은 받아 적기 전에 실패(error.json code = VideoTooLong)로 끝나고, 짧은 영상은 길이 확인을 통과하는지.
      브라우저 녹화처럼 컨테이너에 길이 칸이 없는 webm도 소리·화면 트랙 중 늦게 끝나는 쪽으로 길이를 재는지(소리가 먼저
      끝나거나 소리가 없는 영상 포함), 녹화 일시정지로 시각이 크게 빈 영상도 초과로 보는지, 상한을 넘는 순간 멈추는지, 0이면 끄는지.
      길이를 못 재면(깨진 파일·ffprobe 오류 종료·시간 초과) 분석하지 않고 VideoLengthUnknown으로 끝나는지(#118 리뷰).
입력: ffmpeg로 만든 시험 영상(소리+화면, 소리 1초+화면 3초, 화면만, 10초, 0~1초·9~10초만 있는 것), 아무 바이트 파일. 상한은 0.03분(1.8초)으로 낮춘다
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


def make(path, sec, pipe=False, audio_sec=None):
    """sec초 시험 영상(화면 sec초, 소리 audio_sec초 — 기본 sec, 0이면 소리 없음).
    pipe=True면 표준 출력으로 써서 webm 길이 칸이 비게 한다(브라우저 MediaRecorder 녹화와 같은 모양)."""
    a = sec if audio_sec is None else audio_sec
    src = (["-f", "lavfi", "-i", f"sine=frequency=440:duration={a}"] if a else []) + \
          ["-f", "lavfi", "-i", f"color=c=gray:s=64x64:d={sec}"]
    if pipe:
        codecs = ["-c:v", "libvpx"] + (["-c:a", "libopus"] if a else [])
        out = subprocess.run(["ffmpeg", "-v", "error", "-y", *src, *codecs, "-f", "webm", "pipe:1"],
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
        audio_first, video_only, ten = tmp / "audio_first.webm", tmp / "video_only.webm", tmp / "ten.webm"
        make(audio_first, 3, pipe=True, audio_sec=1)  # 소리 1초, 화면 3초 — 소리만 보면 1초로 잘못 잼
        make(video_only, 3, pipe=True, audio_sec=0)
        make(ten, 10, pipe=True)
        # 녹화 일시정지처럼 패킷 시각이 0~1초 뒤 9~10초로 건너뛰는 webm(길이 칸 없음) — 범위를 잘라 읽으면 1초로 잘못 잼
        gap = tmp / "gap.webm"
        gap.write_bytes(subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=64x64:d=10:r=25",
                                        "-vf", "select='lt(t\\,1)+gte(t\\,9)'", "-fps_mode", "passthrough", "-c:v", "libvpx",
                                        "-f", "webm", "pipe:1"], capture_output=True, check=True).stdout)
        junk = tmp / "junk.mp4"
        junk.write_bytes(bytes(range(256)) * 8)

        # 길이 재기: mp4는 ffprobe 길이, 길이 칸 없는 webm은 소리를 읽어서
        check("mp4 길이 약 3초", round(server._media_seconds(long_mp4)), 3)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(long_webm)],
                               capture_output=True, text=True).stdout.strip()
        check("시험 webm은 길이 칸이 비어 있음(대신 읽는 길 시험)", probe in ("", "N/A"), True)
        check("길이 칸 없는 webm도 약 3초", round(server._media_seconds(long_webm)), 3)
        check("소리 1초·화면 3초 webm은 3초(늦게 끝나는 트랙)", round(server._media_seconds(audio_first)), 3)
        check("소리 없는 webm도 3초", round(server._media_seconds(video_only)), 3)
        stopped = server._media_seconds(ten, stop_after=2)
        check("10초 webm을 2초 상한으로 재면 넘는 순간 멈춤(2초 넘고 3초 안)", 2 < stopped < 3, True)
        check("시각이 빈 webm 전체 길이 10초", round(server._media_seconds(gap)), 10)
        check("시각이 빈 webm을 2초 상한으로 재도 2초 넘음(공백 뒤 패킷까지 읽음)", server._media_seconds(gap, stop_after=2) > 2, True)
        check("없는 파일은 None", server._media_seconds(tmp / "없음.mp4"), None)
        check("깨진 파일(ffprobe 오류 종료)은 None", server._media_seconds(junk), None)
        real_run = subprocess.run

        def timeout_run(*a, **k):
            raise subprocess.TimeoutExpired(a[0], 1)
        subprocess.run = timeout_run
        try:
            check("길이 칸 읽기 시간 초과는 None", server._media_seconds(long_mp4), None)
        finally:
            subprocess.run = real_run
        # 패킷 읽기가 멈춘 경우: ffprobe 대신 아무것도 안 쓰고 5초 기다리는 프로세스 → 0.5초에 끊고 None
        real_popen = subprocess.Popen
        # 길이 칸 읽기(subprocess.run도 안에서 Popen을 씀)는 그대로 두고, 패킷 읽기만 바꾼다
        subprocess.Popen = lambda cmd, **k: real_popen(["sleep", "5"] if any("packet=" in c for c in cmd) else cmd, **k)
        try:
            t0 = __import__("time").monotonic()
            got = server._media_seconds(ten, timeout=0.5)
            took = __import__("time").monotonic() - t0
        finally:
            subprocess.Popen = real_popen
        check("패킷 읽기 시간 초과는 None", got, None)
        check("시간 초과에서 바로 끊음(2초 안)", took < 2, True)

        server.MAX_VIDEO_MIN = 0.03  # 1.8초
        for name, media, want in (("3초 mp4", long_mp4, "VideoTooLong"), ("3초 webm(길이 칸 없음)", long_webm, "VideoTooLong"),
                                  ("소리 1초·화면 3초 webm", audio_first, "VideoTooLong"),
                                  ("소리 없는 3초 webm", video_only, "VideoTooLong"),
                                  ("시각이 빈 10초 webm", gap, "VideoTooLong"),
                                  ("깨진 파일", junk, "VideoLengthUnknown"), ("1초 mp4", short_mp4, None)):
            try:
                server._check_length(media)
                got = None
            except (server.VideoTooLong, server.VideoLengthUnknown) as e:
                got = type(e).__name__
            check(f"상한 1.8초에 {name}", got, want)
        server.MAX_VIDEO_MIN = 0
        server._check_length(long_mp4)
        server._check_length(junk)  # 꺼져 있으면 깨진 파일도 길이 확인에서는 막지 않음(분석 단계에서 실패)
        check("0이면 확인 안 함", True, True)

        # 분석 작업 전체: 받아 적기 전에 실패 리포트(error.json)로 끝나는지 — analyze가 불리면 시험 실패
        server.MAX_VIDEO_MIN = 0.03
        server.DATA = tmp / "sessions"
        real_analyze = server.analyze
        for n, (media, code) in enumerate(((long_mp4, "VideoTooLong"), (junk, "VideoLengthUnknown"))):
            sid = f"20261130-00000{n}-test"
            (server.DATA / sid).mkdir(parents=True)
            called = []
            server.analyze = lambda *a, **k: called.append(1) or {}
            server.jobs[sid] = {"status": "running", "step": "대기 중", "stage": "QUEUED", "created": "2026-11-30T00:00:00+09:00"}
            try:
                server._run(sid, media, {"attempt_id": 7}, "시험", None)
            finally:
                server.analyze = real_analyze
            err = json.loads((server.DATA / sid / "error.json").read_text())
            check(f"{code}: 작업 상태", server.jobs[sid]["status"], "error")
            check(f"{code}: 실패 코드", err["error"]["code"], code)
            check(f"{code}: 받아 적기·AI 판정 안 부름", called, [])
            print("  실패 문구:", err["error"]["message"])
finally:
    server.MAX_VIDEO_MIN, server.DATA = orig

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
