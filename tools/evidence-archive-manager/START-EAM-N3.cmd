@echo off
setlocal
py -3 "%~dp0catalog.py" %*
if errorlevel 1 (
    echo Check Python 3.10+ and the py launcher.
    pause
    exit /b 1
)
