@echo off
setlocal
rem Native TC4 link. Uses the same remembered emulator and .acgame paths as the
rem other beta launchers (local-paths.json; falls back to the TC4 arcade entries).
rem A 1 ms native receive timeout lifts it from ~20 to ~32 FPS.
rem Set TC4_RX_TIMEOUT_MS=off to run without it.
if not defined TC4_RX_TIMEOUT_MS set "TC4_RX_TIMEOUT_MS=1"
if /i "%TC4_RX_TIMEOUT_MS%"=="off" set "TC4_RX_TIMEOUT_MS="
call "%~dp0run.cmd" TC4_NATIVE
exit /b %errorlevel%
