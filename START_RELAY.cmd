@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK legacy relay
pushd "%~dp0" || goto :folder_error

rem Plain launch scans configured slots for supported beta games.
rem Explicit arguments retain their original CLI behavior.
set "PINE_DEFAULT_ARGS="
if "%~1"=="" set "PINE_DEFAULT_ARGS=--windows-normal"
if not exist "pine_link.py" goto :missing_script

where py >nul 2>&1
if not errorlevel 1 goto :using_py
where python >nul 2>&1
if not errorlevel 1 goto :using_python

echo ERROR: Python 3 was not found.
echo Install Python 3.10 or later and enable py or python on PATH.
set "EXITCODE=9009"
goto :finished

:using_py
py -3 "pine_link.py" %PINE_DEFAULT_ARGS% %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:using_python
python "pine_link.py" %PINE_DEFAULT_ARGS% %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:missing_script
echo ERROR: pine_link.py is missing from the PiNE.LINK folder.
set "EXITCODE=2"
goto :finished

:folder_error
echo ERROR: Cannot open the folder containing START_RELAY.cmd.
set "EXITCODE=2"
goto :failed_without_folder

:finished
popd

:failed_without_folder
if not "%EXITCODE%"=="0" (
    echo.
    echo PiNE.LINK exited with error code %EXITCODE%.
    echo Press any key to close this window.
    pause >nul
)
endlocal & exit /b %EXITCODE%
