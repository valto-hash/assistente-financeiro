"""Imposto de renda do salário e da declaração anual com as regras de 2026 (Lei 15.270/2025, INSS de 2026).
Os valores esperados vêm dos exemplos publicados pela Receita, pelo eSocial e pelo governo (SIPEC) ou foram conferidos à mão.
Uso: python3 testes/test_irpf.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_TOKEN"] = ""
import mocks, server, irpf  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

print("== INSS de 2026 (faixas progressivas, teto R$ 8.475,55)")
ok(irpf.inss_clt(1621) == 121.57 and irpf.inss_clt(5000) == 501.50, "R$ 1.621 paga 121,57 e R$ 5.000 paga 501,50")
ok(irpf.inss_clt(8475.55) == 988.07 and irpf.inss_clt(30000) == 988.07, "desconto máximo de R$ 988,07 a partir do teto (cada faixa é cortada na segunda casa)")
velhas = irpf.vigente()["inss"]
irpf.usar({"inss": [(1045.00, 0.075), (2089.60, 0.09), (3134.40, 0.12), (6101.06, 0.14)]})
ok(irpf.inss_clt(2500) == 221.62, f"exemplo do Manual do eSocial (faixas de 2020, R$ 2.500): 78,37 + 94,01 + 49,24 = 221,62 ({irpf.inss_clt(2500)})")
irpf.usar()

print("== exemplos oficiais do imposto do mês (centavo a centavo)")
# (rendimento, dedução usada, imposto da tabela, redução, imposto final). Receita, 11/12/2025 (R$ 4.500 e R$ 6.000) e Comunica SIPEC 566295
for rend, ded, tab, red, fim in ((4500, 607.20, 200.39, 200.39, 0), (6000, 607.20, 574.29, 179.75, 394.54), (4000, 607.20, 114.76, 114.76, 0), (5000, 607.20, 312.89, 312.89, 0),
                                 (5000.01, 607.20, 312.89, 312.89, 0), (5250, 607.20, 369.14, 279.61, 89.53), (7350, 838.60, 881.91, 0, 881.91), (7350.01, 838.60, 881.91, 0, 881.91),
                                 (6482.38, 623.18, 702.55, 115.52, 587.03), (6482.38, 2204.84, 286.96, 115.52, 171.44)):
    f = irpf._na_fonte(rend, 0 if ded == 607.20 else ded)
    ok((f["imposto_tabela"], f["reducao_2026"], f["ir"]) == (tab, red, fim), f"R$ {rend}: tabela {tab}, redução {red}, imposto {fim} (app: {f['imposto_tabela']}, {f['reducao_2026']}, {f['ir']})")
ok([irpf.cent(x) for x in (1790.635, 0.005, -0.005, 2.675, 0)] == [1790.64, 0.01, -0.01, 2.68, 0], "meio centavo sobe, como nas contas da Receita")

print("== IR do mês com a redução de 2026")
m = irpf.mensal(5000)
ok(m["imposto_tabela"] == 312.89 and m["reducao_2026"] == 312.89 and m["ir"] == 0, "R$ 5.000: a tabela daria 312,89 e a redução zera")
ok(m["usa_simplificado"] and m["base"] == 4392.80, "R$ 5.000 usa o desconto simplificado de R$ 607,20 (maior que o INSS)")
m = irpf.mensal(6000)
ok(m["reducao_2026"] == 179.75 and m["ir"] == 385.11 and m["liquido"] == 4973.39,
   f"R$ 6.000: redução de 978,62 − 0,133145 × 6.000 = 179,75 e IR de 385,11 ({m['ir']})")
ok(irpf.mensal(7350)["reducao_2026"] == 0 and irpf.mensal(5000.01)["reducao_2026"] >= 312.8, "a redução cai sem salto: 312,89 em 5.000 e zero em 7.350")
ok(irpf.mensal(10000)["ir"] == 1569.55, "R$ 10.000 sem redução: 1.569,55")
ok(irpf.mensal(3000)["ir"] == 0 and irpf.mensal(3000)["imposto_tabela"] == 0, "R$ 3.000 fica na faixa isenta")
d2 = irpf.mensal(6000, dependentes=2)
ok(d2["ir"] < 385.11 and not d2["usa_simplificado"], "dependentes entram nas deduções e baixam o imposto")
a = irpf.mensal(8000, tipo="autonomo", inss_pago=880, livro_caixa=1000)
ok(a["inss"] == 880 and a["deducao_usada"] == 1880 and any("0190" in n for n in a["notas"]), "autônomo: INSS informado, livro-caixa e DARF do carnê-leão")
ok(irpf.mensal(6000, previdencia=2000)["deducao_usada"] == round(641.50 + 720, 2), "PGBL deduz só até 12% da renda")
for ruim in (0, -1, "abc"):
    try: irpf.mensal(ruim); ok(False, f"recusa rendimento {ruim!r}")
    except ValueError: ok(True, f"recusa rendimento {ruim!r}")

print("== o ano inteiro com o salário do mês")
n = irpf.mensal(5000)["no_ano"]
ok((n["rendimentos"], n["ir"], n["ir_13"]) == (61666.67, 458.21, 0), f"R$ 5.000 por mês: zero no mês e no 13º, mas o terço de férias passa de R$ 60 mil no ano e a declaração dá 458,21 ({n['ir']})")
ok(n["ir_na_fonte"] > n["ir"] and n["saldo"] < 0, "nas férias desconta mais, e a diferença volta na restituição")
ok(irpf.mensal(5000, ferias="0")["no_ano"]["ir"] == 0 and irpf.mensal(4850, ferias="20")["no_ano"]["ir"] == 0, "sem férias, ou com férias que não passam de R$ 60 mil no ano: zero")
n = irpf.mensal(6000)["no_ano"]
ok(n["inss"] == round(641.50 * 11 + irpf.inss_clt(8000), 2) and n["inss_13"] == 641.50 and n["ir"] == irpf.anual(74000, inss=n["inss"])["devido"], "INSS do mês de férias é sobre o salário mais o terço; o imposto é o da declaração")
ok(irpf.mensal(20000)["no_ano"]["inss"] == round(988.07 * 12, 2), "acima do teto, as férias não aumentam o INSS")
n = irpf.mensal(8000, tipo="autonomo", inss_pago=880)["no_ano"]
ok(n["rendimentos"] == 96000 and n["ir_13"] == 0 == n["inss_13"] == n["terco"], "autônomo: 12 meses, sem 13º nem férias")
quebrou = None
for b in range(162100, 3000000, 7919):
    for fe in irpf.FERIAS:
        n = irpf.mensal(b / 100, ferias=fe)["no_ano"]
        if not (0 <= n["ir"] <= n["rendimentos"] * 0.275 and 0 <= n["ir_na_fonte"] and n["inss"] <= 988.07 * 12 + 0.01): quebrou = (b, fe, n)
ok(quebrou is None, f"milhares de salários: imposto e INSS do ano sempre dentro dos limites da lei ({quebrou})")
antes = irpf.vigente()["mes"]
irpf.usar({"mes": {**antes, "ano": 2027, "faixas": [(f * 1.05, a, d * 1.05) for f, a, d in antes["faixas"]]}})
ok(irpf.mensal(6000)["no_ano"]["previsao"], "tabela do mês já é de outro ano e a anual não: o ano inteiro vira previsão")
irpf.usar()

print("== holerite")
h = irpf.mensal(6000, inss_holerite=641.50, ir_holerite=385.11)
ok(h["conferencia"]["ok"] and h["inss"] == 641.50 and h["ir"] == 385.11, "holerite igual à lei: diz que bate")
h = irpf.mensal(6000, inss_holerite=700, ir_holerite=0)
ok(not h["conferencia"]["ok"] and h["ir"] == 0 and h["inss"] == 700 and "641,50" in h["conferencia"]["texto"], "holerite diferente: vale o dele, e a tela mostra a diferença e o que costuma ser")
ok(irpf.mensal(6000)["conferencia"] is None and irpf.mensal(6000, inss_holerite="")["conferencia"] is None, "sem holerite não confere nada")
for ruim in ({"ir_holerite": 7000}, {"inss_holerite": -1}, {"ferias": "45"}):
    try: irpf.mensal(6000, **ruim); ok(False, f"recusa {ruim}")
    except ValueError: ok(True, f"recusa {ruim}")

print("== declaração anual (ano de 2026)")
ok(irpf.anual(60000)["devido"] == 0, "R$ 60 mil no ano: a redução anual zera o imposto (bate com R$ 5.000 por mês)")
x = irpf.anual(80000)
ok(x["simplificada"]["reducao_2026"] == 783.73 and x["devido"] == 5911.61, f"R$ 80 mil: redução de 8.429,73 − 0,095575 × 80.000 = 783,73 ({x['devido']})")
ok(irpf.anual(200000)["simplificada"]["deducao"] == 17640, "desconto simplificado limitado a R$ 17.640")
x = irpf.anual(120000, ir_retido=20000, inss=11857, dependentes=1, saude=8000, educacao=9000)
ok(x["melhor"] == "completa" and x["completa"]["itens"]["Educação"] == 3561.50 and x["saldo"] < 0,
   "completa com saúde sem limite e educação limitada a R$ 3.561,50; retido maior que o devido vira restituição")
ok(irpf.anual(100000, ir_retido=0)["saldo"] > 0 and "a pagar" in irpf.anual(100000)["resumo"], "sem imposto retido sobra imposto a pagar")
ok(any("600 mil" in n for n in irpf.anual(700000)["notas"]), "renda acima de R$ 600 mil avisa do imposto mínimo")

print("== saúde e educação tiradas dos gastos")
g = irpf.dos_gastos([{"data": "2026-02-01", "descricao": "Unimed", "valor": -500, "categoria": "Saúde"},
                     {"data": "2026-02-02", "descricao": "Drogasil", "valor": -80, "categoria": "Saúde"},
                     {"data": "2026-02-03", "descricao": "Mensalidade faculdade", "valor": -900, "categoria": "Educação"},
                     {"data": "2026-02-04", "descricao": "Curso de inglês", "valor": -300, "categoria": "Educação"},
                     {"data": "2025-12-01", "descricao": "Dentista", "valor": -700, "categoria": "Saúde"}], 2026)
ok(g["saude"] == 500 and g["saude_nao_deduz"] == 80 and g["educacao"] == 900 and g["educacao_nao_deduz"] == 300,
   "separa o que deduz (plano, faculdade) do que não deduz (farmácia, curso livre) e só conta o ano")

print("== API")
S = c.post("/api/conta/cadastrar", json={"nome": "Imposto", "email": "irpf@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
ok(c.get("/api/irpf").status_code == 401, "precisa estar logado")
ok(c.post("/api/irpf/mensal", headers=H, json={"bruto": 6000}).json()["ir"] == 385.11, "calcula o mês")
ok(c.post("/api/irpf/anual", headers=H, json={"rendimentos": 80000}).json()["devido"] == 5911.61, "calcula a declaração")
v = c.get("/api/irpf", headers=H).json()
ok(v["mensal"]["bruto"] == 6000 and v["calc_mensal"]["ir"] == 385.11 and v["calc_anual"]["devido"] == 5911.61, "guarda o que a pessoa informou")
ok(c.post("/api/irpf/mensal", headers=H, json={"bruto": "NaN"}).status_code == 422
   and c.post("/api/irpf/mensal", headers=H, json={"bruto": 1000, "tipo": "x"}).status_code == 400, "recusa valores inválidos")

v = c.post("/api/irpf/mensal", headers=H, json={"bruto": 6000, "ferias": "20", "inss_holerite": 641.5, "ir_holerite": 0}).json()
v2 = c.get("/api/irpf", headers=H).json()
ok(v["ir"] == 0 and v2["mensal"]["ir_holerite"] == 0 and v2["calc_mensal"]["conferencia"] and set(v2["ferias"]) == {"30", "20", "0"}, "holerite com imposto zero fica guardado como zero, não como vazio")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
sys.exit(1 if falhas else 0)
