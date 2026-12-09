"""Indicadores fundamentalistas, histórico de proventos e ranking de ações e FIIs.

Fonte: Yahoo Finance (balanços e cotações). Os dados de empresas brasileiras no Yahoo têm falhas conhecidas, então:
- preço, dividend yield e liquidez são calculados pelo próprio app, a partir das cotações e dos proventos;
- units (ex.: TAEE11 = 1 ação ON + 2 PN) têm lucro, patrimônio e valor de mercado convertidos para a unit;
- valores fora de qualquer faixa razoável (ex.: P/L de 900) são escondidos, em vez de mostrados errados;
- cada indicador vem com a mediana do setor (ou da classe), para comparar, e uma explicação curta.
Comparar indicadores não é recomendação: um P/L baixo pode ser oportunidade ou sinal de lucro em queda.
"""
import csv, io, re, statistics, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import pandas as pd
import requests
import yfinance as yf

import acertos
import simulacao as sim

UNIT_ACOES = {"TAEE11": 3, "KLBN11": 5, "SAPR11": 5, "ALUP11": 3, "SANB11": 2, "BPAC11": 3, "ENGI11": 5, "CPLE11": 5, "IGTI11": 3}
FINANCEIRAS = {"Bancos", "Bancária", "Seguros", "Serviços financeiros"}
TTL = 24 * 3600
_info: dict = {}
_info_falhas = [0, 0.0]  # falhas seguidas do .info e a hora da última
_lock = threading.Lock()

AJUDA = {
    "dy": "Proventos dos últimos 12 meses divididos pelo preço de hoje.",
    "pl": "Preço dividido pelo lucro por ação dos últimos 12 meses: quantos anos do lucro atual pagariam o preço. Menor "
          "costuma indicar mais barato, mas também pode refletir risco ou lucro prestes a cair.",
    "pvp": "Preço dividido pelo patrimônio por ação (ou por cota, no FII). Abaixo de 1, o mercado paga menos do que o "
           "patrimônio contábil.",
    "roe": "Lucro dividido pelo patrimônio: quanto a empresa gera para cada R$ 100 dos sócios em um ano.",
    "margem": "De cada R$ 100 vendidos, quanto vira lucro.",
    "margem_ebitda": "De cada R$ 100 vendidos, quanto vira geração de caixa operacional (EBITDA).",
    "div_ebitda": "Dívida menos o caixa, dividida pelo EBITDA do ano. Acima de 3 pede atenção; negativo quer dizer que "
                  "a empresa tem mais caixa que dívida.",
    "payout": "Proventos pagos nos últimos 12 meses divididos pelo lucro do mesmo período.",
    "cresc_receita": "Receita do último trimestre contra a do mesmo trimestre do ano anterior.",
    "valor_mercado": "Quanto a empresa (ou o fundo) vale na bolsa hoje.",
    "giro": "Quanto se negocia por dia (mediana de 3 meses). Quanto maior, mais fácil comprar e vender sem mexer no preço.",
    "ret_12m": "Quanto a cota rendeu em 12 meses, com os proventos reinvestidos.",
    "dy_5a": "Média do dividend yield dos últimos 5 anos completos: mostra se o pagamento de hoje é normal ou fora da curva.",
    "cresc_div": "Crescimento médio por ano dos proventos por ação nos últimos 5 anos completos.",
}
ROTULO = {"dy": "Dividend yield (12m)", "pl": "P/L", "pvp": "P/VP", "roe": "ROE", "margem": "Margem líquida",
          "margem_ebitda": "Margem EBITDA", "div_ebitda": "Dív. líquida/EBITDA", "payout": "Payout",
          "cresc_receita": "Crescimento da receita", "valor_mercado": "Valor de mercado", "giro": "Negociado por dia",
          "ret_12m": "Retorno em 12 meses", "dy_5a": "Dividend yield médio (5 anos)", "cresc_div": "Crescimento dos proventos"}
FORMATO = {"dy": "pct", "pl": "x", "pvp": "x", "roe": "pct", "margem": "pct", "margem_ebitda": "pct", "div_ebitda": "x",
           "payout": "pct", "cresc_receita": "pct", "valor_mercado": "bi", "giro": "mi", "ret_12m": "pct", "dy_5a": "pct", "cresc_div": "pct"}
ORDEM = {"acao": ["dy", "pl", "pvp", "roe", "margem", "div_ebitda", "margem_ebitda", "payout", "cresc_receita", "dy_5a", "cresc_div",
                  "valor_mercado", "giro", "ret_12m"],
         "fii": ["dy", "pvp", "dy_5a", "cresc_div", "valor_mercado", "giro", "ret_12m"]}


TS_URL = "https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{}"
TS_TIPOS = ["trailingNetIncome", "trailingOperatingRevenue", "trailingTotalRevenue", "trailingNormalizedEBITDA",
            "trailingEBITDA", "trailingCashDividendsPaid", "quarterlyStockholdersEquity", "annualStockholdersEquity",
            "quarterlyTotalDebt", "annualTotalDebt", "quarterlyCashAndCashEquivalents", "annualCashAndCashEquivalents",
            "quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber", "quarterlyOperatingRevenue", "quarterlyTotalRevenue",
            "quarterlyPeRatio", "quarterlyPbRatio"]
BALANCO_VELHO = 460  # dias: balanço mais antigo que isso (empresa que parou de publicar) não vira indicador
_bal: dict = {}
FONTE = {}  # nome -> {"ok", "quando", "detalhe"}: o último resultado de cada fonte, para /api/saude


def registrar(fonte, ok, detalhe=""):
    FONTE[fonte] = {"ok": bool(ok), "quando": time.time(), "detalhe": str(detalhe)[:160]}


def balanco(t):
    """Balanço dos últimos 12 meses pela série de demonstrativos do Yahoo (a mesma que o yfinance usa para os balanços).
    Ela não pede a autorização ("crumb") que o resumo do Yahoo (.info) pede: no Render, o .info responde 401 e o ranking
    ficava sem P/L, P/VP e ROE. Cache de 24h; {} se não houver dados."""
    agora = time.time()
    x = _bal.get(t)
    if x and agora - x[0] < TTL:
        return x[1]
    d = {}
    try:
        s = sim.ysym(t)
        r = requests.get(TS_URL.format(s), params={"symbol": s, "type": ",".join(TS_TIPOS), "period1": int(agora - 3 * 365 * 86400),
                                                    "period2": int(agora)},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        for serie in r.json()["timeseries"]["result"]:
            nome = serie["meta"]["type"][0]
            pts = sorted((p["asOfDate"], float(p["reportedValue"]["raw"]), p.get("currencyCode") or "BRL") for p in serie.get(nome) or []
                         if p and (p.get("reportedValue") or {}).get("raw") is not None)
            if pts: d[nome] = pts
        registrar("Yahoo (balanços)", True)
    except Exception as e:
        registrar("Yahoo (balanços)", False, repr(e))
        d = {}
    if d or not x:
        with _lock:
            _bal[t] = (agora, d)
    return d if d else (x[1] if x else {})


MONETARIOS = ("NetIncome", "Revenue", "EBITDA", "DividendsPaid", "Equity", "Debt", "Cash")


def _ultimo(b, *nomes, fx=None):
    """(data, valor) mais recente entre as séries dadas, na ordem de preferência. Valores em dinheiro vêm em reais:
    Petrobras e Vale publicam em dólar (sem converter, o P/L delas saía errado) e são convertidos pelo dólar de hoje."""
    for n in nomes:
        if b.get(n):
            d, v, moeda = b[n][-1][:3] if len(b[n][-1]) > 2 else (*b[n][-1], "BRL")
            if any(m in n for m in MONETARIOS) and moeda != "BRL":
                if moeda != "USD" or not fx: return None, None
                v *= fx
            return d, v
    return None, None


def _preco_em(c, data):
    """Preço de tela (sem o ajuste de proventos) no último pregão até a data."""
    p = c[c.index <= pd.Timestamp(data)]
    return float(p.iloc[-1]) if len(p) else None


def _ind_balanco(t, b, preco, setor, c, dv, fx=None):
    """Indicadores de uma ação calculados pelo app com o balanço dos últimos 12 meses. Valor de mercado, P/L e P/VP dependem
    da quantidade de ações; por isso só aparecem quando uma segunda conta independente confirma (o P/L e o P/VP que o
    próprio Yahoo calcula, levados ao preço de hoje, ou, nas units, os proventos por unit das cotações contra os
    proventos pagos no balanço). Sem confirmação, ficam escondidos em vez de aparecer errados. O lucro é o de todos os
    sócios ("NetIncome"): o "lucro dos acionistas ordinários" do Yahoo desconta a parte das PN (Bradesco, Gerdau), mas a
    quantidade de ações conta ON e PN. fx: o dólar de hoje, para quem publica o balanço em dólar."""
    hoje = pd.Timestamp.today().normalize()
    dt, lucro = _ultimo(b, "trailingNetIncome", fx=fx)
    if not dt or (hoje - pd.Timestamp(dt)).days > BALANCO_VELHO:
        return None
    _, receita = _ultimo(b, "trailingOperatingRevenue", "trailingTotalRevenue", fx=fx)
    _, ebitda = _ultimo(b, "trailingNormalizedEBITDA", "trailingEBITDA", fx=fx)
    _, pago = _ultimo(b, "trailingCashDividendsPaid", fx=fx)
    _, pl_cont = _ultimo(b, "quarterlyStockholdersEquity", "annualStockholdersEquity", fx=fx)
    _, divida = _ultimo(b, "quarterlyTotalDebt", "annualTotalDebt", fx=fx)
    _, caixa = _ultimo(b, "quarterlyCashAndCashEquivalents", "annualCashAndCashEquivalents", fx=fx)
    _, acoes = _ultimo(b, "quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber")
    f = UNIT_ACOES.get(t, 1)
    out = {"prejuizo": lucro < 0}
    if pl_cont and pl_cont > 0:
        out["roe"] = _ok(lucro / pl_cont * 100, -100, 150)
    if receita and receita > 0:
        out["margem"] = _ok(lucro / receita * 100, -200, 100)
    if pago is not None and lucro > 0:
        out["payout"] = _ok(-pago / lucro * 100, 0, 500)
    rec = b.get("quarterlyOperatingRevenue") or b.get("quarterlyTotalRevenue") or []
    if len(rec) >= 2:  # último trimestre contra o mesmo trimestre do ano anterior
        d1, v1 = rec[-1][:2]
        ant = [p[1] for p in rec[:-1] if 330 <= (pd.Timestamp(d1) - pd.Timestamp(p[0])).days <= 400]
        if ant and ant[-1] > 0:
            out["cresc_receita"] = _ok((v1 / ant[-1] - 1) * 100, -95, 500)
    if setor not in FINANCEIRAS and ebitda and ebitda > 0:
        if divida is not None:
            out["div_ebitda"] = _ok((divida - (caixa or 0)) / ebitda, -10, 20)
        if receita and receita > 0:
            out["margem_ebitda"] = _ok(ebitda / receita * 100, 0, 100)
    if not (preco and acoes and acoes > 0):
        return out
    vm = preco / f * acoes
    pl = vm / lucro if lucro > 0 else None
    pvp = vm / pl_cont if pl_cont and pl_cont > 0 else None
    # 1ª conferência: o P/VP do próprio Yahoo no fim do trimestre, levado ao preço de hoje. Ela confirma o que é arriscado
    # aqui (quantidade de ações, moeda do balanço, ações por unit). O P/L do Yahoo não serve: usa o lucro sem as PN.
    tela = c / acertos._fator_div(c, dv) if len(c) else c
    confere = []
    dy_, v = _ultimo(b, "quarterlyPbRatio")
    p0 = _preco_em(tela, dy_) if dy_ else None
    if pvp and v and v > 0 and p0:
        confere.append(abs(pvp / (v * float(tela.iloc[-1]) / p0) - 1) <= 0.3)
    # 2ª conferência, só nas units sem a 1ª: proventos por unit nas cotações x proventos pagos no balanço, nos mesmos 12
    # meses (confirma quantas ações há em cada unit). Nas ações comuns ela não entra: o Yahoo perde proventos com
    # frequência, e sem a 1ª conferência a ação comum aparece (a quantidade de ações dela não tem o que confundir).
    dt_pago, _ = _ultimo(b, "trailingCashDividendsPaid")
    if not confere and f > 1 and pago and pago < 0 and len(dv) and dt_pago:
        fim = pd.Timestamp(dt_pago)
        por_cota = float(dv[(dv.index > fim - pd.Timedelta(days=365)) & (dv.index <= fim)].sum())
        if por_cota > 0:
            confere.append(abs(-pago / (acoes / f) / por_cota - 1) <= 0.35)
    if confere and all(confere) or (not confere and f == 1):
        out["valor_mercado"] = _ok(vm / 1e9, 0, 1e5)
        if pl: out["pl"] = _ok(pl, 0, 200)
        if pvp: out["pvp"] = _ok(pvp, 0, 50)
    else:
        out["pl_inconsistente"] = bool(pl)
    return out


def info(t):
    """Resumo do Yahoo (.info), usado só se a série de balanços não responder (cache de 24h; {} se não responder)."""
    agora = time.time()
    x = _info.get(t)
    if x and agora - x[0] < TTL:
        return x[1]
    if _info_falhas[0] >= 5 and agora - _info_falhas[1] < 3600:  # o Yahoo está recusando (401 no Render): não insiste
        return x[1] if x else {}
    try:
        d = yf.Ticker(sim.ysym(t)).info or {}
    except Exception:
        d = {}
    _info_falhas[:] = [0, agora] if d else [_info_falhas[0] + 1, agora]
    registrar("Yahoo (resumo)", bool(d), "" if d else "sem resposta (no Render costuma ser 401)")
    if d or not x:
        with _lock:
            _info[t] = (agora, d)
    return d if d else (x[1] if x else {})


def _ok(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if lo < v < hi and not np.isnan(v) else None


def proventos_anuais(t, anos=10, fii=False):
    """Proventos por cota em cada ano (anos completos + o ano corrente até hoje), DY médio de 5 anos e crescimento."""
    sim.baixar([t])
    _, c, dv, _ = sim._hist.get(t, (0, pd.Series(dtype=float), pd.Series(dtype=float), None))
    if c is None or not len(c):
        return {"anos": [], "dy_5a": None, "cresc_div": None, "anos_pagou": 0}
    hoje = c.index[-1]
    por_ano = dv.groupby(dv.index.year).sum() if len(dv) else pd.Series(dtype=float)
    primeiro = max(c.index[0].year + (0 if c.index[0].month == 1 else 1), hoje.year - anos)
    linhas = [{"ano": a, "valor": round(float(por_ano.get(a, 0.0)), 4), "parcial": a == hoje.year} for a in range(primeiro, hoje.year + 1)]
    if fii:  # FII distribui todo semestre: ano zerado entre anos com pagamento é falha do Yahoo, não ano sem rendimento
        for k in range(1, len(linhas) - 1):
            if linhas[k]["valor"] == 0 and any(l["valor"] > 0 for l in linhas[:k]) and any(l["valor"] > 0 for l in linhas[k + 1:]):
                linhas[k]["valor"] = None
    completos = [l for l in linhas if not l["parcial"]]
    dy_5a = cresc = None
    if len(completos) >= 5 and len(dv):
        tela = c / acertos._fator_div(c, dv)  # preço da época (o ajustado subestima o preço antigo)
        dys = []
        for l in completos[-5:]:
            p = tela[tela.index.year == l["ano"]]
            if len(p) and l["valor"] is not None:
                dys.append(l["valor"] / float(p.mean()) * 100)
        dy_5a = round(statistics.mean(dys), 2) if len(dys) >= 4 else None
        a, b = completos[-5]["valor"], completos[-1]["valor"]
        cresc = round(((b / a) ** (1 / 4) - 1) * 100, 1) if a and b and a > 0 and b > 0 else None
    return {"anos": linhas, "dy_5a": dy_5a, "cresc_div": cresc, "anos_pagou": sum(1 for l in completos if (l["valor"] or 0) > 0),
            "anos_total": sum(1 for l in completos if l["valor"] is not None), "sem_dado": [l["ano"] for l in linhas if l["valor"] is None]}


CVM_FII = "https://dados.cvm.gov.br/dados/FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{}.zip"
_vp = [0.0, {}, 0.0]  # quando leu, os dados, última tentativa
_vp_lock = threading.Lock()


def _ler_cvm(conteudo):
    """Valor patrimonial por cota de cada FII no informe mensal mais recente (código de negociação pelo ISIN)."""
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    nomes = z.namelist()
    ler = lambda parte: csv.DictReader(io.TextIOWrapper(z.open(next(n for n in nomes if parte in n)), encoding="latin-1"), delimiter=";")
    isin = {(l["CNPJ_Fundo_Classe"], l["Data_Referencia"], l["Versao"]): l["Codigo_ISIN"] for l in ler("_geral_")}
    out = {}
    for l in ler("_complemento_"):
        cod = isin.get((l["CNPJ_Fundo_Classe"], l["Data_Referencia"], l["Versao"]), "")
        if not re.fullmatch(r"BR[A-Z]{4}CTF\d{3}", cod):
            continue
        try:
            vp = float(l["Valor_Patrimonial_Cotas"])
        except (TypeError, ValueError):
            continue
        t, chave = cod[2:6] + "11", (l["Data_Referencia"], int(l["Versao"] or 0))
        if vp > 0 and (t not in out or chave > out[t]["_k"]):
            out[t] = {"vp": vp, "data": l["Data_Referencia"], "_k": chave}
    return out


CVM_FIAGRO = "https://dados.cvm.gov.br/dados/FIAGRO/DOC/INF_MENSAL/DADOS/inf_mensal_fiagro_{}.zip"


def _ler_fiagro(conteudo):
    """O mesmo para os Fiagros (BTAG11, KNCA11...), que a CVM publica num informe próprio, um arquivo por mês."""
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    nome = next(n for n in z.namelist() if "subclasse" not in n)
    out = {}
    for l in csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="latin-1"), delimiter=";"):
        cod = l.get("Codigo_ISIN") or ""
        try:
            vp = float(l["Valor_Patrimonial_Cotas"])
        except (TypeError, ValueError, KeyError):
            continue
        if re.fullmatch(r"BR[A-Z]{4}CTF\d{3}", cod) and vp > 0:
            t, chave = cod[2:6] + "11", (l["Data_Referencia"], int(l.get("Versao") or 0))
            if t not in out or chave > out[t]["_k"]:
                out[t] = {"vp": vp, "data": l["Data_Referencia"], "_k": chave}
    return out


def vps_fii():
    """Valor patrimonial por cota dos FIIs pelo informe mensal que cada fundo entrega à CVM (dados abertos, fonte oficial;
    o Yahoo não traz o patrimônio dos FIIs). Cache de 24h; {} se a CVM não responder."""
    with _vp_lock:
        if time.time() - _vp[0] < TTL and _vp[1] or time.time() - _vp[2] < 600:  # falhou há pouco: não tenta de novo
            return _vp[1]
        _vp[2] = time.time()
        ano, dados = date.today().year, {}
        for a in (ano - 1, ano):  # o ano anterior cobre janeiro e fevereiro, antes dos primeiros informes do ano
            try:
                r = requests.get(CVM_FII.format(a), timeout=60)
                r.raise_for_status()
                dados.update(_ler_cvm(r.content))
            except Exception as e:
                registrar("CVM (informe dos FIIs)", False, repr(e))
        hoje = date.today()
        for k in (3, 2, 1, 0):  # Fiagros: um arquivo por mês; os três últimos cobrem quem entrega atrasado
            m = (hoje.year * 12 + hoje.month - 1) - k
            try:
                r = requests.get(CVM_FIAGRO.format(f"{m // 12}{m % 12 + 1:02d}"), timeout=30)
                if r.status_code == 404: continue
                r.raise_for_status()
                for t, x in _ler_fiagro(r.content).items():
                    if t not in dados or x["data"] >= dados[t]["data"]: dados[t] = x
            except Exception as e:
                registrar("CVM (informe dos Fiagros)", False, repr(e))
        if dados:
            registrar("CVM (informe dos FIIs)", True, f"{len(dados)} fundos")
            _vp[0], _vp[1] = time.time(), dados
        return _vp[1]


def vp_fii(t):
    """VP por cota de um FII, se o informe for recente (até 4 meses)."""
    x = vps_fii().get(t)
    if x and (date.today() - date.fromisoformat(x["data"])).days <= 125:
        return x
    return None


def indicadores(t, classe, setor=None):
    """Indicadores de um ativo (só os confiáveis), na unidade em que ele é negociado. Balanço das ações: a série de
    demonstrativos do Yahoo (_ind_balanco); FIIs: o informe mensal da CVM. O resumo do Yahoo (.info) só entra se essas
    fontes não responderem."""
    m = sim.metricas_hist(t) or {}
    preco = m.get("preco")
    out = {"dy": m.get("dy_12m"), "giro": m.get("giro_dia"), "ret_12m": m.get("ret_12m")}
    fonte = None
    if classe == "acao":
        _, c, dv, _ = sim._hist.get(t, (0, pd.Series(dtype=float), pd.Series(dtype=float), None))
        b = balanco(t)
        ind = _ind_balanco(t, b, preco, setor, c if c is not None else pd.Series(dtype=float), dv, sim.ultimo_preco("DOLAR")) if b else None
        if ind is not None:
            out.update(ind)
            fonte = "balanço dos últimos 12 meses (Yahoo Finance), calculado pelo app"
    elif classe == "fii" and preco and (vp := vp_fii(t)):
        out["pvp"] = _ok(preco / vp["vp"], 0.1, 5)
        fonte = f"valor patrimonial do informe mensal à CVM de {vp['data'][5:7]}/{vp['data'][:4]}"
    i = {}
    if fonte is None:
        i = info(t)
        _ind_info(t, i, preco, classe, setor, out)
        if i: fonte = "resumo do Yahoo Finance"
    out["fonte_balanco"] = fonte
    return ({k: (round(v, 2) if isinstance(v, float) else v) for k, v in out.items() if v is not None and not isinstance(v, bool) or v is True},
            i.get("longName"), preco)


def _ind_info(t, i, preco, classe, setor, out):
    """Indicadores pelo resumo do Yahoo (.info): o caminho antigo, só quando as outras fontes falham."""
    f = UNIT_ACOES.get(t, 1)
    # valor de mercado: nas units, o "marketCap" do Yahoo mistura ações e units; preço x quantidade de units é o que bate
    vm = (preco * i["sharesOutstanding"] if f > 1 and preco and i.get("sharesOutstanding") else
          i.get("marketCap") if f == 1 else None)
    if vm:
        out["valor_mercado"] = _ok(vm / 1e9, 0, 1e5)
    if classe == "acao" and preco:
        # P/L: valor de mercado / lucro da empresa, conferido com preço / lucro por ação. Se as duas contas não
        # baterem (comum nas units no Yahoo), o P/L fica escondido em vez de aparecer errado.
        lucro, eps, bv = i.get("netIncomeToCommon"), i.get("trailingEps"), i.get("bookValue")
        pl1 = vm / lucro if vm and lucro and lucro > 0 else None
        outros = [preco / (eps * k) for k in {1, f}] if eps and eps > 0 else []
        if pl1 and outros:
            out["pl"] = _ok(pl1, 0, 200) if any(abs(pl1 / c - 1) <= 0.3 for c in outros) else None
            out["pl_inconsistente"] = out["pl"] is None
        elif pl1:
            out["pl"] = _ok(pl1, 0, 200)
        elif outros and f == 1:
            out["pl"] = _ok(outros[0], 0, 200)
        out["prejuizo"] = bool((lucro is not None and lucro < 0) or (lucro is None and eps is not None and eps < 0))
        if bv:  # patrimônio por ação já vem na unidade negociada (conferido com o P/VP do próprio Yahoo)
            out["pvp"] = _ok(preco / bv, 0, 50)
        out["roe"] = _ok((i.get("returnOnEquity") or np.nan) * 100, -100, 150)
        out["margem"] = _ok((i.get("profitMargins") or np.nan) * 100, -200, 100)
        out["payout"] = _ok((i.get("payoutRatio") or np.nan) * 100, 0, 500)
        out["cresc_receita"] = _ok((i.get("revenueGrowth") or np.nan) * 100, -95, 500)
        if setor not in FINANCEIRAS:
            ebitda = i.get("ebitda")
            if ebitda and ebitda > 0 and i.get("totalDebt") is not None:
                out["div_ebitda"] = _ok((i["totalDebt"] - (i.get("totalCash") or 0)) / ebitda, -10, 20)
            out["margem_ebitda"] = _ok((i.get("ebitdaMargins") or np.nan) * 100, 0, 100)
    elif classe == "fii" and preco:
        bv = i.get("bookValue")
        if bv:
            out["pvp"] = _ok(preco / bv, 0.1, 5)


def _medianas(linhas, chave_grupo):
    grupos = {}
    for l in linhas:
        grupos.setdefault(l[chave_grupo], []).append(l)
    out = {}
    for g, ls in grupos.items():
        out[g] = {}
        for k in FORMATO:
            vals = [l["ind"][k] for l in ls if l["ind"].get(k) is not None]
            if len(vals) >= 3:
                out[g][k] = round(statistics.median(vals), 2)
    return out


def ranking(universo, setores, etfs, classe):
    """Indicadores de todos os ativos da lista de uma classe (ações sem ETFs, ou FIIs)."""
    cods = [a for a, (c, _, _) in universo.items() if c == classe and a not in etfs]
    sim.baixar(cods)
    with ThreadPoolExecutor(8) as ex:
        res = dict(zip(cods, ex.map(lambda a: indicadores(a, classe, setores.get(a)), cods)))
    linhas = [{"ticker": a, "nome": universo[a][1], "setor": setores.get(a) or "Outros", "preco": res[a][2], "ind": res[a][0]}
              for a in cods if res[a][2]]
    med_setor, med_classe = _medianas(linhas, "setor"), _medianas([{**l, "g": classe} for l in linhas], "g").get(classe, {})
    return {"classe": classe, "linhas": linhas, "medianas_setor": med_setor, "mediana_classe": med_classe,
            "colunas": [k for k in ORDEM[classe] if k not in ("dy_5a", "cresc_div")], "rotulos": ROTULO, "formatos": FORMATO,
            "atualizado": time.time()}


def ficha(t, classe, setor, rank=None):
    """Tudo de um ativo: indicadores com a mediana do setor e explicação, e os proventos por ano."""
    ind, nome, preco = indicadores(t, classe, setor)
    prov = proventos_anuais(t, fii=classe == "fii")
    ind["dy_5a"], ind["cresc_div"] = prov["dy_5a"], prov["cresc_div"]
    med, base = {}, None
    if rank:
        if setor and rank["medianas_setor"].get(setor) and sum(1 for l in rank["linhas"] if l["setor"] == setor) >= 3:
            med, base = rank["medianas_setor"][setor], f"setor {setor.lower()}"
        else:
            med, base = rank["mediana_classe"], "ações da lista" if classe == "acao" else "FIIs da lista"
    lista = []
    for k in ORDEM.get(classe, []):
        if ind.get(k) is None:
            continue
        lista.append({"chave": k, "rotulo": ROTULO[k], "valor": ind[k], "formato": FORMATO[k], "ajuda": AJUDA[k],
                      "referencia": med.get(k)})
    return {"ticker": t, "nome": nome, "classe": classe, "setor": setor, "preco": preco, "indicadores": lista,
            "prejuizo": bool(ind.get("prejuizo")), "pl_inconsistente": bool(ind.get("pl_inconsistente")),
            "comparado_com": base, "proventos": prov,
            "fonte": "Cotações e proventos: Yahoo Finance, calculados pelo app. " + (
                f"Indicadores de balanço: {ind['fonte_balanco']}." if ind.get("fonte_balanco") else
                "Indicadores de balanço: nenhuma fonte respondeu agora; aparecem só os que saem das cotações.")}
