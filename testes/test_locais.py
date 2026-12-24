"""Impostos conforme o estado e o município (locais.py) e atualização automática das tabelas (tabelas.py): leitura das páginas oficiais,
conferências que recusam página lida errado, virada do ano, ITBI por cidade, arrecadação da prefeitura e a conferência semanal, de graça, em guias públicos.
As páginas em testes/paginas são trechos reais: Receita e INSS (23/12/2026) e as tabelas dos três guias (24/12/2026).
Uso: python3 testes/test_locais.py"""
import json, os, re, sys, tempfile, threading, time
from datetime import date, timedelta
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_TOKEN"] = ""
import mocks, server, impostos, irpf, locais, tabelas, copiloto, checagem  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)
def recusa(fn, msg, trecho=""):
    try: fn(); ok(False, msg)
    except ValueError as e: ok(trecho in str(e), f"{msg} ({e})")
PAG = os.path.join(os.path.dirname(__file__), "paginas")
IR26, INSS26 = (open(os.path.join(PAG, f), encoding="utf-8").read() for f in ("receita_2026.html", "inss_2026.html"))
GUIA = {k: open(os.path.join(PAG, f"guia_{k}.html"), encoding="utf-8").read() for k in locais.GUIAS}
HOJE = date(2026, 12, 23)

print("== leitura das páginas oficiais")
ir = tabelas.ler_ir(IR26, 2026, HOJE)
base = tabelas._das_constantes()
ok(ir == base["ir"], "a página da Receita de 2026 dá exatamente os números do app")
ok(tabelas.ler_inss(INSS26) == (2026, base["inss"]), "a página do INSS de 2026 também")
ok(tabelas.ler_minimo([{"data": "01/01/2027", "valor": "1743.00"}, {"data": "01/12/2026", "valor": "1621.00"}]) == (2027, 1743.0), "salário mínimo: vale o mês mais novo")
tabelas.conferir_ir(ir); tabelas.conferir_inss(2026, base["inss"], 1621.0)
recusa(lambda: tabelas.ler_ir(IR26, 2027, date(2027, 1, 5)), "página de 2026 não serve para 2027")
recusa(lambda: tabelas.ler_ir("<html><p>Em breve</p></html>", 2027), "página vazia")
recusa(lambda: tabelas.ler_ir(IR26.replace("A partir de janeiro de 2026", "A partir de maio de 2026", 1), 2026, date(2026, 2, 1)), "tabela que só vale daqui a uns meses")

print("== número lido errado não vira imposto errado")
def com(html, de, para): assert de in html, de; return html.replace(de, para)
for de, para, nome in (("394,16", "934,16", "dedução com dígitos trocados"), ("22,5%", "2,25%", "alíquota errada"), ("2.428,80", "24.288,00", "limite dez vezes maior")):
    recusa(lambda: tabelas.conferir_ir(tabelas.ler_ir(com(IR26, de, para), 2026, HOJE)), nome)
recusa(lambda: tabelas.conferir_inss(*tabelas.ler_inss(com(INSS26, "8.475,55", "84.755,50"))), "teto do INSS absurdo", "mudou demais")
recusa(lambda: tabelas.conferir_inss(*tabelas.ler_inss(com(INSS26, "1.621,00", "1.700,00")), 1621.0), "INSS que não bate com o salário mínimo", "salário mínimo")
recusa(lambda: tabelas.conferir_minimo(2027, 174.3), "salário mínimo dez vezes menor")

print("== 2027 publicado em dezembro só vale em janeiro")
def pagina(html, fator, ano):
    """A mesma página com os valores do ano seguinte: tudo reajustado pelo mesmo índice."""
    x = re.sub(r"\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)", lambda m: irpf._brl(round(tabelas._n(m.group(0)) * fator, 2))[3:], html)
    return x.replace("2027", str(ano + 1)).replace("2026", str(ano))
IR27, INSS27 = pagina(IR26, 1.05, 2027), pagina(INSS26, 1.0752622, 2027)
fora, pedidos = set(), []
sem_rede = server.requests.get
def rede(url, params=None, timeout=None, **kw):
    pedidos.append(url)
    if any(x in url for x in fora): raise RuntimeError("fora do ar")
    resp = lambda corpo, js=None, cod=200: NS(status_code=cod, content=corpo.encode(), json=lambda: js, raise_for_status=lambda: None)
    if "sgs.1619" in url: return resp("", serie)
    if url == tabelas.URL_INSS: return resp(inss_no_ar)
    if url == tabelas.URL_IR.format(2026): return resp(IR26)
    if url == tabelas.URL_IR.format(2027): return resp(IR27 or "", cod=200 if ir27_no_ar else 404)
    for k, g in locais.GUIAS.items():
        if url == g["url"]: return resp(guia_no_ar[k])
    return sem_rede(url, params=params, timeout=timeout, **kw)
serie, inss_no_ar, ir27_no_ar, guia_no_ar = [{"data": "01/12/2026", "valor": "1621.00"}], INSS26, False, dict(GUIA)
tabelas.requests.get = rede
d = tabelas.atualizar({}, HOJE)
ok(all(f["ok"] for f in d["fontes"].values()) and d["historico"] == [], f"em dezembro de 2026: três fontes conferidas, nada mudou ({ {k: f.get('erro') for k, f in d['fontes'].items()} })")
ir27_no_ar = True
d = tabelas.atualizar(d, HOJE)
ok("ir" in d["anos"]["2027"] and [h["nome"] for h in d["historico"]] == ["Imposto de renda"], f"a tabela de 2027 é lida e a mudança fica registrada ({d['historico'][0]['de']} -> {d['historico'][0]['para']})" if d["historico"] else "tabela de 2027 não lida: " + str(d["fontes"]["ir"]))
v = tabelas.vigentes(d, HOJE)
ok(v["mes"]["ano"] == 2026 and v["ano"]["ano"] == 2026, "em 23/12/2026 continua valendo a de 2026")
v = tabelas.vigentes(d, date(2027, 1, 1))
ok(v["mes"]["ano"] == 2027 and v["ano"]["ano"] == 2026, "em 1º de janeiro o mês troca, e a declaração continua a de 2026")
ok(tabelas.vigentes(d, date(2027, 6, 1))["ano"]["ano"] == 2027, "em junho, a declaração já é a do ano novo")
serie, inss_no_ar = [{"data": "01/01/2027", "valor": "1743.00"}], INSS27
d = tabelas.atualizar(d, date(2027, 1, 12))
ok(d["anos"]["2027"].get("minimo") == 1743 and d["fontes"]["inss"]["ok"] and d["anos"]["2027"]["inss"][0][0] == 1743, f"em janeiro entram o salário mínimo e o INSS novos ({d['fontes']['inss'].get('erro')})")
n = len(d["historico"])
ok(n == 3 and len(tabelas.atualizar(d, date(2027, 1, 13))["historico"]) == n, "conferir de novo não repete a mudança")
json.dumps(d); ok(json.loads(json.dumps(d)) == d, "o documento volta igual do banco")
fora = {"inss/pt-br"}
d2 = tabelas.atualizar(d, date(2027, 2, 1))
ok(not d2["fontes"]["inss"]["ok"] and d2["anos"]["2027"]["inss"] == d["anos"]["2027"]["inss"] and d2["fontes"]["ir"]["ok"], "site do INSS fora do ar: fica a última conferida e o resto continua")
fora = set(); inss_no_ar = INSS27.replace("14%", "41%")
d2 = tabelas.atualizar(d, date(2027, 2, 1))
ok(not d2["fontes"]["inss"]["ok"] and d2["anos"] == d["anos"], "página do INSS com alíquota absurda é recusada")
try:
    irpf.usar(tabelas.vigentes(d, date(2027, 1, 13)))
    r = irpf.mensal(6000, "clt", hoje=date(2027, 1, 13))
    ok(irpf.vigente()["mes"]["ano"] == 2027 and r["inss"] != 0 and not any("ainda não" in x for x in r["notas"]), "as contas do salário passam a usar 2027")
    p = impostos.inss_proprio("baixa_renda", 0)
    ok(p["valor"] == 87.15 and "Valores de 2027" in p["notas"][1] and "anunciado" not in p["notas"][1], f"INSS por conta própria com o mínimo novo: {p['valor']}")
finally:
    irpf.usar({})
ok(irpf.vigente()["mes"]["ano"] == 2026, "sem nada lido, valem as tabelas do próprio app")

print("== municípios")
ok(len(locais.MUNICIPIOS) == 27 and sum(map(len, locais.MUNICIPIOS.values())) == 5571 and set(locais.MUNICIPIOS) == set(impostos.UFS), "27 estados e 5.571 municípios do IBGE")
ok(all(any(m[1] == n for m in locais.MUNICIPIOS[uf]) for uf, n in locais.ITBI) and all(uf in {k[0] for k in locais.ITBI} for uf in locais.MUNICIPIOS), "toda cidade da tabela existe no IBGE e todo estado tem a capital")
ok(all(0.5 <= x["a"] <= 5 and x["fonte"].startswith("https://") and (not x["cedo"] or x["cedo"][0] < x["a"]) and (not x["sfh"] or x["sfh"][0] < x["a"]) for x in locais.ITBI.values()), "alíquotas possíveis e todas com fonte")
ok(set(locais.ICMS) == set(impostos.UFS) and all(mn <= a <= mx for a, mn, mx in locais.ICMS.values()), "ICMS dos 27 estados")
for x in ("", None, "abc", 1, 9999999, 3.5e300, float("nan")): recusa(lambda: locais.limpar_local(x), f"cidade inválida: {x!r}")

print("== ITBI pela lei da cidade")
SP, RIO, FOR, REC, BH, MIUDA = 3550308, 3304557, 2304400, 2611606, 3106200, 3500105
itbi = lambda ibge, valor=400000, fin=0, a=None: impostos.itbi(valor, a, ibge, fin)
r = itbi(SP)
ok(r["valor"] == 12000 and r["selo"] == "calculado" and any("financiar" in n for n in r["notas"]), "São Paulo, à vista: 3%, e avisa que o financiado paga menos")
ok(itbi(SP, fin=300000)["valor"] == 8975.80, "São Paulo, financiado: 0,5% sobre R$ 120.968 e 3% no resto = R$ 8.975,80")
r = itbi(SP, 900000, 300000)
ok(r["valor"] == 27000 and any("passa do limite" in n for n in r["notas"]), "São Paulo, imóvel acima do limite: 3% sobre tudo")
r = itbi(FOR)
ok((r["minimo"], r["maximo"], r["valor"]) == (8000, 16000, 16000), "Fortaleza: 2% antes da escritura, 4% depois")
r = itbi(REC, fin=300000)
ok((r["minimo"], r["valor"]) == (4800, 6000), "Recife, financiado: 1% no financiado, 1,8% ou 3% no resto")
r = itbi(RIO)
ok(r["valor"] == 12000 and r["selo"] == "estimado" and any("Confirme na prefeitura" in n for n in r["notas"]), "Rio: alíquota sem conferência na lei sai como estimativa")
r = itbi(MIUDA)
ok((r["minimo"], r["maximo"]) == (8000, 12000) and r["selo"] == "estimado" and "Adamantina" in r["notas"][0], "cidade sem alíquota conhecida: faixa de 2% a 3%, sem inventar")
ok(itbi(MIUDA, a=2.5)["valor"] == 10000 and itbi(SP, a=2)["valor"] == 8000 and itbi(SP, a=2)["selo"] == "calculado", "a alíquota da pessoa vence a tabela")
ok(impostos.itbi(400000)["selo"] == "estimado" and impostos.itbi(400000)["maximo"] == 12000, "sem cidade: faixa e pede para escolher")
recusa(lambda: itbi(SP, 100000, 200000), "financiado maior que o imóvel")
recusa(lambda: itbi(123), "cidade que não existe")
for ibge in [m[0] for ms in locais.MUNICIPIOS.values() for m in ms]:
    for fin in (0, 250000):
        r = itbi(ibge, 300000, fin)
        if not (0 < (r["minimo"] or r["valor"]) <= r["valor"] <= (r["maximo"] or r["valor"]) <= 300000 * 0.05): ok(False, f"ITBI fora do possível em {ibge}: {r}"); break
else: ok(True, "nos 5.571 municípios, financiado ou não, o ITBI fica entre o mínimo e o máximo possíveis")

print("== quanto a prefeitura arrecada")
linhas = [{"cod_conta": k, "coluna": "Receitas Brutas Realizadas", "valor": v, "populacao": 1000} for k, v in (("RO1.1.1.2.50.0.0", 500000.0), ("RO1.1.1.2.53.0.0", 90000.0), ("RO1.2.4.0.00.0.0", 40000.0))]
linhas += [{"cod_conta": "RO1.1.1.2.50.0.0", "coluna": "Deduções - FUNDEB", "valor": 999.0, "populacao": 1000}]
arr = locais.ler_dca(linhas)
ok(arr == {"populacao": 1000, "iptu": 500000.0, "itbi": 90000.0, "iluminacao": 40000.0}, "lê só a coluna da receita bruta")
ok(locais.ler_dca([]) is None and locais.ler_dca(None) is None and locais.ler_dca([{"coluna": None}]) is None, "cidade que não declarou")
n = impostos.cidade_em_numeros(locais.limpar_local(SP), {"ano": 2025, **arr})
ok(n["iptu_por_casa"] == round(500000 / locais.municipio(SP)["casas"], 2) and impostos.cidade_em_numeros(locais.limpar_local(SP), {}) is None, "média por casa")
zero = next(m[0] for ms in locais.MUNICIPIOS.values() for m in ms if not m[2])
ok(impostos.cidade_em_numeros(locais.limpar_local(zero), {"ano": 2025, **arr})["iptu_por_casa"] is None, "município novo, sem casas no Censo: sem média, sem erro")

print("== conferência em guias públicos: de graça, uma vez por semana, para todo mundo")
lidos = {k: locais.conferir_guia(k, locais.LEITORES[k](GUIA[k])) for k in GUIA}
ok({k: len(v) for k, v in lidos.items()} == {"itbi": 46, "ipva": 27, "icms": 27}, "lê 46 cidades (as que o guia marca como estimativa ficam de fora) e os 27 estados")
ok(lidos["itbi"][str(SP)] == [3.0] and lidos["itbi"][str(FOR)] == [2.0, 4.0] and lidos["ipva"]["SP"] == [4.0] and lidos["icms"]["SP"] == [18.0] and lidos["icms"]["PA"] == [19.0], "números lidos da célula certa")
dif = [(k, l) for k, v in lidos.items() for l, x in v.items() if locais.bate(k, l, x) is False]
ok(dif == [("icms", "RN")], f"em 24/12/2026 os guias batem com a tabela do app; só o ICMS do RN está velho no guia ({dif})")
def guia(tipo, de, para, n=1):
    assert GUIA[tipo].count(de) >= 1, de
    return GUIA[tipo].replace(de, para, n)
recusa(lambda: locais.conferir_guia("itbi", locais.ler_itbi("<html><p>Voltamos logo</p></html>")), "página fora do ar ou de outro formato", "só 0")
recusa(lambda: locais.conferir_guia("itbi", locais.ler_itbi(GUIA["itbi"].replace("%", ""))), "tabela sem os números")
recusa(lambda: locais.conferir_guia("icms", {uf: [locais.ICMS[uf][2] + 1.5] for uf in locais.ICMS}), "tudo diferente de uma vez: é erro de leitura, não lei nova", "lida errado")
recusa(lambda: locais.conferir_guia("ipva", locais.ler_ipva(GUIA["ipva"].replace("Carros", "Automóveis"))), "coluna mudou de nome")
ok("SP" not in locais.conferir_guia("icms", {**lidos["icms"], "SP": [1.8]}), "um número impossível sai sozinho; os outros valem")

locais._doc = locais.atualizar({}, HOJE, 1000.0)
ok(all(g["ok"] and g["data"] == HOJE.isoformat() for g in locais._doc["guias"].values()), "os três guias lidos e datados")
r = itbi(RIO)
ok(r["valor"] == 12000 and r["selo"] == "estimado" and r["minimo"] is None, "guia igual à tabela não vira lei: o Rio continua pedindo para confirmar")
ok(itbi(SP)["selo"] == "calculado" and "prefeitura.sp.gov.br" in itbi(SP)["fonte"], "cidade lida na lei continua com a fonte da lei")
ok(locais.achado("icms", "RN") is None and next(x for x in impostos.onde_mora(locais.limpar_local(2408102))["estado"] if x["id"] == "icms")["valor"] == "20%", "RN: o número velho do guia não cria alarme falso")
velho = locais._doc
guia_no_ar["itbi"] = guia("itbi", "<td>São Paulo (SP)</td><td>3,0%</td>", "<td>São Paulo (SP)</td><td>3,5%</td>").replace("</table>", "<tr><td>Adamantina (SP)</td><td>2,5%</td><td></td></tr></table>")
guia_no_ar["ipva"] = "<html>manutenção</html>"
locais._doc = locais.atualizar(velho, HOJE + timedelta(8), 2000.0)
gs = locais._doc["guias"]
ok(not gs["ipva"]["ok"] and gs["ipva"]["data"] == HOJE.isoformat() and gs["ipva"]["itens"] == lidos["ipva"] and gs["itbi"]["ok"], "guia fora do ar: fica o que já se sabia, com a data antiga; os outros seguem")
r = itbi(SP)
ok((r["minimo"], r["maximo"], r["valor"], r["selo"]) == (12000, 14000, 12000, "estimado") and any("diferente" in n for n in r["notas"]), "guia diferente da tabela vira faixa e aviso, nunca troca em silêncio")
o = next(x for x in impostos.onde_mora(locais.limpar_local(SP))["cidade_itens"] if x["id"] == "itbi")
ok(o["selo"] == "faixa" and o["valor"] == "3% a 3,5%" and o["fonte"] == locais.GUIAS["itbi"]["url"], f"na tela também: {o['valor']}")
r = itbi(MIUDA)
ok(r["valor"] == 10000 and r["selo"] == "estimado" and r["minimo"] is None and any("Confirme na prefeitura" in n for n in r["notas"]), "cidade nova no guia entra sozinha, como estimativa")
locais._doc["guias"]["itbi"]["itens"][str(FOR)] = [5.0]
r = itbi(FOR)
ok((r["minimo"], r["maximo"]) == (8000, 20000), "Fortaleza com desconto e guia diferente: a faixa vai do desconto ao maior número")
carro = lambda **k: impostos.ipva({"tipo": "carro", "uf": "MG", "valor": 50000, **k}, 2026)
antes = carro()
locais._doc["guias"]["ipva"]["itens"]["MG"] = [4.5]
r = carro()
ok(r["valor"] == antes["valor"] and r["maximo"] == 2250 and carro(aliquota=4).get("maximo") is None, f"IPVA diferente no guia alarga a faixa sem mudar o valor ({antes['valor']}, até {r['maximo']})")
locais._doc["guias"]["ipva"]["itens"]["MG"] = [4.0, 3.0]
ok(carro()["valor"] == antes["valor"] and carro().get("maximo") == antes.get("maximo"), "guia com um número por combustível não vira divergência")
b = locais.busca_itbi(locais.limpar_local(MIUDA))
ok(b.startswith("https://www.google.com/search?q=") and "Adamantina" in b and b.endswith("site%3Asp.gov.br") and itbi(MIUDA, a=2.5).get("busca") is None and itbi(SP).get("busca") == locais.busca_itbi(locais.limpar_local(SP)), "atalho de busca só com a cidade, e só quando a alíquota não veio da lei")

print("== a conferência roda sozinha e não pesa")
locais.armazem.apagar(locais.COL, locais.DOC); locais._doc, guia_no_ar = {}, dict(GUIA)
def espera():
    for _ in range(100):
        if not locais._rodando.locked(): return
        time.sleep(0.05)
conta_guias = lambda: sum(p == g["url"] for p in pedidos for g in locais.GUIAS.values())
n0 = conta_guias()
locais.em_dia(); time.sleep(0.05); espera()
ok(conta_guias() - n0 == 3 and all(x["ok"] and x["lidos"] for x in locais.situacao()), "primeira vez: três páginas")
for _ in range(20): locais.em_dia()
espera()
ok(conta_guias() - n0 == 3, "abrir a tela 20 vezes não pede mais nada")
locais._doc, locais._lido = {}, False
locais.carregar(); ok(locais.achado("itbi", SP)["valores"] == [3.0], "o que foi lido sobrevive a uma atualização do app")
for g in locais._doc["guias"].values(): g["tentou"] -= locais.SEMANA + 1
locais.em_dia(); time.sleep(0.05); espera()
ok(conta_guias() - n0 == 6, "uma semana depois, confere de novo")
fonte = open(locais.__file__, encoding="utf-8").read() + open(tabelas.__file__, encoding="utf-8").read()
ok(not re.search(r"anthropic|web_search|messages\.create|client\b", fonte), "nenhuma IA nem busca paga nas tabelas de imposto")
locais.armazem.apagar(locais.COL, locais.DOC); locais._doc = {}

print("== o que a cidade e o estado cobram")
for uf, ms in locais.MUNICIPIOS.items():
    o = impostos.onde_mora(locais.limpar_local(ms[0][0]))
    if not ({x["id"] for x in o["estado"]} == {"ipva", "ipva_moto", "itcmd", "icms", "importacao"} and {x["id"] for x in o["cidade_itens"]} == {"itbi", "iptu", "iss"} and all(x["valor"] and x["texto"].strip() for x in o["estado"] + o["cidade_itens"])):
        ok(False, f"lista incompleta em {uf}"); break
else: ok(True, "os 27 estados têm a lista completa")
ok(impostos.onde_mora(None) is None, "sem cidade escolhida, sem lista")

print("== API")
def conta(nome):
    r = c.post("/api/conta/cadastrar", json={"nome": nome, "email": f"{nome.lower()}@ex.com", "senha": "segredo123"}).json()
    return {"Authorization": f"Bearer {r['token']}"}
H, H2 = conta("Ana"), conta("Beto")
serie, inss_no_ar = [{"data": "01/12/2026", "valor": "1621.00"}], INSS26
r = c.get("/api/impostos", headers=H).json()
ok(r["local"] is None and {x["id"] for x in r["tabelas"]["itens"]} == {"minimo", "inss", "ir"}, "sem cidade, a tela pede; as tabelas têm data")
ms = c.get("/api/municipios/sp")
ok(ms.status_code == 200 and [3550308, "São Paulo"] in ms.json() and "public" in ms.headers["cache-control"] and c.get("/api/municipios/xx").status_code == 404, "lista de cidades por estado")
ok(c.post("/api/impostos/local", json={"ibge": SP}).status_code == 401 and c.post("/api/impostos/local", headers=H, json={"ibge": 1}).status_code == 400
   and c.post("/api/impostos/local", headers=H, json={"ibge": "x"}).status_code == 422, "sem entrar ou com cidade errada: recusa")
r = c.post("/api/impostos/local", headers=H, json={"ibge": SP}).json()
ok(r["local"]["cidade"] == "São Paulo" and c.get("/api/impostos", headers=H).json()["local"]["ibge"] == SP and c.get("/api/impostos", headers=H2).json()["local"] is None, "guarda a cidade, cada pessoa a sua")
c.post("/api/impostos/item", headers=H, json={"lista": "veiculos", "item": {"nome": "Gol", "tipo": "carro", "uf": "SP", "valor": 50000}})
ok(c.get("/api/impostos", headers=H).json()["local"]["ibge"] == SP, "cadastrar um carro não apaga a cidade")
ok(c.post("/api/impostos/calcular", headers=H, json={"tipo": "itbi", "dados": {"valor": 400000, "ibge": SP, "financiado": 300000, "uf": "SP", "cidade": "São Paulo"}}).json()["valor"] == 8975.8, "ITBI da cidade pela API")
velha = locais.arrecadacao
locais.arrecadacao = lambda ibge, hoje=None: 1 / 0
r = c.get("/api/impostos/cidade", headers=H)
ok(r.status_code == 200 and r.json()["numeros"] is None and r.json()["local"]["ibge"] == SP, "Tesouro fora do ar: a tela continua sem a média")
server._cache.clear() if hasattr(server, "_cache") else None
locais.arrecadacao = lambda ibge, hoje=None: {"ano": 2025, **arr}
c.post("/api/impostos/local", headers=H, json={"ibge": BH})
ok(c.get("/api/impostos/cidade", headers=H).json()["numeros"]["iptu"] == 500000, "média da cidade")
ok(c.get("/api/impostos/cidade", headers=H2).json() == {"local": None, "numeros": None}, "sem cidade: nada a buscar")
locais.arrecadacao = velha
espera()
gs = c.get("/api/impostos", headers=H).json()["tabelas"]["guias"]
ok([g["id"] for g in gs] == ["itbi", "ipva", "icms"] and all(g["conferida"] and g["fonte"].startswith("https://") for g in gs), "a tela recebe a data e o endereço de cada guia, no plano grátis também")
locais._doc["guias"]["itbi"]["itens"][str(MIUDA)] = [2.5]
c.post("/api/impostos/local", headers=H, json={"ibge": MIUDA})
x = next(i for i in c.get("/api/impostos/cidade", headers=H).json()["local"]["cidade_itens"] if i["id"] == "itbi")
ok(x["valor"] == "2,5%" and x["selo"] == "confirme" and x["fonte"] == locais.GUIAS["itbi"]["url"] and "Adamantina" in x["busca"], "cidade que só o guia tem aparece com a fonte, o pedido de confirmar e o atalho de busca")

print("== perguntas")
perg = lambda q, h=H: c.post("/api/perguntar", headers=h, json={"pergunta": q}).json()
r = perg("qual o itbi da minha cidade?")
ok(r["assunto"] == "imposto" and "2,5%" in r["resposta"] and "Adamantina" in r["resposta"], r["resposta"])
r = perg("qual a alíquota do ipva no meu estado?")
ok("4%" in r["resposta"] and "SP" in r["resposta"], r["resposta"])
ok("Escolha onde você mora" in perg("quanto é o itbi?", H2)["resposta"], "sem cidade, pede para escolher")
ok("Gol" in perg("quando vence o ipva?")["resposta"] or "vencimento" in perg("quando vence o ipva?")["resposta"], "a pergunta do vencimento continua respondendo sobre o carro")
uid = server.usuarios.sessao_uid(H["Authorization"][7:])
ctx = server.contexto_pessoa(uid)
ok(ctx["impostos"]["onde_mora"]["cidade"] == "Adamantina", "as alíquotas de onde a pessoa mora vão para as perguntas")
for q in ("qual o itbi da minha cidade?", "quanto cobra de herança no meu estado?", "qual o icms?", "qual a alíquota do ipva?"):
    t = perg(q)["resposta"]
    ok(not checagem.suspeitos(t, checagem.conhecidos(ctx)), f"todo número da resposta está nos dados da pessoa: {t[:90]}")
ok("local" not in json.dumps(c.get("/api/impostos", headers=H2).json()["cadastro"]), "o cadastro devolvido não muda de formato")

print("\n" + ("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S): " + "; ".join(falhas)))
