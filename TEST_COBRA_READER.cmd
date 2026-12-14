@echo off
setlocal
rem LEGACY: PiNE.READER test for PCSX2x6 before v0.3.0. On v0.3.0+ set each emulator's
rem Card Reader to Disabled first, or two readers answer the game. Use TEST_COBRA_LINK.cmd for link only.
echo Cobra virtual card reader, writer and PNG printer test
echo Use disposable emulator profiles only. Close other PINE clients.
choice /C YN /N /M "Confirm disposable test profiles [Y/N]? "
if errorlevel 2 exit /b 1
call "%~dp0START_RELAY.cmd" --reader-auto --reader-trace-cards --reader-capture-prints --confirm-disposable --slots 28011
exit /b %ERRORLEVEL%
