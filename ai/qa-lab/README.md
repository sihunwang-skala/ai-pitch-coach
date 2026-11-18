# qa-lab — real-time presentation Q&A: multi-architecture comparison

Independent experiment module (does **not** modify `ai/analysis-engine`, backend or frontend). Branch: `experiment/qa-lab`.

## Setup
```bash
cd ai/qa-lab
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python openai httpx pydantic fastapi "uvicorn[standard]" websockets numpy pytest faster-whisper silero-vad torch soundfile livekit livekit-api pyobjc-framework-AVFoundation
ollama serve &                      # local LLMs: qwen2.5:7b, llama3.2:3b, qwen3:8b ... (ollama pull <name>)
brew install livekit                # Case A server (livekit-server --dev is started automatically)
python -m qa_lab.benchmark.dataset  # renders the Korean replay dataset into data/audio (macOS `say`, Yuna)
```
Env vars: `OPENAI_API_KEY` (Cases C / OpenAI adapters; never committed), `OLLAMA_URL` (default http://localhost:11434).

## Use
```bash
python -m qa_lab cases list                       # status of every case, derived from evidence on disk + probes
python -m qa_lab demo --case B                    # web demo at http://localhost:8765 (case selector + live mic)
python -m qa_lab serve                            # same server, choose case in the UI
python -m qa_lab benchmark --case B --strategy two_track --interjection hybrid
python -m qa_lab benchmark --all                  # BLOCKED / NOT_IMPLEMENTED cases are reported, not faked
python -m qa_lab.benchmark.run_livekit            # Case A over a real LiveKit room
python -m qa_lab simulate                         # Demo A: Presenter LLM <-> Evaluator (text)
python -m qa_lab compare --latest                 # markdown tables from results/*.json
./scripts_run_matrix.sh                           # reproduces the Case B matrix
.venv/bin/python -m pytest -q tests               # unit + integration tests
```
See `docs/RESULTS.md` (measured data & recommendation), `docs/INTEGRATION_API.md`, `docs/SECURITY.md`, `docs/STATUS.md`.
