#!/bin/sh
# Inicia o Lumen no Linux ou no Mac. Na primeira vez, cria um ambiente Python e instala o necessário.
cd "$(dirname "$0")" || exit 1
if [ ! -d .venv ]; then
  echo "Preparando o Lumen pela primeira vez (só demora agora)..."
  python3 -m venv .venv || { echo "Instale o Python 3.10 ou mais novo: https://www.python.org/downloads/"; exit 1; }
  .venv/bin/pip install -q -r requirements.txt || exit 1
fi
if ! command -v ollama >/dev/null 2>&1 && [ "${LUMEN_MOTOR:-ollama}" = "ollama" ]; then
  echo "Aviso: o Ollama não foi encontrado. Instale em https://ollama.com/download e abra-o."
fi
URL="http://${LUMEN_HOST:-127.0.0.1}:${LUMEN_PORTA:-7860}"
( sleep 2; (xdg-open "$URL" || open "$URL") >/dev/null 2>&1 ) &
exec .venv/bin/python app.py
