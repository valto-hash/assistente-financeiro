"""Habilidades: guias de "como fazer bem" uma tarefa (programar, pesquisar, cuidar das finanças...).

Cada habilidade é um arquivo .md com um cabeçalho:
    ---
    nome: pesquisa
    descricao: quando usar (uma linha)
    gatilhos: pesquise, notícia, fonte, compare
    ---
    texto do guia...

As que vêm com o Lumen ficam em lumen/habilidades/. As suas ficam em ~/.lumen/habilidades/ (crie pela tela).
Quando a mensagem combina com os gatilhos, o guia entra direto nas instruções (bom para modelos pequenos, que
nem sempre lembram de consultar). As outras ficam listadas, e o modelo pode ler com a ferramenta usar_habilidade.
"""
import re
import unicodedata
from pathlib import Path

import config

PASTA_PADRAO = Path(__file__).resolve().parent / "habilidades"


def _pasta_usuario() -> Path:
    return config.PASTA_DADOS / "habilidades"


def _normal(t: str) -> str:
    return unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode()


def ler_arquivo(caminho: Path, propria: bool) -> dict | None:
    try:
        bruto = caminho.read_text(encoding="utf-8")
    except OSError:
        return None
    meta, texto = {}, bruto
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", bruto, re.S)
    if m:
        for linha in m.group(1).splitlines():
            if ":" in linha:
                k, v = linha.split(":", 1)
                meta[k.strip().lower()] = v.strip()
        texto = m.group(2)
    nome = meta.get("nome") or caminho.stem
    return {"nome": nome, "descricao": meta.get("descricao", ""),
            "gatilhos": [g.strip() for g in meta.get("gatilhos", "").split(",") if g.strip()],
            "texto": texto.strip(), "propria": propria, "arquivo": str(caminho)}


def carregar() -> list[dict]:
    todas = {}
    for pasta, propria in ((PASTA_PADRAO, False), (_pasta_usuario(), True)):
        if pasta.is_dir():
            for arq in sorted(pasta.glob("*.md")):
                h = ler_arquivo(arq, propria)
                if h:
                    todas[h["nome"]] = h  # uma sua com o mesmo nome substitui a do Lumen
    return sorted(todas.values(), key=lambda h: h["nome"])


def relevantes(mensagem: str, lista: list[dict], limite: int = 2) -> list[dict]:
    texto = f" {_normal(mensagem)} "
    pontos = []
    for h in lista:
        n = sum(1 for g in h["gatilhos"] if re.search(r"(?<![a-z0-9])" + re.escape(_normal(g)) + r"(?![a-z0-9])", texto))
        if n:
            pontos.append((n, h))
    pontos.sort(key=lambda x: -x[0])
    return [h for _, h in pontos[:limite]]


def secao_instrucoes(mensagem: str) -> str:
    lista = carregar()
    if not lista:
        return ""
    escolhidas = relevantes(mensagem, lista)
    partes = ["\n\nHabilidades (guias de como fazer bem cada tipo de tarefa; leia com usar_habilidade quando for útil):"]
    partes += [f"- {h['nome']}: {h['descricao']}" for h in lista]
    for h in escolhidas:
        partes.append(f"\n### Guia para esta tarefa: {h['nome']}\n{h['texto'][:6000]}")
    return "\n".join(partes)


def texto(nome: str) -> str:
    for h in carregar():
        if h["nome"] == nome.strip():
            return h["texto"]
    nomes = ", ".join(h["nome"] for h in carregar())
    return f"Não existe a habilidade '{nome}'. Existem: {nomes}."


def _slug(nome: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", _normal(nome)).strip("-")[:40] or "habilidade"


def salvar(nome: str, descricao: str, gatilhos: str, conteudo: str) -> dict:
    slug = _slug(nome)
    pasta = _pasta_usuario()
    pasta.mkdir(parents=True, exist_ok=True)
    limpo = lambda t: re.sub(r"[\r\n]+", " ", t or "").strip()[:300]  # noqa: E731
    arq = pasta / f"{slug}.md"
    arq.write_text(f"---\nnome: {slug}\ndescricao: {limpo(descricao)}\ngatilhos: {limpo(gatilhos)}\n---\n\n"
                   f"{(conteudo or '').strip()[:20000]}\n", encoding="utf-8")
    return ler_arquivo(arq, True)


def apagar(nome: str) -> bool:
    arq = _pasta_usuario() / f"{_slug(nome)}.md"
    if arq.exists():
        arq.unlink()
        return True
    return False
