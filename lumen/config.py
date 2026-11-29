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


# Modelos abertos sugeridos (Ollama), do mais leve ao mais forte. "ram" é a memória mínima recomendada.
MODELOS_SUGERIDOS = [
    {"nome": "qwen3:4b", "ram": 6, "ferramentas": True, "descricao": "Leve e rápido. Bom para computadores comuns."},
    {"nome": "qwen3:8b", "ram": 10, "ferramentas": True, "descricao": "Equilíbrio entre qualidade e velocidade. Usa bem as ferramentas."},
    {"nome": "qwen3:14b", "ram": 18, "ferramentas": True, "descricao": "Mais inteligente; ótimo para código e raciocínio."},
    {"nome": "qwen3:30b", "ram": 24, "ferramentas": True, "descricao": "Muito bom e surpreendentemente rápido (só parte dele trabalha por vez)."},
    {"nome": "qwen3:32b", "ram": 36, "ferramentas": True, "descricao": "O mais forte desta lista. Precisa de placa de vídeo boa ou muita memória."},
    {"nome": "gemma3:12b", "ram": 14, "ferramentas": False, "descricao": "Entende imagens (fotos, prints). Não usa ferramentas: sem busca na web."},
]

# Ordem de preferência quando o modelo é "auto": o primeiro instalado que combinar.
PREFERENCIA = ["qwen3:32b", "qwen3:30b", "qwen3:14b", "qwen3:8b", "qwen3", "qwen2.5", "llama3.1", "mistral", "gemma3"]


def modelo_recomendado() -> dict:
    ram = memoria_ram_gb()
    melhor = MODELOS_SUGERIDOS[0]
    for m in MODELOS_SUGERIDOS:
        if m["ferramentas"] and ram >= m["ram"]:
            melhor = m
    return melhor
