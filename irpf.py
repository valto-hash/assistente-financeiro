"""Imposto de renda do salário e da declaração anual (pessoa física), com as regras de 2026.

Mensal (salário com carteira, ou autônomo e aluguel pelo carnê-leão):
- INSS do empregado: tabela progressiva de 2026 (Portaria Interministerial MPS/MF 13/2026), teto R$ 8.475,55.
- Base do IR: rendimento menos o maior entre as deduções legais (INSS, R$ 189,59 por dependente, pensão alimentícia
  judicial, previdência complementar, livro-caixa) e o desconto simplificado mensal de R$ 607,20.
- Imposto pela tabela progressiva mensal (isenção até R$ 2.428,80) menos a redução da Lei 15.270/2025 (art. 3º-A da
  Lei 9.250): até R$ 312,89 para rendimento tributável de até R$ 5.000 (imposto zero) e R$ 978,62 − 0,133145 × rendimento
  entre R$ 5.000,01 e R$ 7.350. A redução usa o rendimento bruto e nunca passa do imposto da tabela.

Anual (declaração de 2027, sobre o ano de 2026):
- Completa: rendimentos tributáveis menos INSS, R$ 2.275,08 por dependente, saúde (sem limite), educação (até
  R$ 3.561,50 por pessoa), pensão judicial, PGBL (até 12% da renda) e livro-caixa.
- Simplificada: 20% dos rendimentos tributáveis, até R$ 17.640 (art. 10 da Lei 9.250, com a Lei 15.270).
- Imposto pela tabela anual (a mensal vezes 12) menos a redução anual (art. 11-A): até R$ 2.694,15 para até R$ 60 mil
  e R$ 8.429,73 − 0,095575 × rendimento entre R$ 60.000,01 e R$ 88.200. O app mostra os dois modelos e o melhor.

As constantes abaixo são as de 2026 e servem de reserva. No ar, `tabelas.py` lê as páginas do INSS e da Receita todo dia e, se
passarem na conferência, `usar` põe as do ano novo no lugar delas (as contas leem sempre `vigente`).

É estimativa: o valor que vale é o do programa da Receita. 13º salário e férias têm cálculo próprio e o 13º não entra
na declaração anual (é tributado só na fonte).
"""
import math
import re
from datetime import date

import armazem

ANO = 2026
INSS = [(1621.00, 0.075), (2902.84, 0.09), (4354.27, 0.12), (8475.55, 0.14)]
TABELA_MENSAL = [(2428.80, 0.0, 0.0), (2826.65, 0.075, 182.16), (3751.05, 0.15, 394.16), (4664.68, 0.225, 675.49),
                 (math.inf, 0.275, 908.73)]
TABELA_ANUAL = [(29145.60, 0.0, 0.0), (33919.80, 0.075, 2185.92), (45012.60, 0.15, 4729.91), (55976.16, 0.225, 8105.85),
                (math.inf, 0.275, 10904.66)]
SIMPLIFICADO_MES = 607.20
DEPENDENTE_MES = 189.59
DEPENDENTE_ANO = 2275.08
EDUCACAO_LIMITE = 3561.50
SIMPLIFICADO_ANO_PCT, SIMPLIFICADO_ANO_LIMITE = 0.20, 17640.00
PGBL_LIMITE = 0.12
REDUCAO_MES = (5000.00, 312.89, 7350.00, 978.62, 0.133145)
REDUCAO_ANO = (60000.00, 2694.15, 88200.00, 8429.73, 0.095575)
LIMITE_IRPFM = 600000.00
PADRAO = {
    "minimo": INSS[0][0], "minimo_ano": ANO, "inss": INSS, "inss_ano": ANO,
    "mes": {"ano": ANO, "faixas": TABELA_MENSAL, "dependente": DEPENDENTE_MES, "simplificado": SIMPLIFICADO_MES, "reducao": REDUCAO_MES},
    "ano": {"ano": ANO, "faixas": TABELA_ANUAL, "dependente": DEPENDENTE_ANO, "educacao": EDUCACAO_LIMITE,
            "simplificado": SIMPLIFICADO_ANO_LIMITE, "reducao": REDUCAO_ANO}}
_vigente = PADRAO
TIPOS = {"clt": "Salário (CLT)", "autonomo": "Autônomo ou aluguel"}  # autônomo: carnê-leão, sem desconto na fonte
MAX = 1e8

# saúde e educação que costumam deduzir (o resto da categoria, como farmácia e cursos livres, não deduz)
NAO_DEDUZ_SAUDE = re.compile(r"farmac|drogaria|droga raia|drogasil|pague menos|panvel|academia|smart ?fit|suplement", re.I)
DEDUZ_EDUCACAO = re.compile(r"escola|colegio|col[eé]gio|faculdade|universidade|mensalidade|creche|\bp[oó]s\b|t[eé]cnico|ensino", re.I)


def vigente():
    """As tabelas que valem agora: as oficiais lidas por `tabelas.py` ou, sem elas, as constantes daqui."""
    return _vigente


def usar(novas=None):
    """Troca as tabelas de uma vez só (uma conta em andamento nunca mistura metade de cada). Sem argumento, volta às daqui."""
    global _vigente
    _vigente = {**PADRAO, **(novas or {})}


def _num(v, nome, minimo=0.0, maximo=MAX):
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{nome}: informe um número.")
    if not math.isfinite(x) or not (minimo <= x <= maximo):
        raise ValueError(f"{nome}: valor fora do esperado.")
    return round(x, 2)


def _dep(v):
    try:
        n = int(v or 0)
    except (TypeError, ValueError):
        raise ValueError("Dependentes: informe um número inteiro.")
    if not 0 <= n <= 20:
        raise ValueError("Dependentes: entre 0 e 20.")
    return n


def inss_clt(bruto):
    """Contribuição do empregado: cada alíquota vale só sobre a parte do salário dentro da faixa, até o teto."""
    total, anterior = 0.0, 0.0
    for limite, aliq in vigente()["inss"]:
        if bruto <= anterior:
            break
        total += (min(bruto, limite) - anterior) * aliq
        anterior = limite
    return round(total, 2)


def tabela(base, faixas):
    for limite, aliq, deducao in faixas:
        if base <= limite:
            return round(max(base * aliq - deducao, 0.0), 2), aliq
    return 0.0, 0.0


def _reducao(rend, imposto, regra):
    ate, cheia, fim, a, b = regra
    r = cheia if rend <= ate else (a - b * rend if rend <= fim else 0.0)
    return round(min(max(r, 0.0), imposto), 2)


def reducao_mensal(rend, imposto):
    return _reducao(rend, imposto, vigente()["mes"]["reducao"])


def reducao_anual(rend, imposto):
    return _reducao(rend, imposto, vigente()["ano"]["reducao"])


def _pct(x):
    return f"{x * 100:.1f}".replace(".", ",") + "%"


def _brl(x):
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if x < 0 else "") + "R$ " + s


# ---------------------------------------------------------------- mensal

def mensal(bruto, tipo="clt", dependentes=0, pensao=0, previdencia=0, inss_pago=0, livro_caixa=0, hoje=None):
    v = vigente()
    t, ano = v["mes"], (hoje or date.today()).year
    if tipo not in TIPOS:
        raise ValueError("Tipo de renda inválido.")
    bruto = _num(bruto, "Rendimento do mês")
    if bruto <= 0:
        raise ValueError("Informe o rendimento bruto do mês (antes dos descontos).")
    dependentes, pensao = _dep(dependentes), _num(pensao, "Pensão alimentícia")
    previdencia, livro_caixa = _num(previdencia, "Previdência complementar"), _num(livro_caixa, "Livro-caixa")
    inss = inss_clt(bruto) if tipo == "clt" else _num(inss_pago, "INSS pago")
    if tipo == "clt":
        livro_caixa = 0.0
    prev_ded = round(min(previdencia, bruto * PGBL_LIMITE), 2)
    legais = round(inss + dependentes * t["dependente"] + pensao + prev_ded + livro_caixa, 2)
    simplificado = t["simplificado"] > legais
    deducao = max(legais, t["simplificado"])
    base = round(max(bruto - deducao, 0.0), 2)
    imposto_tabela, aliq = tabela(base, t["faixas"])
    red = reducao_mensal(bruto, imposto_tabela)
    ir = round(imposto_tabela - red, 2)
    descontos = round(inss + ir + (pensao + previdencia if tipo == "clt" else 0.0), 2)
    liquido = round(bruto - descontos, 2) if tipo == "clt" else round(bruto - inss - ir, 2)
    if ir == 0 and imposto_tabela > 0:
        resumo = f"Sem imposto: a redução da lei zera os {_brl(imposto_tabela)} que a tabela daria."
    elif ir == 0:
        resumo = "Sem imposto: a base fica dentro da faixa isenta."
    else:
        resumo = (f"Imposto de {_brl(ir)} por mês ({_pct(ir / bruto)} do bruto)."
                  + (f" A redução da lei tirou {_brl(red)}." if red > 0 else ""))
    notas = []
    velhas = [n for n, a in (("do imposto de renda", t["ano"]), ("do INSS", v["inss_ano"])) if a < ano and (tipo == "clt" or n != "do INSS")]
    if velhas:
        notas.append(f"A tabela {' e a '.join(velhas)} de {ano} ainda não chegou ao app: usei a de {min(t['ano'], v['inss_ano'])}. "
                     "O app confere a página oficial todo dia e troca sozinho.")
    if tipo == "autonomo" and ir > 0:
        notas.append("Carnê-leão: gere o DARF (código 0190) no e-CAC ou no app da Receita e pague até o último dia útil "
                     "do mês seguinte. Livro-caixa só vale para quem trabalha por conta própria, com comprovantes.")
    if tipo == "autonomo" and inss == 0:
        notas.append("Autônomo também contribui para o INSS (carnê ou MEI); sem isso não há aposentadoria nem auxílio.")
    if previdencia > prev_ded:
        notas.append("Previdência complementar: só deduz até 12% da renda tributável, e só no PGBL (o VGBL não deduz).")
    notas.append("13º salário e férias têm cálculo próprio na fonte; o 13º não entra na declaração anual.")
    return {"tipo": tipo, "bruto": bruto, "inss": inss, "deducoes_legais": legais, "usa_simplificado": simplificado,
            "deducao_usada": round(deducao, 2), "base": base, "aliquota_faixa": aliq, "imposto_tabela": imposto_tabela,
            "reducao_2026": red, "ir": ir, "aliquota_efetiva": round(ir / bruto, 4), "descontos": descontos,
            "liquido": liquido, "resumo": resumo, "notas": notas}


# ---------------------------------------------------------------- anual

def _modelo(rend, deducao):
    base = round(max(rend - deducao, 0.0), 2)
    imp, aliq = tabela(base, vigente()["ano"]["faixas"])
    red = reducao_anual(rend, imp)
    return {"deducao": round(deducao, 2), "base": base, "imposto_tabela": imp, "reducao_2026": red,
            "devido": round(imp - red, 2), "aliquota_faixa": aliq}


def anual(rendimentos, ir_retido=0, inss=0, dependentes=0, saude=0, educacao=0, pessoas_educacao=1, pensao=0,
          pgbl=0, livro_caixa=0):
    rend = _num(rendimentos, "Rendimentos tributáveis do ano")
    if rend <= 0:
        raise ValueError("Informe os rendimentos tributáveis do ano (salários, aluguéis, trabalho autônomo).")
    ir_retido, inss = _num(ir_retido, "Imposto retido"), _num(inss, "INSS do ano")
    dependentes = _dep(dependentes)
    saude, educacao, pensao = _num(saude, "Saúde"), _num(educacao, "Educação"), _num(pensao, "Pensão alimentícia")
    pgbl, livro_caixa = _num(pgbl, "PGBL"), _num(livro_caixa, "Livro-caixa")
    try:
        pessoas = max(1, min(int(pessoas_educacao or 1), 21))
    except (TypeError, ValueError):
        pessoas = 1
    t = vigente()["ano"]
    edu = round(min(educacao, t["educacao"] * pessoas), 2)
    pg = round(min(pgbl, rend * PGBL_LIMITE), 2)
    itens = {"INSS": inss, "Dependentes": round(dependentes * t["dependente"], 2), "Saúde": saude, "Educação": edu,
             "Pensão alimentícia": pensao, "PGBL": pg, "Livro-caixa": livro_caixa}
    completa = _modelo(rend, sum(itens.values()))
    completa["itens"] = {k: v for k, v in itens.items() if v > 0}
    simplificada = _modelo(rend, min(rend * SIMPLIFICADO_ANO_PCT, t["simplificado"]))
    melhor = "completa" if completa["devido"] < simplificada["devido"] else "simplificada"
    devido = (completa if melhor == "completa" else simplificada)["devido"]
    saldo = round(devido - ir_retido, 2)
    dif = abs(completa["devido"] - simplificada["devido"])
    if saldo > 0.005:
        resumo = f"Imposto a pagar na declaração: {_brl(saldo)} (pode ser em até 8 parcelas, a primeira até o fim do prazo)."
    elif saldo < -0.005:
        resumo = f"Imposto a restituir: {_brl(-saldo)}."
    else:
        resumo = "Nada a pagar nem a restituir: o imposto retido bate com o devido."
    resumo += (f" Melhor modelo: {'completo' if melhor == 'completa' else 'simplificado'}"
               + (f", {_brl(dif)} a menos de imposto." if dif >= 0.01 else " (os dois dão o mesmo valor)."))
    notas = ["Saúde deduz sem limite com recibo ou nota: plano de saúde, médicos, dentistas, psicólogos, fisioterapeutas, "
             "exames e hospitais. Remédios de farmácia não deduzem.",
             f"Educação deduz até {_brl(t['educacao'])} por pessoa, só ensino formal (escola, faculdade, pós, técnico). "
             "Cursos livres, idiomas e material não deduzem.",
             "PGBL só deduz para quem contribui para o INSS ou regime próprio, até 12% da renda tributável."]
    if educacao > edu:
        notas.insert(0, f"Educação passou do limite: valeram {_brl(edu)} de {_brl(educacao)} informados.")
    if rend > LIMITE_IRPFM:
        notas.append("Renda total acima de R$ 600 mil no ano: pode haver imposto mínimo extra "
                     "(até 10%), que considera também dividendos e outros rendimentos isentos.")
    notas.append(f"Valores do ano de {t['ano']} (declaração de {t['ano'] + 1}). É uma estimativa: o que vale é o programa da Receita.")
    return {"ano": t["ano"], "rendimentos": rend, "ir_retido": ir_retido, "completa": completa, "simplificada": simplificada,
            "melhor": melhor, "devido": devido, "saldo": saldo, "resumo": resumo, "notas": notas}


# ---------------------------------------------------------------- dados da pessoa

def ler(uid):
    d = armazem.ler("irpf", uid)
    x = (d["dados"] if d else None) or {}
    x.setdefault("mensal", {})
    x.setdefault("anual", {})
    return x


def salvar(uid, parte, entrada):
    x = ler(uid)
    x[parte] = entrada
    armazem.gravar("irpf", uid, x)


def dos_gastos(itens, ano=None):
    """O que os gastos lançados no app dizem para a declaração: saúde e educação que costumam deduzir, no ano."""
    ano = ano or date.today().year
    saude = saude_nao = edu = edu_nao = 0.0
    for it in itens or []:
        if not str(it.get("data", "")).startswith(str(ano)) or (it.get("valor") or 0) >= 0:
            continue
        v, desc = -float(it["valor"]), str(it.get("descricao", ""))
        if it.get("categoria") == "Saúde":
            if NAO_DEDUZ_SAUDE.search(desc):
                saude_nao += v
            else:
                saude += v
        elif it.get("categoria") == "Educação":
            if DEDUZ_EDUCACAO.search(desc):
                edu += v
            else:
                edu_nao += v
    return {"ano": ano, "saude": round(saude, 2), "saude_nao_deduz": round(saude_nao, 2), "educacao": round(edu, 2),
            "educacao_nao_deduz": round(edu_nao, 2)}
