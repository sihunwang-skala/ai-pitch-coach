"""The app that is deployed:  uvicorn qa_lab.service.app:app --host 0.0.0.0 --port 8080   (exactly one worker: talks live in memory)."""
from __future__ import annotations
import asyncio, json, os, sqlite3
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from .auth import token_ok, require_configured
from .talks import TalkStore

MAX_BODY = 2_000_000

def _default_speech():
    from .speech import default_speech
    return default_speech()

async def _guard(coro, fail, talk_id):
    try: await coro
    except asyncio.CancelledError: raise
    except Exception as ex:
        print(f"[voice {talk_id}] {type(ex).__name__}", flush=True); await fail("질의응답을 이어가지 못했어요")

AUTH_WAIT_S = 10.0
IDLE_S = 10 * 60           # nothing at all from the screen for this long: the practice is over
MAX_PRACTICE_S = 60 * 60   # absolute wall-clock limit, including time spent processing commands
MAX_ANSWER_STARTS = 60     # includes interrupted answers and microphone warmups
MAX_PENDING_HANDSHAKES = 16
MAX_AUTH_MESSAGE = 2048
MAX_COMMAND_MESSAGE = 32_000
MAX_WS_MESSAGE = 65_536
MAX_FRAME = 64_000         # 2 s of 16 kHz PCM16

def create_app(store: TalkStore | None = None, speech=None, engine_llm=None, *, pending_handshake_limit=MAX_PENDING_HANDSHAKES) -> FastAPI:
    """speech: () -> (stt, tts); engine_llm: talk -> LLM. Tests pass fakes; the defaults call the configured providers."""
    talks = store or TalkStore()
    pending_handshakes = asyncio.BoundedSemaphore(pending_handshake_limit)
    async def expire_reports():
        while True:
            await talks.archive.run(talks.archive.expire)
            await asyncio.sleep(300)

    @asynccontextmanager
    async def lifespan(app):
        require_configured()
        cleanup = asyncio.create_task(expire_reports()) if talks.archive is not None else None
        try:
            yield
        finally:
            if cleanup is not None:
                cleanup.cancel()
                with suppress(asyncio.CancelledError):
                    await cleanup
            for t in list(talks.talks.values()): t.close()
    app = FastAPI(title="qa-service", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.talks = talks

    def reply(result): return JSONResponse(result[1], status_code=result[0])
    def refused(): return JSONResponse({"ok": False, "code": "unauthorized", "error": "X-QA-Token이 없거나 달라요"}, status_code=401)

    async def read(request: Request):
        """-> (body, None) or (None, response). The token is checked before the body is read."""
        if not token_ok(request.headers): return None, refused()
        raw = bytearray()
        async for piece in request.stream():
            raw += piece
            if len(raw) > MAX_BODY: return None, JSONResponse({"ok": False, "code": "too_long", "error": "요청이 너무 커요"}, status_code=413)
        try: body = json.loads(raw)
        except Exception: body = None
        if not isinstance(body, dict): return None, JSONResponse({"ok": False, "code": "bad_json", "error": "JSON 객체를 보내 주세요"}, status_code=400)
        return body, None

    def post(path: str, op):
        async def handler(request: Request):
            body, no = await read(request)
            return no or reply(op(body))
        app.add_api_route(path, handler, methods=["POST"], name=path)
    @app.post("/api/talk/start")
    async def start(request: Request):
        body, no = await read(request)
        return no or reply(await talks.start(body))

    post("/api/talk/chunk", talks.chunk); post("/api/talk/end", talks.end); post("/api/qa_materials", talks.materials); post("/api/talk/delivery", talks.delivery)

    @app.get("/api/live_questions")
    async def questions(request: Request, talk_id: str = ""):
        return reply(talks.questions(talk_id)) if token_ok(request.headers) else refused()

    @app.delete("/api/talk/{talk_id}")
    async def forget(talk_id: str, request: Request):
        if not token_ok(request.headers):
            return refused()
        return reply(await asyncio.shield(talks.delete(talk_id)))

    @app.post("/api/talk/{talk_id}/ticket")
    async def ticket(talk_id: str, request: Request):
        return reply(talks.ticket(talk_id)) if token_ok(request.headers) else refused()

    @app.get("/api/talk/{talk_id}/answers")
    async def answers(talk_id: str, request: Request):
        return reply(talks.answered(talk_id)) if token_ok(request.headers) else refused()

    @app.get("/api/talk/{talk_id}/report")
    async def practice_report(talk_id: str, request: Request, practice: int = 0):
        return reply(await talks.report(talk_id, practice)) if token_ok(request.headers) else refused()

    @app.post("/api/talk/{talk_id}/next_round")
    async def next_round(talk_id: str, request: Request):
        body, no = await read(request)
        return no or reply(await talks.next_round(talk_id, body))

    @app.websocket("/qa/ws/voice")              # the proposed outside path (wss://<host>/qa/ws/voice): works without rewriting at the ingress
    @app.websocket("/ws/voice")
    async def voice(ws: WebSocket):
        """The browser's connection. First message: {"cmd": "AUTH", "ticket": ...} (not in the address, so it is not logged)."""
        allowed = [o.strip() for o in os.environ.get("QA_ALLOWED_ORIGINS", "").split(",") if o.strip()]
        if allowed and ws.headers.get("origin") not in allowed: await ws.close(code=1008); return
        if pending_handshakes.locked():
            await ws.close(code=1013)
            return
        lock = asyncio.Lock()
        session = None
        talk = None
        async def send_event(d):
            async with lock: await ws.send_json(d)
        async def send_audio(b):
            async with lock: await ws.send_bytes(b)
        async def fail(message):
            try: await send_event({"type": "ERROR", "message": message}); await ws.close()
            except Exception: pass
        try:
            async with pending_handshakes:
                await ws.accept()
                try:
                    raw = await asyncio.wait_for(ws.receive_text(), AUTH_WAIT_S)
                    if len(raw) > MAX_AUTH_MESSAGE:
                        return await fail("접속 정보가 너무 커요")
                    first = json.loads(raw)
                except (asyncio.TimeoutError, ValueError, KeyError):
                    return await fail("접속 정보를 받지 못했어요")
                talk = talks.redeem(first.get("ticket")) if isinstance(first, dict) and first.get("cmd") == "AUTH" else None
                if talk is None:
                    return await fail("접속권이 없거나 만료됐어요. 연습을 다시 시작해 주세요")
            from .voice import VoiceSession, build_engine
            try:
                admitted = await asyncio.to_thread(talks.voice_usage.admit_start, talk.owner)
            except sqlite3.Error:
                return await fail("음성 연습 시작 횟수를 확인할 수 없어요")
            if not admitted:
                return await fail("오늘 이 계정의 음성 연습 시작 한도에 도달했어요")
            try:
                stt, tts = (speech or _default_speech)()
                eng = build_engine(talk, engine_llm(talk) if engine_llm else None)
            except Exception as ex:
                print(f"[voice {talk.id}] start failed: {type(ex).__name__}", flush=True); return await fail("음성 서버를 준비하지 못했어요")
            async with talk.voice_input_lock:
                while talk.voice is not None and not talk.deleted:
                    await asyncio.shield(talk.voice.begin_ending())
                if talk.deleted:
                    return await fail("삭제된 발표예요")
                if not talks.can_open_voice(talk):
                    return await fail("다른 질의응답 연습을 마친 뒤 다시 시작해 주세요")
                session = talk.voice = VoiceSession(talk, eng, stt, tts, send_event, send_audio)
            answer_starts = 0
            async with asyncio.timeout(MAX_PRACTICE_S):
                while True:
                    m = await asyncio.wait_for(ws.receive(), IDLE_S)
                    if m.get("type") == "websocket.disconnect" or talk.deleted: break
                    text = m.get("text")
                    if text and len(text) > MAX_COMMAND_MESSAGE:
                        return await fail("음성 연습 요청이 너무 커요")
                    try: d = json.loads(text) if text else None
                    except ValueError: d = None
                    if isinstance(d, dict) and d.get("cmd") == "END_SESSION":
                        # A replacement may have finalized THIS socket before its queued END was read.
                        if session.state == "closed" and session.finalizer is None: break
                        session.begin_ending()
                        if d.get("report_ack") is True:
                            if session.report_reservation is not None:
                                await asyncio.shield(session.report_reservation)
                            await send_event({"type": "SESSION_ENDING", "talk_id": talk.id, "practice": session.practice})
                        break
                    if session.state in ("ending", "closed"): break
                    talk.used = __import__("time").monotonic()
                    if m.get("bytes") is not None:
                        audio = m["bytes"]
                        if audio and len(audio) <= MAX_FRAME and session.state == "listening":
                            async with talk.voice_input_lock:
                                if talk.deleted or session.state != "listening":
                                    continue
                                try:
                                    admitted = await asyncio.to_thread(talks.voice_usage.admit, talk.owner, len(audio))
                                except sqlite3.Error as ex:
                                    print(f"[voice quota] {type(ex).__name__}", flush=True)
                                    return await fail("음성 입력 사용량을 기록할 수 없어요. 잠시 후 다시 시도해 주세요")
                                if not admitted:
                                    return await fail("오늘 이 계정의 음성 입력 시간을 모두 사용했어요")
                                await session.audio(audio)
                        continue
                    if not isinstance(d, dict): continue
                    if d.get("cmd") == "START_ANSWER" and session.state in ("asking", "waiting"):
                        if answer_starts >= MAX_ANSWER_STARTS:
                            return await fail("한 번의 연습에서 답변할 수 있는 횟수를 모두 사용했어요")
                        answer_starts += 1
                    if d.get("cmd") == "FINISH_ANSWER": session._bg(_guard(session.command(d), fail, talk.id))      # audio and END_SESSION keep being read
                    else: await _guard(session.command(d), fail, talk.id)
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError): pass
        finally:
            if session is not None:
                finalizer = session.begin_ending()
                if finalizer is not None:
                    await asyncio.shield(finalizer)  # leaving the screen must not cancel the last STT
            try: await ws.close()
            except Exception: pass

    @app.get("/health")
    async def health():
        return {"ok": True, "model_key": bool(os.environ.get("OPENAI_API_KEY")), "talks": len(talks.talks)}
    return app

app = create_app()
