"""Exemplo: usar o Lumen a partir de outro projeto seu, sem instalar nada (só a biblioteca padrão do Python).

Rodar:  python exemplos/conectar.py "Sua pergunta"
A chave é lida de ~/.lumen/chave_api.txt (ou da variável LUMEN_CHAVE_API).
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

URL = os.getenv("LUMEN_URL", "http://127.0.0.1:7860/v1")
CHAVE = os.getenv("LUMEN_CHAVE_API") or (Path.home() / ".lumen" / "chave_api.txt").read_text().strip()


def perguntar(texto: str, sistema: str | None = None, ferramentas: bool = True) -> str:
    """Manda uma pergunta ao Lumen e devolve a resposta em texto."""
    mensagens = ([{"role": "system", "content": sistema}] if sistema else []) + [{"role": "user", "content": texto}]
    corpo = {"model": "lumen", "messages": mensagens, "lumen": {"ferramentas": ferramentas}}
    pedido = urllib.request.Request(
        f"{URL}/chat/completions", data=json.dumps(corpo).encode(),
        headers={"Authorization": f"Bearer {CHAVE}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(pedido, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


if __name__ == "__main__":
    print(perguntar(" ".join(sys.argv[1:]) or "Diga olá em uma frase."))
