@echo off
setlocal EnableExtensions
title PiNE.LINK - Cobra EX two-cabinet link play
pushd "%~dp0" || goto :folder_error

echo ======================================================
echo  PiNE.LINK - Cobra EX two-cabinet link play
echo ======================================================
echo.
echo Use TWO separate PCSX2x6 portable data folders; set PINE ports 28011 and 28012. Cold-boot Cobra EX in both.
echo This is an EXPERIMENTAL test. Use disposable emulator profiles.
echo Do NOT use PCSX2 Reset or savestates while the test is active.
echo Keep this window open to see status and errors.
echo.
if not exist "pine_link.py" goto :missing_script

where py >nul 2>&1
if not errorlevel 1 goto :using_py
where python >nul 2>&1
if not errorlevel 1 goto :using_python
echo ERROR: Python 3 was not found. Install Python 3 and enable the launcher or PATH.
set "EXITCODE=9009"
goto :finished

:using_py
py -3 pine_link.py --cobra-windows-qualification --confirm-disposable --seconds 180 --slots 28011 28012
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:using_python
python pine_link.py --cobra-windows-qualification --confirm-disposable --seconds 180 --slots 28011 28012
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:missing_script
echo ERROR: pine_link.py was not found next to this CMD file.
set "EXITCODE=2"
goto :finished

:folder_error
echo ERROR: Unable to open the PiNE.LINK folder.
set "EXITCODE=2"
goto :pause_only

:finished
echo.
echo PiNE.LINK exited with code %EXITCODE%.
echo The test window will stay open until you press a key.
popd

:pause_only
pause >nul
endlocal & exit /b %EXITCODE%
