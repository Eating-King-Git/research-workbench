@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
chcp 65001 >nul
".venv\Scripts\python.exe" tools\setup_workspace.py restore
set "RC=%ERRORLEVEL%"
if not defined WORKBENCH_NO_PAUSE pause
exit /b %RC%
