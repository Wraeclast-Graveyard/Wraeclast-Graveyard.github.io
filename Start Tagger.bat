@echo off
title Wraeclast Graveyard Tagger
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 tagger\graveyard_tagger.py
) else (
  python tagger\graveyard_tagger.py
)
echo.
echo The tagger has stopped. If you saw an error above, copy it to Claude.
pause
