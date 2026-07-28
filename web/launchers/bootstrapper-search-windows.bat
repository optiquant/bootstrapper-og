@echo off
REM bootstrapper-og search engine starter (Windows)
REM
REM Double-click this file. The first run installs the search engine into
REM %USERPROFILE%\.bootstrapper-og (needs Python 3.11+ and takes a few
REM minutes); later runs start in seconds. Keep the window open while
REM searching; close it to stop. Nothing leaves your computer.
REM
REM No administrator rights are required: everything is installed inside
REM your own user folder.
REM
REM If Windows warns about an unrecognised file: choose "More info" then
REM "Run anyway" the first time.
setlocal EnableExtensions
title bootstrapper-og search engine

REM Install under the user profile, NOT %LOCALAPPDATA%. Python installed from
REM the Microsoft Store redirects AppData\Local writes into a private sandbox
REM (...\Packages\PythonSoftwareFoundation.Python...\LocalCache\...), so a venv
REM created there is invisible at the path we asked for. The profile root is
REM not virtualized, and needs no admin rights.
set "APP=%USERPROFILE%\.bootstrapper-og"
if defined BOOTSTRAPPER_HOME set "APP=%BOOTSTRAPPER_HOME%"
set "VENV=%APP%\venv"
set "VPY=%VENV%\Scripts\python.exe"
set "PKG=bootstrapper-og[api] @ https://github.com/optiquant/bootstrapper-og/archive/refs/heads/main.zip"

set "PY="
py -3.13 -c "" >nul 2>nul && set "PY=py -3.13"
if not defined PY py -3.12 -c "" >nul 2>nul && set "PY=py -3.12"
if not defined PY py -3.11 -c "" >nul 2>nul && set "PY=py -3.11"
if not defined PY py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "PY=python"
if not defined PY (
  echo.
  echo   Python 3.11 or newer is required and was not found.
  echo   Opening the download page - install it, tick "Add python.exe to PATH",
  echo   then run this file again. No admin rights are needed.
  start https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

REM Reuse an existing install only if it is complete and importable.
if not exist "%VPY%" goto :setup
"%VPY%" -c "import bootstrapper.service.local" >nul 2>nul
if errorlevel 1 goto :setup
goto :run

:setup
echo.
echo   First-time setup: installing the search engine - a few minutes...
echo   Installing into: %VENV%
echo.
%PY% -m venv "%VENV%"
if not exist "%VPY%" goto :failvenv
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check >nul 2>nul
"%VPY%" -m pip install --disable-pip-version-check "%PKG%"
if errorlevel 1 goto :failinstall
"%VPY%" -c "import bootstrapper.service.local" >nul 2>nul
if errorlevel 1 goto :failimport

:run
echo.
echo   Search engine running at http://127.0.0.1:8011
echo   Go back to the web page - it connects automatically.
echo   Keep this window open while searching; close it to stop.
echo.
"%VPY%" -m bootstrapper.service.local
echo.
echo   The search engine has stopped.
pause
exit /b 0

:failvenv
echo.
echo   Setup could not create its environment at:
echo     %VENV%
echo.
echo   This usually means Python came from the Microsoft Store, which
echo   redirects some folders. Either fix works, and neither needs admin:
echo.
echo     1. Install Python from python.org (tick "Add python.exe to PATH"),
echo        then run this file again; or
echo     2. Choose another folder - open PowerShell and run:
echo          $env:BOOTSTRAPPER_HOME = "$HOME\bootstrapper-engine"
echo          ^& "%~f0"
echo.
pause
exit /b 1

:failinstall
echo.
echo   Could not download and install the search engine.
echo   The environment was created, so this is usually the network:
echo   check your internet connection (or your work proxy / VPN) and
echo   run this file again.
echo.
pause
exit /b 1

:failimport
echo.
echo   The install finished but the engine could not be loaded.
echo   Delete this folder and run the file again for a clean install:
echo     %APP%
echo.
pause
exit /b 1
