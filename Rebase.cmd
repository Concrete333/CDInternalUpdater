@echo off
setlocal
set "UPDATER_PYTHON=%~dp0.venv\Scripts\python.exe"

where git.exe >nul 2>&1
if errorlevel 1 (
    echo Install Git for Windows and add it to PATH. See README.md.
    goto failed
)

if not exist "%UPDATER_PYTHON%" (
    where py.exe >nul 2>&1
    if errorlevel 1 (
        python -m venv "%~dp0.venv"
    ) else (
        py -3 -m venv "%~dp0.venv"
    )
    if errorlevel 1 goto setup_failed
)

"%UPDATER_PYTHON%" -E -s -B -c "import cryptography, lz4" >nul 2>&1
if errorlevel 1 (
    "%UPDATER_PYTHON%" -m pip --disable-pip-version-check install -r "%~dp0requirements.txt"
    if errorlevel 1 goto setup_failed
)

"%UPDATER_PYTHON%" -E -s -B "%~dp0rebase.py" %*
set "igo_exit=%errorlevel%"
pause
exit /b %igo_exit%

:setup_failed
echo Setup failed. Check that Python 3.11 or newer is installed and try again.
:failed
pause
exit /b 1
