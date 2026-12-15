@echo off
REM Q-TRUST: first run creates the virtual environment, then starts the server.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
echo Open http://127.0.0.1:5000 in your browser. Press Ctrl+C to stop.
.venv\Scripts\waitress-serve --host=127.0.0.1 --port=5000 app:app
