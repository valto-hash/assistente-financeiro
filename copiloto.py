"""O que os outros apps não fazem juntos: previsão do saldo da conta dia a dia (com "quanto dá para gastar por dia até o
salário"), conferência do saldo com o banco (achando a diferença) e respostas às perguntas da pessoa sobre o dinheiro
dela, com cada número conferido nos dados dela.

Tudo aqui é conta com o que a pessoa registrou no app; nada é promessa. Funciona sem IA (respostas pelas regras)."""
import calendar
import re
import statistics
import time
from datetime import date, timedelta

import armazem
import contas as cmod
import gastos as gmod
import checagem

# categorias que normalmente são contas fixas (já entram pelas contas do mês) ou não são gasto de verdade
FORA_DO_DIA_A_DIA = set(gmod.FORA_DOS_GASTOS) | {"Moradia", "Contas da casa"}
DIAS_PREVISAO = 45


def _brl(v, casas=2):
    s = f"{abs(v):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if v < 0 else "") + "R$ " + s


def _dia(d):
    return d.strftime("%d/%m")


def _mais_meses(d, n):
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


# ---------------------------------------------------------------- saldo da conta

def saldo_base(uid):
    d = armazem.ler("saldo_conta", uid)
    return (d["dados"] if d else None) or None


def _movimento_desde(itens, desde, ate, ts=None):
    """Lançamentos que mexem na conta (não as compras no cartão: essas saem quando a fatura é paga). No dia do saldo
    informado, contam só os lançados depois dele."""
    dep = lambda x: desde < x["data"] or (x["data"] == desde and ts is not None and x.get("criado", 0) > ts)
    return round(sum(x["valor"] for x in itens if x["data"] <= ate and dep(x) and not x.get("cartao")), 2)


def saldo_atual(uid, hoje=None):
    hoje = hoje or date.today()
    b = saldo_base(uid)
    if not b:
        return None
    itens = gmod.ler(uid)["itens"]
    return round(b["valor"] + _movimento_desde(itens, b["data"], hoje.isoformat(), b.get("conferido")), 2)


def gasto_diario(itens, hoje):
    """Média por dia dos gastos do dia a dia (débito, Pix, dinheiro) nos últimos 90 dias, sem contas fixas, sem cartão e
    sem parcelas (essas entram na previsão no dia de cada uma)."""
    ini = hoje - timedelta(days=90)
    xs = [x for x in itens if x["valor"] < 0 and not x.get("cartao") and not x.get("parcela")
          and x.get("categoria") not in FORA_DO_DIA_A_DIA and ini.isoformat() < x["data"] <= hoje.isoformat()]
    if not xs:
        return 0.0, 0
    primeiro = min(date.fromisoformat(x["data"]) for x in xs)
    dias = max((hoje - primeiro).days + 1, 14)  # menos de 2 semanas de histórico: divide por 14 para não exagerar
    return round(-sum(x["valor"] for x in xs) / dias, 2), dias


def previsao(uid, orc, contas_itens, hoje=None, dias=DIAS_PREVISAO):
    """Saldo previsto dia a dia: salário no dia de costume, contas do mês ainda não pagas, faturas dos cartões e a média
    dos gastos do dia a dia. Devolve também quanto dá para gastar por dia até o próximo salário sem ficar no vermelho."""
    hoje = hoje or date.today()
    atual = saldo_atual(uid, hoje)
    g = gmod.ler(uid)
    media, base_dias = gasto_diario(g["itens"], hoje)
    eventos = {}

    def ev(d, desc, valor, tipo):
        if hoje < d <= hoje + timedelta(days=dias) and valor:
            eventos.setdefault(d, []).append({"descricao": desc, "valor": round(valor, 2), "tipo": tipo})

    renda, dia_renda = orc.get("renda_mensal") or 0, orc.get("dia_renda") or 0
    prox_salario = None
    if renda and dia_renda:
        for k in range(0, 3):
            m = _mais_meses(date(hoje.year, hoje.month, 1), k)
            d = date(m.year, m.month, min(dia_renda, calendar.monthrange(m.year, m.month)[1]))
            if d > hoje:
                ev(d, "Salário (renda informada)", renda, "renda")
                prox_salario = prox_salario or d
    contas_cartao = {}
    for it in contas_itens:
        for k in range(0, 3):
            m = _mais_meses(date(hoje.year, hoje.month, 1), k)
            ym = m.strftime("%Y-%m")
            if it.get("recorrente"):
                if ym < (it.get("criado") or "0000-00"):
                    continue
                d = date(m.year, m.month, min(int(it.get("dia") or 1), calendar.monthrange(m.year, m.month)[1]))
            else:
                v = it.get("vencimento") or ""
                if v[:7] != ym:
                    continue
                d = date.fromisoformat(v[:10])
            if (it.get("pagamentos") or {}).get(ym):
                continue
            if d <= hoje:
                if (hoje - d).days > 5:
                    continue  # vencida há mais de 5 dias sem "Paguei": o app supõe que já foi paga
                d = hoje + timedelta(days=1)  # vencida há poucos dias e não marcada como paga: conta como a pagar amanhã
            if it.get("categoria") == "Cartão de crédito":
                contas_cartao.setdefault(ym, []).append((d, it.get("nome") or "Fatura do cartão", -float(it.get("valor") or 0)))
            else:
                ev(d, it.get("nome") or "Conta", -float(it.get("valor") or 0), "conta")
    for x in g["itens"]:  # lançados com data futura fora do cartão (parcelas de carnê, "vou pagar dia 20"): saem no dia deles
        if not x.get("cartao") and x["data"] > hoje.isoformat():
            ev(date.fromisoformat(x["data"]), x["descricao"], x["valor"], "parcela" if x.get("parcela") else "lancamento")
    fat_mes = {}
    for c in gmod.faturas(uid, hoje):
        for f in c["faturas"]:
            if f.get("vencimento") and f["total"] > 0:
                fat_mes.setdefault(f["vencimento"][:7], []).append((date.fromisoformat(f["vencimento"]), f"Fatura {c['nome']}", -f["total"]))
    # a mesma fatura pode estar nas contas do mês (boleto ou PDF da fatura) e no cartão cadastrado: no mesmo mês, conta só
    # o maior dos dois grupos, para não tirar a fatura duas vezes do saldo
    for ym in set(contas_cartao) | set(fat_mes):
        a, b = contas_cartao.get(ym, []), fat_mes.get(ym, [])
        for d, desc, v in (a if -sum(x[2] for x in a) > -sum(x[2] for x in b) else b):
            ev(d, desc, v, "fatura")
    serie, s, sem_var = [], atual if atual is not None else 0.0, atual if atual is not None else 0.0
    menor = None
    for k in range(1, dias + 1):
        d = hoje + timedelta(days=k)
        do_dia = eventos.get(d, [])
        fixo = sum(e["valor"] for e in do_dia)
        s += fixo - media
        sem_var += fixo
        serie.append({"data": d.isoformat(), "saldo": round(s, 2), "sem_dia_a_dia": round(sem_var, 2), "eventos": do_dia})
        if menor is None or s < menor["saldo"]:
            menor = {"data": d.isoformat(), "saldo": round(s, 2)}
    # quanto dá para gastar por dia até o próximo salário: o menor (saldo sem o dia a dia / dias até lá)
    livre = None
    if atual is not None:
        ate = prox_salario or (hoje + timedelta(days=30))
        cands = [p["sem_dia_a_dia"] / k for k, p in enumerate(serie, 1) if date.fromisoformat(p["data"]) < ate]
        livre = round(max(min(cands), 0), 2) if cands else round(max(atual, 0), 2)  # salário amanhã: o saldo de hoje
    negativo = next((p for p in serie if p["saldo"] < 0), None) if atual is not None else None
    prox = [{"data": d.isoformat(), **e} for d in sorted(eventos) for e in eventos[d]][:12]
    return {"saldo_atual": atual, "base": saldo_base(uid), "gasto_por_dia": media, "dias_de_historico": base_dias,
            "proximo_salario": prox_salario.isoformat() if prox_salario else None, "pode_gastar_por_dia": livre,
            "menor": menor if atual is not None else None, "fica_negativo": negativo, "serie": serie, "proximos": prox,
            "tem_renda": bool(renda and dia_renda),
            "aviso": "Previsão com o que está no app: renda informada, contas do mês, faturas dos cartões, parcelas e lançamentos "
                     "com data futura e a média dos seus "
                     "gastos do dia a dia nos últimos 90 dias. Contas vencidas há mais de 5 dias sem \"Paguei\" contam como pagas. "
                     "Gastos fora do comum mudam a conta."}


def conferir(uid, valor_banco, hoje=None):
    """A pessoa diz o saldo que o banco mostra agora. Compara com o que o app esperava, aponta prováveis causas da
    diferença e passa a contar a partir do saldo real."""
    hoje = hoje or date.today()
    if not -1e9 < valor_banco < 1e9:
        raise ValueError("Saldo inválido.")
    b = saldo_base(uid)
    out = {"anterior": b, "esperado": None, "diferenca": None, "pistas": []}
    if b:
        esperado = saldo_atual(uid, hoje)
        dif = round(valor_banco - esperado, 2)
        out.update(esperado=esperado, diferenca=dif)
        itens = [x for x in gmod.ler(uid)["itens"] if b["data"] < x["data"] <= hoje.isoformat() and not x.get("cartao")]
        vistos = {}
        for x in itens:  # o mesmo valor, com descrição parecida, em até 2 dias: provável lançamento repetido
            k = (x["valor"], cmod._chave(x["descricao"])[:12])
            for y in vistos.get(k, []):
                if abs((date.fromisoformat(x["data"]) - date.fromisoformat(y["data"])).days) <= 2:
                    out["pistas"].append({"tipo": "repetido", "texto": f"{x['descricao']} de {_brl(-x['valor'] if x['valor'] < 0 else x['valor'])} "
                                                                       f"aparece duas vezes ({_dia(date.fromisoformat(y['data']))} e {_dia(date.fromisoformat(x['data']))}). Se foi um só, apague um.",
                                          "ids": [y["id"], x["id"]], "efeito": -x["valor"]})
            vistos.setdefault(k, []).append(x)
        if abs(dif) >= 0.01:
            iguais = [x for x in itens if abs(abs(x["valor"]) - abs(dif)) < 0.01]
            for x in iguais[:2]:
                out["pistas"].append({"tipo": "valor_igual", "texto": f"A diferença é igual a {x['descricao']} ({_dia(date.fromisoformat(x['data']))}): "
                                                                      "confira se ele já saiu ou entrou mesmo na conta.", "ids": [x["id"]]})
            if dif < 0:
                out["pistas"].append({"tipo": "faltando", "texto": f"Saiu {_brl(-dif)} a mais do que o app sabe: pode ser um gasto não lançado "
                                                                   "(tarifa, Pix, saque, débito automático)."})
            else:
                out["pistas"].append({"tipo": "faltando", "texto": f"Entrou {_brl(dif)} a mais do que o app sabe: pode ser uma receita não lançada "
                                                                   "(Pix recebido, rendimento, estorno)."})
    armazem.gravar("saldo_conta", uid, {"valor": round(valor_banco, 2), "data": hoje.isoformat(), "conferido": time.time()})
    return out


# ---------------------------------------------------------------- perguntas sobre o próprio dinheiro

def _mes_nome(ym):
    return ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
            "novembro", "dezembro"][int(ym[5:7]) - 1]


_TIPOS_RF = {"selic": "Tesouro Selic", "ipca": "Tesouro IPCA+", "prefixado": "Tesouro Prefixado", "cdb": "CDB", "lci": "LCI",
             "lca": "LCA", "poupanca": "poupança", "porquinho": "Porquinho do Inter"}


def responder_regras(pergunta, ctx):
    """Respostas pelas regras, sempre a partir dos números do contexto. Devolve (texto, assunto) ou (None, None)."""
    p = cmod.sem_acento(pergunta).lower()
    g, prev, orc, ir, fat, cont = (ctx.get(k) or {} for k in ("gastos", "previsao", "orcamento", "imposto", "cartoes", "contas"))
    cats = {cmod.sem_acento(c["categoria"]).lower(): c for c in g.get("categorias", [])}
    alvo_cat = next((c for k, c in cats.items() if k.split()[0] in p), None)
    if re.search(r"\brend(e|em|er|endo|imento|imentos)\b", p):
        rfs = ctx.get("renda_fixa") or []
        if not rfs:
            return ("Registre seus títulos de renda fixa em Meus ativos (saldo e taxa) para o app calcular quanto rendem. "
                    "Para ações e FIIs, a rentabilidade está na aba Resumo."), "rendimento"
        tipos = [w for w in _TIPOS_RF if re.search(r"\b" + w, p)]  # perguntou de um tipo de título?
        xs = [x for x in rfs if any(re.search(r"\b" + w, cmod.sem_acento(x["nome"]).lower()) for w in tipos)] if tipos else rfs
        if not xs:
            return (f"Não há {_TIPOS_RF[tipos[0]]} em Meus ativos. Registre o saldo e a taxa lá para o app calcular quanto rende."), "rendimento"
        xs = [x for x in xs if x.get("rend_mes")]
        if not xs:
            return "Informe a taxa dos seus títulos em Meus ativos para o app calcular quanto rendem.", "rendimento"
        partes = [f"{re.sub(r'\s*\(.*?\)', '', x['nome'])}: {_brl(x['saldo'])} a {str(x['taxa']).replace('.', ',')}% ao ano rendem cerca de "
                  f"{_brl(x['rend_mes'])} por mês" + (" (sem IR)" if x.get("isento") else "") for x in xs[:6]]
        t = "; ".join(partes) + "."
        if len(xs) > 1:  # com todos os títulos, a soma é a renda_fixa_por_mes do contexto (a IA pode citá-la)
            t += f" Somando, cerca de {_brl(round(sum(x['rend_mes'] for x in xs), 2))} por mês."
        if not all(x.get("isento") for x in xs):
            t += " Valores antes do IR (e do IOF, se resgatar em menos de 30 dias)."
        return t, "rendimento"
    papel = re.search(r"\b([a-z]{4}\d{1,2})\b", p)
    if re.search(r"\bvend|\bcompr|vale a pena|devo\b|segur|manter|\bmant", p) and (papel or re.search(r"\bacao\b|\bacoes\b|\bfii", p)):
        cod = papel.group(1).upper() if papel else None
        t = ("O app não decide comprar ou vender um papel olhando só para ele: quem decide é a carteira recomendada para o seu perfil, "
             "testada com dados reais desde 2013. Na aba Investir ela mostra, ativo por ativo, o que manter, comprar ou vender, "
             "já com o imposto da venda.")
        tem = next((x for x in ctx.get("posicoes") or [] if cod and x["ticker"] == cod), None)
        if tem and tem.get("qtd"):
            q = float(tem["qtd"])
            q = f"{q:,.0f}".replace(",", ".") if q == int(q) else f"{q:.4f}".rstrip("0").replace(".", ",")
            t += f" Pelo que você registrou, você tem {q} cotas de {cod}" + (f", com preço médio de {_brl(tem['pm'])}." if tem.get("pm") else ".")
        return t, "carteira"
    if re.search(r"posso gastar|da pra gastar|da para gastar|sobra|vai faltar|vermelho|negativ|saldo", p):
        if prev.get("saldo_atual") is None:
            return ("Para prever o saldo, informe quanto tem hoje na conta (aba Contas, Previsão do saldo). "
                    "Com isso o app soma o salário, as contas, as faturas e o seu ritmo de gastos."), "saldo"
        t = f"Hoje a conta deve ter {_brl(prev['saldo_atual'])}."
        if prev.get("pode_gastar_por_dia") is not None:
            ate = f" até o salário de {_dia(date.fromisoformat(prev['proximo_salario']))}" if prev.get("proximo_salario") else " nos próximos 30 dias"
            t += f" Dá para gastar até {_brl(prev['pode_gastar_por_dia'])} por dia{ate} sem ficar no vermelho, já pagando as contas e as faturas."
        if prev.get("fica_negativo"):
            n = prev["fica_negativo"]
            t += f" No ritmo de hoje ({_brl(prev['gasto_por_dia'])} por dia), a conta fica negativa em {_dia(date.fromisoformat(n['data']))}."
        elif prev.get("menor"):
            t += f" O menor saldo previsto é {_brl(prev['menor']['saldo'])}, em {_dia(date.fromisoformat(prev['menor']['data']))}."
        return t, "saldo"
    if re.search(r"fatura|cartao", p):
        if not fat:
            return "Você não tem cartão cadastrado. Cadastre na aba Contas para ver a fatura e as parcelas.", "cartao"
        partes = []
        for c in fat:
            at = next((f for f in c["faturas"] if f["mes"] == c["fatura_atual"]), None)
            fe = next((f for f in c["faturas"] if f.get("situacao") == "fechada"), None)
            futuras = round(sum(f["total"] for f in c["faturas"] if f["mes"] > c["fatura_atual"]), 2)
            partes.append(f"{c['nome']}: "
                          + (f"fatura de {_mes_nome(fe['mes'])} já fechada em {_brl(fe['total'])}, vence {_dia(date.fromisoformat(fe['vencimento']))}; "
                             if fe else "")
                          + f"fatura de {_mes_nome(c['fatura_atual'])} em {_brl(at['total'] if at else 0)}"
                          + (f", vence {_dia(date.fromisoformat(at['vencimento']))}" if at and at.get("vencimento") else "")
                          + (f"; parcelas já compradas para os próximos meses: {_brl(futuras)}" if futuras else ""))
        return ". ".join(partes) + ".", "cartao"
    if re.search(r"imposto|tribut|darf|\bir\b|receita federal|isen|ipva|iptu|itbi|itcmd|\bicms\b", p):
        todos = ctx.get("impostos") or {}
        qual = ("itbi" if re.search(r"itbi|comprar? (um |uma |de )?(imovel|casa|apartamento)", p) else "itcmd" if re.search(r"itcmd|heranca|doacao", p)
                else "icms" if re.search(r"\bicms\b", p) else "ipva" if re.search(r"ipva", p) and re.search(r"aliquota|meu estado|quanto (e|cobra)", p) else None)
        if qual:  # quanto o estado e a cidade da pessoa cobram
            o = todos.get("onde_mora")
            if not o:
                return "Isso muda conforme o estado e a cidade. Escolha onde você mora em Contas, na parte Impostos, e eu respondo com a alíquota de lá.", "imposto"
            x = next(a for a in o["aliquotas"] if a["id"] == qual)
            onde = o["uf"] if qual != "itbi" else f"{o['cidade']}, {o['uf']}"
            conf = {"lei": "", "fontes": "", "faixa": " Há mais de um valor: confira no site oficial."}.get(x["selo"], " Confirme no site da prefeitura.")
            return f"{x['nome']} em {onde}: {x['valor']}. {x['texto'].strip()}{conf} Dá para fazer a conta em Contas, na parte Impostos.", "imposto"
        if re.search(r"por ano|no ano|ao ano|por mes|no total|ao todo|tudo|todos|embutid|quanto (eu )?(ja )?(pago|gasto|paguei)|carga", p) and todos.get("linhas"):
            certas = [x for x in todos["linhas"] if x["valor"] > 0 and x["selo"] != "estimado"]
            prev = [x for x in todos["linhas"] if x["valor"] > 0 and x["selo"] == "estimado"]
            maiores = lambda ls: "; ".join(f"{x['nome']} {_brl(x['valor'])}" for x in sorted(ls, key=lambda x: -x["valor"])[:4]) + "."
            t = (f"Com valor exato, você paga {_brl(todos['total_ano'])} de imposto por ano ({_brl(todos['total_mes'])} por mês, na média). Os maiores: {maiores(certas)}"
                 if certas else "Ainda não há nenhum imposto com valor confirmado.")
            if prev:
                t += f" Fora dessa soma, por ser previsão: {maiores(prev)}"
            return t + (" Ainda falta: " + " ".join(todos["falta"]) if todos.get("falta") else "") + " Veja a conta de cada um em Contas, na parte Impostos.", "imposto"
        prox = [x for x in todos.get("proximos") or [] if not x["nome"].startswith("DARF das vendas")]  # esses DARFs saem logo abaixo
        bem = next((n for n in ("ipva", "iptu") if n in p), None)
        if bem:
            prox = [x for x in prox if bem in x["nome"].lower()]
            if not prox:
                linhas = [x for x in todos.get("linhas") or [] if bem in x["nome"].lower()]
                return (("; ".join(f"{x['nome']}: {_brl(x['valor'])} no ano" + (" (previsão, até você informar o boleto)" if x["selo"] == "estimado" else "") for x in linhas) + ". Informe o vencimento em Contas, na parte Impostos, para o app lembrar.") if linhas else
                        f"Cadastre {'o carro ou a moto' if bem == 'ipva' else 'a casa'} em Contas, na parte Impostos, para o app calcular o {bem.upper()}."), "imposto"
        pagar = ("A vencer: " + "; ".join(f"{x['nome']} {_brl(x['valor'])}{' (previsão)' if x.get('previsto') else ''} em {date.fromisoformat(x['data']).strftime('%d/%m/%Y')}" for x in prox[:4]) + ".") if prox else ""
        if bem:
            return pagar, "imposto"
        if not ir and not prox:
            return "Ainda não há nada para calcular. Em Contas, na parte Impostos, informe o salário, o carro e a casa; as vendas de ações entram sozinhas.", "imposto"
        t = [pagar] if pagar else []
        for m in ir.get("a_pagar", []):
            t.append(f"Há um DARF de {_brl(m['darf'])} pelas vendas de {_mes_nome(m['mes'])}, a pagar até {date.fromisoformat(m['vencimento']).strftime('%d/%m/%Y')}.")
        pl = ir.get("plano") or {}
        if pl.get("folga_isencao") is not None:
            t.append(f"Neste mês você vendeu {_brl(pl['vendas_acoes_mes'])} em ações; ainda dá para vender {_brl(pl['folga_isencao'])} sem imposto sobre o lucro das ações.")
        if not t:
            t.append("Nenhum DARF a pagar pelas operações que o app conhece.")
        if not re.search(r"vend", p) and not any(re.match("IPVA|IPTU", x["nome"]) for x in todos.get("linhas") or []):
            t.append("Se tiver carro, moto ou casa, cadastre em Contas, na parte Impostos, para o app calcular e lembrar do IPVA e do IPTU.")
        return " ".join(t), "imposto"
    if re.search(r"conta|boleto|venc|pagar", p) and cont:
        t = "; ".join(f"{c['nome']} {_brl(c['valor'])} em {_dia(date.fromisoformat(c['data']))}" for c in cont[:6])
        return f"Contas a vencer nos próximos dias: {t}.", "contas"
    if re.search(r"reserva|emergencia", p):
        alvo = orc.get("reserva_alvo") or 0
        if not alvo:
            return "Cadastre suas contas mensais e a renda (aba Contas) para o app calcular o tamanho da sua reserva.", "reserva"
        tem = ctx.get("liquidez") or 0
        return (f"Sua reserva ideal é {_brl(alvo)} ({orc.get('reserva_meses')} meses das contas mensais). "
                + (f"Você tem {_brl(tem)} em aplicações de resgate rápido: " + ("está completa." if tem >= alvo else f"faltam {_brl(alvo - tem)}.")
                   if tem else "Registre seus investimentos de resgate rápido (Tesouro Selic, CDB de liquidez diária) para o app conferir.")), "reserva"
    if re.search(r"gast|despesa|onde foi|para onde", p):
        if not g.get("tem_dados"):
            return "Ainda não há gastos lançados. Use Lançar rápido na aba Contas: “gastei 30 no almoço”.", "gastos"
        mes = _mes_nome(g["mes"])
        sem_gasto = next((n for n in gmod.DESPESAS if cmod.sem_acento(n).lower().split()[0] in p), None)
        if not alvo_cat and sem_gasto:  # perguntou de uma categoria sem nada lançado no mês: diz isso, não o total geral
            return f"Em {mes}, nada lançado em {sem_gasto} até agora.", "gastos"
        if alvo_cat:
            c = alvo_cat
            t = f"Em {mes}, {c['categoria']}: {_brl(c['valor'])}"
            if c.get("limite"):
                t += f", {c['usado']:.0f}% do limite de {_brl(c['limite'])}"
            if c.get("media_3m"):
                t += f" (média dos 3 meses anteriores: {_brl(c['media_3m'])})"
            return t + ".", "gastos"
        top = ", ".join(f"{c['categoria']} {_brl(c['valor'])}" for c in sorted(g["categorias"], key=lambda c: -c["valor"])[:3])
        return f"Em {mes} você gastou {_brl(g['gastos'])} e entrou {_brl(g['receitas'])}. As maiores categorias: {top}.", "gastos"
    if re.search(r"investi|carteira|patrimonio|aplicad", p) and ctx.get("carteira_custo"):
        return (f"Pelo que você registrou, há {_brl(ctx['carteira_custo'])} aplicados (pelo preço médio de compra e pelo saldo da renda fixa). "
                "O valor de hoje e a rentabilidade estão na aba Resumo."), "carteira"
    return None, None


SUGESTOES = ["Quanto posso gastar por dia até o salário?", "Quanto gastei com mercado este mês?", "Quanto está a fatura do cartão?",
             "Tenho imposto para pagar?", "Quanto pago de imposto por ano?", "Minha reserva de emergência está completa?", "Quais contas vencem esta semana?"]


def responder(pergunta, ctx, ask_json=None):
    """Com IA (se houver), a resposta é escrita por ela e conferida: se citar um número que não está nos dados da pessoa,
    vale a resposta das regras. Sem IA, só as regras."""
    pergunta = " ".join(str(pergunta).split())[:400]
    regra, assunto = responder_regras(pergunta, ctx)
    if ask_json:
        ia = ask_json(
            "Você é o assistente financeiro de um app brasileiro. Responda em português do Brasil, em até 4 frases simples, "
            "a pergunta da pessoa usando SOMENTE os números do JSON 'dados' (que são dela). Não invente números, não faça contas "
            "novas além de somas e diferenças simples, não prometa retorno e não recomende comprar ou vender um ativo específico. "
            "Se os dados não respondem, diga o que ela precisa registrar no app. Valores em reais no formato R$ 1.234,56.",
            {"pergunta": pergunta, "dados": ctx, "resposta_das_regras": regra},
            schema={"type": "object", "properties": {"resposta": {"type": "string"}}, "required": ["resposta"], "additionalProperties": False},
            effort="low", max_tokens=2000)
        txt = (ia or {}).get("resposta", "").strip()
        if txt:
            ruins = checagem.suspeitos(txt, checagem.conhecidos(ctx, regra or ""))
            if not ruins:
                return {"resposta": txt, "fonte": "ia", "conferida": True, "assunto": assunto}
            if regra:
                return {"resposta": regra, "fonte": "regras", "conferida": True, "assunto": assunto,
                        "nota": "A IA citou um número que não está nos seus dados; por isso vale a resposta feita pelas regras."}
    if regra:
        return {"resposta": regra, "fonte": "regras", "conferida": True, "assunto": assunto}
    return {"resposta": "Ainda não sei responder isso. Pergunte sobre saldo, gastos, cartão, contas, imposto, reserva, rendimento da renda fixa ou carteira.",
            "fonte": "regras", "conferida": True, "assunto": None, "sugestoes": SUGESTOES}
