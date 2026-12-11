#!/usr/bin/env bash
# One-command start (Mac/Linux). Works offline once dependencies are installed.
#   ./run.sh          -> server + dashboard on http://localhost:8000
#   ./run.sh demo     -> same, plus the fake sensor (no Packet Tracer needed)
set -e
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -r backend/requirements.txt
fi
[ -f backend/data/replay_sample.csv ] || backend/.venv/bin/python backend/gen_replay.py

if [ ! -d frontend/dist ]; then
  (cd frontend && npm install && npm run build)
fi

if [ "$1" = "demo" ]; then
  (cd backend && .venv/bin/python fake_sensor.py) &
  trap 'kill %1 2>/dev/null' EXIT
fi

cd backend
echo "Dashboard + API: http://localhost:8000   (API docs: http://localhost:8000/docs)"
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
