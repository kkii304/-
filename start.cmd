@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Missing project virtual environment.
  echo Run: python -m venv .venv
  pause
  exit /b 1
)

if not exist ".env" copy ".env.example" ".env" >nul

echo Zhihui KnowledgeHub: http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

if errorlevel 1 pause

