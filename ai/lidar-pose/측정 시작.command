#!/bin/zsh
set -eu
cd "${0:A:h}"

# Only reuse a USB receiver that can identify frames across process restarts.
if viewer_status=$(curl -fsS --max-time 2 http://127.0.0.1:8734/api/status 2>/dev/null); then
  if ! /usr/bin/python3 -c '
import json, sys
s = json.load(sys.stdin)
run_id = s.get("receiver_run_id")
usb_receiver = s.get("app") == "record3d-torso" and s.get("source") == "cable"
sys.exit(not (usb_receiver and isinstance(run_id, str) and run_id.strip()))
' <<< "$viewer_status" 2>/dev/null; then
    print -u2 '8734 포트에 이전 버전 또는 다른 모드의 수신기가 열려 있습니다. 기존 수신기를 실행한 터미널에서 Ctrl+C를 누른 뒤 이 파일을 다시 실행하세요.'
    exit 1
  fi
  open http://127.0.0.1:8734/
  exit 0
fi

if [[ ! -x .venv/bin/python ]]; then
  export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin"
  if ! command -v python3.12 >/dev/null; then
    print -u2 'Python 3.12를 설치한 뒤 다시 실행하세요. 설치 방법은 README.md에 있습니다.'
    exit 1
  fi
  python3.12 -m venv .venv
fi
if ! .venv/bin/python -c 'from importlib.metadata import version; [version(p) for p in ("mediapipe","pillow","numpy","opencv-contrib-python")]' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements.txt
fi
sh models/fetch.sh
exec .venv/bin/python viewer.py --open
