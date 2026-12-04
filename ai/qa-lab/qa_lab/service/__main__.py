"""Start the team-server app:  QA_TOKEN=... OPENAI_API_KEY=... python -m qa_lab.service
One process only (talks live in memory). http="h11" matters: the backend's Java client asks to upgrade plain http to HTTP/2, and
uvicorn's default parser then loses the request body (reproduced with java.net.http on 2026-12-01: every POST arrived empty)."""
from __future__ import annotations
import os
import uvicorn
from .app import MAX_WS_MESSAGE

def main():
    uvicorn.run("qa_lab.service.app:app", host=os.environ.get("QA_HOST", "127.0.0.1"), port=int(os.environ.get("QA_PORT", "8080")), http="h11", ws="websockets",
                ws_max_size=MAX_WS_MESSAGE, ws_max_queue=4,
                workers=1, log_level="info", access_log=False)

if __name__ == "__main__": main()
