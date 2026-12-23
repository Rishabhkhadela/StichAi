@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3.12 -I scripts\verify_install.py
set "status=%errorlevel%"
popd
if not "%status%"=="0" echo Verification failed. Keep the report and review the last stage.
pause
exit /b %status%
