"""LLM adapters. Ollama (local) is the verified default; OpenAI requires a valid key."""
from __future__ import annotations
import json, os, re, time, httpx
from typing import AsyncIterator, Protocol

class LLM(Protocol):
    name: str
    local: bool
    async def json(self, system: str, user: str, max_tokens: int = 300) -> dict: ...
    async def stream(self, system: str, user: str, max_tokens: int = 120) -> AsyncIterator[str]: ...

def parse_json(txt: str) -> dict:
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
    try: return json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, re.S)
        if m:
            try: return json.loads(m.group(0))
            except Exception: pass
    return {}

class OllamaLLM:
    local = True
    def __init__(self, model="qwen2.5:7b", url=None, keep_alive="30m"):
        self.model = model; self.name = f"ollama:{model}"
        self.url = url or os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.keep_alive = keep_alive
        self.c = httpx.AsyncClient(timeout=180)
    def _body(self, system, user, max_tokens, stream, fmt=None):
        b = {"model": self.model, "stream": stream, "think": False, "keep_alive": self.keep_alive,
             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
             "options": {"temperature": 0.3, "num_predict": max_tokens, "num_ctx": 4096}}
        if fmt: b["format"] = fmt
        return b
    async def json(self, system, user, max_tokens=300):
        r = await self.c.post(self.url + "/api/chat", json=self._body(system, user, max_tokens, False, "json"))
        r.raise_for_status()
        return parse_json(r.json()["message"]["content"])
    async def stream(self, system, user, max_tokens=120):
        async with self.c.stream("POST", self.url + "/api/chat", json=self._body(system, user, max_tokens, True)) as r:
            async for line in r.aiter_lines():
                if not line: continue
                d = json.loads(line)
                t = d.get("message", {}).get("content", "")
                if t: yield t
                if d.get("done"): break
    async def warm(self):
        await self.json("Reply {}", "{}", 5)

class OpenAILLM:
    local = False
    def __init__(self, model="gpt-4o-mini"):
        from openai import AsyncOpenAI
        self.model = model; self.name = f"openai:{model}"; self.c = AsyncOpenAI()
    async def json(self, system, user, max_tokens=300):
        r = await self.c.chat.completions.create(model=self.model, max_tokens=max_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        return parse_json(r.choices[0].message.content)
    async def stream(self, system, user, max_tokens=120):
        s = await self.c.chat.completions.create(model=self.model, max_tokens=max_tokens, stream=True,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        async for ch in s:
            if ch.choices and ch.choices[0].delta.content: yield ch.choices[0].delta.content

class ScriptedLLM:
    """Deterministic LLM for unit tests: json() pops dicts / calls fn; stream() yields text."""
    local = True
    def __init__(self, json_fn=None, text="질문입니다."):
        self.name = "scripted"; self.json_fn = json_fn or (lambda s, u: {}); self.text = text; self.calls = []
    async def json(self, system, user, max_tokens=300):
        self.calls.append(("json", user)); return self.json_fn(system, user)
    async def stream(self, system, user, max_tokens=120):
        self.calls.append(("stream", user))
        for w in self.text.split(" "): yield w + " "

def make_llm(spec: str):
    kind, _, model = spec.partition(":")
    if kind == "ollama": return OllamaLLM(model or "qwen2.5:7b")
    if kind == "openai": return OpenAILLM(model or "gpt-4o-mini")
    raise ValueError(spec)
