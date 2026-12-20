@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start-pbl6.ps1"
if errorlevel 1 pause
