@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Instalando o Zaza Assistente ===

if exist venv\Scripts\python.exe (
  venv\Scripts\python -c "import sys; sys.exit(0 if sys.version_info[:2] in [(3,11),(3,12),(3,13)] else 1)" && goto pacotes
  rmdir /s /q venv
)

rem As pecas de IA ainda nao rodam no Python 3.14/3.15. Procura um 3.12, 3.11 ou 3.13.
set "PY="
for %%V in (3.12 3.11 3.13) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if defined PY (
  echo Usando Python: %PY%
  %PY% -m venv venv || goto erro
  goto pacotes
)

echo Nao achei Python 3.12 no PC. Baixando um so pro assistente (nao mexe no seu Python)...
python -m pip install --upgrade uv || goto erro
python -m uv venv --python 3.12 --seed venv || goto erro

:pacotes
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install -r requirements.txt || goto erro
echo.
echo === Pecas da placa de video (NVIDIA). Se falhar, ele usa o processador. ===
venv\Scripts\python -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" || echo (sem placa, tudo bem)
echo.
venv\Scripts\python -c "import openwakeword.utils as u; u.download_models(['nenhum'], target_directory='modelos')" || goto erro
venv\Scripts\python -c "import openwakeword, faster_whisper, sounddevice, edge_tts, webview, pystray; print('Tudo instalado certinho.')" || goto erro
venv\Scripts\python criar_atalho.py
echo Pronto! Abra pelo atalho "Zaza Assistente" na area de trabalho.
pause
exit /b 0

:erro
echo.
echo Deu erro instalando. Manda print.
pause
exit /b 1
