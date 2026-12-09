@echo off
setlocal
rem Native Cobra EX link. Default: non-blocking completion (full frame rate).
rem For an A/B run, set PINE_COBRA_NATIVE_COMPLETION=blocking or poll first.
if not defined PINE_COBRA_NATIVE_COMPLETION set "PINE_COBRA_NATIVE_COMPLETION=nonblocking"
echo Native completion: %PINE_COBRA_NATIVE_COMPLETION%
call "%~dp0run.cmd" COBRA_NATIVE_EX
exit /b %errorlevel%
