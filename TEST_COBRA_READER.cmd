@echo off
setlocal
echo Cobra virtual reader test
echo Use disposable emulator profiles only. Close other PINE clients.
choice /C YN /N /M "Confirm disposable test profiles [Y/N]? "
if errorlevel 2 exit /b 1
call "%~dp0Start.cmd" --reader-auto --reader-trace-cards --confirm-disposable --slots 28011
exit /b %ERRORLEVEL%
