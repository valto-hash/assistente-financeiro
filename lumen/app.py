"""Servidor do Lumen: a tela de conversa, a API interna e uma API no formato da OpenAI para seus outros projetos.

Rodar:  python app.py      (depois abra http://127.0.0.1:7860)
"""
import asyncio
import base64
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

import agente  # noqa: E402
import config  # noqa: E402
import ferramentas as fer  # noqa: E402
import persona  # noqa: E402
from banco import Banco  # noqa: E402
from motor import MotorErro, criar_motor  # noqa: E402

LOCAIS = {"127.0.0.1", "::1", "localhost"}
LIMITE_ANEXO = 12 * 1024 * 1024


def _sse(d: dict) -> str:
    return f"data: {json.dumps(d, ensure_ascii=False)}\n\n"


def criar_app(banco: Banco | None = None, motor=None, transporte_web=None, chave: str | None = None) -> FastAPI:
    banco = banco or Banco(config.PASTA_DADOS / "lumen.db")
    motor = motor or criar_motor(config.MOTOR, config.OLLAMA_URL, config.MOTOR_URL)
    chave = chave or config.chave_api()
    app = FastAPI(title=config.NOME, docs_url="/v1/docs", redoc_url=None)
    cache = {"modelos": [], "quando": 0.0, "erro": ""}

    # ---------------- segurança ----------------
    def _chave_ok(request: Request) -> bool:
        h = request.headers.get("authorization", "")
        token = h[7:].strip() if h.lower().startswith("bearer ") else request.headers.get("x-chave", "")
        return bool(token) and secrets.compare_digest(token, chave)

    def _local(request: Request) -> bool:
        return (request.client.host if request.client else "") in LOCAIS and not config.EXIGIR_CHAVE

    @app.middleware("http")
    async def guarda(request: Request, call_next):
        p = request.url.path
        if p.startswith("/v1/") and p != "/v1/docs" and p != "/openapi.json" and not _chave_ok(request):
            return JSONResponse({"error": {"message": "Chave inválida. Use 'Authorization: Bearer <sua chave do Lumen>'."}},
                                status_code=401)
        if p.startswith("/api/") and p != "/api/saude" and not (_local(request) or _chave_ok(request)):
            return JSONResponse({"detail": "chave"}, status_code=401)
        return await call_next(request)

    # ---------------- modelos ----------------
    async def modelos_instalados(forcar=False) -> list[dict]:
        if forcar or time.time() - cache["quando"] > 20:
            try:
                cache["modelos"] = await motor.modelos()
                cache["erro"] = ""
            except MotorErro as e:
                cache["modelos"], cache["erro"] = [], str(e)
            cache["quando"] = time.time()
        return cache["modelos"]

    async def resolver_modelo(pedido: str | None = None) -> str:
        instalados = [m["nome"] for m in await modelos_instalados()]
        desejado = (pedido or banco.ajustes().get("modelo") or config.MODELO or "auto").strip()
        if desejado not in ("", "auto", "lumen"):
            if not instalados or desejado in instalados or f"{desejado}:latest" in instalados:
                return desejado
        for pref in config.PREFERENCIA:
            for n in instalados:
                if n == pref or n.startswith(pref):
                    return n
        if instalados:
            return instalados[0]
        raise MotorErro(cache["erro"] or "Nenhum modelo instalado. Abra Ajustes → Modelos e baixe um.")

    def _sistema(ajustes, com_ferramentas):
        return persona.montar_sistema(config.NOME, ajustes, banco.memorias(), com_ferramentas)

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
    async def estado(request: Request):
        instalados = await modelos_instalados(forcar=True)
        try:
            modelo = await resolver_modelo()
        except MotorErro:
            modelo = ""
        return {
            "nome": config.NOME, "motor": motor.nome, "motor_ok": not cache["erro"], "erro_motor": cache["erro"],
            "modelo": modelo, "modelos": instalados, "ajustes": banco.ajustes(),
            "ram_gb": round(config.memoria_ram_gb(), 1), "recomendado": config.modelo_recomendado(),
            "sugeridos": config.MODELOS_SUGERIDOS, "tem_documentos": bool(banco.documentos()),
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
        return {"chave": chave, "url_base": f"{base}/v1"}

    # ---------------- modelos ----------------
    @app.get("/api/modelos")
    async def ver_modelos():
        return {"instalados": await modelos_instalados(forcar=True), "sugeridos": config.MODELOS_SUGERIDOS,
                "recomendado": config.modelo_recomendado(), "ram_gb": round(config.memoria_ram_gb(), 1),
                "erro": cache["erro"]}

    @app.post("/api/modelos/baixar")
    async def baixar_modelo(d: dict = Body(...)):
        nome = str(d.get("nome", "")).strip()
        if not re.fullmatch(r"[\w.\-/:]+", nome):
            raise HTTPException(400, "Nome de modelo inválido.")

        async def gerar():
            try:
                async for p in motor.baixar(nome):
                    yield _sse(p)
                cache["quando"] = 0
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
        banco.atualizar_conversa(cid, **campos)
        return banco.conversa(cid)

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

    async def _titulo(cid: str, modelo: str, pergunta: str, resposta: str) -> str:
        reserva = " ".join(re.sub(r"\s+", " ", pergunta).split()[:7])[:60] or "Conversa"
        try:
            t = await asyncio.wait_for(motor.completar([
                {"papel": "system", "conteudo": "Crie um título curto (até 6 palavras, sem aspas, sem ponto final) "
                                                "em português para esta conversa. Responda só com o título."},
                {"papel": "user", "conteudo": f"Pergunta: {pergunta[:800]}\n\nResposta: {resposta[:800]}"},
            ], modelo, temperatura=0.2), timeout=30)
            t = re.sub(r"(?s)<think>.*?</think>", "", t).strip().strip('"\'*#.').split("\n")[0][:70]
            return t or reserva
        except Exception:  # noqa: BLE001
            return reserva

    @app.post("/api/conversas/{cid}/responder")
    async def responder(cid: str, d: dict = Body(...)):
        c = banco.conversa(cid)
        if not c:
            raise HTTPException(404, "Conversa não encontrada.")
        acao = d.get("acao", "nova")
        texto = str(d.get("texto") or "")
        historico = banco.mensagens(cid)
        msg_usuario = None
        if acao == "regenerar":
            ultimas = [m for m in historico if m["papel"] == "assistant"]
            if ultimas:
                banco.apagar_mensagens_desde(cid, ultimas[-1]["id"])
        elif acao == "editar":
            original = next((m for m in historico if m["id"] == d.get("mensagem_id")), None)
            if not original:
                raise HTTPException(404, "Mensagem não encontrada.")
            anexos = original["anexos"] if d.get("anexos") is None else _preparar_anexos(d["anexos"])
            banco.apagar_mensagens_desde(cid, original["id"])
            msg_usuario = banco.adicionar_mensagem(cid, "user", texto, anexos=anexos)
        else:
            anexos = _preparar_anexos(d.get("anexos") or [])
            if not texto.strip() and not anexos:
                raise HTTPException(400, "Mensagem vazia.")
            msg_usuario = banco.adicionar_mensagem(cid, "user", texto, anexos=anexos)

        ajustes = banco.ajustes()
        try:
            modelo = await resolver_modelo(d.get("modelo"))
        except MotorErro as e:
            erro = str(e)

            async def so_erro():
                yield _sse({"tipo": "inicio", "mensagem_usuario": msg_usuario, "modelo": ""})
                yield _sse({"tipo": "erro", "texto": erro})

            return StreamingResponse(so_erro(), media_type="text/event-stream")

        definicoes = fer.ativas(ajustes, bool(banco.documentos()))
        msgs = [{"papel": "system", "conteudo": _sistema(ajustes, True)}] + agente.converter_historico(banco.mensagens(cid))
        msgs = agente.recortar(msgs)
        executor = fer.Executor(banco, ajustes, transporte_web, config.TEMPO_LIMITE_CODIGO)
        primeira = c["titulo"] == "Nova conversa"
        pergunta = next((m["conteudo"] for m in reversed(banco.mensagens(cid)) if m["papel"] == "user"), texto)

        async def gerar():
            acum = {"texto": "", "pensamento": "", "ferramentas": [], "salvo": False}

            def salvar():
                if acum["salvo"]:
                    return None
                acum["salvo"] = True
                if not (acum["texto"].strip() or acum["ferramentas"]):
                    return None
                return banco.adicionar_mensagem(cid, "assistant", acum["texto"].strip(), acum["pensamento"].strip(),
                                                acum["ferramentas"], modelo=modelo)

            try:
                yield _sse({"tipo": "inicio", "mensagem_usuario": msg_usuario, "modelo": modelo})
                async for ev in agente.responder(motor, modelo, msgs, definicoes, executor,
                                                 temperatura=float(ajustes.get("temperatura", 0.6)),
                                                 pensar=bool(ajustes.get("pensar", True)),
                                                 sistema_sem_ferramentas=_sistema(ajustes, False),
                                                 max_rodadas=config.MAX_RODADAS_FERRAMENTAS):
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
                    yield _sse(ev)
                salva = salvar()
                if primeira and salva:
                    titulo = await _titulo(cid, modelo, pergunta, acum["texto"])
                    banco.atualizar_conversa(cid, titulo=titulo)
                    yield _sse({"tipo": "titulo", "titulo": titulo})
                yield _sse({"tipo": "fim", "mensagem": salva})
            except MotorErro as e:
                salva = salvar()
                yield _sse({"tipo": "erro", "texto": str(e), "mensagem": salva})
            finally:
                salvar()  # se a pessoa clicou em parar, guarda o que já veio

        return StreamingResponse(gerar(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---------------- API compatível com a OpenAI (para seus outros projetos) ----------------
    @app.get("/v1/models")
    async def v1_modelos():
        lista = [{"id": "lumen", "object": "model", "owned_by": "voce"}]
        lista += [{"id": m["nome"], "object": "model", "owned_by": "voce"} for m in await modelos_instalados()]
        return {"object": "list", "data": lista}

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
            modelo = await resolver_modelo(d.get("model"))
        except MotorErro as e:
            return JSONResponse({"error": {"message": str(e)}}, status_code=503)
        msgs = [_de_openai(m) for m in d.get("messages") or []]
        if not msgs:
            return JSONResponse({"error": {"message": "Envie 'messages'."}}, status_code=400)
        ajustes = banco.ajustes()
        ajustes_api = dict(ajustes, ferramenta_memoria=bool(opcoes.get("memoria", False)),
                           ferramenta_codigo=bool(opcoes.get("codigo", False)) and ajustes.get("ferramenta_codigo", False),
                           ferramenta_web=bool(opcoes.get("web", True)) and ajustes.get("ferramenta_web", True))
        ferramentas_cliente = d.get("tools")
        usar_nossas = not ferramentas_cliente and bool(opcoes.get("ferramentas", True))
        definicoes = ferramentas_cliente or (fer.ativas(ajustes_api, bool(banco.documentos())) if usar_nossas else [])
        if opcoes.get("persona", True) and msgs[0]["papel"] != "system":
            msgs.insert(0, {"papel": "system", "conteudo": _sistema(ajustes_api, usar_nossas)})
        temperatura = float(d.get("temperature", ajustes.get("temperatura", 0.6)))
        pensar = bool(opcoes.get("pensar", False))
        executor = fer.Executor(banco, ajustes_api, transporte_web, config.TEMPO_LIMITE_CODIGO)
        ident, criado = "chatcmpl-" + uuid.uuid4().hex[:24], int(time.time())

        async def eventos():
            if ferramentas_cliente:  # o projeto trouxe as próprias ferramentas: devolvemos as chamadas para ele rodar
                async for ev in motor.conversar(msgs, modelo, ferramentas=ferramentas_cliente, temperatura=temperatura,
                                                pensar=pensar, contexto=agente.tamanho_contexto(msgs)):
                    yield ev
            else:
                async for ev in agente.responder(motor, modelo, msgs, definicoes, executor, temperatura, pensar,
                                                 _sistema(ajustes_api, False), config.MAX_RODADAS_FERRAMENTAS):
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
                    async for ev in eventos():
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
            async for ev in eventos():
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
