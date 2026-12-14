@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem LEGACY: PiNE.READER test for PCSX2x6 before v0.3.0. On v0.3.0+ set each emulator's
rem Card Reader to Disabled first, or two readers answer the game. Use TEST_COBRA_LINK.cmd for link only.
title Cobra EX dual-cabinet test launcher

rem Local Windows Cobra EX test: PiNE.LINK first, then two independently
rem installed portable PCSX2x6 instances. Adjust defaults here if moved.
rem Environment overrides: COBRA_P1_EXE, COBRA_P2_EXE,
rem COBRA_P1_ACGAME, COBRA_P2_ACGAME, COBRA_GAMES_ROOT.
if not defined COBRA_P1_EXE set "COBRA_P1_EXE=C:\Games\Emulators\SYS2x6\pcsx2-qt.exe"
if not defined COBRA_P2_EXE set "COBRA_P2_EXE=C:\Games\Emulators\SYS2x6-P2\pcsx2-qt.exe"
if not defined COBRA_GAMES_ROOT set "COBRA_GAMES_ROOT=D:\Gaming\ROMs\ARCADE\SYS2X6"

rem Keep each original game manifest and its current SRAM/media settings.
if defined COBRA_P1_ACGAME goto :p1_chosen
set "COBRA_P1_ACGAME=%COBRA_GAMES_ROOT%\_ACGAME\NM00021-EX.acgame"
if exist "%COBRA_P1_ACGAME%" goto :p1_chosen
set "COBRA_P1_ACGAME=%COBRA_GAMES_ROOT%\NM00021-EX.acgame"
:p1_chosen
if defined COBRA_P2_ACGAME goto :p2_chosen
set "COBRA_P2_ACGAME=%COBRA_GAMES_ROOT%\Player2\NM00021-EX-2P.acgame"
if exist "%COBRA_P2_ACGAME%" goto :p2_chosen
set "COBRA_P2_ACGAME=%COBRA_GAMES_ROOT%\_ACGAME\NM00021-EX-2P.acgame"
if exist "%COBRA_P2_ACGAME%" goto :p2_chosen
set "COBRA_P2_ACGAME=%COBRA_GAMES_ROOT%\_ACGAME\Player2\NM00021-EX-2P.acgame"
if exist "%COBRA_P2_ACGAME%" goto :p2_chosen
set "COBRA_P2_ACGAME=%COBRA_GAMES_ROOT%\NM00021-EX-2P.acgame"
:p2_chosen

if not exist "%~dp0START_RELAY.cmd" goto :missing_pine
if not exist "%~dp0pine_link.py" goto :missing_pine
if not exist "%COBRA_P1_EXE%" goto :missing_p1_emu
if not exist "%COBRA_P2_EXE%" goto :missing_p2_emu
if not exist "%COBRA_P1_ACGAME%" goto :missing_p1_game
if not exist "%COBRA_P2_ACGAME%" goto :missing_p2_game
if /I "%COBRA_P1_EXE%"=="%COBRA_P2_EXE%" goto :shared_exe
if /I "%COBRA_P1_ACGAME%"=="%COBRA_P2_ACGAME%" goto :shared_game

rem Windows process generation must be fresh for the one-time Cobra arm.
rem Do not attach to an already-running PCSX2x6 process or reuse guest RAM.
tasklist /FI "IMAGENAME eq pcsx2-qt.exe" /NH 2>nul | find /I "pcsx2-qt.exe" >nul
if not errorlevel 1 goto :already_running
where py >nul 2>&1
if not errorlevel 1 goto :runtime_ok
where python >nul 2>&1
if errorlevel 1 goto :missing_python
:runtime_ok

for %%I in ("%COBRA_P1_EXE%") do set "COBRA_P1_DIR=%%~dpI"
for %%I in ("%COBRA_P2_EXE%") do set "COBRA_P2_DIR=%%~dpI"
echo Cobra EX: experimental Windows linked play, two readers and PNG printing.
echo PINE: PCB1 28011, PCB2 28012. Configure each PCSX2x6 port in advance.
echo PCB1 emulator: "%COBRA_P1_EXE%"
echo PCB1 game:     "%COBRA_P1_ACGAME%"
echo PCB2 emulator: "%COBRA_P2_EXE%"
echo PCB2 game:     "%COBRA_P2_ACGAME%"
echo.
echo Only use independent disposable EX cabinet SRAM, dongles and portable settings.
echo Close any other PiNE.LINK/PINE client. Do not reset or load savestates.
echo Fully close BOTH PCSX2x6 processes before attempting another session.
echo COMBINED: Keep native reader settings enabled and wait for both reader handshakes.
echo If CARD R/W LINK ERROR persists, capture the screen and evidence; do not skip it.
echo A persistent 13-byte packet is a startup clue, not permission to arm.
choice /C YN /N /M "Confirm disposable Cobra EX profiles and fresh cold boot [Y/N]? "
if errorlevel 2 exit /b 0

rem CHOICE returns ERRORLEVEL 1 for Y; START preserves that status on success.
rem Reset it before EACH asynchronous launch, or a successful START looks failed.
rem Start the hub asynchronously: START_RELAY.cmd intentionally runs until shutdown.
call :reset_errorlevel
start "PiNE.LINK Cobra EX" /D "%~dp0" "%~dp0START_RELAY.cmd" --cobra-windows-qualification --reader-auto --reader-capture-prints --reader-trace-cards --confirm-disposable --slots 28011 28012
if errorlevel 1 goto :pine_start_failed
rem Give the hub time to bind before cold-booting either cabinet.
timeout /T 2 /NOBREAK >nul

rem -portable overrides any shared default config path. Each installation
rem then uses its own settings, memory cards and PINE port configuration.
call :reset_errorlevel
start "Cobra EX PCB1" /D "%COBRA_P1_DIR%" "%COBRA_P1_EXE%" -portable -- "%COBRA_P1_ACGAME%"
if errorlevel 1 goto :p1_start_failed
call :reset_errorlevel
start "Cobra EX PCB2" /D "%COBRA_P2_DIR%" "%COBRA_P2_EXE%" -portable -- "%COBRA_P2_ACGAME%"
if errorlevel 1 goto :p2_start_failed

echo.
echo Started PiNE.LINK, then Cobra EX PCB1 and PCB2.
echo Watch the PiNE.LINK window for native LINK progress or fail-closed diagnostics.
echo Experimental Windows qualification. Session has no fixed time limit; close PiNE.LINK to stop.
exit /b 0

:missing_pine
echo ERROR: START_RELAY.cmd or pine_link.py is missing from "%~dp0".
goto :failed
:missing_p1_emu
echo ERROR: Player 1 PCSX2x6 not found: "%COBRA_P1_EXE%"
goto :failed
:missing_p2_emu
echo ERROR: Player 2 PCSX2x6 not found: "%COBRA_P2_EXE%"
goto :failed
:missing_p1_game
echo ERROR: Player 1 EX .acgame not found: "%COBRA_P1_ACGAME%"
goto :failed
:missing_p2_game
echo ERROR: Player 2 EX .acgame not found: "%COBRA_P2_ACGAME%"
echo Set COBRA_P2_ACGAME to its actual full path if you moved it.
goto :failed
:shared_exe
echo ERROR: Both players must use separate portable emulator installations.
goto :failed
:shared_game
echo ERROR: PCB1 and PCB2 must not use the same .acgame manifest.
goto :failed
:already_running
echo ERROR: PCSX2x6 is already running. Fully close both emulator processes first.
echo A PINE reconnection or game reset does not count as a fresh Cobra arm.
goto :failed
:missing_python
echo ERROR: Python 3 was not found on PATH.
goto :failed
:pine_start_failed
echo ERROR: Could not launch START_RELAY.cmd; no emulator was started.
goto :failed
:p1_start_failed
echo ERROR: PCB1 launch failed. Close PiNE.LINK before retrying.
goto :failed
:p2_start_failed
echo ERROR: PCB2 launch failed. Close PiNE.LINK and PCB1 before retrying.
:failed
echo.
pause
exit /b 1

:reset_errorlevel
rem START does not clear a prior nonzero ERRORLEVEL, even when successful.
exit /b 0
