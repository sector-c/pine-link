@echo off
setlocal
echo Cobra EX bounded Windows link qualification
echo Use disposable emulator profiles only. Close other PINE clients.
choice /C YN /N /M "Confirm disposable test profiles [Y/N]? "
if errorlevel 2 exit /b 1
call "%~dp0..\..\Start.cmd" --cobra-windows-qualification --confirm-disposable --seconds 180 --slots 28011 28012
exit /b %ERRORLEVEL%
