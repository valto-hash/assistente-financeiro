"""Testa a régua da prova rigorosa (prova.py) antes de medir as sugestões com ela: fórmulas conferidas à mão,
bootstrap, janelas, teste de permutação dos sinais (acha vantagem quando ela existe e não acha quando é acaso).
Uso: python3 testes/test_prova.py"""
import math, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp(); os.environ["APP_TOKEN"] = ""
import numpy as np
import mocks, prova, simulador  # noqa: E402
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

print("== fórmulas (conferidas à mão)")
psr = prova.sharpe_probabilistico(0.1, 120, 0.0, 3.0)
ok(abs(psr - 0.8617) < 0.0005, f"Sharpe probabilístico: Sharpe 0,1 em 120 meses, normal -> {psr:.4f} (à mão: Φ(0,1·√119/√1,005) = 0,8617)")
sr0 = prova.sharpe_esperado_maximo(1000, 1.0)
ok(abs(sr0 - 3.2546) < 0.005, f"maior Sharpe esperado por sorte entre 1.000 tentativas (variância 1): {sr0:.4f} (à mão: 3,2546)")
d1, d100, d1000 = (prova.sharpe_deflacionado(0.3, 150, 0, 3, n, 0.01) for n in (1, 100, 1000))
ok(d1 > d100 > d1000, f"quanto mais carteiras testadas, menor a confiança: {d1:.3f} > {d100:.3f} > {d1000:.3f}")
ok(abs(prova.anual([0.01] * 12) - (1.01 ** 12 - 1) * 100) < 1e-9, "retorno anualizado")
bs = prova.bootstrap_blocos([0.002] * 120)
ok(bs["chance_positivo"] == 1.0 and abs(bs["p5"] - 2.4) < 1e-6 and abs(bs["p95"] - 2.4) < 1e-6, f"bootstrap de série constante: sempre +2,4 pontos ao ano {bs}")
rng = np.random.default_rng(1)
ruido = rng.normal(0, 0.02, 240)
bs0 = prova.bootstrap_blocos(ruido - ruido.mean())
ok(0.3 < bs0["chance_positivo"] < 0.7 and bs0["p5"] < 0 < bs0["p95"], f"bootstrap de série sem vantagem: chance perto de 50% ({bs0['chance_positivo']})")
j = prova.janelas([0.01] * 100, [0.005] * 100, 60)
ok(j["janelas"] == 41 and j["venceu"] == 1.0, "janelas de 5 anos: 41 janelas em 100 meses, vence todas")

print("== teste de permutação dos sinais")
obs_sorte, obs_hab = {}, {}
for k in range(30):
    e = np.convolve(rng.normal(0, 0.05, 150), np.ones(12) / 12, mode="same")  # ganhos de 12 meses se sobrepõem
    s_rand = np.where(np.convolve(rng.normal(size=150), np.ones(6), mode="same") > 1, "COMPRAR", "MANTER")  # sinais persistentes e aleatórios
    s_hab = np.where(e > 0.005, "COMPRAR", "MANTER")  # sinal que "sabe" o futuro: tem de aparecer como vantagem
    obs_sorte[f"A{k}"], obs_hab[f"A{k}"] = (s_rand, e), (s_hab, e)
ts, th = prova.teste_sinais(obs_sorte, n=500), prova.teste_sinais(obs_hab, n=500)
ok(not ts["COMPRAR"]["comprovado"] and ts["COMPRAR"]["p_valor"] > 0.05, f"sinais aleatórios: sem vantagem comprovada (p = {ts['COMPRAR']['p_valor']})")
ok(th["COMPRAR"]["comprovado"] and th["COMPRAR"]["p_valor"] < 0.01, f"sinais com vantagem real: comprovada (p = {th['COMPRAR']['p_valor']})")

print("== prova de uma carteira (dados simulados dos testes)")
d = simulador.preparar()
res = prova.avaliar_carteira(d, {"TESOURO_SELIC": 50, "BOVA11": 25, "IVVB11": 25}, {"Permanente": {"TESOURO_SELIC": 50, "GOLD11": 25, "BOVA11": 25}}, 0.002)
ok(len(res["criterios"]) == 6 and isinstance(res["aprovada"], bool) and res["bootstrap"]["reamostragens"] == 10000, "seis critérios, veredito e bootstrap")
ok(2 < res["cdi_aa"] < 30 and abs(res["cdi_aa"] - prova.anual(simulador._rodar(d, lambda t, h: {"TESOURO_SELIC": 100}, simulador.INICIAL, 0.0)["rets"])) < 0.006,
   f"o CDI da régua é o mesmo do simulador do app ({res['cdi_aa']}% ao ano)")
ok(-50 < res["aa"] < 80 and res["aa"] != res["cdi_aa"], f"a carteira testada tem retorno plausível ({res['aa']}% ao ano)")
cdi_so = prova.avaliar_carteira(d, {"TESOURO_SELIC": 100}, {}, 0.002)
ok(not cdi_so["aprovada"] and abs(cdi_so["aa"] - cdi_so["cdi_aa"]) < 0.01, "100% CDI não passa (não tem vantagem sobre o CDI): a régua não aprova tudo")

print("== rota da prova no servidor")
import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
S = c.post("/api/conta/cadastrar", json={"nome": "Prova", "email": "prova@ex.com", "senha": "senhateste1"}).json()
r = c.get("/api/prova", headers={"Authorization": "Bearer " + S["token"]})
j = r.json() if r.status_code == 200 else {}
ok(r.status_code == 200 and set(j.get("perfis", {})) == set(server.PERFIS) and "COMPRAR" in j.get("sinais", {}),
   f"/api/prova devolve os três perfis e os sinais ({r.status_code})")
ok(all(len(v["criterios"]) == 6 for v in j.get("perfis", {}).values()), "cada perfil com os seis critérios")
ok(c.get("/api/prova").status_code == 401, "só com login")

print("== sinais sem vantagem comprovada só informam")
server.cache.pop("sinais_comprovados", None)
ok(server.sinais_comprovados() == {"COMPRAR": j["sinais"]["COMPRAR"]["comprovado"], "VENDER": j["sinais"]["VENDER"]["comprovado"]},
   "o servidor usa o resultado da prova guardada")
an = c.post("/api/analyze", headers={"Authorization": "Bearer " + S["token"]}, json={"ticker": "PETR4", "pos": {"qtd": 10, "pm": 30}}).json()
ok(an["decisao"] not in ("COMPRAR", "VENDER") or an["sinal_comprovado"] == server.sinais_comprovados()[an["decisao"]], "cada sinal diz se tem vantagem comprovada")
print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
