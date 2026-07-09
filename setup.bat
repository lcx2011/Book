@echo off
REM Run this once after cloning: installs Python and Node dependencies.
REM Requires Python 3.9+ and Node 16+ to be on PATH.

echo === Installing Python dependencies ===
pip install -r requirements.txt
if errorlevel 1 (echo Python deps failed & pause & exit /b 1)

echo.
echo === Installing frontend dependencies ===
cd frontend
npm install
if errorlevel 1 (echo npm install failed & pause & exit /b 1)
npm run build
if errorlevel 1 (echo npm build failed & pause & exit /b 1)
cd ..

echo.
echo === Setup complete. Run start.bat to launch. ===
pause
