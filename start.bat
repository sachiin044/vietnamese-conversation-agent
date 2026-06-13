@REM @echo off
@REM :: ═══════════════════════════════════════════════════════════
@REM :: Vietnamese Phone-Call Chatbot — Windows Startup Script
@REM :: Launches all three services in separate Command Prompt
@REM :: windows: Rasa Core, Rasa Action Server, FastAPI Gateway.
@REM :: ═══════════════════════════════════════════════════════════

@REM echo.
@REM echo  ╔══════════════════════════════════════════════╗
@REM echo  ║   Vietnamese Phone-Call Chatbot Launcher     ║
@REM echo  ╚══════════════════════════════════════════════╝
@REM echo.

@REM :: ── Check venv exists ───────────────────────────────────
@REM if not exist "venv\Scripts\activate.bat" (
@REM     echo [ERROR] Virtual environment not found.
@REM     echo         Please run setup first:
@REM     echo           python -m venv venv
@REM     echo           venv\Scripts\activate
@REM     echo           pip install -r requirements.txt
@REM     pause
@REM     exit /b 1
@REM )

@REM :: ── Check .env exists ────────────────────────────────────
@REM if not exist ".env" (
@REM     echo [WARNING] .env file not found.
@REM     echo           Copying from .env.example ...
@REM     copy .env.example .env
@REM     echo           Please edit .env and add your OPENAI_API_KEY!
@REM     echo.
@REM     pause
@REM )

@REM echo [1/3] Starting Rasa Action Server on port 5055...
@REM start "Rasa Action Server" cmd /k "set PYTHONUTF8=1 && set PYTHONIOENCODING=utf-8 && set SQLALCHEMY_SILENCE_UBER_WARNING=1 && venv\Scripts\activate && cd rasa && ..\venv\Scripts\rasa.exe run actions --port 5055"

@REM echo Waiting 5 seconds for action server to start...
@REM timeout /t 5 /nobreak > nul

@REM echo [2/3] Starting Rasa Core Server on port 5005...
@REM start "Rasa Core Server" cmd /k "set PYTHONUTF8=1 && set PYTHONIOENCODING=utf-8 && set SQLALCHEMY_SILENCE_UBER_WARNING=1 && venv\Scripts\activate && cd rasa && ..\venv\Scripts\rasa.exe run --enable-api --cors * --port 5005 --endpoints endpoints.yml"

@REM echo Waiting 8 seconds for Rasa to load model...
@REM timeout /t 8 /nobreak > nul

@REM echo [3/3] Starting FastAPI Gateway on port 8000...
@REM start "FastAPI Gateway" cmd /k "set PYTHONUTF8=1 && set PYTHONIOENCODING=utf-8 && venv\Scripts\activate && venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"

@REM echo.
@REM echo  ══════════════════════════════════════════════
@REM echo  ✓  All services started!
@REM echo  ══════════════════════════════════════════════
@REM echo.
@REM echo  Open your browser at:  http://localhost:8000
@REM echo.
@REM echo  Service ports:
@REM echo    Rasa Core:           http://localhost:5005
@REM echo    Rasa Action Server:  http://localhost:5055
@REM echo    FastAPI Gateway:     http://localhost:8000
@REM echo.
@REM echo  Press any key to open the chatbot in your browser...
@REM pause > nul
@REM start http://localhost:8000


@echo off
setlocal

:: ═══════════════════════════════════════════════════════════
:: Vietnamese Phone-Call Chatbot — Windows Startup Script
:: Launches:
::   1. Rasa Action Server
::   2. Rasa Core Server
::   3. FastAPI Gateway
:: ═══════════════════════════════════════════════════════════

echo.
echo  ╔══════════════════════════════════════════════╗
echo  ║   Vietnamese Phone-Call Chatbot Launcher    ║
echo  ╚══════════════════════════════════════════════╝
echo.

:: ── Move to script directory ─────────────────────────────
cd /d "%~dp0"

:: ── Check venv exists ────────────────────────────────────
if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found.
    echo.
    echo Run:
    echo   python -m venv venv
    echo   venv\Scripts\pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

:: ── Check .env exists ────────────────────────────────────
if not exist ".env" (
    echo [WARNING] .env file not found.
    echo Copying from .env.example ...
    copy .env.example .env > nul

    echo.
    echo Please edit .env and add your OPENAI_API_KEY
    echo.
    pause
)

:: ─────────────────────────────────────────────────────────
:: Environment variables
:: ─────────────────────────────────────────────────────────

set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set SQLALCHEMY_SILENCE_UBER_WARNING=1

:: ── Start Rasa Action Server ────────────────────────────

echo [1/3] Starting Rasa Action Server on port 5055...

start "Rasa Action Server" cmd /k ^
"cd /d "%CD%\rasa" && ^
..\venv\Scripts\rasa.exe run actions --port 5055"

echo Waiting 5 seconds...
timeout /t 5 /nobreak > nul

:: ── Start Rasa Core Server ──────────────────────────────

echo [2/3] Starting Rasa Core Server on port 5005...

start "Rasa Core Server" cmd /k ^
"cd /d "%CD%\rasa" && ^
..\venv\Scripts\rasa.exe run --enable-api --cors * --port 5005 --endpoints endpoints.yml"

echo Waiting 8 seconds...
timeout /t 8 /nobreak > nul

:: ── Start FastAPI Gateway ───────────────────────────────

echo [3/3] Starting FastAPI Gateway on port 8000...

start "FastAPI Gateway" cmd /k ^
"cd /d "%CD%" && ^
venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"

:: ─────────────────────────────────────────────────────────

echo.
echo  ══════════════════════════════════════════════
echo  ✓ All services started successfully!
echo  ══════════════════════════════════════════════
echo.
echo  FastAPI Gateway:     http://localhost:8000
echo  Rasa Core Server:    http://localhost:5005
echo  Action Server:       http://localhost:5055
echo.

pause
start http://localhost:8000