from __future__ import annotations
import re, time, numpy as np
TERMS = "RFP, API, AES, HSM, TPS, 오토스케일링, 로드밸런서, 레디스, 가용성, 응답시간, 민원, 개인정보, 암호화"
class FasterWhisperSTT:
    local = True
    def __init__(self, model="small", compute=None, prompt=TERMS, device="mps"):
        from faster_whisper import WhisperModel
        self.name = f"faster-whisper:{model}"; self.prompt = prompt
        try: self.m = WhisperModel(model, device=device, compute_type=compute or ("float16" if device == "mps" else "int8"), cpu_threads=8)
        except Exception: device = "cpu"; self.m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=8)
        self.name += f"@{device}"
    def transcribe(self, audio: np.ndarray) -> str:
        segs, _ = self.m.transcribe(audio.astype(np.float32), language="ko", beam_size=1, condition_on_previous_text=False, initial_prompt=self.prompt,
                                    vad_filter=False, temperature=0.0, without_timestamps=True, no_speech_threshold=0.6, compression_ratio_threshold=2.0, log_prob_threshold=-1.0)
        return clean_transcript(" ".join(s.text.strip() for s in segs).strip())
    def warm(self): self.transcribe(np.zeros(16000, np.float32))


def clean_transcript(t: str) -> str:
    """Drop Whisper hallucinations on silence/noise: empty, 1-2 characters, or the same short token repeated many times ('뭐, 뭐, 뭐, ...')."""
    toks = re.findall(r"[가-힣A-Za-z0-9]+", t)
    if len(re.sub(r"\s", "", t)) < 2 or not toks: return ""
    if len(toks) >= 6 and len(set(toks)) <= max(2, len(toks) // 6): return ""
    if len(toks) >= 8:
        grams = [" ".join(toks[i:i + 2]) for i in range(len(toks) - 1)]
        if 1 - len(set(grams)) / len(grams) > 0.6: return ""
    return t


class OpenAISTT:
    """Cloud transcription (OpenAI). SYNTHETIC audio only: real recordings must not use this provider."""
    local = False
    def __init__(self, model="gpt-transcribe"):
        from openai import OpenAI
        self.name = f"openai:{model}"; self.model = model; self.c = OpenAI()
    def transcribe(self, audio: np.ndarray) -> str:
        import io, soundfile as sf
        buf = io.BytesIO(); sf.write(buf, audio.astype(np.float32), 16000, format="WAV", subtype="PCM_16")
        r = self.c.audio.transcriptions.create(model=self.model, file=("a.wav", buf.getvalue(), "audio/wav"), language="ko")
        return clean_transcript(r.text.strip())
    def warm(self): pass
