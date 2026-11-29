@echo off
REM Run GPU dependency installer from any directory.
setlocal
cd /d "%~dp0..\.."
echo Repo root: %CD%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_gpu_deps.ps1" %*
PAUSE
