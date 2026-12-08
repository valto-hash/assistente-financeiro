"""Imposto de renda do salário e da declaração anual com as regras de 2026 (Lei 15.270/2025, INSS de 2026).
Os valores esperados foram conferidos à mão com as tabelas oficiais.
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
ok(irpf.inss_clt(1621) == 121.57 and irpf.inss_clt(5000) == 501.51, "R$ 1.621 paga 121,57 e R$ 5.000 paga 501,51")
ok(irpf.inss_clt(8475.55) == 988.09 and irpf.inss_clt(30000) == 988.09, "desconto máximo de R$ 988,09 a partir do teto")

print("== IR do mês com a redução de 2026")
m = irpf.mensal(5000)
ok(m["imposto_tabela"] == 312.89 and m["reducao_2026"] == 312.89 and m["ir"] == 0, "R$ 5.000: a tabela daria 312,89 e a redução zera")
ok(m["usa_simplificado"] and m["base"] == 4392.80, "R$ 5.000 usa o desconto simplificado de R$ 607,20 (maior que o INSS)")
m = irpf.mensal(6000)
ok(m["reducao_2026"] == 179.75 and m["ir"] == 385.10 and m["liquido"] == 4973.39,
   f"R$ 6.000: redução de 978,62 − 0,133145 × 6.000 = 179,75 e IR de 385,10 ({m['ir']})")
ok(irpf.mensal(7350)["reducao_2026"] == 0 and irpf.mensal(5000.01)["reducao_2026"] >= 312.8, "a redução cai sem salto: 312,89 em 5.000 e zero em 7.350")
ok(irpf.mensal(10000)["ir"] == 1569.55, "R$ 10.000 sem redução: 1.569,55")
ok(irpf.mensal(3000)["ir"] == 0 and irpf.mensal(3000)["imposto_tabela"] == 0, "R$ 3.000 fica na faixa isenta")
d2 = irpf.mensal(6000, dependentes=2)
ok(d2["ir"] < 385.10 and not d2["usa_simplificado"], "dependentes entram nas deduções e baixam o imposto")
a = irpf.mensal(8000, tipo="autonomo", inss_pago=880, livro_caixa=1000)
ok(a["inss"] == 880 and a["deducao_usada"] == 1880 and any("0190" in n for n in a["notas"]), "autônomo: INSS informado, livro-caixa e DARF do carnê-leão")
ok(irpf.mensal(6000, previdencia=2000)["deducao_usada"] == round(641.51 + 720, 2), "PGBL deduz só até 12% da renda")
for ruim in (0, -1, "abc"):
    try: irpf.mensal(ruim); ok(False, f"recusa rendimento {ruim!r}")
    except ValueError: ok(True, f"recusa rendimento {ruim!r}")

print("== declaração anual (ano de 2026)")
ok(irpf.anual(60000)["devido"] == 0, "R$ 60 mil no ano: a redução anual zera o imposto (bate com R$ 5.000 por mês)")
x = irpf.anual(80000)
ok(x["simplificada"]["reducao_2026"] == 783.73 and x["devido"] == 5911.51, f"R$ 80 mil: redução de 8.429,73 − 0,095575 × 80.000 = 783,73 ({x['devido']})")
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
ok(c.post("/api/irpf/mensal", headers=H, json={"bruto": 6000}).json()["ir"] == 385.10, "calcula o mês")
ok(c.post("/api/irpf/anual", headers=H, json={"rendimentos": 80000}).json()["devido"] == 5911.51, "calcula a declaração")
v = c.get("/api/irpf", headers=H).json()
ok(v["mensal"]["bruto"] == 6000 and v["calc_mensal"]["ir"] == 385.10 and v["calc_anual"]["devido"] == 5911.51, "guarda o que a pessoa informou")
ok(c.post("/api/irpf/mensal", headers=H, json={"bruto": "NaN"}).status_code == 422
   and c.post("/api/irpf/mensal", headers=H, json={"bruto": 1000, "tipo": "x"}).status_code == 400, "recusa valores inválidos")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
sys.exit(1 if falhas else 0)
