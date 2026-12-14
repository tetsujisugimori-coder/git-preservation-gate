@echo off
setlocal
if not exist "%~dp0EAM-22-Review-Center.html" (
  echo EAM-22-Review-Center.html was not found. Extract the entire ZIP and retry.
  pause
  exit /b 1
)
start "" "%~dp0EAM-22-Review-Center.html"
