@echo off
setlocal
set "UPDATER_PYTHON=%~dp0.venv\Scripts\python.exe"

if not exist "%UPDATER_PYTHON%" (
    where py.exe >nul 2>&1
    if errorlevel 1 (
        python -m venv "%~dp0.venv"
    ) else (
        py -3.13 -c "import sys" >nul 2>&1
        if errorlevel 1 (
            py -3 -m venv "%~dp0.venv"
        ) else (
            py -3.13 -m venv "%~dp0.venv"
        )
    )
    if errorlevel 1 goto setup_failed
)

"%UPDATER_PYTHON%" -E -s -B -c "import cryptography, lz4" >nul 2>&1
if errorlevel 1 (
    echo Setting up the updater for the first run...
    "%UPDATER_PYTHON%" -m pip --quiet --disable-pip-version-check install -r "%~dp0requirements.txt"
    if errorlevel 1 goto setup_failed
)

"%UPDATER_PYTHON%" -E -s -B "%~dp0rebase.py" %*
set "igo_exit=%errorlevel%"
pause
exit /b %igo_exit%

:setup_failed
echo Setup failed. Use CDInternalUpdater.exe, or install 64-bit Python 3.13,
echo extract the source ZIP into a fresh folder, and run Rebase.cmd again.
pause
exit /b 1
