"""Renda fixa: comparador líquido (depois do IR e da custódia) e vencimentos dos títulos que a pessoa tem.

Regras usadas: IR pela tabela regressiva sobre o rendimento (até 180 dias 22,5%; até 360, 20%; até 720, 17,5%; acima, 15%);
LCI e LCA isentas de IR; custódia da B3 no Tesouro Direto de 0,20% ao ano sobre o valor (o Tesouro Selic é isento até
R$ 10 mil), cobrada sobre o saldo de cada mês; CDB, LCI e LCA sem custódia. Conta em dias úteis (252 por ano).
IOF regressivo nos resgates antes de 30 dias (Decreto 6.306/2007: 96% do rendimento no 1º dia até zero no 30º), cobrado
antes do IR, que incide sobre o que sobra. LCI e LCA pós ou prefixadas têm carência mínima de 6 meses (CMN, desde
agosto de 2025): num prazo menor elas aparecem como indisponíveis. É uma comparação com as taxas informadas, não uma
oferta: as taxas reais dependem do banco e do dia.
"""
from datetime import date

TIPOS = {"cdb": "CDB (% do CDI)", "lci": "LCI/LCA (% do CDI, isenta)", "selic": "Tesouro Selic", "pre": "Prefixado (% ao ano)",
         "ipca": "Tesouro IPCA+ (juro real % ao ano)"}


# IOF sobre o rendimento por dia corrido desde a aplicação (1 a 29); do 30º dia em diante, zero
IOF = [96, 93, 90, 86, 83, 80, 76, 73, 70, 66, 63, 60, 56, 53, 50, 46, 43, 40, 36, 33, 30, 26, 23, 20, 16, 13, 10, 6, 3]
CARENCIA_LCI = 180  # dias: carência mínima de LCI e LCA pós ou prefixadas (6 meses)


def aliquota_ir(dias):
    return 0.225 if dias <= 180 else 0.20 if dias <= 360 else 0.175 if dias <= 720 else 0.15


def aliquota_iof(dias):
    return IOF[dias - 1] / 100 if 1 <= dias < 30 else 0.0


def simular(opcao, valor, dias, cdi, ipca, selic=None):
    """opcao: {tipo, taxa}. Devolve bruto, IR, custódia, líquido e o rendimento líquido ao ano."""
    du = dias * 252 / 365
    anos = du / 252
    tipo, taxa = opcao["tipo"], float(opcao.get("taxa") or 0)
    if tipo in ("cdb", "lci"):
        aa = cdi * taxa / 100
    elif tipo == "selic":
        aa = (selic if selic is not None else cdi + 0.1)
    elif tipo == "pre":
        aa = taxa
    elif tipo == "ipca":
        aa = ((1 + ipca / 100) * (1 + taxa / 100) - 1) * 100
    else:
        raise ValueError("Tipo de renda fixa inválido.")
    bruto = valor * ((1 + aa / 100) ** anos)
    ganho = bruto - valor
    iof = ganho * aliquota_iof(dias)
    ir = 0.0 if tipo == "lci" else (ganho - iof) * aliquota_ir(dias)
    custodia = 0.0
    if tipo in ("selic", "pre", "ipca"):  # 0,20% ao ano sobre o saldo de cada mês (Tesouro Selic: só o que passa de R$ 10 mil)
        n = max(1, round(anos * 12))
        for k in range(n):
            saldo = valor * ((1 + aa / 100) ** (anos * (k + 0.5) / n))
            custodia += (max(saldo - 10000, 0) if tipo == "selic" else saldo) * 0.002 * anos / n
    liquido = bruto - iof - ir - custodia
    liq_aa = ((liquido / valor) ** (1 / anos) - 1) * 100 if anos > 0 else 0.0
    out = {"tipo": tipo, "nome": TIPOS[tipo], "taxa": taxa, "bruto": round(bruto, 2), "iof": round(iof, 2), "ir": round(ir, 2),
           "custodia": round(custodia, 2), "liquido": round(liquido, 2), "liquido_aa": round(liq_aa, 2),
           "aliquota_ir": 0 if tipo == "lci" else aliquota_ir(dias) * 100, "aliquota_iof": round(aliquota_iof(dias) * 100)}
    if tipo == "lci" and dias < CARENCIA_LCI:
        out.update(indisponivel=True, motivo="LCI e LCA têm carência mínima de 6 meses: antes disso não dá para resgatar.")
    return out


def comparar(opcoes, valor, dias, cdi, ipca, selic=None):
    if not (0 < valor <= 1e9) or not (1 <= dias <= 365 * 40):
        raise ValueError("Informe um valor e um prazo válidos.")
    res = [simular(o, valor, dias, cdi, ipca, selic) for o in opcoes[:8]]
    melhor = max((r for r in res if not r.get("indisponivel")), key=lambda r: r["liquido"], default=res[0])
    for r in res:
        r["melhor"] = r is melhor
        # equivale a um CDB de quantos % do CDI (mesmo prazo, mesmo líquido)?
        lo, hi = 0.0, 400.0
        for _ in range(60):
            m = (lo + hi) / 2
            if simular({"tipo": "cdb", "taxa": m}, valor, dias, cdi, ipca, selic)["liquido"] < r["liquido"]:
                lo = m
            else:
                hi = m
        r["equivale_cdb_pct_cdi"] = round((lo + hi) / 2, 1)
    return {"valor": valor, "dias": dias, "cdi": cdi, "ipca": ipca, "opcoes": res, "melhor": melhor["tipo"]}


def vencimentos(pos, hoje=None):
    """Títulos com data de vencimento informada, do mais próximo ao mais distante."""
    hoje = hoje or date.today()
    out = []
    for t, p in pos.items():
        v = (p or {}).get("venc")
        if not v:
            continue
        try:
            d = date.fromisoformat(str(v)[:10])
        except ValueError:
            continue
        dias = (d - hoje).days
        out.append({"ticker": t, "vencimento": d.isoformat(), "dias": dias, "saldo": (p or {}).get("saldo", 0),
                    "situacao": "vencido" if dias < 0 else "vence em até 30 dias" if dias <= 30 else "a vencer",
                    "aliquota_ir_hoje": None})
    return sorted(out, key=lambda x: x["vencimento"])
