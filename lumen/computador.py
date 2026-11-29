"""Ferramentas para o Lumen cuidar do computador: arquivos, programas, comandos, informações e notificações.

Regras de segurança:
- Só mexe dentro das pastas permitidas (padrão: sua pasta pessoal).
- Nunca lê pastas de segredos (.ssh, chaves, a própria pasta do Lumen, senhas de navegadores).
- Tudo que MUDA algo (escrever, mover, abrir, rodar comando) passa pela aprovação, a menos que o modo autônomo esteja ligado.
"""
import datetime as dt
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
import webbrowser
from pathlib import Path

PROTEGIDAS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".lumen", ".password-store", "keychains",
              ".config/google-chrome", ".config/chromium", ".mozilla", "appdata/local/google/chrome/user data",
              "appdata/roaming/mozilla", "library/keychains", "library/cookies"}
ARQUIVOS_PROTEGIDOS = {".env", ".netrc", ".pgpass", ".git-credentials", "id_rsa", "id_ed25519", "chave_api.txt"}
PULAR_BUSCA = {"node_modules", ".git", "__pycache__", ".venv", "venv", "appdata", "library", ".cache", "$recycle.bin",
               "windows", "program files", "program files (x86)", ".local", ".npm", ".cargo", ".rustup"}
LIMITE_LEITURA = 40_000


class ErroCaminho(Exception):
    pass


def sistema() -> str:
    s = platform.system()
    if s == "Darwin":
        return f"macOS {platform.mac_ver()[0]}"
    if s == "Windows":
        return f"Windows {platform.release()}"
    return f"{s} {platform.release()}"


def _normal(t: str) -> str:
    return unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()


def raizes(pastas: list[str]) -> list[Path]:
    lista = [Path(p).expanduser().resolve() for p in pastas if p.strip()] or [Path.home().resolve()]
    return lista


def resolver(caminho: str, pastas: list[str]) -> Path:
    if not caminho or not str(caminho).strip():
        raise ErroCaminho("Informe um caminho.")
    p = Path(str(caminho).strip().strip('"')).expanduser()
    if not p.is_absolute():
        p = Path.home() / p
    p = p.resolve()
    if not any(p == r or r in p.parents for r in raizes(pastas)):
        permitidas = ", ".join(str(r) for r in raizes(pastas))
        raise ErroCaminho(f"Fora das pastas permitidas ({permitidas}). A pessoa pode liberar outras em Ajustes → Computador.")
    rel = _normal(str(p).replace("\\", "/"))
    for prot in PROTEGIDAS:
        if f"/{prot}/" in rel + "/":
            raise ErroCaminho("Essa pasta guarda senhas ou chaves e é protegida.")
    if p.name.lower() in ARQUIVOS_PROTEGIDOS:
        raise ErroCaminho("Esse arquivo guarda senhas ou chaves e é protegido.")
    return p


def _tamanho(n: float) -> str:
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024
    return str(n)


def listar_pasta(caminho: str, pastas: list[str]) -> str:
    p = resolver(caminho or "~", pastas)
    if not p.exists():
        return f"A pasta {p} não existe. Use procurar_arquivos para achar pelo nome, ou liste a pasta pessoal (~)."
    if not p.is_dir():
        return f"{p} é um arquivo, não uma pasta. Use ler_arquivo para ler."
    itens = []
    try:
        entradas = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    except PermissionError:
        return "Sem permissão para ver essa pasta."
    for e in entradas[:300]:
        try:
            st = e.stat()
            quando = dt.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")
            itens.append(f"📁 {e.name}/" if e.is_dir() else f"📄 {e.name}  ({_tamanho(st.st_size)}, {quando})")
        except OSError:
            continue
    extra = f"\n... e mais {len(entradas) - 300} itens" if len(entradas) > 300 else ""
    return f"Conteúdo de {p} ({len(entradas)} itens):\n" + "\n".join(itens) + extra if itens else f"{p} está vazia."


def ler_arquivo(caminho: str, pastas: list[str], ler_pdf=None) -> str:
    p = resolver(caminho, pastas)
    if not p.is_file():
        return f"Não achei o arquivo {p}. Use procurar_arquivos com uma palavra do nome para achar onde ele está."
    if p.stat().st_size > 50 * 1024 * 1024:
        return "Arquivo grande demais para ler (mais de 50 MB)."
    dados = p.read_bytes()
    if p.suffix.lower() == ".pdf" and ler_pdf:
        texto = ler_pdf(dados)
    elif b"\x00" in dados[:4096]:
        return f"{p.name} é um arquivo binário ({_tamanho(len(dados))}); não dá para ler como texto."
    else:
        texto = dados.decode("utf-8", "replace")
    if len(texto) > LIMITE_LEITURA:
        texto = texto[:LIMITE_LEITURA] + f"\n\n[... cortado: o arquivo tem {len(texto)} caracteres]"
    return f"Arquivo {p}:\n\n{texto}"


def procurar_arquivos(termo: str, pasta: str, pastas: list[str], limite: int = 40, tempo: float = 8.0) -> str:
    base = resolver(pasta or "~", pastas)
    nota = ""
    if not base.is_dir():  # modelos às vezes chutam uma pasta que não existe: procura em tudo que é permitido
        nota = f"(A pasta {base} não existe; procurei em {raizes(pastas)[0]}.)\n"
        base = raizes(pastas)[0]
    alvo = _normal(termo.strip())
    if not alvo:
        return "Diga o que procurar."
    import fnmatch

    curinga = any(c in alvo for c in "*?")
    achados, inicio = [], time.monotonic()
    for raiz, dirs, arqs in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in PULAR_BUSCA]
        for nome in dirs + arqs:
            n = _normal(nome)
            if (fnmatch.fnmatch(n, alvo) if curinga else alvo in n):
                caminho = Path(raiz) / nome
                achados.append(str(caminho) + ("/" if caminho.is_dir() else ""))
                if len(achados) >= limite:
                    break
        if len(achados) >= limite or time.monotonic() - inicio > tempo:
            break
    if not achados:
        return f"{nota}Nada com '{termo}' no nome em {base}."
    return f"{nota}Encontrei {len(achados)} item(ns) em {base}:\n" + "\n".join(achados)


def escrever_arquivo(caminho: str, conteudo: str, modo: str, pastas: list[str]) -> str:
    p = resolver(caminho, pastas)
    if p.exists() and p.is_dir():
        return f"{p} é uma pasta."
    if modo == "criar" and p.exists():
        return f"{p} já existe. Use modo 'substituir' ou 'acrescentar'."
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a" if modo == "acrescentar" else "w", encoding="utf-8") as f:
        f.write(conteudo)
    return f"Salvo em {p} ({len(conteudo)} caracteres)."


def mover(origem: str, destino: str, pastas: list[str]) -> str:
    a, b = resolver(origem, pastas), resolver(destino, pastas)
    if not a.exists():
        return f"Não achei {a}."
    if b.is_dir():
        b = b / a.name
    if b.exists():
        return f"Já existe {b}. Nada foi movido."
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(a), str(b))
    return f"Movido: {a} → {b}"


def criar_pasta(caminho: str, pastas: list[str]) -> str:
    p = resolver(caminho, pastas)
    p.mkdir(parents=True, exist_ok=True)
    return f"Pasta pronta: {p}"


def abrir(alvo: str, pastas: list[str]) -> str:
    alvo = (alvo or "").strip()
    if alvo.startswith(("http://", "https://")):
        webbrowser.open(alvo)
        return f"Abri {alvo} no navegador."
    so = platform.system()
    caminho = None
    try:
        caminho = resolver(alvo, pastas)
        if not caminho.exists():
            caminho = None
    except ErroCaminho:
        caminho = None
    try:
        if caminho:
            if so == "Windows":
                os.startfile(str(caminho))  # type: ignore[attr-defined]
            elif so == "Darwin":
                subprocess.Popen(["open", str(caminho)])
            else:
                subprocess.Popen(["xdg-open", str(caminho)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Abri {caminho}."
        # programa pelo nome
        if so == "Darwin":
            r = subprocess.run(["open", "-a", alvo], capture_output=True, text=True)
            return f"Abri o programa {alvo}." if r.returncode == 0 else f"Não achei o programa '{alvo}'."
        if so == "Windows":
            subprocess.Popen(f'start "" "{alvo}"', shell=True)
            return f"Pedi ao Windows para abrir '{alvo}'."
        exe = shutil.which(alvo) or shutil.which(alvo.lower())
        if not exe:
            return f"Não achei o programa '{alvo}'."
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return f"Abri o programa {alvo}."
    except OSError as e:
        return f"Não consegui abrir: {e}"


def executar_comando(comando: str, tempo_limite: int = 60) -> str:
    try:
        r = subprocess.run(comando, shell=True, cwd=str(Path.home()), capture_output=True, timeout=tempo_limite,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return f"O comando passou de {tempo_limite} segundos e foi interrompido."
    saida = (r.stdout + r.stderr).decode("utf-8", "replace")
    if len(saida) > 10_000:
        saida = saida[:10_000] + "\n[... saída cortada]"
    return f"(terminou com status {r.returncode})\n{saida}" if saida.strip() else f"(sem saída; status {r.returncode})"


def _memoria() -> tuple[float, float] | None:
    try:
        import psutil  # opcional

        m = psutil.virtual_memory()
        return m.total, m.available
    except ImportError:
        pass
    try:
        info = dict(l.split(":", 1) for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l)
        kb = lambda k: float(info[k].split()[0]) * 1024  # noqa: E731
        return kb("MemTotal"), kb("MemAvailable")
    except (OSError, KeyError, ValueError):
        return None


def _bateria() -> str:
    try:
        import psutil

        b = psutil.sensors_battery()
        if b:
            return f"{b.percent:.0f}% ({'carregando' if b.power_plugged else 'na bateria'})"
    except (ImportError, AttributeError):
        pass
    for d in Path("/sys/class/power_supply").glob("BAT*"):
        try:
            return f"{(d / 'capacity').read_text().strip()}% ({(d / 'status').read_text().strip().lower()})"
        except OSError:
            pass
    return "sem bateria ou não detectada"


def info_sistema() -> str:
    linhas = [f"Sistema: {sistema()} ({platform.machine()})", f"Nome do computador: {socket.gethostname()}",
              f"Processadores: {os.cpu_count()}"]
    if hasattr(os, "getloadavg"):
        c = os.getloadavg()
        linhas.append(f"Carga do processador (1/5/15 min): {c[0]:.2f} / {c[1]:.2f} / {c[2]:.2f}")
    m = _memoria()
    if m:
        linhas.append(f"Memória: {_tamanho(m[0] - m[1])} usados de {_tamanho(m[0])} ({100 * (1 - m[1] / m[0]):.0f}%)")
    try:
        d = shutil.disk_usage(Path.home())
        linhas.append(f"Disco (pasta pessoal): {_tamanho(d.free)} livres de {_tamanho(d.total)}")
    except OSError:
        pass
    linhas.append(f"Bateria: {_bateria()}")
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        linhas.append(f"IP na rede local: {s.getsockname()[0]}")
        s.close()
    except OSError:
        pass
    linhas.append(f"Pasta pessoal: {Path.home()}")
    linhas.append(f"Python: {sys.version.split()[0]}")
    return "\n".join(linhas)


def notificar(titulo: str, texto: str) -> bool:
    """Mostra uma notificação do sistema. Os textos vão por variáveis de ambiente (nada é interpretado como comando)."""
    so = platform.system()
    env = dict(os.environ, LUMEN_T=titulo[:100], LUMEN_M=texto[:300])
    try:
        if so == "Darwin":
            cmd = ["osascript", "-e", 'display notification (system attribute "LUMEN_M") with title (system attribute "LUMEN_T")']
        elif so == "Windows":
            script = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
                "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                "$t = $x.GetElementsByTagName('text'); $t[0].AppendChild($x.CreateTextNode($env:LUMEN_T)) > $null;"
                "$t[1].AppendChild($x.CreateTextNode($env:LUMEN_M)) > $null;"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
                "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show("
                "[Windows.UI.Notifications.ToastNotification]::new($x))"
            )
            cmd = ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script]
        else:
            if not shutil.which("notify-send"):
                return False
            cmd = ["notify-send", "-a", "Lumen", titulo[:100], texto[:300]]
        subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def ler_pdf(dados: bytes) -> str:
    try:
        import io

        from pypdf import PdfReader
    except ImportError:
        return "Para ler PDF, instale o pacote pypdf (pip install pypdf)."
    try:
        leitor = PdfReader(io.BytesIO(dados))
        return "\n\n".join((p.extract_text() or "") for p in leitor.pages[:200]).strip()
    except Exception as e:  # noqa: BLE001
        return f"Não consegui ler o PDF: {e}"


FERRAMENTAS = {"info_sistema", "listar_pasta", "ler_arquivo", "procurar_arquivos", "escrever_arquivo", "mover_arquivo",
               "criar_pasta", "abrir", "executar_comando", "notificar"}
QUE_MUDAM = {"escrever_arquivo", "mover_arquivo", "criar_pasta", "abrir", "executar_comando"}


def executar_ferramenta(nome: str, a: dict, pastas: list[str], somente_leitura: bool = False) -> str:
    """Roda uma ferramenta do computador. Usado pelo Lumen local e pela ponte (Lumen no servidor)."""
    if nome not in FERRAMENTAS:
        return f"A ferramenta '{nome}' não existe."
    if somente_leitura and nome in QUE_MUDAM:
        return "Este computador está em modo somente leitura: a ponte não permite mudanças."
    g = lambda k, p="": str(a.get(k, p) or p)  # noqa: E731
    try:
        if nome == "info_sistema":
            return info_sistema()
        if nome == "listar_pasta":
            return listar_pasta(g("caminho", "~"), pastas)
        if nome == "ler_arquivo":
            return ler_arquivo(g("caminho"), pastas, ler_pdf)
        if nome == "procurar_arquivos":
            return procurar_arquivos(g("termo"), g("pasta", "~"), pastas)
        if nome == "escrever_arquivo":
            modo = g("modo", "criar") if g("modo") in ("criar", "substituir", "acrescentar") else "criar"
            return escrever_arquivo(g("caminho"), g("conteudo"), modo, pastas)
        if nome == "mover_arquivo":
            return mover(g("origem"), g("destino"), pastas)
        if nome == "criar_pasta":
            return criar_pasta(g("caminho"), pastas)
        if nome == "abrir":
            return abrir(g("alvo"), pastas)
        if nome == "executar_comando":
            return executar_comando(g("comando"))
        if nome == "notificar":
            return "Notificação mostrada." if notificar(g("titulo", "Lumen"), g("texto")) else "Este computador não mostra notificações."
    except ErroCaminho as e:
        return str(e)
    except Exception as e:  # noqa: BLE001
        return f"Erro: {e}"
    return f"A ferramenta '{nome}' não existe."
