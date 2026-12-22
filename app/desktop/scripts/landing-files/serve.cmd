@echo off
cd /d "%~dp0"
echo.
echo gearless landing page
echo ---------------------
echo Local:  http://localhost:8000
echo.
echo To find the address for other devices on this network, run: ipconfig
echo Allow Python through Windows Firewall if prompted.
echo Press Ctrl+C to stop.
echo.
python -m http.server 8000 --bind 0.0.0.0
pause
