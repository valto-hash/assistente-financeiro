"""Testa o que veio da comparação com os concorrentes: imposto de renda (apuração mensal, DARF, declaração), operações
registradas no app, lançamento rápido por frase, cartões com fatura e parcelas, agenda de proventos, comparador de renda
fixa, vencimentos, exportação em planilha, verificação em duas etapas e WhatsApp.
Uso: python3 testes/test_novidades.py"""
import os, sys, json, tempfile, time, hmac, hashlib
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(APP_TOKEN="", WHATSAPP_TOKEN="tok", WHATSAPP_PHONE_ID="123", WHATSAPP_VERIFY_TOKEN="verifica",
                  WHATSAPP_APP_SECRET="segredo-wa", WHATSAPP_NUMERO="5511900000000")
import mocks, server, usuarios, ir, rendafixa, gastos  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

S = c.post("/api/conta/cadastrar", json={"nome": "Nova", "email": "nova@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
uid = S["usuario"]["id"]

print("== imposto de renda (regras da Receita)")
movs = [
    {"data": "2025-01-10", "ticker": "PETR4", "tipo": "compra", "qtd": 1000, "preco": 30.0},
    {"data": "2025-02-10", "ticker": "PETR4", "tipo": "venda", "qtd": 500, "preco": 36.0},     # vendas 18 mil: isento
    {"data": "2025-03-10", "ticker": "PETR4", "tipo": "venda", "qtd": 500, "preco": 50.0},     # vendas 25 mil: 15% de 10 mil
    {"data": "2025-04-01", "ticker": "HGLG11", "tipo": "compra", "qtd": 100, "preco": 160.0},
    {"data": "2025-05-05", "ticker": "HGLG11", "tipo": "venda", "qtd": 50, "preco": 150.0},    # FII: prejuízo de 500
    {"data": "2025-06-05", "ticker": "HGLG11", "tipo": "venda", "qtd": 50, "preco": 180.0},    # lucro 1000 - 500 = 500 * 20%
    {"data": "2025-07-01", "ticker": "BOVA11", "tipo": "compra", "qtd": 10, "preco": 100.0},
    {"data": "2025-07-20", "ticker": "BOVA11", "tipo": "venda", "qtd": 10, "preco": 105.0},    # ETF: 50 de lucro, 7,50 < 10
    {"data": "2025-08-04", "ticker": "BOVA11", "tipo": "compra", "qtd": 10, "preco": 100.0},
    {"data": "2025-08-29", "ticker": "BOVA11", "tipo": "venda", "qtd": 10, "preco": 110.0},    # 100 * 15% = 15 + 7,50 acumulado
]
ap = ir.apurar(movs)
M = {m["mes"]: m for m in ap["meses"]}
ok(M["2025-02"]["isento_acoes"] and M["2025-02"]["darf"] == 0 and M["2025-02"]["lucro_isento"] == 3000, f"fev: vendas de R$ 18 mil isentas, lucro isento {M['2025-02']['lucro_isento']}")
ok(abs(M["2025-03"]["darf"] - 1500) < 0.01 and M["2025-03"]["codigo"] == "6015", f"mar: 15% de R$ 10 mil = {M['2025-03']['darf']}")
ok(M["2025-03"]["vencimento"] == "2025-04-30", f"DARF vence no último dia útil do mês seguinte: {M['2025-03']['vencimento']}")
ok(M["2025-05"]["darf"] == 0 and M["2025-05"]["prejuizo_a_compensar"].get("fii") == 500, f"FII com prejuízo guarda R$ 500: {M['2025-05']['prejuizo_a_compensar']}")
ok(abs(M["2025-06"]["darf"] - 100) < 0.01, f"FII compensa o prejuízo: 20% de 500 = {M['2025-06']['darf']}")
ok(M["2025-07"]["darf"] == 0 and abs(M["2025-07"]["acumulado_proximo"] - 7.5) < 0.01, f"DARF abaixo de R$ 10 fica para o mês seguinte: {M['2025-07']['acumulado_proximo']}")
ok(abs(M["2025-08"]["darf"] - 22.5) < 0.01 and M["2025-08"]["vencimento"] == "2025-09-30", f"ago soma o acumulado: {M['2025-08']['darf']}")
dt = [{"data": "2025-09-02", "ticker": "VALE3", "tipo": "compra", "qtd": 100, "preco": 60.0},
      {"data": "2025-09-02", "ticker": "VALE3", "tipo": "venda", "qtd": 100, "preco": 62.0}]
ok(abs(ir.apurar(dt)["meses"][0]["darf"] - 40) < 0.01, "day trade: 20% de R$ 200 mesmo com vendas pequenas")
dc = ir.declaracao(movs + [{"data": "2025-10-01", "ticker": "ITSA4", "tipo": "compra", "qtd": 100, "preco": 10.0}],
                   [{"data": "2025-11-10", "ticker": "ITSA4", "tipo": "Dividendo", "valor": 12.0},
                    {"data": "2025-11-10", "ticker": "ITSA4", "tipo": "JCP", "valor": 8.0}], 2025, {"TESOURO_SELIC": 5000})
bens = {b["ticker"]: b for b in dc["bens"]}
ok(bens["ITSA4"]["custo_31_12"] == 1000 and bens["ITSA4"]["grupo"] == "03" and "PETR4" not in bens, "bens e direitos pelo custo, só o que sobrou")
ok(dc["isentos"]["Dividendos"] == 12 and dc["tributacao_exclusiva"]["Juros sobre capital próprio"] == 8, "dividendos isentos e JCP exclusivo")
ok("TESOURO_SELIC" in bens, "renda fixa entra nos bens")
erf = [{"data": "2026-02-02", "ticker": "IMAB11", "tipo": "compra", "qtd": 100, "preco": 90.0},
       {"data": "2026-03-02", "ticker": "IMAB11", "tipo": "venda", "qtd": 50, "preco": 110.0},
       {"data": "2026-03-03", "ticker": "BOVA11", "tipo": "compra", "qtd": 10, "preco": 100.0},
       {"data": "2026-03-20", "ticker": "BOVA11", "tipo": "venda", "qtd": 10, "preco": 90.0}]
ape = ir.apurar(erf)
mar = next(m for m in ape["meses"] if m["mes"] == "2026-03")
ok(ir.tipo_ativo("IMAB11") == "etf_rf" and mar["darf"] == 0 and mar["lucro"]["etf_rf"] == 1000 and ape["prejuizo_a_compensar"]["comum"] == 100,
   "ETF de renda fixa: IR retido na fonte, sem DARF e sem abater o prejuízo do BOVA11")
de = ir.declaracao(erf, [{"data": "2026-04-10", "ticker": "ITUB4", "tipo": "Dividendo", "valor": 60000.0},
                         {"data": "2026-05-10", "ticker": "BBAS3", "tipo": "Dividendo", "valor": 40000.0},
                         {"data": "2026-05-12", "ticker": "BBAS3", "tipo": "JCP", "valor": 100.0}], 2026)
ok("IMAB11" in {b["ticker"] for b in de["bens"]} and any("ITUB" in n and "10%" in n for n in de["notas"])
   and not any("BBAS" in n and "10%" in n for n in de["notas"]) and any("17,5%" in n for n in de["notas"]),
   f"declaração de 2026: ETF de renda fixa nos bens, aviso dos 10% acima de R$ 50 mil por empresa e do JCP de 17,5%: {de['notas']}")
ok(not ir.declaracao(movs, [{"data": "2025-11-10", "ticker": "ITSA4", "tipo": "JCP", "valor": 8.0}], 2025)["notas"], "2025: sem os avisos das regras de 2026")

print("== operações pelo app e rota /api/ir")
ok(c.post("/api/operacoes", headers=H, json={"data": "2099-01-01", "ticker": "PETR4", "tipo": "compra", "qtd": 1, "preco": 1}).status_code == 400, "data no futuro recusada")
for m in movs[:3]:
    ok(c.post("/api/operacoes", headers=H, json=m).status_code == 200, f"registrou {m['tipo']} de {m['ticker']}")
r = c.get("/api/ir?ano=2025", headers=H).json()
ok(any(m["mes"] == "2025-03" and abs(m["darf"] - 1500) < .01 for m in r["meses"]) and "contador" in r["aviso"], "rota /api/ir apura as operações registradas")
ops = c.get("/api/operacoes", headers=H).json()["itens"]
ok(c.delete("/api/operacoes/" + ops[0]["id"], headers=H).status_code == 200 and len(c.get("/api/operacoes", headers=H).json()["itens"]) == 2, "apaga operação")

print("== lançamento rápido e cartões")
hoje = date(2026, 11, 28)
x = gastos.interpretar("gastei 52,90 no mercado ontem", hoje)
ok(x["valor"] == -52.9 and x["data"] == "2026-11-27" and x["descricao"].lower().startswith("mercado"), f"frase simples: {x}")
x = gastos.interpretar("recebi 1.500 de salário dia 05/11", hoje)
ok(x["valor"] == 1500 and x["data"] == "2026-11-05" and "Salário" in x["descricao"], f"receita com data e acento: {x}")
x = gastos.interpretar("comprei TV em 10x de 240 no cartão", hoje, [{"id": "n", "nome": "Nubank"}])
ok(x["valor"] == -2400 and x["parcelas"] == 10, f"'10x de 240': 240 é a parcela, o total é 2.400 ({x['valor']})")
x = gastos.interpretar("sofá 3 vezes de 1.000,00", hoje)
ok(x["valor"] == -3000 and x["parcelas"] == 3, f"'3 vezes de 1.000,00': o 3 não é o valor ({x['valor']})")
ok(gastos.interpretar("tv 2400 em 10x", hoje)["valor"] == -2400, "'2400 em 10x': 2400 é o total")
car = c.post("/api/cartoes", headers=H, json={"nome": "Nubank", "fecha": 3, "vence": 10, "limite": 5000}).json()
ok(car.get("id") and c.post("/api/cartoes", headers=H, json={"nome": "", "fecha": 40, "vence": 1}).status_code == 400, "cadastra cartão e recusa inválido")
ok(gastos.fatura_de(car, date(2026, 11, 2)) == ("2026-11", date(2026, 11, 10)) and gastos.fatura_de(car, date(2026, 11, 3))[0] == "2026-12",
   "compra antes do fechamento cai na fatura do mês; no dia do fechamento, na seguinte")
r = c.post("/api/gastos/rapido", headers=H, json={"texto": "comprei TV 2400 em 10x no cartão nubank", "confirmar": False}).json()
ok(r["entendido"]["parcelas"] == 10 and r["entendido"]["cartao"] == car["id"] and r["criados"] == [], "prévia não lança nada")
r = c.post("/api/gastos/rapido", headers=H, json={"texto": "comprei TV 2400 em 10x no cartão nubank"}).json()
ok(len(r["criados"]) == 10 and all(i["valor"] == -240 for i in r["criados"]) and r["criados"][9]["parcela"] == "10/10", "10 parcelas de R$ 240")
fat = c.get("/api/cartoes", headers=H).json()["cartoes"][0]
rs = gastos.resumo(uid, "2026-11", date(2026, 11, 28))
ok(all(h["mes"] <= "2026-11" for h in rs["historico"]), f"parcelas futuras não aparecem como meses passados: {[h['mes'] for h in rs['historico']]}")
ok(fat["limite_usado"] >= 2400 - 240 and len(fat["faturas"]) >= 9, f"faturas abertas: {len(fat['faturas'])}, limite usado {fat['limite_usado']}")
r = c.post("/api/gastos", headers=H, json=[{"data": "2026-11-20", "descricao": "Sapato", "valor": -300, "cartao": car["id"], "parcelas": 3}])
ok(r.status_code == 200 and len(r.json()["criados"]) == 3, "compra parcelada pelo formulário")
ok(c.post("/api/gastos/rapido", headers=H, json={"texto": "almoço"}).status_code == 400, "sem valor: pede o valor")
ok(c.delete("/api/cartoes/" + car["id"], headers=H).status_code == 200, "apaga cartão")
c30 = {"id": "c30", "nome": "Fecha30", "fecha": 30, "vence": 7, "limite": 0}
ok([gastos.fatura_de(c30, date(2026, 1, 29), k)[0] for k in range(3)] == ["2026-02", "2026-03", "2026-04"],
   "parcelas em faturas seguidas, sem pular mês (compra em 29/01, fechamento dia 30, fevereiro com 28 dias)")
ok([gastos.fatura_de(c30, date(2026, 12, 31), k)[0] for k in range(3)] == ["2027-02", "2027-03", "2027-04"], "parcelas atravessando o ano")
car2 = c.post("/api/cartoes", headers=H, json={"nome": "Inter", "fecha": 25, "vence": 5, "limite": 3000}).json()
c.post("/api/gastos", headers=H, json=[{"data": "2026-11-20", "descricao": "Geladeira", "valor": -1200, "cartao": car2["id"], "parcelas": 1}])
f28 = next(k for k in gastos.faturas(uid, date(2026, 11, 28)) if k["id"] == car2["id"])
fe = [f for f in f28["faturas"] if f.get("situacao") == "fechada"]
ok(f28["fatura_fechada"] == "2026-12" and fe and fe[0]["total"] == 1200 and f28["limite_usado"] >= 1200,
   f"fatura fechada e ainda não vencida continua a pagar e no limite: {f28['fatura_fechada']}, {f28['limite_usado']}")
gastos.adicionar(uid, [{"data": "2026-11-29", "descricao": "Pagamento fatura Inter", "valor": -1200, "categoria": "Fatura do cartão"}])
f30 = next(k for k in gastos.faturas(uid, date(2026, 11, 30)) if k["id"] == car2["id"])
ok(f30["fatura_fechada"] is None and all(f["mes"] != "2026-12" for f in f30["faturas"]), "paga (lançada como Fatura do cartão): sai da lista e do limite")
f06 = next(k for k in gastos.faturas(uid, date(2026, 12, 6)) if k["id"] == car2["id"])
ok(all(f["mes"] != "2026-12" for f in f06["faturas"]), "depois do vencimento a fatura sai da lista")
rn = gastos.resumo(uid, "2026-11", date(2026, 12, 8))
ok(rn["fatura_ja_nos_gastos"] == 0 and rn["faturas"] == 1200, "fatura de novembro sem compras lançadas que venceram nela: sai inteira da sobra")
rd = gastos.resumo(uid, "2026-12", date(2026, 12, 8))
ok(rd["faturas"] == 0, "dezembro sem pagamento de fatura")
gastos.adicionar(uid, [{"data": "2026-12-05", "descricao": "Pagamento fatura Inter", "valor": -1200, "categoria": "Fatura do cartão"}])
rd = gastos.resumo(uid, "2026-12", date(2026, 12, 8))
ok(rd["fatura_ja_nos_gastos"] == 1200 and rd["saldo"] == round(rd["receitas"] - rd["gastos"], 2),
   f"fatura paga cujas compras já estão lançadas no app não sai duas vezes da sobra: {rd['saldo']}")
c.delete("/api/cartoes/" + car2["id"], headers=H)

print("== assinaturas e cobranças fixas")
its = [{"data": f"2026-{m:02d}-05", "descricao": "Netflix.com", "valor": -v, "categoria": "Assinaturas"} for m, v in ((9, 39.9), (10, 39.9), (11, 44.9), (12, 44.9))]
its += [{"data": f"2026-{m:02d}-12", "descricao": "Smart Fit mensalidade", "valor": -119.9, "categoria": "Saúde"} for m in (9, 10, 11)]
its += [{"data": f"2026-{m:02d}-{d:02d}", "descricao": "Uber trip", "valor": -25.0, "categoria": "Transporte"} for m in (10, 11, 12) for d in (3, 9, 17)]
its += [{"data": "2026-07-10", "descricao": "Spotify", "valor": -21.9, "categoria": "Assinaturas"},
        {"data": "2026-11-20", "descricao": "Geladeira (2/10)", "valor": -200, "parcela": "2/10", "categoria": "Compras"},
        {"data": "2026-12-20", "descricao": "Geladeira (3/10)", "valor": -200, "parcela": "3/10", "categoria": "Compras"}]
asn = gastos.assinaturas(its, date(2026, 12, 8))
nomes = {a["nome"]: a for a in asn["itens"]}
ok(set(nomes) == {"Netflix.com", "Smart Fit mensalidade"} and asn["por_mes"] == round(44.9 + 119.9, 2),
   f"acha assinaturas (categoria ou mesma cobrança todo mês), sem Uber, parcelas ou o que parou: {list(nomes)}")
ok(nomes["Netflix.com"]["aumento_pct"] == round((44.9 / 39.9 - 1) * 100, 1) and nomes["Smart Fit mensalidade"]["aumento_pct"] is None, "avisa quando o preço subiu")

print("== dívidas (avalanche x bola de neve) e à vista x parcelado")
import dividas  # noqa: E402
pmt = round(1000 * .02 / (1 - 1.02 ** -12), 2)
s1 = dividas.simular([{"nome": "a", "saldo": 1000, "juros_mes": 2, "parcela": pmt}], 0)
ok(s1["meses"] == 12 and abs(s1["juros"] - (pmt * 12 - 1000)) < .2, f"tabela Price: R$ 1.000 a 2% em 12x de {pmt} acaba em 12 meses ({s1})")
dvs = [{"nome": "Cartão", "saldo": 3000, "juros_mes": 12, "parcela": 400}, {"nome": "Empréstimo", "saldo": 1000, "juros_mes": 3, "parcela": 150},
       {"nome": "Loja", "saldo": 500, "juros_mes": 5, "parcela": 100}]
pl = dividas.plano(dvs, 300)
ok(pl["avalanche"]["juros"] <= pl["bola_de_neve"]["juros"] and pl["recomendado"] == "avalanche", "avalanche nunca paga mais juros que a bola de neve")
ok(pl["bola_de_neve"]["ordem"][0]["nome"] == "Loja" and pl["economia_vs_minimo"] > 0, "bola de neve acaba primeiro a menor; o extra economiza juros")
ok(any("Cartão" in a and "6%" in a for a in pl["avisos"]), "aviso de juros altos no cartão")
nunca = dividas.plano([{"nome": "Rotativo", "saldo": 5000, "juros_mes": 15, "parcela": 500}], 0)
ok(not nunca["avalanche"]["terminou"] and any("nunca acaba" in a for a in nunca["avisos"]), "parcela menor que os juros: avisa que nunca acaba")
ok(c.put("/api/dividas", headers=H, json={"itens": [{"nome": "", "saldo": 1, "juros_mes": 1, "parcela": 1}]}).status_code == 400, "dívida sem nome recusada")
rd = c.put("/api/dividas", headers=H, json={"itens": dvs, "extra": 300}).json()
ok(len(rd["itens"]) == 3 and rd["plano"]["recomendado"] == "avalanche" and c.get("/api/dividas", headers=H).json()["extra"] == 300, "salva as dívidas e devolve o plano")
av = dividas.avista_parcelado(1000, 10, 100, 15)
ok(av["melhor"] == "parcelado" and av["juros_embutidos_mes"] == 0, "sem desconto à vista e sem juros: parcelar e deixar rendendo sai melhor")
av = dividas.avista_parcelado(900, 10, 100, 15)
ok(av["melhor"] == "avista" and 1.9 < av["juros_embutidos_mes"] < 2.0 and "1,9" in av["conclusao"], f"10% de desconto à vista em 10x: juros embutidos de ~1,96% ao mês ({av['juros_embutidos_mes']})")
ok(c.post("/api/calc/avista-parcelado", json={"avista": 900, "parcelas": 10, "valor_parcela": 100}).json()["melhor"] == "avista", "rota da calculadora")
ok(c.post("/api/calc/avista-parcelado", json={"avista": 0, "parcelas": 10, "valor_parcela": 100}).status_code == 400, "calculadora recusa preço zero")

print("== renda fixa e agenda")
a = rendafixa.simular({"tipo": "lci", "taxa": 90}, 10000, 365, 10, 4)
b = rendafixa.simular({"tipo": "cdb", "taxa": 100}, 10000, 365, 10, 4)
ok(a["ir"] == 0 and abs(b["ir"] - (b["bruto"] - 10000) * 0.175) < 0.01, "LCI isenta; CDB de 1 ano paga 17,5%")
ok(rendafixa.aliquota_ir(180) == .225 and rendafixa.aliquota_ir(181) == .2 and rendafixa.aliquota_ir(721) == .15, "tabela regressiva")
ok([rendafixa.aliquota_iof(d) for d in (1, 10, 15, 29, 30, 31)] == [.96, .66, .5, .03, 0, 0], "tabela do IOF (Decreto 6.306/2007)")
c10 = rendafixa.simular({"tipo": "cdb", "taxa": 100}, 10000, 10, 15, 4)
ganho = c10["bruto"] - 10000
ok(abs(c10["iof"] - ganho * .66) < .01 and abs(c10["ir"] - (ganho - c10["iof"]) * .225) < .01
   and abs(c10["liquido"] - (c10["bruto"] - c10["iof"] - c10["ir"])) < .02, f"resgate em 10 dias paga IOF de 66% do rendimento e IR sobre o resto: {c10}")
cp90 = rendafixa.comparar([{"tipo": "lci", "taxa": 98}, {"tipo": "cdb", "taxa": 100}], 10000, 90, 15, 4)
l90 = next(o for o in cp90["opcoes"] if o["tipo"] == "lci")
ok(l90.get("indisponivel") and not l90["melhor"] and cp90["melhor"] == "cdb", "LCI em 90 dias: indisponível (carência de 6 meses), não é a melhor")
ok(not rendafixa.simular({"tipo": "lci", "taxa": 90}, 10000, 180, 15, 4).get("indisponivel"), "LCI em 6 meses: disponível")
s1 = rendafixa.simular({"tipo": "pre", "taxa": 14}, 10000, 1825, 15, 4)
ok(10000 * .002 * 5 < s1["custodia"] < s1["bruto"] * .002 * 5, f"custódia sobre o saldo de cada mês, não só sobre o valor aplicado: {s1['custodia']}")
ok(rendafixa.simular({"tipo": "selic"}, 8000, 365, 15, 4, 15)["custodia"] < 5, "Tesouro Selic: custódia só sobre o que passa de R$ 10 mil")
cp = c.post("/api/rendafixa/comparar", json={"valor": 10000, "dias": 365, "opcoes": [{"tipo": "lci", "taxa": 90}, {"tipo": "cdb", "taxa": 100}]}).json()
lci = next(o for o in cp["opcoes"] if o["tipo"] == "lci")
ok(lci["equivale_cdb_pct_cdi"] > 100 and cp["melhor"] in ("lci", "cdb") and "promessa" in cp["aviso"], f"LCI 90% equivale a CDB de {lci['equivale_cdb_pct_cdi']}% do CDI")
c.put("/api/carteira", headers=H, json={"dados": {"pos": {"TESOURO_IPCA": {"saldo": 1000, "venc": (date.today() + timedelta(days=20)).isoformat()},
                                                         "PETR4": {"qtd": 100, "pm": 30}}}, "base": 0})
v = c.get("/api/rendafixa/vencimentos", headers=H).json()["itens"]
ok(len(v) == 1 and v[0]["situacao"] == "vence em até 30 dias", f"vencimento guardado e avisado: {v}")
ag = c.post("/api/agenda_proventos", headers=H, json={"pos": {"HGLG11": {"qtd": 100}, "BOVA11": {"qtd": 10}}}).json()
h = next((x for x in ag.get("ativos", []) if x["ticker"] == "HGLG11"), None)
ok(h and h["frequencia"] == "mensal" and h["proxima_estimada"] > date.today().isoformat() and len(h["pagamentos_12m"]) >= 11
   and all(x["ticker"] != "BOVA11" for x in ag["ativos"]) and "estimadas" in ag["aviso"] and ag["proximos_meses"],
   f"agenda: FII mensal, próxima data-com estimada {h and h['proxima_estimada']}, sem ETFs")

print("== exportar")
for t in ("carteira", "operacoes", "ir", "gastos"):
    e = c.get("/api/exportar/" + t, headers=H)
    ok(e.status_code == 200 and "text/csv" in e.headers["content-type"] and e.text.count("\n") >= 2, f"planilha de {t}: {e.text.count(chr(10))} linhas")
ok(c.get("/api/exportar/xyz", headers=H).status_code == 404 and c.get("/api/exportar/gastos").status_code == 401, "tipo desconhecido e sem login recusados")

print("== verificação em duas etapas")
ini = c.post("/api/conta/2fa/iniciar", headers=H).json()
ok(ini["uri"].startswith("otpauth://totp/") and len(ini["segredo"]) >= 26, "gera o segredo para o app autenticador")
ok(c.post("/api/conta/2fa/ativar", headers=H, json={"codigo": "000000"}).status_code == 400, "código errado não liga")
ok(c.post("/api/conta/2fa/ativar", headers=H, json={"codigo": usuarios.totp(ini["segredo"])}).status_code == 200, "liga com o código certo")
r = c.post("/api/conta/entrar", json={"email": "nova@ex.com", "senha": "senhateste1"})
ok(r.status_code == 401 and r.json()["detail"]["precisa_2fa"], "senha certa sem código: pede o código")
r = c.post("/api/conta/entrar", json={"email": "nova@ex.com", "senha": "senhateste1", "codigo": usuarios.totp(ini["segredo"])})
ok(r.status_code == 200 and r.json()["usuario"]["dois_fatores"], "entra com senha e código")
ok(c.post("/api/conta/2fa/desativar", headers=H, json={"codigo": "123"}).status_code == 400, "desligar exige o código")
ok(c.post("/api/conta/2fa/desativar", headers=H, json={"codigo": usuarios.totp(ini["segredo"])}).status_code == 200
   and c.post("/api/conta/entrar", json={"email": "nova@ex.com", "senha": "senhateste1"}).status_code == 200, "desligado, volta a entrar só com a senha")

print("== WhatsApp")
ok(c.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verifica", "hub.challenge": "42"}).text == "42", "verificação da Meta")
ok(c.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "errado", "hub.challenge": "42"}).status_code == 403, "token errado recusado")
cod = c.post("/api/whatsapp/codigo", headers=H).json()["codigo"]
ok("não está ligado" in server.wa_mensagem("5511988887777", "gastei 10 no café"), "número desconhecido não lança")
ok("Pronto" in server.wa_mensagem("5511988887777", f"vincular {cod}") and "inválido" in server.wa_mensagem("5511900001111", f"vincular {cod}"),
   "vincula com o código, que só vale uma vez")
antes = len(gastos.ler(uid)["itens"])
resp = server.wa_mensagem("5511988887777", "gastei 35,50 no uber hoje")
ok("Anotado" in resp and "35,50" in resp and len(gastos.ler(uid)["itens"]) == antes + 1, f"lança pela mensagem: {resp}")
ok(c.get("/api/whatsapp", headers=H).json()["vinculado"] == "final 7777", "tela mostra o final do número")
enviados = []
server.wa_enviar = lambda para, txt: enviados.append((para, txt))
corpo = json.dumps({"entry": [{"changes": [{"value": {"messages": [{"from": "5511988887777", "type": "text", "text": {"body": "paguei 20 de pão"}}]}}]}]}).encode()
ok(c.post("/api/whatsapp/webhook", content=corpo, headers={"x-hub-signature-256": "sha256=errada"}).status_code == 403, "assinatura errada recusada")
sig = "sha256=" + hmac.new(b"segredo-wa", corpo, hashlib.sha256).hexdigest()
ok(c.post("/api/whatsapp/webhook", content=corpo, headers={"x-hub-signature-256": sig, "content-type": "application/json"}).status_code == 200, "assinatura certa aceita")
time.sleep(0.5)
ok(enviados and "Anotado" in enviados[0][1], f"responde no WhatsApp: {enviados[:1]}")
ok("desligado" in server.wa_mensagem("5511988887777", "desvincular") and c.get("/api/whatsapp", headers=H).json()["vinculado"] is None, "desvincula")

# ---- "Você pretende investir?": a resposta fica na conta e vale em qualquer aparelho
r_ = c.put("/api/carteira", headers=H, json={"dados": {"pos": {}, "investe": "nao"}, "base": c.get("/api/carteira", headers=H).json()["versao"]})
ok(r_.status_code == 200 and c.get("/api/carteira", headers=H).json()["dados"].get("investe") == "nao", "a resposta 'não pretendo investir' fica salva na conta")
r_ = c.put("/api/carteira", headers=H, json={"dados": {"pos": {}, "investe": "talvez<script>"}, "base": r_.json()["versao"]})
ok("investe" not in c.get("/api/carteira", headers=H).json()["dados"], "valor inválido não é guardado")

# ---- segurança: trocar de IP não ajuda a adivinhar senha; HEAD / e favicon respondem
server.fails.clear()
cods = [c.post("/api/conta/entrar", json={"email": "nova@ex.com", "senha": f"errada{i}"},
               headers={"x-forwarded-for": f"9.9.{i}.1"}).status_code for i in range(server.LIMITE_CONTA + 2)]
ok(cods[:server.LIMITE_CONTA] == [401] * server.LIMITE_CONTA and cods[-1] == 429,
   f"20 senhas erradas de IPs diferentes bloqueiam a conta por 1 hora ({cods[-3:]})")
ok(c.post("/api/conta/entrar", json={"email": "outra@ex.com", "senha": "x"}, headers={"x-forwarded-for": "7.7.7.7"}).status_code == 401,
   "as outras contas continuam entrando normalmente")
falso = [c.post("/api/conta/entrar", json={"email": f"z{i}@ex.com", "senha": "x"},
                headers={"cf-connecting-ip": "5.5.5.5", "x-forwarded-for": f"1.2.{i}.3"}).status_code for i in range(server.LIMITE_IP + 1)]
ok(falso[-1] == 429, "o IP vem do CF-Connecting-IP (escrito pela Cloudflare), não do X-Forwarded-For que quem chama inventa")
server.fails.clear()
hd = c.get("/").headers
ok(hd.get("x-frame-options") == "DENY" and hd.get("x-content-type-options") == "nosniff" and "frame-ancestors" in hd.get("content-security-policy", ""),
   "cabeçalhos de segurança na página (sem abrir dentro de outro site)")
ok(c.head("/").status_code == 200 and c.get("/favicon.ico").status_code == 200, "HEAD / e /favicon.ico respondem 200")

print("== números inválidos não entram (NaN e infinito quebravam a tela)")
ruins = [c.post("/api/gastos", headers=H, json=[{"data": "2026-12-01", "descricao": "x", "valor": v}]).status_code for v in ("NaN", "Infinity", "-Infinity")]
ok(ruins == [422] * 3 and c.get("/api/gastos", headers=H).status_code == 200, f"lançamento com NaN ou infinito é recusado e a lista continua abrindo ({ruins})")
ok(c.post("/api/rendafixa/comparar", json={"valor": 1000, "dias": 365, "opcoes": [{"tipo": "cdb", "taxa": "NaN"}]}).status_code == 422,
   "renda fixa recusa taxa NaN")
lim = c.put("/api/gastos-limites", headers=H, json={"Mercado": "Infinity", "Lazer e viagens": 300}).json()["limites"]
ok("Mercado" not in lim and lim.get("Lazer e viagens") == 300 and c.get("/api/gastos", headers=H).status_code == 200,
   "limite infinito por categoria é ignorado")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
