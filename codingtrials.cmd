@echo off
setlocal
rem Windows entry point for machines without a separate Windows Python installation.
where.exe wsl.exe >nul 2>nul
if errorlevel 1 (
  echo CodingTrials needs a Linux controller. Install WSL or run on Linux. 1>&2
  exit /b 2
)
set "WSLENV=LEB_BASE_URL/u:LEB_API_KEY/u:LEB_TRANSPORT/u:LEB_MODEL/u:LEB_CONTEXT/u:LEB_QUANT/u:LEB_RUNTIME/u:LEB_HARDWARE/u:%WSLENV%"
if defined CODINGTRIALS_DISTRO (
  wsl.exe --distribution "%CODINGTRIALS_DISTRO%" --cd "%~dp0." --exec python3 -B codingtrials.py %*
) else (
  wsl.exe --cd "%~dp0." --exec python3 -B codingtrials.py %*
)
exit /b %errorlevel%
