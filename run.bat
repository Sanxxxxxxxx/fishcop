@echo off
rem FishCop launcher - keep this file ASCII-only for cmd compatibility
cd /d "%~dp0"

set "INSTALLED=%LOCALAPPDATA%\Programs\FishCop\FishCop.exe"
if exist "%INSTALLED%" (
  start "" "%INSTALLED%"
  exit /b 0
)

if exist "%~dp0FishCop\FishCop.exe" (
  start "" "%~dp0FishCop\FishCop.exe"
  exit /b 0
)

if exist "%~dp0runtime\python\pythonw.exe" (
  start "" "%~dp0runtime\python\pythonw.exe" "%~dp0run.py"
  exit /b 0
)

where pythonw.exe >nul 2>nul
if not errorlevel 1 (
  start "" pythonw.exe "%~dp0run.py"
  exit /b 0
)

where py.exe >nul 2>nul
if not errorlevel 1 (
  start "" py -3 "%~dp0run.py"
  exit /b 0
)

set "DSHPY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe"
if exist "%DSHPY%" (
  start "" "%DSHPY%" "%~dp0run.py"
  exit /b 0
)

echo.
echo   [FishCop] not installed and no Python runtime found.
echo   Run build_exe.bat to build and install it.
echo.
pause
