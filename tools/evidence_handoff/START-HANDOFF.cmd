@echo off
setlocal
cd /d "%~dp0..\.."
py -3 -m tools.evidence_handoff.handoff demo
set "rc=%errorlevel%"
pause
exit /b %rc%
