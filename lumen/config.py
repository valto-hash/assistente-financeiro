"""Configuração do Lumen. Tudo pode ser mudado por variáveis de ambiente (ou por um arquivo .env na pasta)."""
import os
import secrets
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _carregar_env():
    """Lê um arquivo .env simples (CHAVE=valor) sem depender de biblioteca."""
    arq = AQUI / ".env"
    if not arq.exists():
        return
    for linha in arq.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_carregar_env()

NOME = os.getenv("LUMEN_NOME", "Lumen")
PASTA_DADOS = Path(os.getenv("LUMEN_DADOS", str(Path.home() / ".lumen"))).expanduser()

# Motor: "ollama" (recomendado) ou "openai" para qualquer servidor local no formato da OpenAI
# (llama.cpp server, LM Studio, vLLM, LocalAI...). Nenhum precisa de chave de outra empresa.
MOTOR = os.getenv("LUMEN_MOTOR", "ollama").lower()
OLLAMA_URL = os.getenv("LUMEN_OLLAMA_URL", os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")).rstrip("/")
if not OLLAMA_URL.startswith("http"):
    OLLAMA_URL = "http://" + OLLAMA_URL
MOTOR_URL = os.getenv("LUMEN_MOTOR_URL", "http://127.0.0.1:8080/v1").rstrip("/")
MODELO = os.getenv("LUMEN_MODELO", "auto")
# Servidores no formato da OpenAI nem sempre chamam ferramentas direito (ex.: llama.cpp sem --jinja).
# Por padrão o Lumen usa o modo de ferramentas por texto com eles; ligue isto se o seu servidor suporta bem.
FERRAMENTAS_NATIVAS = os.getenv("LUMEN_FERRAMENTAS_NATIVAS", "0") == "1"

HOST = os.getenv("LUMEN_HOST", "127.0.0.1")
PORTA = int(os.getenv("LUMEN_PORTA", "7860"))
# Se o Lumen estiver atrás de um proxy (Caddy, Nginx, túnel), ligue isto: toda chamada passa a exigir a chave.
EXIGIR_CHAVE = os.getenv("LUMEN_EXIGIR_CHAVE", "0") == "1"

MAX_RODADAS_FERRAMENTAS = 6
# Onde ficam as ferramentas do computador: "local" (o Lumen roda no seu computador) ou "ponte" (o Lumen roda num
# servidor e o seu computador se conecta a ele com o programa ponte.py).
COMPUTADOR = os.getenv("LUMEN_COMPUTADOR", "local").lower()
TEMPO_LIMITE_CODIGO = 20  # segundos


def chave_api() -> str:
    """Chave do SEU Lumen, para outros projetos se conectarem. Criada na primeira vez e guardada na pasta de dados."""
    env = os.getenv("LUMEN_CHAVE_API")
    if env:
        return env
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    arq = PASTA_DADOS / "chave_api.txt"
    if arq.exists():
        k = arq.read_text(encoding="utf-8").strip()
        if k:
            return k
    k = "lumen-" + secrets.token_urlsafe(32)
    arq.write_text(k, encoding="utf-8")
    try:
        arq.chmod(0o600)
    except OSError:
        pass
    return k


def memoria_ram_gb() -> float:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (ValueError, OSError, AttributeError):
        pass
    try:  # Windows
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("t", ctypes.c_ulonglong)] + [
                (f"x{i}", ctypes.c_ulonglong) for i in range(6)
            ]

        m = M()
        m.l = ctypes.sizeof(M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.t / 1024**3
    except Exception:
        return 0.0


def memoria_gpu_gb() -> float:
    """Memória da placa de vídeo NVIDIA (0 se não houver). Modelo que cabe nela roda muito mais rápido e frio."""
    import shutil
    import subprocess

    if not shutil.which("nvidia-smi"):
        return 0.0
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5)
        return max(float(x) for x in r.stdout.split()) / 1024 if r.returncode == 0 and r.stdout.strip() else 0.0
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


# Modelos abertos sugeridos (Ollama), do mais leve ao mais forte.
# "ram": memória recomendada para rodar no processador; "gb": tamanho do modelo (precisa caber na placa de vídeo).
MODELOS_SUGERIDOS = [
    {"nome": "qwen3:4b", "ram": 6, "gb": 2.6, "ferramentas": True, "descricao": "Leve e rápido. Bom para computadores comuns e para o modo economia."},
    {"nome": "qwen3:8b", "ram": 10, "gb": 5.2, "ferramentas": True, "descricao": "Equilíbrio entre qualidade e velocidade. Usa bem as ferramentas."},
    {"nome": "qwen3:14b", "ram": 18, "gb": 9.3, "ferramentas": True, "descricao": "Mais inteligente; ótimo para código e raciocínio."},
    {"nome": "gpt-oss:20b", "ram": 20, "gb": 14, "ferramentas": True, "descricao": "Modelo aberto da OpenAI. Forte em raciocínio; ideal com placa de vídeo de 16 GB."},
    {"nome": "qwen3:30b", "ram": 24, "gb": 19, "ferramentas": True, "descricao": "Muito bom e rápido até sem placa de vídeo (só uma parte dele trabalha por vez)."},
    {"nome": "qwen3-coder:30b", "ram": 24, "gb": 19, "ferramentas": True, "descricao": "Especialista em programação: o melhor para o modo programador (projetos de código)."},
    {"nome": "qwen3:32b", "ram": 36, "gb": 20, "ferramentas": True, "descricao": "Um dos mais fortes. Precisa de placa de vídeo boa (24 GB) para ficar rápido."},
    {"nome": "gpt-oss:120b", "ram": 80, "gb": 65, "ferramentas": True, "descricao": "O mais forte da lista. Só para máquinas com muita memória ou placa de 80 GB."},
    {"nome": "gemma3:12b", "ram": 14, "gb": 8.1, "ferramentas": False, "descricao": "Entende imagens (fotos, prints). Não usa ferramentas: sem busca na web."},
]

# Ordem de preferência quando o modelo é "auto": o primeiro instalado que combinar.
PREFERENCIA = ["gpt-oss:120b", "qwen3:32b", "qwen3:30b", "gpt-oss:20b", "qwen3:14b", "qwen3:8b", "qwen3", "gpt-oss",
               "qwen2.5", "llama3.1", "mistral", "gemma3"]


def modelo_recomendado(economia: bool = False) -> dict:
    """Com placa de vídeo: o maior que cabe nela. Sem: pela memória, sem passar de um tamanho confortável."""
    ram, gpu = memoria_ram_gb(), memoria_gpu_gb()
    opcoes = [m for m in MODELOS_SUGERIDOS if m["ferramentas"]]
    melhor = opcoes[0]
    for m in opcoes:
        if gpu >= m["gb"] + 1.5 or (not gpu and ram >= m["ram"] and m["nome"] in ("qwen3:4b", "qwen3:8b", "qwen3:30b")):
            melhor = m
    if economia and not gpu:
        return opcoes[0]
    return melhor
