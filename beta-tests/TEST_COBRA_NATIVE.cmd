@echo off
setlocal
cd /d "%~dp0.."
python -m research.cobra_native_windows %*
set RESULT=%ERRORLEVEL%
if not "%RESULT%"=="0" echo Cobra native trial stopped with exit code %RESULT%. Check events.jsonl.
exit /b %RESULT%
