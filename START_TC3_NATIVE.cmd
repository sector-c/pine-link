@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK native - Time Crisis 3
pushd "%~dp0" || exit /b 1
rem Start this first, then start both emulators and Time Crisis 3 (JP, EX or US)
rem the way you normally do (elf=boot.elf or elf=TC3LOAD, any folder layout).
rem PiNE.LINK finds TC3 by its code in memory as it boots; it reads no game files.
rem Player 1's cabinet on PINE port 28011, player 2's on 28012 (change with
rem   START_TC3_NATIVE.cmd --slots 28011 28012). Tick "Link as 2P" on player 2's emulator.
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -m research.tc3.tc3_attach %*
) else (
  python -m research.tc3.tc3_attach %*
)
set "EXITCODE=%ERRORLEVEL%"
popd
echo.
pause
exit /b %EXITCODE%
