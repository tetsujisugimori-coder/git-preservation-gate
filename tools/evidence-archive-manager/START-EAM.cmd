@echo off
setlocal
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 (
    echo EAM requires Python 3.10 or later and the py launcher.
    pause
    exit /b 2
)
if "%~1"=="" (
    py -3 "%~dp0eam.py" --demo
) else (
    if "%~2"=="" (
        echo Drag the config and state folder paths as separate arguments or run with no arguments for the demo.
        exit /b 2
    )
    py -3 "%~dp0eam.py" --config "%~1" --state "%~2"
)
set "rc=%errorlevel%"
if not "%rc%"=="0" (
    echo See the EAM message above for details.
    pause
)
exit /b %rc%
