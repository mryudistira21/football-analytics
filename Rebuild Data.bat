@echo off
rem Double-click to rebuild all hub/site data from the source JSON (no GPU).
rem Edit matches\persiba_2026-27.json, data\clubs.json or the standings snapshot
rem in scripts\update_hub_r8.py first, then run this.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "scripts\rebuild_all.py"
) else (
  python "scripts\rebuild_all.py"
)
echo.
echo Done. Open the hub locally with "Lihat Web.bat", or republish the artifact.
pause
