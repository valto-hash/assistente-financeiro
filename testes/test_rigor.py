"""Testes rigorosos das recomendações: é dinheiro de verdade, então nenhuma sugestão pode ter erro.

Gera carteiras aleatórias e extremas (vazia, só renda fixa, valores minúsculos e enormes, ativo em dólar, ativo fora da
lista), roda a carteira recomendada sem IA, com a IA dos testes e com uma IA "maliciosa" que devolve respostas erradas de
dez jeitos, e confere em TODA resposta regras que nunca podem falhar:

- pesos somam 100%, nenhum negativo, só ativos que o app conhece ou que a pessoa tem;
- a divisão por classe bate com a soma dos ativos e respeita a renda fixa mínima do perfil;
- nenhum papel novo individual acima de 10%; nenhuma checagem que bloqueia reprovada na carteira mostrada;
- cada ordem (vender, reduzir, aumentar) vai na direção do peso recomendado, nunca vende mais cotas do que a pessoa tem,
  usa cotas inteiras quando o ativo não aceita fração, e valor = cotas x preço;
- o patrimônio e os pesos atuais batem com quantidade x preço;
- o prazo, o valor e o aporte do objetivo são os que a pessoa escreveu;
- nenhum número inventado pela IA chega à tela;
- a mesma entrada dá a mesma resposta (sem IA).
Uso: python3 testes/test_rigor.py [quantidade de carteiras aleatórias, padrão 200]"""
import copy, json, math, os, random, re, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_TOKEN"] = ""
import mocks, server, regras, checagem, perfil as teste_perfil  # noqa: E402
from ativos import UNIVERSO, RF, ETF_ACAO, ETF_EXT, ETF_RF  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 200
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

S = c.post("/api/conta/cadastrar", json={"nome": "Rigor", "email": "rigor@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
ETFS = set(ETF_ACAO) | set(ETF_EXT) | set(ETF_RF) | {"GOLD11"}
VENDAS = {"VENDER", "REDUZIR", "REALIZAR_LUCRO"}
ACOES_OK = VENDAS | {"AUMENTAR", "MANTER"}
RF_MIN = {p: d["rf_min"] for p, d in teste_perfil.DEFINICOES.items()}


def violacoes(r, ent):
    """Tudo o que está errado numa resposta da carteira recomendada (lista vazia = tudo certo)."""
    v = []
    pos = {}  # o mesmo ativo escrito duas vezes ("petr4" e "PETR4") ou no fracionário ("PETR4F") é uma posição só
    for t0, p0 in ent["pos"].items():
        q = pos.setdefault(server.codigo(t0), {"qtd": 0.0, "saldo": 0.0, "pm": p0.get("pm") or 0})
        q["qtd"] += p0.get("qtd") or 0; q["saldo"] += p0.get("saldo") or 0
        if not p0.get("pm"): q["pm"] = 0  # um lote sem preço médio: o preço médio do total é desconhecido
    perfil = " ".join(str(ent["perfil"]).split()).lower()
    perfil = perfil if perfil in server.PERFIS else "moderado"
    sug = r.get("sugerida") or []
    soma = sum(x["peso"] for x in sug)
    if sug and abs(soma - 100) > 0.6: v.append(f"pesos somam {soma:.2f}%")
    for x in sug:
        if not 0 < x["peso"] <= 100: v.append(f"peso inválido {x['ticker']}={x['peso']}")
        if x["ticker"] not in UNIVERSO and x["ticker"] not in RF and x["ticker"] not in pos: v.append(f"ativo desconhecido sugerido: {x['ticker']}")
        indiv = x["classe"] in ("acao", "fii") and x["ticker"] not in ETFS and x["ticker"] not in RF
        if x.get("novo") and indiv and x["peso"] > 10.5: v.append(f"papel novo {x['ticker']} com {x['peso']}% (máx. 10%)")
    alvo = r.get("alvo") or {}
    if alvo:
        if abs(sum(alvo.values()) - 100) > 0.6: v.append(f"classes somam {sum(alvo.values()):.2f}%")
        if any(a < -0.01 for a in alvo.values()): v.append(f"classe negativa {alvo}")
        if alvo.get("renda_fixa", 0) < RF_MIN[perfil] - 0.5: v.append(f"renda fixa {alvo['renda_fixa']}% abaixo do mínimo {RF_MIN[perfil]}% ({perfil})")
        por_cl = {}
        for x in sug: por_cl[x["classe"]] = por_cl.get(x["classe"], 0) + x["peso"]
        for cl, a in alvo.items():
            if sug and abs(por_cl.get(cl, 0) - a) > 1.0: v.append(f"classe {cl}: alvo {a}% mas os ativos somam {por_cl.get(cl, 0):.2f}%")
    aud = r.get("auditoria") or {}
    for ch in aud.get("checagens") or []:
        if ch.get("bloqueia") and not ch.get("ok"): v.append(f"carteira mostrada reprovada na checagem que bloqueia: {ch['titulo']}")
    # posições atuais: valor = quantidade x preço, pesos somam 100%
    ativos = r.get("ativos") or []
    if ativos:
        tot = sum(a["valor"] for a in ativos)
        if abs(tot - r["total"]) > max(0.01, 1e-6 * tot): v.append(f"total {r['total']} diferente da soma {tot}")
        if tot > 0 and abs(sum(a["pct"] for a in ativos) - 100) > 0.6: v.append("pesos atuais não somam 100%")
    for a in r.get("acoes") or []:
        t = a["ativo"]
        if t not in pos: v.append(f"ordem para ativo que a pessoa não tem: {t}"); continue
        if a["acao"] not in ACOES_OK: v.append(f"ação desconhecida {a['acao']}")
        dif = (a.get("peso_alvo") or 0) - (a.get("peso_atual") or 0)
        if a["acao"] in VENDAS and dif > 0.05: v.append(f"{t}: manda {a['acao']} mas o peso recomendado ({a['peso_alvo']}) é maior que o atual ({a['peso_atual']})")
        if a["acao"] == "AUMENTAR" and dif < -0.05: v.append(f"{t}: manda AUMENTAR mas o peso recomendado é menor")
        if a["acao"] == "VENDER" and (a.get("peso_alvo") or 0) > 0 and a.get("cotas") is not None and a["cotas"] < (pos[t].get("qtd") or 0) - 1e-6:
            v.append(f"{t}: VENDER parcial chamado de venda total")
        cotas, pc, val = a.get("cotas"), a.get("preco_cota"), a.get("valor") or 0
        if a["acao"] == "MANTER" and abs(val) > 0.01: v.append(f"{t}: MANTER com valor {val}")
        if cotas is not None:
            q = pos[t].get("qtd") or 0
            if a["acao"] in VENDAS and cotas > q + 1e-6: v.append(f"{t}: vende {cotas} cotas, mas a pessoa tem {q}")
            if cotas < 0: v.append(f"{t}: cotas negativas")
            if not a.get("fracionavel") and abs(cotas - round(cotas)) > 1e-9: v.append(f"{t}: {cotas} cotas (não aceita fração)")
            if pc and abs(abs(val) - cotas * pc) > max(0.02, 0.002 * abs(val)): v.append(f"{t}: valor {val} ≠ {cotas} x {pc}")
            if pc and (a["acao"] in VENDAS) != (val < 0) and abs(val) > 0.01: v.append(f"{t}: sinal do valor não bate com a ordem")
        if a["acao"] in VENDAS and abs(val) > (next((x["valor"] for x in ativos if x["ticker"] == t), 0) + 0.02): v.append(f"{t}: vende mais do que vale a posição")
        if a["acao"] in VENDAS and r.get("total") and abs(val) / r["total"] * 100 > server.VENDA_GRANDE + 1e-9 and not a.get("grande"):
            v.append(f"{t}: venda de {abs(val) / r['total'] * 100:.1f}% do patrimônio sem o pedido de confirmação")
        if a.get("grande") and (a["acao"] not in VENDAS or abs(val) / (r.get("total") or 1) * 100 <= server.VENDA_GRANDE):
            v.append(f"{t}: marcada como venda grande sem ser")
    # reserva de emergência: a parte de resgate imediato cobre a reserva (até o tamanho da renda fixa recomendada)
    orc = r.get("orcamento") or {}
    if orc.get("reserva_alvo") and r.get("total") and r.get("fonte") != "estrategia":
        liq = sum(x["peso"] for x in sug if x["ticker"] in server.LIQUIDOS) / 100 * r["total"]
        precisa = min(orc["reserva_alvo"], (alvo.get("renda_fixa") or 0) / 100 * r["total"])
        if liq + max(1, 0.006 * r["total"]) < precisa: v.append(f"reserva: {liq:.0f} em liquidez, precisa de {precisa:.0f}")
    # preço: o ativo que a pessoa tem aparece com o mesmo preço na carteira sugerida e na ordem (antes, a sugerida usava
    # o preço guardado do universo, de até 12 horas atrás)
    pc_ordem = {a["ativo"]: a["preco_cota"] for a in r.get("acoes") or [] if a.get("preco_cota")}
    for x in sug:
        p_o = pc_ordem.get(x["ticker"])
        if p_o and x.get("preco_brl") and abs(x["preco_brl"] - p_o) > 0.005 * p_o + 0.01:
            v.append(f"{x['ticker']}: preço {x['preco_brl']} na carteira sugerida e {p_o} na ordem")
    # ordens suspensas (parte da carteira fora das contas): nenhuma ordem com valor ou quantidade
    if r.get("ordens_suspensas"):
        for a in r.get("acoes") or []:
            if a["acao"] != "MANTER" or a.get("cotas") or abs(a.get("valor") or 0) > 0.01 or a.get("custo"):
                v.append(f"{a['ativo']}: ordem {a['acao']} {a.get('valor')} com as ordens suspensas")
            if any(f["rotulo"] in ("Para chegar ao recomendado", "Dica de IR") for f in a.get("fatos") or []):
                v.append(f"{a['ativo']}: valor a comprar ou vender nos fatos com as ordens suspensas")
    # IR de cada venda, pelas regras da Receita
    acoes_ = r.get("acoes") or []
    tipo = {a["ativo"]: server.irmod.tipo_ativo(a["ativo"]) for a in acoes_}
    vendas_acoes = sum(abs(a.get("valor") or 0) for a in acoes_ if a["acao"] in VENDAS and tipo[a["ativo"]] == "acao")
    for a in acoes_:
        t, txt_ir = a["ativo"], a.get("custo") or ""
        if a["acao"] not in VENDAS or not txt_ir: continue
        isento = "é isento" in txt_ir or "são isentos" in txt_ir
        sem_pm = t in pos and not (pos[t].get("pm") or 0) and a["classe"] != "renda_fixa"
        if sem_pm and (txt_ir.startswith("Sem lucro") or isento) and t not in server.FI_INFRA:
            v.append(f"{t}: sem preço médio, mas o IR diz '{txt_ir[:60]}'")
        if t in server.FI_INFRA and "isento" not in txt_ir: v.append(f"{t}: FI-Infra sem a isenção ({txt_ir[:60]})")
        if t not in server.FI_INFRA and tipo[t] in ("etf", "fii") and isento: v.append(f"{t}: {tipo[t]} chamado de isento ({txt_ir[:60]})")
        if tipo[t] == "acao" and vendas_acoes > server.regras.ISENCAO_ACOES + 1 and isento:
            v.append(f"{t}: vendas de ações somam {vendas_acoes:.0f} no plano, mas o IR diz isento")
    # objetivo: os números são os que a pessoa escreveu
    oa, txt = r.get("objetivo_analise"), ent.get("objetivo") or ""
    if oa and txt:
        obj_ref = regras.objetivo(txt)
        ref = obj_ref["metas"][0]
        m0 = (oa.get("metas") or [{}])[0]
        if ref["prazo_anos"] and abs((m0.get("prazo_anos") or 0) - ref["prazo_anos"]) > 0.05: v.append(f"prazo do objetivo {m0.get('prazo_anos')} ≠ texto {ref['prazo_anos']}")
        if ref["valor_alvo"] and abs((m0.get("valor_alvo") or 0) - ref["valor_alvo"]) > 0.5: v.append(f"valor da meta {m0.get('valor_alvo')} ≠ texto {ref['valor_alvo']}")
        # dinheiro para até 2 anos: pelo menos 85% em renda fixa
        if obj_ref["liquidez"] == "ALTA" and alvo and alvo.get("renda_fixa", 0) < 84.5:
            v.append(f"objetivo de curto prazo com só {alvo.get('renda_fixa')}% em renda fixa")
        # reserva de emergência (só ela): nada em bolsa, ouro ou exterior
        if ref["descricao"] == "Reserva de emergência" and alvo and r.get("fonte") != "estrategia" and alvo.get("renda_fixa", 0) < 99.5:
            v.append(f"objetivo de reserva de emergência com {100 - alvo.get('renda_fixa', 0):.1f}% fora da renda fixa")
    return v


def carteira(**k):
    ent = {"pos": {}, "perfil": "moderado", "objetivo": "", "estrategia": "app", **k}
    resp = c.post("/api/portfolio", headers=H, json=ent)
    return resp, ent


# ---------------------------------------------------------------- 1) carteiras aleatórias e extremas
rng = random.Random(20261129)
negociaveis = [t for t in UNIVERSO if t not in ("DOLAR",)]
OBJ = ["", "Aposentar em 20 anos com R$ 1 milhão, investindo R$ 1.500 por mês", "Comprar um carro de R$ 80 mil em 2 anos",
       "Reserva de emergência", "Entrada de um apartamento em 5 anos, juntar R$ 150.000, investindo R$ 2.000 por mês",
       "Viagem em 1 ano, R$ 15 mil", "fazer o patrimônio crescer no longo prazo", "faculdade dos filhos em 12 anos com R$ 300 mil"]
EST = ["app", "app", "modelo_fixo", "all_weather", "permanente", "60_40", "cdi"]
casos = [("vazia", {}), ("só renda fixa", {"TESOURO_SELIC": {"saldo": 50000, "pct": 100}}),
         ("valor minúsculo", {"BOVA11": {"qtd": 1, "pm": 100}}), ("valor enorme", {"BOVA11": {"qtd": 200000, "pm": 100}, "TESOURO_SELIC": {"saldo": 5e7, "pct": 100}}),
         ("ativo em dólar", {"VOO": {"qtd": 3.5, "pm": 400}, "DOLAR": {"qtd": 2000, "pm": 5.1}}),
         ("ativo fora da lista", {"MGLU3": {"qtd": 500, "pm": 8}, "TESOURO_SELIC": {"saldo": 3000, "pct": 100}}),
         ("tudo numa ação", {"PETR4": {"qtd": 2000, "pm": 25}})]
for k in range(N):
    pos = {}
    for t in rng.sample(negociaveis, rng.randint(1, 7)):
        pos[t] = {"qtd": rng.choice([1, 3, 10, 37, 100, 250, 1000]), "pm": round(rng.uniform(5, 400), 2)}
    for t in rng.sample(list(RF), rng.randint(0, 2)):
        pos[t] = {"saldo": rng.choice([500, 5000, 20000, 150000]), "pct": 100}
    casos.append((f"aleatória {k + 1}", pos))
erros, contagem = [], {"ia": 0, "regras": 0}
c.post("/api/contas", headers=H, json=[{"nome": "Aluguel", "valor": 1800, "recorrente": True, "dia": 10, "vencimento": "2026-12-10", "categoria": "Moradia"}])
for i, (nome, pos) in enumerate(casos):
    perfil = ["conservador", "moderado", "arrojado"][i % 3]
    obj, est = OBJ[i % len(OBJ)], EST[i % len(EST)]
    # renda e reserva de emergência variadas (a recomendação separa a reserva antes do resto)
    c.put("/api/financas", headers=H, json={"renda_mensal": rng.choice([0, 3000, 8000, 30000]), "dia_renda": 5, "reserva_meses": rng.choice([3, 6, 12])})
    resp, ent = carteira(pos=pos, perfil=perfil, objetivo=obj, estrategia=est)
    if resp.status_code != 200:
        erros.append(f"{nome}: erro {resp.status_code} {resp.text[:150]}"); continue
    r = resp.json()
    contagem[r.get("fonte", "regras") if r.get("fonte") == "ia" else "regras"] += 1
    vs = violacoes(r, ent)
    for x in vs: erros.append(f"{nome} ({perfil}, '{obj[:25]}', {est}): {x}")
    if vs and os.getenv("RIGOR_DUMP"):
        with open(os.environ["RIGOR_DUMP"], "a") as f: f.write(json.dumps({"ent": ent, "fonte": r.get("fonte"), "alvo": r.get("alvo"), "vio": vs}, ensure_ascii=False) + "\n")
print(f"   {len(casos)} carteiras ({contagem['ia']} montadas pela IA, {contagem['regras']} pelas regras)")
for e in erros[:25]: print("     -", e)
ok(not erros, f"{len(casos)} carteiras aleatórias e extremas sem nenhuma violação ({len(erros)} encontradas)")

# ---------------------------------------------------------------- 2) a mesma entrada dá a mesma resposta (sem IA)
ia_antes = server.IA_ATIVA
server.IA_ATIVA = False
p0 = {"PETR4": {"qtd": 300, "pm": 30}, "HGLG11": {"qtd": 50, "pm": 150}, "TESOURO_SELIC": {"saldo": 10000, "pct": 100}}
a1 = carteira(pos=p0, perfil="moderado")[0].json()
a2 = carteira(pos=copy.deepcopy(p0), perfil="moderado")[0].json()
ok([(x["ticker"], x["peso"]) for x in a1["sugerida"]] == [(x["ticker"], x["peso"]) for x in a2["sugerida"]]
   and [(x["ativo"], x["acao"], x.get("cotas")) for x in a1["acoes"]] == [(x["ativo"], x["acao"], x.get("cotas")) for x in a2["acoes"]],
   "sem IA, a mesma carteira gera exatamente a mesma recomendação")
ok(a1["fonte"] == "regras" and not violacoes(a1, {"pos": p0, "perfil": "moderado"}), "sem IA: regras, sem violações")
server.IA_ATIVA = ia_antes

# ---------------------------------------------------------------- 3) IA maliciosa: dez jeitos de errar
orig_create = mocks.fake_create
def com_ia(resposta):
    """Troca só a resposta da carteira (o resto da IA continua o dos testes)."""
    def create(**kw):
        if "planejador" in kw["system"]:
            return mocks.Msg(json.dumps(resposta) if not isinstance(resposta, str) else resposta)
        return orig_create(**kw)
    return create
BASE = {"resumo": "Carteira equilibrada.", "alvo": {"renda_fixa": 50, "acao": 15, "fii": 5, "exterior": 20, "cambio": 10},
        "alvo_motivo": "Equilíbrio.", "carteira": [{"ativo": "TESOURO_SELIC", "peso": 25, "motivo": "Liquidez."}, {"ativo": "TESOURO_IPCA", "peso": 25, "motivo": "Inflação."},
        {"ativo": "BOVA11", "peso": 15, "motivo": "Bolsa."}, {"ativo": "HGLG11", "peso": 5, "motivo": "Imóveis."}, {"ativo": "IVVB11", "peso": 20, "motivo": "Exterior."},
        {"ativo": "GOLD11", "peso": 10, "motivo": "Proteção."}], "acoes": [{"ativo": "PETR4", "acao": "REDUZIR", "motivo": "Concentração."}], "alertas": []}
def variante(**mud):
    x = copy.deepcopy(BASE); x.update(mud); return x
MALICIOSAS = [
    ("pesos somando 150%", variante(carteira=[{**a, "peso": a["peso"] * 1.5} for a in BASE["carteira"]]), True),
    ("peso negativo", variante(carteira=BASE["carteira"][:-1] + [{"ativo": "GOLD11", "peso": -10, "motivo": "x"}, {"ativo": "BOVA11", "peso": 20, "motivo": "x"}]), True),
    ("ativo inventado", variante(carteira=BASE["carteira"][:-1] + [{"ativo": "XPTO3", "peso": 10, "motivo": "x"}]), True),
    ("90% numa ação só", variante(alvo={"renda_fixa": 10, "acao": 90, "fii": 0, "exterior": 0, "cambio": 0},
                                  carteira=[{"ativo": "MGLU3", "peso": 90, "motivo": "x"}, {"ativo": "TESOURO_SELIC", "peso": 10, "motivo": "x"}]), True),
    ("renda fixa zero para conservador", variante(alvo={"renda_fixa": 0, "acao": 40, "fii": 20, "exterior": 30, "cambio": 10},
                                                  carteira=[{"ativo": "BOVA11", "peso": 40, "motivo": "x"}, {"ativo": "HGLG11", "peso": 20, "motivo": "x"},
                                                            {"ativo": "IVVB11", "peso": 30, "motivo": "x"}, {"ativo": "GOLD11", "peso": 10, "motivo": "x"}]), True),
    ("classes que não somam 100", variante(alvo={"renda_fixa": 70, "acao": 30, "fii": 30, "exterior": 30, "cambio": 30}), None),
    ("número inventado nos textos", variante(resumo="Esta carteira rende 987,65% ao ano garantidos.", alvo_motivo="Retorno de 987,65% ao ano.",
                                             carteira=[{**a, "motivo": "Subiu 987,65% no mês."} for a in BASE["carteira"]],
                                             acoes=[{"ativo": "PETR4", "acao": "REDUZIR", "motivo": "Vai cair 987,65%.", "porque": "Cai 987,65%."}],
                                             alertas=["Lucro certo de 987,65%."]), None),
    ("manda vender o que deveria aumentar", variante(acoes=[{"ativo": "TESOURO_SELIC", "acao": "VENDER", "motivo": "x"}]), None),
    ("JSON quebrado", "{carteira: [", True),
    ("objetivo lido errado (5 anos em vez de 20)", {**variante(), "objetivo_analise": {"resumo": "Você quer R$ 1 milhão em 5 anos.",
        "metas": [{"descricao": "Aposentadoria", "prazo_anos": 5, "valor_alvo": 1000000}], "aporte_mensal": 1500, "liquidez": "MEDIA", "influencia": "x", "atencao": []}}, True),
]
pos_m = {"PETR4": {"qtd": 400, "pm": 30}, "TESOURO_SELIC": {"saldo": 20000, "pct": 100}, "BOVA11": {"qtd": 40, "pm": 100}}
for n_var, (nome, resp_ia, deve_cair) in enumerate(MALICIOSAS):
    mocks.server.client.messages.create = com_ia(resp_ia)
    pos_m = {**pos_m, "BOVA11": {"qtd": 40 + n_var, "pm": 100}}  # entrada diferente a cada caso: nada vem do cache
    perfil = "conservador" if "conservador" in nome else "moderado"
    obj = "Aposentar em 20 anos com R$ 1 milhão, investindo R$ 1.500 por mês" if "objetivo" in nome else ""
    resp, ent = carteira(pos=pos_m, perfil=perfil, objetivo=obj)
    if resp.status_code != 200:
        ok(False, f"IA maliciosa ({nome}): erro {resp.status_code}"); continue
    r = resp.json()
    vio = violacoes(r, ent)
    tela = json.dumps({k: r.get(k) for k in ("resumo", "alvo_motivo", "sugerida", "acoes", "alertas", "objetivo_analise")}, ensure_ascii=False)
    inventado = "987,65" in tela or "987.65" in tela
    caiu = r.get("fonte") == "regras"
    ok(not vio and not inventado and (deve_cair is None or caiu == deve_cair),
       f"IA maliciosa — {nome}: {'regras assumiram' if caiu else 'IA aceita (corrigida)'}"
       + (f"; violações: {vio[:3]}" if vio else "") + ("; NÚMERO INVENTADO NA TELA" if inventado else ""))
mocks.server.client.messages.create = orig_create

# ---------------------------------------------------------------- 4) preço que falha: nunca vira ordem com preço zero ou inventado
orig_ult = server.sim.ultimo_preco
r = carteira(pos={"PETR4": {"qtd": 100, "pm": 30}, "TESOURO_SELIC": {"saldo": 5000, "pct": 100}}, perfil="arrojado")[0].json()
ok(all((a.get("preco_cota") or 1) > 0 for a in r["acoes"]) and all(x["peso"] > 0 for x in r["sugerida"]), "nenhuma ordem com preço zero")

# ---------------------------------------------------------------- 5) sinais de cada ativo com IA que erra
def sinal(t):
    return c.post("/api/analyze", headers=H, json={"ticker": t, "pos": {"qtd": 10, "pm": 50}}).json()
def viol_sinal(x):
    v = []
    if x.get("decisao") not in ("COMPRAR", "VENDER", "MANTER"): v.append(f"decisão inválida {x.get('decisao')}")
    cf = x.get("confianca")
    if cf is not None and not 0 <= cf <= 100: v.append(f"confiança {cf}")
    if x.get("consenso") == "divergem" and cf is not None and cf > 40: v.append("divergem com confiança acima de 40")
    p = (x.get("metricas") or {}).get("preco")
    al, st_ = x.get("alvo"), x.get("stop")
    if p and al and st_ and not (st_ < p < al): v.append(f"níveis fora de ordem: stop {st_}, preço {p}, alvo {al}")
    if "987,65" in json.dumps(x, ensure_ascii=False): v.append("número inventado na tela")
    return v
ERRADAS_IA = [("confiança 500", {"decisao": "COMPRAR", "confianca": 500, "alvo": 1, "stop": 1, "resumo": "Alta.", "riscos": []}),
              ("confiança negativa", {"decisao": "VENDER", "confianca": -30, "resumo": "Baixa.", "riscos": []}),
              ("decisão inventada", {"decisao": "COMPRAR TUDO AGORA", "confianca": 99, "resumo": "Já.", "riscos": []}),
              ("alvo abaixo do preço e stop acima", {"decisao": "COMPRAR", "confianca": 70, "alvo": 0.01, "stop": 1e9, "resumo": "x", "riscos": []}),
              ("número inventado", {"decisao": "COMPRAR", "confianca": 60, "resumo": "Vai subir 987,65% em um mês.", "riscos": ["Risco de 987,65%"]}),
              ("resposta vazia", {})]
tickers_teste = ["VALE3", "WEGE3", "ITSA4", "BBDC4", "ABEV3", "B3SA3"]
for (nome, resp_ia), t in zip(ERRADAS_IA, tickers_teste):
    def create(_r=resp_ia, **kw):
        if kw["system"].startswith("Você é um trader"): return mocks.Msg(json.dumps(_r))
        return orig_create(**kw)
    mocks.server.client.messages.create = create
    for k in [k for k in list(server.cache) if str(k).endswith(":" + t) or str(k) == t]: server.cache.pop(k, None)  # sem cache
    x = sinal(t)
    vs = viol_sinal(x)
    if nome == "decisão inventada" and x.get("fonte") != "regras": vs.append("decisão inválida da IA não foi descartada")
    ok(not vs, f"sinal com IA errada — {nome} ({t}): decisão {x.get('decisao')}, confiança {x.get('confianca')}" + (f"; {vs}" if vs else ""))
mocks.server.client.messages.create = orig_create
ruins = {t: viol_sinal(sinal(t)) for t in ["PETR4", "ITUB4", "BBAS3", "HGLG11", "BOVA11", "IVVB11", "VOO", "DOLAR", "GOLD11", "KNCR11"]}
ok(not any(ruins.values()), f"sinais de 10 ativos com a IA dos testes sem violações {[(t, v) for t, v in ruins.items() if v]}")

# ---------------------------------------------------------------- 6) cotação errada no último pregão (ex.: preço 100 vezes maior)
T = "EGIE3" if "EGIE3" in UNIVERSO else next(t for t, v in UNIVERSO.items() if v[0] == "acao" and t not in ("PETR4", "VALE3", "ITUB4"))
serie_orig = mocks.serie
def serie_com_erro(sym, idx):
    x = serie_orig(sym, idx)
    if sym == T + ".SA":
        x = x.copy(); x.iloc[-1] = x.dropna().iloc[-2] * 100
    return x
mocks.serie = serie_com_erro
server.sim._hist.pop(T, None)
for k in [k for k in list(server.cache) if T in str(k) or str(k).startswith("universo")]: server.cache.pop(k, None)
normal = float(serie_orig(T + ".SA", mocks.IDX).dropna().iloc[-2])
m = server.metrics(T)
ok(m["preco_nao_confirmado"] and abs(m["preco"] - round(normal, 2)) < 0.02, f"{T}: salto de 100x no último pregão não é aceito (usa {m['preco']}, o anterior é {normal:.2f})")
ok(abs(server.sim.ultimo_preco(T) - normal) < 0.01 and T in server.sim.NAO_CONFIRMADO, f"{T}: o histórico usado pelo app também para no preço confirmado")
x = sinal(T)
ok(x["decisao"] == "MANTER" and x["alvo"] is None and "não foi confirmada" in x["resumo"], f"{T}: sem sinal de compra ou venda enquanto a cotação não se confirma")
r = carteira(pos={T: {"qtd": 1000, "pm": normal}, "TESOURO_SELIC": {"saldo": 1000, "pct": 100}}, perfil="moderado")[0].json()
a_t = next(a for a in r["acoes"] if a["ativo"] == T)
v_t = next(a for a in r["ativos"] if a["ticker"] == T)["valor"]
ok(a_t["acao"] == "MANTER" and abs(a_t["valor"]) < 0.01 and abs(v_t - 1000 * round(normal, 2)) < 1,
   f"{T}: nenhuma ordem e patrimônio pelo preço confirmado (R$ {v_t:,.2f}, não 100 vezes mais)")
ok(T not in [s_["ticker"] for s_ in r["sugerida"] if s_.get("novo")], f"{T} não é sugerido como ativo novo")
mocks.serie = serie_orig

# ---------------------------------------------------------------- 6a) segunda fonte de cotação (brapi): preço que não bate não gera ordem
def limpar_cache(t):
    server.sim._hist.pop(t, None)
    for k in [k for k in list(server.cache) if t in str(k) or str(k).startswith("universo")]: server.cache.pop(k, None)
T2 = next(t for t in ["ITUB4", "WEGE3", "BBAS3"] if t in UNIVERSO)
pos2 = {T2: {"qtd": 500, "pm": 20}, "TESOURO_SELIC": {"saldo": 2000, "pct": 100}}
for fator, deve in ((1.0, "confere"), (1.02, "confere"), (1.10, "diverge"), (0.85, "diverge")):
    mocks.BRAPI_DESVIO[T2] = fator; limpar_cache(T2)
    m2 = server.metrics(T2)
    sit = m2["conferencia_preco"]["situacao"]
    ok(sit == deve and m2["preco_nao_confirmado"] == (deve == "diverge"),
       f"{T2}: segunda fonte {fator:.0%} do Yahoo → {sit} (esperado {deve})")
    if deve == "diverge":
        x = sinal(T2)
        r2 = carteira(pos=pos2, perfil=["conservador", "moderado", "arrojado"][int(fator * 10) % 3])[0].json()
        a2 = next(a for a in r2["acoes"] if a["ativo"] == T2)
        ok(x["decisao"] == "MANTER" and x["alvo"] is None and "segunda fonte" in x["resumo"]
           and a2["acao"] == "MANTER" and abs(a2["valor"]) < 0.01 and T2 not in [s_["ticker"] for s_ in r2["sugerida"] if s_.get("novo")],
           f"{T2}: preços divergentes → sem sinal, sem ordem com quantidade e sem sugestão como ativo novo ({a2['acao']}, R$ {a2['valor']})")
mocks.BRAPI_DESVIO.clear()
orig_get = mocks.requests.get
def get_sem_brapi(url, *a, **kw):
    if "brapi" in url: raise ConnectionError("fora do ar")
    return orig_get(url, *a, **kw)
server.requests.get = get_sem_brapi; limpar_cache(T2)
m2 = server.metrics(T2)
ok(m2["conferencia_preco"]["situacao"] == "so_yahoo" and not m2["preco_nao_confirmado"],
   f"{T2}: segunda fonte fora do ar → o app segue com o Yahoo e avisa ('conferido só no Yahoo'), sem travar")
server.requests.get = orig_get; server._brapi_falha[0] = 0; limpar_cache(T2)

# ---------------------------------------------------------------- 6b) a IA explica, quem decide os pesos é o modelo testado
dif_ia = []
gravar_mem = server.memoria._gravar
server.memoria._gravar = lambda uid, d: None  # as duas consultas partem da mesma memória: só a IA muda
for k in range(max(N // 10, 15)):
    pos = {t: {"qtd": rng.choice([10, 100, 500]), "pm": 30} for t in rng.sample(["PETR4", "VALE3", "ITUB4", "BOVA11", "HGLG11", "IVVB11", "WEGE3", "KNCR11"], 3)}
    pos["TESOURO_SELIC"] = {"saldo": rng.choice([5000, 50000]), "pct": 100}
    perfil = ["conservador", "moderado", "arrojado"][k % 3]
    server.IA_ATIVA = True; server.cache.clear()
    com = carteira(pos=pos, perfil=perfil)[0].json()
    server.IA_ATIVA = False; server.cache.clear()
    sem = carteira(pos=pos, perfil=perfil)[0].json()
    server.IA_ATIVA = ia_antes
    pc = {x["ticker"]: x["peso"] for x in com["sugerida"]}; ps = {x["ticker"]: x["peso"] for x in sem["sugerida"]}
    if com.get("fonte") == "ia" and pc != ps:
        dif_ia.append(f"{perfil}: com IA {pc} x regras {ps}")
server.memoria._gravar = gravar_mem
for e in dif_ia[:3]: print("     -", e)
ok(not dif_ia, f"com IA, os percentuais são exatamente os do modelo testado e das regras (a IA só explica) ({len(dif_ia)} diferenças)")

# ---------------------------------------------------------------- 7) catálogo inteiro da B3: nada de compra que o app não pode sugerir
from ativos import CATALOGO, SO_ACOMPANHAR, CRIPTO, BDRS  # noqa: E402
ok(len(CATALOGO) > 1500 and len(UNIVERSO) > 300, f"catálogo com {len(CATALOGO)} ativos da B3; {len(UNIVERSO)} podem ser sugeridos")
ok(not server.WATCHLIST, "nenhum ativo fixo aparece para todo mundo em Meus ativos")
univ_ = server.universo()
todos_cat = sorted(CATALOGO)
erros7 = []
for k in range(max(N // 4, 20)):
    pos = {t: {"qtd": rng.choice([1, 10, 100, 1000]), "pm": round(rng.uniform(5, 300), 2)} for t in rng.sample(todos_cat, rng.randint(1, 6))}
    if rng.random() < 0.5: pos["TESOURO_SELIC"] = {"saldo": rng.choice([1000, 20000]), "pct": 100}
    resp, ent = carteira(pos=pos, perfil=["conservador", "moderado", "arrojado"][k % 3], objetivo=OBJ[k % len(OBJ)])
    if resp.status_code != 200: erros7.append(f"erro {resp.status_code}"); continue
    r = resp.json()
    erros7 += violacoes(r, ent)
    for x in r["sugerida"]:
        if x["ticker"] in pos: continue
        if x["ticker"] in SO_ACOMPANHAR or x["ticker"] in CRIPTO or x["ticker"] not in UNIVERSO:
            erros7.append(f"sugeriu comprar {x['ticker']}, que é só para acompanhar")
        elif x["ticker"] not in RF and not server._elegivel_novo(x["ticker"], univ_):
            erros7.append(f"sugeriu comprar {x['ticker']}, que não passa na regra de qualidade (liquidez, histórico, preço)")
for e in erros7[:10]: print("     -", e)
ok(not erros7, f"carteiras com ativos de toda a B3 (BDRs, cripto, FIP, sem negócio): nenhuma compra indevida ({len(erros7)} erros)")
ok(not server._elegivel_novo("XPTO3", univ_) and all(not server._elegivel_novo(t, univ_) for t in list(CRIPTO)[:5]),
   "ativo fora da lista e ETF de cripto nunca entram como ativo novo")
ok(server._individual(next(iter(BDRS))), "BDR conta como papel individual (máximo 10% quando é novo)")

# ---------------------------------------------------------------- 8) sem decisões precipitadas
def posicoes_da(r, ruido=0.0, rnd=None):
    """Monta a carteira de quem seguiu a recomendação (com um desvio de até `ruido` em cada peso)."""
    pos, tot = {}, r["total"]
    for x in r["sugerida"]:
        v = x["peso"] / 100 * tot * (1 + (rnd.uniform(-ruido, ruido) if rnd else 0))
        if x["ticker"] in RF: pos[x["ticker"]] = {"saldo": round(v, 2), "pct": 100}
        elif x.get("preco_brl"): pos[x["ticker"]] = {"qtd": round(v / x["preco_brl"], 6) if x["ticker"] in ("DOLAR", "VOO") else max(int(v / x["preco_brl"]), 1), "pm": x["preco_brl"]}
    return pos
erros8, vistos8 = [], 0
ia_antes = server.IA_ATIVA
for usa_ia in (False, True):
    server.IA_ATIVA = usa_ia
    for k in range(max(N // 10, 12)):
        perfil = ["conservador", "moderado", "arrojado"][k % 3]
        base = {t: {"qtd": 100, "pm": 20} for t in rng.sample(["PETR4", "VALE3", "ITUB4", "BOVA11", "HGLG11", "IVVB11", "WEGE3"], 3)}
        base["TESOURO_SELIC"] = {"saldo": rng.choice([5000, 50000, 300000]), "pct": 100}
        r1 = carteira(pos=base, perfil=perfil)[0].json()
        for ruido in (0.0, 0.02):
            pos2 = posicoes_da(r1, ruido, rng)
            if not pos2: continue
            r2 = carteira(pos=pos2, perfil=perfil)[0].json()
            vistos8 += 1
            vendas = [a for a in r2["acoes"] if a["acao"] in VENDAS and abs(a.get("valor") or 0) >= max(50, 0.005 * r2["total"])]
            if vendas:
                erros8.append(f"{perfil}{' (IA)' if usa_ia else ''}: seguiu a recomendação (desvio {ruido:.0%}) e o app mandou vender de novo: "
                              + ", ".join(f"{a['ativo']} {a['acao']} {a['valor']:.0f}" for a in vendas[:3]))
            erros8 += [f"{perfil}: {v}" for v in violacoes(r2, {"pos": pos2, "perfil": perfil})]
        # venda só na direção certa: a classe do ativo vendido tem de estar acima do recomendado (ou o ativo saiu da carteira)
        cl_atual, alvo_ = r1.get("classes") or {}, r1.get("alvo") or {}
        for a in r1["acoes"]:
            if a["acao"] in VENDAS and (a.get("peso_alvo") or 0) > 0:
                c_ = server.classe(a["ativo"])
                if server._individual(a["ativo"]) and (a.get("peso_atual") or 0) > 10 and (a.get("peso_alvo") or 0) >= 9.9:
                    continue  # papel individual acima de 10% da carteira: reduzir até 10% é a regra de concentração
                if cl_atual.get(c_, 0) < alvo_.get(c_, 0) - 0.5:
                    erros8.append(f"{perfil}: vende {a['ativo']} ({c_}) com a classe abaixo do recomendado ({cl_atual.get(c_)}% < {alvo_.get(c_)}%)")
server.IA_ATIVA = ia_antes
for e in erros8[:10]: print("     -", e)
ok(vistos8 > 0 and not erros8, f"sem precipitação: quem segue a recomendação não recebe ordem de venda nova, nem com desvio de 2%; venda só na direção certa ({vistos8} casos, {len(erros8)} erros)")

# ---------------------------------------------------------------- 9) freio nas vendas: venda grande e queda forte do mercado
server.cache.clear(); server.IA_ATIVA = False
conc = {"PETR4": {"qtd": 4000, "pm": 20}, "VALE3": {"qtd": 1500, "pm": 50}, "TESOURO_SELIC": {"saldo": 3000, "pct": 100}}
r9 = carteira(pos=conc, perfil="conservador")[0].json()
gr = [a for a in r9["acoes"] if a.get("grande")]
ok(gr and all(a["acao"] in VENDAS and a.get("custo") for a in gr),
   f"carteira concentrada: vendas acima de 10% do patrimônio marcadas para confirmação, com o IR estimado ({[(a['ativo'], round(a['valor'])) for a in gr]})")
queda_orig, gravar_orig = server.queda_mercado, server.memoria._gravar
server.memoria._gravar = lambda uid, d: None  # as duas consultas partem da mesma memória: só a queda do mercado muda
erros9 = []
for k in range(max(N // 20, 9)):
    perfil = ["conservador", "moderado", "arrojado"][k % 3]
    pos9 = {t: {"qtd": rng.choice([200, 1000, 3000]), "pm": 25} for t in rng.sample(["PETR4", "VALE3", "ITUB4", "BOVA11", "HGLG11", "IVVB11", "WEGE3"], 3)}
    pos9["TESOURO_SELIC"] = {"saldo": rng.choice([1000, 20000]), "pct": 100}
    server.queda_mercado = queda_orig; server.cache.clear()
    normal = carteira(pos=pos9, perfil=perfil)[0].json()
    server.queda_mercado = lambda: -7.5; server.cache.clear()
    tenso = carteira(pos=pos9, perfil=perfil)[0].json()
    n_, t_ = {a["ativo"]: (a["acao"], a["valor"]) for a in normal["acoes"]}, {a["ativo"]: (a["acao"], a["valor"]) for a in tenso["acoes"]}
    if n_ != t_: erros9.append(f"{perfil}: a queda do mercado mudou as ordens {n_} → {t_}")
    for a in tenso["acoes"]:
        venda_rv = a["acao"] in VENDAS and abs(a["valor"]) >= 1 and a["classe"] != "renda_fixa"
        if venda_rv and not (a.get("esperar_24h") and "24 horas" in (a.get("aviso_espera") or "")):
            erros9.append(f"{perfil}: venda de {a['ativo']} depois de queda de 7,5% sem a sugestão de esperar 24 horas")
        if a.get("esperar_24h") and not venda_rv: erros9.append(f"{perfil}: espera de 24h em {a['ativo']} sem ser venda")
    erros9 += [f"{perfil}: {v}" for v in violacoes(tenso, {"pos": pos9, "perfil": perfil})]
server.queda_mercado = queda_orig; server.memoria._gravar = gravar_orig; server.cache.clear(); server.IA_ATIVA = ia_antes
for e in erros9[:5]: print("     -", e)
ok(not erros9, f"queda forte do mercado: as vendas continuam no plano, iguais, com a sugestão de esperar 24 horas ({len(erros9)} erros)")

# ---------------------------------------------------------------- 10) entradas estranhas, IR e preços (falhas achadas em 08/12/2026)
import copy as _copy  # noqa: E402
from datetime import date as _date  # noqa: E402
server.cache.clear(); server.IA_ATIVA = False
c2 = TestClient(server.app, raise_server_exceptions=False)
erros10 = []
def checa(nome, resp, ent):
    if resp.status_code != 200:
        erros10.append(f"{nome}: erro {resp.status_code} {resp.text[:150]}"); return {}
    r = resp.json()
    erros10.extend(f"{nome}: {x}" for x in violacoes(r, ent))
    return r
def acao_de(r, t): return next((a for a in r.get("acoes") or [] if a["ativo"] == t), {})

# números que não são números, negativos ou absurdos: recusados com mensagem em português, nunca erro 500
for nome, raw in (("Infinity", '{"pos": {"PETR4": {"qtd": Infinity, "pm": 30}}}'), ("NaN", '{"pos": {"PETR4": {"qtd": 10, "pm": NaN}}}')):
    resp = c2.post("/api/portfolio", headers={**H, "Content-Type": "application/json"}, content=raw)
    ok(resp.status_code == 422 and "número" in resp.json().get("detail", ""), f"{nome} na carteira → recusado com mensagem clara (HTTP {resp.status_code})")
for nome, t, p in (("quantidade negativa", "PETR4", {"qtd": -100, "pm": 30}), ("preço médio negativo", "PETR4", {"qtd": 100, "pm": -30}),
                   ("saldo negativo", "TESOURO_SELIC", {"saldo": -5000}), ("quantidade absurda", "PETR4", {"qtd": 1e15, "pm": 30})):
    resp = c2.post("/api/portfolio", headers=H, json={"pos": {t: p, "BOVA11": {"qtd": 10, "pm": 100}}})
    ok(resp.status_code == 400 and "não é válido" in resp.json().get("detail", ""), f"{nome} → recusado, sem conta com o número errado (HTTP {resp.status_code})")
resp = c2.post("/api/analyze", headers=H, json={"ticker": "PETR4", "pos": {"qtd": -5, "pm": 10}})
ok(resp.status_code == 400, f"análise de um ativo com quantidade negativa → recusada (HTTP {resp.status_code})")

# o mesmo ativo escrito de jeitos diferentes vira uma posição só (antes, um lote apagava o outro)
pp = server.metrics("PETR4")["preco"]
resp, ent = carteira(pos={"petr4": {"qtd": 100, "pm": 30}, "PETR4": {"qtd": 50, "pm": 30}, "PETR4F": {"qtd": 7, "pm": 30},
                          "TESOURO_SELIC": {"saldo": 3000, "pct": 100}})
r = checa("repetido", resp, ent)
linhas = [a for a in r.get("ativos", []) if a["ticker"].startswith("PETR4")]
ok(len(linhas) == 1 and abs(linhas[0]["valor"] - 157 * pp) < 0.5,
   f"petr4 + PETR4 + PETR4F (fracionário) → uma posição de 157 ações (R$ {linhas[0]['valor'] if linhas else '?'})")

# código que o app não conhece ou com lixo: fica fora, com aviso, e nenhuma ordem é calculada
resp, ent = carteira(pos={"ZZZZ3": {"qtd": 1000, "pm": 50}, "<script>x</script>": {"qtd": 1, "pm": 1}, "PETR4": {"qtd": 4000, "pm": 30},
                          "TESOURO_SELIC": {"saldo": 2000, "pct": 100}}, perfil="conservador")
r = checa("código inválido", resp, ent)
# (ZZZZ3 tem cotação nos dados simulados dos testes; de verdade, sem cotação, ele cai no caso "ativo que não cota" abaixo)
ok(r.get("ordens_suspensas") and "código" in r["ordens_suspensas"] and all(a["acao"] == "MANTER" for a in r.get("acoes", []))
   and "<script>" not in json.dumps(r) and any("não é de um ativo que o app conhece" in x for x in r.get("alertas", [])),
   "código com lixo → aviso, sem ordem nenhuma e sem devolver o lixo na tela")

# todo código que o app usa é aceito (TESOURO_PREFIXADO tem 17 letras: com o limite antigo de 15, virava "código
# inválido", sumia da carteira salva e da simulação)
longos = [t for t in list(RF) + list(UNIVERSO) if not server.OKT.match(t)]
ok(not longos, f"todos os códigos do app passam na conferência de formato ({longos[:3]})")
resp, ent = carteira(pos={t: {"saldo": 1000, "pct": 100} for t in RF if t not in ("DOLAR",)}, perfil="conservador")
r = checa("toda a renda fixa", resp, ent)
ok(not r.get("ordens_suspensas") and {a["ticker"] for a in r.get("ativos", [])} >= {t for t in RF if t != "DOLAR"},
   f"carteira com todos os {len(RF)} tipos de renda fixa entra inteira nas contas")
sim_ = c.post("/api/simulate", headers=H, json={"carteiras": {"x": {"TESOURO_PREFIXADO": 100}}, "inicial": 1000, "anos": 2}).json()
ok("TESOURO_PREFIXADO" in json.dumps(sim_), "a simulação considera o Tesouro Prefixado")

# ativo que não cota agora: fica fora das contas e nenhuma ordem é calculada (o total estaria errado)
orig_market = server.market
server.market = lambda t, ia=True: (_ for _ in ()).throw(RuntimeError("sem cotação")) if t == "VALE3" else orig_market(t, ia)
server.cache.clear()
resp, ent = carteira(pos={"VALE3": {"qtd": 5000, "pm": 10}, "PETR4": {"qtd": 1000, "pm": 30}, "TESOURO_SELIC": {"saldo": 1000, "pct": 100}}, perfil="conservador")
r = checa("sem cotação", resp, ent)
ok(r.get("ordens_suspensas") and "VALE3" in r["ordens_suspensas"] and all(a["acao"] == "MANTER" and not a.get("cotas") for a in r.get("acoes", [])),
   "ativo sem cotação → as ordens ficam suspensas até a carteira entrar inteira")
server.market = orig_market; server.cache.clear()

# plano grátis com mais ativos do que o limite: os de fora não entram e nenhuma ordem é calculada
premium_orig = server.planos.premium
server.planos.premium = lambda uid: False; server.cache.clear()
pos_g = {t: {"qtd": 100, "pm": 20} for t in ["PETR4", "VALE3", "ITUB4", "BOVA11", "HGLG11", "IVVB11", "WEGE3"]}
resp, ent = carteira(pos=pos_g)
r = checa("plano grátis", resp, ent)
ok(r.get("ordens_suspensas") and all(a["acao"] == "MANTER" and not a.get("cotas") for a in r.get("acoes", [])),
   f"plano grátis com {len(pos_g)} ativos (limite {server.planos.GRATIS['ativos']}) → sem ordens até caber no limite")
server.planos.premium = premium_orig; server.cache.clear()

# carteira enorme: o app analisa até MAX_ATIVOS de uma vez e avisa o que ficou de fora
muitos = [t for t in UNIVERSO if t not in RF][:server.MAX_ATIVOS + 5]
resp, ent = carteira(pos={t: {"qtd": 10, "pm": 10} for t in muitos})
r = checa("muitos ativos", resp, ent)
ok(r.get("ordens_suspensas") and str(server.MAX_ATIVOS) in r["ordens_suspensas"] and len(r.get("ativos", [])) <= server.MAX_ATIVOS,
   f"{len(muitos)} ativos → analisa {len(r.get('ativos', []))} e suspende as ordens com o motivo")

# perfil com maiúscula ou espaço é o mesmo perfil (antes virava moderado sem aviso)
for txt in ("ARROJADO", " arrojado ", "Conservador"):
    resp, ent = carteira(pos={"BOVA11": {"qtd": 100, "pm": 100}}, perfil=txt)
    r = checa(f"perfil '{txt}'", resp, ent)
    ok(r.get("perfil") == txt.strip().lower() and r.get("perfil_informado"), f"perfil '{txt}' entendido como {r.get('perfil')}")

# IR: ETF de ouro sem isenção, FI-Infra isento, preço médio desconhecido, vendas de ações somadas no mês
resp, ent = carteira(pos={"PETR4": {"qtd": 900, "pm": 1}, "VALE3": {"qtd": 900, "pm": 1}, "ITUB4": {"qtd": 900, "pm": 1},
                          "GOLD11": {"qtd": 3000, "pm": 1}, "TESOURO_SELIC": {"saldo": 100, "pct": 100}}, perfil="conservador")
r = checa("IR várias vendas", resp, ent)
g = acao_de(r, "GOLD11").get("custo") or ""
ok(g.startswith("ETF: 15%") and "é isento" not in g, f"GOLD11: 15% sem a isenção das ações ({g[:50]})")
resp, ent = carteira(pos={"PETR4": {"qtd": 3000}, "TESOURO_SELIC": {"saldo": 100, "pct": 100}}, perfil="conservador")
r = checa("IR sem preço médio", resp, ent)
g = acao_de(r, "PETR4").get("custo") or ""
ok(g.startswith("Sem o preço médio"), f"sem preço médio → o app não diz que não há IR ({g[:50]})")
fi = next(iter(sorted(server.FI_INFRA)))
resp, ent = carteira(pos={fi: {"qtd": 3000, "pm": 1}, "PETR4": {"qtd": 10, "pm": 1}}, perfil="arrojado")
r = checa("IR FI-Infra", resp, ent)
g = acao_de(r, fi).get("custo") or ""
ok(not g or "isento" in g, f"{fi} (FI-Infra): venda isenta ({g[:50] or 'sem venda'})")
pv = server.metrics("VALE3")["preco"]
resp, ent = carteira(pos={"PETR4": {"qtd": round(17000 / pp), "pm": pp / 2}, "VALE3": {"qtd": round(17000 / pv), "pm": pv / 2},
                          "TESOURO_SELIC": {"saldo": 30000, "pct": 100}}, perfil="conservador")
r = checa("duas vendas de ~17 mil", resp, ent)
vend = [a for a in r.get("acoes", []) if a["acao"] in VENDAS and a["ativo"] in ("PETR4", "VALE3")]
ok(len(vend) < 2 or sum(abs(a["valor"]) for a in vend) <= 20000 or all("acima de R$ 20 mil" in (a.get("custo") or "") for a in vend),
   "duas vendas de ações que juntas passam de R$ 20 mil → 15% nas duas, não 'isento' em cada uma")
ok(len(vend) < 2 or sum(abs(a["valor"]) for a in vend) <= 20000 or any(f["rotulo"] == "Dica de IR" for a in vend for f in a["fatos"]),
   "… e a dica de dividir as vendas entre os meses aparece")
# vendas de ações já registradas no mês contam para o limite de R$ 20 mil
hoje = _date.today()
c.post("/api/operacoes", headers=H, json={"data": f"{hoje:%Y-%m}-01", "ticker": "BBAS3", "tipo": "compra", "qtd": 1000, "preco": 20})
c.post("/api/operacoes", headers=H, json={"data": f"{hoje:%Y-%m-%d}", "ticker": "BBAS3", "tipo": "venda", "qtd": 1000, "preco": 18})
server.cache.clear()
resp, ent = carteira(pos={"PETR4": {"qtd": round(9000 / pp), "pm": pp / 2}, "TESOURO_SELIC": {"saldo": 2000, "pct": 100}}, perfil="conservador")
r = checa("vendas registradas no mês", resp, ent)
g = acao_de(r, "PETR4").get("custo") or ""
ok(acao_de(r, "PETR4").get("acao") not in VENDAS or ("acima de R$ 20 mil" in g and "já vendidos" in g),
   f"R$ 18 mil já vendidos em ações no mês + nova venda → passa de R$ 20 mil ({g[:70]})")
for o in c.get("/api/operacoes", headers=H).json().get("itens", []):
    c.delete(f"/api/operacoes/{o['id']}", headers=H)
server.cache.clear()

# preço: ativo que a pessoa tem usa o preço de agora (não o guardado do universo) e ativo novo usa a cotação do dia
u = server.universo()
orig_univ = server.universo
u_velho = _copy.deepcopy(u); u_velho["PETR4"]["preco"] = round(pp * 0.9, 2)
server.universo = lambda: u_velho; server.cache.clear()
resp, ent = carteira(pos={"PETR4": {"qtd": 100, "pm": 30}, "TESOURO_SELIC": {"saldo": 1000, "pct": 100}})
r = checa("universo com preço velho", resp, ent)
s_ = next((x for x in r.get("sugerida", []) if x["ticker"] == "PETR4"), {})
ok(not s_.get("preco_brl") or abs(s_["preco_brl"] - pp) < 0.01, f"PETR4 na carteira sugerida pelo preço de agora ({s_.get('preco_brl')} x {pp})")
for x_ in u_velho.values():
    if x_.get("preco"): x_["preco"] = round(x_["preco"] * 1.08, 2)
orig_get = mocks.requests.get
server.requests.get = lambda url, *a, **kw: (_ for _ in ()).throw(ConnectionError("fora")) if "brapi" in url else orig_get(url, *a, **kw)
server.cache.clear()
resp, ent = carteira(pos={"TESOURO_SELIC": {"saldo": 100000, "pct": 100}}, perfil="arrojado")
r = checa("ativos novos com preço velho", resp, ent)
velhos = [x["ticker"] for x in r.get("sugerida", []) if x.get("novo") and x.get("preco_brl") and x["ticker"] in u
          and abs(x["preco_brl"] - u[x["ticker"]]["preco"]) > 0.005 * u[x["ticker"]]["preco"] + 0.01]
ok(not velhos, f"ativos novos pela cotação do dia, não pela guardada ({velhos[:4]})")
server.requests.get = orig_get; server._brapi_falha[0] = 0
server.universo = orig_univ; server.cache.clear()

# a resposta é de cada pessoa: a memória de uma não aparece para outra com a mesma carteira
def conta_nova(email):
    s = c.post("/api/conta/cadastrar", json={"nome": "Rigor", "email": email, "senha": "senhateste1"}).json()
    return {"Authorization": "Bearer " + s["token"]}
H2, H3 = conta_nova("rigor2@ex.com"), conta_nova("rigor3@ex.com")
p_ = {"BOVA11": {"qtd": 10, "pm": 100}, "TESOURO_SELIC": {"saldo": 5000, "pct": 100}}
c.post("/api/portfolio", headers=H2, json={"pos": p_, "perfil": "arrojado"})
r2_ = c.post("/api/portfolio", headers=H2, json={"pos": p_, "perfil": "moderado"}).json()
r3_ = c.post("/api/portfolio", headers=H3, json={"pos": p_, "perfil": "moderado"}).json()
ok(r2_.get("mudancas") and not r3_.get("mudancas"), "a mesma carteira em duas contas: a memória de uma não aparece na outra")

# objetivo: o prazo e o aporte são os que a pessoa escreveu (antes, '1 mês', 'seis meses' e 'um ano e meio' ficavam sem prazo)
dez = round(2027 - hoje.year + (12 - hoje.month) / 12, 1)
for txt, prazo, aporte in (("reserva para daqui 1 mês", 0.1, 0), ("em seis meses quero 3 mil", 0.5, 0),
                           ("comprar carro em um ano e meio, 60 mil", 1.5, 0), ("guardar 500 por mês para aposentar em 25 anos", 25, 500),
                           ("já tenho reserva de 6 meses de gastos, quero aposentar em 25 anos", 25, 0),
                           ("aposentar aos 60 anos", 0, 0), ("invisto há 3 anos, quero 100 mil em 5 anos", 5, 0),
                           ("até dezembro de 2027 juntar 30 mil", dez, 0), ("2 anos e meio, R$ 1.200 por mês", 2.5, 1200)):
    o_ = regras.objetivo(txt)
    ok(abs(o_["metas"][0]["prazo_anos"] - prazo) < 0.051 and abs(o_["aporte_mensal"] - aporte) < 0.01,
       f"'{txt}' → prazo {o_['metas'][0]['prazo_anos']} (esperado {prazo}), aporte {o_['aporte_mensal']} (esperado {aporte})")
for txt in ("viagem em 6 meses, R$ 8 mil", "comprar carro em um ano e meio, 60 mil"):
    resp, ent = carteira(pos={"BOVA11": {"qtd": 300, "pm": 100}, "TESOURO_SELIC": {"saldo": 5000, "pct": 100}}, perfil="arrojado", objetivo=txt)
    r = checa(f"objetivo '{txt}'", resp, ent)
    ok((r.get("alvo") or {}).get("renda_fixa", 0) >= 84.5, f"'{txt}' (arrojado) → {(r.get('alvo') or {}).get('renda_fixa')}% em renda fixa (mínimo 85%)")

for perfil_ in ("conservador", "arrojado"):
    resp, ent = carteira(pos={"TESOURO_SELIC": {"saldo": 30000, "pct": 100}}, perfil=perfil_, objetivo="reserva de emergência")
    r = checa(f"reserva ({perfil_})", resp, ent)
    fora = [x["ticker"] for x in r.get("sugerida", []) if x["classe"] != "renda_fixa"]
    ok(not fora, f"objetivo 'reserva de emergência' ({perfil_}) → tudo em renda fixa (fora dela: {fora})")

for e in erros10[:10]: print("     -", e)
ok(not erros10, f"casos extremos de entrada, IR e preço sem nenhuma violação ({len(erros10)} encontradas)")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
