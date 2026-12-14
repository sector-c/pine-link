@echo off
setlocal EnableExtensions DisableDelayedExpansion
title PiNE.LINK
pushd "%~dp0" || goto :folder_error

rem Cobra cards/printing: use the PCSX2x6 v0.3.0+ built-in reader.
rem --readers opts into legacy PiNE.READER; disable the emulator reader first.
rem Native is the default. Use START_RELAY.cmd for legacy hub options.
rem Start PiNE.LINK before booting the emulators. Default ports: 28011 / 28012.
if not defined PINE_COBRA_NATIVE_COMPLETION set "PINE_COBRA_NATIVE_COMPLETION=nonblocking"
if not exist "research\native_attach.py" goto :missing_script

where py >nul 2>&1
if not errorlevel 1 goto :using_py
where python >nul 2>&1
if not errorlevel 1 goto :using_python

echo ERROR: Python 3 was not found.
echo Install Python 3.10 or later and enable py or python on PATH.
set "EXITCODE=9009"
goto :finished

:using_py
py -3 -m research.native_attach %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:using_python
python -m research.native_attach %*
set "EXITCODE=%ERRORLEVEL%"
goto :finished

:missing_script
echo ERROR: research\native_attach.py is missing from the PiNE.LINK folder.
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
