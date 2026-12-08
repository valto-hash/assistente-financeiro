"""Motor de regras: funciona sem IA e também explica as decisões (com fatos calculados) quando a IA está ativa.

Sem chave da Anthropic, o app usa estas regras para:
- analisar cada ativo (tendência, médias móveis, RSI, momento, volatilidade);
- ler o momento do mercado (juro real e tendência dos índices de referência);
- entender o objetivo escrito pelo investidor (prazo, valor, aporte mensal e tipo de objetivo);
- definir a alocação, escolher os ativos de cada classe e decidir o que fazer com o que ele já tem.

Em qualquer modo, `fatos_*` e `ir_venda` produzem os números que justificam cada decisão.
São estimativas educacionais, não recomendação profissional.
"""
import re
from datetime import date

CLASSES = ["renda_fixa", "acao", "fii", "exterior", "cambio"]
# regras de gestão de risco usadas por gestores profissionais (não tentam adivinhar o mercado; evitam erros caros)
GIRO_MIN = {"acao": 10.0, "fii": 2.0, "exterior": 2.0}  # R$ milhões por dia (mediana de 3 meses) para um ativo NOVO entrar (exterior: BDR)
GIRO_MIN_ETF = 1.0                      # ETFs: o formador de mercado ajuda, mas um ETF quase sem negócio também fica de fora
VOL_REF = {"acao": 30.0, "fii": 15.0}   # oscilação "normal" da classe; acima dela, o peso do ativo novo diminui
ANOS_MIN = 3                            # ativo novo precisa de 3 anos de histórico (evita modismo e IPO recente)
CDI_REF = [12.0]                        # CDI atual (% a.a.); o servidor atualiza ao ler as taxas do Banco Central
NOME = {"renda_fixa": "Renda fixa", "acao": "Ações Brasil", "fii": "Fundos imobiliários", "exterior": "Exterior", "cambio": "Dólar e ouro"}
NOME_MIN = {"renda_fixa": "renda fixa", "acao": "ações brasileiras", "fii": "fundos imobiliários", "exterior": "exterior", "cambio": "dólar e ouro"}


def minuscula_inicial(t):  # "Galpões..." -> "galpões...", mas mantém siglas como "FII" e "ETF"
    return t[0].lower() + t[1:] if len(t) > 1 and not t[1].isupper() else t


# ---------------------------------------------------------------- formatação pt-BR

def br(v, d=2):
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl(v, d=2):
    return ("-" if v < 0 else "") + "R$ " + br(abs(v), d)


def pct(v, d=1, sinal=False):
    if v is None: return "—"
    return ("+" if sinal and v > 0 else "") + br(v, d) + "%"


def fato(rotulo, valor, ref=""):
    return {"rotulo": rotulo, "valor": valor, "ref": ref}


# ---------------------------------------------------------------- análise técnica de um ativo

def tendencia_txt(m):
    p, s200 = m.get("preco"), m.get("sma200")
    if not p or not s200: return None
    d = (p / s200 - 1) * 100
    return f"{'alta' if d > 2 else 'baixa' if d < -2 else 'lateral'}: preço {pct(abs(d))} {'acima' if d >= 0 else 'abaixo'} da média de 200 dias"


def decidir(pontos, rsi):
    """Regra única de compra/venda (usada na análise, nos avisos e no teste com o passado).
    pontos: +1/-1 preço acima/abaixo da média de 200 dias, +1/-1 média de 50 acima/abaixo da de 200, +0,5/-0,5 retorno de 3 meses."""
    if pontos >= 2 and (rsi is None or rsi < 70):
        return "COMPRAR"
    if pontos <= -2 and (rsi is None or rsi > 30):
        return "VENDER"
    return "MANTER"


def analise_ativo(m, classe=None):
    """Decisão COMPRAR/VENDER/MANTER a partir de indicadores, com alvo, stop, resumo e riscos."""
    p, s50, s200, rsi = m["preco"], m.get("sma50"), m.get("sma200"), m.get("rsi14")
    vol = m.get("volatilidade_anual") or 25.0
    pontos, sinais = 0.0, []
    if s200:
        acima = p > s200
        pontos += 1 if acima else -1
        sinais.append(f"preço {pct(abs(p / s200 * 100 - 100))} {'acima' if acima else 'abaixo'} da média de 200 dias")
        if s50:
            pontos += 1 if s50 > s200 else -1
            sinais.append(f"média de 50 dias {'acima' if s50 > s200 else 'abaixo'} da de 200 (tendência de {'alta' if s50 > s200 else 'baixa'})")
    r3 = m.get("ret_3m")
    if r3 is not None:
        pontos += 0.5 if r3 > 0 else -0.5
        sinais.append(f"{pct(r3, sinal=True)} em 3 meses")
    if rsi is not None:
        sinais.append(f"RSI {br(rsi, 0)} ({'sobrecomprado: subiu rápido demais' if rsi > 70 else 'sobrevendido: caiu rápido demais' if rsi < 30 else 'neutro'})")
    dec = decidir(pontos, rsi)
    conf = round(min(45 + 10 * abs(pontos), 75)) if dec != "MANTER" else 50
    frase = {"COMPRAR": "Indicadores em alta", "VENDER": "Indicadores em baixa", "MANTER": "Sinais mistos ou neutros"}[dec]
    dy = m.get("dividend_yield_12m") or 0
    resumo = f"{frase}: " + "; ".join(sinais[:4]) + "." + (f" Pagou {pct(dy)} em dividendos nos últimos 12 meses." if dy > 0.5 else "")
    riscos = []
    if vol > 35: riscos.append(f"Oscilação alta: {pct(vol, 0)} ao ano")
    if (m.get("queda_max_12m") or 0) < -20: riscos.append(f"Chegou a cair {pct(abs(m['queda_max_12m']), 0)} nos últimos 12 meses")
    if rsi is not None and rsi > 70: riscos.append("Subiu rápido: pode devolver parte da alta")
    if (pl := pouca_liquidez(m, classe)): riscos.insert(0, pl)
    if (ad := alerta_dividendos(m, classe)): riscos.insert(0, ad)
    riscos.append("Análise por indicadores de preço: as notícias não foram avaliadas")
    return {"decisao": dec, "confianca": conf, "alvo": round(p * (1 + 0.5 * vol / 100), 2), "stop": round(p * (1 - 0.3 * vol / 100), 2),
            "resumo": resumo, "riscos": riscos[:4]}


# ---------------------------------------------------------------- momento do mercado

def juro_real(taxas):
    s, i = taxas.get("selic"), taxas.get("ipca_esperado") or taxas.get("ipca12")
    return ((1 + s / 100) / (1 + i / 100) - 1) * 100 if s is not None and i is not None else None


def panorama(taxas, mercado):
    """Visão por classe sem IA: juro real para a renda fixa e tendência dos índices para o resto."""
    real = juro_real(taxas)
    classes = {}
    if real is not None:
        v = "POSITIVA" if real >= 5 else "NEUTRA" if real >= 2 else "NEGATIVA"
        classes["renda_fixa"] = (v, {"POSITIVA": 1, "NEUTRA": 0, "NEGATIVA": -1}[v],
                                 f"Juro real de {pct(real)} ao ano (Selic de {pct(taxas['selic'], 2)} contra inflação esperada de "
                                 f"{pct(taxas.get('ipca_esperado') or taxas.get('ipca12'), 2)}): "
                                 + ("a renda fixa paga bem acima da inflação." if v == "POSITIVA" else "retorno real moderado." if v == "NEUTRA" else "pouco acima da inflação."))

    def por_tendencia(chave, rotulo, extra=""):
        m = mercado.get(chave)
        if not m: return ("NEUTRA", 0, f"Sem dados recentes de {rotulo}.")
        t, r12 = m.get("tendencia"), m.get("ret_12m")
        v = "POSITIVA" if t == "alta" and (r12 or 0) > 0 else "NEGATIVA" if t == "baixa" else "NEUTRA"
        return (v, {"POSITIVA": 1, "NEUTRA": 0, "NEGATIVA": -1}[v],
                f"{rotulo} em tendência de {t or 'indefinida'}, com {pct(r12, sinal=True)} em 12 meses e {pct(m.get('ret_1m'), sinal=True)} no último mês.{extra}")

    juro_alto = real is not None and real >= 6
    classes["acao"] = por_tendencia("IBOV", "Ibovespa", " Juro real alto concorre com a bolsa." if juro_alto else "")
    v, a, mo = por_tendencia("IFIX (FIIs grandes)", "Os FIIs grandes")
    if juro_alto and v == "POSITIVA":  # juro alto costuma pressionar os FIIs
        v, a, mo = "NEUTRA", 0, mo + " Com o juro real alto, a alta tende a ser limitada."
    classes["fii"] = (v, a, mo)
    classes["exterior"] = por_tendencia("S&P 500 em reais", "O S&P 500 em reais")
    classes["cambio"] = por_tendencia("Dólar", "O dólar", " Serve como proteção em crises locais.")
    out = {c: {"visao": classes[c][0], "ajuste": classes[c][1], "motivo": classes[c][2]} for c in classes}
    fatores = [x[2] for x in (classes.get("renda_fixa"), classes["acao"], classes["cambio"]) if x]
    resumo = ("Leitura feita por indicadores, sem análise de notícias. "
              + (f"O juro real de {pct(real)} ao ano {'favorece' if (real or 0) >= 5 else 'não favorece especialmente'} a renda fixa; " if real is not None else "")
              + f"a bolsa brasileira está com visão {out['acao']['visao'].lower()} e o exterior, {out['exterior']['visao'].lower()}.")
    return {"resumo": resumo, "classes": out, "fatores": fatores}


# ---------------------------------------------------------------- objetivo escrito pelo investidor

_NUM = r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)"
_MULT = r"(milh(?:ão|ao|ões|oes)|mil\b|k\b)"  # "milhão" antes de "mil", senão "mil" casa primeiro
_DINHEIRO = re.compile(r"R\$\s*" + _NUM + r"(?:\s*" + _MULT + r")?|" + _NUM + r"\s*" + _MULT + r"|"
                       + _NUM + r"(?=\s*reais\b|\s*(?:por\s+m[eê]s|/\s*m[eê]s|ao\s+m[eê]s|mensa(?:l|is)\b|todo\s+m[eê]s))", re.I)
_MENSAL = re.compile(r"^\s*(?:reais\s*)?(?:por\s+m[eê]s|/\s*m[eê]s|ao\s+m[eê]s|mensa(?:l|is)|todo\s+m[eê]s|a\s+cada\s+m[eê]s)", re.I)
# prazo: "6 meses", "1 mês", "seis meses", "um ano e meio", "2 anos e meio". Antes, "1 mês" e números por extenso ficavam
# sem prazo, e quem precisava do dinheiro em meses não tinha a proteção de prazo curto (tudo em renda fixa)
_NUM_PAL = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
            "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "quinze": 15, "dezoito": 18, "vinte": 20, "trinta": 30}
_PRAZO = re.compile(r"\b(\d+(?:,\d+)?|" + "|".join(sorted(_NUM_PAL, key=len, reverse=True)) + r")\s*(anos?|m[eê]s(?:es)?)"
                    r"(\s+e\s+meio)?\b"
                    # "reserva de 6 meses de gastos" é o tamanho da reserva, não o prazo: lido como prazo, punha a
                    # aposentadoria de quem já tem reserva toda em renda fixa
                    r"(?!\s+(?:de|do|dos|da|das)\s+(?:gastos?|despesas?|custos?|sal[aá]rios?|renda|contas|or[cç]amento|"
                    r"vida|reserva))", re.I)
_MESES_ANO = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
              "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
_ANO = re.compile(r"\b(?:em|até|ate|para|no fim de|no final de|antes de)\s+(?:(" + "|".join(_MESES_ANO) + r")\s+(?:de\s+)?)?"
                  r"(20\d{2})\b", re.I)
TIPOS = [  # (padrão, descrição, liquidez quando não há prazo)
    (r"reserva de emerg|emerg[eê]ncia", "Reserva de emergência", "ALTA"),
    (r"aposentad|aposentar|independ[eê]ncia financeira|renda passiva|viver de renda", "Aposentadoria e independência financeira", "BAIXA"),
    (r"apartamento|\bcasa\b|im[oó]vel|entrada", "Compra de imóvel", None),
    (r"\bcarro\b|ve[ií]culo|\bmoto\b", "Compra de veículo", None),
    (r"viagem|viajar|interc[aâ]mbio", "Viagem", None),
    (r"casamento|festa", "Casamento", None),
    (r"faculdade|estud|educa[cç][aã]o|escola", "Educação", None),
    (r"crescer|longo prazo|patrim[oô]nio|multiplicar", "Fazer o patrimônio crescer", "BAIXA"),
]


def _valor(txt, mult):
    v = float(txt.replace(".", "").replace(",", "."))
    m = (mult or "").lower()
    return v * (1e6 if m.startswith("milh") else 1e3 if m in ("mil", "k") else 1)


def objetivo(texto):
    """Entende o objetivo por padrões de texto. Não inventa: o que não reconhece fica em branco e vira ponto de atenção."""
    t = " ".join(texto.split())
    low = t.lower()
    tipos = [(d, liq) for pad, d, liq in TIPOS if re.search(pad, low)]
    valor = aporte = 0.0
    for mt in _DINHEIRO.finditer(t):
        num_, mult = ((mt.group(1), mt.group(2)) if mt.group(1) else (mt.group(3), mt.group(4)) if mt.group(3)
                      else (mt.group(5), None))  # o 3º jeito: "500 reais", "500 por mês"
        v = _valor(num_, mult)
        if _MENSAL.match(t[mt.end():mt.end() + 25]):
            aporte = aporte or v
        elif not valor:
            valor = v
    prazo = 0.0
    for mt in _PRAZO.finditer(t):
        antes = low[max(0, mt.start() - 12):mt.start()]
        # "tenho 30 anos" e "aposentar aos 60 anos" são idade; "invisto há 3 anos", passado: nada disso é prazo
        if re.search(r"(tenho|idade|com|aos|há|ha|faz|desde)\s*$", antes):
            continue
        g = mt.group(1).lower()
        n = _NUM_PAL[g] if g in _NUM_PAL else float(g.replace(",", "."))
        n += 0.5 if mt.group(3) else 0  # "e meio"
        prazo = n if mt.group(2).lower().startswith("ano") else n / 12
        break
    if not prazo and (ma := _ANO.search(t)):  # "em 2030", "até dezembro de 2027"
        hoje = date.today()
        mes = _MESES_ANO.get((ma.group(1) or "").lower())
        prazo = max(int(ma.group(2)) - hoje.year + ((mes - hoje.month) / 12 if mes else 0), 0)
    reserva = any(d == "Reserva de emergência" for d, _ in tipos)
    principal = next((d for d, _ in tipos if d != "Reserva de emergência"), None) or ("Reserva de emergência" if reserva else "Seu objetivo")
    if prazo:
        liq = "ALTA" if prazo <= 2 else "MEDIA" if prazo <= 5 else "BAIXA"
    else:
        liq = next((l for d, l in tipos if d == principal and l), None)
    metas = [{"descricao": principal, "prazo_anos": round(prazo, 1), "valor_alvo": round(valor, 2)}]
    if reserva and principal != "Reserva de emergência":
        metas.append({"descricao": "Reserva de emergência", "prazo_anos": 0, "valor_alvo": 0})
    partes = [f"Você quer: {principal.lower()}" if principal != "Seu objetivo" else
              "Você quer investir" if (valor or prazo or aporte) else "Não reconheci no texto um tipo de objetivo, prazo ou valor"]
    if valor: partes.append(f"juntando {brl(valor, 0)}")
    if prazo and prazo < 1:
        meses = max(round(prazo * 12), 1)
        partes.append(f"em {meses} {'mês' if meses == 1 else 'meses'}")
    elif prazo: partes.append(f"em {br(prazo, 0 if prazo == int(prazo) else 1)} {'ano' if prazo == 1 else 'anos'}")
    if aporte: partes.append(f"investindo {brl(aporte, 0)} por mês")
    atencao = []
    if not prazo and principal not in ("Reserva de emergência",):
        atencao.append("Não identifiquei o prazo. Diga para quando você precisa do dinheiro (ex.: “em 5 anos”).")
    if not valor and principal not in ("Reserva de emergência", "Fazer o patrimônio crescer", "Aposentadoria e independência financeira"):
        atencao.append("Não identifiquei quanto você precisa juntar (ex.: “R$ 150 mil”).")
    if not reserva and principal != "Reserva de emergência":
        atencao.append("Se ainda não tem, separe uma reserva de emergência (de 3 a 6 meses de gastos) antes de investir com mais risco.")
    return {"resumo": ", ".join(partes) + ".", "metas": metas, "aporte_mensal": round(aporte, 2), "liquidez": liq,
            "influencia": "", "atencao": atencao[:3]}


# ---------------------------------------------------------------- alocação e escolha de ativos

# Ajustar a alocação pelo "momento do mercado" (juro real alto -> mais renda fixa; Ibovespa em baixa -> menos ações)
# ficou DESLIGADO depois do simulador do passado (simulador.py): seguindo o app mês a mês de 2013 a 2026, esse
# ajuste deixou o resultado menor nos três perfis. O panorama continua aparecendo na tela, como informação.
AJUSTE_MOMENTO = False
CLASSE_PEQUENA = 4  # abaixo de 4% da carteira, a classe fica num ativo só; acima, os dois do núcleo (cada um com 2%+)


def alvo_classes(modelo, pan_classes, obj, momento=None):
    """Alocação por classe: começa no modelo do perfil e ajusta pelo prazo do objetivo (e, se ligado, pelo momento)."""
    momento = AJUSTE_MOMENTO if momento is None else momento
    alvo, motivos = dict(modelo), []
    liq = (obj or {}).get("liquidez")
    risco = [c for c in CLASSES if c != "renda_fixa"]

    def levar_para_rf(meta_rf):
        falta = meta_rf - alvo["renda_fixa"]
        tot = sum(alvo[c] for c in risco)
        if falta <= 0 or tot <= 0: return
        for c in risco: alvo[c] -= falta * alvo[c] / tot
        alvo["renda_fixa"] = meta_rf

    principal = str(((obj or {}).get("metas") or [{}])[0].get("descricao") or "").lower()
    if liq == "ALTA" and re.search(r"reserva de emerg|emerg[eê]ncia", principal):
        # a reserva é o dinheiro dos imprevistos: pode ser preciso amanhã, então nada em bolsa, ouro ou exterior (antes,
        # o conservador com objetivo "reserva de emergência" recebia 10% fora da renda fixa)
        levar_para_rf(100)
        motivos.append("Reserva de emergência: tudo em renda fixa com resgate no mesmo dia, porque o dinheiro pode ser preciso a qualquer momento.")
    elif liq == "ALTA":
        levar_para_rf(90)
        motivos.append("Você vai precisar do dinheiro em até 2 anos (ou a qualquer momento): quase tudo fica em renda fixa segura e com liquidez.")
    elif liq == "MEDIA":
        levar_para_rf(max(modelo["renda_fixa"], 65))
        motivos.append("Com prazo entre 2 e 5 anos, a maior parte fica em renda fixa para a bolsa não atrapalhar a meta.")
    rf = (pan_classes or {}).get("renda_fixa", {}).get("visao") if momento else None
    if rf == "POSITIVA" and liq != "ALTA":
        levar_para_rf(min(alvo["renda_fixa"] + 5, modelo["renda_fixa"] + 10, 100))
        motivos.append("O juro real está alto: mais 5 pontos em renda fixa, que paga bem acima da inflação sem risco de bolsa.")
    acao = (pan_classes or {}).get("acao", {}).get("visao") if momento else None
    if acao == "NEGATIVA" and alvo["acao"] > 3:
        alvo["acao"] -= 3; alvo["renda_fixa"] += 3
        motivos.append("O Ibovespa está em tendência de baixa: 3 pontos a menos em ações.")
    s = sum(alvo.values())
    alvo = {c: round(max(v, 0) / s * 100, 1) for c, v in alvo.items()}
    if not motivos:
        motivos.append("Alocação do seu perfil, sem tentar adivinhar o momento do mercado: no simulador do passado, ajustar pela "
                       "tendência e pelo juro do momento deixou o resultado menor.")
    return alvo, " ".join(motivos)


def giro(m):
    return (m or {}).get("giro_dia")


def giro_txt(g):
    return brl(g * 1e6, 0) if g < 1 else f"R$ {br(g, 0 if g >= 10 else 1)} milhões"


def pouca_liquidez(m, c):
    """Ativo que negocia pouco: na hora de vender (sobretudo numa crise) pode ser preciso aceitar um preço pior."""
    g = giro(m)
    if c not in GIRO_MIN or g is None or g >= GIRO_MIN[c]:
        return None
    return (f"Negocia pouco: cerca de {giro_txt(g)} por dia. Em dias ruins, vender pode exigir aceitar um preço "
            "bem abaixo do último negócio")


def alerta_dividendos(m, c, cdi=None):
    """Dividend yield alto demais para durar: costuma ser pagamento extraordinário ou preço despencando (o yield sobe
    porque o preço cai). Os gestores chamam de "armadilha de dividendos". Só alerta; não muda a escolha, porque no
    teste com 20 anos de histórico penalizar esses casos não melhorou o resultado."""
    m = m or {}
    dy, r12 = m.get("dy_12m", m.get("dividend_yield_12m")) or 0, m.get("ret_12m")
    queda = r12 is not None and r12 < (-20 if c == "acao" else -15)
    if c == "acao" and (dy > max(15, (cdi or CDI_REF[0]) + 2) or (dy > 10 and queda)):
        pass
    elif c == "fii" and (dy > (cdi or CDI_REF[0]) + 5 or (dy > (cdi or CDI_REF[0]) and queda)):
        pass
    else:
        return None
    return (f"Dividendos de {pct(dy)} em 12 meses podem não se repetir"
            + (f": o preço caiu {pct(abs(r12), 0)} no período, o que infla o percentual" if queda else
               ": valor alto demais para durar, pode ter sido um pagamento extraordinário"))


def elegivel(m, c):
    """Um ativo NOVO só entra como complemento se tiver histórico de 3 anos e negociar o bastante (os que você já
    tem não saem por isso; só recebem o alerta)."""
    if not m or m.get("dados_parados") or m.get("preco_nao_confirmado"): return False  # preço parado ou não confirmado
    if (m.get("anos_hist") or 0) < ANOS_MIN or m.get("ret_3a_aa") is None: return False
    g = giro(m)
    return g is not None and g >= GIRO_MIN.get(c, 0)  # liquidez desconhecida não basta para um ativo novo


def elegivel_etf(m):
    """ETF novo: 3 anos de histórico, preço atualizado e confirmado e algum giro diário."""
    if not m or m.get("dados_parados") or m.get("preco_nao_confirmado"): return False
    if (m.get("anos_hist") or 0) < ANOS_MIN or m.get("ret_3a_aa") is None: return False
    g = giro(m)
    return g is None or g >= GIRO_MIN_ETF  # índices e câmbio (sem volume no Yahoo) seguem pelo histórico


def escala_risco(m, c):
    """Peso inversamente proporcional à oscilação (como fazem os gestores): um papel que oscila o dobro do normal da
    classe entra com metade do peso, para que nenhum complemento sozinho domine o risco da carteira."""
    vol = (m or {}).get("vol_aa") or VOL_REF.get(c, 25)
    return round(min(1.0, max(0.5, VOL_REF.get(c, 25) / max(vol, 5))), 2)


def concentracao_setor(itens, setores, etfs, limite=25):
    """Alerta quando ações e FIIs individuais de um mesmo setor somam mais de 25% da carteira: se o setor for mal,
    tudo cai junto, mesmo com vários papéis."""
    por = {}
    for i in itens:
        st = setores.get(i["ticker"])
        if st and i["classe"] in ("acao", "fii") and i["ticker"] not in etfs:
            por.setdefault(st, []).append(i)
    out = []
    for st, xs in por.items():
        tot = sum(x["pct"] for x in xs)
        if len(xs) > 1 and tot > limite:
            out.append(f"{pct(tot, 0)} da carteira está em um só setor ({st.lower()}: "
                       f"{', '.join(x['ticker'] for x in sorted(xs, key=lambda x: -x['pct']))}). Se o setor for mal, tudo cai junto.")
    return out


def pontuacao(m, c, cdi=10.0):
    """Qualidade de longo prazo (quanto maior, melhor), sem tentar adivinhar o momento: retorno anual de 3 anos acima
    do CDI por unidade de risco, queda máxima e um pouco de peso para dividendos. O teste com 20 anos de histórico
    mostrou que a tendência de curto prazo não acerta mais que o acaso, por isso ela não entra aqui."""
    if not m: return -9
    vol = max(m.get("vol_aa") or 25, 5)
    r3 = m.get("ret_3a_aa")
    r = r3 if r3 is not None else (m.get("ret_12m") or 0) * 0.5  # sem 3 anos de histórico, o último ano vale metade
    s = max(min((r - (cdi or 10)) / vol, 2), -2)
    s -= max((-(m.get("queda_max_12m") or 0) - 25) / 25, 0) * 0.5  # quedas acima de 25% em 12 meses pesam contra
    if c in ("acao", "fii"): s += 0.3 * min((m.get("dy_12m") or 0) / 10, 1.2)
    return round(s, 2)


NUCLEO_PADRAO = {"renda_fixa": {"TESOURO_SELIC": .3, "LCI_LCA": .15, "TESOURO_IPCA": .55},
                 "acao": {"BOVA11": .6, "DIVO11": .4}, "fii": {"KNCR11": .5, "HGLG11": .5},
                 "exterior": {"IVVB11": 1.0}, "cambio": {"DOLAR": .5, "GOLD11": .5}}


def escolher_ativos(alvo, cand, atual, sinais, liq, etfs, cdi=10.0, setores=None, classe_pequena=None, nucleos=None, satelites=True):
    """Escolhe os ativos de cada classe. cand: {código: {classe, nome, descricao, m(métricas)}}; atual: {código: R$}.
    Núcleo em ETFs/títulos amplos (nucleos: a divisão de cada classe no perfil; padrão NUCLEO_PADRAO); complementos
    individuais (no máximo 10% cada, um por setor) escolhidos pela qualidade de longo prazo, preferindo o que você já
    tem (vender gera custo e IR). satelites=False: não compra ações nem FIIs individuais novos (mantém os que você tem)."""
    setores = setores or {}
    nucleos = {**NUCLEO_PADRAO, **(nucleos or {})}
    pesos, motivos = {}, {}
    for c in CLASSES:
        alvo_c = alvo.get(c, 0)
        if alvo_c <= 0: continue
        meus = {a: v for a, v in atual.items() if cand.get(a, {}).get("classe") == c and v > 0}
        g = {}
        if c == "renda_fixa":
            base = {"ALTA": {"TESOURO_SELIC": .6, "CDB_CDI": .4},
                    "MEDIA": {"TESOURO_SELIC": .3, "LCI_LCA": .3, "TESOURO_IPCA": .4}}.get(liq, nucleos["renda_fixa"])
            # O que você já tem em renda fixa fica como está (trocar de um título para outro gera IR e custo sem mudar o risco);
            # só a parte que falta segue o núcleo do perfil. Se o que você tem passa do tamanho da classe, todos diminuem juntos.
            # Assim, quem seguiu a recomendação recebe a mesma recomendação na próxima vez (sem vai e volta).
            total_atual = max(sum(atual.values()), 1)
            frac = {a: v / total_atual * 100 / alvo_c for a, v in meus.items()}
            parte_meus = min(sum(frac.values()), 1.0)
            for a, f in frac.items():
                g[a] = f * parte_meus / sum(frac.values())
                motivos[a] = "Você já tem: continua como parte da renda fixa e da liquidez da carteira."
            for a, w in base.items():
                g[a] = g.get(a, 0) + w * (1 - parte_meus)
            motivos.setdefault("TESOURO_SELIC", "Reserva e liquidez: rende a Selic, pode ser resgatado em 1 dia e quase não oscila.")
            motivos.setdefault("CDB_CDI", "Rende perto do CDI com garantia do FGC; boa opção para dinheiro com data marcada.")
            motivos.setdefault("LCI_LCA", "Isenta de IR e com garantia do FGC: rendendo 90% do CDI, equivale a um CDB de cerca de 106% do CDI.")
            motivos.setdefault("TESOURO_IPCA", "Protege da inflação: paga IPCA mais um juro real fixo; ideal para prazos mais longos.")
        else:
            nucleo = dict(nucleos[c])
            if alvo_c < (CLASSE_PEQUENA if classe_pequena is None else classe_pequena):  # classe pequena: um ativo amplo basta
                nucleo = {next(iter(nucleo)): 1.0}
            individuais = c in ("acao", "fii")
            total_atual = max(sum(atual.values()), 1)
            limite = (10 / alvo_c) if individuais else 1.0  # ação ou FII individual: no máximo 10% da carteira
            # O que você já tem fica (até o tamanho da classe): vender um papel para comprar outro da mesma classe gera IR e
            # custo sem mudar o risco. Sai só o que tem qualidade muito ruim ou passa de 10% da carteira (individual).
            # Sinais de curto prazo não tiram ninguém da carteira: no teste com o passado eles não acertaram mais que o acaso.
            ficam = sorted((a for a in meus if a in nucleo or pontuacao(cand[a].get("m"), c, cdi) > -1.2), key=lambda a: -meus[a])
            frac = {a: min(meus[a] / total_atual * 100 / alvo_c, limite if a not in nucleo else 1.0) for a in ficam}
            soma = sum(frac.values())
            if soma > 1:  # a classe passou do recomendado: todos diminuem juntos
                frac = {a: f / soma for a, f in frac.items()}
                soma = 1.0
            n_sat = 0 if alvo_c < 8 else 1 if alvo_c < 18 else 2 if alvo_c < 28 else 3
            novos = []
            if individuais and satelites and soma < 1:
                ja = sum(1 for a in ficam if a not in nucleo and a not in etfs)
                pont = {a: pontuacao(x.get("m"), c, cdi) for a, x in cand.items()
                        if x.get("classe") == c and a not in nucleo and a not in meus and a not in etfs and elegivel(x.get("m"), c)}
                usados = {setores.get(a) for a in ficam}
                for a, sc in sorted(pont.items(), key=lambda kv: -kv[1]):
                    if len(novos) >= max(n_sat - ja, 0): break
                    if sc <= -0.3 or (setores.get(a) and setores.get(a) in usados): continue
                    novos.append(a); usados.add(setores.get(a))
            parte = 0
            for a in ficam + novos:
                if a in nucleo and a in meus:
                    g[a] = frac[a]; parte += frac[a]
                    continue
                w = frac[a] if a in meus else min(0.2, limite) * escala_risco(cand[a].get("m"), c)
                w = min(w, max(1 - parte, 0))
                g[a] = w; parte += w
                m = cand[a].get("m") or {}
                dados = ", ".join(x for x in [f"{pct(m.get('ret_3a_aa'), sinal=True)} ao ano em 3 anos" if m.get("ret_3a_aa") is not None else
                                              f"{pct(m.get('ret_12m'), sinal=True)} em 12 meses" if m.get("ret_12m") is not None else "",
                                              f"oscilação de {pct(m.get('vol_aa'), 0)} ao ano" if m.get("vol_aa") else "",
                                              f"{pct(m.get('dy_12m'))} de dividendos" if (m.get("dy_12m") or 0) > 1 else ""] if x)
                motivos[a] = (f"Você já tem: continua em {NOME_MIN[c]}, no tamanho atual (até o recomendado para a classe e no máximo 10% "
                              f"da carteira se for um papel só); vender agora geraria custo e talvez IR{' — ' + dados if dados else ''}." if a in meus else
                              f"Complemento de {NOME_MIN[c]} com a melhor relação entre retorno e risco nos últimos anos"
                              f"{' no setor ' + setores[a].lower() if setores.get(a) else ''}{': ' + dados if dados else ''}; "
                              + ("peso menor porque oscila mais que o normal da classe." if escala_risco(m, c) < 1 else "peso limitado para não concentrar."))
            parte = min(parte, 1.0)
            for a, w in nucleo.items():
                g[a] = g.get(a, 0) + w * (1 - parte)
                desc = cand.get(a, {}).get("descricao", "")
                motivos.setdefault(a, f"Núcleo da parte de {NOME_MIN[c]}: {minuscula_inicial(desc) if desc else 'investimento amplo'}"
                                      + (", sem depender de uma única empresa." if c != "cambio" else "."))
            # pesos muito pequenos (abaixo de 2% da carteira) de ativos novos vão para o ativo principal da classe
            principal = next(iter(nucleo))
            for a in [a for a, w in g.items() if a != principal and a not in meus and alvo_c * w / sum(g.values()) < 2]:
                g[principal] += g.pop(a)
        tot = sum(g.values())
        for a, w in g.items():
            if w > 0: pesos[a] = round(alvo_c * w / tot, 2)
    return dict(sorted(pesos.items(), key=lambda kv: -kv[1])), motivos


# ---------------------------------------------------------------- o que fazer com cada ativo que você já tem

def acao_mantido(i, peso_alvo, total, sinal, aporte_mensal=0):
    """i: {ticker, pct, valor, pl, pl_pct, classe}. Devolve (ação, motivo) coerentes com a carteira recomendada.
    Só mexe quando o desvio passa da faixa de tolerância (5 p.p., ou 25% do peso recomendado se for menor) e, se
    os próximos aportes resolvem o excesso em até 6 meses, prefere usá-los a vender (evita IR e custos)."""
    dif = (peso_alvo - i["pct"]) / 100 * total
    faixa = min(5, 0.25 * max(peso_alvo, 4))
    folga = max(150, faixa / 100 * total)
    if peso_alvo <= 0:
        return "VENDER", "Ficou fora da carteira recomendada: o dinheiro rende mais protegido ou diversificado nos ativos sugeridos."
    if dif < -folga and aporte_mensal > 0 and -dif <= 6 * aporte_mensal and i["pct"] - peso_alvo < 10:
        return "MANTER", (f"Pesa {pct(i['pct'])}, acima dos {pct(peso_alvo)} recomendados, mas não precisa vender: direcionando os "
                          f"próximos aportes para o resto da carteira, o peso volta ao ideal em até 6 meses, sem IR nem custos.")
    if dif < -folga:
        if (i.get("pl_pct") or 0) > 30:
            return "REALIZAR_LUCRO", f"Já valorizou {pct(i['pl_pct'], 0)} e pesa mais do que o recomendado: vender uma parte garante parte do ganho."
        return "REDUZIR", f"Pesa {pct(i['pct'])} da carteira, acima dos {pct(peso_alvo)} recomendados: reduzir diminui a concentração."
    if dif > folga:
        return "AUMENTAR", f"Pesa {pct(i['pct'])}, abaixo dos {pct(peso_alvo)} recomendados."
    return "MANTER", f"Está dentro da faixa de tolerância do peso recomendado ({pct(peso_alvo)} ± {pct(faixa)}): mexer agora só geraria custos."


ISENCAO_ACOES = 20000.0  # vendas de ações no mês (a soma de todas, não cada venda) até este valor: lucro isento
REGRA_IR = {"acao": "ações pagam 15% sobre o lucro quando o total vendido em ações no mês passa de R$ 20 mil",
            "etf": "ETFs e BDRs pagam 15% sobre o lucro, sem a isenção de R$ 20 mil",
            "fii": "FIIs pagam 20% sobre o lucro, sem isenção",
            "etf_rf": "ETFs de renda fixa têm de 15% a 25% sobre o lucro descontados na fonte",
            "exterior": "o lucro no exterior paga 15%, apurado na declaração anual"}


def _ganho(valor_venda, pl_pct):
    return valor_venda * pl_pct / (100 + pl_pct) if pl_pct and pl_pct > 0 else 0.0


def numeros_ir(valor_venda, pl_pct):
    """Os números que uma estimativa de IR desta venda pode citar (lucro e o imposto a 15%, 20% e 25%)."""
    g = _ganho(valor_venda, pl_pct)
    return [g, g * .15, g * .2, g * .25]


def ir_venda(t, c, valor_venda, pl_pct, tipo, vendas_acoes_mes=None, ja_vendido=0.0, fi_infra=False, bdr=False):
    """Estimativa do IR numa venda, pelas regras gerais para pessoa física (confirme com um contador). tipo é o de
    ir.tipo_ativo (acao, etf, etf_rf, fii ou None). Ações: a isenção de R$ 20 mil olha o TOTAL vendido em ações no mês
    (vendas_acoes_mes = as vendas de ações deste plano + ja_vendido, as já registradas no app), não cada venda."""
    if valor_venda <= 0: return None
    if fi_infra:
        return "FI-Infra: o lucro na venda é isento de IR para pessoa física (Lei 12.431)."
    if c == "renda_fixa" and tipo is None:
        if t in ("LCI_LCA", "POUPANCA"):
            return "LCI, LCA e poupança: o rendimento é isento de IR para pessoa física."
        return "Renda fixa: IR de 22,5% a 15% sobre o rendimento, conforme o tempo aplicado, descontado no resgate."
    if t == "DOLAR":
        return "Dólar: ganho com a variação do câmbio pode ser tributado; confira as regras do seu caso."
    regra = REGRA_IR["exterior" if t == "VOO" else tipo] if (t == "VOO" or tipo in REGRA_IR) else None
    if pl_pct is None:  # sem o preço médio não dá para saber se há lucro: nunca dizer que não há imposto
        return ("Sem o preço médio de compra, o app não sabe se há lucro nesta venda e não consegue estimar o IR: informe o "
                "preço médio na carteira." + (f" Regra: {regra}." if regra else ""))
    ganho = _ganho(valor_venda, pl_pct)
    if ganho <= 0:
        return "Sem lucro nesta posição: não há IR na venda" + (
            "." if tipo == "etf_rf" else " (o prejuízo pode abater lucros futuros da mesma categoria).")
    if tipo == "fii":
        return f"FII: 20% sobre o lucro, sem isenção. Lucro estimado de {brl(ganho)}, IR de ≈ {brl(ganho * .2)}."
    if t == "VOO":
        return f"Exterior: 15% sobre o lucro, apurado na declaração anual. IR de ≈ {brl(ganho * .15)} sobre lucro de {brl(ganho)}."
    if tipo == "etf_rf":
        return (f"ETF de renda fixa: de 15% a 25% sobre o lucro (conforme o prazo dos títulos do fundo), descontado na fonte, "
                f"sem DARF. Lucro estimado de {brl(ganho)}: IR de ≈ {brl(ganho * .15)} a {brl(ganho * .25)}.")
    if tipo != "acao":  # ETF de ações, de ouro (GOLD11) ou do exterior, e BDR: sem a isenção das ações
        return (f"{'BDR' if bdr else 'ETF'}: 15% sobre o lucro, sem a isenção de R$ 20 mil. "
                f"IR de ≈ {brl(ganho * .15)} sobre lucro de {brl(ganho)}.")
    total = valor_venda + ja_vendido if vendas_acoes_mes is None else vendas_acoes_mes
    partes = (["as outras vendas de ações deste plano"] if total - valor_venda - ja_vendido > 0.5 else []) + (
        [f"{brl(ja_vendido)} já vendidos em ações neste mês, pelas operações registradas no app"] if ja_vendido > 0.5 else [])
    soma = f", somando {' e '.join(partes)}" if partes else ""
    if total <= ISENCAO_ACOES:
        return (f"Ações: o total vendido em ações no mês fica em {brl(total)}{soma}, dentro do limite de R$ 20 mil: o lucro "
                f"(≈ {brl(ganho)}) é isento de IR, desde que você não venda outras ações neste mês nem compre e venda no mesmo dia.")
    return (f"Ações: o total vendido em ações no mês chega a {brl(total)}{soma}, acima de R$ 20 mil: 15% sobre o lucro. "
            f"IR de ≈ {brl(ganho * .15)} sobre lucro de {brl(ganho)}.")


def fatos_metricas(m, c):
    if not m: return []
    fs = []
    if (t := tendencia_txt(m)): fs.append(fato("Tendência", t))
    r12 = m.get("ret_12m")
    if r12 is not None: fs.append(fato("Retorno em 12 meses", pct(r12, sinal=True)))
    if m.get("ret_3a_aa") is not None: fs.append(fato("Retorno ao ano (3 anos)", pct(m["ret_3a_aa"], sinal=True)))
    vol = m.get("vol_aa", m.get("volatilidade_anual"))
    if vol is not None: fs.append(fato("Oscilação ao ano", pct(vol, 0), "abaixo de 20% é baixa; acima de 35%, alta"))
    q = m.get("queda_max_12m")
    if q is not None and q < -5: fs.append(fato("Maior queda em 12 meses", pct(q, 0)))
    dy = m.get("dy_12m", m.get("dividend_yield_12m"))
    if dy and c in ("acao", "fii"):
        fs.append(fato("Dividendos em 12 meses", pct(dy), "pode não se repetir" if alerta_dividendos(m, c) else ""))
    g = giro(m)
    if g is not None and c in GIRO_MIN:
        fs.append(fato("Negociado por dia", giro_txt(g),
                       f"pouco: abaixo de R$ {br(GIRO_MIN[c], 0)} milhões" if g < GIRO_MIN[c] else "liquidez boa"))
    rsi = m.get("rsi14")
    if rsi is not None: fs.append(fato("RSI (14 dias)", br(rsi, 0), "acima de 70: subiu rápido; abaixo de 30: caiu rápido"))
    return fs


def dica_isencao(venda, pl_pct, tipo, vendas_plano, ja_vendido=0.0):
    """Ações (não ETFs, BDRs nem FIIs): quem vende até R$ 20 mil em ações no mês, somando todas as vendas, tem o lucro
    isento. Se as vendas de ações do plano (vendas_plano) mais as já feitas no mês passam disso, dividir em meses evita o
    imposto. A conta é com o total do mês, não com cada venda (duas vendas de R$ 15 mil no mesmo mês pagam imposto)."""
    if tipo != "acao" or venda <= 0 or not pl_pct or pl_pct <= 0 or vendas_plano + ja_vendido <= ISENCAO_ACOES:
        return None
    folga = max(ISENCAO_ACOES - ja_vendido, 0.0)  # o que ainda cabe neste mês
    meses = (1 if folga > 0 else 0) + int(-(-max(vendas_plano - folga, 0) // ISENCAO_ACOES))
    quando = (f"em {meses} meses" if folga > 0 else
              ("no mês que vem" if meses == 1 else f"em {meses} meses, a partir do mês que vem")
              + " (as vendas deste mês já passam de R$ 20 mil)")
    return fato("Dica de IR", f"vender as ações {quando}, até R$ 20 mil por mês somando todas as vendas de ações",
                f"evita ≈ {brl(_ganho(venda, pl_pct) * .15, 0)} de imposto nesta venda")
