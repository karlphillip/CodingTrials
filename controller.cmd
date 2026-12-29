@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Windows benchmark entry point for machines without a separate Windows Python installation.
where.exe wsl.exe >nul 2>nul
if errorlevel 1 (
  echo CodingTrials needs a Linux controller. Install WSL or run on Linux. 1>&2
  exit /b 2
)
rem WSL may turn an absent variable named in WSLENV into an empty override.
rem Pass only names to the helper. Values may contain shell metacharacters.
for %%V in (LEB_BASE_URL LEB_API_KEY LEB_MODEL LEB_TRANSPORT LEB_CONTEXT LEB_QUANT LEB_RUNTIME LEB_HARDWARE) do if defined %%V call :forward %%V
if not defined CODINGTRIALS_PYTHON set "CODINGTRIALS_PYTHON=python3"
if defined CODINGTRIALS_DISTRO (
  wsl.exe --distribution "%CODINGTRIALS_DISTRO%" --cd "%~dp0." --exec "%CODINGTRIALS_PYTHON%" -B -m controller %*
) else (
  wsl.exe --cd "%~dp0." --exec "%CODINGTRIALS_PYTHON%" -B -m controller %*
)
exit /b %errorlevel%

:forward
if defined WSLENV (
  set "WSLENV=%WSLENV%:%~1/u"
) else (
  set "WSLENV=%~1/u"
)
exit /b 0
