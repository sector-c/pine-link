@echo off
rem Compatibility alias: native is now the default launcher.
call "%~dp0Start.cmd" %*
exit /b %ERRORLEVEL%
