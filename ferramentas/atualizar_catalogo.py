"""Monta catalogo_b3.json: todos os ativos negociados na B3 (ações, units, FIIs, Fiagro, FI-Infra, ETFs, BDRs, FIP, FIDC),
a partir da lista pública da brapi.dev. Rode de vez em quando para incluir ativos novos e tirar os que saíram.

O catálogo inteiro aparece na tela (para acompanhar e analisar). Só pode ser SUGERIDO como compra nova o que:
- é ação, unit, BDR, FII, Fiagro ou ETF que não seja de criptomoedas (FI-Infra, FIP, FIDC e cripto ficam só para
  acompanhar: nenhum perfil do app tem regra para esse risco);
- negociou pelo menos R$ 1 milhão no último pregão da lista (corte grosso, só para o servidor não baixar o histórico de
  milhares de papéis sem negócio). Depois, o app ainda exige do ativo novo 3 anos de histórico e a liquidez mínima da classe
  pela mediana de 3 meses (regras.elegivel); liquidez desconhecida não passa.

Uso: python3 ferramentas/atualizar_catalogo.py   (precisa de internet)
"""
import json, os, re, sys, time, urllib.request
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(AQUI, "..", "catalogo_b3.json")
GIRO_CORTE = 1e6

SETOR_PT = {"Finance": "Financeiro", "Utilities": "Energia e saneamento", "Energy Minerals": "Petróleo e gás",
            "Non-Energy Minerals": "Mineração e siderurgia", "Retail Trade": "Varejo", "Technology Services": "Tecnologia",
            "Electronic Technology": "Tecnologia", "Health Technology": "Saúde", "Health Services": "Saúde",
            "Transportation": "Logística e transporte", "Producer Manufacturing": "Indústria", "Process Industries": "Química, papel e agro",
            "Consumer Non-Durables": "Alimentos e bebidas", "Consumer Durables": "Bens duráveis", "Consumer Services": "Serviços ao consumidor",
            "Commercial Services": "Serviços", "Industrial Services": "Serviços industriais", "Communications": "Telecomunicações",
            "Distribution Services": "Distribuição"}
CRIPTO = r"BITCOIN|CRIPTO|CRYPTO|ETHER|BLOCKCHAIN|SOLANA|\bXRP\b|WEB ?3|DEFI|\bHASH\b|NFT|METAVERS"
CAMBIO = r"\bOURO\b|\bGOLD\b|D[OÓ]LAR"
RENDA_FIXA = r"\bIMA|\bIRF|IPCA|SELIC|TREASURY|TESOURO|RENDA FIXA|\bCDI\b|PREFIXAD|DEB[EÊ]NTURE|CR[EÉ]DITO|JUROS|\bNTN|\bLFT|TARGET DURATION|\bDI\b"
EXTERIOR = r"EXTERIOR|\bIE\b|S&P|NASDAQ|MSCI|\bUSA\b|\bEUA\b|CHINA|EUROP|WORLD|GLOBAL|ACWI|EMERG|INDIA|JAP[AÃ]O|JAPAN|DOW JONES|RUSSELL|\bUS\b"


def limpar_nome(n, t):
    n = " ".join(str(n or t).split())
    if n.upper() == t:
        return t
    n = re.sub(r"\s*-?\s*RESPONSABILIDADE\s+LIMITADA.*$", "", n, flags=re.I)
    n = re.sub(r"\bFUNDO DE INVESTIMENTO IMOBILI[AÁ]RIO\b", "FII", n, flags=re.I)
    n = re.sub(r"\bCLASSE DE [IÍ]NDICE\b|\bFUNDO DE [IÍ]NDICE\b|\bEM COTAS DE CLASSES DE [IÍ]NDICE\b", "", n, flags=re.I)
    n = re.sub(r"\s*-\s*$", "", " ".join(n.split()))
    if n.isupper():
        n = " ".join(w if w in ("FII", "ETF", "S&P", "BDR", "IE", "B3", "BTG", "XP", "BB", "II", "III", "IV") or len(w) <= 2 and w.isalpha() is False
                     else w.capitalize() for w in n.split())
    return n[:90] or t


def classificar(x):
    """(classe, tipo, recomendavel, descricao)"""
    t, tipo, sub = x["stock"], x["type"], x.get("subType")
    nome = (x.get("name") or "").upper()
    if tipo == "stock":
        return "acao", "unit" if sub == "unit" else "acao", True, "Ação de empresa brasileira" + (" (unit)" if sub == "unit" else "")
    if tipo == "bdr":
        return "exterior", "bdr", True, "BDR: ação de empresa estrangeira negociada na B3 (IR de 15% na venda, sem isenção)"
    if sub == "fii":
        return "fii", "fii", True, "Fundo imobiliário"
    if sub == "fi-agro":
        return "fii", "fiagro", True, "Fiagro: fundo do agronegócio negociado em bolsa, parecido com um FII"
    if sub == "fi-infra":
        return "renda_fixa", "fi-infra", False, "FI-Infra: fundo de dívidas de infraestrutura (isento de IR para pessoa física); só para acompanhar"
    if sub == "etf":
        if re.search(CRIPTO, nome) or t in ("HASH11", "QBTC11", "ETHE11", "BITH11", "QETH11", "BITI11", "DEFI11", "WEB311", "META11", "NFTS11", "SOLH11", "XRPH11"):
            return "exterior", "cripto", False, "ETF de criptomoedas: oscila muito; o app não sugere, só acompanha"
        if re.search(CAMBIO, nome):
            return "cambio", "etf", True, "ETF de ouro ou dólar: proteção em crises"
        if re.search(RENDA_FIXA, nome):
            return "renda_fixa", "etf", True, "ETF de renda fixa"
        if re.search(EXTERIOR, nome):
            return "exterior", "etf", True, "ETF de ações no exterior"
        return "acao", "etf", True, "ETF de ações brasileiras"
    if sub in ("fip", "fidc") or tipo == "fund":
        return "fii", sub or "fundo", False, "Fundo listado (FIP, FIDC ou outro): pouco negociado e complexo; o app só acompanha"
    return "acao", sub or tipo, False, "Ativo da B3"


def main():
    todos, pagina = [], 1
    while True:
        j = json.load(urllib.request.urlopen(f"https://brapi.dev/api/quote/list?limit=2000&page={pagina}", timeout=60))
        todos += j["stocks"]
        if not j.get("hasNextPage"):
            break
        pagina += 1
    cat = {}
    for x in todos:
        t = str(x["stock"]).upper().strip()
        if not re.fullmatch(r"[A-Z0-9]{4,6}", t) or t.endswith("F"):  # mercado fracionário (PETR4F) não é ativo separado
            continue
        classe, tipo, recom, desc = classificar(x)
        giro = round((x.get("close") or 0) * (x.get("volume") or 0) / 1e6, 2)
        sem_nome = (x.get("name") or t).strip().upper() == t
        if (sem_nome and tipo != "bdr") or (x.get("close") or 0) < 1:
            recom = False  # fundo sem cadastro (ex.: FNAM11, um antigo fundo de incentivo) ou cota abaixo de R$ 1: só acompanhar
        setor = {"fii": "FII", "fiagro": "Fiagro", "etf": "ETF", "bdr": "BDR (exterior)", "cripto": "Cripto",
                 "fi-infra": "FI-Infra"}.get(tipo) or SETOR_PT.get(x.get("sector") or "") or None
        cat[t] = {"classe": classe, "nome": limpar_nome(x.get("name"), t), "descricao": desc, "tipo": tipo, "setor": setor,
                  "giro_mi": giro, "recomendavel": bool(recom and giro >= GIRO_CORTE / 1e6)}
    out = {"fonte": "brapi.dev/api/quote/list", "gerado": date.today().isoformat(), "corte_giro_mi": GIRO_CORTE / 1e6,
           "ativos": dict(sorted(cat.items()))}
    json.dump(out, open(DESTINO, "w"), ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print(len(cat), "ativos;", sum(v["recomendavel"] for v in cat.values()), "podem ser sugeridos")
    print(Counter((v["tipo"], v["recomendavel"]) for v in cat.values()))


if __name__ == "__main__":
    main()
