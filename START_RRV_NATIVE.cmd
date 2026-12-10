@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK native - Ridge Racer V
pushd "%~dp0" || exit /b 1
rem Start this first, then start both emulators and Ridge Racer V the way you
rem normally do (elf=START or elf=boot.elf, any folder layout). PiNE.LINK finds
rem RRV by its code in memory as it boots; it reads no game files.
rem Player 1's cabinet on PINE port 28011, player 2's on 28012 (change with
rem   START_RRV_NATIVE.cmd --slots 28011 28012).
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -m research.rrv.rrv_attach %*
) else (
  python -m research.rrv.rrv_attach %*
)
set "EXITCODE=%ERRORLEVEL%"
popd
echo.
pause
exit /b %EXITCODE%
