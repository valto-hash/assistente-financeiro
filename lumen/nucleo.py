"""O núcleo do Lumen: um só cérebro para a tela, o Telegram, os atalhos do celular e as tarefas agendadas."""
import asyncio
import datetime as dt
import json
import re
import time
import uuid
from pathlib import Path

import agente
import computador as pc
import config
import ferramentas as fer
import persona
from motor import MotorErro

LIMITE_HISTORICO = 60_000  # caracteres antes de resumir o começo da conversa
PISTAS_PESSOAIS = re.compile(r"\b(eu|meu|minha|meus|minhas|sou|moro|trabalho|gosto|prefiro|tenho|odeio|amo|"
                             r"me chamo|nasci|estudo|quero|preciso|uso|minha esposa|meu filho)\b", re.I)
SENSIVEL = re.compile(r"(senha|password|cart[aã]o|cvv|token|\b\d{11,}\b|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b)", re.I)


class Permissoes:
    """Pedidos de aprovação esperando resposta da pessoa (pela tela ou pelo Telegram)."""

    def __init__(self):
        self.pendentes: dict[str, tuple[asyncio.Future, dict]] = {}

    def criar(self, info: dict) -> tuple[str, asyncio.Future]:
        pid = uuid.uuid4().hex[:10]
        fut = asyncio.get_running_loop().create_future()
        self.pendentes[pid] = (fut, info)
        return pid, fut

    def responder(self, pid: str, aprovado: bool) -> dict | None:
        item = self.pendentes.get(pid)
        if not item or item[0].done():
            return None
        item[0].set_result(bool(aprovado))
        return item[1]

    def descartar(self, pid: str):
        self.pendentes.pop(pid, None)


class Ponte:
    """Liga o Lumen do servidor ao computador da pessoa. O computador (ponte.py) busca os pedidos aqui e devolve
    os resultados; nada precisa ser aberto no computador. Pedidos velhos são descartados: uma ação aprovada nunca
    acontece horas depois."""

    VALIDADE = 90  # segundos

    def __init__(self):
        self.fila: asyncio.Queue = asyncio.Queue()
        self.pendentes: dict[str, tuple[asyncio.Future, float]] = {}
        self.visto = 0.0
        self.info: dict = {}

    @property
    def conectada(self) -> bool:
        return time.time() - self.visto < 75

    def ola(self, info: dict):
        self.visto = time.time()
        self.info = {k: str(v)[:200] for k, v in (info or {}).items()}

    async def pegar(self, espera: float = 25) -> list[dict]:
        self.visto = time.time()
        itens = []
        try:
            itens.append(await asyncio.wait_for(self.fila.get(), timeout=espera))
            while not self.fila.empty():
                itens.append(self.fila.get_nowait())
        except asyncio.TimeoutError:
            pass
        self.visto = time.time()
        agora = time.time()
        return [i for i in itens if i["id"] in self.pendentes and agora - i["criado"] < self.VALIDADE]

    def responder(self, pid: str, resultado: str) -> bool:
        item = self.pendentes.get(pid)
        if not item or item[0].done():
            return False
        item[0].set_result(str(resultado)[:60_000])
        return True

    async def executar(self, ferramenta: str, argumentos: dict, tempo: float = 120) -> str:
        if not self.conectada:
            return ("O computador da pessoa não está conectado agora (o programa da ponte não está aberto nele). "
                    "Diga isso a ela.")
        pid = uuid.uuid4().hex[:12]
        fut = asyncio.get_running_loop().create_future()
        self.pendentes[pid] = (fut, time.time())
        await self.fila.put({"id": pid, "ferramenta": ferramenta, "argumentos": argumentos, "criado": time.time()})
        try:
            return await asyncio.wait_for(fut, timeout=min(tempo, self.VALIDADE))
        except asyncio.TimeoutError:
            return "O computador não respondeu a tempo (talvez tenha desligado)."
        finally:
            self.pendentes.pop(pid, None)

    def estado(self) -> dict:
        return {"conectada": self.conectada, "info": self.info,
                "visto_ha": int(time.time() - self.visto) if self.visto else None}


class Avisos:
    """Entrega avisos (lembretes, tarefas prontas): telas abertas, notificação do sistema e canais extras (Telegram)."""

    def __init__(self):
        self.ouvintes: set[asyncio.Queue] = set()
        self.canais = []  # funções async (titulo, texto) registradas por outros módulos
        self.notificar_sistema = None  # função async (titulo, texto), definida pelo núcleo

    def ouvir(self) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=100)
        self.ouvintes.add(q)
        return q

    def sair(self, q):
        self.ouvintes.discard(q)

    async def enviar(self, titulo: str, texto: str, no_sistema: bool = True, **extra):
        ev = {"tipo": "aviso", "titulo": titulo, "texto": texto, **extra}
        for q in list(self.ouvintes):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                pass
        if no_sistema:
            try:
                if self.notificar_sistema:
                    await self.notificar_sistema(titulo, re.sub(r"[*_`#>|]", "", texto)[:250])
            except Exception:  # noqa: BLE001
                pass
        for canal in list(self.canais):
            try:
                await canal(titulo, texto)
            except Exception as e:  # noqa: BLE001
                print(f"[aviso] canal falhou: {e}")


class Nucleo:
    def __init__(self, banco, motor, transporte_web=None, nome: str | None = None):
        self.banco, self.motor, self.transporte_web = banco, motor, transporte_web
        self.nome = nome or config.NOME
        self.permissoes = Permissoes()
        self.avisos = Avisos()
        self.ponte = Ponte() if config.COMPUTADOR == "ponte" else None
        self.avisos.notificar_sistema = self.notificar
        self._modelos = {"lista": [], "quando": 0.0, "erro": ""}
        self._caps: dict[str, set | None] = {}
        self._fundo: set[asyncio.Task] = set()

    async def notificar(self, titulo: str, texto: str):
        """Notificação do sistema: no próprio computador, ou no computador da pessoa pela ponte (modo servidor)."""
        if self.ponte:
            if self.ponte.conectada:
                await self.ponte.executar("notificar", {"titulo": titulo, "texto": texto}, tempo=20)
            return
        await asyncio.to_thread(pc.notificar, titulo, texto)

    # ---------------- modelos ----------------
    async def modelos_instalados(self, forcar: bool = False) -> list[dict]:
        if forcar or time.time() - self._modelos["quando"] > 20:
            try:
                lista = await self.motor.modelos()
                for m in lista:
                    m["capacidades"] = sorted(await self.capacidades(m["nome"]) or [])
                self._modelos.update(lista=lista, erro="")
            except MotorErro as e:
                self._modelos.update(lista=[], erro=str(e))
            self._modelos["quando"] = time.time()
        return self._modelos["lista"]

    @property
    def erro_motor(self) -> str:
        return self._modelos["erro"]

    def esquecer_modelos(self):
        self._modelos["quando"] = 0
        self._caps.clear()

    async def capacidades(self, modelo: str) -> set | None:
        if modelo not in self._caps:
            caps = self._caps[modelo] = await self.motor.capacidades(modelo)
            if caps is not None:  # evita mandar opções que o modelo recusaria
                if "thinking" not in caps:
                    self.motor.sem_pensar.add(modelo)
                if "tools" not in caps:
                    self.motor.sem_ferramentas.add(modelo)
        return self._caps[modelo]

    @staticmethod
    def _de_conversa(m: dict) -> bool:
        caps = set(m.get("capacidades") or [])
        return not ("embedding" in caps and "completion" not in caps) and "embed" not in m["nome"]

    async def resolver_modelo(self, pedido: str | None = None) -> str:
        instalados = [m["nome"] for m in await self.modelos_instalados() if self._de_conversa(m)]
        desejado = (pedido or self.banco.ajustes().get("modelo") or config.MODELO or "auto").strip()
        if desejado not in ("", "auto", "lumen"):
            if not instalados or desejado in instalados or f"{desejado}:latest" in instalados:
                return desejado
        for pref in config.PREFERENCIA:
            for n in instalados:
                if n == pref or n.startswith(pref):
                    return n
        if instalados:
            return instalados[0]
        raise MotorErro(self.erro_motor or "Nenhum modelo instalado. Abra Ajustes → Modelos e baixe um.")

    async def modelo_rapido(self, principal: str) -> str:
        escolhido = (self.banco.ajustes().get("modelo_rapido") or "").strip()
        lista = [m for m in await self.modelos_instalados() if self._de_conversa(m)]
        if escolhido and any(m["nome"] == escolhido for m in lista):
            return escolhido
        candidatos = [m for m in lista if (m.get("tamanho") or 0) >= 1.5e9]
        if not candidatos:
            return principal
        menor = min(candidatos, key=lambda m: m["tamanho"])
        atual = next((m for m in lista if m["nome"] == principal), None)
        return menor["nome"] if atual and menor["tamanho"] < atual.get("tamanho", 0) else principal

    def usar_por_texto(self, caps, ajustes: dict) -> bool:
        if caps is not None and "tools" not in caps:
            return True
        if ajustes.get("ferramentas_por_texto"):
            return True
        return caps is None and self.motor.nome == "openai" and not config.FERRAMENTAS_NATIVAS

    async def modelo_visao(self) -> str | None:
        for m in await self.modelos_instalados():
            if "vision" in (m.get("capacidades") or []):
                return m["nome"]
        return None

    # ---------------- instruções ----------------
    def memorias_relevantes(self, consulta: str, limite: int = 40) -> list[dict]:
        todas = self.banco.memorias()
        if len(todas) <= limite:
            return todas
        palavras = {p for p in re.findall(r"\w+", consulta.lower()) if len(p) > 3}
        recentes = todas[-15:]
        pontuadas = sorted(todas[:-15], key=lambda m: -len(palavras & set(re.findall(r"\w+", m["texto"].lower()))))
        return pontuadas[: limite - 15] + recentes

    def sistema(self, ajustes: dict, com_ferramentas: bool, consulta: str = "", canal: str = "web") -> str:
        info = None
        if ajustes.get("computador"):
            if self.ponte:
                i = self.ponte.info
                info = {"sistema": (i.get("sistema") or "desconhecido") + ("" if self.ponte.conectada else " (DESCONECTADO agora)"),
                        "pasta": i.get("pasta") or "~"}
            else:
                info = {"sistema": pc.sistema(), "pasta": str(Path.home())}
        texto = persona.montar_sistema(self.nome, ajustes, self.memorias_relevantes(consulta), com_ferramentas,
                                       canal=canal, info_computador=info)
        if com_ferramentas:
            import habilidades

            texto += habilidades.secao_instrucoes(consulta)
        return texto

    async def _resumir(self, resumo_antigo: str, msgs: list[dict], modelo: str) -> str:
        texto = "\n\n".join(f"{'Pessoa' if m['papel'] == 'user' else 'Assistente'}: {m['conteudo'][:4000]}" for m in msgs)
        pedido = [
            {"papel": "system", "conteudo": "Resuma conversas para não perder o contexto. Guarde fatos, decisões, "
                                            "números, nomes, pedidos em aberto e o que já foi feito. Em português, em tópicos, no máximo 300 palavras."},
            {"papel": "user", "conteudo": (f"Resumo anterior:\n{resumo_antigo}\n\n" if resumo_antigo else "")
                                          + f"Novas mensagens a incluir no resumo:\n{texto[:40000]}"},
        ]
        try:
            return (await asyncio.wait_for(self.motor.completar(pedido, modelo, 0.2), timeout=180))[:4000]
        except Exception:  # noqa: BLE001
            return resumo_antigo

    async def contexto_projeto(self, caminho: str) -> str:
        """Lista a raiz do projeto e lê as instruções dele (LUMEN.md, AGENTS.md ou CLAUDE.md), local ou pela ponte."""
        async def rodar(nome, args):
            args = dict(args, _projeto=caminho)
            if self.ponte:
                return await self.ponte.executar(nome, args, tempo=20)
            return await asyncio.to_thread(pc.executar_ferramenta, nome, args,
                                           self.banco.ajustes().get("pastas_permitidas") or [])

        arvore = await rodar("listar_pasta", {"caminho": caminho})
        instrucoes = ""
        for nome in ("LUMEN.md", "AGENTS.md", "CLAUDE.md"):
            r = await rodar("ler_arquivo", {"caminho": nome, "inicio": 0})
            if r.startswith("Arquivo "):
                instrucoes = f"\n\nInstruções do projeto ({nome}), siga-as:\n{r.split(chr(10), 2)[-1][:8000]}"
                break
        return (f"\n\nPROJETO ABERTO: {caminho}\nVocê está trabalhando neste projeto de código. Caminhos relativos "
                f"(ex.: src/app.py) valem a partir da pasta dele, e os comandos rodam nela.{persona.GUIA_PROJETO}"
                f"\nRaiz do projeto:\n{arvore[:3000]}{instrucoes}")

    async def preparar(self, cid: str, ajustes: dict, modelo: str, canal: str, com_ferramentas: bool) -> list[dict]:
        historico = agente.converter_historico(self.banco.mensagens(cid))
        consulta = next((m["conteudo"] for m in reversed(historico) if m["papel"] == "user"), "")
        sistema = self.sistema(ajustes, com_ferramentas, consulta, canal)
        projeto = (self.banco.conversa(cid) or {}).get("projeto") or ""
        if projeto and com_ferramentas:
            sistema += await self.contexto_projeto(projeto)
        total = sum(len(m["conteudo"]) for m in historico)
        if total + len(sistema) > LIMITE_HISTORICO and len(historico) > 2:
            mantidas, soma = [], 0
            for m in reversed(historico):
                if mantidas and soma + len(m["conteudo"]) > LIMITE_HISTORICO * 0.6:
                    break
                mantidas.insert(0, m)
                soma += len(m["conteudo"])
            while len(mantidas) > 1 and mantidas[0]["papel"] != "user":
                mantidas.pop(0)
            cortar = len(historico) - len(mantidas)
            c = self.banco.conversa(cid) or {}
            resumo, ate = c.get("resumo") or "", c.get("resumo_ate") or 0
            if ate > len(historico):
                resumo, ate = "", 0
            if cortar > ate:
                resumo = await self._resumir(resumo, historico[ate:cortar], modelo)
                self.banco.atualizar_conversa(cid, resumo=resumo, resumo_ate=cortar)
            if resumo:
                sistema += f"\n\nResumo do começo desta conversa (as mensagens antigas não cabem mais):\n{resumo}"
            historico = mantidas
        return agente.recortar([{"papel": "system", "conteudo": sistema}] + historico)

    # ---------------- pedidos ----------------
    def registrar(self, cid: str, d: dict, preparar_anexos) -> dict | None:
        """Grava a mensagem da pessoa (ou prepara regenerar/editar). Erros viram ValueError com texto para a tela."""
        if not self.banco.conversa(cid):
            raise LookupError("Conversa não encontrada.")
        acao, texto = d.get("acao", "nova"), str(d.get("texto") or "")
        historico = self.banco.mensagens(cid)
        if acao == "regenerar":
            respostas = [m for m in historico if m["papel"] == "assistant"]
            if respostas:
                self.banco.apagar_mensagens_desde(cid, respostas[-1]["id"])
            return None
        if acao == "editar":
            original = next((m for m in historico if m["id"] == d.get("mensagem_id")), None)
            if not original:
                raise LookupError("Mensagem não encontrada.")
            anexos = original["anexos"] if d.get("anexos") is None else preparar_anexos(d["anexos"])
            self.banco.apagar_mensagens_desde(cid, original["id"])
            return self.banco.adicionar_mensagem(cid, "user", texto, anexos=anexos)
        anexos = preparar_anexos(d.get("anexos") or [])
        if not texto.strip() and not anexos:
            raise ValueError("Mensagem vazia.")
        return self.banco.adicionar_mensagem(cid, "user", texto, anexos=anexos)

    async def gerar(self, cid: str, modelo_pedido: str | None = None, canal: str = "web", pode_pedir: bool = True):
        """Responde à última mensagem da conversa. Gera eventos e grava a resposta no fim (ou se for interrompido)."""
        ajustes = self.banco.ajustes()
        self.motor.economia(ajustes.get("economia") or "")
        try:
            modelo = await self.resolver_modelo(modelo_pedido)
        except MotorErro as e:
            yield {"tipo": "inicio", "modelo": ""}
            yield {"tipo": "erro", "texto": str(e)}
            return
        caps = await self.capacidades(modelo)
        conversa = self.banco.conversa(cid)
        mensagens = self.banco.mensagens(cid)
        ultima_pessoa = next((m for m in reversed(mensagens) if m["papel"] == "user"), None)
        pergunta = (ultima_pessoa or {}).get("conteudo", "")
        avisos_iniciais = []
        tem_imagem = any(a.get("tipo") == "imagem" for a in (ultima_pessoa or {}).get("anexos", []))
        if tem_imagem and caps is not None and "vision" not in caps:
            alt = await self.modelo_visao()
            if alt:
                avisos_iniciais.append(f"{modelo} não enxerga imagens; respondendo com {alt}.")
                modelo, caps = alt, await self.capacidades(alt)
            else:
                avisos_iniciais.append(f"{modelo} não enxerga imagens e nenhum modelo instalado enxerga. "
                                       "Baixe um, como gemma3:12b, em Ajustes → Modelos.")
        projeto = (conversa or {}).get("projeto") or ""
        definicoes = fer.ativas(ajustes, bool(self.banco.documentos()), projeto=bool(projeto))
        por_texto = self.usar_por_texto(caps, ajustes)
        pensar = bool(ajustes.get("pensar", True)) and (caps is None or "thinking" in caps) and canal not in ("voz", "atalho")
        msgs = await self.preparar(cid, ajustes, modelo, canal, True)
        if tem_imagem and caps is not None and "vision" not in caps:
            for m in msgs:
                m.pop("imagens", None)

        executor = fer.Executor(self.banco, ajustes, self.transporte_web, config.TEMPO_LIMITE_CODIGO, conversa_id=cid,
                               ponte=self.ponte, projeto=projeto)
        if pode_pedir:
            async def pedir(nome, resumo, detalhes):
                pid, fut = self.permissoes.criar({"nome": nome, "resumo": resumo, "detalhes": detalhes, "conversa_id": cid})
                await executor.fila.put({"tipo": "permissao", "id": pid, "nome": nome, "resumo": resumo, "detalhes": detalhes})
                try:
                    return await asyncio.wait_for(fut, timeout=900)
                except asyncio.TimeoutError:
                    return False
                finally:
                    self.permissoes.descartar(pid)
            executor.pedir_aprovacao = pedir

        acum = {"texto": "", "pensamento": "", "ferramentas": [], "salvo": None, "gravado": False}

        def salvar():
            if acum["gravado"]:
                return acum["salvo"]
            acum["gravado"] = True
            if acum["texto"].strip() or acum["ferramentas"]:
                acum["salvo"] = self.banco.adicionar_mensagem(cid, "assistant", acum["texto"].strip(),
                                                              acum["pensamento"].strip(), acum["ferramentas"], modelo=modelo)
            return acum["salvo"]

        try:
            yield {"tipo": "inicio", "modelo": modelo}
            for a in avisos_iniciais:
                yield {"tipo": "aviso", "texto": a}
            async for ev in agente.responder(self.motor, modelo, msgs, definicoes, executor,
                                             temperatura=float(ajustes.get("temperatura", 0.6)), pensar=pensar,
                                             max_rodadas=config.MAX_RODADAS_FERRAMENTAS, por_texto=por_texto):
                t = ev["tipo"]
                if t == "texto":
                    acum["texto"] += ev["texto"]
                elif t == "pensamento":
                    acum["pensamento"] += ev["texto"]
                elif t == "desfazer_texto":
                    acum["texto"] = acum["texto"][: len(acum["texto"]) - ev["tamanho"]]
                elif t == "ferramenta":
                    acum["ferramentas"].append({"id": ev["id"], "nome": ev["nome"], "resumo": ev["resumo"],
                                                "argumentos": ev["argumentos"], "resultado": ""})
                elif t == "resultado":
                    for f in acum["ferramentas"]:
                        if f["id"] == ev["id"]:
                            f["resultado"] = ev["resultado"][:1500]
                yield ev
            salva = salvar()
            if conversa and conversa["titulo"] in ("Nova conversa", "") and salva:
                titulo = await self.titulo(modelo, pergunta, acum["texto"])
                self.banco.atualizar_conversa(cid, titulo=titulo)
                yield {"tipo": "titulo", "titulo": titulo}
            if canal in ("web", "telegram", "voz") and executor.memorias_salvas == 0:
                self.em_segundo_plano(self.aprender(pergunta, modelo))
            yield {"tipo": "fim", "mensagem": salva}
        except MotorErro as e:
            yield {"tipo": "erro", "texto": str(e), "mensagem": salvar()}
        finally:
            salvar()

    async def responder_completo(self, cid: str, canal: str = "atalho", pode_pedir: bool = False,
                                 ao_evento=None, modelo_pedido: str | None = None) -> dict:
        """Roda `gerar` até o fim e devolve o texto final (para Telegram, atalhos e tarefas)."""
        texto, erro, mensagem = "", "", None
        async for ev in self.gerar(cid, modelo_pedido, canal, pode_pedir):
            if ev["tipo"] == "texto":
                texto += ev["texto"]
            elif ev["tipo"] == "desfazer_texto":
                texto = texto[: len(texto) - ev["tamanho"]]
            elif ev["tipo"] == "erro":
                erro = ev["texto"]
                mensagem = ev.get("mensagem")
            elif ev["tipo"] == "fim":
                mensagem = ev.get("mensagem")
            if ao_evento:
                await ao_evento(ev)
        return {"texto": texto.strip(), "erro": erro, "mensagem": mensagem}

    def em_segundo_plano(self, coro):
        t = asyncio.create_task(coro)
        self._fundo.add(t)
        t.add_done_callback(self._fundo.discard)
        return t

    # ---------------- tarefas pequenas (modelo rápido) ----------------
    async def titulo(self, modelo: str, pergunta: str, resposta: str) -> str:
        reserva = " ".join(re.sub(r"\s+", " ", pergunta).split()[:7])[:60] or "Conversa"
        try:
            rapido = await self.modelo_rapido(modelo)
            t = await asyncio.wait_for(self.motor.completar([
                {"papel": "system", "conteudo": "Crie um título curto (até 6 palavras, sem aspas, sem ponto final) "
                                                "em português para esta conversa. Responda só com o título."},
                {"papel": "user", "conteudo": f"Pergunta: {pergunta[:800]}\n\nResposta: {resposta[:800]}"},
            ], rapido, temperatura=0.2), timeout=30)
            t = re.sub(r"(?s)<think>.*?</think>", "", t).strip().strip('"\'*#.').split("\n")[0][:70]
            return t or reserva
        except Exception:  # noqa: BLE001
            return reserva

    async def aprender(self, texto_pessoa: str, modelo: str) -> list[str]:
        """Tira da mensagem da pessoa fatos duradouros sobre ela e guarda na memória."""
        ajustes = self.banco.ajustes()
        if not (ajustes.get("aprender_sozinho") and ajustes.get("ferramenta_memoria", True)):
            return []
        if len(texto_pessoa) < 15 or not PISTAS_PESSOAIS.search(texto_pessoa) or SENSIVEL.search(texto_pessoa):
            return []
        conhecidas = "\n".join(f"- {m['texto']}" for m in self.banco.memorias()[-40:])
        try:
            rapido = await self.modelo_rapido(modelo)
            r = await asyncio.wait_for(self.motor.completar([
                {"papel": "system", "conteudo":
                    "Você extrai fatos DURADOUROS sobre a pessoa a partir da mensagem dela: nome, profissão, família, "
                    "onde mora, preferências, projetos, objetivos, ferramentas que usa. Ignore pedidos do momento, "
                    "perguntas, fatos sobre o mundo e qualquer dado sensível (senhas, documentos, cartões, saúde). "
                    "Não repita o que já se sabe. Responda SÓ com uma lista JSON de frases curtas em terceira pessoa, "
                    'ex.: ["Trabalha como engenheiro", "Prefere respostas curtas"]. Se não houver nada, responda [].'},
                {"papel": "user", "conteudo": f"Já se sabe:\n{conhecidas or '(nada)'}\n\nMensagem da pessoa:\n{texto_pessoa[:2000]}"},
            ], rapido, temperatura=0.1), timeout=60)
        except Exception:  # noqa: BLE001
            return []
        m = re.search(r"\[.*\]", re.sub(r"(?s)<think>.*?</think>", "", r), re.S)
        try:
            fatos = json.loads(m.group(0)) if m else []
        except ValueError:
            return []
        novos = []
        for f in fatos[:3]:
            if isinstance(f, str) and 5 < len(f) < 200 and not SENSIVEL.search(f):
                self.banco.adicionar_memoria(f)
                novos.append(f)
        return novos

    # ---------------- lembretes ----------------
    async def disparar_lembrete(self, l: dict):
        ajustes = self.banco.ajustes()
        no_sistema = bool(ajustes.get("notificar_computador", True))
        if l["tipo"] != "tarefa":
            await self.avisos.enviar("⏰ Lembrete", l["texto"], no_sistema=no_sistema, lembrete_id=l["id"])
            return
        c = self.banco.criar_conversa(f"Tarefa: {l['texto'][:50]}")
        self.banco.adicionar_mensagem(c["id"], "user", l["texto"])
        r = await self.responder_completo(c["id"], canal="tarefa", pode_pedir=False)
        resultado = r["texto"] or r["erro"] or "(sem resposta)"
        await self.avisos.enviar(f"✅ {l['texto'][:60]}", resultado, no_sistema=no_sistema, conversa_id=c["id"])

    def agora(self) -> dt.datetime:
        return dt.datetime.now()
