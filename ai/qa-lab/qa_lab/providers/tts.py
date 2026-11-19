from __future__ import annotations
import asyncio, re, tempfile, os, numpy as np, soundfile as sf
class SayTTS:
    """Local macOS TTS (Yuna). No true streaming: one subprocess per chunk; ~0.8s floor measured."""
    local = True; name = "macos-say:Yuna"
    def __init__(self, voice="Yuna", rate=200): self.voice = voice; self.rate = rate
    async def stream(self, text: str):
        a = await self.synth(text)
        if len(a): yield a
    async def synth(self, text: str) -> np.ndarray:
        text = normalize_ko(text)
        fd, p = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        proc = await asyncio.create_subprocess_exec("say", "-v", self.voice, "-r", str(self.rate), "-o", p, "--file-format=WAVE", "--data-format=LEI16@16000", text)
        await proc.wait()
        try: a, _ = sf.read(p, dtype="float32")
        finally: os.unlink(p)
        return a

_UNITS = {"%": "퍼센트", "ms": "밀리초", "TPS": "티피에스", "API": "에이피아이", "AI": "에이아이", "RFP": "알에프피", "HSM": "에이치에스엠", "AES": "에이이에스"}
def normalize_ko(t: str) -> str:
    """Minimal Korean TTS normalisation: units/acronyms. Digits are left to the engine (measured separately)."""
    for k, v in _UNITS.items(): t = t.replace(k, v)
    return t

def chunk_sentences(buf: str, first: bool) -> tuple[list[str], str]:
    """Split streamed text into speakable chunks. The first chunk is flushed early (comma / >=14 chars) to cut time-to-first-audio."""
    out = []
    while True:
        m = re.search(r"[.?!。]\s*|\n", buf) or (re.search(r"[,，]\s*|\s", buf[14:]) if first and len(buf) >= 14 else None)
        if not m: break
        end = m.end() + (14 if (first and not re.search(r"[.?!。]\s*|\n", buf)) else 0)
        out.append(buf[:end].strip()); buf = buf[end:]; first = False
    return [x for x in out if x], buf

class AVSpeechTTS:
    """Local streaming TTS: macOS AVSpeechSynthesizer (Yuna) in a worker process; ~46 ms PCM chunks, 16 kHz float32."""
    local = True; name = "macos-avspeech:Yuna"
    def __init__(self, rate=0.5):
        import subprocess, sys, struct
        self.rate = rate; self._id = 0; self._lock = None
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "qa_lab.providers.av_worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        hdr = self.p.stdout.read(8)   # ready signal
        assert hdr, "av_worker failed to start"
    def warm(self):
        import json, struct
        self._id += 1; self.p.stdin.write((json.dumps({"id": self._id, "text": "네.", "rate": self.rate}) + "\n").encode()); self.p.stdin.flush()
        while True:
            _, n = struct.unpack("<II", self.p.stdout.read(8))
            if n == 0: return
            self.p.stdout.read(n)
    async def stream(self, text: str):
        import asyncio, json, struct, numpy as np
        if self._lock is None: self._lock = asyncio.Lock()
        async with self._lock:                      # one utterance at a time (cancel => drain)
            self._id += 1; i = self._id
            self.p.stdin.write((json.dumps({"id": i, "text": normalize_ko(text), "rate": self.rate}) + "\n").encode()); self.p.stdin.flush()
            rd = lambda n: self.p.stdout.read(n)
            done = False
            try:
                while True:
                    hdr = await asyncio.to_thread(rd, 8)
                    if not hdr: return
                    _, n = struct.unpack("<II", hdr)
                    if n == 0: done = True; return
                    yield np.frombuffer(await asyncio.to_thread(rd, n), np.float32).copy()
            finally:
                if not done:                         # cancelled mid-utterance: drain remaining frames so the pipe stays in sync
                    async def drain():
                        while True:
                            h = await asyncio.to_thread(rd, 8)
                            if not h: return
                            _, n = struct.unpack("<II", h)
                            if n == 0: return
                            await asyncio.to_thread(rd, n)
                    await asyncio.shield(drain())
    async def synth(self, text: str):
        import numpy as np
        parts = [c async for c in self.stream(text)]; return np.concatenate(parts) if parts else np.zeros(0, np.float32)
