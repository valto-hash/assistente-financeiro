"""Testes do Lumen como assistente: computador, aprovações, lembretes, Telegram, atalhos, memória e resumo.
Sem internet e sem modelo de verdade."""
import asyncio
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
    nuc.avisos.notificar_sistema = lambda t, m: True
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
