@echo off
REM Development mode: backend on :8756, Vite dev server on :5173 with HMR.
REM The pywebview window will point at the Vite dev server.

if exist .env (
    for /f "usebackq tokens=1,* delims==" %%A in (".env") do set %%A=%%B
)

start "Backend" cmd /c "python -m backend.main"
cd frontend
start "Frontend" cmd /c "npm run dev"
