@echo off
setlocal
pushd "%~dp0.." || exit /b 2
where py >nul 2>&1
if errorlevel 1 goto python
py -3 -m research.tc4.automatic_windows %*
goto done
:python
python -m research.tc4.automatic_windows %*
:done
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" pause
exit /b %rc%
