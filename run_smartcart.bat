@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if not errorlevel 1 (
    py -3.12 --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON=py -3.12"
    ) else (
        set "PYTHON=py -3"
    )
) else (
    set "PYTHON=python"
)

%PYTHON% --version >nul 2>&1
if errorlevel 1 (
    echo Python was not found. Install Python 3.12 or later and try again.
    pause
    exit /b 1
)

%PYTHON% -c "import sys; raise SystemExit(sys.version_info < (3, 12))" >nul 2>&1
if errorlevel 1 (
    echo SmartCart requires Python 3.12 or later.
    pause
    exit /b 1
)

%PYTHON% -c "import flask, waitress" >nul 2>&1
if errorlevel 1 (
    echo Installing SmartCart dependencies...
    %PYTHON% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Dependency installation failed.
        pause
        exit /b 1
    )
)

echo Starting SmartCart. Open http://127.0.0.1:8080 in your browser.
%PYTHON% app.py
endlocal
