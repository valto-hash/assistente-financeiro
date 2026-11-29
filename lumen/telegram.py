"""Lumen no celular pelo Telegram: converse de qualquer lugar, receba lembretes e aprove ações com um toque.

Funciona sem abrir o computador para a internet: o Lumen é quem busca as mensagens no Telegram.
Só conversa com quem foi pareado com o código mostrado em Ajustes → Celular.
O token do bot é do Telegram (não é chave de IA) e fica só no seu computador.
"""
import asyncio
import base64
import html
import re
import secrets
import time

import httpx

API = "https://api.telegram.org"
LIMITE = 3900


def md_para_html(texto: str) -> str:
    """Markdown simples -> HTML aceito pelo Telegram (b, i, code, pre, a)."""
    blocos = []

    def guardar(m):
        blocos.append(f"<pre>{html.escape(m.group(2).rstrip())}</pre>")
        return f"\x00{len(blocos) - 1}\x00"

    t = re.sub(r"```(\w*)\n?(.*?)(```|$)", guardar, texto, flags=re.S)
    linhas = []
    for l in t.split("\n"):
        if re.match(r"^\s*\|?\s*:?-{3,}", l) and "|" in l:
            continue  # linha separadora de tabela
        l = html.escape(l, quote=False)
        l = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", l)
        l = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", l)
        l = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", l)
        l = re.sub(r"`([^`]+)`", r"<code>\1</code>", l)
        l = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', l)
        l = re.sub(r"^\s*[-*]\s+", "• ", l)
        if l.strip().startswith("|"):
            l = " · ".join(c.strip() for c in l.strip().strip("|").split("|"))
        linhas.append(l)
    t = "\n".join(linhas)
    return re.sub(r"\x00(\d+)\x00", lambda m: blocos[int(m.group(1))], t)


def partir(texto: str, limite: int = LIMITE) -> list[str]:
    partes = []
    while len(texto) > limite:
        corte = texto.rfind("\n", 0, limite)
        corte = corte if corte > limite // 2 else limite
        partes.append(texto[:corte])
        texto = texto[corte:].lstrip("\n")
    return partes + ([texto] if texto.strip() else [])


class Telegram:
    def __init__(self, nucleo, transporte: httpx.AsyncBaseTransport | None = None):
        self.nucleo = nucleo
        self.banco = nucleo.banco
        self.transporte = transporte
        self.codigo, self.codigo_criado, self.falhas = "", 0.0, 0
        self.novo_codigo()
        self.bot = ""
        self.erro = ""
        self._tarefa = None
        self._ocupados: set[str] = set()
        nucleo.avisos.canais.append(self.avisar_todos)

    # ---------------- pareamento ----------------
    def novo_codigo(self) -> str:
        """Código de 6 números que vale 15 minutos. 10 tentativas erradas bloqueiam até gerar outro."""
        self.codigo, self.codigo_criado, self.falhas = f"{secrets.randbelow(900000) + 100000}", time.time(), 0
        return self.codigo

    def codigo_valido(self) -> bool:
        return self.falhas < 10 and time.time() - self.codigo_criado < 15 * 60

    # ---------------- configuração ----------------
    @property
    def token(self) -> str:
        return self.banco.kv("telegram_token", "") or ""

    @property
    def chats(self) -> list[str]:
        return self.banco.kv("telegram_chats", []) or []

    def estado(self) -> dict:
        if not self.codigo_valido():
            self.novo_codigo()
        return {"configurado": bool(self.token), "bot": self.bot, "erro": self.erro, "codigo": self.codigo,
                "pareados": len(self.chats), "rodando": bool(self._tarefa and not self._tarefa.done())}

    async def configurar(self, token: str) -> dict:
        token = token.strip()
        if not token:
            self.banco.kv_salvar("telegram_token", "")
            self.parar()
            self.bot, self.erro = "", ""
            return self.estado()
        if not re.fullmatch(r"\d+:[\w-]{20,}", token):
            raise ValueError("Esse não parece um token do Telegram (formato 123456:ABC...).")
        info = await self._api("getMe", token=token)
        self.banco.kv_salvar("telegram_token", token)
        self.bot = info.get("username", "")
        self.erro = ""
        self.parar()
        self.iniciar()
        return self.estado()

    def desparear(self):
        self.banco.kv_salvar("telegram_chats", [])

    # ---------------- API do Telegram ----------------
    async def _api(self, metodo: str, token: str | None = None, tempo: float = 30, **dados):
        token = token or self.token
        async with httpx.AsyncClient(timeout=tempo + 10, transport=self.transporte) as c:
            r = await c.post(f"{API}/bot{token}/{metodo}", json=dados)
        d = r.json()
        if not d.get("ok"):
            raise RuntimeError(d.get("description", f"erro {r.status_code}"))
        return d["result"]

    async def _baixar(self, file_id: str) -> bytes:
        info = await self._api("getFile", file_id=file_id)
        async with httpx.AsyncClient(timeout=60, transport=self.transporte) as c:
            r = await c.get(f"{API}/file/bot{self.token}/{info['file_path']}")
            r.raise_for_status()
            return r.content

    async def enviar(self, chat_id, texto: str, botoes=None):
        partes = partir(md_para_html(texto or "(vazio)"))
        for i, p in enumerate(partes):
            extra = {"reply_markup": {"inline_keyboard": botoes}} if botoes and i == len(partes) - 1 else {}
            try:
                await self._api("sendMessage", chat_id=chat_id, text=p, parse_mode="HTML",
                                disable_web_page_preview=True, **extra)
            except RuntimeError:  # HTML recusado: manda como texto puro
                await self._api("sendMessage", chat_id=chat_id, text=re.sub(r"<[^>]+>", "", p)[:4096], **extra)

    async def avisar_todos(self, titulo: str, texto: str):
        if not self.token:
            return
        for chat in self.chats:
            await self.enviar(chat, f"**{titulo}**\n\n{texto}")

    # ---------------- laço ----------------
    def iniciar(self):
        if self.token and not (self._tarefa and not self._tarefa.done()):
            self._tarefa = asyncio.create_task(self._laco())

    def parar(self):
        if self._tarefa:
            self._tarefa.cancel()
            self._tarefa = None

    async def _laco(self):
        offset = self.banco.kv("telegram_offset", 0) or 0
        espera = 2
        if not self.bot:
            try:
                self.bot = (await self._api("getMe")).get("username", "")
            except Exception as e:  # noqa: BLE001
                self.erro = str(e)
        while self.token:
            try:
                atualizacoes = await self._api("getUpdates", tempo=50, offset=offset, timeout=50,
                                               allowed_updates=["message", "callback_query"])
                self.erro, espera = "", 2
                if not atualizacoes:
                    await asyncio.sleep(1)
                for u in atualizacoes:
                    offset = u["update_id"] + 1
                    self.banco.kv_salvar("telegram_offset", offset)
                    self.nucleo.em_segundo_plano(self.tratar(u))
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.erro = f"Sem conexão com o Telegram: {e}"
                await asyncio.sleep(espera)
                espera = min(espera * 2, 60)

    # ---------------- mensagens ----------------
    async def tratar(self, u: dict):
        if "callback_query" in u:
            return await self._botao(u["callback_query"])
        msg = u.get("message") or {}
        chat = str((msg.get("chat") or {}).get("id", ""))
        texto = (msg.get("text") or msg.get("caption") or "").strip()
        if not chat:
            return
        if chat not in self.chats:
            codigo = re.sub(r"\D", "", texto)
            if codigo and self.codigo_valido() and secrets.compare_digest(codigo, self.codigo):
                self.banco.kv_salvar("telegram_chats", self.chats + [chat])
                self.novo_codigo()
                nome = self.nucleo.nome
                return await self.enviar(chat, f"Pareado. Agora você fala com o {nome} por aqui.\n\n"
                                               "Comandos: /nova começa outra conversa.")
            if codigo:
                self.falhas += 1
            return await self.enviar(chat, "Para conversar, mande o código de 6 números que aparece em "
                                           "Ajustes → Celular no computador.")
        if texto in ("/nova", "/start"):
            self._conversas_salvar(chat, None)
            return await self.enviar(chat, "Nova conversa. Pode falar.")
        anexos = []
        try:
            if msg.get("photo"):
                foto = await self._baixar(msg["photo"][-1]["file_id"])
                anexos.append({"tipo": "imagem", "nome": "foto.jpg", "mime": "image/jpeg",
                               "dados": base64.b64encode(foto).decode()})
            elif msg.get("document"):
                doc = msg["document"]
                if doc.get("file_size", 0) > 12 * 1024 * 1024:
                    return await self.enviar(chat, "Arquivo grande demais (máximo 12 MB).")
                dados = await self._baixar(doc["file_id"])
                import ferramentas as fer

                nome = doc.get("file_name", "arquivo")
                conteudo = fer.ler_pdf(dados) if nome.lower().endswith(".pdf") else dados.decode("utf-8", "replace")
                anexos.append({"tipo": "texto", "nome": nome, "texto": conteudo})
            elif msg.get("voice") or msg.get("audio"):
                return await self.enviar(chat, "Ainda não entendo áudio. Use o microfone do teclado do celular para "
                                               "ditar o texto e mande como mensagem escrita.")
        except Exception as e:  # noqa: BLE001
            return await self.enviar(chat, f"Não consegui baixar o arquivo: {e}")
        if not texto and not anexos:
            return
        if chat in self._ocupados:
            return await self.enviar(chat, "Ainda estou respondendo a mensagem anterior. Um momento.")
        self._ocupados.add(chat)
        try:
            await self._responder(chat, texto, anexos)
        finally:
            self._ocupados.discard(chat)

    def _conversas(self) -> dict:
        return self.banco.kv("telegram_conversas", {}) or {}

    def _conversas_salvar(self, chat: str, cid):
        d = self._conversas()
        d[chat] = cid
        self.banco.kv_salvar("telegram_conversas", d)

    async def _responder(self, chat: str, texto: str, anexos: list):
        cid = self._conversas().get(chat)
        if not cid or not self.banco.conversa(cid):
            cid = self.banco.criar_conversa()["id"]
            self._conversas_salvar(chat, cid)
        self.banco.adicionar_mensagem(cid, "user", texto, anexos=anexos)

        digitando = asyncio.create_task(self._digitando(chat))

        async def ao_evento(ev):
            if ev["tipo"] == "permissao":
                await self.enviar(chat, f"🔐 **Posso fazer isto?**\n{ev['resumo']}\n\n```\n{ev['detalhes'][:1500]}\n```",
                                  botoes=[[{"text": "✅ Aprovar", "callback_data": f"p:{ev['id']}:1"},
                                           {"text": "❌ Negar", "callback_data": f"p:{ev['id']}:0"}]])
            elif ev["tipo"] == "aviso":
                await self.enviar(chat, f"_{ev['texto']}_")

        try:
            r = await self.nucleo.responder_completo(cid, canal="telegram", pode_pedir=True, ao_evento=ao_evento)
        finally:
            digitando.cancel()
        await self.enviar(chat, r["texto"] or (f"⚠️ {r['erro']}" if r["erro"] else "(sem resposta)"))

    async def _digitando(self, chat: str):
        try:
            while True:
                await self._api("sendChatAction", chat_id=chat, action="typing")
                await asyncio.sleep(4.5)
        except asyncio.CancelledError:
            pass
        except Exception:  # noqa: BLE001
            pass

    async def _botao(self, q: dict):
        chat = str(((q.get("message") or {}).get("chat") or {}).get("id", ""))
        dados = q.get("data") or ""
        texto_resposta = "Não autorizado."
        if chat in self.chats and dados.startswith("p:"):
            _, pid, sim = dados.split(":")
            info = self.nucleo.permissoes.responder(pid, sim == "1")
            texto_resposta = ("Aprovado." if sim == "1" else "Negado.") if info else "Esse pedido já expirou."
        try:
            await self._api("answerCallbackQuery", callback_query_id=q.get("id"), text=texto_resposta)
            if q.get("message"):
                await self._api("editMessageReplyMarkup", chat_id=chat, message_id=q["message"]["message_id"],
                                reply_markup={"inline_keyboard": []})
        except Exception:  # noqa: BLE001
            pass
