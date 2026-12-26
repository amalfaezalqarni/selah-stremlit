#!/usr/bin/env sh
# Starts SELAH on macOS or Linux. Safe to run again any time.
set -e
cd "$(dirname "$0")/backend"
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/python -m pip install -q -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created backend/.env - open it, add your two API keys, then run this again."
  exit 0
fi
./.venv/bin/python -m selah setup
echo "Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop."
exec ./.venv/bin/python -m selah serve
