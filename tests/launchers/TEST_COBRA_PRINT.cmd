@echo off
setlocal
echo Cobra reader and PNG print test
echo Use disposable emulator profiles only. Close other PINE clients.
choice /C YN /N /M "Confirm disposable test profiles [Y/N]? "
if errorlevel 2 exit /b 1
call "%~dp0..\..\Start.cmd" --reader-auto --reader-capture-prints --confirm-disposable --slots 28011
exit /b %ERRORLEVEL%
