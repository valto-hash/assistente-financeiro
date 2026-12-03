"""Servidor do Lumen: a tela de conversa, a API interna, os atalhos do celular, o Telegram, os lembretes
e uma API no formato da OpenAI para seus outros projetos.

Rodar:  python app.py      (depois abra http://127.0.0.1:7860)
"""
import asyncio
import base64
import contextlib
import json
import os
import re
import secrets
import sys
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from fastapi import Body, FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import httpx  # noqa: E402

import agente  # noqa: E402
import computador as pc  # noqa: E402
import config  # noqa: E402
import ferramentas as fer  # noqa: E402
import lembretes as lb  # noqa: E402
from banco import Banco  # noqa: E402
from motor import MotorErro, criar_motor  # noqa: E402
from nucleo import Nucleo  # noqa: E402
from telegram import Telegram  # noqa: E402

LOCAIS = {"127.0.0.1", "::1", "localhost"}
LIMITE_ANEXO = 12 * 1024 * 1024


def _sse(d: dict) -> str:
    return f"data: {json.dumps(d, ensure_ascii=False)}\n\n"


def criar_app(banco: Banco | None = None, motor=None, transporte_web=None, chave: str | None = None,
              transporte_telegram=None, iniciar_tarefas: bool = True) -> FastAPI:
    banco = banco or Banco(config.PASTA_DADOS / "lumen.db")
    motor = motor or criar_motor(config.MOTOR, config.OLLAMA_URL, config.MOTOR_URL)
    chave = chave or config.chave_api()
    nucleo = Nucleo(banco, motor, transporte_web)
    telegram = Telegram(nucleo, transporte_telegram)
    agendador = lb.Agendador(banco, nucleo.disparar_lembrete)

    @contextlib.asynccontextmanager
    async def ciclo(_app):
        if iniciar_tarefas:
            agendador.iniciar()
            telegram.iniciar()
        yield
        agendador.parar()
        telegram.parar()

    app = FastAPI(title=config.NOME, docs_url="/v1/docs", redoc_url=None, lifespan=ciclo)
    app.state.nucleo, app.state.telegram, app.state.agendador = nucleo, telegram, agendador

    # ---------------- segurança ----------------
    def _chave_ok(request: Request) -> bool:
        h = request.headers.get("authorization", "")
        token = h[7:].strip() if h.lower().startswith("bearer ") else request.headers.get("x-chave", "")
        token = token or request.headers.get("x-api-key", "")  # o Claude Code manda a chave assim
        token = token or request.query_params.get("chave", "")
        return bool(token) and secrets.compare_digest(token, chave)

    PROXY = ("x-forwarded-for", "forwarded", "x-forwarded-host", "x-real-ip", "tailscale-funnel-request", "cf-connecting-ip")

    def _local(request: Request) -> bool:
        # Pedido que passou por proxy ou túnel (Tailscale Funnel, Cloudflare, Caddy) veio de fora, mesmo chegando
        # pelo 127.0.0.1: nunca é tratado como local.
        if any(h in request.headers for h in PROXY):
            return False
        return (request.client.host if request.client else "") in LOCAIS and not config.EXIGIR_CHAVE

    falhas: dict[str, list[float]] = {}

    def _origem(request: Request) -> str:
        fwd = request.headers.get("x-forwarded-for", "")
        return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")

    def _bloqueado(request: Request) -> bool:
        agora = time.time()
        lista = [t for t in falhas.get(_origem(request), []) if agora - t < 600]
        falhas[_origem(request)] = lista
        return len(lista) >= 30

    def _negar(request: Request, corpo: dict) -> JSONResponse:
        falhas.setdefault(_origem(request), []).append(time.time())
        if len(falhas) > 5000:
            falhas.clear()
        return JSONResponse(corpo, status_code=401)

    @app.middleware("http")
    async def guarda(request: Request, call_next):
        p = request.url.path
        if (p.startswith("/v1/") or p.startswith("/api/")) and _bloqueado(request):
            return JSONResponse({"detail": "Muitas tentativas com chave errada. Espere 10 minutos."}, status_code=429)
        if p.startswith("/v1/") and p not in ("/v1/docs",) and not _chave_ok(request):
            return _negar(request, {"type": "error", "error": {
                "type": "authentication_error", "message": "Chave inválida. Use 'Authorization: Bearer <sua chave do Lumen>'."}})
        if p.startswith("/api/ponte/") and not _chave_ok(request):  # a ponte age no computador: sempre com chave
            return _negar(request, {"detail": "chave"})
        if p.startswith("/api/") and p != "/api/saude" and not (_local(request) or _chave_ok(request)):
            return _negar(request, {"detail": "chave"})
        return await call_next(request)

    # ---------------- páginas ----------------
    @app.get("/")
    async def inicio():
        return FileResponse(AQUI / "static" / "index.html")

    @app.get("/manifest.webmanifest")
    async def manifesto():
        return JSONResponse({
            "name": config.NOME, "short_name": config.NOME, "start_url": "/", "display": "standalone",
            "background_color": "#0b0d17", "theme_color": "#0b0d17",
            "icons": [{"src": "/static/icone.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
        }, media_type="application/manifest+json")

    app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")

    @app.get("/api/saude")
    async def saude():
        return {"ok": True, "nome": config.NOME}

    @app.get("/api/estado")
    async def estado():
        instalados = await nucleo.modelos_instalados(forcar=True)
        try:
            modelo = await nucleo.resolver_modelo()
        except MotorErro:
            modelo = ""
        return {
            "nome": config.NOME, "motor": motor.nome, "motor_ok": not nucleo.erro_motor, "erro_motor": nucleo.erro_motor,
            "modelo": modelo, "modelos": instalados, "ajustes": banco.ajustes(),
            "ram_gb": round(config.memoria_ram_gb(), 1), "gpu_gb": round(config.memoria_gpu_gb(), 1),
            "recomendado": config.modelo_recomendado(bool(banco.ajustes().get("economia"))),
            "sugeridos": config.MODELOS_SUGERIDOS, "tem_documentos": bool(banco.documentos()),
            "sistema": pc.sistema(), "telegram": telegram.estado(), "lembretes": len(banco.lembretes()),
        }

    # ---------------- ajustes, memória, documentos ----------------
    @app.get("/api/ajustes")
    async def ver_ajustes():
        return banco.ajustes()

    @app.put("/api/ajustes")
    async def mudar_ajustes(novos: dict = Body(...)):
        return banco.salvar_ajustes(novos)

    @app.get("/api/memorias")
    async def ver_memorias():
        return banco.memorias()

    @app.post("/api/memorias")
    async def nova_memoria(d: dict = Body(...)):
        texto = str(d.get("texto", "")).strip()
        if not texto:
            raise HTTPException(400, "Escreva o que devo lembrar.")
        return banco.adicionar_memoria(texto)

    @app.delete("/api/memorias/{mid}")
    async def apagar_memoria(mid: str):
        banco.apagar_memoria(mid)
        return {"ok": True}

    @app.get("/api/documentos")
    async def ver_documentos():
        return banco.documentos()

    @app.post("/api/documentos")
    async def novo_documento(d: dict = Body(...)):
        nome = str(d.get("nome") or "documento")[:200]
        texto = _texto_de_anexo(d)
        if not texto.strip():
            raise HTTPException(400, "Não encontrei texto nesse arquivo.")
        return banco.adicionar_documento(nome, texto)

    @app.delete("/api/documentos/{did}")
    async def apagar_documento(did: str):
        banco.apagar_documento(did)
        return {"ok": True}

    @app.get("/api/chave")
    async def ver_chave(request: Request):
        base = str(request.base_url).rstrip("/")
        return {"chave": chave, "url_base": f"{base}/v1", "url_atalho": f"{base}/api/atalho"}

    # ---------------- habilidades ----------------
    @app.get("/api/habilidades")
    async def ver_habilidades():
        import habilidades

        return habilidades.carregar()

    @app.post("/api/habilidades")
    async def salvar_habilidade(d: dict = Body(...)):
        import habilidades

        if not str(d.get("nome", "")).strip() or not str(d.get("texto", "")).strip():
            raise HTTPException(400, "Dê um nome e escreva o guia.")
        return habilidades.salvar(str(d["nome"]), str(d.get("descricao", "")), str(d.get("gatilhos", "")), str(d["texto"]))

    @app.delete("/api/habilidades/{nome}")
    async def apagar_habilidade(nome: str):
        import habilidades

        return {"ok": habilidades.apagar(nome)}

    # ---------------- modelos ----------------
    @app.get("/api/modelos")
    async def ver_modelos():
        return {"instalados": await nucleo.modelos_instalados(forcar=True), "sugeridos": config.MODELOS_SUGERIDOS,
                "recomendado": config.modelo_recomendado(bool(banco.ajustes().get("economia"))),
                "ram_gb": round(config.memoria_ram_gb(), 1), "gpu_gb": round(config.memoria_gpu_gb(), 1),
                "erro": nucleo.erro_motor}

    @app.post("/api/modelos/baixar")
    async def baixar_modelo(d: dict = Body(...)):
        nome = str(d.get("nome", "")).strip()
        if not re.fullmatch(r"[\w.\-/:]+", nome):
            raise HTTPException(400, "Nome de modelo inválido.")

        async def gerar():
            try:
                async for p in motor.baixar(nome):
                    yield _sse(p)
                nucleo.esquecer_modelos()
                yield _sse({"status": "pronto", "porcentagem": 100, "fim": True})
            except MotorErro as e:
                yield _sse({"erro": str(e), "fim": True})

        return StreamingResponse(gerar(), media_type="text/event-stream")

    # ---------------- conversas ----------------
    @app.get("/api/conversas")
    async def listar(busca: str = ""):
        return banco.buscar_conversas(busca) if busca.strip() else banco.conversas()

    @app.post("/api/conversas")
    async def nova_conversa():
        return banco.criar_conversa()

    @app.get("/api/conversas/{cid}")
    async def abrir(cid: str):
        c = banco.conversa(cid)
        if not c:
            raise HTTPException(404, "Conversa não encontrada.")
        return {"conversa": c, "mensagens": banco.mensagens(cid)}

    @app.patch("/api/conversas/{cid}")
    async def renomear(cid: str, d: dict = Body(...)):
        campos = {}
        if "titulo" in d:
            campos["titulo"] = str(d["titulo"])[:120] or "Sem título"
        if "fixada" in d:
            campos["fixada"] = 1 if d["fixada"] else 0
        if "projeto" in d:
            campos["projeto"] = _validar_projeto(str(d["projeto"] or "").strip())
        banco.atualizar_conversa(cid, **campos)
        return banco.conversa(cid)

    def _validar_projeto(caminho: str) -> str:
        if not caminho:
            return ""
        if nucleo.ponte:  # a pasta está no computador da pessoa: a ponte confere quando usar
            return caminho[:500]
        try:
            p = pc.resolver(caminho, banco.ajustes().get("pastas_permitidas") or [])
        except pc.ErroCaminho as e:
            raise HTTPException(400, str(e))
        if not p.is_dir():
            raise HTTPException(400, f"A pasta {p} não existe.")
        return str(p)

    @app.delete("/api/conversas/{cid}")
    async def apagar(cid: str):
        banco.apagar_conversa(cid)
        return {"ok": True}

    @app.get("/api/conversas/{cid}/exportar")
    async def exportar(cid: str):
        c = banco.conversa(cid)
        if not c:
            raise HTTPException(404)
        partes = [f"# {c['titulo']}\n"]
        for m in banco.mensagens(cid):
            quem = "Você" if m["papel"] == "user" else config.NOME
            partes.append(f"**{quem}:**\n\n{m['conteudo']}\n")
        nome = re.sub(r"[^\w\-]+", "_", c["titulo"])[:60] or "conversa"
        return PlainTextResponse("\n".join(partes), media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{nome}.md"'})

    def _texto_de_anexo(a: dict) -> str:
        if a.get("texto") is not None:
            return str(a["texto"])
        dados = a.get("dados") or ""
        try:
            bruto = base64.b64decode(dados)
        except ValueError:
            raise HTTPException(400, "Arquivo corrompido.")
        if len(bruto) > LIMITE_ANEXO:
            raise HTTPException(413, "Arquivo grande demais (máximo 12 MB).")
        nome = (a.get("nome") or "").lower()
        if a.get("tipo") == "pdf" or nome.endswith(".pdf") or bruto[:4] == b"%PDF":
            return fer.ler_pdf(bruto)
        return bruto.decode("utf-8", "replace")

    def _preparar_anexos(anexos: list) -> list[dict]:
        saida = []
        for a in (anexos or [])[:10]:
            if a.get("tipo") == "imagem":
                if len(a.get("dados") or "") > LIMITE_ANEXO * 4 // 3:
                    raise HTTPException(413, "Imagem grande demais.")
                saida.append({"tipo": "imagem", "nome": a.get("nome", "imagem"), "dados": a.get("dados", ""),
                              "mime": a.get("mime", "image/png")})
            else:
                saida.append({"tipo": "texto", "nome": a.get("nome", "arquivo"), "texto": _texto_de_anexo(a)})
        return saida

    @app.post("/api/conversas/{cid}/responder")
    async def responder(cid: str, d: dict = Body(...)):
        try:
            msg_usuario = nucleo.registrar(cid, d, _preparar_anexos)
        except LookupError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))
        canal = d.get("canal") if d.get("canal") in ("web", "voz") else "web"

        async def gerar():
            async for ev in nucleo.gerar(cid, d.get("modelo"), canal):
                if ev["tipo"] == "inicio":
                    ev = dict(ev, mensagem_usuario=msg_usuario)
                yield _sse(ev)

        return StreamingResponse(gerar(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---------------- avaliações e treino ----------------
    @app.post("/api/mensagens/{mid}/avaliar")
    async def avaliar(mid: str, d: dict = Body(...)):
        nota = str(d.get("nota") or "").strip()
        m = banco.avaliar(mid, int(d.get("avaliacao", 0)), nota)
        if not m:
            raise HTTPException(404, "Resposta não encontrada.")
        if m["avaliacao"] == -1 and nota:  # aprende na hora: vira uma preferência nas instruções
            banco.adicionar_memoria(f"Preferência sobre as respostas: {nota}")
        return {"ok": True, "avaliacao": m["avaliacao"]}

    @app.get("/api/treino")
    async def ver_treino():
        return banco.contagem_avaliacoes()

    @app.get("/api/treino/exportar")
    async def exportar_treino():
        import persona

        sistema = persona.montar_sistema(config.NOME, {}, [], False)
        linhas = [json.dumps(e, ensure_ascii=False) for e in banco.exemplos_treino(sistema)]
        return PlainTextResponse("\n".join(linhas) + ("\n" if linhas else ""), media_type="application/jsonl",
                                 headers={"Content-Disposition": 'attachment; filename="lumen_treino.jsonl"'})

    # ---------------- aprovações e avisos ----------------
    @app.post("/api/permissoes/{pid}")
    async def aprovar(pid: str, d: dict = Body(...)):
        aprovado = bool(d.get("aprovar"))
        info = nucleo.permissoes.responder(pid, aprovado)
        if not info:
            raise HTTPException(404, "Esse pedido já foi respondido ou expirou.")
        if aprovado and d.get("sempre"):
            lib = banco.ajustes().get("ferramentas_liberadas") or []
            if info["nome"] not in lib:
                banco.salvar_ajustes({"ferramentas_liberadas": lib + [info["nome"]]})
        return {"ok": True}

    @app.get("/api/eventos")
    async def eventos(request: Request):
        fila = nucleo.avisos.ouvir()

        async def gerar():
            try:
                yield _sse({"tipo": "conectado"})
                while True:
                    try:
                        ev = await asyncio.wait_for(fila.get(), timeout=25)
                        yield _sse(ev)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                    if await request.is_disconnected():
                        break
            finally:
                nucleo.avisos.sair(fila)

        return StreamingResponse(gerar(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    # ---------------- celular: atalhos (Siri, Google Assistente) e Telegram ----------------
    @app.post("/api/atalho")
    async def atalho(d: dict = Body(...)):
        """Pergunta simples -> resposta em texto. Para Atalhos do iPhone, 'HTTP Shortcuts' do Android etc."""
        texto = str(d.get("texto") or d.get("pergunta") or "").strip()
        if not texto:
            raise HTTPException(400, "Mande {\"texto\": \"sua pergunta\"}.")
        cid = banco.kv("atalho_conversa")
        ultima = banco.kv("atalho_quando", 0) or 0
        if d.get("nova") or not cid or not banco.conversa(cid) or time.time() - ultima > 30 * 60:
            cid = banco.criar_conversa("Pelo atalho do celular")["id"]
            banco.kv_salvar("atalho_conversa", cid)
        banco.kv_salvar("atalho_quando", time.time())
        banco.adicionar_mensagem(cid, "user", texto)
        r = await nucleo.responder_completo(cid, canal="atalho", pode_pedir=False)
        resposta = r["texto"] or r["erro"] or "Não consegui responder agora."
        return {"resposta": re.sub(r"[*_`#]", "", resposta), "conversa_id": cid}

    @app.get("/api/telegram")
    async def ver_telegram():
        return telegram.estado()

    @app.put("/api/telegram")
    async def configurar_telegram(d: dict = Body(...)):
        try:
            return await telegram.configurar(str(d.get("token", "")))
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, f"Não deu certo: {e}")

    @app.post("/api/telegram/codigo")
    async def novo_codigo():
        telegram.novo_codigo()
        return telegram.estado()

    @app.delete("/api/telegram/pareados")
    async def desparear():
        telegram.desparear()
        return telegram.estado()

    # ---------------- lembretes e computador ----------------
    @app.get("/api/lembretes")
    async def ver_lembretes():
        return [dict(l, descricao=lb.descrever(l)) for l in banco.lembretes()]

    @app.post("/api/lembretes")
    async def novo_lembrete(d: dict = Body(...)):
        try:
            quando = lb.interpretar_quando(str(d.get("quando", "")))
        except lb.ErroData as e:
            raise HTTPException(400, str(e))
        repetir = d.get("repetir") if d.get("repetir") in lb.REPETICOES else ""
        l = banco.criar_lembrete(quando.timestamp(), str(d.get("texto", "")), repetir,
                                 "tarefa" if d.get("tipo") == "tarefa" else "aviso")
        return dict(l, descricao=lb.descrever(l))

    @app.delete("/api/lembretes/{lid}")
    async def cancelar_lembrete(lid: str):
        return {"ok": banco.cancelar_lembrete(lid)}

    @app.get("/api/computador")
    async def ver_computador():
        if nucleo.ponte:
            ponte = nucleo.ponte.estado()
            info = await nucleo.ponte.executar("info_sistema", {}, tempo=15) if ponte["conectada"] else \
                "O computador não está conectado. Abra a ponte nele (veja as instruções acima)."
            return {"modo": "ponte", "ponte": ponte, "sistema": ponte["info"].get("sistema", ""),
                    "pasta": ponte["info"].get("pasta", ""), "info": info}
        return {"modo": "local", "sistema": pc.sistema(), "pasta": str(Path.home()),
                "info": await asyncio.to_thread(pc.info_sistema)}

    # ---------------- ponte: o computador da pessoa conectado a um Lumen que roda em outra máquina ----------------
    def _ponte():
        if not nucleo.ponte:
            raise HTTPException(409, "Este Lumen roda no próprio computador (LUMEN_COMPUTADOR=local); a ponte não é usada.")
        return nucleo.ponte

    @app.post("/api/ponte/ola")
    async def ponte_ola(d: dict = Body(...)):
        _ponte().ola(d)
        return {"ok": True, "nome": config.NOME}

    @app.get("/api/ponte/pedidos")
    async def ponte_pedidos(espera: float = 25):
        return {"pedidos": await _ponte().pegar(max(0.0, min(espera, 30.0)))}

    @app.post("/api/ponte/resultado")
    async def ponte_resultado(d: dict = Body(...)):
        return {"ok": _ponte().responder(str(d.get("id", "")), str(d.get("resultado", "")))}

    # ---------------- API compatível com a OpenAI (para seus outros projetos) ----------------
    @app.get("/v1/models")
    async def v1_modelos():
        nomes = ["lumen"] + [m["nome"] for m in await nucleo.modelos_instalados()]
        # serve tanto para clientes no formato da OpenAI quanto para o Claude Code (formato da Anthropic)
        lista = [{"id": n, "object": "model", "type": "model", "display_name": n, "owned_by": "voce",
                  "created_at": "2026-01-01T00:00:00Z"} for n in nomes]
        return {"object": "list", "data": lista, "has_more": False, "first_id": nomes[0], "last_id": nomes[-1]}

    # ---------------- Claude Code oficial (formato da API da Anthropic) ----------------
    # O Ollama (0.14 ou mais novo) já entende o formato da Anthropic. O Lumen confere a SUA chave, escolhe o modelo e
    # repassa: assim o Claude Code original funciona com a sua IA, inclusive pela internet, sem expor o Ollama.
    async def _modelo_para_claude_code(pedido: str) -> str:
        instalados = [m["nome"] for m in await nucleo.modelos_instalados()]
        if pedido in instalados:
            return pedido
        principal = await nucleo.resolver_modelo()  # o modelo escolhido no Lumen
        # O Claude Code usa um modelo "haiku" para tarefas pequenas (títulos, resumos): mandamos para um modelo
        # menor e rápido, para não gastar o modelo forte com isso.
        if any(p in (pedido or "").lower() for p in ("haiku", "small", "fast", "mini", "rapido", "rápido")):
            return await nucleo.modelo_rapido(principal)
        return principal  # "claude-...", "lumen" ou desconhecido: o modelo forte escolhido

    def _erro_anthropic(msg: str, status: int = 400, tipo: str = "invalid_request_error"):
        return JSONResponse({"type": "error", "error": {"type": tipo, "message": msg}}, status_code=status)

    async def _repassar(caminho: str, request: Request):
        if motor.nome != "ollama":
            return _erro_anthropic("O Claude Code precisa do Ollama (0.14 ou mais novo) como motor do Lumen.")
        try:
            corpo = await request.json()
            corpo["model"] = await _modelo_para_claude_code(str(corpo.get("model", "")))
        except MotorErro as e:
            return _erro_anthropic(str(e), 503, "api_error")
        except ValueError:
            return _erro_anthropic("Corpo inválido.")
        cliente = httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=1800, write=120, pool=10),
                                    transport=getattr(motor, "transporte", None))
        try:
            resp = await cliente.send(cliente.build_request("POST", f"{config.OLLAMA_URL}{caminho}", json=corpo), stream=True)
        except httpx.HTTPError as e:
            await cliente.aclose()
            return _erro_anthropic(f"Não consegui falar com o Ollama: {e.__class__.__name__}", 502, "api_error")
        if resp.status_code == 404 and caminho.endswith("count_tokens"):
            await resp.aclose()
            await cliente.aclose()
            return {"input_tokens": max(1, len(json.dumps(corpo, ensure_ascii=False)) // 4)}  # estimativa

        async def gerar():
            try:
                async for pedaco in resp.aiter_bytes():
                    yield pedaco
            finally:
                await resp.aclose()
                await cliente.aclose()

        return StreamingResponse(gerar(), status_code=resp.status_code,
                                 media_type=resp.headers.get("content-type", "application/json"))

    @app.post("/v1/messages")
    async def v1_messages(request: Request):
        return await _repassar("/v1/messages", request)

    @app.post("/v1/messages/count_tokens")
    async def v1_contar_tokens(request: Request):
        return await _repassar("/v1/messages/count_tokens", request)

    def _de_openai(m: dict) -> dict:
        conteudo, imagens = m.get("content") or "", []
        if isinstance(conteudo, list):
            textos = []
            for parte in conteudo:
                if parte.get("type") == "text":
                    textos.append(parte.get("text", ""))
                elif parte.get("type") == "image_url":
                    url = (parte.get("image_url") or {}).get("url", "")
                    if url.startswith("data:") and "," in url:
                        imagens.append(url.split(",", 1)[1])
            conteudo = "\n".join(textos)
        d = {"papel": m.get("role", "user"), "conteudo": conteudo}
        if imagens:
            d["imagens"] = imagens
        if m.get("role") == "tool":
            d["id_chamada"] = m.get("tool_call_id", "")
            d["nome_ferramenta"] = m.get("name", "")
        if m.get("tool_calls"):
            d["chamadas"] = []
            for tc in m["tool_calls"]:
                f = tc.get("function") or {}
                try:
                    args = json.loads(f.get("arguments") or "{}")
                except ValueError:
                    args = {}
                d["chamadas"].append({"id": tc.get("id", ""), "nome": f.get("name", ""), "argumentos": args})
        return d

    @app.post("/v1/chat/completions")
    async def v1_conversar(d: dict = Body(...)):
        opcoes = d.get("lumen") or {}
        try:
            modelo = await nucleo.resolver_modelo(d.get("model"))
        except MotorErro as e:
            return JSONResponse({"error": {"message": str(e)}}, status_code=503)
        msgs = [_de_openai(m) for m in d.get("messages") or []]
        if not msgs:
            return JSONResponse({"error": {"message": "Envie 'messages'."}}, status_code=400)
        ajustes = banco.ajustes()
        # Pela API, um projeto não controla o computador nem grava memórias pessoais, a menos que peça.
        ajustes_api = dict(ajustes, ferramenta_memoria=bool(opcoes.get("memoria", False)),
                           ferramenta_codigo=bool(opcoes.get("codigo", False)) and ajustes.get("ferramenta_codigo", False),
                           ferramenta_web=bool(opcoes.get("web", True)) and ajustes.get("ferramenta_web", True),
                           computador=False, modo_autonomo=False)
        ferramentas_cliente = d.get("tools")
        usar_nossas = not ferramentas_cliente and bool(opcoes.get("ferramentas", True))
        definicoes = ferramentas_cliente or (fer.ativas(ajustes_api, bool(banco.documentos()), api=True) if usar_nossas else [])
        if opcoes.get("persona", True) and msgs[0]["papel"] != "system":
            consulta = next((m["conteudo"] for m in reversed(msgs) if m["papel"] == "user"), "")
            msgs.insert(0, {"papel": "system", "conteudo": nucleo.sistema(ajustes_api, usar_nossas, consulta, "api")})
        caps = await nucleo.capacidades(modelo)
        por_texto = nucleo.usar_por_texto(caps, ajustes) and not ferramentas_cliente
        temperatura = float(d.get("temperature", ajustes.get("temperatura", 0.6)))
        pensar = bool(opcoes.get("pensar", False)) and (caps is None or "thinking" in caps)
        executor = fer.Executor(banco, ajustes_api, transporte_web, config.TEMPO_LIMITE_CODIGO)
        ident, criado = "chatcmpl-" + uuid.uuid4().hex[:24], int(time.time())

        async def eventos_api():
            if ferramentas_cliente:  # o projeto trouxe as próprias ferramentas: devolvemos as chamadas para ele rodar
                async for ev in motor.conversar(msgs, modelo, ferramentas=ferramentas_cliente, temperatura=temperatura,
                                                pensar=pensar, contexto=agente.tamanho_contexto(msgs)):
                    yield ev
            else:
                async for ev in agente.responder(motor, modelo, msgs, definicoes, executor, temperatura, pensar,
                                                 max_rodadas=config.MAX_RODADAS_FERRAMENTAS, por_texto=por_texto):
                    yield ev

        def chamadas_openai(chamadas):
            return [{"index": i, "id": c["id"], "type": "function",
                     "function": {"name": c["nome"], "arguments": json.dumps(c["argumentos"], ensure_ascii=False)}}
                    for i, c in enumerate(chamadas)]

        if d.get("stream"):
            async def gerar():
                def pedaco(delta, fim=None):
                    return _sse({"id": ident, "object": "chat.completion.chunk", "created": criado, "model": modelo,
                                 "choices": [{"index": 0, "delta": delta, "finish_reason": fim}]})

                yield pedaco({"role": "assistant", "content": ""})
                chamadas = []
                try:
                    async for ev in eventos_api():
                        if ev["tipo"] == "texto":
                            yield pedaco({"content": ev["texto"]})
                        elif ev["tipo"] == "chamadas":
                            chamadas += ev["chamadas"]
                except MotorErro as e:
                    yield pedaco({"content": f"\n[erro: {e}]"})
                if chamadas:
                    yield pedaco({"tool_calls": chamadas_openai(chamadas)}, "tool_calls")
                else:
                    yield pedaco({}, "stop")
                yield "data: [DONE]\n\n"

            return StreamingResponse(gerar(), media_type="text/event-stream")

        texto, chamadas, usadas = "", [], []
        try:
            async for ev in eventos_api():
                if ev["tipo"] == "texto":
                    texto += ev["texto"]
                elif ev["tipo"] == "desfazer_texto":
                    texto = texto[: len(texto) - ev["tamanho"]]
                elif ev["tipo"] == "chamadas":
                    chamadas += ev["chamadas"]
                elif ev["tipo"] == "ferramenta":
                    usadas.append(ev["resumo"])
        except MotorErro as e:
            return JSONResponse({"error": {"message": str(e)}}, status_code=502)
        mensagem = {"role": "assistant", "content": texto.strip()}
        if chamadas:
            mensagem["tool_calls"] = chamadas_openai(chamadas)
        return {
            "id": ident, "object": "chat.completion", "created": criado, "model": modelo,
            "choices": [{"index": 0, "message": mensagem, "finish_reason": "tool_calls" if chamadas else "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "lumen": {"ferramentas_usadas": usadas},
        }

    return app


if __name__ == "__main__":
    import uvicorn

    print(f"\n  {config.NOME} está acordando em http://{config.HOST}:{config.PORTA}\n")
    uvicorn.run(criar_app(), host=config.HOST, port=config.PORTA, log_level=os.getenv("LUMEN_LOG", "warning"))
