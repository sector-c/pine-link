@echo off
setlocal
rem Native TC4 link. A 1 ms native receive timeout lifts it from ~20 to ~32 FPS.
rem Set TC4_RX_TIMEOUT_MS=off to run without it.
if not defined TC4_RX_TIMEOUT_MS set "TC4_RX_TIMEOUT_MS=1"
if /i "%TC4_RX_TIMEOUT_MS%"=="off" set "TC4_RX_TIMEOUT_MS="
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
