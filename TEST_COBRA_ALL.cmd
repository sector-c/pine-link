@echo off
setlocal
echo Cobra EX dual-cabinet link + independent readers + PNG printing (Windows experimental)
echo Use two independent, disposable Cobra EX PCSX2x6 profiles.
echo PINE ports: cabinet 1 = 28011, cabinet 2 = 28012.
echo Start PiNE.LINK before cold-booting both emulators.
echo Restart BOTH emulators after this session; never reset/load savestates during it.
echo Close all other PINE clients.
choice /C YN /N /M "Confirm disposable Cobra EX profiles [Y/N]? "
if errorlevel 2 exit /b 1
call "%~dp0Start.cmd" --cobra-windows-qualification --reader-auto --reader-capture-prints --reader-trace-cards --confirm-disposable --seconds 180 --slots 28011 28012
exit /b %ERRORLEVEL%
