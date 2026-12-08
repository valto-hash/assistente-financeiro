"""Testa a versão para empresas: lançamentos (pagos e em aberto), contas a receber e a pagar, previsão do caixa, resultado
do mês (DRE), ponto de equilíbrio, limite do MEI, alíquota efetiva do Simples (com fator R), lançamento por frase e
exportação. Contas conferidas à mão.
Uso: python3 testes/test_empresa.py"""
import os, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_TOKEN"] = ""
import mocks, server, empresa as emp, planos  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

S = c.post("/api/conta/cadastrar", json={"nome": "Loja", "email": "loja@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
uid = S["usuario"]["id"]
hoje = date(2026, 11, 20)

print("== regras do Simples Nacional (LC 155/2016)")
s1 = emp.simples(150000, "III")
ok(s1["faixa"] == 1 and s1["aliquota_efetiva"] == 6.0, f"anexo III até R$ 180 mil: 6% ({s1['aliquota_efetiva']})")
s2 = emp.simples(300000, "III")
ok(abs(s2["aliquota_efetiva"] - (300000 * 0.112 - 9360) / 300000 * 100) < 0.01, f"anexo III faixa 2: (300.000 x 11,2% - 9.360) / 300.000 = {s2['aliquota_efetiva']}%")
s3 = emp.simples(500000, "I")
ok(abs(s3["aliquota_efetiva"] - (500000 * 0.095 - 13860) / 500000 * 100) < 0.01, f"comércio faixa 3: {s3['aliquota_efetiva']}%")
s5 = emp.simples(200000, "V", folha12=60000)
ok(s5["anexo"] == "III" and s5["fator_r"] == 30.0, "anexo V com folha de 30% da receita (fator R) paga pelo anexo III")
ok(emp.simples(200000, "V", folha12=40000)["anexo"] == "V", "folha de 20%: continua no anexo V")
ok(emp.simples(5e6, "I").get("acima_do_limite"), "acima de R$ 4,8 milhões: fora do Simples")

print("== cadastro e lançamentos")
ok(c.get("/api/empresa", headers=H).json()["ativa"] is False, "sem empresa: tela de cadastro")
ok(c.put("/api/empresa/perfil", headers=H, json={"nome": "", "regime": "mei"}).status_code == 400, "nome obrigatório")
ok(c.put("/api/empresa/perfil", headers=H, json={"nome": "X", "cnpj": "123"}).status_code == 400, "CNPJ com 14 números")
p = c.put("/api/empresa/perfil", headers=H, json={"nome": "Doces da Ana", "regime": "mei", "das_mei": 81.05, "cnpj": "12.345.678/0001-90"}).json()
ok(p["cnpj"] == "12345678000190" and p["regime"] == "mei", "cadastra a empresa")
ok(c.get("/api/conta/eu", headers=H).json()["empresa"] is True, "a conta sabe que tem empresa (vale em qualquer aparelho)")
emp.definir_saldo(uid, 5000, date(2026, 11, 1))
L = lambda **k: emp.adicionar(uid, k)[0]
L(tipo="entrada", descricao="Vendas da feira", valor=8000, vencimento="2026-11-05", pago_em="2026-11-05")
L(tipo="saida", descricao="Compra de insumos no atacado", valor=3000, vencimento="2026-11-06", pago_em="2026-11-06")
L(tipo="saida", descricao="Aluguel da cozinha", valor=1500, vencimento="2026-11-10", pago_em="2026-11-10")
L(tipo="saida", descricao="DAS MEI", valor=81.05, vencimento="2026-11-20", pago_em="2026-11-18", categoria="Impostos")
L(tipo="saida", descricao="Retirada da Ana", valor=2000, vencimento="2026-11-15", pago_em="2026-11-15", categoria="Retirada de lucros")
L(tipo="entrada", descricao="Encomenda Buffet Sol", valor=2500, vencimento="2026-11-25", contraparte="Buffet Sol")  # a receber
L(tipo="entrada", descricao="Festa da Carla (atrasado)", valor=600, vencimento="2026-11-12", contraparte="Carla")  # atrasado
L(tipo="saida", descricao="Fornecedor de embalagens", valor=900, vencimento="2026-11-28")  # a pagar
L(tipo="saida", descricao="Energia", valor=400, vencimento="2026-11-15")  # a pagar, atrasada
ok(emp.categoria_auto("Compra de insumos no atacado", "saida") == "Fornecedores e mercadorias" and emp.categoria_auto("Aluguel da cozinha", "saida") == "Aluguel",
   "categoria automática pelas palavras")
x = emp.ler(uid)
ok(emp.saldo_atual(x, hoje) == round(5000 + 8000 - 3000 - 1500 - 81.05 - 2000, 2), f"caixa de hoje só com o que foi pago: {emp.saldo_atual(x, hoje)}")
d = emp.dre(x, "2026-11")
ok(d["receita"] == 8000 and d["custos_variaveis"] == 3000 and d["despesas_fixas"] == 1500 and d["impostos"] == 81.05, "DRE: receita, custos, fixas e impostos")
ok(d["lucro"] == round(8000 - 3000 - 1500 - 81.05, 2) and d["retiradas"] == 2000, f"lucro não desconta a retirada dos sócios: {d['lucro']}")
ok(d["margem_contribuicao"] == round((8000 - 81.05 - 3000) / 8000 * 100, 1), f"margem de contribuição {d['margem_contribuicao']}%")
pv = emp.previsao(x, hoje)
dd = {p["data"]: p["saldo"] for p in pv["serie"]}
base = emp.saldo_atual(x, hoje)
ok(dd["2026-11-21"] == round(base - 400, 2), "conta atrasada (energia) entra amanhã")
ok(dd["2026-11-25"] == round(base - 400 + 2500, 2) and dd["2026-11-28"] == round(base - 400 + 2500 - 900, 2), "a receber e a pagar nas datas")
ok(pv["atrasado_receber"] == 600 and pv["n_atrasado_receber"] == 1, "recebimento atrasado fica fora da previsão e vira aviso")

emp.definir_saldo(uid, 1000)
L(tipo="entrada", descricao="Venda depois do saldo", valor=50, vencimento=date.today().isoformat(), pago_em=date.today().isoformat())
ok(emp.saldo_atual(emp.ler(uid), date.today()) == 1050, "lançado no mesmo dia, depois de informar o saldo, entra no caixa")
emp.definir_saldo(uid, 5000, date(2026, 11, 1))
print("== limite do MEI")
im = emp.impostos(x, hoje)
ok(im["faturamento_ano"] == 8000 and im["limite"] == 81000 and im["usado_pct"] == round(8000 / 81000 * 100, 1), f"usou {im['usado_pct']}% do limite")
x2 = {"perfil": {**x["perfil"], "abertura": "2026-07-01"}, "itens": x["itens"]}
ok(emp.impostos(x2, hoje)["limite"] == 81000 / 12 * 6, "aberta em julho: limite proporcional (6 meses)")
ok([emp.limite_mei(a) for a in (2025, 2026, 2027, 2028, 2030)] == [81000, 81000, 110000, 140000, 140000],
   "limite do MEI: R$ 81 mil até 2026, R$ 110 mil em 2027 e R$ 140 mil desde 2028 (LC 238/2026)")
ok(emp.impostos(x, date(2027, 3, 1))["limite"] == 110000, "em 2027 o app usa o limite novo")
ok(any("110.000" in a["texto"] for a in emp.impostos(x, date(2026, 12, 1))["avisos"]), "em dezembro de 2026 avisa o limite do ano seguinte")
x3 = {"perfil": x["perfil"], "itens": [{"tipo": "entrada", "categoria": "Vendas", "valor": 90000, "pago_em": "2026-10-01", "vencimento": "2026-10-01"}]}
av = emp.impostos(x3, hoje)["avisos"]
ok(any(a["tipo"] == "warn" and "ano que vem" in a["texto"] for a in av), "passou até 20%: sai do MEI no ano seguinte")
x4 = {"perfil": x["perfil"], "itens": [{"tipo": "entrada", "categoria": "Vendas", "valor": 100000, "pago_em": "2026-10-01", "vencimento": "2026-10-01"}]}
ok(any(a["tipo"] == "bad" and "janeiro" in a["texto"] for a in emp.impostos(x4, hoje)["avisos"]), "passou mais de 20%: retroage a janeiro")
x5 = {"perfil": {**x["perfil"], "regime": "simples", "anexo": "III", "rbt12_informado": 300000}, "itens": x["itens"]}
si = emp.impostos(x5, hoje)
ok(si["rbt12"] == 300000 and si["rbt12_fonte"] == "informado" and si["das_estimado_mes"] == round(8000 * si["aliquota_efetiva"] / 100, 2),
   f"Simples: DAS estimado do mês = receita x alíquota efetiva ({si['das_estimado_mes']}), vence {si['das_vencimento']}")

print("== rotas e tela")
pn = c.get("/api/empresa", headers=H).json()
ok(pn["ativa"] and pn["total_receber"] == 3100 and pn["total_pagar"] == 1300, f"a receber {pn['total_receber']}, a pagar {pn['total_pagar']}")
r = c.post("/api/empresa/lancamentos", headers=H, json={"tipo": "saida", "descricao": "Contador", "valor": 300, "vencimento": "2026-12-05", "repetir": 12}).json()
ok(len(r["criados"]) == 12 and r["criados"][11]["vencimento"] == "2027-11-05" and r["criados"][0]["categoria"] == "Contador", "despesa fixa repetida por 12 meses")
aberto = next(i for i in emp.ler(uid)["itens"] if i["descricao"] == "Fornecedor de embalagens")
r = c.put(f"/api/empresa/lancamentos/{aberto['id']}", headers=H, json={"marcar_pago": True}).json()
ok(r["pago_em"] == date.today().isoformat(), "marcar como pago")
r = c.put(f"/api/empresa/lancamentos/{aberto['id']}", headers=H, json={"marcar_pago": False}).json()
ok(r["pago_em"] is None, "desfazer pagamento")
ok(c.post("/api/empresa/lancamentos", headers=H, json={"tipo": "x", "descricao": "a", "valor": 1, "vencimento": "2026-11-01"}).status_code == 400, "tipo inválido recusado")
q = c.post("/api/empresa/rapido", headers=H, json={"texto": "vendi 350 no pix para a Maria", "confirmar": False}).json()["entendido"]
ok(q["tipo"] == "entrada" and q["valor"] == 350 and q["pago_em"] and not q["descricao"].lower().startswith("vendi"), f"frase de venda: {q}")
q = c.post("/api/empresa/rapido", headers=H, json={"texto": "pagar 1200 de aluguel dia 10/12"}).json()["entendido"]
ok(q["tipo"] == "saida" and q["pago_em"] is None and q["vencimento"].endswith("-12-10") and q["categoria"] == "Aluguel", f"frase de conta a pagar: {q['categoria']}")
e = c.get("/api/exportar/empresa", headers=H)
ok(e.status_code == 200 and "cliente_ou_fornecedor" in e.text, "planilha da empresa")
ok(c.delete(f"/api/empresa/lancamentos/{aberto['id']}", headers=H).status_code == 200, "apaga lançamento")
S2 = c.post("/api/conta/cadastrar", json={"nome": "Sem", "email": "sem@ex.com", "senha": "senhateste1"}).json()
H2 = {"Authorization": "Bearer " + S2["token"]}
planos.premium, orig = (lambda uid: False), planos.premium
ok(c.put("/api/empresa/perfil", headers=H2, json={"nome": "Y"}).status_code == 402, "sem Premium: não cria empresa (402)")
planos.premium = orig
ok(c.request("DELETE", "/api/conta", headers=H, json={"senha": "senhateste1"}).status_code == 200 and not emp.tem_empresa(uid), "excluir a conta apaga a empresa")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
