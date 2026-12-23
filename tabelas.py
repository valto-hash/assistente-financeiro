"""Atualização automática das tabelas de imposto que o governo publica: salário mínimo, INSS e imposto de renda.

Uma vez por dia (quando alguém usa o app ou quando o servidor liga) o app lê três fontes oficiais, sem chave:
- salário mínimo: série 1619 do Banco Central;
- INSS do empregado: página "Tabela de contribuição mensal" do INSS;
- imposto de renda (mês, ano, deduções e a redução da Lei 15.270): página "Tabelas" da Receita, uma por ano.

Regra de ouro: página lida errado não pode virar imposto errado. Cada tabela só entra se passar em `conferir_*` (número de
faixas, limites e alíquotas crescentes, imposto sem salto entre uma faixa e outra, variação possível de um ano para o outro). Se
não passar, ou se o site estiver fora do ar, vale a última conferida; sem nenhuma, valem as constantes de `irpf.py`.

Cada tabela vale só no ano dela: a de 2027 publicada em dezembro começa a valer em 1º de janeiro. A declaração anual segue o ano
que se declara (até maio, o ano passado). O que mudou fica em `historico`, e a tela mostra.

O que NÃO é lido daqui porque o governo não publica em tabela única: IPVA, ITBI, ITCMD e ICMS (veja `locais.py`).
"""
import math
import re
import threading
import time
from datetime import date
from html.parser import HTMLParser

import requests

import armazem
import irpf

COL, DOC = "tabelas_impostos", "federais"
DIA, FALHA = 24 * 3600, 2 * 3600  # confere uma vez por dia; se falhar, tenta de novo em 2 horas
URL_MINIMO = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1619/dados/ultimos/3?formato=json"
URL_INSS = "https://www.gov.br/inss/pt-br/direitos-e-deveres/inscricao-e-contribuicao/tabela-de-contribuicao-mensal"
URL_IR = "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/tabelas/{}"
NOMES = {"minimo": "Salário mínimo", "inss": "INSS do empregado", "ir": "Imposto de renda"}
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_R = r"R\$\s*([\d.]+,\d{2})"
_trava, _rodando, _lido = threading.Lock(), threading.Lock(), False
_doc = {}


class NaoPublicada(Exception):
    """A página do ano ainda não existe (404): é o esperado até janeiro, não uma falha."""


# ---------------------------------------------------------------- leitura das páginas

class _Texto(HTMLParser):
    def __init__(self):
        super().__init__()
        self.partes, self.fora = [], 0

    def handle_starttag(self, tag, attrs):
        self.fora += tag in ("script", "style")
        self.partes.append(" ")

    def handle_endtag(self, tag):
        self.fora -= tag in ("script", "style") and self.fora > 0
        self.partes.append(" ")

    def handle_data(self, d):
        if not self.fora:
            self.partes.append(d)


def texto(html):
    p = _Texto()
    p.feed(html)
    return re.sub(r"\s+", " ", "".join(p.partes))


def _n(s):
    return float(s.replace(".", "").replace(",", "."))


def _entre(t, ini, fim):
    a = re.search(ini, t, re.I)
    if not a:
        raise ValueError(f"não achei \"{ini}\" na página")
    b = re.search(fim, t[a.end():], re.I)
    return t[a.end():a.end() + b.start()] if b else t[a.end():a.end() + 3000]


def _achar(t, padrao, nome):
    m = re.search(padrao, t, re.I)
    if not m:
        raise ValueError(f"não achei {nome} na página")
    return m


_FAIXA = re.compile(r"(?:Até|De " + r"R\$\s*[\d.]+,\d{2} (?:até|a)|Acima de) " + _R + r"\s+(?:(\d+(?:,\d+)?)\s*%|-)\s+(?:" + _R + r"|-)", re.I)


def _faixas_ir(t):
    achadas = [(m.group(0)[:5].lower(), _n(m.group(1)), _n(m.group(2)) / 100 if m.group(2) else 0.0, _n(m.group(3)) if m.group(3) else 0.0)
               for m in _FAIXA.finditer(t)]
    if len(achadas) % 5 or [i for i, f in enumerate(achadas) if f[0] == "acima"][:1] != [4]:
        raise ValueError(f"esperava 5 faixas de imposto de renda e li {len(achadas)}")
    achadas = achadas[:5]  # com mais de uma tabela no ano, a primeira é a mais nova
    return [[None if q == "acima" else lim, round(a, 5), d] for q, lim, a, d in achadas]


def _reducao(t):
    ate, cheia = _achar(t, r"até " + _R + r"\s+até " + _R, "a redução").groups()
    fim, a, b = _achar(t, r"de R\$\s*[\d.]+,\d{2} até " + _R + r"\s+" + _R + r" ?- ?\((0,\d+) ?x", "a fórmula da redução").groups()
    return [_n(ate), _n(cheia), _n(fim), _n(a), _n(b)]


def ler_ir(html, ano, hoje=None):
    """Página da Receita do ano -> {"mes": {...}, "ano": {...}}. Qualquer pedaço que falte recusa a página inteira. Quando a tabela
    muda no meio do ano, a página traz a mais nova primeiro: ela só vale depois que a data chega."""
    t, hoje = texto(html), hoje or date.today()
    mes = _entre(t, r"Incidência Mensal(?=\s+A partir)", r"Incidência Anual")
    vale = _achar(mes, r"A partir (?:de )?([a-zç]+) de (\d{4})", "a data da tabela mensal")
    _exige(vale.group(1).lower() in MESES, "não entendi a data da tabela mensal")
    desde = (int(vale.group(2)), MESES.index(vale.group(1).lower()) + 1)
    _exige(desde <= max((ano, 1), (hoje.year, hoje.month)) and desde[0] <= ano, f"a tabela mensal da página só vale a partir de {desde[1]:02d}/{desde[0]}")
    tab_mes, red_mes = mes.split("Tabela de Redução Mensal")[:2] if "Tabela de Redução Mensal" in mes else (mes, "")
    anual = _entre(t, r"Incidência Anual(?=\s+A partir)", r"Rendimentos de Capital")
    if not re.search(rf"calendário(?: de)? {ano}\b", anual):
        raise ValueError(f"a tabela anual não é a de {ano}")
    tab_ano, red_ano = anual.split("Tabela de Redução Anual")[:2] if "Tabela de Redução Anual" in anual else (anual, "")
    valor = lambda pad, nome, onde: _n(_achar(onde, pad + r":? ?" + _R, nome).group(1))
    return {"mes": {"ano": ano, "faixas": _faixas_ir(tab_mes), "dependente": valor("mensal por dependente", "a dedução por dependente", tab_mes),
                    "simplificado": valor("mensal de desconto simplificado", "o desconto simplificado", tab_mes), "reducao": _reducao(red_mes)},
            "ano": {"ano": ano, "faixas": _faixas_ir(tab_ano), "dependente": valor("anual por dependente", "a dedução por dependente", tab_ano),
                    "educacao": valor("anual de despesa com instrução", "o limite de educação", tab_ano),
                    "simplificado": valor("anual de desconto simplificado", "o desconto simplificado", tab_ano), "reducao": _reducao(red_ano)}}


def ler_inss(html):
    """Página do INSS -> (ano, faixas do empregado)."""
    t = texto(html)
    m = _achar(t, r"V[ÁA]LIDAS A PARTIR DA COMPET[ÊE]NCIA (\w+) DE (\d{4})", "a data da tabela")
    parte = _entre(t[m.start():], r"Para Empregado", r"2\. Para Contribuinte Individual")
    fs = re.findall(r"(?:Até|De R\$\s*[\d.]+,\d{2} (?:até|a)) " + _R + r"\s+(\d+(?:,\d+)?)\s*%", parte, re.I)
    return int(m.group(2)), [[_n(lim), round(_n(a) / 100, 5)] for lim, a in fs]


def ler_minimo(serie):
    """Série do Banco Central -> (ano, valor) do mês mais novo."""
    ult = max(serie, key=lambda x: (x["data"][6:], x["data"][3:5]))
    return int(ult["data"][6:]), float(ult["valor"])


# ---------------------------------------------------------------- conferência

def _exige(cond, motivo):
    if not cond:
        raise ValueError(motivo)


def _variacao(novo, antigo, nome, menor=0.95, maior=1.30):
    _exige(antigo * menor <= novo <= antigo * maior, f"{nome} mudou demais: de {irpf._brl(antigo)} para {irpf._brl(novo)}")


def _conferir_faixas(fs, folga):
    """Cinco faixas, limites e alíquotas subindo e imposto igual dos dois lados de cada limite: um número lido errado quebra isso."""
    _exige(len(fs) == 5 and fs[-1][0] is None and fs[0][1] == 0 and fs[0][2] == 0, "faixas fora do formato")
    lim = [f[0] for f in fs[:-1]]
    _exige(all(x > 0 for x in lim) and lim == sorted(set(lim)), "limites fora de ordem")
    aliq = [f[1] for f in fs]
    _exige(aliq == sorted(set(aliq)) and 0.2 <= aliq[-1] <= 0.4, "alíquotas fora do esperado")
    for (l, a1, d1), (_, a2, d2) in zip(fs, fs[1:]):
        _exige(abs((l * a1 - d1) - (l * a2 - d2)) <= folga, f"o imposto dá um salto em {irpf._brl(l)}")


def _conferir_reducao(r, folga):
    ate, cheia, fim, a, b = r
    _exige(0 < ate < fim and cheia > 0 and 0 < b < 1, "redução fora do formato")
    _exige(abs(a - b * fim) <= folga and abs(a - b * ate - cheia) <= folga, "a redução dá um salto")


def conferir_ir(x, antes=irpf.PADRAO):
    m, a, m0, a0 = x["mes"], x["ano"], antes["mes"], antes["ano"]
    _conferir_faixas(m["faixas"], 0.05)
    _conferir_faixas(a["faixas"], 0.50)
    _conferir_reducao(m["reducao"], 1)
    _conferir_reducao(a["reducao"], 3)
    _exige([f[1] for f in m["faixas"]] == [f[1] for f in a["faixas"]], "alíquotas do mês e do ano diferentes")
    _exige(abs(a["faixas"][0][0] / (m["faixas"][0][0] * 12) - 1) < 0.12, "a tabela anual não combina com a mensal")
    _variacao(m["faixas"][0][0], m0["faixas"][0][0], "O limite de isenção do mês")
    _variacao(m["reducao"][0], m0["reducao"][0], "O salário sem imposto")
    for k, onde, onde0 in (("dependente", m, m0), ("simplificado", m, m0), ("dependente", a, a0), ("simplificado", a, a0), ("educacao", a, a0)):
        _variacao(onde[k], onde0[k], f"A dedução ({k})")


def conferir_inss(ano, fs, minimo=None, antes=irpf.PADRAO):
    _exige(len(fs) == 4, f"esperava 4 faixas do INSS e li {len(fs)}")
    lim, aliq = [f[0] for f in fs], [f[1] for f in fs]
    _exige(lim == sorted(set(lim)) and aliq == sorted(set(aliq)) and 0.05 <= aliq[0] and aliq[-1] <= 0.2, "faixas do INSS fora do esperado")
    _variacao(lim[0], antes["inss"][0][0], "A primeira faixa do INSS")
    _variacao(lim[-1], antes["inss"][-1][0], "O teto do INSS")
    _exige(minimo is None or abs(lim[0] - minimo) < 0.01, "a primeira faixa do INSS não é o salário mínimo do ano")


def conferir_minimo(ano, valor, antes=irpf.PADRAO):
    _exige(ano >= antes["minimo_ano"], "salário mínimo de ano que já passou")
    _variacao(valor, antes["minimo"], "O salário mínimo", 1.0, 1.25)


# ---------------------------------------------------------------- busca e aplicação

def baixar(url):
    r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code == 404:
        raise NaoPublicada(url)
    r.raise_for_status()
    return r


def _html(url):
    return baixar(url).content.decode("utf-8", "replace")


def _de_banco(x):
    """O banco guarda a última faixa sem limite como None; as contas usam infinito."""
    return {**x, "faixas": [(math.inf if l is None else l, a, d) for l, a, d in x["faixas"]], "reducao": tuple(x["reducao"])}


def vigentes(doc, hoje):
    """O que vale em `hoje`: a tabela mais nova de cada tipo que já começou, nunca mais velha que a do próprio app."""
    out, anos = {}, doc.get("anos") or {}
    def mais_nova(k, ate):
        return max((int(a) for a, x in anos.items() if x.get(k) and irpf.ANO <= int(a) <= ate), default=None)
    a = mais_nova("minimo", hoje.year)
    if a:
        out.update(minimo=anos[str(a)]["minimo"], minimo_ano=a)
    a = mais_nova("inss", hoje.year)
    if a:
        out.update(inss=[tuple(f) for f in anos[str(a)]["inss"]], inss_ano=a)
    a = mais_nova("ir", hoje.year)
    if a:
        out["mes"] = _de_banco(anos[str(a)]["ir"]["mes"])
    a = mais_nova("ir", hoje.year - (hoje.month <= 5))  # até maio, a declaração é a do ano passado
    if a:
        out["ano"] = _de_banco(anos[str(a)]["ir"]["ano"])
    return out


def _resumo(k, x):
    if k == "minimo":
        return irpf._brl(x)
    if k == "inss":
        return f"teto de {irpf._brl(x[-1][0])}, desconto máximo de {irpf._brl(sum((l - a) * q for (l, q), a in zip(x, [0] + [f[0] for f in x])))}"
    return f"isenção da tabela até {irpf._brl(x['mes']['faixas'][0][0])} e imposto zero até {irpf._brl(x['mes']['reducao'][0])} por mês"


def _das_constantes():
    p = irpf.PADRAO
    limpa = lambda x: {**x, "faixas": [[None if math.isinf(l) else l, a, d] for l, a, d in x["faixas"]], "reducao": list(x["reducao"])}
    return {"minimo": p["minimo"], "inss": [list(f) for f in p["inss"]], "ir": {"mes": limpa(p["mes"]), "ano": limpa(p["ano"])}}


def _ultima(doc, k, ano):
    """A tabela mais nova até `ano` (a que a nova substitui): lida antes ou, sem nenhuma, a do próprio app."""
    anos = {int(a): x[k] for a, x in (doc.get("anos") or {}).items() if x.get(k) and int(a) <= ano}
    return anos[max(anos)] if anos else _das_constantes()[k]


def atualizar(doc, hoje, agora=None):
    """Confere as três fontes e devolve o documento novo. Uma fonte com problema não atrapalha as outras."""
    agora = agora or time.time()
    doc = {"anos": {a: dict(x) for a, x in (doc.get("anos") or {}).items()}, "fontes": dict(doc.get("fontes") or {}),
           "historico": list(doc.get("historico") or [])}
    antes = {**irpf.PADRAO, **vigentes(doc, hoje)}

    def guardar(k, ano, novo, url):
        velho = _ultima(doc, k, ano)
        doc["anos"].setdefault(str(ano), {})[k] = novo
        if novo != velho and _resumo(k, novo) != _resumo(k, velho):
            doc["historico"] = ([{"data": hoje.isoformat(), "nome": NOMES[k], "ano": ano, "de": _resumo(k, velho), "para": _resumo(k, novo), "fonte": url}]
                                + doc["historico"])[:30]

    def fonte(k, url, fn):
        f = {**doc["fontes"].get(k, {}), "url": url, "tentou": agora}
        try:
            f["ano"] = fn()
            f.update(ok=True, conferida=agora, erro="")
        except Exception as e:  # noqa: BLE001 - site fora do ar, página mudada ou valor que não passou na conferência
            f.update(ok=False, erro=(str(e) or repr(e))[:200])
        doc["fontes"][k] = f

    def minimo():
        ano, v = ler_minimo(baixar(URL_MINIMO).json())
        conferir_minimo(ano, v, antes)
        guardar("minimo", ano, v, URL_MINIMO)
        return ano

    def inss():
        ano, fs = ler_inss(_html(URL_INSS))
        _exige(irpf.ANO <= ano <= hoje.year + 1, f"tabela do INSS de {ano}")
        conferir_inss(ano, fs, (doc["anos"].get(str(ano)) or {}).get("minimo"), antes)
        guardar("inss", ano, fs, URL_INSS)
        return ano

    def ir():
        lidos = []
        for ano in range(hoje.year - 1, hoje.year + 2):
            if ano < irpf.ANO or (ano == hoje.year + 1 and hoje.month < 11) or (ano < hoje.year and (doc["anos"].get(str(ano)) or {}).get("ir")):
                continue
            try:
                x = ler_ir(_html(URL_IR.format(ano)), ano, hoje)
            except NaoPublicada:
                continue
            conferir_ir(x, antes)
            guardar("ir", ano, x, URL_IR.format(ano))
            lidos.append(ano)
        _exige(lidos, "a Receita ainda não publicou a tabela do ano")
        return max(lidos)

    fonte("minimo", URL_MINIMO, minimo)
    fonte("inss", URL_INSS, inss)
    fonte("ir", URL_IR.format(hoje.year), ir)
    return doc


def _atrasada(agora):
    fs = _doc.get("fontes") or {}
    return any(k not in fs or agora - fs[k].get("tentou", 0) > (DIA if fs[k].get("ok") else FALHA) for k in NOMES)


def _aplicar(hoje):
    irpf.usar(vigentes(_doc, hoje))


def carregar(hoje=None):
    """Lê do banco o que já foi conferido e põe para valer (uma vez por processo; depois só reaplica, para o ano virar sozinho)."""
    global _doc, _lido
    with _trava:
        if not _lido:
            try:
                _doc = (armazem.ler(COL, DOC) or {}).get("dados") or {}
                _lido = True
            except Exception as e:  # noqa: BLE001 - banco fora do ar: valem as constantes e tenta de novo na próxima
                print("tabelas de imposto: banco indisponível:", repr(e)[:150], flush=True)
        _aplicar(hoje or date.today())


def renovar(hoje=None):
    """Confere as fontes agora e guarda. Uma por vez: quem chega durante a conferência não repete o trabalho."""
    global _doc
    if not _rodando.acquire(blocking=False):
        return False
    try:
        novo = atualizar(_doc, hoje or date.today())
        with _trava:
            _doc = novo
            _aplicar(hoje or date.today())
        armazem.gravar(COL, DOC, novo)
        for k, f in novo["fontes"].items():
            if not f["ok"]:
                print(f"tabelas de imposto: {NOMES[k]}: {f['erro']}", flush=True)
        return True
    except Exception as e:  # noqa: BLE001
        print("tabelas de imposto: falha ao renovar:", repr(e)[:150], flush=True)
        return False
    finally:
        _rodando.release()


def em_dia():
    """Chamada a cada consulta de imposto: aplica o que já se sabe na hora e, se passou da hora, confere as fontes em segundo plano."""
    carregar()
    if _atrasada(time.time()) and not _rodando.locked():
        threading.Thread(target=renovar, daemon=True).start()


def situacao():
    """Para a tela: de quando é cada tabela, de que ano, e o que mudou."""
    v, fs = irpf.vigente(), _doc.get("fontes") or {}
    anos = {"minimo": v["minimo_ano"], "inss": v["inss_ano"], "ir": v["mes"]["ano"]}
    return {"itens": [{"id": k, "nome": n, "ano": anos[k], "conferida": date.fromtimestamp(fs[k]["conferida"]).isoformat() if (fs.get(k) or {}).get("conferida") else None,
                       "ok": bool((fs.get(k) or {}).get("ok")), "fonte": (URL_INSS if k == "inss" else URL_IR.format(anos[k]) if k == "ir"
                                                                        else URL_MINIMO)} for k, n in NOMES.items()],
            "historico": (_doc.get("historico") or [])[:10]}
