@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-FFIX3DVR.ps1" %*
if errorlevel 1 echo Installation failed. Review the error above.
pause
