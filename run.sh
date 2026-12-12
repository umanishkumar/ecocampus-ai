#!/usr/bin/env bash
# One-command start (Mac/Linux) for EcoCampus AI + Cisco Packet Tracer (packet-tracer/coder.pkt).
set -e
cd "$(dirname "$0")"

if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -r backend/requirements.txt
fi

if [ ! -d frontend/dist ]; then
  (cd frontend && npm install && npm run build)
fi

cd backend
echo "Dashboard + API: http://localhost:8000   (API docs: http://localhost:8000/docs)"
echo "Open packet-tracer/coder.pkt in Cisco Packet Tracer to stream live room telemetry."
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
