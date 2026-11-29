"""Motores de IA que rodam no seu computador. Nenhum usa chave de outra empresa.

- MotorOllama: fala com o Ollama (https://ollama.com), o jeito mais fácil de rodar modelos abertos.
- MotorOpenAI: fala com qualquer servidor local no formato da OpenAI (llama.cpp, LM Studio, vLLM, LocalAI).

Os dois devolvem os mesmos eventos:
  {"tipo": "texto", "texto": ...}        pedaço da resposta
  {"tipo": "pensamento", "texto": ...}   pedaço do raciocínio (modelos que pensam antes de responder)
  {"tipo": "chamadas", "chamadas": [...]} o modelo quer usar ferramentas

Formato interno das mensagens: {"papel", "conteudo", "imagens"?, "chamadas"?, "nome_ferramenta"?, "id_chamada"?}
"""
import json
import uuid
from typing import AsyncIterator

import httpx


class MotorErro(Exception):
    pass


class SemFerramentas(MotorErro):
    """O modelo escolhido não sabe usar ferramentas."""


class SeparadorPensamento:
    """Separa <think>...</think> do texto, mesmo quando as marcas chegam quebradas em pedaços."""

    ABRE, FECHA = "<think>", "</think>"

    def __init__(self):
        self.dentro = False
        self.buf = ""

    def alimentar(self, texto: str) -> list[tuple[str, str]]:
        self.buf += texto
        saida = []
        while self.buf:
            marca = self.FECHA if self.dentro else self.ABRE
            i = self.buf.find(marca)
            if i >= 0:
                if i:
                    saida.append(("pensamento" if self.dentro else "texto", self.buf[:i]))
                self.buf = self.buf[i + len(marca):]
                self.dentro = not self.dentro
                continue
            # guarda um possível começo de marca no fim do buffer
            guarda = 0
            for k in range(min(len(marca) - 1, len(self.buf)), 0, -1):
                if marca.startswith(self.buf[-k:]):
                    guarda = k
                    break
            pronto = self.buf[: len(self.buf) - guarda]
            if pronto:
                saida.append(("pensamento" if self.dentro else "texto", pronto))
            self.buf = self.buf[len(self.buf) - guarda:]
            break
        return saida

    def terminar(self) -> list[tuple[str, str]]:
        resto, self.buf = self.buf, ""
        return [("pensamento" if self.dentro else "texto", resto)] if resto else []


def _eventos_separados(sep: SeparadorPensamento, texto: str):
    for tipo, t in sep.alimentar(texto):
        yield {"tipo": tipo, "texto": t}


class MotorBase:
    nome = "base"

    def __init__(self, url: str, transporte: httpx.AsyncBaseTransport | None = None):
        self.url = url.rstrip("/")
        self.transporte = transporte
        self.sem_ferramentas: set[str] = set()
        self.sem_pensar: set[str] = set()
        self.opcoes_extra: dict = {}
        self.manter_carregado: str | None = None

    def economia(self, nivel: str):
        """Modo economia: usa menos núcleos do processador e tira o modelo da memória pouco depois de responder."""
        import os

        nucleos = os.cpu_count() or 4
        if nivel == "minimo":
            self.opcoes_extra, self.manter_carregado = {"num_thread": max(1, nucleos // 4)}, "1m"
        elif nivel == "economico":
            self.opcoes_extra, self.manter_carregado = {"num_thread": max(2, nucleos // 2)}, "3m"
        else:
            self.opcoes_extra, self.manter_carregado = {}, None

    def _cliente(self, leitura: float = 900) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5, read=leitura, write=60, pool=10), transport=self.transporte
        )

    async def completar(self, mensagens: list[dict], modelo: str, temperatura: float = 0.3) -> str:
        partes = []
        async for ev in self.conversar(mensagens, modelo, temperatura=temperatura, pensar=False):
            if ev["tipo"] == "texto":
                partes.append(ev["texto"])
        return "".join(partes).strip()

    async def conversar(self, mensagens, modelo, ferramentas=None, temperatura=0.6, pensar=True, contexto=8192) -> AsyncIterator[dict]:
        raise NotImplementedError
        yield  # pragma: no cover

    async def modelos(self) -> list[dict]:
        raise NotImplementedError

    async def capacidades(self, modelo: str) -> set[str] | None:
        """O que o modelo sabe fazer: tools, vision, thinking, embedding. None = não dá para saber."""
        return None

    async def baixar(self, nome: str) -> AsyncIterator[dict]:
        raise MotorErro("Este motor não baixa modelos pelo Lumen. Baixe pelo próprio programa (ex.: LM Studio).")
        yield  # pragma: no cover


class MotorOllama(MotorBase):
    nome = "ollama"

    @staticmethod
    def _converter(mensagens: list[dict]) -> list[dict]:
        saida = []
        for m in mensagens:
            papel = m["papel"]
            d = {"role": papel, "content": m.get("conteudo") or ""}
            if m.get("imagens"):
                d["images"] = m["imagens"]
            if m.get("chamadas"):
                d["tool_calls"] = [{"function": {"name": c["nome"], "arguments": c["argumentos"]}} for c in m["chamadas"]]
            if papel == "tool":
                d["tool_name"] = m.get("nome_ferramenta", "")
            saida.append(d)
        return saida

    async def modelos(self) -> list[dict]:
        async with self._cliente(15) as c:
            try:
                r = await c.get(f"{self.url}/api/tags")
                r.raise_for_status()
            except httpx.HTTPError as e:
                raise MotorErro(f"Não consegui falar com o Ollama em {self.url}. Ele está aberto? ({e.__class__.__name__})")
        lista = []
        for m in r.json().get("models", []):
            det = m.get("details") or {}
            lista.append({"nome": m.get("name") or m.get("model"), "tamanho": m.get("size", 0),
                          "parametros": det.get("parameter_size", ""), "familia": det.get("family", "")})
        return lista

    async def capacidades(self, modelo: str) -> set[str] | None:
        async with self._cliente(15) as c:
            try:
                r = await c.post(f"{self.url}/api/show", json={"model": modelo})
                if r.status_code >= 400:
                    return None
                caps = r.json().get("capabilities")
            except (httpx.HTTPError, ValueError):
                return None
        return set(caps) if isinstance(caps, list) else None

    async def conversar(self, mensagens, modelo, ferramentas=None, temperatura=0.6, pensar=True, contexto=8192):
        corpo = {
            "model": modelo,
            "messages": self._converter(mensagens),
            "stream": True,
            "options": {"temperature": temperatura, "num_ctx": contexto, **self.opcoes_extra},
        }
        if self.manter_carregado:
            corpo["keep_alive"] = self.manter_carregado
        if ferramentas and modelo not in self.sem_ferramentas:
            corpo["tools"] = ferramentas
        if modelo not in self.sem_pensar:
            corpo["think"] = bool(pensar)
        sep = SeparadorPensamento()
        async with self._cliente() as c:
            try:
                async with c.stream("POST", f"{self.url}/api/chat", json=corpo) as r:
                    if r.status_code >= 400:
                        erro = (await r.aread()).decode("utf-8", "replace")
                        try:
                            erro = json.loads(erro).get("error", erro)
                        except ValueError:
                            pass
                        baixo = erro.lower()
                        if "does not support tools" in baixo:
                            self.sem_ferramentas.add(modelo)
                            raise SemFerramentas(erro)
                        if "think" in baixo and "support" in baixo:
                            self.sem_pensar.add(modelo)
                            async for ev in self.conversar(mensagens, modelo, ferramentas, temperatura, pensar, contexto):
                                yield ev
                            return
                        if "not found" in baixo:
                            raise MotorErro(f"O modelo '{modelo}' não está instalado. Baixe em Ajustes → Modelos.")
                        raise MotorErro(f"O Ollama recusou o pedido: {erro}")
                    async for linha in r.aiter_lines():
                        if not linha.strip():
                            continue
                        try:
                            d = json.loads(linha)
                        except ValueError:
                            continue
                        if d.get("error"):
                            raise MotorErro(d["error"])
                        msg = d.get("message") or {}
                        if msg.get("thinking"):
                            yield {"tipo": "pensamento", "texto": msg["thinking"]}
                        if msg.get("content"):
                            for ev in _eventos_separados(sep, msg["content"]):
                                yield ev
                        if msg.get("tool_calls"):
                            chamadas = []
                            for tc in msg["tool_calls"]:
                                f = tc.get("function") or {}
                                args = f.get("arguments") or {}
                                if isinstance(args, str):
                                    try:
                                        args = json.loads(args)
                                    except ValueError:
                                        args = {"texto": args}
                                chamadas.append({"id": uuid.uuid4().hex[:8], "nome": f.get("name", ""), "argumentos": args})
                            yield {"tipo": "chamadas", "chamadas": chamadas}
                        if d.get("done"):
                            break
            except httpx.ConnectError:
                raise MotorErro(f"Não consegui falar com o Ollama em {self.url}. Abra o Ollama e tente de novo.")
            except httpx.ReadTimeout:
                raise MotorErro("O modelo demorou demais para responder. Tente um modelo menor.")
        for tipo, t in sep.terminar():
            yield {"tipo": tipo, "texto": t}

    async def baixar(self, nome: str):
        async with self._cliente(3600) as c:
            try:
                async with c.stream("POST", f"{self.url}/api/pull", json={"model": nome, "stream": True}) as r:
                    if r.status_code >= 400:
                        raise MotorErro((await r.aread()).decode("utf-8", "replace"))
                    async for linha in r.aiter_lines():
                        if not linha.strip():
                            continue
                        d = json.loads(linha)
                        if d.get("error"):
                            raise MotorErro(d["error"])
                        total, feito = d.get("total") or 0, d.get("completed") or 0
                        yield {"status": d.get("status", ""), "porcentagem": round(100 * feito / total, 1) if total else None}
            except httpx.ConnectError:
                raise MotorErro(f"Não consegui falar com o Ollama em {self.url}.")


class MotorOpenAI(MotorBase):
    """Qualquer servidor local compatível com a API da OpenAI (sem chave: é o SEU servidor)."""

    nome = "openai"

    @staticmethod
    def _converter(mensagens: list[dict]) -> list[dict]:
        saida = []
        for m in mensagens:
            papel = m["papel"]
            if papel == "tool":
                saida.append({"role": "tool", "tool_call_id": m.get("id_chamada", ""), "content": m.get("conteudo", "")})
                continue
            d = {"role": papel}
            if m.get("imagens"):
                d["content"] = [{"type": "text", "text": m.get("conteudo") or ""}] + [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b}"}} for b in m["imagens"]
                ]
            else:
                d["content"] = m.get("conteudo") or ""
            if m.get("chamadas"):
                d["tool_calls"] = [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["nome"], "arguments": json.dumps(c["argumentos"], ensure_ascii=False)}}
                    for c in m["chamadas"]
                ]
            saida.append(d)
        return saida

    async def modelos(self) -> list[dict]:
        async with self._cliente(15) as c:
            try:
                r = await c.get(f"{self.url}/models")
                r.raise_for_status()
            except httpx.HTTPError as e:
                raise MotorErro(f"Não consegui falar com o servidor de IA em {self.url}. ({e.__class__.__name__})")
        return [{"nome": m["id"], "tamanho": 0, "parametros": "", "familia": ""} for m in r.json().get("data", [])]

    async def conversar(self, mensagens, modelo, ferramentas=None, temperatura=0.6, pensar=True, contexto=8192):
        corpo = {"model": modelo, "messages": self._converter(mensagens), "stream": True, "temperature": temperatura}
        if ferramentas and modelo not in self.sem_ferramentas:
            corpo["tools"] = ferramentas
        sep = SeparadorPensamento()
        parciais: dict[int, dict] = {}
        async with self._cliente() as c:
            try:
                async with c.stream("POST", f"{self.url}/chat/completions", json=corpo) as r:
                    if r.status_code >= 400:
                        erro = (await r.aread()).decode("utf-8", "replace")
                        if "tool" in erro.lower() and corpo.get("tools"):
                            self.sem_ferramentas.add(modelo)
                            raise SemFerramentas(erro)
                        raise MotorErro(f"O servidor de IA recusou o pedido: {erro[:400]}")
                    async for linha in r.aiter_lines():
                        linha = linha.strip()
                        if not linha.startswith("data:"):
                            continue
                        dado = linha[5:].strip()
                        if dado == "[DONE]":
                            break
                        try:
                            d = json.loads(dado)
                        except ValueError:
                            continue
                        for esc in d.get("choices") or []:
                            delta = esc.get("delta") or {}
                            raciocinio = delta.get("reasoning_content") or delta.get("reasoning")
                            if raciocinio:
                                yield {"tipo": "pensamento", "texto": raciocinio}
                            if delta.get("content"):
                                for ev in _eventos_separados(sep, delta["content"]):
                                    yield ev
                            for tc in delta.get("tool_calls") or []:
                                p = parciais.setdefault(tc.get("index", 0), {"id": "", "nome": "", "args": ""})
                                p["id"] = tc.get("id") or p["id"]
                                f = tc.get("function") or {}
                                p["nome"] += f.get("name") or ""
                                p["args"] += f.get("arguments") or ""
            except httpx.ConnectError:
                raise MotorErro(f"Não consegui falar com o servidor de IA em {self.url}.")
            except httpx.ReadTimeout:
                raise MotorErro("O modelo demorou demais para responder.")
        for tipo, t in sep.terminar():
            yield {"tipo": tipo, "texto": t}
        if parciais:
            chamadas = []
            for _, p in sorted(parciais.items()):
                try:
                    args = json.loads(p["args"] or "{}")
                except ValueError:
                    args = {"texto": p["args"]}
                chamadas.append({"id": p["id"] or uuid.uuid4().hex[:8], "nome": p["nome"], "argumentos": args})
            yield {"tipo": "chamadas", "chamadas": chamadas}


def criar_motor(tipo: str, url_ollama: str, url_openai: str, transporte=None) -> MotorBase:
    if tipo == "openai":
        return MotorOpenAI(url_openai, transporte)
    return MotorOllama(url_ollama, transporte)
