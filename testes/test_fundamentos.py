"""Fontes de balanço dos fundamentos: a série de demonstrativos do Yahoo (ações) e o informe mensal da CVM (FIIs).

No Render, o resumo do Yahoo (.info) responde 401 e o ranking ficava sem P/L, P/VP e ROE. Estes testes conferem a fonte
nova e as conferências que impedem um número errado: moeda do balanço (Petrobras e Vale publicam em dólar), lucro de
todos os sócios (o "lucro dos ordinaristas" do Yahoo desconta as PN), quantidade de ações confirmada por uma segunda conta
(P/VP do próprio Yahoo ou, nas units, os proventos), balanço velho, queda para o .info e o informe da CVM.
Uso: python3 testes/test_fundamentos.py
"""
import io, os, sys, tempfile, time, zipfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(); os.environ["APP_TOKEN"] = ""
import pandas as pd
import mocks, server, fundamentos as F  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

HOJE = pd.Timestamp.today().normalize()
dt = lambda dias: (HOJE - pd.Timedelta(days=dias)).strftime("%Y-%m-%d")
idx = pd.bdate_range(HOJE - pd.Timedelta(days=500), HOJE)
precos = pd.Series(40.0, index=idx)  # preço parado em R$ 40 (a conferência leva o P/VP do Yahoo ao preço de hoje)
sem_div = pd.Series(dtype=float)

def bal(moeda="BRL", lucro=10e9, pl=40e9, acoes=1e9, data=70, extra=None):
    b = {"trailingNetIncome": [(dt(data), lucro, moeda)], "quarterlyStockholdersEquity": [(dt(data), pl, moeda)],
         "quarterlyOrdinarySharesNumber": [(dt(data), acoes, "BRL")], "trailingOperatingRevenue": [(dt(data), 50e9, moeda)]}
    b.update(extra or {})
    return b

print("== ações: balanço pela série de demonstrativos")
r = F._ind_balanco("XPTO3", bal(), 40.0, "Indústria", precos, sem_div)
ok(r["pl"] == 4.0 and r["pvp"] == 1.0 and abs(r["roe"] - 25) < 1e-9 and abs(r["valor_mercado"] - 40) < 1e-9,
   f"P/L, P/VP, ROE e valor de mercado pelas contas do app ({r.get('pl')}, {r.get('pvp')}, {r.get('roe')})")
r = F._ind_balanco("XPTO3", bal("USD", lucro=2e9, pl=8e9), 40.0, None, precos, sem_div, fx=5.0)
ok(r and r["pl"] == 4.0 and r["pvp"] == 1.0, "balanço em dólar convertido pelo dólar de hoje (Petrobras, Vale)")
ok(F._ind_balanco("XPTO3", bal("USD", lucro=2e9, pl=8e9), 40.0, None, precos, sem_div, fx=None) is None,
   "balanço em dólar sem a cotação do dólar: nenhum indicador (antes saía P/L 5 vezes maior)")
ok(F._ind_balanco("XPTO3", bal("EUR"), 40.0, None, precos, sem_div, fx=5.0) is None, "moeda desconhecida: nenhum indicador")
ok("trailingNetIncome" in F.TS_TIPOS and "trailingNetIncomeCommonStockholders" not in F.TS_TIPOS,
   "lucro de todos os sócios (o dos ordinaristas desconta as PN, mas a quantidade de ações conta ON e PN)")
ok(F._ind_balanco("XPTO3", bal(data=500), 40.0, None, precos, sem_div) is None, "balanço de mais de 15 meses: não vira indicador")
r = F._ind_balanco("XPTO3", bal(lucro=-3e9), 40.0, None, precos, sem_div)
ok(r["prejuizo"] and "pl" not in r and r["pvp"] == 1.0, "prejuízo: sem P/L, com o aviso de prejuízo")

print("== conferência da quantidade de ações")
pb = lambda v: {"quarterlyPbRatio": [(dt(70), v, "BRL")]}
r = F._ind_balanco("XPTO3", bal(extra=pb(1.05)), 40.0, None, precos, sem_div)
ok(r.get("pl") == 4.0 and not r.get("pl_inconsistente"), "P/VP do Yahoo confirma: P/L, P/VP e valor de mercado aparecem")
r = F._ind_balanco("XPTO3", bal(extra=pb(3.0)), 40.0, None, precos, sem_div)
ok("pl" not in r and "pvp" not in r and "valor_mercado" not in r and r.get("pl_inconsistente") and "roe" in r,
   "P/VP do Yahoo não bate (quantidade de ações errada): P/L, P/VP e valor de mercado escondidos; ROE fica")
p2 = precos.copy(); p2.iloc[-30:] = 20.0  # o preço caiu à metade depois do fim do trimestre: o P/VP do Yahoo é levado a hoje
r = F._ind_balanco("XPTO3", bal(extra=pb(1.0)), 20.0, None, p2, sem_div)
ok(r.get("pvp") == 0.5 and r.get("pl") == 2.0, "o P/VP do Yahoo no fim do trimestre é levado ao preço de hoje antes de comparar")
# unit com 3 ações: proventos por unit nas cotações x proventos pagos no balanço
dv = pd.Series([0.9, 0.9], index=[HOJE - pd.Timedelta(days=200), HOJE - pd.Timedelta(days=100)])
pago = lambda v: {"trailingCashDividendsPaid": [(dt(0), v, "BRL")]}
r = F._ind_balanco("TAEE11", bal(extra=pago(-1.8e9 / 3)), 40.0, None, precos, dv)  # 1e9 ações = 333 mi de units; R$ 1,80/unit
ok(r.get("pl") is not None and abs(r["valor_mercado"] - 40 / 3) < 0.01, "unit: proventos confirmam 3 ações por unit")
r = F._ind_balanco("TAEE11", bal(extra=pago(-1.8e9)), 40.0, None, precos, dv)
ok("pl" not in r and r.get("pl_inconsistente"), "unit: proventos não batem, P/L escondido")
r = F._ind_balanco("TAEE11", bal(), 40.0, None, precos, sem_div)
ok("pl" not in r and r.get("pl_inconsistente"), "unit sem nenhuma conferência: P/L escondido")
r = F._ind_balanco("XPTO3", bal(extra=pago(-50e9)), 40.0, None, precos, dv)
ok(r.get("pl") == 4.0, "ação comum: proventos falhos do Yahoo não escondem o P/L (a conferência por proventos é só das units)")

print("== CVM: valor patrimonial dos FIIs")
def zip_fii(linhas_geral, linhas_comp):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("inf_mensal_fii_geral_2026.csv", ("Tipo_Fundo_Classe;CNPJ_Fundo_Classe;Data_Referencia;Versao;Codigo_ISIN\n"
                                                    + "".join(linhas_geral)).encode("latin-1"))
        z.writestr("inf_mensal_fii_complemento_2026.csv", ("CNPJ_Fundo_Classe;Data_Referencia;Versao;Valor_Patrimonial_Cotas\n"
                                                          + "".join(linhas_comp)).encode("latin-1"))
    return b.getvalue()
v = F._ler_cvm(zip_fii(["FII;1;2026-09-01;1;BRABCDCTF001\n", "FII;1;2026-10-01;1;BRABCDCTF001\n", "FII;1;2026-10-01;2;BRABCDCTF001\n",
                        "FII;2;2026-10-01;1;BR0XYZCTF003\n"],
                       ["1;2026-09-01;1;100\n", "1;2026-10-01;1;101\n", "1;2026-10-01;2;102,5x\n", "2;2026-10-01;1;50\n"]))
ok(v.get("ABCD11", {}).get("vp") == 101 and v["ABCD11"]["data"] == "2026-10-01", "informe mais recente, versão válida (VP ilegível ignorado)")
ok(not any(k.startswith("0XYZ") for k in v), "ISIN sem o código de negociação (fundos novos) não vira ativo errado")
bz = io.BytesIO()
with zipfile.ZipFile(bz, "w") as z:
    z.writestr("inf_mensal_fiagro_202610.csv", "CNPJ_Classe;Data_Referencia;Versao;Codigo_ISIN;Valor_Patrimonial_Cotas\n1;2026-10-01;1;BRAGROCTF000;98.5\n".encode("latin-1"))
    z.writestr("inf_mensal_fiagro_subclasse_202610.csv", "CNPJ_Classe;Data_Referencia\n".encode("latin-1"))
ok(F._ler_fiagro(bz.getvalue()) == {"AGRO11": {"vp": 98.5, "data": "2026-10-01", "_k": ("2026-10-01", 1)}}, "Fiagro pelo informe próprio")

print("== no app (mocks)")
c = TestClient(server.app)
S = c.post("/api/conta/cadastrar", json={"nome": "Teste", "email": "fund@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
f = c.get("/api/fundamentos/PETR4", headers=H).json()
ok({"pl", "pvp", "roe", "margem"} <= {x["chave"] for x in f["indicadores"]} and "balanço dos últimos 12 meses" in f["fonte"],
   "ação: indicadores pela série de balanços, e a tela diz a fonte")
ok(bool(f["nome"]), f"nome do ativo sem depender do resumo do Yahoo ({f['nome']})")
ff = c.get("/api/fundamentos/HGLG11", headers=H).json()
ok("pvp" in {x["chave"] for x in ff["indicadores"]} and "CVM" in ff["fonte"], "FII: P/VP pelo informe da CVM")
s = c.get("/api/saude?fontes=1").json()
ok(s.get("balanco_itub4") is True and s.get("fiis_cvm", 0) >= 5 and s["fontes"]["Yahoo (balanços)"]["ok"], "saúde mostra as fontes de balanço")

print("== quando as fontes caem")
F._bal.clear(); F._info.clear(); server._cache.clear() if hasattr(server, "_cache") else None
mocks.BALANCO_FORA = True
i = F.indicadores("VALE3", "acao", "Mineração")[0]
ok(i.get("fonte_balanco") == "resumo do Yahoo Finance" and "pl" in i, "série de balanços fora: vale o resumo do Yahoo (como antes)")
chamadas = []
orig = mocks.FakeTicker.info
mocks.FakeTicker.info = property(lambda self: chamadas.append(1) or {})
F._info.clear(); F._info_falhas[:] = [0, 0.0]
for t in ("AAAA3", "BBBB3", "CCCC3", "DDDD3", "EEEE3", "FFFF3", "GGGG3"):
    F.info(t)
ok(len(chamadas) == 5, f"resumo do Yahoo recusando: depois de 5 falhas seguidas, para de insistir por 1 hora ({len(chamadas)} pedidos)")
mocks.FakeTicker.info = orig
i = F.indicadores("WEGE3", "acao", "Indústria")[0]
ok(i.get("dy") is not None and "pl" not in i and i.get("fonte_balanco") is None, "nenhuma fonte de balanço: só os indicadores das cotações")
mocks.BALANCO_FORA = False
F._vp[:] = [0.0, {}, 0.0]
mocks.CVM_FORA = True
n0 = len(F.FONTE)
import requests
pedidos = []
g = requests.get
requests.get = lambda url, *a, **k: (pedidos.append(url), g(url, *a, **k))[1]
F.vps_fii(); F.vps_fii(); F.vps_fii()
requests.get = g
ok(sum("dados.cvm" in u for u in pedidos) <= 6, f"CVM fora: tenta uma vez e espera 10 minutos ({sum('dados.cvm' in u for u in pedidos)} pedidos em 3 consultas)")
mocks.CVM_FORA = False
print("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S)")
