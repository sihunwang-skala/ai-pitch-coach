"""The app that is deployed:  uvicorn qa_lab.service.app:app --host 0.0.0.0 --port 8080   (exactly one worker: talks live in memory)."""
from __future__ import annotations
import json, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from .auth import token_ok, require_configured
from .talks import TalkStore

MAX_BODY = 2_000_000

def create_app(store: TalkStore | None = None) -> FastAPI:
    talks = store or TalkStore()
    @asynccontextmanager
    async def lifespan(app):
        require_configured()
        yield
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
    post("/api/talk/start", talks.start); post("/api/talk/chunk", talks.chunk); post("/api/talk/end", talks.end); post("/api/qa_materials", talks.materials)

    @app.get("/api/live_questions")
    async def questions(request: Request, talk_id: str = ""):
        return reply(talks.questions(talk_id)) if token_ok(request.headers) else refused()

    @app.delete("/api/talk/{talk_id}")
    async def forget(talk_id: str, request: Request):
        return reply(talks.delete(talk_id)) if token_ok(request.headers) else refused()

    @app.get("/health")
    async def health():
        return {"ok": True, "model_key": bool(os.environ.get("OPENAI_API_KEY")), "talks": len(talks.talks)}
    return app

app = create_app()
