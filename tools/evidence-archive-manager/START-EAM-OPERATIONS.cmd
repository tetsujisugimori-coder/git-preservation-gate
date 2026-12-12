@echo off
setlocal
cd /d "%~dp0"
set "EAM_OPS_VIEW=%TEMP%\EAM-operations-%RANDOM%-%RANDOM%.html"
where py >nul 2>&1
if errorlevel 1 (
    python operations.py ops-example.json "%EAM_OPS_VIEW%" --as-of 2026-12-12
) else (
    py -3 operations.py ops-example.json "%EAM_OPS_VIEW%" --as-of 2026-12-12
)
if errorlevel 1 (
    echo EAM HTML generation failed. Python 3.11 or later is required.
    pause
    exit /b 1
)
start "" "%EAM_OPS_VIEW%"
