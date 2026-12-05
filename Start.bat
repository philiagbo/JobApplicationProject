@echo off
setlocal
title Job Helper
pushd "%~dp0"
if not exist "api\app.py" goto :notextracted

rem Python 3.9+: py launcher first (installed even if PATH was not ticked), then python. The Store stub fails the test.
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 <nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 <nul && set "PY=python"
if not defined PY goto :nopython

set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :makevenv
"%VPY%" -c "pass" >nul 2>&1 <nul
if errorlevel 1 rmdir /s /q ".venv"
if exist "%VPY%" goto :deps

:makevenv
echo Setting up Job Helper for the first time. This can take a few minutes.
%PY% -m venv .venv
if errorlevel 1 goto :venvfail

:deps
fc /b "api\requirements.txt" ".venv\requirements.done" >nul 2>&1
if not errorlevel 1 goto :run
echo Installing what Job Helper needs. Keep this window open.
"%VPY%" -m pip install --disable-pip-version-check -r "api\requirements.txt"
if errorlevel 1 goto :pipfail
copy /y "api\requirements.txt" ".venv\requirements.done" >nul

:run
set "JOBHELPER_OPEN=1"
echo.
echo Job Helper is starting. Your browser will open in a moment.
echo Close this window to stop Job Helper.
echo.
"%VPY%" api\app.py
if not errorlevel 1 exit /b 0
echo.
echo Job Helper stopped because of a problem. Read the message above.
echo If it mentions port 8765, another program is using it, or Job Helper is already open in another window.
goto :end

:nopython
start "" "https://www.python.org/downloads/release/python-31210/"
echo Python is not installed (Job Helper needs Python 3.9 or newer).
echo 1. In the web page that just opened, download the "Windows installer (64-bit)" for Python 3.12.
echo 2. Run it. On the first screen tick "Add python.exe to PATH", then click Install Now.
echo 3. When it finishes, double-click Start.bat again.
goto :end

:notextracted
echo Job Helper cannot find its files. Extract the whole zip first (right-click the zip, Extract All), then open Start.bat from the new folder.
goto :end

:venvfail
echo Could not set up Job Helper in this folder. Move the folder somewhere you can write to, like Documents, and try again.
goto :end

:pipfail
echo Could not install what Job Helper needs. Check your internet and try again.

:end
echo.
pause
exit /b 1
