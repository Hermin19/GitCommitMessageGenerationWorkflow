@echo off
title Git Workflow Assistant
echo ========================================
echo  Git Workflow Assistant - Starting...
echo ========================================
echo.

:: ── 切换到脚本所在目录（无论从哪里双击都能正确定位）──────
cd /d "%~dp0"
echo [1/4] Working directory: %CD%

:: ── 环境变量 ────────────────────────────────────────────
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
set OPENAI_API_KEY=在这里填入你的APIKey
set OPENAI_BASE_URL=https://api.deepseek.com

:: ── 检查 Python ─────────────────────────────────────────
echo [2/4] Checking Python...
py -3.10 --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] py -3.10 not found. Trying python...
    python --version >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python not found. Please install Python 3.10+
        pause
        exit /b 1
    )
    set PYTHON_CMD=python
) else (
    set PYTHON_CMD=py -3.10
)
echo [OK] Python found.

:: ── 检查 Streamlit ──────────────────────────────────────
echo [3/4] Checking Streamlit...
%PYTHON_CMD% -m streamlit --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Streamlit not found. Installing...
    %PYTHON_CMD% -m pip install streamlit -i https://pypi.tuna.tsinghua.edu.cn/simple/
)
echo [OK] Streamlit ready.

:: ── 清除缓存 ────────────────────────────────────────────
echo [4/4] Clearing Streamlit cache...
%PYTHON_CMD% -m streamlit cache clear >nul 2>&1

:: ── 延迟 3 秒后打开浏览器 ───────────────────────────────
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:8501"

:: ── 启动 Streamlit ──────────────────────────────────────
echo.
echo ========================================
echo  Open browser: http://localhost:8501
echo  Press Ctrl+C to stop the server
echo ========================================
echo.
%PYTHON_CMD% -m streamlit run interfaces/app.py --server.headless false

echo.
echo [INFO] Server stopped.
pause
