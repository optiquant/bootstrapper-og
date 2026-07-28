@echo off
REM bootstrapper-og search engine starter (Windows)
REM
REM Double-click this file. The first run installs the search engine into
REM %LOCALAPPDATA%\bootstrapper-og (needs Python 3.11+ and takes a few
REM minutes); later runs start in seconds. Keep the window open while
REM searching; close it to stop. Nothing leaves your computer.
REM
REM If Windows warns about an unrecognised file: choose "More info" then
REM "Run anyway" the first time.
setlocal EnableExtensions
title bootstrapper-og search engine

set "APP=%LOCALAPPDATA%\bootstrapper-og"
set "VENV=%APP%\venv"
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
  echo   then run this file again.
  start https://www.python.org/downloads/
  pause
  exit /b 1
)

if not exist "%VENV%\Scripts\bootstrapper-search.exe" (
  echo.
  echo   First-time setup: installing the search engine - a few minutes...
  echo.
  %PY% -m venv "%VENV%" || goto :fail
  "%VENV%\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
  "%VENV%\Scripts\python.exe" -m pip install "%PKG%" || goto :fail
)

echo.
echo   Search engine running at http://127.0.0.1:8011
echo   Go back to the web page - it connects automatically.
echo   Keep this window open while searching; close it to stop.
echo.
"%VENV%\Scripts\bootstrapper-search.exe"
pause
exit /b 0

:fail
echo.
echo   Setup failed. Check your internet connection and run this file again.
pause
exit /b 1
