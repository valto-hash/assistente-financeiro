"""Ponte do Lumen: deixa o Lumen que roda em OUTRA máquina (um computador velho em casa, por exemplo) cuidar
deste computador — achar arquivos, abrir programas, notificações — sem pesar nele.

Uso (só precisa do Python, nada para instalar):
    python ponte.py --servidor http://IP-DO-OUTRO-COMPUTADOR:7860 --chave SUA_CHAVE

Opções:
    --pastas ~/Documentos,~/Downloads   pastas que o Lumen pode usar (padrão: sua pasta pessoal)
    --somente-leitura                   ele só olha e lê; não muda nada neste computador

Como fica seguro:
- Nada é aberto neste computador para a rede: é a ponte que busca os pedidos no servidor.
- As ações que mudam algo já foram aprovadas por você na tela ou no Telegram antes de chegar aqui.
- As pastas permitidas e o modo somente leitura são decididos AQUI, não no servidor.
- Pedidos com mais de 90 segundos são ignorados: nada aprovado acontece horas depois.
"""
import argparse
import json
import platform
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import computador as pc  # noqa: E402

VALIDADE = 90


class Ponte:
    def __init__(self, servidor: str, chave: str, pastas: list[str], somente_leitura: bool = False):
        self.servidor = servidor.rstrip("/")
        self.chave = chave
        self.pastas = pastas
        self.somente_leitura = somente_leitura

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None, tempo: float = 40) -> dict:
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(f"{self.servidor}{caminho}", data=dados, method=metodo, headers={
            "Authorization": f"Bearer {self.chave}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=tempo) as r:
            return json.loads(r.read().decode() or "{}")

    def ola(self):
        return self._pedir("POST", "/api/ponte/ola", {
            "sistema": pc.sistema(), "pasta": str(Path.home()), "nome": socket.gethostname(),
            "somente_leitura": self.somente_leitura,
            "pastas": ", ".join(str(p) for p in pc.raizes(self.pastas)),
        }, tempo=15)

    def executar(self, pedido: dict) -> str:
        if time.time() - float(pedido.get("criado", 0)) > VALIDADE:
            return "Pedido antigo demais; ignorado pela ponte."
        return pc.executar_ferramenta(str(pedido.get("ferramenta", "")), pedido.get("argumentos") or {},
                                      self.pastas, self.somente_leitura)

    def uma_volta(self, espera: float = 25) -> int:
        self.ola()
        pedidos = self._pedir("GET", f"/api/ponte/pedidos?espera={espera}", tempo=espera + 15).get("pedidos", [])
        for p in pedidos:
            resultado = self.executar(p)
            print(f"  {time.strftime('%H:%M:%S')} {p.get('ferramenta')}: {resultado.splitlines()[0][:90] if resultado else ''}")
            self._pedir("POST", "/api/ponte/resultado", {"id": p.get("id"), "resultado": resultado}, tempo=30)
        return len(pedidos)

    def rodar(self):
        espera_erro = 2
        print(f"Ponte do Lumen ligada: {pc.sistema()} → {self.servidor}")
        print(f"Pastas permitidas: {', '.join(str(p) for p in pc.raizes(self.pastas))}"
              + (" (somente leitura)" if self.somente_leitura else ""))
        print("Deixe esta janela aberta. Para desligar, feche-a ou aperte Ctrl+C.\n")
        while True:
            try:
                self.uma_volta()
                espera_erro = 2
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    sys.exit("A chave está errada. Copie a chave em Ajustes → Conectar projetos.")
                if e.code == 409:
                    sys.exit("O Lumen do servidor não está no modo ponte. Lá, coloque LUMEN_COMPUTADOR=ponte no .env e reinicie.")
                print(f"Servidor respondeu {e.code}; tentando de novo em {espera_erro}s.")
                time.sleep(espera_erro)
                espera_erro = min(espera_erro * 2, 60)
            except (urllib.error.URLError, OSError, ValueError) as e:
                print(f"Sem conexão com o servidor ({e}); tentando de novo em {espera_erro}s.")
                time.sleep(espera_erro)
                espera_erro = min(espera_erro * 2, 60)


def main():
    ap = argparse.ArgumentParser(description="Conecta este computador a um Lumen que roda em outra máquina.")
    ap.add_argument("--servidor", required=True, help="endereço do Lumen, ex.: http://192.168.0.50:7860")
    ap.add_argument("--chave", required=True, help="a chave do Lumen (Ajustes → Conectar projetos)")
    ap.add_argument("--pastas", default="", help="pastas permitidas, separadas por vírgula (padrão: pasta pessoal)")
    ap.add_argument("--somente-leitura", action="store_true", help="não deixa mudar nada neste computador")
    a = ap.parse_args()
    pastas = [p.strip() for p in a.pastas.split(",") if p.strip()]
    if platform.system() == "Windows":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    try:
        Ponte(a.servidor, a.chave, pastas, a.somente_leitura).rodar()
    except KeyboardInterrupt:
        print("\nPonte desligada.")


if __name__ == "__main__":
    main()
