@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   Biobot 3 - local corrective RAG tutor
echo ============================================

if not exist ".venv\Scripts\python.exe" (
    echo [setup] Creating virtual environment...
    py -3 -m venv .venv || goto :error
)

if not exist ".venv\Scripts\biobot.exe" (
    echo [setup] Installing requirements...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :error
    ".venv\Scripts\python.exe" -m pip install -e ".[dev]" || goto :error
)

if not exist ".env" (
    echo [setup] Creating .env from .env.example
    copy /y ".env.example" ".env" >nul
)

REM ---- check Ollama is reachable ----
set "OLLAMA_OK="
for %%H in (http://localhost:11434 http://127.0.0.1:11434) do (
    if not defined OLLAMA_OK (
        curl -s -o nul -w "" "%%H/api/tags" >nul 2>&1 && set "OLLAMA_OK=1"
    )
)
if not defined OLLAMA_OK (
    echo.
    echo [warning] Ollama does not appear to be running on port 11434.
    echo          Install/start it from https://ollama.com, then run:
    echo              ollama pull qwen2.5:14b
    echo          The web app will start, but answers will fail until Ollama is up.
    echo.
)

REM ---- create data folders (safe to run repeatedly) ----
".venv\Scripts\biobot.exe" init

echo.
echo Starting the web app. Open http://127.0.0.1:8000 in your browser.
echo Press Ctrl+C here to stop it.
echo.
".venv\Scripts\biobot.exe" serve
goto :eof

:error
echo.
echo [error] Setup failed. See the messages above.
exit /b 1
