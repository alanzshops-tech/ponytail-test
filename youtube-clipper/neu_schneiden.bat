@echo off
title YouTube-Clipper - neu schneiden
set PYTHONUTF8=1
set PY=python
where py >nul 2>nul && set PY=py
if "%~1"=="" (
  echo Zieh eine clips.json auf diese Datei, nachdem du die Zeiten geaendert hast.
  pause
  exit /b
)
%PY% "%~dp0clipper.py" --render "%~1"
pause
