@echo off
cd /d "%~dp0"
venv\Scripts\python -c "import numpy, openwakeword, faster_whisper, sounddevice, edge_tts, webview, pystray" >nul 2>&1
if errorlevel 1 (
  echo Faltam pecas. Abrindo o instalador...
  call instalar.bat
)
start "" venv\Scripts\pythonw.exe ui.py
