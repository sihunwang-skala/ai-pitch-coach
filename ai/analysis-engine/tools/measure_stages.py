"""2단계 기준 측정 (S3): 업로드 분석의 단계별 시간과, 카메라 연습의 실시간 받아 적기가 녹화를 따라가는지 잰다.

계획: docs/2단계_촬영즉시분석_계획.md 5절 S3, 결정기록 23.

1. 업로드 분석: pipeline.analyze()를 처음부터(받아 적기 포함) 돌리고, log()가 불릴 때마다 시각을 찍어 단계별 시간을 낸다.
   리포트는 저장하지 않는다(측정만). 발표 건·앞 회차는 서버와 같은 방식으로 넘긴다.
2. 실시간 받아 적기 흉내: 브라우저의 SpeechChunks(web/js/gestures.js)를 그대로 옮겨 음성을 구간으로 자르고,
   구간이 끝나는 시각에 도착한다고 보고 서버 한 줄 처리(대기 6개 넘으면 건너뜀, rehearse.js LiveCaptions)를 흉내 낸다.
   → 녹화가 끝난 뒤 마지막 자막까지 몇 초 더 걸리는지, 건너뛴 구간이 몇 개인지.
   주의: 실제 카메라 연습은 같은 컴퓨터에서 브라우저 감지·녹화도 함께 돌아 더 느릴 수 있다(이 값은 낙관적인 쪽).
   구간별 단어는 data/기준측정/에 남긴다(전사문이라 git 밖, 진행기록 89) — 계획 L-3(조각 받아 적기 정확도)에 쓴다.

사용: .venv/bin/python tools/measure_stages.py [세션ID ...]   (없으면 영상1~9)
결과: docs/기준측정_1112.json (시간만), data/기준측정/<세션ID>.json (전체 받아 적기·조각 받아 적기 단어)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.clock import kst  # noqa: E402
from analysis import audio as A  # noqa: E402
from analysis.pipeline import analyze  # noqa: E402

DATA = ROOT / "data" / "sessions"
PROJECTS = ROOT / "data" / "projects"
OUT = ROOT / "docs" / "기준측정_1112.json"
WORDS_OUT = ROOT / "data" / "기준측정"
SR = 16000
DEFAULT = ["20261106-094927-e877", "20261106-095149-95f4", "20261106-095412-4c08", "20261106-095643-6509",
           "20261106-095910-b5ec", "20261106-100125-a313", "20261106-100306-2b7b", "20261106-100555-20c2",
           "20261106-100848-8a25"]

# log() 문구 앞부분 → 그 문구부터 다음 문구까지의 단계 이름
STAGES = [("음성 읽는 중", "load"), ("전사 중", "stt"), ("음성 특징", "audio"), ("모션 지표", "motion"),
          ("대본 태그", "script_docs"), ("꼭 전달할 메시지", "llm_messages"), ("구성·메시지", "llm_structure"),
          ("용어 점검", "llm_terms"), ("LLM 코칭", "llm_coaching")]


def machine():
    """측정한 컴퓨터 정보. Mac이면 칩 이름, NVIDIA GPU가 있으면 nvidia-smi의 GPU 이름·메모리를 남긴다(GPU 서버 측정용)."""
    import os
    import platform
    import shutil
    import subprocess
    from analysis import llm
    run = lambda *c: subprocess.run(c, capture_output=True, text=True).stdout.strip()
    cpu = run("sysctl", "-n", "machdep.cpu.brand_string") if platform.system() == "Darwin" else platform.processor() or platform.machine()
    gpu = run("nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader") if shutil.which("nvidia-smi") else None
    return {"os": platform.platform(), "cpu": cpu, "cpu_count": os.cpu_count(), "gpu": gpu,
            "stt": f"faster-whisper {A.STT_MODEL} {'/'.join(A.stt_device())}",
            "llm": f"{llm.PROVIDER} {llm.LLM_MODEL if llm.PROVIDER == 'ollama' else os.environ.get('BEDROCK_MODEL', '')} "
                   f"({os.environ.get('OLLAMA_URL', 'localhost')}, {llm.VOTES}회 다수결)",
            "note": os.environ.get("MEASURE_NOTE", "")}


def stage_of(msg):
    return next((name for prefix, name in STAGES if msg.startswith(prefix)), None)


def previous(sid, pid, created):
    """서버 previous()와 같은 규칙: 같은 발표 건의 바로 앞 회차."""
    best = None
    for d in DATA.iterdir():
        p = d / "report.json"
        if d.name == sid or not p.exists():
            continue
        r = json.loads(p.read_text())
        if pid and r.get("project_id") == pid and kst(r["created"]) < kst(created) and (best is None or kst(r["created"]) > kst(best["created"])):
            best = r
    return {"report": best, "ratings": []} if best else None


def measure_upload(sid):
    d = DATA / sid
    tl = json.loads((d / "timeline.json").read_text())
    meta = json.loads((d / "meta.json").read_text())
    old = json.loads((d / "report.json").read_text())
    pid = tl.get("project_id")
    project = json.loads((PROJECTS / f"{pid}.json").read_text()) if pid and (PROJECTS / f"{pid}.json").exists() else None
    marks = []
    t0 = time.time()
    rep = analyze(next(d.glob("media.*")), tl, meta["title"], project=project,
                  prev=previous(sid, pid, old["created"]), log=lambda m: marks.append((time.time() - t0, m)))
    total = time.time() - t0
    stages, other = {}, 0.0
    for i, (t, m) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else total
        name = stage_of(m)
        if name:
            stages[name] = round(stages.get(name, 0) + end - t, 1)
        else:
            other += end - t
    if other:
        stages["other"] = round(other, 1)
    return rep, stages, round(total, 1)


class SpeechChunks:
    """web/js/gestures.js SpeechChunks를 그대로 옮김 (말소리 RMS 0.012, 0.7초 쉬면 끊기, 10초마다 0.5초 겹쳐 끊기)."""

    def __init__(self, rate, threshold=0.012, min_sec=0.0, max_sec=10.0, adaptive=False, overlap=0.0):
        # min_sec·max_sec: 조각 크기 실험용(tools/measure_chunks.py). 기본값(0, 10)이 지금 브라우저 그대로
        self.rate, self.threshold, self.chunks, self.min_sec, self.max_sec = rate, threshold, [], min_sec, max_sec
        # adaptive: 말소리 기준을 최근 10초 소리 크기의 20% 지점(소음 바닥) × 3으로, 0.002~0.012 사이 (S4 시험, 구현기록 55)
        self.adaptive, self.hist = adaptive, []
        # overlap: 말 멈춤에서 끊을 때 앞 조각 끝 overlap초를 다음 조각 앞에 다시 붙임(브라우저 기본 2.5, 구현기록 56). 0이면 예전 그대로
        self.overlap = overlap
        self.pre, self.parts, self.active, self.last_voice, self.voiced, self.last_end, self.pre_seconds = [], [], False, 0, 0, 0, 0.25

    def push(self, samples, start):
        end = start + len(samples) / self.rate
        rms = float(np.sqrt(np.mean(samples ** 2)))
        if self.adaptive:
            self.hist.append(rms)
            if len(self.hist) > int(10 * self.rate / len(samples)):
                self.hist.pop(0)
            floor = float(np.percentile(self.hist, 20, method="lower"))  # JS와 같게: 정렬한 값의 floor(0.2·(n-1))번째
            warm = len(self.hist) * len(samples) < 3 * self.rate  # JS와 같게: 처음 3초는 가장 낮은 기준
            self.threshold = 0.002 if warm else min(0.012, max(0.002, floor * 3))
        voice = rms >= self.threshold
        if self.last_end and start - self.last_end > 0.3:
            self.flush()
            self.pre = []
        self.last_end = end
        block = (samples, start, end)
        if not self.active:
            self.pre.append(block)
            while len(self.pre) > 1 and start - self.pre[0][2] > self.pre_seconds:
                self.pre.pop(0)
            if not voice:
                return
            self.parts, self.pre, self.active, self.voiced, self.pre_seconds = self.pre, [], True, 0, 0.25
        else:
            self.parts.append(block)
        if voice:
            self.last_voice = end
            self.voiced += len(samples) / self.rate
        if end - self.last_voice >= 0.7 and end - self.parts[0][1] >= self.min_sec:
            tail = [p for p in self.parts if p[2] >= end - self.overlap] if self.overlap else []
            self.flush()
            if tail:
                # 멈춤이 3초 더 이어져도 앞 조각 끝이 남게(긴 멈춤 앞 단어를 다음 조각이 문맥과 함께 다시 받아 적도록)
                self.pre, self.pre_seconds = tail, self.overlap + 3.0
        elif end - self.parts[0][1] >= self.max_sec:
            overlap = [p for p in self.parts if p[2] >= end - max(0.5, self.overlap)]
            self.flush()
            self.pre, self.pre_seconds = overlap, max(0.5, self.overlap)

    def flush(self):
        if self.active and self.voiced >= 0.15 and self.parts:
            start, end = self.parts[0][1], self.parts[-1][2]
            self.chunks.append((start, end, np.concatenate([p[0] for p in self.parts])))
        self.parts, self.active, self.voiced = [], False, 0


def norm(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKC", s).lower() if c.isalnum())


def merge_live_words(existing, incoming):
    """web/js/gestures.js mergeLiveWords와 같은 규칙."""
    added = [w for w in incoming if not any(
        norm(p["word"]) == norm(w["word"]) and min(p["end"], w["end"]) - max(p["start"], w["start"]) > 0
        and abs((p["start"] + p["end"] - w["start"] - w["end"]) / 2) < 0.35 for p in existing)]
    return sorted(existing + added, key=lambda w: w["start"])


def measure_live(wav, min_sec=0.0, max_sec=10.0, adaptive=False):
    ch = SpeechChunks(SR, min_sec=min_sec, max_sec=max_sec, adaptive=adaptive)
    block = 683  # 브라우저 2048샘플/48kHz ≈ 43ms와 같은 길이
    for i in range(0, len(wav), block):
        ch.push(wav[i:i + block], i / SR)
    ch.flush()  # 녹화를 멈출 때 chunker.flush()
    dur = len(wav) / SR
    free_at, queue, words, skipped, rows = 0.0, [], [], 0, []
    # 도착 순서대로 한 줄 처리. 도착 시점에 아직 시작 못 한(대기 중인) 구간이 6개 이상이면 건너뜀
    for start, end, pcm in ch.chunks:
        arrive = min(end, dur)
        waiting = sum(1 for r in rows if r["begin"] > arrive)
        if waiting >= 6:
            skipped += 1
            continue
        pcm16 = (np.clip(pcm, -1, 1) * 32767).astype("<i2").astype(np.float32) / 32768.0  # 브라우저가 PCM16으로 보냄
        t = time.time()
        got = A.transcribe(pcm16, A.STT_MODEL, start)
        cost = time.time() - t
        begin = max(arrive, free_at)
        free_at = begin + cost
        rows.append({"start": round(start, 2), "end": round(end, 2), "begin": round(begin, 2), "cost": round(cost, 2)})
        words = merge_live_words(words, got)
    costs = [r["cost"] for r in rows]
    return {
        "chunks": len(ch.chunks), "skipped": skipped,
        "chunk_sec_mean": round(float(np.mean([r["end"] - r["start"] for r in rows])), 1) if rows else None,
        "cost_mean": round(float(np.mean(costs)), 2) if costs else None, "cost_max": round(max(costs), 2) if costs else None,
        "stt_busy_sec": round(sum(costs), 1),
        "last_caption_after_stop": round(max(0.0, free_at - dur), 1),  # 녹화가 끝난 뒤 마지막 자막까지
        "max_lag": round(max((r["begin"] + r["cost"] - r["end"] for r in rows), default=0), 1),  # 말한 뒤 자막이 뜨기까지 가장 늦은 것
    }, words


def main():
    sids = sys.argv[1:] or DEFAULT
    WORDS_OUT.mkdir(parents=True, exist_ok=True)
    results = json.loads(OUT.read_text()) if OUT.exists() else {"runs": {}}
    results["env"] = machine()
    print("Whisper 모델 미리 올림(첫 로딩 시간은 빼고 잼)", flush=True)
    A.transcribe(np.zeros(SR, dtype=np.float32))
    for sid in sids:
        title = json.loads((DATA / sid / "meta.json").read_text())["title"]
        print(f"\n== {sid} {title}", flush=True)
        rep, stages, total = measure_upload(sid)
        dur = rep.get("duration")
        print(f"  업로드 분석 {total}초 (영상 {dur}초) {stages}", flush=True)
        wav = A.load_audio(next((DATA / sid).glob("media.*")))
        live, live_words = measure_live(wav)
        print(f"  실시간 받아 적기 {live}", flush=True)
        results["runs"][sid] = {"title": title, "duration": dur, "upload_total": total, "stages": stages,
                                "after_stop_if_reuse": round(total - stages.get("stt", 0), 1),
                                "live": live}
        (WORDS_OUT / f"{sid}.json").write_text(json.dumps({"full": rep["words"], "live": live_words}, ensure_ascii=False))
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    print(f"\n저장: {OUT}", flush=True)


if __name__ == "__main__":
    main()
