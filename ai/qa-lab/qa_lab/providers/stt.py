from __future__ import annotations
import time, numpy as np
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
        segs, _ = self.m.transcribe(audio.astype(np.float32), language="ko", beam_size=1, condition_on_previous_text=False,
                                    initial_prompt=self.prompt, vad_filter=False, temperature=0.0, without_timestamps=True)
        return " ".join(s.text.strip() for s in segs).strip()
    def warm(self): self.transcribe(np.zeros(16000, np.float32))
