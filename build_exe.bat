@echo off
rem Build a portable folder build and install it for the current user - ASCII only
cd /d "%~dp0"
set "DEST=%LOCALAPPDATA%\Programs\FishCop"

echo [1/4] checking PyInstaller ...
python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo       not installed, installing ...
  python -m pip install --upgrade pyinstaller
  if errorlevel 1 goto :fail
)

echo [2/4] building ...
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name FishCop ^
  --icon "assets\icon.ico" ^
  --add-data "games.json;." ^
  --add-data "assets;assets" ^
  --hidden-import "PIL._tkinter_finder" ^
  --exclude-module numpy ^
  --exclude-module pandas ^
  run.py
if errorlevel 1 goto :fail

echo [3/4] installing to %DEST% ...
if exist "%DEST%" rmdir /s /q "%DEST%"
xcopy "dist\FishCop" "%DEST%\" /e /i /q /y >nul
if errorlevel 1 goto :fail

echo [4/4] refreshing desktop shortcut ...
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\shortcut.ps1"
echo done: %DEST%\FishCop.exe
pause
exit /b 0

:fail
echo.
echo Build failed, see the errors above.
pause
exit /b 1
