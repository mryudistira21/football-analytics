@echo off
rem Recompute the Track B report numbers (phases of play, line height, speed zones, per-30 rates)
rem for every match you already tracked. Reads the tracking from each bundle zip without unzipping.
rem Looks in runs\, Downloads and the football-video folder next to the project (subfolders too).
rem Another folder: Refresh Laporan.bat --inbox "D:\path\to\bundles"
rem No GPU, no Kaggle. Then rebuilds the Hub data.
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=".venv\Scripts\python.exe"
set VID=
if exist "..\football-video" set VID=--inbox "..\football-video"
%PY% "scripts\refresh_reports.py" --all --inbox "%USERPROFILE%\Downloads" %VID% %*
if errorlevel 1 (
  echo.
  echo Nothing refreshed - see the messages above.
  pause
  exit /b 1
)
%PY% "scripts\rebuild_all.py"
echo.
echo Done. Reopen the Hub ^(Lihat Web.bat^) or ask Claude to update the Hub artifact.
pause
