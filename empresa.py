"""Versão para empresas (MEI, ME e EPP): caixa da empresa separado do pessoal, contas a receber e a pagar, previsão do
caixa dia a dia, resultado do mês (DRE simplificada), ponto de equilíbrio, impostos do MEI e do Simples Nacional e
pró-labore / retirada de lucros.

Tudo é conta com o que a empresa registrou; não substitui o contador. Os valores da lei (limite do MEI, tabelas do
Simples) ficam em constantes no começo do arquivo: mudou a lei, mude aqui e em testes/test_empresa.py."""
import calendar
import re
import statistics
import time
import uuid
from datetime import date, timedelta

import armazem

# ---------------------------------------------------------------- regras (valores da lei)

LIMITE_MEI = 81000.0            # faturamento por ano-calendário (LC 123/2006, art. 18-A); proporcional no ano de abertura
# LC 238/2026 (21/10/2026): R$ 110 mil em 2027 (transição) e R$ 140 mil a partir de 2028
LIMITES_MEI = {2027: 110000.0, 2028: 140000.0}


def limite_mei(ano):
    """Limite de faturamento do MEI no ano (até 2026, R$ 81 mil)."""
    return next((v for a, v in sorted(LIMITES_MEI.items(), reverse=True) if ano >= a), LIMITE_MEI)
LIMITE_SIMPLES = 4800000.0
EXCESSO_MEI_TOLERADO = 0.20     # até 20% acima: desenquadra a partir do ano seguinte; acima disso, retroage a janeiro
# Simples Nacional (LC 155/2016): faixas de receita bruta dos últimos 12 meses (RBT12), alíquota nominal e parcela a deduzir
FAIXAS = [180000, 360000, 720000, 1800000, 3600000, 4800000]
ANEXOS = {
    "I": {"nome": "Comércio", "aliq": [4.0, 7.3, 9.5, 10.7, 14.3, 19.0], "ded": [0, 5940, 13860, 22500, 87300, 378000]},
    "II": {"nome": "Indústria", "aliq": [4.5, 7.8, 10.0, 11.2, 14.7, 30.0], "ded": [0, 5940, 13860, 22500, 85500, 720000]},
    "III": {"nome": "Serviços (anexo III)", "aliq": [6.0, 11.2, 13.5, 16.0, 21.0, 33.0], "ded": [0, 9360, 17640, 35640, 125640, 648000]},
    "IV": {"nome": "Serviços (anexo IV)", "aliq": [4.5, 9.0, 10.2, 14.0, 22.0, 33.0], "ded": [0, 8100, 12420, 39780, 183780, 828000]},
    "V": {"nome": "Serviços (anexo V)", "aliq": [15.5, 18.0, 19.5, 20.5, 23.0, 30.5], "ded": [0, 4500, 9900, 17100, 62100, 540000]},
}
FATOR_R = 0.28  # anexo V com folha de 28% ou mais da receita (12 meses) passa a pagar pelo anexo III

ENTRADAS = ["Vendas", "Serviços", "Outras receitas", "Aporte dos sócios", "Empréstimo recebido"]
SAIDAS = ["Fornecedores e mercadorias", "Folha de pagamento", "Pró-labore", "Impostos", "Aluguel", "Contas (luz, água, internet)",
          "Marketing", "Sistemas e assinaturas", "Taxas de cartão e bancos", "Frete e entregas", "Contador", "Equipamentos",
          "Empréstimo (parcela)", "Retirada de lucros", "Outras despesas"]
RECEITA = {"Vendas", "Serviços", "Outras receitas"}                 # entra no faturamento (limite do MEI e do Simples)
NAO_OPERACIONAL = {"Aporte dos sócios", "Empréstimo recebido", "Empréstimo (parcela)", "Retirada de lucros", "Equipamentos"}
CUSTO_VARIAVEL = {"Fornecedores e mercadorias", "Taxas de cartão e bancos", "Frete e entregas"}
FIXAS = {"Folha de pagamento", "Pró-labore", "Aluguel", "Contas (luz, água, internet)", "Sistemas e assinaturas", "Contador", "Marketing"}
PALAVRAS = [("Vendas", r"venda|pedido|pix recebido|maquininha|ifood repasse|mercado livre|shopee"), ("Serviços", r"servi[cç]o|consultoria|projeto|nota fiscal|nf "),
            ("Fornecedores e mercadorias", r"fornecedor|mercadoria|estoque|atacad|insumo|mat[eé]ria"), ("Folha de pagamento", r"sal[aá]rio|folha|funcion[aá]rio|f[eé]rias|13"),
            ("Pró-labore", r"pr[oó].?labore"), ("Impostos", r"\bdas\b|simples|imposto|inss|fgts|iss\b|icms|darf"), ("Aluguel", r"aluguel|condom[ií]nio"),
            ("Contas (luz, água, internet)", r"\bluz\b|energia|[aá]gua|internet|telefone|celular"), ("Marketing", r"marketing|an[uú]ncio|ads|instagram|google ads|meta ads"),
            ("Sistemas e assinaturas", r"sistema|software|assinatura|dom[ií]nio|hospedagem"), ("Taxas de cartão e bancos", r"taxa|tarifa|banco|antecipa"),
            ("Frete e entregas", r"frete|correios|entrega|motoboy"), ("Contador", r"contador|contabilidade"), ("Retirada de lucros", r"retirada|distribui[cç][aã]o|lucros")]


def categoria_auto(desc, tipo):
    d = desc.lower()
    for cat, rx in PALAVRAS:
        if re.search(rx, d) and (cat in ENTRADAS) == (tipo == "entrada"):
            return cat
    return "Vendas" if tipo == "entrada" else "Outras despesas"


def _brl(v):
    return ("-" if v < 0 else "") + "R$ " + f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _mais_meses(d, n):
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


# ---------------------------------------------------------------- dados

PERFIL_PADRAO = {"nome": "", "cnpj": "", "regime": "mei", "anexo": "III", "abertura": "", "rbt12_informado": 0.0,
                 "folha_12m_informada": 0.0, "das_mei": 0.0, "socios": 1}


def ler(uid):
    d = armazem.ler("empresa", uid)
    x = (d["dados"] if d else None) or {}
    x.setdefault("perfil", dict(PERFIL_PADRAO))
    x.setdefault("itens", [])
    x.setdefault("saldo", None)
    return x


def _gravar(uid, x):
    armazem.gravar("empresa", uid, x)


def tem_empresa(uid):
    return bool(armazem.ler("empresa", uid))


def salvar_perfil(uid, p):
    x = ler(uid)
    nome = " ".join(str(p.get("nome", "")).split())[:80]
    if not nome:
        raise ValueError("Informe o nome da empresa.")
    regime = p.get("regime") if p.get("regime") in ("mei", "simples", "outro") else "mei"
    anexo = p.get("anexo") if p.get("anexo") in ANEXOS else "III"
    cnpj = re.sub(r"\D", "", str(p.get("cnpj") or ""))[:14]
    if cnpj and len(cnpj) != 14:
        raise ValueError("O CNPJ tem 14 números.")
    ab = str(p.get("abertura") or "")[:10]
    if ab:
        try:
            date.fromisoformat(ab)
        except ValueError:
            raise ValueError("Data de abertura inválida.")
    num = lambda k: max(float(p.get(k) or 0), 0.0)
    x["perfil"] = {**PERFIL_PADRAO, "nome": nome, "cnpj": cnpj, "regime": regime, "anexo": anexo, "abertura": ab,
                   "rbt12_informado": round(min(num("rbt12_informado"), 1e9), 2), "folha_12m_informada": round(min(num("folha_12m_informada"), 1e9), 2),
                   "das_mei": round(min(num("das_mei"), 10000), 2), "socios": max(1, min(int(p.get("socios") or 1), 50))}
    _gravar(uid, x)
    return x["perfil"]


def _valida(m):
    tipo = m.get("tipo")
    if tipo not in ("entrada", "saida"):
        raise ValueError("Tipo deve ser entrada ou saída.")
    desc = " ".join(str(m.get("descricao", "")).split())[:120]
    if not desc:
        raise ValueError("Informe a descrição.")
    try:
        valor = round(abs(float(m.get("valor"))), 2)
    except (TypeError, ValueError):
        raise ValueError("Valor inválido.")
    if not 0 < valor <= 1e9:
        raise ValueError("Valor inválido.")
    try:
        venc = date.fromisoformat(str(m.get("vencimento") or "")[:10])
    except ValueError:
        raise ValueError("Data inválida.")
    pago = m.get("pago_em")
    if pago:
        try:
            pago = date.fromisoformat(str(pago)[:10]).isoformat()
        except ValueError:
            raise ValueError("Data de pagamento inválida.")
    cats = ENTRADAS if tipo == "entrada" else SAIDAS
    cat = m.get("categoria") if m.get("categoria") in cats else categoria_auto(desc, tipo)
    return {"tipo": tipo, "descricao": desc, "valor": valor, "vencimento": venc.isoformat(), "pago_em": pago or None,
            "categoria": cat, "contraparte": " ".join(str(m.get("contraparte") or "").split())[:80]}


def adicionar(uid, m, repetir=1):
    """Um lançamento (já pago/recebido, ou a receber/a pagar). repetir > 1: o mesmo valor todo mês (aluguel, mensalidade)."""
    base = _valida(m)
    if not 1 <= int(repetir) <= 36:
        raise ValueError("Repetir de 1 a 36 meses.")
    x = ler(uid)
    if len(x["itens"]) + repetir > 20000:
        raise ValueError("Limite de lançamentos atingido.")
    grupo = uuid.uuid4().hex[:10] if repetir > 1 else None
    novos = []
    for k in range(int(repetir)):
        it = {**base, "id": uuid.uuid4().hex[:12], "criado": time.time()}
        if k:
            it["vencimento"] = _mais_meses(date.fromisoformat(base["vencimento"]), k).isoformat()
            it["pago_em"] = None
        if grupo:
            it["grupo"], it["parcela"] = grupo, f"{k + 1}/{repetir}"
        novos.append(it)
    x["itens"] += novos
    _gravar(uid, x)
    return novos


def editar(uid, mid, mud):
    x = ler(uid)
    it = next((i for i in x["itens"] if i["id"] == mid), None)
    if not it:
        raise KeyError(mid)
    novo = _valida({**it, **{k: v for k, v in mud.items() if v is not None or k == "pago_em"}})
    it.update(novo)
    _gravar(uid, x)
    return it


def apagar(uid, mid):
    x = ler(uid)
    n = len(x["itens"])
    x["itens"] = [i for i in x["itens"] if i["id"] != mid]
    if len(x["itens"]) == n:
        raise KeyError(mid)
    _gravar(uid, x)


def definir_saldo(uid, valor, hoje=None):
    hoje = hoje or date.today()
    if not -1e10 < valor < 1e10:
        raise ValueError("Saldo inválido.")
    x = ler(uid)
    x["saldo"] = {"valor": round(valor, 2), "data": hoje.isoformat(), "ts": time.time()}
    _gravar(uid, x)


def apagar_tudo(uid):
    armazem.apagar("empresa", uid)


# ---------------------------------------------------------------- contas

def _sinal(i):
    return i["valor"] if i["tipo"] == "entrada" else -i["valor"]


def saldo_atual(x, hoje):
    s = x.get("saldo")
    if not s:
        return None
    # depois do saldo informado: o que foi pago em dias seguintes, ou no mesmo dia mas lançado depois de informar o saldo
    depois = lambda i: s["data"] < i["pago_em"] or (i["pago_em"] == s["data"] and i.get("criado", 0) > s.get("ts", float("inf")))
    return round(s["valor"] + sum(_sinal(i) for i in x["itens"] if i.get("pago_em") and i["pago_em"] <= hoje.isoformat() and depois(i)), 2)


def _realizados(x, ini, fim):
    return [i for i in x["itens"] if i.get("pago_em") and ini <= i["pago_em"] <= fim]


def dre(x, ym):
    """Resultado do mês pelo regime de caixa (o que entrou e saiu de fato)."""
    a, m = int(ym[:4]), int(ym[5:7])
    ini, fim = f"{ym}-01", f"{ym}-{calendar.monthrange(a, m)[1]:02d}"
    its = _realizados(x, ini, fim)
    soma = lambda cats=None, tipo=None: round(sum(i["valor"] for i in its if (cats is None or i["categoria"] in cats) and (tipo is None or i["tipo"] == tipo)), 2)
    receita = soma(RECEITA, "entrada")
    impostos = soma({"Impostos"}, "saida")
    variaveis = soma(CUSTO_VARIAVEL, "saida")
    fixas = soma(FIXAS, "saida")
    outras = soma(set(SAIDAS) - CUSTO_VARIAVEL - FIXAS - NAO_OPERACIONAL - {"Impostos"}, "saida")
    lucro = round(receita - impostos - variaveis - fixas - outras, 2)
    mc = receita - impostos - variaveis
    por_cat = {}
    for i in its:
        por_cat.setdefault((i["tipo"], i["categoria"]), 0.0)
        por_cat[(i["tipo"], i["categoria"])] += i["valor"]
    return {"mes": ym, "receita": receita, "impostos": impostos, "custos_variaveis": variaveis, "despesas_fixas": fixas,
            "outras_despesas": outras, "lucro": lucro, "margem": round(lucro / receita * 100, 1) if receita else None,
            "margem_contribuicao": round(mc / receita * 100, 1) if receita else None,
            "retiradas": soma({"Retirada de lucros", "Pró-labore"}, "saida"), "aportes": soma({"Aporte dos sócios"}, "entrada"),
            "entrou": soma(tipo="entrada"), "saiu": soma(tipo="saida"),
            "categorias": [{"tipo": t, "categoria": c, "valor": round(v, 2)} for (t, c), v in sorted(por_cat.items(), key=lambda kv: -kv[1])]}


def _meses_antes(ym, n):
    a, m = int(ym[:4]), int(ym[5:7])
    out = []
    for k in range(1, n + 1):
        mm = m - k
        aa = a + (mm - 1) // 12
        mm = (mm - 1) % 12 + 1
        out.append(f"{aa}-{mm:02d}")
    return out


def receita_periodo(x, ini, fim):
    return round(sum(i["valor"] for i in _realizados(x, ini, fim) if i["tipo"] == "entrada" and i["categoria"] in RECEITA), 2)


def simples(rbt12, anexo, folha12=0.0):
    """Alíquota efetiva do Simples: (RBT12 x alíquota nominal - parcela a deduzir) / RBT12."""
    usa = anexo
    fr = folha12 / rbt12 if rbt12 > 0 else 0.0
    if anexo == "V" and fr >= FATOR_R:
        usa = "III"
    t = ANEXOS[usa]
    if rbt12 <= 0:
        return {"anexo": usa, "faixa": 1, "aliquota_nominal": t["aliq"][0], "aliquota_efetiva": t["aliq"][0], "fator_r": round(fr * 100, 1)}
    f = next((k for k, lim in enumerate(FAIXAS) if rbt12 <= lim), None)
    if f is None:
        return {"anexo": usa, "faixa": None, "aliquota_nominal": None, "aliquota_efetiva": None, "fator_r": round(fr * 100, 1),
                "acima_do_limite": True}
    ef = (rbt12 * t["aliq"][f] / 100 - t["ded"][f]) / rbt12 * 100
    return {"anexo": usa, "faixa": f + 1, "aliquota_nominal": t["aliq"][f], "aliquota_efetiva": round(ef, 2), "fator_r": round(fr * 100, 1)}


def impostos(x, hoje):
    """MEI: quanto do limite do ano já foi usado e o que acontece se passar. Simples: alíquota efetiva e DAS estimado do mês."""
    p = x["perfil"]
    ym = hoje.strftime("%Y-%m")
    ano_ini = f"{hoje.year}-01-01"
    fat_ano = receita_periodo(x, ano_ini, hoje.isoformat())
    out = {"regime": p["regime"], "faturamento_ano": fat_ano}
    if p["regime"] == "mei":
        limite = limite_mei(hoje.year)
        if p.get("abertura", "")[:4] == str(hoje.year):  # aberta neste ano: limite proporcional aos meses
            meses = 12 - int(p["abertura"][5:7]) + 1
            limite = round(limite_mei(hoje.year) / 12 * meses, 2)
        meses_passados = hoje.month
        ritmo = fat_ano / meses_passados * 12 if meses_passados else 0
        usado = fat_ano / limite * 100 if limite else 0
        out.update(limite=limite, usado_pct=round(usado, 1), falta=round(max(limite - fat_ano, 0), 2), projecao_ano=round(ritmo, 2),
                   das_mensal=p.get("das_mei") or None, limite_tolerado=round(limite * (1 + EXCESSO_MEI_TOLERADO), 2))
        av = []
        if fat_ano > limite * (1 + EXCESSO_MEI_TOLERADO):
            av.append(("bad", f"O faturamento do ano ({_brl(fat_ano)}) passou mais de 20% do limite do MEI. Pela regra, a empresa sai do MEI "
                              "desde janeiro deste ano e paga os impostos do período como ME. Fale com um contador agora."))
        elif fat_ano > limite:
            av.append(("warn", f"O faturamento do ano ({_brl(fat_ano)}) passou o limite de {_brl(limite)}, mas menos de 20%. A empresa sai do MEI "
                               "a partir de janeiro do ano que vem e paga um DAS complementar sobre o que passou. Fale com um contador."))
        elif ritmo > limite:
            av.append(("warn", f"No ritmo deste ano, o faturamento chega a {_brl(ritmo)}, acima do limite de {_brl(limite)}. "
                               f"Faltam {_brl(limite - fat_ano)} até o limite."))
        elif usado >= 80:
            av.append(("warn", f"Já usou {usado:.0f}% do limite do MEI no ano."))
        prox = limite_mei(hoje.year + 1)
        if prox > limite_mei(hoje.year) and hoje.month >= 10:
            av.append(("info", f"Em {hoje.year + 1} o limite do MEI sobe para {_brl(prox)} por ano (Lei Complementar 238/2026)."))
        if not p.get("das_mei"):
            av.append(("info", "Informe o valor do seu DAS mensal (aparece no Portal do Empreendedor) para ele entrar nas contas a pagar e na previsão."))
        out["avisos"] = [{"tipo": t, "texto": s} for t, s in av]
    elif p["regime"] == "simples":
        doze = _meses_antes(ym, 12)
        ini12 = f"{doze[-1]}-01"
        fim12 = date(hoje.year, hoje.month, 1) - timedelta(days=1)
        rbt12_app = receita_periodo(x, ini12, fim12.isoformat())
        rbt12 = max(rbt12_app, p.get("rbt12_informado") or 0)
        folha = sum(i["valor"] for i in _realizados(x, ini12, fim12.isoformat()) if i["tipo"] == "saida" and i["categoria"] in ("Folha de pagamento", "Pró-labore"))
        folha = max(folha, p.get("folha_12m_informada") or 0)
        sx = simples(rbt12, p["anexo"], folha)
        rec_mes = receita_periodo(x, f"{ym}-01", hoje.isoformat())
        das = round(rec_mes * (sx["aliquota_efetiva"] or 0) / 100, 2) if sx.get("aliquota_efetiva") is not None else None
        venc = date(hoje.year + hoje.month // 12, hoje.month % 12 + 1, 20)
        out.update(rbt12=round(rbt12, 2), rbt12_fonte="informado" if rbt12 > rbt12_app else "app", folha_12m=round(folha, 2), **sx,
                   receita_mes=rec_mes, das_estimado_mes=das, das_vencimento=venc.isoformat())
        av = []
        if sx.get("acima_do_limite"):
            av.append(("bad", "A receita dos últimos 12 meses passou o limite do Simples (R$ 4,8 milhões). Fale com um contador."))
        if p["anexo"] == "V":
            av.append(("info", f"Anexo V: com a folha (salários e pró-labore) de 28% ou mais da receita, paga pelo anexo III, mais barato. "
                               f"Hoje a folha é {sx['fator_r']:.1f}% da receita."))
        if rbt12_app < 1 and not p.get("rbt12_informado"):
            av.append(("info", "Sem 12 meses de vendas no app: informe a receita dos últimos 12 meses no perfil da empresa para a alíquota sair certa."))
        out["avisos"] = [{"tipo": t, "texto": s} for t, s in av]
    else:
        out["avisos"] = [{"tipo": "info", "texto": "Lucro Presumido ou Real: os impostos dependem de cada caso; o app mostra o caixa e o resultado."}]
    return out


def previsao(x, hoje, dias=60):
    """Caixa previsto dia a dia com o que está a receber e a pagar. Contas a pagar atrasadas entram amanhã; valores a
    receber atrasados ficam de fora (pode ser que não entrem) e aparecem como aviso."""
    atual = saldo_atual(x, hoje)
    s = atual if atual is not None else 0.0
    abertos = [i for i in x["itens"] if not i.get("pago_em")]
    ev = {}
    atrasado_receber = [i for i in abertos if i["tipo"] == "entrada" and i["vencimento"] < hoje.isoformat()]
    for i in abertos:
        d = date.fromisoformat(i["vencimento"])
        if d < hoje or (d == hoje and i["tipo"] == "saida"):
            if i["tipo"] == "entrada":
                continue
            d = hoje + timedelta(days=1)
        if d <= hoje + timedelta(days=dias):
            ev.setdefault(d, []).append(i)
    serie, menor, negativo = [], None, None
    for k in range(1, dias + 1):
        d = hoje + timedelta(days=k)
        s += sum(_sinal(i) for i in ev.get(d, []))
        p = {"data": d.isoformat(), "saldo": round(s, 2)}
        serie.append(p)
        if menor is None or s < menor["saldo"]:
            menor = dict(p)
        if negativo is None and s < 0:
            negativo = dict(p)
    # quantos dias a empresa aguenta sem vender: saldo / média de saídas por dia nos últimos 90 dias
    ini = (hoje - timedelta(days=90)).isoformat()
    sai = [i for i in _realizados(x, ini, hoje.isoformat()) if i["tipo"] == "saida" and i["categoria"] not in NAO_OPERACIONAL]
    hist = max(min((hoje - min(date.fromisoformat(i["pago_em"]) for i in sai)).days + 1, 90), 30) if sai else 90  # pouco histórico: ao menos 30 dias
    por_dia = sum(i["valor"] for i in sai) / hist if sai else 0
    return {"saldo_atual": atual, "serie": serie, "menor": menor if atual is not None else None, "fica_negativo": negativo if atual is not None else None,
            "proximos": [{"data": d.isoformat(), "descricao": i["descricao"], "valor": round(_sinal(i), 2), "categoria": i["categoria"],
                          "contraparte": i["contraparte"], "id": i["id"]} for d in sorted(ev) for i in ev[d]][:15],
            "atrasado_receber": round(sum(i["valor"] for i in atrasado_receber), 2), "n_atrasado_receber": len(atrasado_receber),
            "dias_de_caixa": round(atual / por_dia) if atual and por_dia and atual > 0 else None, "saidas_por_dia": round(por_dia, 2)}


def painel(uid, hoje=None):
    hoje = hoje or date.today()
    x = ler(uid)
    ym = hoje.strftime("%Y-%m")
    mes = dre(x, ym)
    ant = [dre(x, m) for m in _meses_antes(ym, 6)]
    hist = [{"mes": d["mes"], "receita": d["receita"], "lucro": d["lucro"], "saiu": d["saiu"]} for d in reversed(ant)] + \
           [{"mes": ym, "receita": mes["receita"], "lucro": mes["lucro"], "saiu": mes["saiu"]}]
    com_dados = [d for d in ant if d["receita"] or d["saiu"]][:3]
    fixas_med = statistics.mean(d["despesas_fixas"] + d["outras_despesas"] for d in com_dados) if com_dados else None
    mc_med = statistics.mean(d["margem_contribuicao"] for d in com_dados if d["margem_contribuicao"]) if any(d["margem_contribuicao"] for d in com_dados) else None
    equilibrio = round(fixas_med / (mc_med / 100), 2) if fixas_med and mc_med and mc_med > 0 else None
    abertos = [i for i in x["itens"] if not i.get("pago_em")]
    h = hoje.isoformat()
    receber = sorted([i for i in abertos if i["tipo"] == "entrada"], key=lambda i: i["vencimento"])
    pagar = sorted([i for i in abertos if i["tipo"] == "saida"], key=lambda i: i["vencimento"])
    obs = []
    prev = previsao(x, hoje)
    if prev["fica_negativo"]:
        n = prev["fica_negativo"]
        obs.append({"tipo": "bad", "texto": f"Com o que está a receber e a pagar, o caixa fica negativo em {date.fromisoformat(n['data']).strftime('%d/%m')} "
                                            f"({_brl(n['saldo'])}). Cobre quem está atrasado ou negocie um prazo antes."})
    if prev["n_atrasado_receber"]:
        obs.append({"tipo": "warn", "texto": f"{prev['n_atrasado_receber']} {'cliente atrasou' if prev['n_atrasado_receber'] == 1 else 'recebimentos atrasados'}: "
                                             f"{_brl(prev['atrasado_receber'])} que não entram na previsão até serem pagos."})
    if com_dados and mes["retiradas"] and mes["lucro"] < mes["retiradas"] and hoje.day > 20:
        obs.append({"tipo": "warn", "texto": f"Neste mês os sócios tiraram {_brl(mes['retiradas'])}, mais do que o lucro do mês até agora: o caixa da empresa está pagando a diferença."})
    if equilibrio:
        obs.append({"tipo": "info", "texto": f"Ponto de equilíbrio: a empresa precisa vender cerca de {_brl(equilibrio)} por mês para pagar as despesas fixas "
                                             f"(média dos últimos meses). Acima disso, sobra lucro."})
    return {"perfil": x["perfil"], "mes": mes, "historico": hist, "receber": receber[:50], "pagar": pagar[:50],
            "total_receber": round(sum(i["valor"] for i in receber), 2), "total_pagar": round(sum(i["valor"] for i in pagar), 2),
            "atrasados_receber": round(sum(i["valor"] for i in receber if i["vencimento"] < h), 2),
            "atrasados_pagar": round(sum(i["valor"] for i in pagar if i["vencimento"] < h), 2),
            "previsao": prev, "impostos": impostos(x, hoje), "ponto_equilibrio": equilibrio, "observacoes": obs[:5],
            "tem_dados": bool(x["itens"]), "entradas_cat": ENTRADAS, "saidas_cat": SAIDAS, "anexos": {k: v["nome"] for k, v in ANEXOS.items()},
            "itens_mes": sorted([i for i in x["itens"] if (i.get("pago_em") or "")[:7] == hoje.strftime("%Y-%m")], key=lambda i: i["pago_em"], reverse=True)[:200]}
