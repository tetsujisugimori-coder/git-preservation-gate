@echo off
setlocal
if "%~1"=="" (
    py -3 "%~dp0eam.py" --demo
) else (
    if "%~2"=="" (
        echo Drag the config and state folder paths as separate arguments or run with no arguments for the demo.
        exit /b 2
    )
    py -3 "%~dp0eam.py" --config "%~1" --state "%~2"
)
if errorlevel 1 (
    echo EAM failed. Python 3.10+ with the py launcher is required.
    pause
    exit /b 1
)
