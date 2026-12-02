@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK
pushd "%~dp0" || goto :folder_error

rem Start PiNE.LINK normally. Guest installation is never inferred from
rem discovery; an explicit [PiNE.GT3] enabled+disposable configuration
rem selects the owned Linux GT3 mode (not supported on Windows).
rem Forward any optional CLI arguments.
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
py -3 "pine_link.py" %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:using_python
python "pine_link.py" %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:missing_script
echo ERROR: pine_link.py is missing from the PiNE.LINK folder.
set "EXITCODE=2"
goto :finished

:folder_error
echo ERROR: Cannot open the folder containing Start.cmd.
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
