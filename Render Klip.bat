@echo off
rem Drag a ...render.json (Tagger: Clips -> Laptop render) onto this file.
rem It cuts every clip from your match videos at full quality, freezes on each drawing,
rem and saves one MP4 next to the job file. Needs ffmpeg (winget install ffmpeg).
cd /d "%~dp0"
set PY=python
if exist ".venv\Scripts\python.exe" set PY=".venv\Scripts\python.exe"
if "%~1"=="" (
  echo Drag a .render.json file onto "Render Klip.bat".
  pause
  exit /b 1
)
%PY% "scripts\render_clips.py" "%~1" %2 %3 %4 %5
echo.
pause
