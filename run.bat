@echo off
REM One-command start (Windows) for EcoCampus AI + Cisco Packet Tracer (packet-tracer\coder.pkt).
cd /d "%~dp0"

if not exist backend\.venv (
  python -m venv backend\.venv
  backend\.venv\Scripts\pip install -r backend\requirements.txt
)

if not exist frontend\dist (
  pushd frontend
  call npm install
  call npm run build
  popd
)

cd backend
echo Dashboard + API: http://localhost:8000   (API docs: http://localhost:8000/docs)
echo Open packet-tracer\coder.pkt in Cisco Packet Tracer to stream live room telemetry.
.venv\Scripts\uvicorn main:app --host 0.0.0.0 --port 8000
