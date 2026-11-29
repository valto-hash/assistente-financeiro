"""Prova rigorosa das sugestões de investimento: as carteiras recomendadas e os sinais de compra e venda são bons de
verdade, ou foi sorte do período?

Seis testes com dados reais (critérios registrados em ferramentas/prova_rigorosa.py antes de rodar):
1. Fora da amostra: 2020 até hoje, período que não foi usado para escolher as carteiras dos perfis.
2. Janelas de 5 anos (uma começando a cada mês): em quantas a recomendada venceu o CDI e a melhor alternativa do perfil.
3. Bootstrap em blocos de 12 meses: 10.000 histórias alternativas, reembaralhando anos reais; chance de render mais que o
   CDI e o intervalo provável do ganho anual.
4. Sharpe deflacionado (Bailey e López de Prado, 2014): desconta a sorte de ter testado muitas carteiras antes de escolher.
5. Custos três vezes maiores: a vantagem sobrevive?
6. Sinais de compra e venda: teste de permutação (os mesmos sinais deslocados no tempo) para saber se a vantagem
   medida é maior que a do acaso. Os sinais de 12 meses se sobrepõem mês a mês, então contar cada mês como um teste
   independente exageraria a certeza; a permutação respeita isso.
Só a biblioteca padrão e numpy/pandas (sem scipy)."""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

import acertos
import simulacao as sim
import simulador

N = NormalDist()
EULER = 0.5772156649
FORA_DA_AMOSTRA = "2020-01-01"   # as carteiras dos perfis foram escolhidas com 2013-2019
# A escolha dos perfis (rodadas 1 a 4, 24/11/2026) testou 639 carteiras na rodada 1 e as vizinhas nas rodadas 3 e 4.
# Para não subestimar a sorte, conta-se 1.000 tentativas (quanto mais tentativas, mais difícil passar).
TENTATIVAS = 1000
# Variância dos Sharpes (ganho mensal sobre o CDI) das carteiras da grade da rodada 1 de cada perfil, medida com dados reais
# por ferramentas/prova_rigorosa.py (o servidor não refaz a grade inteira). Preenchida com o resultado da prova.
VAR_SHARPE = {"conservador": 0.00664, "moderado": 0.00270, "arrojado": 0.00216}  # medida em 29/11/2026
# Resultado dos sinais na prova de 29/11/2026 (73 ativos, 12 meses depois): compra -2,7 pontos e venda -4,96 pontos
# contra a média de todos os meses, p = 0,999 e 1,0. Vale até o servidor refazer a prova com dados novos.
SINAIS_INICIAL = {"COMPRAR": False, "VENDER": False}
VERSAO = 1
CRITERIOS = {"fora_amostra_vs_cdi": 0.0, "janelas_cdi": 0.75, "janelas_alternativa": 0.50, "bootstrap": 0.90,
             "sharpe_deflacionado": 0.95, "custo_vezes": 3, "sinais_p": 0.05}


def _br(v, casas=1, sinal=False):
    t = f"{v:{'+' if sinal else ''}.{casas}f}".replace(".", ",")
    return t


# ---------------------------------------------------------------- estatística

def anual(r):
    """Retorno anualizado (%) de uma série de retornos mensais."""
    r = np.asarray(r, float)
    return (float(np.prod(1 + r)) ** (12 / len(r)) - 1) * 100 if len(r) else None


def sharpe(x):
    x = np.asarray(x, float)
    s = x.std(ddof=1)
    return float(x.mean() / s) if s > 0 else 0.0


def assimetria_curtose(x):
    x = np.asarray(x, float)
    m, s = x.mean(), x.std()
    if s == 0:
        return 0.0, 3.0
    z = (x - m) / s
    return float((z ** 3).mean()), float((z ** 4).mean())


def sharpe_probabilistico(sr, t, assim, curt, sr0=0.0):
    """Chance de o Sharpe verdadeiro passar de sr0, dado o Sharpe medido em t períodos (Bailey e López de Prado, 2012)."""
    den = 1 - assim * sr + (curt - 1) / 4 * sr ** 2
    return N.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(den)) if den > 0 and t > 1 else 0.0


def sharpe_esperado_maximo(tentativas, var_sr):
    """O maior Sharpe que se espera achar só por sorte entre `tentativas` carteiras sem vantagem nenhuma."""
    return math.sqrt(var_sr) * ((1 - EULER) * N.inv_cdf(1 - 1 / tentativas) + EULER * N.inv_cdf(1 - 1 / (tentativas * math.e)))


def sharpe_deflacionado(sr, t, assim, curt, tentativas, var_sr):
    """Sharpe deflacionado: o mesmo teste, mas contra o maior Sharpe que se esperaria só por sorte ao testar
    `tentativas` carteiras cujos Sharpes variam com variância var_sr (Bailey e López de Prado, 2014)."""
    if tentativas <= 1 or var_sr <= 0:
        return sharpe_probabilistico(sr, t, assim, curt)
    return sharpe_probabilistico(sr, t, assim, curt, sharpe_esperado_maximo(tentativas, var_sr))


def bootstrap_blocos(excesso, bloco=12, n=10000, semente=20261129):
    """Reamostra blocos de meses seguidos (preserva as fases do mercado). Devolve a chance de o ganho anual sobre o CDI
    ser positivo e o intervalo de 90% desse ganho (pontos percentuais ao ano)."""
    x = np.asarray(excesso, float)
    t = len(x)
    if t < bloco * 2:
        return None
    rng = np.random.default_rng(semente)
    k = math.ceil(t / bloco)
    inicios = rng.integers(0, t - bloco + 1, size=(n, k))
    idx = (inicios[:, :, None] + np.arange(bloco)[None, None, :]).reshape(n, -1)[:, :t]
    medias = x[idx].mean(axis=1) * 12 * 100
    return {"chance_positivo": round(float((medias > 0).mean()), 3), "p5": round(float(np.percentile(medias, 5)), 2),
            "p50": round(float(np.percentile(medias, 50)), 2), "p95": round(float(np.percentile(medias, 95)), 2), "reamostragens": n}


def janelas(a, b, meses):
    """Em janelas de `meses` meses (uma começando a cada mês), em quantas a venceu b, e o pior resultado de a."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) <= meses:
        return None
    ga = [np.prod(1 + a[i:i + meses]) for i in range(len(a) - meses + 1)]
    gb = [np.prod(1 + b[i:i + meses]) for i in range(len(b) - meses + 1)]
    venceu = [x > y for x, y in zip(ga, gb)]
    aa = lambda g: (g ** (12 / meses) - 1) * 100
    return {"janelas": len(venceu), "venceu": round(sum(venceu) / len(venceu), 3), "pior_aa": round(aa(min(ga)), 2),
            "mediana_aa": round(aa(float(np.median(ga))), 2), "diferenca_mediana_aa": round(float(np.median([aa(x) - aa(y) for x, y in zip(ga, gb)])), 2)}


# ---------------------------------------------------------------- carteiras

def serie(d, decidir, custo=None):
    """Retornos mensais líquidos de custos de quem segue `decidir` (taxa de retorno do tempo, sem efeito dos aportes)."""
    antigo = simulador.CUSTO
    try:
        if custo is not None:
            simulador.CUSTO = custo
        x = simulador._rodar(d, decidir, simulador.INICIAL, 0.0)  # valor inicial real: o simulador ignora ordens de até R$ 1
    finally:
        simulador.CUSTO = antigo
    return pd.Series(x["rets"], index=pd.DatetimeIndex(x["datas"]))


def avaliar_carteira(d, pesos, alternativas, var_sr, tentativas=TENTATIVAS):
    """Os testes 1 a 5 para uma carteira de pesos fixos. alternativas: {nome: pesos} das estratégias que cabem no perfil."""
    dec = lambda t, h, w=pesos: w
    r = serie(d, dec)
    cdi = serie(d, lambda t, h: {"TESOURO_SELIC": 100})
    alts = {k: serie(d, lambda t, h, w=w: w) for k, w in alternativas.items()}
    exc = (r - cdi).to_numpy()
    fora = r.index >= pd.Timestamp(FORA_DA_AMOSTRA)
    sr = sharpe(exc)
    assim, curt = assimetria_curtose(exc)
    j_cdi = janelas(r, cdi, 60)
    j_alt = {k: janelas(r, s, 60) for k, s in alts.items()}
    melhor_alt = max(alts, key=lambda k: anual(alts[k]), default=None)
    caro = serie(d, dec, simulador.CUSTO * CRITERIOS["custo_vezes"])
    cdi_caro = cdi  # o CDI simulado não paga custo de compra e venda (Tesouro Selic sem giro)
    res = {
        "periodo": {"desde": r.index[0].strftime("%m/%Y"), "ate": r.index[-1].strftime("%m/%Y"), "meses": len(r)},
        "aa": round(anual(r), 2), "cdi_aa": round(anual(cdi), 2),
        "alternativas_aa": {k: round(anual(s), 2) for k, s in alts.items()},
        "fora_amostra": {"aa": round(anual(r[fora]), 2), "cdi_aa": round(anual(cdi[fora]), 2),
                         "alternativas_aa": {k: round(anual(s[s.index >= pd.Timestamp(FORA_DA_AMOSTRA)]), 2) for k, s in alts.items()}},
        "janelas_5a": {"cdi": j_cdi, "alternativas": j_alt, "melhor_alternativa": melhor_alt},
        "bootstrap": bootstrap_blocos(exc),
        "sharpe_excesso_mensal": round(sr, 4), "assimetria": round(assim, 2), "curtose": round(curt, 2),
        "sharpe_probabilistico": round(sharpe_probabilistico(sr, len(exc), assim, curt), 3),
        "sharpe_deflacionado": round(sharpe_deflacionado(sr, len(exc), assim, curt, tentativas, var_sr), 3),
        "tentativas": tentativas, "var_sharpe_tentativas": var_sr,
        "custo_3x": {"aa": round(anual(caro), 2), "fora_amostra_aa": round(anual(caro[fora]), 2), "cdi_aa": round(anual(cdi_caro), 2),
                     "cdi_fora_aa": round(anual(cdi_caro[fora]), 2)},
    }
    C = CRITERIOS
    melhor_j = j_alt.get(melhor_alt) if melhor_alt else None
    res["criterios"] = [
        {"id": "fora_amostra", "nome": "Fora da amostra (2020 até hoje) rendeu mais que o CDI",
         "ok": res["fora_amostra"]["aa"] - res["fora_amostra"]["cdi_aa"] > C["fora_amostra_vs_cdi"],
         "valor": f"{_br(res['fora_amostra']['aa'], 1)}% ao ano contra {_br(res['fora_amostra']['cdi_aa'], 1)}% do CDI"},
        {"id": "janelas_cdi", "nome": "Venceu o CDI em pelo menos 75% das janelas de 5 anos",
         "ok": bool(j_cdi and j_cdi["venceu"] >= C["janelas_cdi"]), "valor": f"{_br(j_cdi['venceu'] * 100, 0)}% de {j_cdi['janelas']} janelas" if j_cdi else "sem dados"},
        {"id": "janelas_alternativa", "nome": "Venceu a melhor alternativa que cabe no perfil em pelo menos metade das janelas de 5 anos",
         "ok": bool(melhor_j is None or melhor_j["venceu"] >= C["janelas_alternativa"]),
         "valor": (f"{_br(melhor_j['venceu'] * 100, 0)}% contra {melhor_alt}" if melhor_j else "nenhuma alternativa além do CDI cabe no perfil")},
        {"id": "bootstrap", "nome": "Em 10.000 histórias reembaralhadas, rendeu mais que o CDI em pelo menos 90%",
         "ok": bool(res["bootstrap"] and res["bootstrap"]["chance_positivo"] >= C["bootstrap"]),
         "valor": (f"{_br(res['bootstrap']['chance_positivo'] * 100, 0)}%; ganho provável de {_br(res['bootstrap']['p5'], 1, True)} a {_br(res['bootstrap']['p95'], 1, True)} "
                   "pontos ao ano") if res["bootstrap"] else "sem dados"},
        {"id": "sharpe_deflacionado", "nome": f"Vantagem sobre o CDI resiste ao desconto de sorte por {format(tentativas, ',').replace(',', '.')} carteiras testadas",
         "ok": res["sharpe_deflacionado"] >= C["sharpe_deflacionado"], "valor": f"{_br(res['sharpe_deflacionado'] * 100, 0)}% de confiança (mínimo 95%)"},
        {"id": "custos", "nome": "Com custos três vezes maiores, ainda vence o CDI (período todo e fora da amostra)",
         "ok": res["custo_3x"]["aa"] > res["custo_3x"]["cdi_aa"] and res["custo_3x"]["fora_amostra_aa"] > res["custo_3x"]["cdi_fora_aa"],
         "valor": f"{_br(res['custo_3x']['aa'], 1)}% ao ano ({_br(res['custo_3x']['fora_amostra_aa'], 1)}% fora da amostra)"},
    ]
    res["aprovada"] = all(c["ok"] for c in res["criterios"])
    return res


def var_sharpe(d, candidatos):
    """Variância dos Sharpes (excesso mensal sobre o CDI) das carteiras testadas na escolha: entra no desconto de sorte."""
    cdi = serie(d, lambda t, h: {"TESOURO_SELIC": 100})
    srs = [sharpe((serie(d, lambda t, h, w=w: w) - cdi).to_numpy()) for w in candidatos]
    return float(np.var(srs, ddof=1)) if len(srs) > 1 else 0.0, len(srs)


# ---------------------------------------------------------------- sinais de compra e venda

def observacoes_sinais(codigos, horizonte=252, anos=20, cdi_atual=10.0):
    """Para cada ativo: o sinal das regras no 1º pregão de cada mês e o ganho sobre o CDI nos `horizonte` pregões
    seguintes (só dados até a data do sinal)."""
    idx = acertos.cdi_mensal()
    series = sim.fechamentos_brl(sorted(set(codigos)))
    obs = {}
    for cod in codigos:
        c = series.get(cod)
        if c is None or len(c) < 300 + horizonte:
            continue
        c = c[c.index >= c.index.max() - pd.DateOffset(years=anos)]
        sinais = acertos.sinais_serie(c)
        datas = c.groupby([c.index.year, c.index.month]).head(1).index
        pos = {d: i for i, d in enumerate(c.index)}
        s_, e_ = [], []
        for d in datas:
            s = sinais.get(d)
            i = pos[d]
            if not isinstance(s, str) or i + horizonte >= len(c):
                continue
            ret = c.iloc[i + horizonte] / c.iloc[i] - 1
            s_.append(s); e_.append(ret - acertos.cdi_periodo(d, c.index[i + horizonte], idx, cdi_atual))
        if len(s_) >= 36:
            obs[cod] = (np.array(s_), np.array(e_))
    return obs


def teste_sinais(obs, n=2000, semente=20261129, deslocamento_min=12):
    """Vantagem média dos sinais (compra: ganho sobre o CDI; venda: perda evitada) menos a média de todos os meses, e o
    p-valor de um teste de permutação: os sinais de cada ativo são deslocados no tempo (circularmente, pelo menos 12
    meses), o que mantém a persistência dos sinais e a sobreposição das janelas, mas quebra a ligação com o futuro."""
    def medida(pares):
        out = {}
        for tipo, sinal_ in (("COMPRAR", 1), ("VENDER", -1)):
            xs = np.concatenate([e[s == tipo] * sinal_ for s, e in pares]) if pares else np.array([])
            base = np.concatenate([e * sinal_ for _, e in pares]) if pares else np.array([])
            out[tipo] = (float(xs.mean() - base.mean()) if len(xs) and len(base) else None, int(len(xs)))
        return out
    pares = list(obs.values())
    real = medida(pares)
    rng = np.random.default_rng(semente)
    nulos = {"COMPRAR": [], "VENDER": []}
    for _ in range(n):
        emb = []
        for s, e in pares:
            k = int(rng.integers(deslocamento_min, max(len(s) - deslocamento_min, deslocamento_min + 1)))
            emb.append((np.roll(s, k), e))
        m = medida(emb)
        for t in nulos:
            if m[t][0] is not None: nulos[t].append(m[t][0])
    out = {}
    for t in ("COMPRAR", "VENDER"):
        v, nobs = real[t]
        p = (sum(x >= v for x in nulos[t]) + 1) / (len(nulos[t]) + 1) if v is not None and nulos[t] else None
        out[t] = {"sinais": nobs, "vantagem_sobre_media_pp": round(v * 100, 2) if v is not None else None,
                  "p_valor": round(p, 4) if p is not None else None,
                  "comprovado": bool(p is not None and p < CRITERIOS["sinais_p"] and v > 0)}
    out["ativos"] = len(pares)
    out["permutacoes"] = n
    return out


def tudo(d, perfis, nucleos, alternativas_por_perfil, codigos_sinais, permutacoes=1000):
    """A prova inteira, como o servidor roda (uma vez por semana, guardada no banco)."""
    out = {"perfis": {}, "registrada": "29/11/2026", "criterios": CRITERIOS, "versao": VERSAO}
    for p, modelo in perfis.items():
        pesos = simulador.fixo_de(modelo, nucleos.get(p))
        out["perfis"][p] = avaliar_carteira(d, pesos, alternativas_por_perfil.get(p, {}), VAR_SHARPE.get(p, 0.0))
    out["sinais"] = teste_sinais(observacoes_sinais(codigos_sinais), n=permutacoes)
    out["desde"], out["ate"] = d["meses"][0].strftime("%m/%Y"), d["meses"][-1].strftime("%m/%Y")
    return out
