@echo off
title YouTube-Clipper
set PYTHONUTF8=1

rem ==== Hier deinen Video-Ordner eintragen (wird benutzt, wenn du nichts draufziehst) ====
set "VIDEO_ORDNER=C:\Users\49163\Dropbox\PC\Desktop\Homeeins\gta"

rem ==== Einstellungen ====
rem   --clips 5        wie viele Clips pro Video
rem   --mode auto      auto / action (Gameplay, nach Lautstaerke) / sprache (nach Gesagtem)
rem   --layout blur    blur (ganzes Bild + unscharfer Rand) / crop (Mitte ausschneiden)
rem   --gpu            NVIDIA-Grafikkarte benutzen (viel schneller)
set "OPTIONEN=--clips 5 --mode auto --layout blur"

set PY=python
where py >nul 2>nul && set PY=py

if "%~1"=="" (
  echo Keine Datei draufgezogen - nehme den Ordner:
  echo %VIDEO_ORDNER%
  %PY% "%~dp0clipper.py" "%VIDEO_ORDNER%" %OPTIONEN%
) else (
  %PY% "%~dp0clipper.py" %* %OPTIONEN%
)
echo.
echo Die Clips liegen im Ordner: %~dp0clips
pause
