@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK native
pushd "%~dp0" || exit /b 1
rem Start this first, then start both emulators and Cobra, Time Crisis 3, TC4, Ridge Racer V,
rem PS2 Time Crisis II / Time Crisis 3 (USA discs) or Gran Turismo 3 A-spec (USA 1.10)
rem or Silent Scope 2: Dark Silhouette (USA), the way you normally do.
rem PiNE.LINK hooks each game as it boots and runs the link once both are up.
rem Player 1's cabinet on PINE port 28011, player 2's on 28012 (change with
rem   START_NATIVE.cmd --slots 28011 28012). Cobra readers on by default; --no-readers for link only.
rem Time Crisis 3: tick "Link as 2P" on player 2's emulator.
rem Gran Turismo 3: Arcade Mode > i.LINK Battle on both consoles (28011 is console 1).
rem PS2 Time Crisis II / 3 can also be hooked later, at the title screen or menus.
rem Silent Scope 2: set Link ID Player1 on one console and Player2 on the other
rem   (Options > System Settings), then Linked Play on both.
if not defined PINE_COBRA_NATIVE_COMPLETION set "PINE_COBRA_NATIVE_COMPLETION=nonblocking"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 -m research.native_attach %*
) else (
  python -m research.native_attach %*
)
set "EXITCODE=%ERRORLEVEL%"
popd
echo.
pause
exit /b %EXITCODE%
