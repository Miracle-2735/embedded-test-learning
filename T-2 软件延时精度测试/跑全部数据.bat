@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   T-2  Software Delay Accuracy Test  -  run all data
echo   parse .sr  -^>  summary table  -^>  redraw plots  -^>  export csv
echo ============================================================
echo.
py tools\run_all.py
echo.
echo ============================================================
echo   Done.  Press any key to close this window.
echo ============================================================
pause >nul
