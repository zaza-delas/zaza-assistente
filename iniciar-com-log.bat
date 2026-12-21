@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Zaza Assistente (com log)
venv\Scripts\python ui.py
pause
