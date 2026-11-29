"""Testes do Lumen sem internet e sem modelo de verdade: o Ollama e a web são simulados.

Rodar:  cd lumen && python -m pytest testes -q
"""
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agente  # noqa: E402
import ferramentas as fer  # noqa: E402
import persona  # noqa: E402
from app import criar_app  # noqa: E402
from banco import Banco, dividir_em_trechos  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from motor import MotorOllama, MotorOpenAI, SeparadorPensamento  # noqa: E402

CHAVE = "chave-de-teste"
CAB = {"X-Chave": CHAVE}


# ---------------- Ollama simulado ----------------
class OllamaFalso:
    def __init__(self, modelos=("qwen3:8b",), sem_ferramentas=(), sem_pensar=(), caps=None, tamanhos=None):
        self.modelos = list(modelos)
        self.caps = caps or {}
        self.tamanhos = tamanhos or {}
        self.sem_ferramentas = set(sem_ferramentas)
        self.sem_pensar = set(sem_pensar)
        self.pedidos = []

    @staticmethod
    def _linhas(*objs):
        return "\n".join(json.dumps(o) for o in objs).encode() + b"\n"

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m, "size": self.tamanhos.get(m, 5e9), "details": {"parameter_size": "8B"}} for m in self.modelos]})
        if req.url.path == "/api/show":
            m = json.loads(req.content)["model"]
            return httpx.Response(200, json={"capabilities": self.caps[m]}) if m in self.caps else httpx.Response(404, json={"error": "x"})
        if req.url.path == "/api/pull":
            return httpx.Response(200, content=self._linhas({"status": "baixando", "total": 100, "completed": 50},
                                                            {"status": "success"}))
        corpo = json.loads(req.content)
        self.pedidos.append(corpo)
        modelo = corpo["model"]
        if corpo.get("tools") and modelo in self.sem_ferramentas:
            return httpx.Response(400, json={"error": f"registry.ollama.ai/library/{modelo} does not support tools"})
        if "think" in corpo and modelo in self.sem_pensar:
            return httpx.Response(400, json={"error": f"\"{modelo}\" does not support thinking"})
        msgs = corpo["messages"]
        ultima = msgs[-1]
        sistema = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
        if "título curto" in sistema:
            return httpx.Response(200, content=self._linhas({"message": {"content": "Conta de juros"}, "done": True}))
        if ultima["role"] == "tool":
            return httpx.Response(200, content=self._linhas(
                {"message": {"content": "O resultado é "}},
                {"message": {"content": ultima["content"].split("=")[-1].strip() + "."}},
                {"message": {"content": ""}, "done": True}))
        pergunta = ultima["content"].lower()
        if corpo.get("tools") and "quanto" in pergunta:
            return httpx.Response(200, content=self._linhas(
                {"message": {"content": "", "tool_calls": [{"function": {"name": "calcular", "arguments": {"expressao": "1000*1.1**2"}}}]}},
                {"message": {"content": ""}, "done": True}))
        if corpo.get("tools") and "lembre" in pergunta:
            return httpx.Response(200, content=self._linhas(
                {"message": {"content": "", "tool_calls": [{"function": {"name": "salvar_memoria", "arguments": {"fato": "Gosta de café"}}}]}},
                {"done": True, "message": {"content": ""}}))
        if ultima["role"] == "user" and "texto-json" in pergunta and corpo.get("tools"):
            return httpx.Response(200, content=self._linhas(
                {"message": {"content": '<tool_call>{"name": "data_e_hora", "arguments": {}}</tool_call>'}}, {"done": True}))
        if "pense" in pergunta:
            return httpx.Response(200, content=self._linhas(
                {"message": {"content": "<thi"}}, {"message": {"content": "nk>hmm, deixa ver</th"}},
                {"message": {"content": "ink>Pensei: 42"}}, {"done": True}))
        return httpx.Response(200, content=self._linhas(
            {"message": {"content": "Olá! "}}, {"message": {"content": "Sou o Lumen."}}, {"done": True, "message": {"content": ""}}))


def eventos_sse(resposta):
    return [json.loads(l[6:]) for l in resposta.text.split("\n") if l.startswith("data: ") and l[6:] != "[DONE]"]


@pytest.fixture
def ambiente(tmp_path):
    falso = OllamaFalso()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    motor = MotorOllama("http://ollama", httpx.MockTransport(falso))
    app = criar_app(banco=banco, motor=motor, chave=CHAVE)
    return TestClient(app), banco, falso


# ---------------- peças ----------------
def test_separador_pensamento_com_marcas_quebradas():
    s = SeparadorPensamento()
    saida = []
    for p in ["Oi <thi", "nk>raciocínio", " longo</thi", "nk> resposta", " <"]:
        saida += s.alimentar(p)
    saida += s.terminar()
    pens = "".join(t for k, t in saida if k == "pensamento")
    txt = "".join(t for k, t in saida if k == "texto")
    assert pens == "raciocínio longo"
    assert txt == "Oi  resposta <"


def test_calcular_seguro():
    assert fer.calcular("1000*(1+0.1)**2").endswith("= 1210.0000000000002") or "1210" in fer.calcular("1000*(1+0.1)**2")
    assert fer.calcular("sqrt(16)+2^3").endswith("= 12")
    assert "Não consegui" in fer.calcular("__import__('os').system('ls')")
    assert "Não consegui" in fer.calcular("9**99999999")


def test_resultados_busca_duckduckgo():
    pagina = """
    <div class="result results_links web-result"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemplo.com%2Fa&rut=x">Título <b>A</b></a>
    <a class="result__snippet" href="#">Resumo do <b>A</b></a></div>
    <div class="result results_links"><a class="result__a" href="https://b.com">B</a><div class="result__snippet">Resumo B</div></div>"""
    r = fer.extrair_resultados(pagina)
    assert r[0] == {"titulo": "Título A", "url": "https://exemplo.com/a", "resumo": "Resumo do A"}
    assert r[1]["url"] == "https://b.com"


def test_ler_pagina_e_bloqueio_de_rede_interna():
    import asyncio

    def web(req):
        return httpx.Response(200, headers={"content-type": "text/html"},
                              text="<html><head><title>Oi</title><script>x()</script></head><body><p>Texto <b>útil</b></p></body></html>")

    texto = asyncio.run(fer.ler_pagina("https://exemplo.com", httpx.MockTransport(web), checar_endereco=False))
    assert "Título: Oi" in texto and "Texto útil" in texto and "x()" not in texto
    assert "Não posso" in asyncio.run(fer.ler_pagina("http://127.0.0.1:11434/api/tags"))
    assert "Não posso" in asyncio.run(fer.ler_pagina("file:///etc/passwd"))


def test_executar_python_e_limite_de_tempo():
    import asyncio
    assert "4" in asyncio.run(fer.executar_python("print(2+2)"))
    assert "interrompido" in asyncio.run(fer.executar_python("while True: pass", tempo_limite=1))


def test_codigo_desligado_por_padrao(tmp_path):
    import asyncio
    b = Banco(tmp_path / "x.db")
    ex = fer.Executor(b, b.ajustes())
    assert "desligada" in asyncio.run(ex.rodar("executar_python", {"codigo": "print(1)"}))
    nomes = {d["function"]["name"] for d in fer.ativas(b.ajustes(), False)}
    assert "executar_python" not in nomes and "buscar_documentos" not in nomes and "buscar_na_web" in nomes


def test_trechos_e_busca_de_documentos(tmp_path):
    b = Banco(tmp_path / "x.db")
    texto = "\n\n".join([f"Parágrafo {i} sobre assuntos gerais." for i in range(50)] + ["O aluguel vence no dia 10 de cada mês."])
    b.adicionar_documento("contrato.txt", texto, tamanho_trecho=300)
    achados = b.buscar_trechos("quando vence o aluguel?")
    assert achados and "aluguel vence" in achados[0]["texto"]
    assert all(len(t) <= 300 for t in dividir_em_trechos("a " * 2000, 300))


def test_persona_inclui_memorias_e_instrucoes():
    s = persona.montar_sistema("Lumen", {"nome_usuario": "Valter", "instrucoes": "Seja breve."}, [{"texto": "Gosta de café"}], True)
    assert "Lumen" in s and "Valter" in s and "Gosta de café" in s and "Seja breve." in s and "Ferramentas" in s
    assert "Ferramentas:" not in persona.montar_sistema("Lumen", {}, [], False)


def test_recortar_mantem_sistema_e_ultima():
    msgs = [{"papel": "system", "conteudo": "s"}] + [{"papel": "user" if i % 2 == 0 else "assistant", "conteudo": "x" * 1000} for i in range(40)]
    r = agente.recortar(msgs, limite_chars=5000)
    assert r[0]["papel"] == "system" and r[-1] is msgs[-1] and r[1]["papel"] == "user" and len(r) < 10


def test_chamada_escrita_como_texto():
    assert agente.chamada_escrita_como_texto('{"name": "calcular", "arguments": {"expressao": "2+2"}}', {"calcular"})[0]["nome"] == "calcular"
    assert agente.chamada_escrita_como_texto("Olá, tudo bem?", {"calcular"}) == []
    # JSON torto de modelo pequeno (faltou "argumentos"), visto num teste com modelo real
    torto = 'Vamos calcular.\n<ferramenta>{"nome": "calcular", {"expressao": "1500 * (1 + 0.01)**12"}}</ferramenta>'
    c, inicio = agente.chamadas_no_texto(torto, {"calcular"})
    assert c[0]["argumentos"] == {"expressao": "1500 * (1 + 0.01)**12"} and torto[:inicio].strip() == "Vamos calcular."
    # outro formato inventado por modelo pequeno: a própria ferramenta como marca
    c, inicio = agente.chamadas_no_texto('Vou olhar.\n\n<listar_pasta>{"caminho": "~/"}>\n\nAguarde.', {"listar_pasta"})
    assert c == [{"id": "g0", "nome": "listar_pasta", "argumentos": {"caminho": "~/"}}]
    # nome inventado: sinônimo vira a ferramenta certa; ação perigosa nunca é adivinhada
    c, _ = agente.chamadas_no_texto('<pesquisar_arquivos>{"termo": "contrato"}</pesquisar_arquivos>', {"procurar_arquivos"})
    assert c[0]["nome"] == "procurar_arquivos"
    assert agente.nome_valido("executar_comandos", {"executar_comando"}) is None
    assert agente.nome_valido("buscar_na_webb", {"buscar_na_web"}) == "buscar_na_web"


def test_motor_openai_com_ferramentas_em_pedacos():
    import asyncio

    def servidor(req):
        linhas = [
            {"choices": [{"delta": {"content": "Vou calcular. "}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "calc", "arguments": '{"expr'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "ular", "arguments": 'essao": "2+2"}'}}]}}]},
        ]
        corpo = "".join(f"data: {json.dumps(l)}\n\n" for l in linhas) + "data: [DONE]\n\n"
        return httpx.Response(200, text=corpo)

    m = MotorOpenAI("http://local/v1", httpx.MockTransport(servidor))

    async def coletar():
        return [ev async for ev in m.conversar([{"papel": "user", "conteudo": "oi"}], "x", ferramentas=[{}])]

    evs = asyncio.run(coletar())
    assert evs[0] == {"tipo": "texto", "texto": "Vou calcular. "}
    assert evs[-1]["chamadas"][0]["nome"] == "calcular" and evs[-1]["chamadas"][0]["argumentos"] == {"expressao": "2+2"}


# ---------------- servidor ----------------
def test_sem_chave_de_fora_e_bloqueado(ambiente):
    cli, _, _ = ambiente
    assert cli.get("/api/estado").status_code == 401
    assert cli.get("/api/saude").status_code == 200
    assert cli.get("/v1/models").status_code == 401
    assert cli.get("/v1/models", headers={"Authorization": "Bearer errada"}).status_code == 401


def test_estado_e_pagina(ambiente):
    cli, _, _ = ambiente
    s = cli.get("/api/estado", headers=CAB).json()
    assert s["motor_ok"] and s["modelo"] == "qwen3:8b" and s["nome"] == "Lumen"
    assert "Lumen" in cli.get("/").text
    assert cli.get("/static/app.js").status_code == 200


def test_conversa_completa_com_titulo(ambiente):
    cli, banco, falso = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    r = cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"})
    evs = eventos_sse(r)
    assert evs[0]["tipo"] == "inicio" and evs[0]["modelo"] == "qwen3:8b"
    assert "".join(e["texto"] for e in evs if e["tipo"] == "texto") == "Olá! Sou o Lumen."
    assert any(e["tipo"] == "titulo" and e["titulo"] == "Conta de juros" for e in evs)
    assert evs[-1]["tipo"] == "fim"
    msgs = banco.mensagens(cid)
    assert [m["papel"] for m in msgs] == ["user", "assistant"] and msgs[1]["conteudo"] == "Olá! Sou o Lumen."
    # a persona foi enviada e o pedido levou as ferramentas
    assert "Lumen" in falso.pedidos[0]["messages"][0]["content"] and falso.pedidos[0]["tools"]


def test_usa_ferramenta_e_responde(ambiente):
    cli, banco, _ = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    evs = eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Quanto dá 1000 a 10% por 2 anos?"}))
    tipos = [e["tipo"] for e in evs]
    assert "ferramenta" in tipos and "resultado" in tipos
    res = next(e for e in evs if e["tipo"] == "resultado")["resultado"]
    assert "1210" in res
    final = banco.mensagens(cid)[-1]
    assert final["conteudo"].startswith("O resultado é 1210") and final["ferramentas"][0]["nome"] == "calcular"


def test_ferramenta_de_memoria(ambiente):
    cli, banco, _ = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Lembre que gosto de café"}))
    assert [m["texto"] for m in banco.memorias()] == ["Gosta de café"]


def test_chamada_em_texto_e_desfeita(ambiente):
    cli, banco, _ = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    evs = eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "texto-json que horas são"}))
    assert any(e["tipo"] == "desfazer_texto" for e in evs)
    assert any(e["tipo"] == "ferramenta" and e["nome"] == "data_e_hora" for e in evs)
    assert "tool_call" not in banco.mensagens(cid)[-1]["conteudo"]


def test_pensamento_separado(ambiente):
    cli, banco, _ = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "pense bem"}))
    m = banco.mensagens(cid)[-1]
    assert m["pensamento"] == "hmm, deixa ver" and m["conteudo"] == "Pensei: 42"


def test_modelo_sem_ferramentas_e_sem_pensar(tmp_path):
    falso = OllamaFalso(modelos=("gemma2:2b",), sem_ferramentas={"gemma2:2b"}, sem_pensar={"gemma2:2b"})
    banco = Banco(tmp_path / "t.db")
    cli = TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(falso)), chave=CHAVE))
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    evs = eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"}))
    assert any(e["tipo"] == "aviso" for e in evs)
    assert banco.mensagens(cid)[-1]["conteudo"] == "Olá! Sou o Lumen."
    ultimo = falso.pedidos[-1]
    assert "tools" not in ultimo and "think" not in ultimo and "Ferramentas:" not in ultimo["messages"][0]["content"]


def test_regenerar_e_editar(ambiente):
    cli, banco, _ = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"}))
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"acao": "regenerar"}))
    assert [m["papel"] for m in banco.mensagens(cid)] == ["user", "assistant"]
    primeira = banco.mensagens(cid)[0]
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"acao": "editar", "mensagem_id": primeira["id"], "texto": "pense agora"}))
    msgs = banco.mensagens(cid)
    assert [m["conteudo"] for m in msgs] == ["pense agora", "Pensei: 42"]


def test_anexos_texto_e_imagem(ambiente):
    import base64
    cli, banco, falso = ambiente
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    img = base64.b64encode(b"\x89PNG fake").decode()
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={
        "texto": "veja", "anexos": [{"tipo": "texto", "nome": "notas.txt", "texto": "conteúdo secreto"},
                                    {"tipo": "imagem", "nome": "f.png", "dados": img}]}))
    enviado = falso.pedidos[0]["messages"][-1]
    assert "conteúdo secreto" in enviado["content"] and enviado["images"] == [img]


def test_memorias_ajustes_documentos_e_exportar(ambiente):
    cli, _, _ = ambiente
    cli.post("/api/memorias", headers=CAB, json={"texto": "Mora em São Paulo"})
    assert cli.get("/api/memorias", headers=CAB).json()[0]["texto"] == "Mora em São Paulo"
    a = cli.put("/api/ajustes", headers=CAB, json={"nome_usuario": "Valter", "temperatura": 9, "invalido": 1}).json()
    assert a["nome_usuario"] == "Valter" and a["temperatura"] == 2.0 and "invalido" not in a
    d = cli.post("/api/documentos", headers=CAB, json={"nome": "a.txt", "texto": "O cachorro se chama Rex."}).json()
    assert d["trechos"] == 1
    assert "buscar_documentos" in {x["function"]["name"] for x in fer.ativas(a, True)}
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"}))
    md = cli.get(f"/api/conversas/{cid}/exportar", headers=CAB)
    assert "**Você:**" in md.text and "Sou o Lumen" in md.text


def test_baixar_modelo(ambiente):
    cli, _, _ = ambiente
    evs = eventos_sse(cli.post("/api/modelos/baixar", headers=CAB, json={"nome": "qwen3:4b"}))
    assert evs[0]["porcentagem"] == 50.0 and evs[-1]["fim"]
    assert cli.post("/api/modelos/baixar", headers=CAB, json={"nome": "x; rm -rf"}).status_code == 400


# ---------------- API para outros projetos (formato OpenAI) ----------------
def test_api_openai_simples(ambiente):
    cli, _, _ = ambiente
    h = {"Authorization": f"Bearer {CHAVE}"}
    assert "lumen" in [m["id"] for m in cli.get("/v1/models", headers=h).json()["data"]]
    r = cli.post("/v1/chat/completions", headers=h, json={"model": "lumen", "messages": [{"role": "user", "content": "Oi"}]}).json()
    assert r["choices"][0]["message"]["content"] == "Olá! Sou o Lumen." and r["choices"][0]["finish_reason"] == "stop"


def test_api_openai_usa_nossas_ferramentas(ambiente):
    cli, banco, _ = ambiente
    h = {"Authorization": f"Bearer {CHAVE}"}
    r = cli.post("/v1/chat/completions", headers=h, json={"model": "lumen", "messages": [{"role": "user", "content": "quanto dá?"}]}).json()
    assert "1210" in r["choices"][0]["message"]["content"] and r["lumen"]["ferramentas_usadas"]
    # pela API a memória fica desligada por padrão: um projeto não suja as memórias pessoais
    cli.post("/v1/chat/completions", headers=h, json={"messages": [{"role": "user", "content": "lembre disso"}]})
    assert banco.memorias() == []


def test_api_openai_streaming(ambiente):
    cli, _, _ = ambiente
    h = {"Authorization": f"Bearer {CHAVE}"}
    r = cli.post("/v1/chat/completions", headers=h, json={"messages": [{"role": "user", "content": "Oi"}], "stream": True})
    pedacos = eventos_sse(r)
    texto = "".join(p["choices"][0]["delta"].get("content", "") for p in pedacos)
    assert texto == "Olá! Sou o Lumen." and pedacos[-1]["choices"][0]["finish_reason"] == "stop"
    assert r.text.rstrip().endswith("data: [DONE]")


def test_api_openai_ferramentas_do_cliente(ambiente):
    cli, _, _ = ambiente
    h = {"Authorization": f"Bearer {CHAVE}"}
    tools = [{"type": "function", "function": {"name": "calcular", "parameters": {"type": "object", "properties": {}}}}]
    r = cli.post("/v1/chat/completions", headers=h, json={"messages": [{"role": "user", "content": "quanto?"}], "tools": tools}).json()
    ch = r["choices"][0]
    assert ch["finish_reason"] == "tool_calls" and ch["message"]["tool_calls"][0]["function"]["name"] == "calcular"
    assert json.loads(ch["message"]["tool_calls"][0]["function"]["arguments"]) == {"expressao": "1000*1.1**2"}


def test_sem_motor_mostra_erro_claro(tmp_path):
    def fora(req):
        raise httpx.ConnectError("recusado")

    cli = TestClient(criar_app(banco=Banco(tmp_path / "t.db"), motor=MotorOllama("http://o", httpx.MockTransport(fora)), chave=CHAVE))
    s = cli.get("/api/estado", headers=CAB).json()
    assert not s["motor_ok"] and "Ollama" in s["erro_motor"]
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    evs = eventos_sse(cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"}))
    assert evs[-1]["tipo"] == "erro" and "Ollama" in evs[-1]["texto"]
