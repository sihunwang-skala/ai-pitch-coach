"""ClusterIP에서만 호출하는 GPU 음성 전사 API."""
from contextlib import asynccontextmanager
from threading import BoundedSemaphore

import numpy as np
from fastapi import FastAPI, Form, HTTPException, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from analysis.audio import (
    DropLog,
    MAX_GPU_AUDIO_BYTES,
    STT_MODEL,
    Transcription,
    _model,
    stt_device,
    transcribe_local,
)

GPU_SLOT = BoundedSemaphore()


@asynccontextmanager
async def lifespan(app):
    if stt_device()[0] != "cuda":
        raise RuntimeError("Whisper GPU service requires CUDA")
    await run_in_threadpool(_model, STT_MODEL)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/readyz")
def ready():
    return {"ready": True}


@app.post("/transcribe", response_model=Transcription)
def transcribe(audio: UploadFile, response: Response, model_name: str = Form(), offset: float = Form(),
               prompt: str = Form(""), hotwords: str = Form(""), no_prompt: str = Form(""),
               second_pass: bool = Form(False)):
    if model_name != STT_MODEL:
        raise HTTPException(422, "Model is unavailable on this service")
    if not GPU_SLOT.acquire(blocking=False):
        raise HTTPException(503, "Whisper GPU is busy")
    try:
        content = audio.file.read(MAX_GPU_AUDIO_BYTES + 1)
        if len(content) > MAX_GPU_AUDIO_BYTES:
            raise HTTPException(413, "Audio exceeds one hour")
        if not content or len(content) % 4:
            raise HTTPException(422, "Expected mono 16 kHz float32 samples")
        samples = np.frombuffer(content, dtype="<f4")
        # no_prompt="1": 힌트 없이(엔진의 prompt=False, 짧은 빈틈용). 없으면 예전과 같이 빈 prompt = 군말 문장 힌트
        dropped = DropLog()
        words = transcribe_local(samples, model_name, offset, False if no_prompt == "1" else (prompt or None),
                                 hotwords or None, dropped_segments=dropped, second_pass=second_pass)
        if second_pass:
            response.headers["X-STT-Second-Pass"] = "1"
        return {"words": words, "dropped_segments": dropped.result()}
    finally:
        GPU_SLOT.release()
