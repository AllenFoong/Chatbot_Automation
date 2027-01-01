@echo off
if not exist "%~dp0files\b-connect.ps1" (
  echo Please extract the whole zip first: right-click the zip, Extract All.
  pause
  exit /b 1
)
where wt.exe >nul 2>nul
if errorlevel 1 (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\b-connect.ps1"
) else (
  start "" wt.exe powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\b-connect.ps1"
)
