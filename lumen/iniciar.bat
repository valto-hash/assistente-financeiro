@echo off
rem Inicia o Lumen no Windows. Na primeira vez, cria um ambiente Python e instala o necessario.
cd /d "%~dp0"
if not exist .venv (
  echo Preparando o Lumen pela primeira vez, so demora agora...
  py -3 -m venv .venv || python -m venv .venv || (echo Instale o Python 3.10 ou mais novo em https://www.python.org/downloads/ & pause & exit /b 1)
  .venv\Scripts\pip install -q -r requirements.txt || (pause & exit /b 1)
)
where ollama >nul 2>nul || echo Aviso: o Ollama nao foi encontrado. Instale em https://ollama.com/download e abra-o.
start "" http://127.0.0.1:7860
.venv\Scripts\python app.py
pause
