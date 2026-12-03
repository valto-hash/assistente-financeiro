"""Testes do Lumen como assistente: computador, aprovações, lembretes, Telegram, atalhos, memória e resumo.
Sem internet e sem modelo de verdade."""
import asyncio
import os
import datetime as dt
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import computador as pc  # noqa: E402
import ferramentas as fer  # noqa: E402
import lembretes as lb  # noqa: E402
import nucleo as nucleo_mod  # noqa: E402
from app import criar_app  # noqa: E402
from banco import Banco  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from motor import MotorOllama  # noqa: E402
from nucleo import Nucleo  # noqa: E402
from telegram import Telegram, md_para_html, partir  # noqa: E402
from test_lumen import CAB, CHAVE, OllamaFalso  # noqa: E402


def L(*objs):
    return "\n".join(json.dumps(o) for o in objs).encode() + b"\n"


class Falso(OllamaFalso):
    """Responde também aos pedidos de memória, resumo, modo texto e comandos."""

    def __call__(self, req):
        if req.url.path == "/api/chat":
            corpo = json.loads(req.content)
            msgs = corpo["messages"]
            sist = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
            u = msgs[-1]
            texto = (u.get("content") or "").lower()
            if "extrai fatos" in sist:
                self.pedidos.append(corpo)
                return httpx.Response(200, content=L({"message": {"content": '["Trabalha como engenheiro", "Senha 123"]'}, "done": True}))
            if "Resuma conversas" in sist:
                self.pedidos.append(corpo)
                return httpx.Response(200, content=L({"message": {"content": "- Falaram de juros e de viagem."}, "done": True}))
            if "FERRAMENTAS (como usar)" in sist and u["role"] == "user":
                self.pedidos.append(corpo)
                if texto.startswith("resultado de calcular"):
                    return httpx.Response(200, content=L({"message": {"content": "Deu " + texto.split("=")[-1].split()[0]}}, {"done": True}))
                if "quanto" in texto:
                    return httpx.Response(200, content=L(
                        {"message": {"content": 'Vou calcular.\n<ferramenta>{"nome": "calcular", "argumentos": {"expressao": "6*7"}}</ferramenta>'}},
                        {"done": True}))
            if corpo.get("tools") and "rode o comando" in texto:
                self.pedidos.append(corpo)
                return httpx.Response(200, content=L({"message": {"content": "", "tool_calls": [
                    {"function": {"name": "executar_comando", "arguments": {"comando": "echo lumen-ok"}}}]}}, {"done": True}))
            if u["role"] == "tool" and u.get("tool_name") == "executar_comando":
                self.pedidos.append(corpo)
                return httpx.Response(200, content=L({"message": {"content": "Saída: " + u["content"][-80:]}}, {"done": True}))
        return super().__call__(req)


def montar(tmp_path, **kw):
    falso = Falso(**kw)
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    nuc = Nucleo(banco, MotorOllama("http://o", httpx.MockTransport(falso)))
    async def sem_notificacao(t, m):
        return True

    nuc.avisos.notificar_sistema = sem_notificacao
    return nuc, banco, falso


async def coletar(nuc, cid, responder_permissao=None, **kw):
    eventos = []
    async for ev in nuc.gerar(cid, **kw):
        eventos.append(ev)
        if ev["tipo"] == "permissao" and responder_permissao is not None:
            nuc.permissoes.responder(ev["id"], responder_permissao)
    return eventos


# ---------------- inteligência ----------------
def test_ferramentas_por_texto_para_modelo_sem_suporte(tmp_path):
    nuc, banco, falso = montar(tmp_path, caps={"qwen3:8b": ["completion"]})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "Quanto é 6 vezes 7?")
    evs = asyncio.run(coletar(nuc, cid))
    assert any(e["tipo"] == "ferramenta" and e["nome"] == "calcular" for e in evs)
    assert any(e["tipo"] == "desfazer_texto" for e in evs)
    final = banco.mensagens(cid)[-1]["conteudo"]
    assert "Deu 42" in final and "<ferramenta>" not in final and final.startswith("Vou calcular.")
    assert all("tools" not in p and "think" not in p for p in falso.pedidos if "messages" in p)


def test_aprovacao_aprovada_negada_e_autonoma(tmp_path):
    nuc, banco, falso = montar(tmp_path)
    banco.salvar_ajustes({"computador": True})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "rode o comando de teste")
    evs = asyncio.run(coletar(nuc, cid, responder_permissao=True))
    perm = next(e for e in evs if e["tipo"] == "permissao")
    assert perm["nome"] == "executar_comando" and "echo lumen-ok" in perm["detalhes"]
    assert "lumen-ok" in banco.mensagens(cid)[-1]["conteudo"]

    banco.adicionar_mensagem(cid, "user", "rode o comando de novo")
    asyncio.run(coletar(nuc, cid, responder_permissao=False))
    assert "NÃO aprovou" in banco.mensagens(cid)[-1]["ferramentas"][0]["resultado"]

    banco.salvar_ajustes({"modo_autonomo": True})
    banco.adicionar_mensagem(cid, "user", "rode o comando sozinho")
    evs = asyncio.run(coletar(nuc, cid))
    assert not any(e["tipo"] == "permissao" for e in evs) and "lumen-ok" in banco.mensagens(cid)[-1]["conteudo"]


def test_tarefa_em_segundo_plano_nao_pode_agir_sem_aprovacao(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    banco.salvar_ajustes({"computador": True})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "rode o comando agendado")
    r = asyncio.run(nuc.responder_completo(cid, canal="tarefa", pode_pedir=False))
    assert "lumen-ok" not in r["texto"]
    assert "NÃO aprovou" in banco.mensagens(cid)[-1]["ferramentas"][0]["resultado"]


def test_memoria_automatica_filtra_dados_sensiveis(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    banco.salvar_ajustes({"aprender_sozinho": True})
    novos = asyncio.run(nuc.aprender("Eu trabalho como engenheiro numa usina há 5 anos", "qwen3:8b"))
    assert novos == ["Trabalha como engenheiro"] and [m["texto"] for m in banco.memorias()] == ["Trabalha como engenheiro"]
    assert asyncio.run(nuc.aprender("Qual a capital da França?", "qwen3:8b")) == []  # nada pessoal: nem pergunta ao modelo
    assert asyncio.run(nuc.aprender("minha senha do banco é 1234, guarde", "qwen3:8b")) == []


def test_resume_o_comeco_de_conversas_longas(tmp_path, monkeypatch):
    nuc, banco, _ = montar(tmp_path)
    monkeypatch.setattr(nucleo_mod, "LIMITE_HISTORICO", 9000)
    cid = banco.criar_conversa()["id"]
    for i in range(12):
        banco.adicionar_mensagem(cid, "user", f"pergunta {i} " + "x" * 900)
        banco.adicionar_mensagem(cid, "assistant", f"resposta {i} " + "y" * 900)
    banco.adicionar_mensagem(cid, "user", "e agora?")
    msgs = asyncio.run(nuc.preparar(cid, banco.ajustes(), "qwen3:8b", "web", True))
    assert "Falaram de juros" in msgs[0]["conteudo"] and msgs[-1]["conteudo"] == "e agora?"
    assert len(msgs) < 25 and banco.conversa(cid)["resumo_ate"] > 0


def test_imagem_vai_para_modelo_que_enxerga(tmp_path):
    nuc, banco, falso = montar(tmp_path, modelos=("qwen3:8b", "gemma3:12b"),
                               caps={"qwen3:8b": ["completion", "tools", "thinking"], "gemma3:12b": ["completion", "vision"]})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "o que tem na foto?", anexos=[{"tipo": "imagem", "nome": "a.png", "dados": "QUJD"}])
    evs = asyncio.run(coletar(nuc, cid))
    assert evs[0]["modelo"] == "gemma3:12b" and any(e["tipo"] == "aviso" and "gemma3" in e["texto"] for e in evs)
    chat = next(p for p in falso.pedidos if p.get("model") == "gemma3:12b")
    assert chat["messages"][-1]["images"] == ["QUJD"] and "tools" not in chat  # gemma3 sem ferramentas nativas


def test_modelo_rapido_para_titulo(tmp_path):
    nuc, banco, falso = montar(tmp_path, modelos=("qwen3:14b", "qwen3:4b"), tamanhos={"qwen3:14b": 9e9, "qwen3:4b": 2.5e9})
    assert asyncio.run(nuc.modelo_rapido("qwen3:14b")) == "qwen3:4b"
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "Oi")
    asyncio.run(coletar(nuc, cid))
    titulo = next(p for p in falso.pedidos if "título curto" in p["messages"][0]["content"])
    assert titulo["model"] == "qwen3:4b"


def test_buscar_conversas_antigas(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    antiga = banco.criar_conversa("Viagem")["id"]
    banco.adicionar_mensagem(antiga, "user", "Quero viajar para Portugal em março")
    atual = banco.criar_conversa()["id"]
    ex = fer.Executor(banco, banco.ajustes(), conversa_id=atual)
    r = asyncio.run(ex.rodar("buscar_conversas", {"consulta": "viagem Portugal"}))
    assert "Portugal em março" in r and "[Viagem" in r and r.startswith("[Conteúdo externo")


def test_pesquisa_completa_le_as_paginas(tmp_path):
    def web(req):
        if "duckduckgo" in req.url.host:
            return httpx.Response(200, text='<div class="result"><a class="result__a" href="https://a.com/x">A</a>'
                                            '<a class="result__snippet">resumo</a></div>')
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<p>Detalhe importante da página A</p>")

    r = asyncio.run(fer.pesquisa_completa("teste", httpx.MockTransport(web), checar_endereco=False))
    assert "Detalhe importante da página A" in r and "https://a.com/x" in r


# ---------------- computador ----------------
def test_computador_arquivos_dentro_das_pastas_permitidas(tmp_path):
    raiz = tmp_path / "casa"
    (raiz / "docs").mkdir(parents=True)
    (raiz / "docs" / "Contrato Aluguel.txt").write_text("Vence dia 10", encoding="utf-8")
    (raiz / ".ssh").mkdir()
    (raiz / ".ssh" / "id_rsa").write_text("segredo")
    p = [str(raiz)]
    assert "Contrato Aluguel.txt" in pc.listar_pasta(str(raiz / "docs"), p)
    assert "Vence dia 10" in pc.ler_arquivo(str(raiz / "docs" / "Contrato Aluguel.txt"), p)
    assert "Contrato Aluguel.txt" in pc.procurar_arquivos("contrato", str(raiz), p)
    assert "Contrato Aluguel.txt" in pc.procurar_arquivos("*.txt", str(raiz), p)
    assert "não existe" in pc.procurar_arquivos("contrato", str(raiz / "Pasta Chutada"), p)
    assert "Contrato Aluguel.txt" in pc.procurar_arquivos("contrato", str(raiz / "Pasta Chutada"), p)
    assert "Salvo" in pc.escrever_arquivo(str(raiz / "notas" / "a.md"), "oi", "criar", p)
    assert "já existe" in pc.escrever_arquivo(str(raiz / "notas" / "a.md"), "oi", "criar", p)
    assert "Movido" in pc.mover(str(raiz / "notas" / "a.md"), str(raiz / "docs"), p)
    assert (raiz / "docs" / "a.md").exists()
    with pytest.raises(pc.ErroCaminho):
        pc.ler_arquivo(str(raiz / ".ssh" / "id_rsa"), p)
    with pytest.raises(pc.ErroCaminho):
        pc.ler_arquivo("/etc/hostname", p)
    with pytest.raises(pc.ErroCaminho):
        pc.ler_arquivo(str(raiz / "docs" / ".." / ".." / "fora.txt"), p)
    assert "Sistema:" in pc.info_sistema()


def test_ferramentas_do_computador_so_quando_ligado(tmp_path):
    b = Banco(tmp_path / "x.db")
    nomes = {d["function"]["name"] for d in fer.ativas(b.ajustes(), False)}
    assert "executar_comando" not in nomes and "criar_lembrete" in nomes
    b.salvar_ajustes({"computador": True})
    nomes = {d["function"]["name"] for d in fer.ativas(b.ajustes(), False)}
    assert {"executar_comando", "ler_arquivo", "abrir"} <= nomes
    assert "criar_lembrete" not in {d["function"]["name"] for d in fer.ativas(b.ajustes(), False, api=True)}


# ---------------- lembretes ----------------
def test_interpretar_datas():
    agora = dt.datetime(2026, 11, 28, 14, 0)
    assert lb.interpretar_quando("em 10 minutos", agora) == dt.datetime(2026, 11, 28, 14, 10)
    assert lb.interpretar_quando("daqui a 2 horas", agora) == dt.datetime(2026, 11, 28, 16, 0)
    assert lb.interpretar_quando("2026-12-01 09:30", agora) == dt.datetime(2026, 12, 1, 9, 30)
    assert lb.interpretar_quando("01/12/2026 08:00", agora) == dt.datetime(2026, 12, 1, 8, 0)
    assert lb.interpretar_quando("09:00", agora) == dt.datetime(2026, 11, 29, 9, 0)  # já passou hoje: amanhã
    assert lb.interpretar_quando("18:00", agora) == dt.datetime(2026, 11, 28, 18, 0)
    assert lb.interpretar_quando("amanhã às 8h", agora) == dt.datetime(2026, 11, 29, 8, 0)
    assert lb.interpretar_quando("2026-12-01T07:15:00", agora) == dt.datetime(2026, 12, 1, 7, 15)
    with pytest.raises(lb.ErroData):
        lb.interpretar_quando("quando der", agora)


def test_repeticoes():
    sexta = dt.datetime(2026, 11, 27, 8, 0)
    assert lb.proxima(sexta, "dias_uteis", sexta) == dt.datetime(2026, 11, 30, 8, 0)
    assert lb.proxima(dt.datetime(2026, 1, 31, 9, 0), "mensal", dt.datetime(2026, 1, 31, 9, 0)) == dt.datetime(2026, 2, 28, 9, 0)
    # computador desligado por dias: pula para a próxima no futuro
    assert lb.proxima(dt.datetime(2026, 11, 1, 8, 0), "diario", dt.datetime(2026, 11, 28, 10, 0)) == dt.datetime(2026, 11, 29, 8, 0)
    assert lb.proxima(sexta, "", sexta) is None


def test_agendador_dispara_aviso_e_tarefa(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    recebidos = []

    async def canal(titulo, texto):
        recebidos.append((titulo, texto))

    nuc.avisos.canais.append(canal)
    agora = dt.datetime.now()
    banco.criar_lembrete((agora - dt.timedelta(minutes=1)).timestamp(), "Pagar a conta de luz")
    banco.criar_lembrete((agora - dt.timedelta(minutes=1)).timestamp(), "Oi", "diario", "tarefa")
    banco.criar_lembrete((agora + dt.timedelta(hours=1)).timestamp(), "Depois")
    ag = lb.Agendador(banco, nuc.disparar_lembrete)
    assert asyncio.run(ag.verificar(agora)) == 2
    assert ("⏰ Lembrete", "Pagar a conta de luz") in recebidos
    assert any(t.startswith("✅") and "Sou o Lumen" in x for t, x in recebidos)
    ativos = banco.lembretes()
    assert [l["texto"] for l in ativos] == ["Depois", "Oi"]  # a diária foi para amanhã; a única saiu
    assert asyncio.run(ag.verificar(agora)) == 0


def test_ferramenta_de_lembrete(tmp_path):
    b = Banco(tmp_path / "x.db")
    ex = fer.Executor(b, b.ajustes())
    r = asyncio.run(ex.rodar("criar_lembrete", {"quando": "em 30 minutos", "texto": "Ligar para o João", "repetir": "semanal"}))
    assert r.startswith("Agendado:") and "toda semana" in r
    lid = b.lembretes()[0]["id"]
    assert "Ligar para o João" in asyncio.run(ex.rodar("listar_lembretes", {}))
    assert asyncio.run(ex.rodar("cancelar_lembrete", {"id": f"[{lid}]"})) == "Cancelado."
    assert "já passou" in asyncio.run(ex.rodar("criar_lembrete", {"quando": "2020-01-01 10:00", "texto": "x"}))


# ---------------- celular ----------------
class TelegramFalso:
    def __init__(self):
        self.enviados = []

    def __call__(self, req):
        metodo = req.url.path.rsplit("/", 1)[-1]
        corpo = json.loads(req.content) if req.content else {}
        if metodo == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"username": "meu_lumen_bot"}})
        if metodo == "getUpdates":
            return httpx.Response(200, json={"ok": True, "result": []})
        self.enviados.append((metodo, corpo))
        return httpx.Response(200, json={"ok": True, "result": {}})

    def textos(self, chat="5"):
        return [c["text"] for m, c in self.enviados if m == "sendMessage" and str(c["chat_id"]) == chat]


def test_telegram_pareamento_conversa_aprovacao_e_avisos(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    banco.salvar_ajustes({"computador": True})
    tg_falso = TelegramFalso()
    tg = Telegram(nuc, httpx.MockTransport(tg_falso))
    banco.kv_salvar("telegram_token", "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ")

    async def cenario():
        await tg.tratar({"message": {"chat": {"id": 5}, "text": "Oi"}})
        assert "código" in tg_falso.textos()[-1]
        await tg.tratar({"message": {"chat": {"id": 5}, "text": f"/start {tg.codigo}"}})
        assert "Pareado" in tg_falso.textos()[-1] and tg.chats == ["5"]
        await tg.tratar({"message": {"chat": {"id": 5}, "text": "Oi"}})
        assert "Sou o Lumen" in tg_falso.textos()[-1]
        # ação que pede aprovação: o botão chega no Telegram e a resposta libera a ação
        tarefa = asyncio.create_task(tg.tratar({"message": {"chat": {"id": 5}, "text": "rode o comando pelo celular"}}))
        for _ in range(100):
            await asyncio.sleep(0.02)
            botoes = [c for m, c in tg_falso.enviados if m == "sendMessage" and "reply_markup" in c]
            if botoes:
                break
        dados = botoes[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
        await tg.tratar({"callback_query": {"id": "q", "data": dados, "message": {"chat": {"id": 5}, "message_id": 9}}})
        await tarefa
        assert "lumen-ok" in tg_falso.textos()[-1]
        # estranho não consegue aprovar nem conversar
        await tg.tratar({"message": {"chat": {"id": 99}, "text": "Oi"}})
        assert "código" in tg_falso.textos("99")[-1]
        await nuc.avisos.enviar("⏰ Lembrete", "Pagar a conta", no_sistema=False)
        assert "Pagar a conta" in tg_falso.textos()[-1]

    asyncio.run(cenario())


def test_telegram_bloqueia_chute_de_codigo(tmp_path):
    nuc, banco, _ = montar(tmp_path)
    tg = Telegram(nuc, httpx.MockTransport(TelegramFalso()))
    banco.kv_salvar("telegram_token", "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    certo = tg.codigo

    async def cenario():
        for i in range(10):
            await tg.tratar({"message": {"chat": {"id": 7}, "text": f"{100000 + i}"}})
        await tg.tratar({"message": {"chat": {"id": 7}, "text": certo}})

    asyncio.run(cenario())
    assert tg.chats == []


def test_formatacao_telegram():
    h = md_para_html("# Título\n**forte** e `x<y`\n- item\n| a | b |\n|---|---|\n| 1 | 2 |\n```py\nif a<b: pass\n```")
    assert "<b>Título</b>" in h and "<b>forte</b>" in h and "<code>x&lt;y</code>" in h and "• item" in h
    assert "a · b" in h and "<pre>if a&lt;b: pass</pre>" in h and "---" not in h
    assert all(len(p) <= 3900 for p in partir("linha\n" * 2000))


def test_atalho_do_celular_e_telegram_pela_api(tmp_path):
    falso = Falso()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    cli = TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(falso)), chave=CHAVE,
                               transporte_telegram=httpx.MockTransport(TelegramFalso()), iniciar_tarefas=False))
    r = cli.post("/api/atalho", headers={"Authorization": f"Bearer {CHAVE}"}, json={"texto": "Oi"}).json()
    assert r["resposta"] == "Olá! Sou o Lumen."
    r2 = cli.post("/api/atalho", headers=CAB, json={"texto": "Oi de novo"}).json()
    assert r2["conversa_id"] == r["conversa_id"]  # continua a mesma conversa por 30 minutos
    assert cli.post("/api/atalho", json={"texto": "Oi"}).status_code == 401
    assert cli.put("/api/telegram", headers=CAB, json={"token": "invalido"}).status_code == 400
    e = cli.put("/api/telegram", headers=CAB, json={"token": "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ"}).json()
    assert e["configurado"] and e["bot"] == "meu_lumen_bot" and len(e["codigo"]) == 6
    assert "ABCDEFGHIJ" not in json.dumps(cli.get("/api/estado", headers=CAB).json())  # o token nunca volta para a tela
    assert cli.post("/api/permissoes/naoexiste", headers=CAB, json={"aprovar": True}).status_code == 404
    l = cli.post("/api/lembretes", headers=CAB, json={"quando": "em 1 hora", "texto": "Beber água"}).json()
    assert "Beber água" in l["descricao"]
    assert cli.delete(f"/api/lembretes/{l['id']}", headers=CAB).json()["ok"]
    assert "Sistema:" in cli.get("/api/computador", headers=CAB).json()["info"]


# ---------------- ponte (Lumen em outra máquina cuidando deste computador) ----------------
def test_ponte_leva_as_acoes_ao_computador_da_pessoa(tmp_path, monkeypatch):
    import config

    monkeypatch.setattr(config, "COMPUTADOR", "ponte")
    nuc, banco, _ = montar(tmp_path)
    banco.salvar_ajustes({"computador": True})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "rode o comando no meu pc")

    async def cenario():
        assert "não está conectado" in await nuc.ponte.executar("info_sistema", {})
        nuc.ponte.ola({"sistema": "Windows 11", "pasta": "C:\\\\Users\\\\valter"})
        recebidos = []

        async def computador_da_pessoa():
            while not recebidos:
                for p in await nuc.ponte.pegar(2):
                    recebidos.append(p)
                    nuc.ponte.responder(p["id"], "lumen-ok (feito pela ponte)")

        t = asyncio.create_task(computador_da_pessoa())
        evs = await coletar(nuc, cid, responder_permissao=True)  # a aprovação continua valendo no modo ponte
        await t
        return evs, recebidos

    evs, recebidos = asyncio.run(cenario())
    assert any(e["tipo"] == "permissao" for e in evs)
    assert recebidos[0]["ferramenta"] == "executar_comando" and recebidos[0]["argumentos"] == {"comando": "echo lumen-ok"}
    assert "feito pela ponte" in banco.mensagens(cid)[-1]["conteudo"]
    assert "Windows 11" in nuc.sistema(banco.ajustes(), True)


def test_ponte_descarta_pedido_velho(tmp_path, monkeypatch):
    import config
    import nucleo as n

    monkeypatch.setattr(config, "COMPUTADOR", "ponte")
    monkeypatch.setattr(n.Ponte, "VALIDADE", 0.05)
    nuc, _, _ = montar(tmp_path)

    async def cenario():
        nuc.ponte.ola({})
        r = await nuc.ponte.executar("info_sistema", {})  # ninguém pegou a tempo
        await asyncio.sleep(0.06)
        return r, await nuc.ponte.pegar(0.01)

    r, pegos = asyncio.run(cenario())
    assert "não respondeu a tempo" in r and pegos == []  # o computador nunca recebe o pedido vencido


def test_programa_da_ponte_decide_as_regras_localmente(tmp_path):
    import time as _t

    import ponte as programa

    (tmp_path / "a.txt").write_text("oi")
    p = programa.Ponte("http://x", "k", [str(tmp_path)], somente_leitura=True)
    agora = _t.time()
    assert "a.txt" in p.executar({"ferramenta": "listar_pasta", "argumentos": {"caminho": str(tmp_path)}, "criado": agora})
    assert "somente leitura" in p.executar({"ferramenta": "criar_pasta", "argumentos": {"caminho": str(tmp_path / "b")}, "criado": agora})
    assert "Fora das pastas" in p.executar({"ferramenta": "ler_arquivo", "argumentos": {"caminho": "/etc/hostname"}, "criado": agora})
    assert "antigo" in p.executar({"ferramenta": "listar_pasta", "argumentos": {}, "criado": agora - 600})
    assert not (tmp_path / "b").exists()


def test_rotas_da_ponte_so_no_modo_ponte(tmp_path):
    cli = TestClient(criar_app(banco=Banco(tmp_path / "t.db"), motor=MotorOllama("http://o", httpx.MockTransport(Falso())),
                               chave=CHAVE, iniciar_tarefas=False))
    assert cli.post("/api/ponte/ola", headers=CAB, json={}).status_code == 409
    assert cli.post("/api/ponte/ola", json={}).status_code == 401


# ---------------- habilidades, avaliações, treino e economia ----------------
def test_habilidades_entram_quando_o_assunto_aparece(tmp_path, monkeypatch):
    import config
    import habilidades as hab

    monkeypatch.setattr(config, "PASTA_DADOS", tmp_path)
    nomes = [h["nome"] for h in hab.carregar()]
    assert {"programacao", "pesquisa", "financas", "computador", "saude"} <= set(nomes)
    assert [h["nome"] for h in hab.relevantes("quanto rende o Tesouro Selic?", hab.carregar())] == ["financas"]
    assert hab.relevantes("oi, tudo bem com você?", hab.carregar()) == []
    s = hab.secao_instrucoes("tenho um erro no meu script python")
    assert "Guia para esta tarefa: programacao" in s and "- pesquisa:" in s
    # habilidade da pessoa: cria, substitui a do Lumen com o mesmo nome, apaga
    hab.salvar("Relatório Semanal", "relatório da equipe", "relatório, semanal", "1. Comece pelos resultados.")
    assert any(h["nome"] == "relatorio-semanal" and h["propria"] for h in hab.carregar())
    assert "Comece pelos resultados" in hab.secao_instrucoes("faça o relatório semanal")
    hab.salvar("financas", "minhas regras", "dinheiro", "Nunca sugira ações.")
    assert hab.texto("financas") == "Nunca sugira ações."
    assert hab.apagar("financas") and "FGC" in hab.texto("financas")


def test_sistema_inclui_o_guia_certo(tmp_path, monkeypatch):
    import config

    monkeypatch.setattr(config, "PASTA_DADOS", tmp_path)
    nuc, banco, falso = montar(tmp_path)
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "Me ajude a montar meu orçamento do mês, meu salário é 5 mil")
    asyncio.run(coletar(nuc, cid))
    sistema = next(p for p in falso.pedidos if p.get("tools"))["messages"][0]["content"]
    assert "Guia para esta tarefa: financas" in sistema and "usar_habilidade" in json.dumps(falso.pedidos[0]["tools"])


def test_avaliacoes_ensinam_e_viram_exemplos(tmp_path):
    falso = Falso()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    cli = TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(falso)), chave=CHAVE,
                               iniciar_tarefas=False))
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "Oi"}).text
    cli.post(f"/api/conversas/{cid}/responder", headers=CAB, json={"texto": "pense nisso"}).text
    m1, m2 = [m for m in banco.mensagens(cid) if m["papel"] == "assistant"]
    assert cli.post(f"/api/mensagens/{m1['id']}/avaliar", headers=CAB, json={"avaliacao": 1}).json()["avaliacao"] == 1
    cli.post(f"/api/mensagens/{m2['id']}/avaliar", headers=CAB, json={"avaliacao": -1, "nota": "Seja mais direto"})
    assert any("Seja mais direto" in m["texto"] for m in banco.memorias())  # aprende na hora
    assert cli.get("/api/treino", headers=CAB).json() == {"aprovadas": 1, "reprovadas": 1}
    linhas = [json.loads(l) for l in cli.get("/api/treino/exportar", headers=CAB).text.splitlines()]
    assert len(linhas) == 1
    papeis = [x["role"] for x in linhas[0]["messages"]]
    assert papeis == ["system", "user", "assistant"] and linhas[0]["messages"][-1]["content"] == "Olá! Sou o Lumen."
    assert cli.post("/api/mensagens/naoexiste/avaliar", headers=CAB, json={"avaliacao": 1}).status_code == 404


def test_modo_economia_poupa_o_computador(tmp_path):
    nuc, banco, falso = montar(tmp_path)
    banco.salvar_ajustes({"economia": "minimo"})
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "Oi")
    asyncio.run(coletar(nuc, cid))
    chat = next(p for p in falso.pedidos if p.get("tools"))
    assert chat["keep_alive"] == "1m" and 1 <= chat["options"]["num_thread"] <= max(1, (os.cpu_count() or 4) // 4)
    banco.salvar_ajustes({"economia": ""})
    banco.adicionar_mensagem(cid, "user", "Oi de novo")
    falso.pedidos.clear()
    asyncio.run(coletar(nuc, cid))
    chat = next(p for p in falso.pedidos if p.get("tools"))
    assert "keep_alive" not in chat and "num_thread" not in chat["options"]


# ---------------- modo programador (projetos de código) ----------------
def test_ferramentas_de_codigo(tmp_path):
    proj = tmp_path / "app"
    (proj / "src").mkdir(parents=True)
    (proj / "src" / "calc.py").write_text("def soma(a, b):\n    return a - b\n\ndef sub(a, b):\n    return a - b\n")
    p = [str(tmp_path)]
    achado = pc.executar_ferramenta("buscar_texto", {"padrao": r"def \w+", "_projeto": str(proj)}, p)
    assert "src/calc.py:1: def soma(a, b):" in achado and "src/calc.py:4:" in achado
    lido = pc.executar_ferramenta("ler_arquivo", {"caminho": "src/calc.py", "_projeto": str(proj)}, p)
    assert "    2│     return a - b" in lido  # no projeto, com números de linha
    # trecho repetido: não mexe; trecho inexistente: não mexe e dá dica
    r = pc.executar_ferramenta("editar_arquivo", {"caminho": "src/calc.py", "antigo": "return a - b", "novo": "return a + b", "_projeto": str(proj)}, p)
    assert "2 vezes" in r and "nada foi mudado" in r
    r = pc.executar_ferramenta("editar_arquivo", {"caminho": "src/calc.py", "antigo": "retorne a-b", "novo": "x", "_projeto": str(proj)}, p)
    assert "NÃO existe" in r and "    2│     return a - b" in r  # mostra as linhas reais para copiar
    r = pc.executar_ferramenta("editar_arquivo", {"caminho": "src/calc.py", "antigo": "def soma(a, b):\n    return a - b",
                                                  "novo": "def soma(a, b):\n    return a + b", "_projeto": str(proj)}, p)
    assert r.startswith("Editado") and "+    return a + b" in r
    assert (proj / "src" / "calc.py").read_text().count("a + b") == 1
    saida = pc.executar_ferramenta("executar_comando", {"comando": f"{sys.executable} -c \"import sys; sys.path.insert(0, 'src'); import calc; print(calc.soma(2, 3))\"", "_projeto": str(proj)}, p)
    assert saida.strip().endswith("5")  # o comando rodou dentro da pasta do projeto
    assert "somente leitura" in pc.executar_ferramenta("editar_arquivo", {"caminho": "src/calc.py", "antigo": "a", "novo": "b", "_projeto": str(proj)}, p, somente_leitura=True)


class FalsoProgramador(Falso):
    """Simula um modelo fazendo uma tarefa de código inteira: plano, busca, edição, teste e resumo."""

    def __call__(self, req):
        if req.url.path == "/api/chat":
            corpo = json.loads(req.content)
            msgs = corpo["messages"]
            sist = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
            if "PROJETO ABERTO" in sist and corpo.get("tools"):
                self.pedidos.append(corpo)
                ultimo_user = max(i for i, m in enumerate(msgs) if m["role"] == "user")
                feitas = [m for m in msgs[ultimo_user:] if m["role"] == "tool"]
                passo = len(feitas)
                chamadas = {
                    0: [{"name": "atualizar_plano", "arguments": {"passos": [
                        {"texto": "Achar a função soma", "estado": "fazendo"}, {"texto": "Corrigir", "estado": "pendente"},
                        {"texto": "Testar", "estado": "pendente"}]}},
                        {"name": "buscar_texto", "arguments": {"padrao": "def soma"}}],
                    2: [{"name": "editar_arquivo", "arguments": {"caminho": "calc.py", "antigo": "return a - b", "novo": "return a + b"}}],
                    3: [{"name": "executar_comando", "arguments": {"comando": f"{sys.executable} -c \"import calc; print(calc.soma(2, 3))\""}}],
                }
                if passo in chamadas:
                    return httpx.Response(200, content=L({"message": {"content": "", "tool_calls": [
                        {"function": c} for c in chamadas[passo]]}}, {"done": True}))
                return httpx.Response(200, content=L({"message": {"content": "Corrigido. O teste imprimiu: " + feitas[-1]["content"].split()[-1]}}, {"done": True}))
        return super().__call__(req)


def test_tarefa_de_codigo_completa_no_projeto(tmp_path):
    proj = tmp_path / "app"
    proj.mkdir()
    (proj / "calc.py").write_text("def soma(a, b):\n    return a - b\n")
    (proj / "LUMEN.md").write_text("Use sempre português nos comentários.")
    falso = FalsoProgramador()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False, "pastas_permitidas": [str(tmp_path)]})
    nuc = Nucleo(banco, MotorOllama("http://o", httpx.MockTransport(falso)))
    cid = banco.criar_conversa()["id"]
    banco.atualizar_conversa(cid, projeto=str(proj))
    banco.adicionar_mensagem(cid, "user", "A função soma está errada, corrija.")
    evs = asyncio.run(coletar(nuc, cid, responder_permissao=True))
    assert any(e["tipo"] == "plano" and e["passos"][0]["texto"] == "Achar a função soma" for e in evs)
    perms = [e for e in evs if e["tipo"] == "permissao"]
    assert [p["nome"] for p in perms] == ["editar_arquivo", "executar_comando"]  # buscar e ler não pedem aprovação
    assert "- return a - b" in perms[0]["detalhes"] and "+ return a + b" in perms[0]["detalhes"]
    assert (proj / "calc.py").read_text() == "def soma(a, b):\n    return a + b\n"
    assert banco.mensagens(cid)[-1]["conteudo"] == "Corrigido. O teste imprimiu: 5"
    sistema = falso.pedidos[0]["messages"][0]["content"]
    assert "PROJETO ABERTO" in sistema and "Use sempre português nos comentários." in sistema and "calc.py" in sistema
    assert "atualizar_plano" in json.dumps(falso.pedidos[0]["tools"]) and "editar_arquivo" in json.dumps(falso.pedidos[0]["tools"])


def test_abrir_projeto_pela_api(tmp_path, monkeypatch):
    proj = tmp_path / "meu-app"
    proj.mkdir()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"pastas_permitidas": [str(tmp_path)]})
    cli = TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(Falso())), chave=CHAVE,
                               iniciar_tarefas=False))
    cid = cli.post("/api/conversas", headers=CAB).json()["id"]
    assert cli.patch(f"/api/conversas/{cid}", headers=CAB, json={"projeto": str(proj)}).json()["projeto"] == str(proj)
    assert cli.patch(f"/api/conversas/{cid}", headers=CAB, json={"projeto": str(tmp_path / "nao-existe")}).status_code == 400
    assert cli.patch(f"/api/conversas/{cid}", headers=CAB, json={"projeto": "/etc"}).status_code == 400
    assert cli.patch(f"/api/conversas/{cid}", headers=CAB, json={"projeto": ""}).json()["projeto"] == ""


def test_nao_deixa_repetir_a_mesma_acao_em_circulo(tmp_path):
    class Teimoso(Falso):
        def __call__(self, req):
            if req.url.path == "/api/chat":
                corpo = json.loads(req.content)
                if corpo.get("tools") and corpo["messages"][-1]["role"] in ("user", "tool"):
                    ultimo = corpo["messages"][-1]
                    if ultimo["role"] == "tool" and "NÃO foi repetida" in ultimo["content"]:
                        return httpx.Response(200, content=L({"message": {"content": "Mudei de abordagem."}}, {"done": True}))
                    self.pedidos.append(corpo)
                    return httpx.Response(200, content=L({"message": {"content": "", "tool_calls": [
                        {"function": {"name": "data_e_hora", "arguments": {}}}]}}, {"done": True}))
            return super().__call__(req)

    falso = Teimoso()
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    nuc = Nucleo(banco, MotorOllama("http://o", httpx.MockTransport(falso)))
    cid = banco.criar_conversa()["id"]
    banco.adicionar_mensagem(cid, "user", "que horas são?")
    evs = asyncio.run(coletar(nuc, cid))
    resultados = [e["resultado"] for e in evs if e["tipo"] == "resultado"]
    assert len(resultados) == 3 and "NÃO foi repetida" in resultados[-1] and "NÃO" not in resultados[0]
    assert banco.mensagens(cid)[-1]["conteudo"] == "Mudei de abordagem."


# ---------------- Claude Code oficial e acesso pela internet ----------------
class FalsoComAnthropic(Falso):
    def __call__(self, req):
        if req.url.path in ("/v1/messages", "/v1/messages/count_tokens"):
            corpo = json.loads(req.content)
            self.pedidos.append(dict(corpo, _caminho=req.url.path))
            if req.url.path.endswith("count_tokens"):
                return httpx.Response(404, json={"error": "not found"})
            if corpo.get("stream"):
                linhas = [("message_start", {"type": "message_start", "message": {"model": corpo["model"]}}),
                          ("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "olá"}}),
                          ("message_stop", {"type": "message_stop"})]
                return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                      content="".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in linhas).encode())
            return httpx.Response(200, json={"type": "message", "role": "assistant", "model": corpo["model"],
                                             "content": [{"type": "text", "text": "olá"}], "stop_reason": "end_turn"})
        return super().__call__(req)


def _cliente(tmp_path, falso=None, **kw):
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    return TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(falso or FalsoComAnthropic())),
                                chave=CHAVE, iniciar_tarefas=False), **kw)


def test_claude_code_oficial_passa_pelo_lumen(tmp_path):
    falso = FalsoComAnthropic()
    cli = _cliente(tmp_path, falso)
    corpo = {"model": "claude-sonnet-4-5", "max_tokens": 50, "messages": [{"role": "user", "content": "oi"}]}
    assert cli.post("/v1/messages", json=corpo).json()["error"]["type"] == "authentication_error"
    r = cli.post("/v1/messages", headers={"x-api-key": CHAVE}, json=corpo).json()  # como o Claude Code manda a chave
    assert r["model"] == "qwen3:8b" and r["content"][0]["text"] == "olá"  # "claude-..." vira o modelo do Lumen
    r = cli.post("/v1/messages", headers={"Authorization": f"Bearer {CHAVE}"}, json=dict(corpo, stream=True))
    assert "event: message_start" in r.text and "text_delta" in r.text and r.headers["content-type"].startswith("text/event-stream")
    assert cli.post("/v1/messages/count_tokens", headers={"x-api-key": CHAVE}, json=corpo).json()["input_tokens"] > 0
    ids = [m["id"] for m in cli.get("/v1/models", headers={"x-api-key": CHAVE}).json()["data"]]
    assert ids == ["lumen", "qwen3:8b"]
    assert falso.pedidos[0]["model"] == "qwen3:8b" and falso.pedidos[0]["_caminho"] == "/v1/messages"


def test_pela_internet_nunca_e_tratado_como_local(tmp_path):
    cli = _cliente(tmp_path, client=("127.0.0.1", 5000))
    assert cli.get("/api/estado").status_code == 200  # no próprio computador, sem chave
    # pelo Tailscale Funnel ou outro túnel, o pedido chega pelo 127.0.0.1, mas veio da internet
    assert cli.get("/api/estado", headers={"X-Forwarded-For": "203.0.113.9"}).status_code == 401
    assert cli.get("/api/estado", headers={"Tailscale-Funnel-Request": "?1"}).status_code == 401
    assert cli.get("/api/estado", headers={"X-Forwarded-For": "203.0.113.9", "X-Chave": CHAVE}).status_code == 200


def test_bloqueia_quem_chuta_a_chave(tmp_path):
    cli = _cliente(tmp_path)
    for i in range(30):
        assert cli.get("/api/estado", headers={"X-Chave": f"errada{i}"}).status_code == 401
    assert cli.get("/api/estado", headers={"X-Chave": "outra"}).status_code == 429
    assert cli.get("/api/estado", headers={"X-Chave": CHAVE}).status_code == 429  # até esfriar (10 min)


def test_claude_code_usa_modelo_leve_nas_tarefas_pequenas(tmp_path):
    falso = FalsoComAnthropic(modelos=("qwen3:14b", "qwen3:4b"), tamanhos={"qwen3:14b": 9e9, "qwen3:4b": 2.5e9})
    banco = Banco(tmp_path / "t.db")
    banco.salvar_ajustes({"aprender_sozinho": False})
    cli = TestClient(criar_app(banco=banco, motor=MotorOllama("http://o", httpx.MockTransport(falso)), chave=CHAVE,
                               iniciar_tarefas=False))
    h = {"x-api-key": CHAVE}
    base = {"max_tokens": 20, "messages": [{"role": "user", "content": "oi"}]}
    # trabalho principal: modelo forte
    assert cli.post("/v1/messages", headers=h, json=dict(base, model="claude-sonnet-4-5")).json()["model"] == "qwen3:14b"
    # tarefa de fundo do Claude Code: modelo leve
    assert cli.post("/v1/messages", headers=h, json=dict(base, model="lumen-rapido")).json()["model"] == "qwen3:4b"
    assert cli.post("/v1/messages", headers=h, json=dict(base, model="claude-3-5-haiku-20241022")).json()["model"] == "qwen3:4b"
