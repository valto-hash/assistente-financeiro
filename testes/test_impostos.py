"""Todos os impostos da pessoa (impostos.py): as contas de cada um, o painel do ano sem contar nada em dobro e os vencimentos.
Os valores esperados vêm dos exemplos publicados pelas fontes citadas no módulo ou foram conferidos à mão.
Uso: python3 testes/test_impostos.py"""
import json, os, random, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_TOKEN"] = ""
import mocks, server, impostos, irpf, casa, copiloto  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)
def recusa(fn, msg):
    try: fn(); ok(False, msg)
    except ValueError: ok(True, msg)
HOJE = date(2026, 12, 23)

print("== compras em site do exterior (dólar a R$ 5, ICMS de 17%)")
imp = lambda usd, conforme, uf="SP", hoje=HOJE: impostos.importacao(usd, uf, conforme, 5.0, hoje)
ok(imp(20, True)["valor"] == 20.48, "US$ 20 no Remessa Conforme: só ICMS, R$ 20,48")
ok(imp(66, True)["valor"] == 125.42, "US$ 66 no Remessa Conforme: 60% menos US$ 30, mais ICMS = R$ 125,42")
ok(imp(20, False)["valor"] == 92.77 and imp(66, False)["valor"] == 306.14, "fora do programa: 60% desde o primeiro dólar (92,77 e 306,14)")
ok(imp(50, True)["linhas"][1][1] == 0 and imp(50.01, True)["linhas"][1][1] > 0, "o limite de US$ 50 vale até o centavo")
ok(imp(20, True, "MG")["valor"] == 25.0, "estado com ICMS de 20%")
r27 = imp(20, True, hoje=date(2027, 1, 2))
ok(r27["valor"] == round(20.48 + 10.5, 2) and any("CBS" in l[0] for l in r27["linhas"]), "em 2027 entra a CBS, também até US$ 50")
ok("2027" in imp(20, True)["notas"][0] and "30,98" in imp(20, True)["notas"][0], "em 2026 a tela já avisa quanto ficará em 2027")
recusa(lambda: imp(3001, True), "acima de US$ 3 mil é outra regra")

print("== venda de imóvel, carro e outros bens")
gc = impostos.ganho_capital
m1, m2, f = impostos._fatores_imovel(date(2010, 1, 15), date(2026, 6, 10))
ok((m1, m2) == (0, 198), f"jan/2010 a jun/2026 = 198 meses, como no programa da Receita ({m2})")
ok(impostos._fatores_imovel(date(1990, 1, 1), date(2026, 6, 1))[0] == 119, "antes de 1996 conta de jan/1996 a nov/2005: 119 meses")
v = gc("imovel", 200000, 0, "2010-01-15", 600000, 0, "2026-06-10")
ok(v["valor"] == round(400000 * f * 0.15, 2) and v["vencimento"] == "2026-07-31", f"lucro de 400 mil com redução pelo tempo: {v['valor']}, DARF até 31/07/2026")
ok(gc("imovel", 200000, 0, "2010-01-15", 440000, 0, "2026-06-10", unico=True)["valor"] == 0, "único imóvel até R$ 440 mil: isento")
ok(gc("imovel", 200000, 0, "2010-01-15", 440000.01, 0, "2026-06-10", unico=True)["valor"] > 0, "um centavo acima já paga")
ok(gc("imovel", 200000, 0, "2010-01-15", 600000, 0, "2026-06-10", reinveste=600000)["valor"] == 0, "usou tudo em outro imóvel residencial: isento")
ok(gc("imovel", 200000, 0, "2010-01-15", 600000, 0, "2026-06-10", reinveste=300000)["valor"] == round(v["valor"] / 2, 2), "usou metade: paga metade")
ok(gc("imovel", 300000, 0, "2010-01-15", 250000, 0, "2026-06-10")["valor"] == 0, "vendeu com prejuízo: sem imposto")
ok(gc("imovel", 100000, 0, "1969-05-01", 900000, 0, "2026-06-10")["valor"] == 0 and impostos._reducao_1988(1988) == 0.05 and impostos._reducao_1988(1989) == 0,
   "imóvel comprado até 1969 não paga; 1988 tem 5% de redução; 1989 nenhuma")
ok(gc("veiculo", 20000, venda=35000)["valor"] == 0 and gc("veiculo", 20000, venda=35001, data_venda="2026-06-10")["valor"] == 2250.15, "carro até R$ 35 mil isento; acima, 15% do lucro")
ok(gc("imovel", 5000, 0, "2010-01-15", 35000, 0, "2026-06-10")["valor"] == 0, "terreno barato também: a isenção de R$ 35 mil vale para qualquer bem")
ok(impostos._ir_ganho(6e6) == 925000 and impostos._ir_ganho(40e6) == 7875000, "faixas de 15% a 22,5%, cada uma sobre a sua parte")
ok(gc("imovel", 100000, 20000, "2025-01-10", 200000, 10000, "2026-01-10")["linhas"][2][1] == 70000, "reforma entra no custo e a corretagem sai da venda")
recusa(lambda: gc("imovel", 1, venda=2), "imóvel sem data de compra")
recusa(lambda: gc("imovel", 1, 0, "2026-05-01", 2, 0, "2026-01-01"), "compra depois da venda")

print("== IOF, ITBI, herança e INSS por conta própria")
ok(impostos.iof_exterior("cartao", 1000)["valor"] == 35 and impostos.iof_exterior("investir", 1000)["valor"] == 11, "cartão lá fora 3,5%; investir lá fora 1,1%")
e = impostos.iof_emprestimo(10000, 12)
diario = round(sum(10000 / 12 * 30 * k * 0.000082 for k in range(1, 13)), 2)
ok(e["linhas"][1][1] == diario and e["linhas"][2][1] == 38 and e["valor"] == round(diario + 38, 2), f"empréstimo em 12 vezes sem juros: {e['valor']}")
ok(impostos.iof_emprestimo(10000, 600, 2)["valor"] <= 10000 * (0.000082 * 365 + 0.0038) + 0.01, "o IOF diário para de contar em 365 dias (no máximo R$ 337,30 em R$ 10 mil)")
ok(impostos.iof_emprestimo(10000, 12, 3)["valor"] > e["valor"], "com juros a dívida cai mais devagar e o IOF sobe")
ok(impostos.itbi(500000)["valor"] == 15000 and impostos.itbi(500000)["selo"] == "estimado" and impostos.itbi(500000, 2)["valor"] == 10000, "ITBI de 3% é estimativa; com a alíquota da cidade é exato")
ok(impostos.itcmd("SP", "heranca", 100000)["valor"] == 4000 and impostos.itcmd("SP", "doacao", 96050)["valor"] == 0 and impostos.itcmd("SP", "doacao", 96051)["valor"] > 0,
   "São Paulo: 4%, e doação de até R$ 96.050 no ano isenta")
rj = impostos.itcmd("RJ", "heranca", 500000)
ok(rj["selo"] == "estimado" and (rj["minimo"], rj["maximo"]) == (20000, 40000), "estado com alíquota progressiva sai como faixa, não como valor exato")
ok(impostos.itcmd("RJ", "heranca", 500000, 5)["valor"] == 25000, "com a alíquota informada a conta é exata")
recusa(lambda: impostos.itcmd("RJ", "heranca", 1000, 9), "acima do teto nacional de 8%")
ok([impostos.inss_proprio(p, 3000)["valor"] for p in ("completo", "simplificado", "baixa_renda", "empresa")] == [600.0, 178.31, 81.05, 330.0], "INSS de 2026 nos quatro planos")
ok(impostos.inss_proprio("completo", 50000)["valor"] == 1695.11 and impostos.inss_proprio("completo", 0)["valor"] == 324.20, "mínimo R$ 324,20 e máximo R$ 1.695,11")
for uf in impostos.UFS:
    for t, tab in (("carro", impostos.IPVA_CARRO), ("moto", impostos.IPVA_MOTO)):
        a, mn, mx = tab[uf]
        if not (0 < mn <= a <= mx <= 4): ok(False, f"IPVA {t} {uf} fora do esperado")
    for mn, mx in impostos.ITCMD[uf]:
        if not 0 <= mn <= mx <= 8: ok(False, f"ITCMD {uf} fora do esperado")
ok(len(impostos.UFS) == len(impostos.IPVA_CARRO) == len(impostos.IPVA_MOTO) == len(impostos.ITCMD) == 27, "tabelas completas nos 27 estados")

print("== IPVA")
car = lambda **k: impostos.ipva({"tipo": "carro", "uf": "SP", "valor": 80000, **k}, 2027)
ok(car()["valor"] == 3200 and car()["selo"] == "estimado", "carro de R$ 80 mil em São Paulo: perto de R$ 3.200; sem o boleto é previsão")
ok(car(ano=2007)["valor"] == 0 and car(ano=2008)["valor"] == 3200, "20 anos ou mais não paga; 19 paga")
moto_velha = impostos.ipva({"tipo": "moto", "uf": "MG", "valor": 10000, "ano": 1999}, 2027)
ok(moto_velha["valor"] == 200 and "não cita motos" in moto_velha["nota"], "moto antiga: a isenção nacional não cita motos, a conta continua e a tela avisa")
ok(impostos.ipva({"tipo": "moto", "uf": "SP", "valor": 10000, "cc": 180}, 2027)["valor"] == 0 and impostos.ipva({"tipo": "moto", "uf": "SP", "valor": 10000, "cc": 181}, 2027)["valor"] == 200, "moto de até 180 cc isenta em São Paulo")
ok(car(uf="PI", valor=150000)["valor"] == 3750 and car(uf="PI", valor=150001)["aliquota"] == 3, "Piauí: 2,5% até R$ 150 mil e 3% acima")
ok(car(uf="RS", energia="eletrico")["valor"] == 0 and car(uf="PA", energia="eletrico", valor=160000)["valor"] == 4000, "elétrico: isento no RS; no PA só até R$ 150 mil")
go = car(uf="GO")
ok(go["selo"] == "estimado" and go["minimo"] == 2400 and go["maximo"] == 3000 and "confira" in go["nota"], "onde as fontes divergem, mostra a faixa e pede para conferir")
ok(car(uf="GO", aliquota=3)["valor"] == 2400 and car(uf="GO", aliquota=3)["minimo"] is None and car(pago=1234.56, ano_valor=2027)["valor"] == 1234.56
   and car(pago=1234.56, ano_valor=2027)["selo"] == "informado", "a alíquota ou o boleto da pessoa vencem a tabela; exato, só o boleto")
ok(car(pago=1234.56, ano_valor=2026)["selo"] == "estimado" and "2026" in car(pago=1234.56, ano_valor=2026)["como"] and "de que ano" in car(pago=1234.56)["como"]
   and car(pago=1234.56, vencimento="2027-01-15")["selo"] == "informado", "boleto de outro ano vira previsão; sem o ano, vale o do vencimento")
ok(car(ano=2000)["selo"] == "calculado" and car(ano=2000, pago=900, ano_valor=2026)["valor"] == 0, "isenção é valor exato: zero")
ok(impostos.iptu({"pago": 900, "ano_valor": 2027}, 2027)["selo"] == "informado" and impostos.iptu({"pago": 900, "ano_valor": 2026}, 2027)["selo"] == "estimado"
   and impostos.iptu({"valor": 100000, "aliquota": 1}, 2027) == {**impostos.iptu({"valor": 100000, "aliquota": 1}, 2027), "valor": 1000, "selo": "estimado"}, "IPTU: exato só com o carnê do ano")
ok(impostos.exercicio(date(2026, 10, 31)) == 2026 and impostos.exercicio(HOJE) == 2027, "a partir de novembro mostra o imposto do ano que vem")

print("== imposto embutido e nada contado em dobro")
g = lambda d, desc, v, cat: {"data": d, "descricao": desc, "valor": -v, "categoria": cat}
itens = [g("2026-12-01", "Enel", 148.7, "Contas da casa"), g("2026-12-02", "Mercado", 1189, "Mercado"), g("2026-12-03", "IPVA parcela 1", 900, "Transporte"),
         g("2026-12-04", "IPTU", 200, "Moradia"), g("2026-12-05", "Fatura Nubank", 3000, "Fatura do cartão"), g("2026-12-06", "Pix para João", 500, "Transferências"),
         g("2027-01-10", "Parcela futura", 700, "Compras"), {"data": "2026-12-05", "descricao": "Salário", "valor": 5000, "categoria": "Salário"}]
emb = impostos.embutidos(itens, HOJE)
nomes = {x["nome"]: x for x in emb["grupos"]}
ok(set(nomes) == {"Energia e gás", "Mercado"}, f"IPVA, IPTU, fatura, transferência, receita e parcela futura ficam de fora ({sorted(nomes)})")
ok(abs(nomes["Energia e gás"]["imposto_ano"] - 48.7 * 12) < 0.05 and abs(nomes["Mercado"]["imposto_ano"] - 189 * 12) < 0.05,
   "alíquota por fora vira parte do preço: de R$ 148,70 de luz, R$ 48,70 é imposto")
vazio = {"veiculos": [], "imoveis": [], "outros": []}
p0 = impostos.painel(vazio, itens, HOJE)
bens0 = {x["nome"]: x["valor"] for x in p0["linhas"] if x["grupo"] == "bens"}
ok(bens0 == {"IPVA": 900, "IPTU": 200}, "sem cadastro, valem o IPVA e o IPTU lançados nos gastos")
cad = {"veiculos": [{"id": "a" * 12, "nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 80000, "vencimento": "2027-01-15", "parcelas": 5}],
       "imoveis": [{"id": "b" * 12, "nome": "Casa", "pago": 1200, "ano_valor": 2026, "vencimento": None, "parcelas": 1}], "outros": []}
p1 = impostos.painel(cad, itens, HOJE, irpf.mensal(6000), None, 0)
bens1 = {x["nome"]: x["valor"] for x in p1["linhas"] if x["grupo"] == "bens"}
ok(bens1 == {"IPVA: Gol": 3200, "IPTU: Casa": 1200}, "com cadastro, o lançado nos gastos não soma de novo")
ren = {x["nome"]: x["valor"] for x in p1["linhas"] if x["grupo"] == "renda"}
ok(ren == {"Imposto de renda": 4018.16, "Imposto de renda do 13º": 385.11, "INSS": round(641.50 * 12 + irpf.inss_clt(8000), 2)}, f"salário: a declaração do ano, o 13º à parte e o INSS ({ren})")
certas = [x for x in p1["linhas"] if x["selo"] in impostos.EXATOS]
ok(p1["total_ano"] == round(sum(x["valor"] for x in certas), 2) == round(sum(x["total"] for x in p1["grupos"]), 2) and p1["total_ano"] == round(4018.16 + 385.11 + ren["INSS"] + 1200, 2),
   "total = só as linhas exatas = soma dos grupos: o IPVA sem boleto e o embutido ficam fora")
ok(p1["previsto_ano"] == round(sum(x["valor"] for x in p1["linhas"] if x["selo"] == "estimado"), 2) and {x["nome"].split(" (")[0].split(":")[0] for x in p1["linhas"] if x["selo"] == "estimado"} == {"IPVA", "Imposto dentro dos preços"}
   and all(x["exato"]["texto"] for x in p1["linhas"] if x["selo"] == "estimado"), "as previsões somam à parte, e cada uma diz o que falta para ficar exata")
ok(p1["por_100"] is None and not p1["falta"], "com um IPVA ainda em previsão, não diz quanto de cada R$ 100 vai embora: sairia baixo demais")
cad_ok = {**cad, "veiculos": [{**cad["veiculos"][0], "pago": 3111.11, "ano_valor": 2027}]}
p1b = impostos.painel(cad_ok, itens, HOJE, irpf.mensal(6000), None, 0)
ok(p1b["total_ano"] == round(p1["total_ano"] + 3111.11, 2) and p1b["por_100"] == irpf.cent(p1b["total_ano"] / (74000 + 6000) * 100), f"com o boleto, o IPVA entra na soma e aparece a parte da renda ({p1b['por_100']})")
virada = impostos.painel(cad_ok, [], date(2027, 1, 2), irpf.mensal(6000), None, 0)
ok({x["nome"]: x["selo"] for x in virada["linhas"] if x["grupo"] == "bens"} == {"IPVA: Gol": "informado", "IPTU: Casa": "estimado"}, "virou o ano: o carnê de 2026 vira previsão até chegar o de 2027")
ok(p0["por_100"] is None and any(f["id"] == "salario" for f in p0["falta"]), "sem salário não mostra a parte da renda: pede o que falta")
ok(impostos.painel(cad, itens, HOJE, irpf.mensal(6000), None, 0, casa=True)["por_100"] is None and impostos.painel(cad_ok, itens, HOJE, irpf.mensal(6000), None, 0, casa=True)["por_100"] is None, "gastos da casa com a renda de uma pessoa só: não divide")
an = irpf.anual(80000)
p2 = impostos.painel(cad, [], HOJE, irpf.mensal(6000), an, 0)
ir2 = lambda p: {x["nome"]: x["valor"] for x in p["linhas"] if x["nome"].startswith("Imposto de renda")}
ok(ir2(p2) == {"Imposto de renda": an["devido"], "Imposto de renda do 13º": 385.11}, "com a declaração anual, vale ela mais o 13º (nunca as duas somadas)")
ok(ir2(impostos.painel(cad, [], HOJE, irpf.mensal(6000), irpf.anual(80000, ir_13=400.12), 0))["Imposto de renda do 13º"] == 400.12, "o imposto do 13º do informe de rendimentos vence a conta")
x = next(x for x in impostos.painel(cad, [], HOJE, irpf.mensal(6000), an, inss_ano=9000)["linhas"] if x["nome"] == "INSS")
ok(x["valor"] == 9641.50 and x["selo"] == "informado", "o INSS do informe vence a conta, mais o do 13º")
so_ano = {x["nome"]: x["valor"] for x in impostos.painel(cad, [], HOJE, None, an, inss_ano=9000)["linhas"] if x["grupo"] == "renda"}
ok(so_ano == {"Imposto de renda": an["devido"], "INSS": 9000}, "só com a declaração anual, o INSS informado nela entra na soma")
p3 = impostos.painel(vazio, [], HOJE, meses_ir=[{"mes": "2026-11", "imposto": 100.0}, {"mes": "2025-12", "imposto": 999.0}], rf_mes=100)
inv = {x["nome"]: x["valor"] for x in p3["linhas"]}
ok(p3["total_ano"] == 100 and p3["previsto_ano"] == 180, "renda fixa é previsão: fica fora do total")
ok(inv == {"Venda de ações, FIIs e ETFs": 100, "Renda fixa": 180}, "ações: só os últimos 12 meses; renda fixa: 15% do que rende")
ok(impostos.painel(vazio, [], HOJE, empresa={"regime": "mei", "das_mensal": 80.0})["empresa"]["valor"] == 960 and
   impostos.painel(vazio, [], HOJE, empresa={"regime": "mei", "das_mensal": 80.0})["total_ano"] == 0, "o DAS da empresa aparece à parte, fora da soma da pessoa")

print("== vencimentos")
cal = impostos.calendario(cad, HOJE, irpf.mensal(8000, tipo="autonomo", inss_pago=880), [{"mes": "2026-11", "darf": 150.0, "vencimento": "2026-12-31", "codigo": "6015"}],
                          {"regime": "mei", "das_mensal": 80.0}, [{"nome": "IPVA: Gol (2/5)", "vencimento": "2027-02-15"}])
ipvas = [x for x in cal["itens"] if x["nome"].startswith("IPVA")]
ok([x["data"] for x in ipvas] == ["2027-01-15", "2027-02-15", "2027-03-15", "2027-04-15", "2027-05-15"] and sum(x["valor"] for x in ipvas) == 3200, "IPVA em 5 parcelas mensais que somam o imposto")
cal3 = impostos.calendario({**vazio, "veiculos": [{**cad_ok["veiculos"][0], "pago": 1000.03, "parcelas": 3}]}, HOJE, contas_itens=[{"nome": "IPVA: Gol (1/3)", "vencimento": "2027-01-15", "valor": 900.0}])["itens"]
ok([x["valor"] for x in cal3] == [333.34, 333.34, 333.35] and not any(x["previsto"] for x in cal3) and all(x["previsto"] for x in ipvas), "parcelas somam o boleto até o centavo; sem boleto, a parcela é previsão")
ok("900,00" in cal3[0]["nota"] and not cal3[1]["nota"], "valor velho nas contas do mês: avisa para corrigir")
ok([x["na_lista"] for x in ipvas] == [False, True, False, False, False], "marca a parcela que já está nas contas do mês")
ok(cal["sem_data"] == ["IPTU: Casa"], "sem vencimento informado, pede a data em vez de inventar")
nomes = {x["nome"].split(" (")[0]: x for x in cal["itens"]}
ok(nomes["DARF das vendas de 11/2026"]["valor"] == 150 and nomes["Carnê-leão deste mês"]["data"] == "2027-01-29" and nomes["INSS deste mês"]["data"] == "2027-01-15"
   and nomes["DAS da empresa"]["data"] == "2027-01-20" and not nomes["DAS da empresa"]["conta"], "DARF, carnê-leão, INSS e DAS nas datas certas")
ok(cal["itens"] == sorted(cal["itens"], key=lambda x: (x["data"], x["nome"])), "em ordem de data")
velho = impostos._datas("2025-01-31", 3, HOJE)
ok([d.isoformat() for _, d in velho[0]] == ["2027-01-31", "2027-02-28", "2027-03-31"] and velho[1], "data de um ano que passou vira a do próximo, marcada para conferir; fevereiro não quebra")
ok([k for k, _ in impostos._datas("2026-11-15", 3, HOJE)[0]] == [3], "das parcelas em andamento, só as que faltam")

print("== entradas estranhas nunca derrubam")
rnd = random.Random(7)
lixo = [None, "", "abc", -1, 0, 1, 1e18, float("inf"), float("nan"), "1e999", [], {}, True, "2026-13-45", "9999-12-31", "SP", "imovel", "doacao", 5000, "2020-02-29"]
campos = ["bem", "compra", "custos", "data_compra", "venda", "corretagem", "data_venda", "unico", "reinveste", "valor_usd", "uf", "conforme", "dolar", "como", "valor",
          "meses", "juros_mes", "aliquota", "tipo", "plano", "hoje", "inexistente"]
quebrou = None
for _ in range(20000):
    t, dados = rnd.choice(list(impostos.CALCULOS)), {k: rnd.choice(lixo) for k in rnd.sample(campos, rnd.randint(0, 9))}
    try:
        r = impostos.calcular(t, dados)
        if not (0 <= r["valor"] < 1e12) or json.dumps(r, allow_nan=False) is None: quebrou = (t, dados, r)
    except ValueError: pass
    except Exception as e: quebrou = (t, dados, repr(e))
    if quebrou: break
ok(quebrou is None, f"20 mil contas com valores malucos: ou resultado válido, ou mensagem de erro ({quebrou})")
for _ in range(5000):
    l, it = rnd.choice(list(impostos.LIMPAR)), {k: rnd.choice(lixo) for k in rnd.sample(["nome", "tipo", "uf", "valor", "ano", "energia", "cc", "pago", "aliquota", "vencimento", "parcelas", "id", "ano_valor"], rnd.randint(0, 10))}
    try:
        x = impostos.LIMPAR[l](it)
        cad_ = {**vazio, l: [x]}
        pp = impostos.painel(cad_, [], HOJE)
        json.dumps([pp, impostos.calendario(cad_, HOJE)], allow_nan=False)
        if abs(pp["total_ano"] - sum(y["valor"] for y in pp["linhas"] if y["selo"] != "estimado")) > 0.01: quebrou = (l, it, pp); break
    except ValueError: pass
    except Exception as e: quebrou = (l, it, repr(e)); break
ok(quebrou is None, f"5 mil cadastros com valores malucos ({quebrou})")
quebrou = None
for _ in range(300):  # o imposto nunca passa do lucro, e vender por mais nunca paga menos
    cp, vd, dt = rnd.uniform(1e4, 2e6), rnd.uniform(1e4, 8e6), f"{rnd.randint(1960, 2025)}-0{rnd.randint(1, 9)}-15"
    a, b = gc("imovel", cp, 0, dt, vd, 0, "2026-06-10")["valor"], gc("imovel", cp, 0, dt, vd * 1.1, 0, "2026-06-10")["valor"]
    if a > max(vd - cp, 0) * 0.225 + 0.01 or b < a: quebrou = (cp, vd, dt, a, b); break
ok(quebrou is None, f"300 vendas de imóvel: imposto até 22,5% do lucro e nunca cai quando o preço sobe ({quebrou})")

print("== API")
def conta(nome):
    r = c.post("/api/conta/cadastrar", json={"nome": nome, "email": f"{nome.lower()}@ex.com", "senha": "segredo123"}).json()
    return {"Authorization": f"Bearer {r['token']}"}
H, H2 = conta("Ana"), conta("Beto")
ok(c.get("/api/impostos").status_code == 401 and c.post("/api/impostos/calcular", json={"tipo": "itbi", "dados": {"valor": 1}}).status_code == 401, "sem entrar na conta, nada")
r = c.get("/api/impostos", headers=H).json()
ok(r["painel"]["total_ano"] == 0 and {f["id"] for f in r["painel"]["falta"]} == {"salario", "bens", "gastos"} and len(r["opcoes"]["ufs"]) == 27, "conta nova: pede salário, bens e gastos")
hoje = date.today()
venc = (hoje + timedelta(days=20)).isoformat()
r = c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 50000, "ano": hoje.year - 5, "vencimento": venc, "parcelas": 3}}).json()
vid = r["cadastro"]["veiculos"][0]["id"]
ok(r["painel"]["total_ano"] == 0 and r["painel"]["previsto_ano"] == 2000 and len(r["calendario"]["itens"]) == 3, "carro sem boleto entra como previsão, fora do total, e no calendário")
r = c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"id": vid, "nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 40000}}).json()
ok(len(r["cadastro"]["veiculos"]) == 1 and r["painel"]["previsto_ano"] == 1600, "alterar não cria outro")
r = c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"id": vid, "nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 40000, "pago": 1555.55, "ano_valor": hoje.year}}).json()["painel"]
ok(r["total_ano"] == 1555.55 and r["previsto_ano"] == 0, "com o valor do boleto, entra no total até o centavo")
ok(c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"uf": "XX", "valor": 1}}).status_code == 400
   and c.post("/api/impostos/item", headers=H, json={"lista": "naves", "item": {}}).status_code == 400
   and c.post("/api/impostos/item", headers=H, json={"lista": "imoveis", "item": {"valor": 100000}}).status_code == 400, "cadastro inválido recusado com explicação")
ok(c.delete(f"/api/impostos/item/veiculos/{vid}", headers=H2).status_code == 404 and c.get("/api/impostos", headers=H2).json()["cadastro"]["veiculos"] == [], "cada pessoa só vê e apaga o que é dela")
c.post("/api/irpf/mensal", headers=H, json={"bruto": 6000})
c.post("/api/gastos", headers=H, json=[{"data": hoje.isoformat(), "descricao": "Mercado", "valor": -400, "categoria": "Mercado"}])
r = c.get("/api/impostos", headers=H).json()["painel"]
ok({x["grupo"] for x in r["linhas"]} == {"renda", "bens", "consumo"} and {g["id"] for g in r["grupos"]} == {"renda", "bens"} and r["por_100"] and not r["falta"], f"salário, carro e gastos juntos ({r['por_100']} de cada R$ 100)")
ok(c.post("/api/impostos/calcular", headers=H, json={"tipo": "importacao", "dados": {"valor_usd": 30, "uf": "SP"}}).json()["valor"] > 0, "compra no exterior usa o dólar do dia")
velho_usd, server.usd_brl = server.usd_brl, lambda: 1 / 0
ok(c.post("/api/impostos/calcular", headers=H, json={"tipo": "importacao", "dados": {"valor_usd": 30, "uf": "SP"}}).status_code == 400, "sem cotação do dólar, pede para informar")
server.usd_brl = velho_usd
ok(c.post("/api/impostos/calcular", headers=H, json={"tipo": "nada", "dados": {}}).status_code == 400, "conta desconhecida recusada")
csv = c.get("/api/exportar/impostos", headers=H)
ok(csv.status_code == 200 and "IPVA: Gol" in csv.text and "Total do ano (só valores exatos)" in csv.text and csv.text.index("Total do ano") < csv.text.index("Previsões (fora do total)"), "planilha dos impostos: previsões depois do total")

print("== perguntas e casa compartilhada")
perg = lambda q, h=H: c.post("/api/perguntar", headers=h, json={"pergunta": q}).json()
r = perg("quanto pago de imposto por ano?")
tot = c.get("/api/impostos", headers=H).json()["painel"]["total_ano"]
ok(r["assunto"] == "imposto" and copiloto._brl(tot) in r["resposta"] and "Fora dessa soma" in r["resposta"], f"resposta com o total do painel: {r['resposta'][:110]}")
c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"id": vid, "nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 40000, "vencimento": venc}})
r = perg("quando vence o ipva?")
ok("1.600,00 (previsão)" in r["resposta"] and date.fromisoformat(venc).strftime("%d/%m/%Y") in r["resposta"], f"vencimento do IPVA: {r['resposta']}")
ok("parte Impostos" in perg("tenho imposto para pagar?", H2)["resposta"] and "carro" in perg("e o ipva?", H2)["resposta"], "sem nada cadastrado, diz onde informar")
cod = c.post("/api/casa/convite", headers=H).json().get("codigo")
c.post("/api/casa/entrar", headers=H2, json={"codigo": cod})
rb = c.get("/api/impostos", headers=H2).json()
ok(rb["cadastro"]["veiculos"] == [] and any(x["grupo"] == "consumo" for x in rb["painel"]["linhas"]) and rb["painel"]["casa"] and rb["painel"]["por_100"] is None,
   "na casa compartilhada: os gastos são da casa, o carro e o salário continuam só de quem cadastrou")
ok("impostos" in server.usuarios.COLECOES_DO_USUARIO and "impostos" not in casa.COMPARTILHADO, "o cadastro some junto com a conta e não vai para a casa")
ok(c.delete(f"/api/impostos/item/veiculos/{vid}", headers=H).json()["cadastro"]["veiculos"] == [], "apagar")
ok(all(m["fonte"].startswith("https://") and m["texto"] for m in impostos.MUDANCAS_2027), "cada mudança de 2027 tem fonte")

c.post("/api/irpf/anual", headers=H2, json={"rendimentos": 90000, "inss": 8000})
ok(any(x["nome"] == "INSS" and x["valor"] == 8000 for x in c.get("/api/impostos", headers=H2).json()["painel"]["linhas"]), "o mesmo pela API")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
