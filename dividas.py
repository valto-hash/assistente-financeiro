"""Dívidas e empréstimos: plano para quitar e calculadora "à vista ou parcelado?".

Plano de quitação: todo mês cada dívida rende os juros dela e recebe a parcela mínima; o dinheiro extra (e as parcelas
das dívidas que já acabaram) vai para uma dívida de cada vez. Dois jeitos consagrados:
- avalanche: primeiro a de juros mais altos (é o que menos paga juros no total);
- bola de neve: primeiro a de menor saldo (acaba dívidas mais cedo, o que ajuda a manter o plano).
O app mostra os dois lado a lado, com quanto de juros cada um paga e quando cada dívida acaba. Não é oferta de crédito
nem renegociação: renegociar (Desenrola, feirões de bancos) pode baixar os juros, e aí as contas mudam.

À vista ou parcelado: compara o preço à vista com as parcelas trazidas a valor de hoje pelo rendimento líquido que o
dinheiro teria guardado (CDB de 100% do CDI, já sem IR), e calcula os juros embutidos no parcelado.
"""
import uuid

import armazem
import rendafixa

MAX_MESES = 600
METODOS = {"avalanche": "Avalanche (juros mais altos primeiro)", "bola_de_neve": "Bola de neve (menor saldo primeiro)"}


# ---------------------------------------------------------------- dados

def ler(uid):
    d = armazem.ler("dividas", uid)
    x = (d["dados"] if d else None) or {}
    x.setdefault("itens", [])
    x.setdefault("extra", 0.0)
    return x


def validar(itens, extra):
    out = []
    for it in (itens or [])[:30]:
        nome = " ".join(str(it.get("nome", "")).split())[:60]
        try:
            saldo, juros, parcela = float(it.get("saldo") or 0), float(it.get("juros_mes") or 0), float(it.get("parcela") or 0)
        except (TypeError, ValueError):
            raise ValueError("Saldo, juros e parcela precisam ser números.")
        if not nome:
            raise ValueError("Dê um nome para cada dívida (ex.: cartão, cheque especial, empréstimo).")
        if not (0 < saldo <= 1e8):
            raise ValueError(f"{nome}: informe quanto falta pagar (maior que zero).")
        if not (0 <= juros <= 30):
            raise ValueError(f"{nome}: juros ao mês entre 0% e 30%.")
        if not (0 < parcela <= 1e7):
            raise ValueError(f"{nome}: informe a parcela (ou o mínimo) que você paga por mês.")
        out.append({"id": str(it.get("id") or uuid.uuid4().hex[:10])[:12], "nome": nome, "saldo": round(saldo, 2),
                    "juros_mes": round(juros, 4), "parcela": round(parcela, 2)})
    try:
        extra = round(float(extra or 0), 2)
    except (TypeError, ValueError):
        raise ValueError("O valor extra por mês precisa ser um número.")
    if not (0 <= extra <= 1e7):
        raise ValueError("O valor extra por mês precisa ser zero ou mais.")
    return out, extra


def salvar(uid, itens, extra):
    itens, extra = validar(itens, extra)
    armazem.gravar("dividas", uid, {"itens": itens, "extra": extra})
    return {"itens": itens, "extra": extra}


# ---------------------------------------------------------------- plano de quitação

def simular(itens, extra=0.0, metodo="avalanche"):
    """Mês a mês até zerar tudo (ou até 50 anos). Devolve meses, juros pagos, total pago e o mês em que cada uma acaba."""
    ds = [dict(it) for it in itens]
    if metodo == "avalanche":
        ordem = sorted(range(len(ds)), key=lambda i: (-ds[i]["juros_mes"], ds[i]["saldo"]))
    else:
        ordem = sorted(range(len(ds)), key=lambda i: (ds[i]["saldo"], -ds[i]["juros_mes"]))
    orcamento = sum(d["parcela"] for d in ds) + extra  # o que a pessoa paga por mês, do começo ao fim
    juros_tot = pago_tot = 0.0
    fim = {}
    mes = 0
    while any(d["saldo"] > 0.005 for d in ds) and mes < MAX_MESES:
        mes += 1
        for d in ds:
            if d["saldo"] > 0.005:
                j = d["saldo"] * d["juros_mes"] / 100
                d["saldo"] += j
                juros_tot += j
        livre = orcamento
        for d in ds:  # parcela mínima de cada uma
            if d["saldo"] > 0.005:
                p = min(d["parcela"], d["saldo"], livre)
                d["saldo"] -= p; livre -= p; pago_tot += p
        for i in ordem:  # o que sobra vai para a da vez
            d = ds[i]
            if livre <= 0.005:
                break
            if d["saldo"] > 0.005:
                p = min(d["saldo"], livre)
                d["saldo"] -= p; livre -= p; pago_tot += p
        for i, d in enumerate(ds):
            if d["saldo"] <= 0.005 and i not in fim:
                fim[i] = mes
                d["saldo"] = 0.0
    terminou = all(d["saldo"] <= 0.005 for d in ds)
    return {"metodo": metodo, "nome": METODOS[metodo], "terminou": terminou, "meses": mes if terminou else None,
            "juros": round(juros_tot, 2), "total_pago": round(pago_tot, 2), "por_mes": round(orcamento, 2),
            "ordem": [{"nome": itens[i]["nome"], "mes": fim.get(i)} for i in sorted(range(len(ds)), key=lambda i: (fim.get(i) or 10 ** 6, i))]}


def plano(itens, extra=0.0):
    """Os dois métodos com o extra informado e, para comparar, só as parcelas mínimas."""
    if not itens:
        return None
    av, bn = simular(itens, extra, "avalanche"), simular(itens, extra, "bola_de_neve")
    so_minimo = simular(itens, 0.0, "avalanche")
    melhor = av if (av["terminou"] and (not bn["terminou"] or av["juros"] <= bn["juros"])) else bn
    avisos = []
    nunca = [it["nome"] for it in itens if it["parcela"] <= it["saldo"] * it["juros_mes"] / 100]
    if nunca:
        avisos.append(f"A parcela de {', '.join(nunca)} não cobre nem os juros do mês: só com ela, essa dívida nunca acaba. "
                      "Pagar mais nela ou renegociar é o primeiro passo.")
    caras = [it["nome"] for it in itens if it["juros_mes"] >= 6]
    if caras:
        avisos.append(f"{', '.join(caras)}: juros de 6% ao mês ou mais (rotativo do cartão e cheque especial costumam passar "
                      "disso). Trocar por um empréstimo mais barato (consignado, por exemplo) ou renegociar costuma economizar muito.")
    if not av["terminou"] and not bn["terminou"]:
        avisos.append("Com esse valor por mês as dívidas não acabam em 50 anos. Aumente o valor extra ou renegocie.")
    economia = round(so_minimo["juros"] - melhor["juros"], 2) if so_minimo["terminou"] and melhor["terminou"] else None
    return {"avalanche": av, "bola_de_neve": bn, "so_minimo": so_minimo, "recomendado": melhor["metodo"],
            "economia_vs_minimo": economia, "saldo_total": round(sum(it["saldo"] for it in itens), 2), "avisos": avisos,
            "nota": "Conta feita com os juros e parcelas informados, sem multas, IOF ou seguros. Renegociar pode baixar os juros."}


# ---------------------------------------------------------------- à vista ou parcelado

def taxa_implicita(avista, parcelas, valor_parcela, entrada=0.0, primeira_hoje=False):
    """Juros ao mês embutidos no parcelado (que igualam as parcelas ao preço à vista). None se não há juros a achar."""
    alvo = avista - entrada
    if alvo <= 0:
        return None
    soma = lambda r: sum(valor_parcela / (1 + r) ** (k if not primeira_hoje else k - 1) for k in range(1, parcelas + 1))
    if soma(0.0) <= alvo + 0.005:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(100):
        m = (lo + hi) / 2
        if soma(m) > alvo:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def avista_parcelado(avista, parcelas, valor_parcela, cdi, entrada=0.0, primeira_hoje=False, ipca=4.0):
    if not (0 < avista <= 1e8) or not (1 <= parcelas <= 120) or not (0 < valor_parcela <= 1e8) or not (0 <= entrada < 1e8):
        raise ValueError("Informe o preço à vista, o número de parcelas (1 a 120) e o valor de cada parcela.")
    total = round(entrada + parcelas * valor_parcela, 2)
    dias = max(30 * parcelas, 30)
    liq_aa = rendafixa.simular({"tipo": "cdb", "taxa": 100}, 10000, dias, cdi, ipca)["liquido_aa"]
    r = (1 + liq_aa / 100) ** (1 / 12) - 1  # rendimento líquido ao mês do dinheiro guardado
    vp = entrada + sum(valor_parcela / (1 + r) ** (k if not primeira_hoje else k - 1) for k in range(1, parcelas + 1))
    imp = taxa_implicita(avista, parcelas, valor_parcela, entrada, primeira_hoje)
    dif = round(avista - vp, 2)  # > 0: parcelar e deixar o dinheiro rendendo sai mais barato
    if abs(dif) < max(1.0, avista * 0.002):
        conclusao = "Dá praticamente no mesmo: escolha o que deixa o seu mês mais tranquilo."
    elif dif > 0:
        conclusao = (f"Parcelar sai mais barato: deixando o dinheiro rendendo, as parcelas custam {_brl(vp)} em valor de hoje, "
                     f"{_brl(dif)} a menos que pagar à vista. Vale só se o dinheiro ficar mesmo guardado até a última parcela.")
    else:
        conclusao = (f"À vista sai mais barato: as parcelas custam {_brl(vp)} em valor de hoje, {_brl(-dif)} a mais. "
                     f"O parcelado embute juros de cerca de {f'{imp * 100:.2f}'.replace('.', ',')}% ao mês." if imp else
                     f"À vista sai mais barato: as parcelas custam {_brl(vp)} em valor de hoje, {_brl(-dif)} a mais.")
    return {"avista": round(avista, 2), "total_parcelado": total, "parcelas": parcelas, "valor_parcela": round(valor_parcela, 2),
            "entrada": round(entrada, 2), "desconto_avista_pct": round((1 - avista / total) * 100, 2) if total else 0,
            "rendimento_liquido_mes": round(r * 100, 3), "valor_hoje_das_parcelas": round(vp, 2), "diferenca": dif,
            "juros_embutidos_mes": round(imp * 100, 3) if imp is not None else None,
            "melhor": "parcelado" if dif > max(1.0, avista * 0.002) else "avista" if -dif > max(1.0, avista * 0.002) else "empate",
            "conclusao": conclusao,
            "nota": "O dinheiro guardado rende como um CDB de 100% do CDI (já sem IR). Parcelar só compensa se você não "
                    "gastar esse dinheiro antes das parcelas, e se não houver juros escondidos (taxas, seguro)."}


def _brl(v):
    return ("-" if v < 0 else "") + "R$ " + f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
