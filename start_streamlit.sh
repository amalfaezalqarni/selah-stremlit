#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
[ -d backend/.venv ] || python3 -m venv backend/.venv
PY="$PWD/backend/.venv/bin/python"
"$PY" -m pip install -q -r requirements.txt
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  echo "Created backend/.env - add your two API keys, then run this again."
  exit 0
fi
(cd backend && "$PY" -m selah setup)
exec "$PY" -m streamlit run streamlit_app.py --server.address 127.0.0.1
