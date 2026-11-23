@echo off
setlocal
cd /d "%~dp0"
set "PIOPY=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if not exist "%PIOPY%" (
  echo ERROR: Khong tim thay Python cua PlatformIO. Mo VS Code va cai PlatformIO truoc.
  pause
  exit /b 1
)
"%PIOPY%" "%~dp0trien_khai_pc.py" --nap esp32
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo ERROR: Tac vu chua hoan tat. Gui dong loi trong cua so nay.
pause
exit /b %RESULT%
