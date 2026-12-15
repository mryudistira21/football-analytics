@echo off
rem Double-click to download a whole round of match videos into "Pekan N" folders.
rem Uses the project's own Python venv so yt-dlp is available.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found at .venv
  echo Create it first:  py -3.10 -m venv .venv  ^&^&  .\.venv\Scripts\Activate.ps1  ^&^&  pip install -U "yt-dlp[default]"
  pause
  exit /b 1
)
set /p ROUND=Pekan berapa yang mau diunduh (contoh 8, atau 8,9, atau all)?
set /p GROUP=Grup (A/B/C) atau kosongkan untuk semua:
set OUTARG=
set /p OUTDIR=Folder simpan (Enter = folder video default; contoh G:\My Drive\Analisis Video Bola):
if not "%OUTDIR%"=="" set OUTARG=--out "%OUTDIR%"
set GRPARG=
if not "%GROUP%"=="" set GRPARG=--group %GROUP%
".venv\Scripts\python.exe" "scripts\download_round.py" %ROUND% %GRPARG% %OUTARG%
echo.
echo Selesai. Tiap "Pekan N" folder bisa langsung dipindah ke Drive "Analisis Video Bola".
pause
