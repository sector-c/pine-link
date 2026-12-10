@echo off
setlocal
rem Native TC4 link. Uses the same remembered emulator and .acgame paths as the
rem other beta launchers (local-paths.json; falls back to the TC4 arcade entries).
rem Default: the non-blocking completion build (about 60 FPS while linked).
rem Set TC4_RPC_COMPLETION=poll for the older build; it gets a 1 ms receive
rem timeout by default (about 20 to 32 FPS). TC4_RX_TIMEOUT_MS=off disables it.
if not defined TC4_RPC_COMPLETION set "TC4_RPC_COMPLETION=nonblocking"
if /i not "%TC4_RPC_COMPLETION%"=="nonblocking" if not defined TC4_RX_TIMEOUT_MS set "TC4_RX_TIMEOUT_MS=1"
if /i "%TC4_RX_TIMEOUT_MS%"=="off" set "TC4_RX_TIMEOUT_MS="
call "%~dp0run.cmd" TC4_NATIVE
exit /b %errorlevel%
