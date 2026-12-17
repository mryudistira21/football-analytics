@echo off
rem Double-click to open all the web tools (tagger, hub, replay, pressing) in your browser.
rem CPU only — no GPU, no analysis. Close this window (or Ctrl+C) to stop.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\serve_local.py" --open
) else (
  python "scripts\serve_local.py" --open
)
pause
