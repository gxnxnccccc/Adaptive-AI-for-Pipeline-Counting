@echo off
title SPDS phone
rem SPDS phone: same as SPDS-live.bat, plus the web app is reachable from a phone on the same Wi-Fi.
rem Open it with the "SPDS phone" Desktop shortcut (make-shortcut.bat). The API stays on this PC; close this window to stop.
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (py -3 spds_live.py --phone) else (python spds_live.py --phone)
pause
