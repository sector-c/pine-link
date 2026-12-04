@echo off
setlocal
where py >nul 2>&1
if errorlevel 1 goto python
py -3 "%~dp0launch_pair.py" "%~1"
goto done
:python
python "%~dp0launch_pair.py" "%~1"
:done
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
