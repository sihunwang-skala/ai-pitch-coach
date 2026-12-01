#!/bin/zsh
set -eu
cd "${0:A:h}"

# Reopen the existing USB session without losing its calibration.
if curl -fsS --max-time 2 http://127.0.0.1:8734/api/status 2>/dev/null |
  /usr/bin/python3 -c 'import json,sys; s=json.load(sys.stdin); sys.exit(s.get("app") != "record3d-torso" or s.get("source") != "cable")' 2>/dev/null; then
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
