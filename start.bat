@echo off
title Git Workflow Assistant
cd /d D:\1_Graduation_design\GitCMGhelper

:: ── 环境变量 ──────────────────────────────────────────────
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
set OPENAI_API_KEY=在这里填入你的APIKey
set OPENAI_BASE_URL=https://api.deepseek.com

:: ── 清除 Streamlit 缓存（避免模块更新后出现旧版本缓存问题）──
py -3.10 -m streamlit cache clear >nul 2>&1

:: ── 延迟2秒后打开浏览器（等 Streamlit 启动）──────────────
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://localhost:8501"

:: ── 启动 Streamlit ────────────────────────────────────────
echo Starting Git Workflow Assistant...
py -3.10 -m streamlit run interfaces/app.py --server.headless false

pause
