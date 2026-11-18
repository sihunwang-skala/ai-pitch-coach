"""Case C: direct OpenAI Realtime speech-to-speech (WebSocket from the Python engine; WebRTC from browser is the production path).
STATUS: IMPLEMENTED_NOT_VERIFIED / BLOCKED — the only available OPENAI_API_KEY returned 401 (invalid). The protocol code below follows the
documented event names but has never run against the service. Remove nothing from this docstring until a valid key has exercised it."""
from __future__ import annotations
import base64, json, os, time, httpx

def probe() -> tuple[bool, str]:
    k = os.environ.get("OPENAI_API_KEY")
    if not k: return False, "OPENAI_API_KEY not set"
    try:
        r = httpx.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {k}"}, timeout=10)
    except Exception as e: return False, f"network error: {e}"
    return (r.status_code == 200, "ok" if r.status_code == 200 else f"HTTP {r.status_code}: key rejected by OpenAI")

class RealtimeSession:
    """One response per user turn. External planner stays in control: we send the *exact* question text as instructions
    (`say exactly`), so Realtime acts as a speech layer rather than as the question author — this is the Case C control trade-off."""
    URL = "wss://api.openai.com/v1/realtime?model={model}"
    def __init__(self, model="gpt-realtime", voice="marin"): self.model = model; self.voice = voice; self.ws = None
    async def connect(self):
        import websockets
        self.ws = await websockets.connect(self.URL.format(model=self.model), additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
        await self.ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "output_modalities": ["audio"], "audio": {
            "input": {"format": {"type": "audio/pcm", "rate": 24000}, "transcription": {"model": "gpt-4o-transcribe", "language": "ko"}, "turn_detection": {"type": "semantic_vad", "create_response": False}},
            "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": self.voice}}, "instructions": "당신은 한국어 평가위원 음성 계층이다. 지시받은 문장을 그대로 읽는다."}}))
    async def send_audio(self, pcm16_24k: bytes): await self.ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm16_24k).decode()}))
    async def speak(self, text: str):
        await self.ws.send(json.dumps({"type": "response.create", "response": {"instructions": f"다음 문장을 한 글자도 바꾸지 말고 그대로 말하라: {text}"}}))
    async def events(self):
        async for m in self.ws: yield json.loads(m)
