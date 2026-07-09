@echo off
REM Start the app (production mode — uses pre-built frontend/dist).
REM Run setup.bat first if you haven't already.
REM Set DEEPSEEK_API_KEY in the environment or a .env file before running.

if exist .env (
    for /f "usebackq tokens=1,* delims==" %%A in (".env") do set %%A=%%B
)

python -m backend.main
