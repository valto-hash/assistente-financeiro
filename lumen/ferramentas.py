"""Ferramentas que o Lumen pode usar sozinho: busca na web, leitura de páginas, contas, memória,
documentos e (se você permitir) rodar código Python. Nenhuma precisa de chave."""
import ast
import asyncio
import datetime as dt
import html
import ipaddress
import math
import operator
import re
import socket
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, unquote, urlparse

import httpx

NAVEGADOR = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _f(nome, descricao, props=None, obrig=None):
    return {"type": "function", "function": {"name": nome, "description": descricao, "parameters": {
        "type": "object", "properties": props or {}, "required": obrig or []}}}


DEFINICOES = {
    "buscar_na_web": _f(
        "buscar_na_web",
        "Pesquisa na internet. Use para fatos atuais, notícias, preços, eventos recentes ou qualquer coisa que você não tenha certeza.",
        {"consulta": {"type": "string", "description": "o que pesquisar"}}, ["consulta"]),
    "ler_pagina": _f(
        "ler_pagina", "Abre um endereço da web (URL) e devolve o texto da página.",
        {"url": {"type": "string", "description": "endereço completo, começando com http"}}, ["url"]),
    "calcular": _f(
        "calcular", "Calcula uma expressão matemática com precisão. Ex.: '1500*(1+0.01)**12', 'sqrt(2)', 'log(100,10)'.",
        {"expressao": {"type": "string"}}, ["expressao"]),
    "data_e_hora": _f("data_e_hora", "Informa a data e a hora atuais do computador."),
    "salvar_memoria": _f(
        "salvar_memoria",
        "Guarda um fato duradouro sobre a pessoa (preferência, nome, projeto, objetivo) para lembrar em conversas futuras. "
        "Use quando ela pedir para lembrar algo ou contar algo importante sobre si.",
        {"fato": {"type": "string", "description": "o fato, curto, em terceira pessoa"}}, ["fato"]),
    "buscar_documentos": _f(
        "buscar_documentos", "Procura nos documentos que a pessoa enviou para a base de conhecimento.",
        {"consulta": {"type": "string"}}, ["consulta"]),
    "executar_python": _f(
        "executar_python",
        "Roda código Python 3 no computador da pessoa e devolve o que foi impresso. Use print() para mostrar resultados. "
        "Bom para análises, conversões, gráficos salvos em arquivo e contas complexas.",
        {"codigo": {"type": "string"}}, ["codigo"]),
}


def ativas(ajustes: dict, tem_documentos: bool) -> list[dict]:
    nomes = ["calcular", "data_e_hora"]
    if ajustes.get("ferramenta_web", True):
        nomes += ["buscar_na_web", "ler_pagina"]
    if ajustes.get("ferramenta_memoria", True):
        nomes.append("salvar_memoria")
    if tem_documentos:
        nomes.append("buscar_documentos")
    if ajustes.get("ferramenta_codigo", False):
        nomes.append("executar_python")
    return [DEFINICOES[n] for n in nomes]


# ---------------- calcular (sem eval: só matemática) ----------------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "log", "log10", "log2", "exp", "sin", "cos", "tan", "asin", "acos",
                                         "atan", "floor", "ceil", "factorial", "radians", "degrees")}
_FUNCS.update({"abs": abs, "round": round, "min": min, "max": max, "raiz": math.sqrt})
_CONST = {"pi": math.pi, "e": math.e}


def calcular(expressao: str) -> str:
    expr = expressao.replace("^", "**").replace("×", "*").replace("÷", "/")
    expr = re.sub(r"(?<=\d),(?=\d)", ".", expr) if "," in expr and "(" not in expr else expr

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 10000:
                raise ValueError("expoente grande demais")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("só aceito números, + - * / ** % e funções matemáticas")

    try:
        r = ev(ast.parse(expr, mode="eval"))
    except Exception as e:  # noqa: BLE001
        return f"Não consegui calcular '{expressao}': {e}"
    if isinstance(r, float) and r.is_integer() and abs(r) < 1e15:
        r = int(r)
    return f"{expressao} = {r}"


def data_e_hora() -> str:
    agora = dt.datetime.now().astimezone()
    return f"{DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M} (fuso {agora:%z})"


# ---------------- web ----------------
def _endereco_publico(url: str) -> bool:
    """Não deixa a IA abrir endereços da sua rede interna (roteador, outros serviços do computador)."""
    try:
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            return False
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except (OSError, ValueError):
        return False


def html_para_texto(bruto: str) -> str:
    bruto = re.sub(r"(?is)<(script|style|noscript|svg|head|nav|footer|form)[^>]*>.*?</\1>", " ", bruto)
    bruto = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr|section|article)>", "\n", bruto)
    bruto = re.sub(r"<[^>]+>", " ", bruto)
    texto = html.unescape(bruto)
    texto = re.sub(r"[ \t\r\f\v]+", " ", texto)
    texto = re.sub(r"\n\s*\n+", "\n\n", texto)
    return texto.strip()


def _link_real(href: str) -> str:
    if "uddg=" in href:
        q = parse_qs(urlparse(href if href.startswith("http") else "https:" + href).query)
        if q.get("uddg"):
            return unquote(q["uddg"][0])
    return "https:" + href if href.startswith("//") else href


def extrair_resultados(pagina: str, limite: int = 6) -> list[dict]:
    resultados = []
    blocos = re.split(r'(?=<div[^>]+class="[^"]*result[ _"])', pagina)
    for b in blocos:
        a = re.search(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not a:
            continue
        s = re.search(r'class="result__snippet"[^>]*>(.*?)</(a|div|td)>', b, re.S)
        url = _link_real(html.unescape(a.group(1)))
        if "duckduckgo.com/y.js" in url:  # anúncio
            continue
        resultados.append({
            "titulo": html_para_texto(a.group(2)),
            "url": url,
            "resumo": html_para_texto(s.group(1)) if s else "",
        })
        if len(resultados) >= limite:
            break
    return resultados


async def buscar_na_web(consulta: str, transporte=None) -> str:
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": NAVEGADOR}, transport=transporte,
                                 follow_redirects=True) as c:
        try:
            r = await c.post("https://html.duckduckgo.com/html/", data={"q": consulta, "kl": "br-pt"})
            r.raise_for_status()
        except httpx.HTTPError as e:
            return f"A busca falhou ({e.__class__.__name__}). Talvez o computador esteja sem internet."
    res = extrair_resultados(r.text)
    if not res:
        return f"Nenhum resultado encontrado para '{consulta}'."
    linhas = [f"Resultados da busca por '{consulta}':"]
    for i, x in enumerate(res, 1):
        linhas.append(f"[{i}] {x['titulo']}\n{x['url']}\n{x['resumo']}")
    linhas.append("Cite as fontes pelo endereço. Use ler_pagina para ver uma página inteira.")
    return "\n\n".join(linhas)


async def ler_pagina(url: str, transporte=None, checar_endereco=True) -> str:
    if checar_endereco and not await asyncio.to_thread(_endereco_publico, url):
        return "Não posso abrir esse endereço (só páginas públicas da internet, começando com http)."
    async with httpx.AsyncClient(timeout=25, headers={"User-Agent": NAVEGADOR}, transport=transporte,
                                 follow_redirects=True) as c:
        try:
            async with c.stream("GET", url) as r:
                if r.status_code >= 400:
                    return f"A página respondeu com erro {r.status_code}."
                tipo = r.headers.get("content-type", "")
                bruto = b""
                async for pedaco in r.aiter_bytes():
                    bruto += pedaco
                    if len(bruto) > 3_000_000:
                        break
        except httpx.HTTPError as e:
            return f"Não consegui abrir a página ({e.__class__.__name__})."
    if "pdf" in tipo:
        return ler_pdf(bruto)[:12000]
    texto = bruto.decode(r.encoding or "utf-8", "replace")
    if "html" in tipo or "<html" in texto[:2000].lower():
        titulo = re.search(r"(?is)<title[^>]*>(.*?)</title>", texto)
        texto = (f"Título: {html_para_texto(titulo.group(1))}\n\n" if titulo else "") + html_para_texto(texto)
    if len(texto) > 12000:
        texto = texto[:12000] + "\n\n[... página cortada por ser longa]"
    return texto or "A página está vazia."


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


# ---------------- código ----------------
def _rodar_python(codigo: str, tempo_limite: int) -> tuple[int | None, str]:
    with tempfile.TemporaryDirectory(prefix="lumen_") as pasta:
        try:
            r = subprocess.run([sys.executable, "-I", "-c", codigo], cwd=pasta, capture_output=True,
                               timeout=tempo_limite, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return None, ""
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


async def executar_python(codigo: str, tempo_limite: int = 20) -> str:
    # subprocess em uma thread funciona igual no Windows, no Mac e no Linux
    status, texto = await asyncio.to_thread(_rodar_python, codigo, tempo_limite)
    if status is None:
        return f"O código passou de {tempo_limite} segundos e foi interrompido."
    if len(texto) > 8000:
        texto = texto[:8000] + "\n[... saída cortada]"
    return f"(código terminou com status {status})\n{texto}" if texto.strip() else f"(sem saída; status {status})"


class Executor:
    """Roda as ferramentas pedidas pelo modelo."""

    def __init__(self, banco, ajustes: dict, transporte_web=None, tempo_codigo: int = 20):
        self.banco, self.ajustes, self.transporte_web, self.tempo_codigo = banco, ajustes, transporte_web, tempo_codigo

    async def rodar(self, nome: str, args: dict) -> str:
        args = args if isinstance(args, dict) else {}
        try:
            if nome == "calcular":
                return calcular(str(args.get("expressao", "")))
            if nome == "data_e_hora":
                return data_e_hora()
            if nome == "buscar_na_web" and self.ajustes.get("ferramenta_web", True):
                return await buscar_na_web(str(args.get("consulta", "")), self.transporte_web)
            if nome == "ler_pagina" and self.ajustes.get("ferramenta_web", True):
                return await ler_pagina(str(args.get("url", "")), self.transporte_web,
                                        checar_endereco=self.transporte_web is None)
            if nome == "salvar_memoria" and self.ajustes.get("ferramenta_memoria", True):
                fato = str(args.get("fato", "")).strip()
                if not fato:
                    return "Nada para guardar."
                self.banco.adicionar_memoria(fato)
                return f"Guardado na memória: {fato}"
            if nome == "buscar_documentos":
                achados = self.banco.buscar_trechos(str(args.get("consulta", "")))
                if not achados:
                    return "Nada encontrado nos documentos."
                return "\n\n---\n\n".join(f"[{a['nome']}]\n{a['texto']}" for a in achados)
            if nome == "executar_python":
                if not self.ajustes.get("ferramenta_codigo", False):
                    return "Rodar código está desligado. A pessoa pode ligar em Ajustes → Ferramentas."
                return await executar_python(str(args.get("codigo", "")), self.tempo_codigo)
        except Exception as e:  # noqa: BLE001
            return f"A ferramenta {nome} deu erro: {e}"
        return f"A ferramenta '{nome}' não existe ou está desligada."


def resumo_chamada(nome: str, args: dict) -> str:
    """Texto curto para a tela: o que a IA está fazendo."""
    a = args or {}
    return {
        "buscar_na_web": f"Pesquisando na web: {a.get('consulta', '')}",
        "ler_pagina": f"Lendo {a.get('url', '')}",
        "calcular": f"Calculando {a.get('expressao', '')}",
        "data_e_hora": "Conferindo data e hora",
        "salvar_memoria": f"Guardando na memória: {a.get('fato', '')}",
        "buscar_documentos": f"Procurando nos documentos: {a.get('consulta', '')}",
        "executar_python": "Rodando código Python",
    }.get(nome, f"Usando {nome}")


