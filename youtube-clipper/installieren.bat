@echo off
title YouTube-Clipper - Installation
echo.
echo === YouTube-Clipper wird eingerichtet ===
echo.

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

set PY=
where py >nul 2>nul && set PY=py
if not defined PY (
  python --version >nul 2>nul && set PY=python
)
if not defined PY (
  echo Python fehlt - wird installiert ...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo Python wurde installiert. Bitte dieses Fenster SCHLIESSEN
  echo und installieren.bat noch einmal starten.
  pause
  exit /b
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo ffmpeg fehlt - wird installiert ...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
  if errorlevel 1 (
    echo.
    echo ffmpeg konnte nicht installiert werden. Bitte die Meldung oben ansehen.
    pause
    exit /b 1
  )
  echo ffmpeg wurde installiert.
)

echo Jetzt kommen die Python-Pakete ...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo.
  echo FEHLER bei der Installation der Pakete. Bitte die Meldung oben ansehen.
  pause
  exit /b 1
)
echo.
echo === Fertig! Jetzt clips_erstellen.bat starten. ===
pause
