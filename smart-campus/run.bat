@echo off
REM One-command start (Windows). Works offline once dependencies are installed.
REM   run.bat         -> server + dashboard on http://localhost:8000
REM   run.bat demo    -> same, plus the fake sensor in a second window
cd /d "%~dp0"

if not exist backend\.venv (
  python -m venv backend\.venv
  backend\.venv\Scripts\pip install -r backend\requirements.txt
)
if not exist backend\data\replay_sample.csv backend\.venv\Scripts\python backend\gen_replay.py

if not exist frontend\dist (
  pushd frontend
  call npm install
  call npm run build
  popd
)

if "%1"=="demo" start "fake sensor" cmd /k "cd /d %~dp0backend && .venv\Scripts\python fake_sensor.py"

cd backend
echo Dashboard + API: http://localhost:8000   (API docs: http://localhost:8000/docs)
.venv\Scripts\uvicorn main:app --host 0.0.0.0 --port 8000
