@echo off
cd /d "%~dp0"
where winget >nul 2>nul || (echo winget not found. Install "App Installer" from Microsoft Store. & goto end)
python -c "import sys; sys.exit(sys.version_info<(3,10))" >nul 2>nul || winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
where pdftoppm >nul 2>nul || winget install -e --id oschwartz10612.Poppler --accept-source-agreements --accept-package-agreements
for /f "delims=" %%p in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%%p"
python build.py || (echo BUILD FAILED. Close this window and run build.bat again. & goto end)
explorer dist
:end
pause
