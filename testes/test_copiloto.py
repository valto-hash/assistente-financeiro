"""Testa o que nenhum outro app junta: previsão do saldo dia a dia ("quanto dá para gastar por dia até o salário"),
conferência do saldo com o banco, planejamento do imposto do mês e perguntas com números conferidos (inclusive pelo WhatsApp).
Uso: python3 testes/test_copiloto.py"""
import os, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(APP_TOKEN="", WHATSAPP_TOKEN="tok", WHATSAPP_PHONE_ID="1", WHATSAPP_VERIFY_TOKEN="v", WHATSAPP_APP_SECRET="s")
import mocks, server, copiloto, gastos, ir, armazem  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

S = c.post("/api/conta/cadastrar", json={"nome": "Copi", "email": "copi@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
uid = S["usuario"]["id"]
hoje = date(2026, 11, 20)

print("== previsão do saldo (contas feitas à mão)")
armazem.gravar("saldo_conta", uid, {"valor": 3000.0, "data": "2026-11-10"})
gastos.adicionar(uid, [{"data": "2026-11-12", "descricao": "Mercado", "valor": -200, "categoria": "Mercado"},
                       {"data": "2026-11-15", "descricao": "Pix recebido", "valor": 100, "categoria": "Outras receitas"}])
car = gastos.salvar_cartao(uid, {"nome": "Nubank", "fecha": 3, "vence": 10, "limite": 5000})
gastos.adicionar_compra(uid, {"data": "2026-11-18", "descricao": "Geladeira", "valor": -1200, "cartao": car["id"], "parcelas": 2})
ok(copiloto.saldo_atual(uid, hoje) == 2900, f"saldo de hoje = 3000 - 200 + 100 (a compra no cartão não sai da conta): {copiloto.saldo_atual(uid, hoje)}")
media, dias = copiloto.gasto_diario(gastos.ler(uid)["itens"], hoje)
ok(abs(media - 200 / 14) < 0.01, f"gasto do dia a dia: R$ 200 em menos de 2 semanas conta como 200/14 por dia ({media})")
orc = {"renda_mensal": 5000, "dia_renda": 5}
contas_ = [{"nome": "Aluguel", "valor": 1500, "recorrente": True, "dia": 1, "criado": "2026-01"}]
p = copiloto.previsao(uid, orc, contas_, hoje)
d = {x["data"]: x for x in p["serie"]}
ok(any(e["descricao"] == "Aluguel" for e in d["2026-12-01"]["eventos"]) and any(e["tipo"] == "renda" for e in d["2026-12-05"]["eventos"]),
   "aluguel dia 1 e salário dia 5 entram na previsão")
fat_dez = next(e for e in d["2026-12-10"]["eventos"] if e["tipo"] == "fatura")
ok(fat_dez["valor"] == -600, f"a fatura do cartão (1ª parcela) sai no vencimento: {fat_dez}")
ok(p["proximo_salario"] == "2026-12-05", "próximo salário")
# até 04/12: 2900 - 1500 (aluguel em 01/12) = 1400 em 14 dias; o dia 1/12 limita: 1400/11 por dia
esperado = round(min(2900 / 1, 1400 / 11, 1400 / 14), 2)
ok(p["pode_gastar_por_dia"] == esperado, f"pode gastar por dia até o salário sem ficar no vermelho: {p['pode_gastar_por_dia']} (esperado {esperado})")
p2 = copiloto.previsao(uid, {"renda_mensal": 0, "dia_renda": 0}, contas_ + [{"nome": "IPVA", "valor": 4000, "vencimento": "2026-12-15"}], hoje)
ok(p2["fica_negativo"] and p2["fica_negativo"]["data"] <= "2026-12-15", f"sem salário e com IPVA, avisa quando fica negativo: {p2['fica_negativo']}")
p3 = copiloto.previsao(uid, orc, contas_ + [{"nome": "Fatura Nubank (PDF)", "valor": 650, "vencimento": "2026-12-10", "categoria": "Cartão de crédito"}], hoje)
ev10 = {x["data"]: x for x in p3["serie"]}["2026-12-10"]["eventos"]
ok(sum(e["valor"] for e in ev10) == -650 and len(ev10) == 1,
   f"fatura nas contas do mês e no cartão cadastrado: sai do saldo uma vez só, pelo maior valor ({ev10})")
r = c.get("/api/previsao", headers=H).json()
ok("saldo_atual" in r and len(r["serie"]) == copiloto.DIAS_PREVISAO, "rota /api/previsao")

print("== conferência com o banco")
gastos.adicionar(uid, [{"data": "2026-11-16", "descricao": "Farmácia São João", "valor": -80},
                       {"data": "2026-11-17", "descricao": "Farmacia Sao Joao", "valor": -80}])
cf = copiloto.conferir(uid, 2700, hoje)
ok(cf["esperado"] == 2740 and cf["diferenca"] == -40, f"esperado 2740, banco 2700: diferença {cf['diferenca']}")
ok(any(x["tipo"] == "repetido" and "Farm" in x["texto"] for x in cf["pistas"]), "aponta o lançamento provavelmente repetido")
ok(any(x["tipo"] == "faltando" and "a mais" in x["texto"] for x in cf["pistas"]), "explica que saiu dinheiro não lançado")
ok(copiloto.saldo_atual(uid, hoje) == 2700, "passa a contar do saldo real")
ok(c.post("/api/saldo", headers=H, json={"valor": 1e12}).status_code == 400, "saldo absurdo recusado")

copiloto.conferir(uid, 500)
gastos.adicionar(uid, [{"data": date.today().isoformat(), "descricao": "Padaria", "valor": -20}])
ok(copiloto.saldo_atual(uid) == 480, "gasto lançado depois de conferir, no mesmo dia, sai do saldo")
print("== planejar o imposto do mês")
movs = [{"data": "2026-03-01", "ticker": "PETR4", "tipo": "compra", "qtd": 1000, "preco": 30.0},
        {"data": "2026-03-01", "ticker": "VALE3", "tipo": "compra", "qtd": 100, "preco": 80.0},
        {"data": "2026-03-01", "ticker": "BOVA11", "tipo": "compra", "qtd": 100, "preco": 100.0},
        {"data": "2026-11-03", "ticker": "BOVA11", "tipo": "venda", "qtd": 50, "preco": 130.0},
        {"data": "2026-11-04", "ticker": "PETR4", "tipo": "venda", "qtd": 100, "preco": 40.0}]
pl = ir.planejar(movs, {"PETR4": 40.0, "VALE3": 60.0, "BOVA11": 130.0}, hoje)
ok(pl["vendas_acoes_mes"] == 4000 and pl["folga_isencao"] == 16000, f"vendeu R$ 4 mil em ações: ainda cabem R$ 16 mil ({pl['folga_isencao']})")
pe = next(x for x in pl["vender_sem_imposto"] if x["ticker"] == "PETR4")
ok(pe["qtd_isenta"] == 400 and pe["lucro_isento"] == 4000, f"PETR4: 400 ações (R$ 16 mil) com R$ 4 mil de lucro sem imposto: {pe['qtd_isenta']}")
ok(not any(x["ticker"] == "BOVA11" for x in pl["vender_sem_imposto"]), "ETF não entra na isenção")
va = next(x for x in pl["prejuizos_nao_realizados"] if x["ticker"] == "VALE3")
ok(pl["imposto_do_mes"] == 225 and va["imposto_que_abate_no_mes"] == 225, f"o prejuízo de VALE3 abateria os R$ 225 do ETF: {va['imposto_que_abate_no_mes']}")
for m in movs: c.post("/api/operacoes", headers=H, json=m)
r = c.get("/api/ir/planejar", headers=H)
ok(r.status_code == 200 and "folga_isencao" in r.json() and r.json()["notas"], "rota /api/ir/planejar")

print("== perguntas com números conferidos")
gastos.adicionar(uid, [{"data": date.today().isoformat(), "descricao": "Supermercado", "valor": -50, "categoria": "Mercado"}])  # no mês de hoje
ctx = server.contexto_pessoa(uid)
x = copiloto.responder("quanto gastei com educação?", ctx)
ok("nada lançado em educação" in x["resposta"].lower(), f"categoria sem gasto no mês: diz que não há nada, não o total geral ({x['resposta'][:80]})")
for perg, palavra in [("Quanto posso gastar por dia até o salário?", "por dia"), ("quanto está a fatura do cartão?", "Nubank"),
                      ("tenho imposto pra pagar?", "DARF"), ("quanto gastei com mercado?", "Mercado"), ("minha reserva de emergência?", "reserva")]:
    x = copiloto.responder(perg, ctx)
    ok(palavra.lower() in x["resposta"].lower() and x["fonte"] == "regras", f"{perg} -> {x['resposta'][:110]}")
    ok(not __import__("checagem").suspeitos(x["resposta"], __import__("checagem").conhecidos(ctx)), "  números da resposta estão nos dados")
falsa = lambda *a, **k: {"resposta": "Você pode gastar R$ 987,65 por dia."}
x = copiloto.responder("Quanto posso gastar por dia?", ctx, falsa)
ok(x["fonte"] == "regras" and "987" not in x["resposta"] and x.get("nota"), "IA com número inventado: vale a resposta das regras")
boa = lambda *a, **k: {"resposta": f"Hoje a conta deve ter R$ {ctx['previsao']['saldo_atual']:,.2f}.".replace(",", "X").replace(".", ",").replace("X", ".")}
x = copiloto.responder("qual meu saldo?", ctx, boa)
ok(x["fonte"] == "ia", f"IA com número certo é aceita: {x['resposta']}")
ok(copiloto.responder("qual a capital da França?", ctx)["sugestoes"], "pergunta fora do assunto: mostra o que dá para perguntar")
r = c.post("/api/perguntar", headers=H, json={"pergunta": "Quanto posso gastar por dia?"}).json()
ok(r["conferida"] and "por dia" in r["resposta"], "rota /api/perguntar")

print("== pergunta pelo WhatsApp")
cod = c.post("/api/whatsapp/codigo", headers=H).json()["codigo"]
server.wa_mensagem("5511977776666", f"vincular {cod}")
ok("por dia" in server.wa_mensagem("5511977776666", "quanto posso gastar por dia?"), "pergunta pelo WhatsApp é respondida, não vira gasto")
ok("Anotado" in server.wa_mensagem("5511977776666", "gastei 12 no café"), "gasto pelo WhatsApp continua sendo lançado")

print("== uso do dia a dia: frases, parcelas sem cartão e perguntas novas (09/12)")
h9 = date(2026, 12, 9)
for frase, data_, desc, valor, cat in [
        ("paguei a conta de luz 187,35 dia 5", "2026-12-05", "Conta de luz", -187.35, "Contas da casa"),
        ("paguei dia 5 a conta de luz 187,35", "2026-12-05", "Conta de luz", -187.35, "Contas da casa"),
        ("paguei 80 de gás dia 20", "2026-11-20", "Gás", -80.0, "Contas da casa"),  # verbo no passado, dia que não chegou: mês passado
        ("vou pagar 300 de aluguel dia 20", "2026-12-20", "Aluguel", -300.0, "Moradia"),
        ("gastei 25 reais no dia", "2026-12-09", "Dia", -25.0, "Mercado"),  # "no Dia" é o supermercado, não uma data
        ("gastei 30 dia 0", "2026-12-09", "Gasto", -30.0, None),
        ("pão de queijo 12", "2026-12-09", "Pão de queijo", -12.0, None)]:
    x = gastos.interpretar(frase, h9)
    ok(x["data"] == data_ and x["descricao"] == desc and x["valor"] == valor
       and (cat is None or gastos.categoria_auto(x["descricao"], x["valor"], []) == cat), f"\"{frase}\" -> {x['descricao']}, {x['valor']}, {x['data']}")
ok(gastos.interpretar("paguei 10 dia 31", date(2026, 12, 1))["data"] == "2026-11-30", "dia 31 num mês de 30 dias vira o último dia do mês")

S2 = c.post("/api/conta/cadastrar", json={"nome": "Parc", "email": "parc@ex.com", "senha": "senhateste1"}).json()
H2, uid2 = {"Authorization": "Bearer " + S2["token"]}, S2["usuario"]["id"]
hj = date.today()
r = c.post("/api/gastos/rapido", headers=H2, json={"texto": "comprei TV 2400 em 10x no cartão"}).json()
its = sorted([x for x in gastos.ler(uid2)["itens"] if x["descricao"].startswith("TV")], key=lambda x: x["data"])
ok(len(its) == 10 and all(x["valor"] == -240 for x in its) and its[0]["data"] == hj.isoformat() and its[0]["descricao"] == "TV (1/10)"
   and its[-1]["parcela"] == "10/10" and len({x["grupo"] for x in its}) == 1 and len({x["data"][:7] for x in its}) == 10,
   f"parcelado sem cartão cadastrado: 10 parcelas de R$ 240, uma em cada mês ({[x['data'] for x in its][:3]}...)")
ok(len(r["criados"]) == 10 and r["entendido"]["parcelas"] == 10 and not r["entendido"]["cartao"], "a rota devolve as 10 parcelas")
ok(gastos.resumo(uid2)["gastos"] == 240, f"o mês da compra recebe só a 1ª parcela, não R$ 2.400 ({gastos.resumo(uid2)['gastos']})")
ok(copiloto.gasto_diario(gastos.ler(uid2)["itens"], hj)[0] == 0, "parcelas não entram no ritmo de gastos do dia a dia")
armazem.gravar("saldo_conta", uid2, {"valor": 1000.0, "data": hj.isoformat()})
pv = copiloto.previsao(uid2, {}, [], hj)
ev2 = [e for p_ in pv["serie"] for e in p_["eventos"] if e["descricao"] == "TV (2/10)"]
ok(len(ev2) == 1 and ev2[0]["valor"] == -240 and ev2[0]["tipo"] == "parcela", f"a 2ª parcela sai da previsão do saldo no dia dela ({ev2})")
pt = gastos.adicionar_parcelado(uid2, {"data": "2026-01-31", "descricao": "Curso", "valor": -1000, "parcelas": 3})
ok([x["valor"] for x in pt] == [-333.33, -333.33, -333.34] and [x["data"] for x in pt] == ["2026-01-31", "2026-02-28", "2026-03-31"],
   "3 parcelas somam o total exato e caem no último dia dos meses curtos")
ok(all(x["valor"] > 0 for x in gastos.adicionar_parcelado(uid2, {"data": "2026-01-10", "descricao": "Venda", "valor": 600, "parcelas": 2})),
   "receita parcelada continua receita")
cod2 = c.post("/api/whatsapp/codigo", headers=H2).json()["codigo"]
server.wa_mensagem("5511955554444", f"vincular {cod2}")
ok("uma parcela por mês" in server.wa_mensagem("5511955554444", "comprei sofá 1800 em 6x"), "WhatsApp avisa que cada parcela ficou no mês dela")

armazem.gravar("carteira", uid2, {"pos": {"TESOURO_SELIC": {"saldo": 5000, "pct": 100}, "LCI_LCA": {"saldo": 10000, "pct": 90},
                                         "PETR4": {"qtd": 100, "pm": 30}}})
ctx2 = server.contexto_pessoa(uid2)
chk = __import__("checagem")
ok(len(ctx2.get("renda_fixa", [])) == 2 and all(x["rend_mes"] > 0 for x in ctx2["renda_fixa"]), "contexto das perguntas tem quanto rende cada título")
for perg, tem, nao in [("quanto rende meu tesouro selic?", ["Tesouro Selic", "por mês"], ["LCI"]),
                       ("quanto rendem minhas aplicações?", ["Somando", "sem IR"], []),
                       ("rendimento da poupança", ["Não há poupança"], ["R$"]),
                       ("vale a pena vender PETR4?", ["Investir", "100 cotas de PETR4", "R$ 30,00"], []),
                       ("devo comprar mais ações?", ["carteira recomendada"], [])]:
    x = copiloto.responder(perg, ctx2)
    ok(all(t in x["resposta"] for t in tem) and not any(t in x["resposta"] for t in nao) and x["fonte"] == "regras", f"{perg} -> {x['resposta'][:120]}")
    ok(not chk.suspeitos(x["resposta"], chk.conhecidos(ctx2)), "  números da resposta estão nos dados")
ok("ação" not in copiloto.responder("quanto paguei de juros no cartão?", ctx2)["resposta"].lower()[:40], "juros do cartão não vira resposta de investimento")
ok(copiloto.responder("quanto posso vender sem imposto?", ctx2)["assunto"] == "imposto", "vender sem imposto continua sendo pergunta de imposto")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
