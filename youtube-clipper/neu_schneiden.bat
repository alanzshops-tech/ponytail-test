@echo off
title YouTube-Clipper - neu schneiden
set PYTHONUTF8=1
if not exist "%~dp0clipper.py" (
  echo.
  echo FEHLER: clipper.py liegt nicht neben dieser Datei.
  echo Du hast die Datei wahrscheinlich direkt in der ZIP geoeffnet.
  echo Bitte: Rechtsklick auf die ZIP - "Alle extrahieren..." - dann im
  echo entpackten Ordner youtube-clipper die .bat-Datei starten.
  echo.
  pause
  exit /b 1
)

set PY=python
where py >nul 2>nul && set PY=py
if "%~1"=="" (
  echo Zieh eine clips.json auf diese Datei, nachdem du die Zeiten geaendert hast.
  pause
  exit /b
)
%PY% "%~dp0clipper.py" --render "%~1"
pause
