@echo off
rem Double-click: copies new matches (YouTube link + half times) from data\schedule\linus_match.xlsx
rem into matches\persiba_2026-27.json and prints the Kaggle MATCHES lists for everything still "Not Yet".
rem Then push to GitHub (Kaggle downloads the project from main) and paste each list into the notebook.
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=".venv\Scripts\python.exe"
if exist "D:\Video-Bola-Analis\football.db" (
  %PY% "scripts\sync_schedule.py" --db "D:\Video-Bola-Analis\football.db" %*
) else (
  %PY% "scripts\sync_schedule.py" %*
)
echo.
pause
