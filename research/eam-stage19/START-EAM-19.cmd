@echo off
setlocal
if not exist "%~dp0EAM-19-Review-Center.html" (
  echo Extract the entire ZIP before opening this file.
  exit /b 1
)
rem This launches only the read-only local HTML in the default browser.
start "" "%~dp0EAM-19-Review-Center.html"
