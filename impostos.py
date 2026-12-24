"""Todos os impostos da pessoa num lugar só: o painel do ano, os vencimentos e as contas de cada imposto.

O que já tinha conta própria continua no módulo dele e aqui só entra na soma: salário e INSS (`irpf.py`), ações, FIIs e
ETFs (`ir.py`), renda fixa (`rendafixa.py`) e empresa (`empresa.py`). Este módulo faz o resto:
- IPVA (por estado), IPTU e outras taxas do ano, com vencimentos e parcelas;
- venda de imóvel, carro ou outro bem (ganho de capital), compra de imóvel (ITBI), herança e doação (ITCMD);
- compras em sites do exterior, IOF do cartão lá fora, do câmbio e dos empréstimos, INSS de quem paga por conta própria;
- o imposto embutido nas compras, estimado pelos gastos lançados.

Regras conferidas em 23/12/2026 (mudou a lei: mude as constantes, `REGRAS_DE` e `testes/test_impostos.py`):
- IPVA: tabelas de 2026 e 2027 publicadas por CNN Brasil, Serasa, Canal VE, CustoCarro e outras. Onde elas divergem, a
  tabela guarda a faixa (menor e maior) e a tela mostra a faixa e pede para conferir. Isenção nacional com 20 anos ou mais:
  Emenda Constitucional 137/2025 (carros, caminhonetes e mistos; motos não estão na lista).
- Ganho de capital: Lei 13.259/2016 (15% a 22,5%), Lei 9.250/1995 (arts. 22 e 23), Lei 11.196/2005 (arts. 38 a 40) e Lei
  7.713/1988 (art. 18, imóveis comprados até 1988).
- ITCMD: LC 227/2026 (alíquota progressiva obrigatória, teto de 8%); alíquotas dos estados pelo Seu Dinheiro e InvestNews.
  As faixas em reais de cada estado não estão aqui: nos estados progressivos a conta sai como faixa, nunca como valor exato.
- Compras do exterior: Lei 15.502/2026 e Portaria MF 1.342/2026; ICMS de 17% ou 20% conforme o estado; CBS e IBS em 2027.
- IOF: Decreto 6.306/2007 com as alíquotas em vigor desde 07/2025.
- CBS, IBS, Imposto Seletivo, cashback e MEI em 2027: cartilha da Receita Federal de 16/12/2026.
- Onde a pessoa mora (estado e município): `locais.py` tem o ITBI de cada cidade, o ICMS de cada estado e a arrecadação da prefeitura;
  as tabelas federais (salário mínimo, INSS, imposto de renda) vêm de `tabelas.py`, que se atualiza sozinho.
- Exato ou previsão: o total do ano soma só valor exato (`EXATOS`). IPVA só é exato com o boleto do ano: o estado usa a FIPE de um mês
  que ele escolhe, e a consulta grátis da FIPE só traz o mês atual (conferido em 24/12/2026). IPTU só é exato com o carnê do ano.
- Imposto embutido: alíquotas efetivas sobre o consumo das famílias na matriz de insumo-produto de 2015 (Siqueira, Nogueira
  e Luna, 2021, tabela 4). São "por fora"; aqui viram a parte do preço pago: t / (1 + t). É sempre estimativa.
"""
import math
import re
import uuid
from datetime import date, timedelta
from urllib.parse import quote_plus

import armazem
import avisos
import contas
import ir
import irpf
import locais
from irpf import _brl, _num, _pct, cent

REGRAS_DE = "2026-12-23"
MAX_ITENS = 20
UFS = {"AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
       "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
       "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
       "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima",
       "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins"}
_NO, _NA = ("AC", "AP", "AM", "CE", "DF", "ES", "MA", "PA", "PR", "PI", "RJ", "RN", "RS", "TO"), ("BA", "PB")  # os outros: "em"

# ---- IPVA: (alíquota mais citada, menor, maior), em % do valor do veículo
IPVA_CARRO = {"AC": (2, 2, 2), "AL": (3, 2.75, 3.25), "AP": (3, 3, 3), "AM": (3, 1.5, 4), "BA": (2.5, 2.5, 2.5),
              "CE": (2.5, 2.5, 3.5), "DF": (3, 3, 3.5), "ES": (2, 2, 2), "GO": (3.75, 3, 3.75), "MA": (2.5, 2.5, 3),
              "MT": (3, 2, 4), "MS": (3, 3, 3.5), "MG": (4, 4, 4), "PA": (2.5, 2.5, 2.5), "PB": (2.5, 2.5, 2.5),
              "PR": (1.9, 1.9, 1.9), "PE": (2.4, 2.4, 3), "PI": (2.5, 2.5, 3), "RJ": (4, 4, 4), "RN": (3, 3, 3), "RS": (3, 3, 3),
              "RO": (3, 2, 3), "RR": (3, 2, 3), "SC": (2, 2, 2), "SP": (4, 4, 4), "SE": (2.5, 2.5, 3), "TO": (2.5, 2, 3.5)}
IPVA_MOTO = {"AC": (1, 1, 1), "AL": (2, 1, 3.25), "AP": (1.5, 1, 1.5), "AM": (3, 1, 3), "BA": (1, 1, 1.5), "CE": (2, 1, 3.5),
             "DF": (2, 2, 2), "ES": (1, 1, 1), "GO": (3, 2, 3), "MA": (1, 1, 2), "MT": (1, 1, 3.5), "MS": (2, 2, 2), "MG": (2, 2, 2),
             "PA": (1, 1, 1), "PB": (2.5, 1, 2.5), "PR": (1.9, 1.9, 1.9), "PE": (1, 1, 2), "PI": (2, 1.5, 2), "RJ": (2, 2, 2),
             "RN": (2, 1.5, 2), "RS": (2, 2, 2), "RO": (2, 1.5, 2), "RR": (2, 1, 2), "SC": (1, 1, 1), "SP": (2, 2, 2),
             "SE": (2, 1, 2), "TO": (2.5, 1, 3.5)}
# estados em que a alíquota depende do valor: (até quanto, alíquota até ali, alíquota acima)
IPVA_POR_VALOR = {("carro", "MA"): (150000, 2.5, 3), ("carro", "PI"): (150000, 2.5, 3), ("carro", "SE"): (120000, 2.5, 3),
                  ("moto", "MA"): (10000, 1, 2)}
MOTO_ISENTA_CC = {"SP": 180, "PR": 170, "PB": 170, "AM": 165}  # moto de pessoa física até essa cilindrada não paga
# elétrico em 2027: (alíquota, até que valor do carro ela vale ou None, observação). Fora daqui: paga como os outros.
IPVA_ELETRICO = {"AL": (1, None, "No ano da compra é isento e no seguinte paga 0,5%."), "AP": (0.5, None, ""),
                 "AM": (2, None, "A lei de dezembro de 2026 só vale 90 dias depois de publicada; antes era 1,5%."),
                 "BA": (0, 300000, "Isento até R$ 300 mil."), "DF": (0, None, "Isento se comprado em revenda do DF, até o fim de 2027."),
                 "MA": (0, None, "Isento; há fonte que limita a carro comprado em concessionária do estado."),
                 "MS": (0.9, None, "Desconto de 70% sobre a alíquota normal."), "PA": (0, 150000, "Isento até R$ 150 mil."),
                 "PB": (0, None, "Isento."), "PE": (0, 150000, "Isento até R$ 150 mil."), "PI": (1, None, ""), "RJ": (0.5, None, ""),
                 "RN": (1.5, None, ""), "RS": (0, None, "Isento para carro 100% elétrico."),
                 "TO": (0, None, "Isento se comprado novo em concessionária do estado.")}
IDADE_ISENTA = 20
EXATOS = ("calculado", "informado", "pago")  # só estes entram no total do ano; "estimado" é previsão e fica fora da soma
TIPOS_VEICULO = {"carro": "Carro ou caminhonete", "moto": "Moto"}
ENERGIAS = {"comum": "Gasolina, etanol, flex ou diesel", "hibrido": "Híbrido", "eletrico": "Elétrico"}

# ---- ganho de capital
GC_FAIXAS = [(5e6, 0.15), (10e6, 0.175), (30e6, 0.20), (math.inf, 0.225)]
GC_PEQUENO_VALOR, GC_UNICO_IMOVEL, GC_CODIGO = 35000.00, 440000.00, "4600"
BENS = {"imovel": "Imóvel", "veiculo": "Carro ou moto", "outro": "Outro bem"}

# ---- ITCMD: (menor, maior) alíquota em % na herança e na doação. Igual nos dois lados = alíquota única.
ITCMD = {"AC": ((4, 8), (2, 8)), "AL": ((4, 8), (1, 2)), "AP": ((2, 6), (2, 4)), "AM": ((2, 4), (2, 4)), "BA": ((4, 8), (3, 4)),
         "CE": ((2, 8), (2, 8)), "DF": ((4, 6), (4, 6)), "ES": ((4, 4), (4, 4)), "GO": ((2, 8), (2, 8)), "MA": ((3, 7), (1, 2)),
         "MT": ((2, 8), (2, 8)), "MS": ((6, 6), (3, 3)), "MG": ((5, 5), (5, 5)), "PA": ((2, 6), (2, 4)), "PB": ((2, 8), (2, 8)),
         "PR": ((4, 4), (4, 4)), "PE": ((2, 8), (2, 8)), "PI": ((2, 6), (2, 4)), "RJ": ((4, 8), (4, 8)), "RN": ((3, 6), (3, 6)),
         "RS": ((0, 6), (3, 4)), "RO": ((2, 4), (2, 4)), "RR": ((4, 4), (4, 4)), "SC": ((1, 8), (1, 8)), "SP": ((4, 4), (4, 4)),
         "SE": ((2, 8), (2, 8)), "TO": ((2, 8), (2, 8))}
ITCMD_TETO = 8.0
SP_DOACAO_ISENTA = 96050.00  # 2.500 UFESPs de 2026, por ano, entre a mesma pessoa que doa e a que recebe
ITBI_PADRAO, ITBI_MINIMO, ITBI_MAX = 3.0, 2.0, 5.0  # cidade sem alíquota conhecida: de 2% a 3%, como quase todas

# ---- compras em sites do exterior
ICMS_20 = {"AC", "AL", "BA", "CE", "MG", "PB", "PI", "RN", "RR", "SE"}  # os outros cobram 17%
II_ISENTO_USD, II_ALIQ, II_DEDUCAO_USD, REMESSA_MAX_USD = 50.0, 0.60, 30.0, 3000.0
CBS_2027, IBS_2027 = 0.104, 0.001

# ---- IOF
IOF_EXTERIOR = {"cartao": ("Cartão de crédito, débito ou pré-pago no exterior", 0.035), "especie": ("Dólar ou euro em dinheiro", 0.035),
                "conta": ("Mandar para conta sua lá fora (gastos)", 0.035), "investir": ("Mandar para investir lá fora", 0.011)}
IOF_DIA, IOF_FIXO, IOF_MAX_DIAS = 0.000082, 0.0038, 365

# ---- INSS de quem paga por conta própria (2026)
SALARIO_MINIMO_2027 = 1743.00  # anunciado pelo governo; em 23/12/2026 faltava o decreto (o valor que vale vem de `tabelas.py`)
PLANOS_INSS = {"completo": ("Completo (20%)", 0.20), "simplificado": ("Simplificado (11% do salário mínimo)", 0.11),
               "baixa_renda": ("Baixa renda, sem renda própria (5% do salário mínimo)", 0.05),
               "empresa": ("Presto serviço para empresas (11%, descontado por elas)", 0.11)}

# ---- imposto embutido: alíquota efetiva "por fora" sobre o consumo das famílias (2015), em %
EMBUTIDO = {"Energia e gás": 48.7, "Combustível": 45.0, "Telefone e internet": 42.2, "Água e esgoto": 11.0,
            "Cosméticos e limpeza": 35.1, "Eletrônicos": 31.9, "Roupas e calçados": 22.4, "Móveis": 21.9, "Remédios": 22.1,
            "Transporte e pedágio": 20.1, "Mercado": 18.9, "Restaurantes e delivery": 16.2, "Hospedagem": 16.0,
            "Streaming e cinema": 14.4, "Passagem aérea": 14.3, "Saúde (planos e consultas)": 5.1, "Serviços pessoais": 5.0,
            "Educação": 4.0, "Aluguel e condomínio": 0.8, "Outras compras": 19.1}
MEDIA_FAMILIAS = 19.1
ICMS_REDUZIDO = ("Energia e gás", "Combustível", "Telefone e internet")  # LC 194/2022 baixou o ICMS depois do estudo
# (categoria do gasto, [(padrão na descrição, grupo)], grupo quando nada casa)
_GRUPOS = {
    "Mercado": ([], "Mercado"),
    "Alimentação fora": ([], "Restaurantes e delivery"),
    "Transporte": ([(r"\bposto\b|combust|gasolina|etanol|diesel|shell|ipiranga|br mania", "Combustível")], "Transporte e pedágio"),
    "Moradia": ([], "Aluguel e condomínio"),
    "Contas da casa": ([(r"enel|\blight\b|cemig|copel|celesc|cpfl|energisa|neoenergia|coelba|equatorial|energia|\bluz\b|comgas|naturgy|\bgas\b|botijao", "Energia e gás"),
                        (r"sabesp|cedae|copasa|sanepar|embasa|\bagua\b|esgoto", "Água e esgoto"),
                        (r"\bvivo\b|\bclaro\b|\btim\b|\boi\b|\bnet\b|internet|telefon|celular", "Telefone e internet")], "Outras compras"),
    "Saúde": ([(r"farmac|drogaria|droga raia|drogasil|pague menos|panvel|remedio", "Remédios")], "Saúde (planos e consultas)"),
    "Educação": ([], "Educação"),
    "Lazer e viagens": ([(r"hotel|pousada|airbnb|booking", "Hospedagem"), (r"latam|gol linhas|azul linhas|\bgol\b|\bazul\b|passagem", "Passagem aérea"),
                         (r"cinema", "Streaming e cinema")], "Outras compras"),
    "Assinaturas": ([], "Streaming e cinema"),
    "Compras": ([(r"renner|riachuelo|c&a|\bcea\b|zara|shein|roupa|calcado|sapato|tenis", "Roupas e calçados"),
                 (r"kabum|celular|notebook|computador|\btv\b", "Eletrônicos"), (r"tok ?stok|ikea|leroy|movel|moveis", "Móveis")], "Outras compras"),
    "Cuidados pessoais": ([(r"cosmetic|boticario|natura|sephora|perfumaria", "Cosméticos e limpeza")], "Serviços pessoais"),
    "Pets": ([], "Outras compras"),
    "Outros": ([], "Outras compras"),
}  # Impostos e taxas, Transferências, Fatura do cartão e Investimentos não são compra: ficam de fora
# impostos pagos direto que aparecem nos gastos lançados
DIRETOS = [("IPVA", r"\bipva\b"), ("IPTU", r"\biptu\b"), ("ITBI", r"\bitbi\b"), ("ITCMD", r"\bitcmd\b|\bitcd\b"), ("IOF", r"\biof\b"),
           ("DAS", r"\bdas\b(?! )|\bdas (mei|simples)\b|simples nacional"), ("INSS", r"\binss\b|\bgps\b"),
           ("DARF e imposto de renda", r"\bdarf\b|imposto de renda|carne.?leao|\birpf\b"),
           ("Licenciamento", r"licenciamento")]


# ---------------------------------------------------------------- utilidades

def _uf(v):
    u = str(v or "").strip().upper()
    if u not in UFS:
        raise ValueError("Escolha o estado.")
    return u


def _data(v, nome, opcional=False):
    if not v and opcional:
        return None
    try:
        d = date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValueError(f"{nome}: data inválida.")
    if not 1900 <= d.year <= 2100:
        raise ValueError(f"{nome}: data inválida.")
    return d


def _escolha(v, opcoes, nome):
    if not isinstance(v, str) or v not in opcoes:
        raise ValueError(f"{nome}: escolha uma das opções.")
    return v


def _sim(v):
    return v is True or str(v).lower() in ("sim", "true", "1")


def _em(uf):
    return ("no " if uf in _NO else "na " if uf in _NA else "em ") + UFS[uf]


def _dm(d):
    return d.strftime("%d/%m/%Y")


def _aliq(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _mais_meses(d, n):
    m = d.month - 1 + n
    ano, mes = d.year + m // 12, m % 12 + 1
    ult = (date(ano + mes // 12, mes % 12 + 1, 1) - timedelta(days=1)).day
    return date(ano, mes, min(d.day, ult))


def exercicio(hoje):
    """De que ano é o IPVA e o IPTU que a pessoa vai pagar: em novembro e dezembro já é o do ano que vem."""
    return hoje.year + (1 if hoje.month >= 11 else 0)


def _res(titulo, valor, resumo, linhas=(), notas=(), selo="calculado", minimo=None, maximo=None, **extra):
    """Formato único do resultado de cada conta: a tela mostra todas do mesmo jeito."""
    return {"titulo": titulo, "valor": cent(valor), "resumo": resumo, "linhas": [list(x) for x in linhas], "notas": list(notas),
            "selo": selo, "minimo": None if minimo is None else cent(minimo), "maximo": None if maximo is None else cent(maximo), **extra}


def ano_do_valor(x):
    """De que ano é o boleto, o carnê ou a taxa que a pessoa informou. Sem o ano, vale o do vencimento; sem os dois, não dá para saber."""
    return x.get("ano_valor") or (int(x["vencimento"][:4]) if x.get("vencimento") else None)


def _ano_do_painel(x, valor, hoje):
    """Em novembro e dezembro o painel já olha o ano que vem; mas, se a pessoa informou o boleto deste ano, é ele que vale até a virada."""
    return hoje.year if valor and ano_do_valor(x) == hoje.year else exercicio(hoje)


def _de_outro_ano(x, que, ano):
    """Texto da previsão feita com o valor de outro ano."""
    a = ano_do_valor(x)
    return (f"É {que} de {a}. O de {ano} costuma mudar: informe quando receber." if a else f"Falta dizer de que ano é {que}: toque em Editar.")


def busca_ipva(uf):
    """Atalho para a pessoa abrir a consulta do IPVA no site do governo do estado. Só abre se ela tocar."""
    return "https://www.google.com/search?q=" + quote_plus(f"consultar valor do IPVA pela placa site:{uf.lower()}.gov.br")


# ---------------------------------------------------------------- IPVA

def ipva(v, ano):
    """IPVA do veículo no ano. v: tipo, uf, valor, ano (de fabricação), energia, cc, aliquota (a da pessoa) e pago (valor do
    boleto, que vence qualquer conta). Exato, só o boleto daquele ano e a isenção: o estado multiplica a alíquota pela tabela dele
    (a FIPE de um mês que ele escolhe), então o valor que a pessoa digita dá uma previsão."""
    tipo, uf, valor = v.get("tipo", "carro"), v["uf"], v.get("valor") or 0.0
    out = {"ano": ano, "aliquota": None, "minimo": None, "maximo": None, "isento": False, "selo": "estimado", "nota": ""}
    if v.get("pago") and ano_do_valor(v) == ano:
        return {**out, "valor": cent(v["pago"]), "selo": "informado", "como": f"Valor do boleto de {ano} que você informou."}
    idade = ano - v["ano"] if v.get("ano") else None
    if idade is not None and idade >= IDADE_ISENTA:
        if tipo == "carro":
            return {**out, "valor": 0.0, "isento": True, "selo": "calculado",
                    "como": f"Isento: em {ano} ele completa {idade} anos, e com {IDADE_ISENTA} anos ou mais não paga em nenhum estado (Emenda Constitucional 137/2025)."}
        out["nota"] = "A isenção nacional de 20 anos não cita motos: veja no Detran se o seu estado isenta a sua."
    if tipo == "moto" and uf in MOTO_ISENTA_CC and v.get("cc") and v["cc"] <= MOTO_ISENTA_CC[uf]:
        return {**out, "valor": 0.0, "isento": True, "selo": "calculado", "como": f"Isenta: {_em(uf)}, moto de até {MOTO_ISENTA_CC[uf]} cilindradas não paga."}
    if v.get("pago"):
        return {**out, "valor": cent(v["pago"]), "como": _de_outro_ano(v, "o boleto", ano)}
    if v.get("aliquota") is not None:
        a = v["aliquota"]
        return {**out, "valor": cent(valor * a / 100), "aliquota": a, "isento": a == 0, "selo": "calculado" if a == 0 else "estimado",
                "como": f"{_aliq(a)} (a alíquota que você informou) sobre {_brl(valor)}."}
    a, mn, mx = (IPVA_MOTO if tipo == "moto" else IPVA_CARRO)[uf]
    faixa = IPVA_POR_VALOR.get((tipo, uf))
    if faixa:
        a = mn = mx = faixa[1] if valor <= faixa[0] else faixa[2]
    if tipo == "carro" and v.get("energia") == "eletrico" and uf in IPVA_ELETRICO:
        ae, ate, obs = IPVA_ELETRICO[uf]
        if ate is None or valor <= ate:
            a = mn = mx = ae
        out["nota"] = (obs + " Confira na Secretaria da Fazenda do estado.").strip()
    elif tipo == "carro" and v.get("energia") == "hibrido":
        if uf == "SP":
            a = mn = 1.0
            mx = 4.0
            out["nota"] = "Em São Paulo, híbrido flex paga 1% em 2027; os outros híbridos pagam 4%."
        else:
            out["nota"] = "Alguns estados cobram menos de híbrido: confira e, se for o caso, informe a alíquota."
    x = locais.achado("ipva", uf) if tipo == "carro" and not faixa and a >= 1 and v.get("energia", "comum") == "comum" else None
    if x and not x["bate"]:  # o guia público diverge da tabela: vira faixa, nunca troca o valor em silêncio
        mn, mx = min(mn, *x["valores"]), max(mx, *x["valores"])
    out.update(aliquota=a, valor=cent(valor * a / 100), isento=a == 0)
    if mn < mx:
        out.update(minimo=cent(valor * mn / 100), maximo=cent(valor * mx / 100),
                   nota=(out["nota"] + f" {_em(uf)[0].upper() + _em(uf)[1:]} a alíquota vai de {_aliq(mn)} a {_aliq(mx)}, conforme o veículo ou a fonte: confira "
                         "no site do Detran ou da Fazenda e informe a sua.").strip())
    out["como"] = ("Isento nas regras do estado." if a == 0 else f"{_aliq(a)} {_em(uf)} sobre {_brl(valor)} (valor de tabela do veículo).")
    return out


def iptu(im, ano):
    """Exato, só o carnê daquele ano: a prefeitura corrige o valor venal todo ano e soma taxas (lixo, iluminação)."""
    if im.get("pago"):
        certo = ano_do_valor(im) == ano
        return {"valor": cent(im["pago"]), "selo": "informado" if certo else "estimado",
                "como": f"Valor do carnê de {ano} que você informou." if certo else _de_outro_ano(im, "o carnê", ano)}
    v, a = im.get("valor") or 0.0, im.get("aliquota") or 0.0
    return {"valor": cent(v * a / 100), "selo": "estimado", "como": f"{_aliq(a)} sobre o valor venal de {_brl(v)}, sem as taxas que vêm no carnê."}


def outro(o, ano):
    certo = ano_do_valor(o) == ano
    return {"valor": o["valor"], "selo": "informado" if certo else "estimado",
            "como": f"Valor de {ano} que você informou." if certo else _de_outro_ano(o, "o valor", ano)}


# ---------------------------------------------------------------- cadastro (carros, imóveis e outras taxas do ano)

def _parcelas(v):
    try:
        n = int(v or 1)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Parcelas: informe um número inteiro.")
    if not 1 <= n <= 12:
        raise ValueError("Parcelas: de 1 a 12.")
    return n


def _nome(v, padrao):
    return " ".join(str(v or "").split())[:60] or padrao


def _comum(x):
    venc = _data(x.get("vencimento"), "Vencimento", opcional=True)
    return {"id": str(x.get("id") or "")[:12] if re.fullmatch(r"[0-9a-f]{12}", str(x.get("id") or "")) else uuid.uuid4().hex[:12],
            "vencimento": venc.isoformat() if venc else None, "parcelas": _parcelas(x.get("parcelas")),
            "ano_valor": int(_num(x["ano_valor"], "Ano do valor", 2000, 2100)) if x.get("ano_valor") else None}


def limpar_veiculo(x):
    tipo = _escolha(x.get("tipo") or "carro", TIPOS_VEICULO, "Tipo de veículo")
    valor, pago = _num(x.get("valor"), "Valor do veículo"), _num(x.get("pago"), "Valor do boleto")
    if not valor and not pago:
        raise ValueError("Informe o valor do veículo na tabela FIPE ou o valor do boleto do IPVA.")
    ano = None
    if x.get("ano"):
        ano = int(_num(x["ano"], "Ano de fabricação", 1900, date.today().year + 1))
    aliq = x.get("aliquota")
    return {**_comum(x), "nome": _nome(x.get("nome"), "Meu carro" if tipo == "carro" else "Minha moto"), "tipo": tipo, "uf": _uf(x.get("uf")),
            "valor": valor, "ano": ano, "energia": _escolha(x.get("energia") or "comum", ENERGIAS, "Combustível"),
            "cc": int(_num(x.get("cc"), "Cilindradas", 0, 3000)) or None, "pago": pago or None,
            "aliquota": None if aliq in (None, "") else _num(aliq, "Alíquota do IPVA", 0, 10)}


def limpar_imovel(x):
    valor, aliq, pago = _num(x.get("valor"), "Valor venal"), _num(x.get("aliquota"), "Alíquota do IPTU", 0, 15), _num(x.get("pago"), "Valor do carnê")
    if not pago and not (valor and aliq):
        raise ValueError("Informe o valor do IPTU no carnê. Se ainda não recebeu, informe o valor venal e a alíquota do carnê passado.")
    return {**_comum(x), "nome": _nome(x.get("nome"), "Minha casa"), "valor": valor or None, "aliquota": aliq or None, "pago": pago or None}


def limpar_outro(x):
    valor = _num(x.get("valor"), "Valor por ano")
    if not valor:
        raise ValueError("Informe quanto paga por ano.")
    if not str(x.get("nome") or "").strip():
        raise ValueError("Dê um nome para esse imposto ou taxa.")
    return {**_comum(x), "nome": _nome(x.get("nome"), ""), "valor": valor}


LIMPAR = {"veiculos": limpar_veiculo, "imoveis": limpar_imovel, "outros": limpar_outro}


def ler(uid):
    d = armazem.ler("impostos", uid)
    x = (d["dados"] if d else None) or {}
    return {k: list(x.get(k) or []) for k in LIMPAR}


def local(uid):
    """Onde a pessoa mora: {"uf", "ibge", "cidade"} ou None."""
    d = armazem.ler("impostos", uid)
    x = ((d["dados"] if d else None) or {}).get("local")
    return x if x and locais.municipio(x.get("ibge")) else None


def salvar_local(uid, ibge):
    novo = locais.limpar_local(ibge)
    avisos.atualizar("impostos", uid, {}, lambda d: d.update(local=novo))
    return novo


def salvar_item(uid, lista, item):
    """Cria ou troca (mesmo id) um carro, imóvel ou taxa."""
    if lista not in LIMPAR:
        raise ValueError("Cadastro inválido.")
    novo = LIMPAR[lista](item)

    def muda(d):
        xs = d.setdefault(lista, [])
        pos = next((i for i, y in enumerate(xs) if y["id"] == novo["id"]), None)
        if pos is not None:
            xs[pos] = novo
        elif len(xs) >= MAX_ITENS:
            raise ValueError(f"Dá para cadastrar até {MAX_ITENS}.")
        else:
            xs.append(novo)
    avisos.atualizar("impostos", uid, {}, muda)
    return novo


def apagar_item(uid, lista, iid):
    if lista not in LIMPAR:
        raise KeyError(lista)

    def muda(d):
        antes = d.get(lista) or []
        d[lista] = [y for y in antes if y["id"] != iid]
        if len(d[lista]) == len(antes):
            raise KeyError(iid)
    avisos.atualizar("impostos", uid, {}, muda)


# ---------------------------------------------------------------- venda de imóvel, carro ou outro bem

def _reducao_1988(ano):
    """Imóvel comprado até 1988: 5% a menos de lucro por ano (100% até 1969). Lei 7.713/1988, art. 18."""
    return 1.0 if ano <= 1969 else max(0.0, (1989 - ano) * 0.05)


def _fatores_imovel(compra, venda):
    """Fatores da Lei 11.196/2005 (art. 40), contando o mês da compra e o da venda, como no programa da Receita."""
    n = lambda a, b: max((b.year - a.year) * 12 + b.month - a.month + 1, 0)
    ini, corte, depois = max(compra, date(1996, 1, 1)), date(2005, 11, 30), date(2005, 12, 1)
    m1 = n(ini, min(venda, corte)) if ini <= corte else 0
    m2 = n(max(compra, depois), venda) if venda >= depois else 0
    return m1, m2, (1 / 1.0060) ** m1 * (1 / 1.0035) ** m2


def _ir_ganho(g):
    total, ant = 0.0, 0.0
    for lim, a in GC_FAIXAS:
        if g <= ant:
            break
        total += (min(g, lim) - ant) * a
        ant = lim
    return total


def ganho_capital(bem="imovel", compra=0, custos=0, data_compra="", venda=0, corretagem=0, data_venda="", unico=False, reinveste=0):
    _escolha(bem, BENS, "O que vendeu")
    compra, custos = _num(compra, "Valor da compra"), _num(custos, "Gastos que somam ao custo")
    venda, corretagem, reinveste = _num(venda, "Valor da venda"), _num(corretagem, "Corretagem"), _num(reinveste, "Valor usado em outro imóvel")
    if venda <= 0:
        raise ValueError("Informe por quanto vendeu ou pretende vender.")
    dv = _data(data_venda, "Data da venda", opcional=True) or date.today()
    dc = _data(data_compra, "Data da compra", opcional=bem != "imovel")
    if dc and dc > dv:
        raise ValueError("A data da compra é depois da venda.")
    if corretagem >= venda:
        raise ValueError("Corretagem maior que a venda: confira os valores.")
    custo, liquida = compra + custos, venda - corretagem
    lucro = cent(liquida - custo)
    titulo = {"imovel": "Venda de imóvel", "veiculo": "Venda de carro ou moto", "outro": "Venda de bem"}[bem]
    linhas = [("Venda, já sem a corretagem", liquida), ("Custo (compra e gastos comprovados)", -custo), ("Lucro", lucro)]
    if lucro <= 0:
        return _res(titulo, 0, "Sem imposto: não houve lucro.", linhas,
                    ["O imposto é só sobre o lucro. Mesmo sem imposto, informe a venda na declaração anual."])
    if venda <= GC_PEQUENO_VALOR:
        return _res(titulo, 0, f"Sem imposto: venda de até {_brl(GC_PEQUENO_VALOR)} no mês é isenta.", linhas,
                    ["O limite vale para a soma dos bens parecidos vendidos no mesmo mês. Informe a venda na declaração anual."])
    if bem == "imovel" and _sim(unico) and venda <= GC_UNICO_IMOVEL:
        return _res(titulo, 0, f"Sem imposto: único imóvel, vendido por até {_brl(GC_UNICO_IMOVEL)}.", linhas,
                    ["Vale se era o seu único imóvel e você não vendeu nenhum outro nos últimos 5 anos. Informe a venda na declaração anual."])
    base, notas = lucro, []
    if bem == "imovel":
        r88 = _reducao_1988(dc.year)
        if r88:
            base *= 1 - r88
            linhas.append((f"Redução de {_aliq(r88 * 100)} (imóvel comprado até 1988)", cent(base - lucro)))
        m1, m2, fator = _fatores_imovel(dc, dv)
        antes = base
        base *= fator
        if antes - base >= 0.01:
            linhas.append((f"Redução pelo tempo com o imóvel ({m1 + m2} meses)", cent(base - antes)))
        if dc.year < 1996:
            notas.append("Imóvel comprado antes de 1996 pode ter o custo corrigido até 1995: use o programa da Receita para o valor certo.")
        if reinveste > 0:
            parte = min(reinveste / liquida, 1.0)
            linhas.append((f"Parte isenta por comprar outro imóvel residencial ({_pct(parte)} da venda)", cent(-base * parte)))
            base *= 1 - parte
            notas.append("A isenção vale para imóvel residencial, com o dinheiro usado em até 180 dias do contrato de venda na compra de outro "
                         "residencial no Brasil, uma vez a cada 5 anos. Terreno, construção e reforma não contam.")
        elif not _sim(unico):
            notas.append("Se o imóvel for residencial e você comprar outro residencial em até 180 dias, a parte usada fica isenta: teste no campo acima.")
    base = cent(base)
    imp = cent(_ir_ganho(base))
    venc = ir.ultimo_dia_util(dv.year + dv.month // 12, dv.month % 12 + 1)
    linhas += [("Lucro que paga imposto", base), ("Imposto", imp)]
    if imp <= 0:
        return _res(titulo, 0, "Sem imposto: a isenção cobre todo o lucro.", linhas, notas)
    notas = [f"Pague com DARF código {GC_CODIGO} até {_dm(venc)} (último dia útil do mês seguinte ao do recebimento). Se receber em parcelas, "
             "o imposto acompanha cada parcela.",
             "O valor certo e o DARF saem do Programa de Ganhos de Capital da Receita (GCAP). Somam ao custo, com comprovante: ITBI, escritura, "
             "corretagem paga na compra e reformas informadas na declaração."] + notas
    return _res(titulo, imp, f"Imposto de {_brl(imp)} ({_pct(imp / lucro)} do lucro).", linhas, notas, vencimento=venc.isoformat())


# ---------------------------------------------------------------- compra de imóvel, herança e doação

def itbi(valor=0, aliquota=None, ibge=None, financiado=0):
    """ITBI pela alíquota da cidade do imóvel. A que a pessoa informa vence a tabela; cidade sem alíquota conhecida sai como faixa."""
    valor, financiado = _num(valor, "Valor do imóvel"), _num(financiado, "Valor financiado")
    if valor <= 0:
        raise ValueError("Informe o valor do imóvel.")
    if financiado > valor:
        raise ValueError("O valor financiado não pode ser maior que o do imóvel.")
    m = locais.municipio(ibge) if ibge not in (None, "") else None
    if ibge not in (None, "") and not m:
        raise ValueError("Escolha a cidade na lista.")
    propria = aliquota not in (None, "", 0)
    r = None if propria else locais.regra_itbi(m["ibge"]) if m else None
    onde = f" {'no' if m['cidade'] == 'Rio de Janeiro' else 'em'} {m['cidade']}" if m else ""
    titulo = "Compra de imóvel (ITBI)" + (f": {m['cidade']}, {m['uf']}" if m else "")
    base = ["Se a prefeitura tiver um valor de referência maior que o da compra, ela pode cobrar sobre ele.", "Escritura e registro são cobrados à parte pelo cartório."]
    if propria or not r:
        a = _num(aliquota, "Alíquota do ITBI", 0, ITBI_MAX) if propria else ITBI_PADRAO
        imp, menor = cent(valor * a / 100), cent(valor * ITBI_MINIMO / 100)
        if propria:
            return _res(titulo, imp, f"ITBI de {_brl(imp)}, pago por quem compra, antes de registrar o imóvel.",
                        [("Valor do imóvel", valor), (f"ITBI ({_aliq(a)}, a que você informou)", imp)], ["Em muitas cidades a parte financiada pela casa própria (SFH) paga menos."] + base)
        return _res(titulo, imp, f"ITBI entre {_brl(menor)} e {_brl(imp)}, pago por quem compra, antes de registrar o imóvel.",
                    [("Valor do imóvel", valor), (f"Se a cidade cobra {_aliq(ITBI_MINIMO)}", menor), (f"Se a cidade cobra {_aliq(a)}", imp)],
                    [f"Ainda não tenho a alíquota de {m['cidade']}: veja no site da prefeitura e informe acima para a conta exata." if m
                     else "Cada prefeitura tem a sua alíquota, quase sempre de 2% a 3%: escolha a cidade do imóvel para eu usar a dela."] + base,
                    selo="estimado", minimo=menor, maximo=imp, busca=locais.busca_itbi(m) if m else None)
    # parte financiada pela casa própria, quando a cidade cobra menos dela
    reduzida, parte = 0.0, 0.0
    if r["sfh"] and financiado > 0 and (r["sfh"][2] is None or valor <= r["sfh"][2]):
        parte = min(financiado, r["sfh"][1] or financiado)
        reduzida = cent(parte * r["sfh"][0] / 100)
    conta = lambda a: cent(reduzida + (valor - parte) * a / 100)
    imp, menor, maior = conta(r["a"]), None, None
    linhas = [("Valor do imóvel", valor)]
    if parte:
        linhas.append((f"Parte financiada de {_brl(parte)} ({_aliq(r['sfh'][0])})", reduzida))
    notas = []
    if r["cedo"]:
        menor, maior = conta(r["cedo"][0]), imp
        linhas += [(f"ITBI com {_aliq(r['cedo'][0])}, {r['cedo'][1]}", menor), (f"ITBI com {_aliq(r['a'])}, fora desse prazo", imp)]
        resumo = f"ITBI de {_brl(menor)} {r['cedo'][1]}; fora desse prazo, {_brl(imp)}."
    elif r["minimo"] is not None:
        menor, maior = conta(r["minimo"]), conta(r["maximo"])
        linhas += [(f"ITBI com {_aliq(r['minimo'])}", menor), (f"ITBI com {_aliq(r['maximo'])}", maior)]
        resumo = f"ITBI entre {_brl(menor)} e {_brl(maior)}: há duas alíquotas publicadas{onde}."
    else:
        linhas.append((f"ITBI{' total' if parte else ''} ({_aliq(r['a'])}{' no restante' if parte else ''})", imp))
        resumo = f"ITBI de {_brl(imp)}{onde}, pago por quem compra, antes de registrar o imóvel."
    if r["sfh"] and not parte:
        lim = [f"até {_brl(r['sfh'][1])} financiados" if r["sfh"][1] else "", f"em imóvel de até {_brl(r['sfh'][2])}" if r["sfh"][2] else ""]
        lim = " e ".join(x for x in lim if x)
        notas.append(f"{m['cidade']} cobra só {_aliq(r['sfh'][0])} da parte financiada pela casa própria (SFH)" + (f", {lim}" if lim else "")
                     + (": informe quanto vai financiar para a conta exata." if not financiado else ". O seu caso passa do limite."))
    if r["obs"]:
        notas.append(r["obs"])
    em = _dm(date.fromisoformat(r["data"]))
    notas.append(f"Alíquota conferida em {em}." if r["lei"] else
                 (f"Comparada com o guia em {em}." if r["minimo"] is not None and r["origem"] == "tabela" else
                  f"Alíquota vista em {em} em guia, notícia ou página que cita a cidade, sem conferência na lei.") + " Confirme na prefeitura antes de pagar.")
    return _res(titulo, imp, resumo, linhas, notas + base, selo="calculado" if r["lei"] else "estimado", minimo=menor, maximo=maior, fonte=r["fonte"], busca=None if r["lei"] else locais.busca_itbi(m))


def itcmd(uf="", tipo="heranca", valor=0, aliquota=None):
    uf = _uf(uf)
    _escolha(tipo, ("heranca", "doacao"), "Tipo")
    valor = _num(valor, "Valor recebido")
    if valor <= 0:
        raise ValueError("Informe o valor que cada pessoa vai receber.")
    nome = "herança" if tipo == "heranca" else "doação"
    titulo = f"{nome.capitalize()} ({UFS[uf]})"
    notas = ["Previdência privada (VGBL e PGBL) paga aos beneficiários na morte do titular não paga esse imposto (STF, Tema 1.214).",
             "Imóvel paga no estado onde ele fica; dinheiro e outros bens, no estado de quem doou ou de quem faleceu."]
    if aliquota not in (None, "", 0):
        a = _num(aliquota, "Alíquota", 0, ITCMD_TETO)
        imp = cent(valor * a / 100)
        return _res(titulo, imp, f"Imposto de {_brl(imp)} com a alíquota de {_aliq(a)} que você informou.", [("Valor recebido", valor), (f"Imposto ({_aliq(a)})", imp)], notas)
    if uf == "SP" and tipo == "doacao" and valor <= SP_DOACAO_ISENTA:
        return _res(titulo, 0, f"Sem imposto: em São Paulo, doação de até {_brl(SP_DOACAO_ISENTA)} no ano é isenta.", [("Valor recebido", valor)],
                    ["O limite soma tudo o que a mesma pessoa doou para você no ano (2.500 UFESPs de 2026). Mesmo isenta, a doação vai na declaração do imposto de renda dos dois."])
    mn, mx = ITCMD[uf][0 if tipo == "heranca" else 1]
    i1, i2 = cent(valor * mn / 100), cent(valor * mx / 100)
    if mn == mx:
        return _res(titulo, i1, f"Imposto de cerca de {_brl(i1)} ({_aliq(mn)}, alíquota única do estado).", [("Valor recebido", valor), (f"Imposto ({_aliq(mn)})", i1)],
                    ["A lei nacional (LC 227/2026) manda cobrar mais de quem recebe mais, até 8%: estados com alíquota única precisam mudar a própria lei. "
                     "Confira antes de assinar."] + notas)
    return _res(titulo, i2, f"Entre {_brl(i1)} e {_brl(i2)}: o estado cobra de {_aliq(mn)} a {_aliq(mx)}, mais de quem recebe mais.",
                [("Valor recebido", valor), (f"Com a menor alíquota ({_aliq(mn)})", i1), (f"Com a maior alíquota ({_aliq(mx)})", i2)],
                ["Veja no site da Secretaria da Fazenda a faixa do seu valor e informe a alíquota para a conta exata. Muitos estados isentam valores pequenos ou o imóvel onde a família mora."] + notas,
                selo="estimado", minimo=i1, maximo=i2)


# ---------------------------------------------------------------- compras no exterior, IOF e INSS por conta própria

def _remessa(v, dolar, icms, conforme, cbs):
    usd = v / dolar
    if conforme:
        ii = 0.0 if usd <= II_ISENTO_USD else max(v * II_ALIQ - II_DEDUCAO_USD * dolar, 0.0)
    else:
        ii = v * II_ALIQ
    novos = (v + ii) * (CBS_2027 + IBS_2027) if cbs else 0.0
    ic = (v + ii) / (1 - icms) * icms
    return cent(ii), cent(novos), cent(ic)


def importacao(valor_usd=0, uf="", conforme=True, dolar=0, hoje=None):
    uf, usd, dolar = _uf(uf), _num(valor_usd, "Valor da compra"), _num(dolar, "Dólar", 0.5, 100)
    if usd <= 0:
        raise ValueError("Informe o valor da compra em dólar, com frete e seguro.")
    if usd > REMESSA_MAX_USD:
        raise ValueError("Acima de US$ 3 mil a compra segue outra regra de importação: consulte a Receita ou um despachante.")
    hoje, conforme = hoje or date.today(), _sim(conforme)
    v, icms = cent(usd * dolar), 0.20 if uf in ICMS_20 else 0.17
    com_cbs = hoje >= date(2027, 1, 1)
    ii, novos, ic = _remessa(v, dolar, icms, conforme, com_cbs)
    total = cent(ii + novos + ic)
    linhas = [(f"Compra (dólar a {_brl(dolar)})", v), ("Imposto de importação", ii)]
    if com_cbs:
        linhas.append(("CBS e IBS (10,5%)", novos))
    linhas += [(f"ICMS {_em(uf)} ({_aliq(icms * 100)})", ic), ("Total a pagar com a compra", cent(v + total))]
    notas = []
    if not com_cbs:
        x = _remessa(v, dolar, icms, conforme, True)
        notas.append(f"A partir de 1º de janeiro de 2027 entra também a CBS: a mesma compra pagaria cerca de {_brl(sum(x))} de imposto.")
    notas += ["Até US$ 50 em site do Remessa Conforme (Shein, Shopee, AliExpress, Amazon e outros) o imposto de importação é zero; acima disso são 60%, com "
              "desconto de US$ 30. O ICMS é sempre cobrado." if conforme else
              "Site fora do Remessa Conforme paga 60% de importação em qualquer valor, na chegada da encomenda, e sem o desconto de US$ 30.",
              "O valor inclui frete e seguro. A Receita usa o dólar do dia dela: pode dar uma pequena diferença."
              + (" As regras de 2027 para encomendas ainda estão sendo detalhadas." if com_cbs else "")]
    return _res("Compra em site do exterior", total, f"Imposto de {_brl(total)}: {_pct(total / v)} a mais sobre a compra de {_brl(v)}.", linhas, notas, selo="estimado")


def iof_exterior(como="cartao", valor=0):
    _escolha(como, IOF_EXTERIOR, "Forma de pagamento")
    valor = _num(valor, "Valor em reais")
    if valor <= 0:
        raise ValueError("Informe o valor da compra em reais.")
    nome, a = IOF_EXTERIOR[como]
    imp = cent(valor * a)
    return _res("IOF no exterior", imp, f"IOF de {_brl(imp)} ({_aliq(a * 100)}).", [(nome, valor), (f"IOF ({_aliq(a * 100)})", imp), ("Total", cent(valor + imp))],
                ["Além do IOF, o banco cobra uma margem no câmbio, que costuma pesar mais que o imposto: compare o dólar usado por cada um.",
                 "O governo pode mudar o IOF por decreto, valendo na hora."])


def iof_emprestimo(valor=0, meses=12, juros_mes=0):
    valor, juros = _num(valor, "Valor do empréstimo"), _num(juros_mes, "Juros por mês", 0, 100) / 100
    if valor <= 0:
        raise ValueError("Informe o valor do empréstimo.")
    n = int(_num(meses, "Meses", 1, 600))
    saldo, diario = valor, 0.0
    parc = valor / n if not juros else valor * juros / (1 - (1 + juros) ** -n)
    for k in range(1, n + 1):
        amort = saldo if k == n else parc - saldo * juros  # a última parcela quita o que sobrou (sem resto de centavos)
        saldo -= amort
        diario += amort * min(30 * k, IOF_MAX_DIAS) * IOF_DIA
    diario, fixo = cent(diario), cent(valor * IOF_FIXO)
    tot = cent(diario + fixo)
    return _res("IOF do empréstimo", tot, f"IOF de {_brl(tot)} ({_pct(tot / valor)} do valor), cobrado na contratação.",
                [("Empréstimo", valor), ("IOF por dia (0,0082% ao dia, até 365 dias)", diario), ("IOF fixo (0,38%)", fixo)],
                ["O banco costuma somar o IOF ao empréstimo, e aí ele também paga juros. O número para comparar bancos é o CET (custo efetivo total).",
                 "Financiamento da casa própria não paga IOF. Rotativo do cartão e cheque especial pagam sobre os dias usados."])


def inss_proprio(plano="completo", valor=0):
    _escolha(plano, PLANOS_INSS, "Plano")
    nome, a = PLANOS_INSS[plano]
    informado = _num(valor, "Valor")
    v = irpf.vigente()
    minimo, teto = v["minimo"], v["inss"][-1][0]
    notas = [f"Valores de {v['minimo_ano']}: salário mínimo de {_brl(minimo)}" + (f" e teto de {_brl(teto)}." if v["inss_ano"] == v["minimo_ano"] else
                                                                                   f". O teto de {v['minimo_ano']} ainda não saiu: usei o de {v['inss_ano']}, {_brl(teto)}.")
             + (f" Em 2027 o mínimo anunciado é {_brl(SALARIO_MINIMO_2027)}; o app troca sozinho quando ele começar a valer." if v["minimo_ano"] == 2026 else "")]
    if plano == "completo":
        base = min(max(informado or minimo, minimo), teto)
        notas.insert(0, "Dá direito a se aposentar com mais de um salário mínimo, conforme o valor sobre o qual você paga.")
    elif plano == "empresa":
        if informado <= 0:
            raise ValueError("Informe o valor do serviço no mês.")
        base = min(informado, teto)
        notas.insert(0, "Quem recolhe é a empresa: o desconto tem de aparecer no recibo (RPA). Se recebeu menos que um salário mínimo no mês, complete a diferença.")
    else:
        base = minimo
        notas.insert(0, "Aposentadoria só por idade e no valor de um salário mínimo." + (
            " Só para quem não tem renda própria, cuida da casa e está no CadÚnico com renda familiar de até 2 salários mínimos." if plano == "baixa_renda" else ""))
    imp = cent(base * a)
    if plano != "empresa":
        notas.append("Vence no dia 15 do mês seguinte. A guia sai no site ou no app Meu INSS.")
    return _res("INSS por conta própria", imp, f"{_brl(imp)} por mês, {_brl(imp * 12)} por ano.", [(nome, None), ("Contribui sobre", base), (f"INSS ({_aliq(a * 100)})", imp)], notas)


CALCULOS = {"ganho": ganho_capital, "importacao": importacao, "iof": iof_exterior, "emprestimo": iof_emprestimo, "itbi": itbi,
            "itcmd": itcmd, "inss": inss_proprio}


def calcular(tipo, dados):
    """Roda uma das contas com o que veio da tela. Campo desconhecido é ignorado; valor inválido vira ValueError."""
    if tipo not in CALCULOS:
        raise ValueError("Conta desconhecida.")
    fn = CALCULOS[tipo]
    aceitos = set(fn.__code__.co_varnames[:fn.__code__.co_argcount]) - {"hoje"}
    return fn(**{k: v for k, v in (dados or {}).items() if k in aceitos and v is not None})


# ---------------------------------------------------------------- imposto embutido nas compras

def _texto(it):
    return contas.sem_acento(str(it.get("descricao", ""))).lower()


def direto(it):
    """O imposto pago direto que este gasto é (IPVA, IPTU, DARF...), ou None."""
    t = _texto(it)
    return next((n for n, pad in DIRETOS if re.search(pad, t)), None)


def _janela(itens, hoje):
    """Gastos dos últimos 12 meses (sem os futuros) e quantos meses eles cobrem (pelo menos 1)."""
    ini = (hoje - timedelta(days=364)).isoformat()
    xs = [i for i in itens or [] if (i.get("valor") or 0) < 0 and ini <= str(i.get("data", "")) <= hoje.isoformat()]
    if not xs:
        return [], 0.0
    dias = (hoje - date.fromisoformat(min(i["data"] for i in xs)[:10])).days + 1
    return xs, min(max(dias / (365 / 12), 1.0), 12.0)


def embutidos(itens, hoje):
    """Imposto embutido no que a pessoa compra, por ano, no ritmo dos gastos lançados (até 12 meses). Estimativa."""
    xs, meses = _janela(itens, hoje)
    g = {}
    for it in xs:
        if it.get("categoria") not in _GRUPOS or direto(it):
            continue
        regras, padrao = _GRUPOS[it["categoria"]]
        t = _texto(it)
        nome = next((n for pad, n in regras if re.search(pad, t)), padrao)
        g[nome] = g.get(nome, 0.0) - float(it["valor"])
    if not g:
        return {"total_ano": 0.0, "gasto_ano": 0.0, "meses": 0, "grupos": []}
    k = 12 / meses
    grupos = [{"nome": n, "gasto_ano": cent(v * k), "imposto_ano": cent(v * k * EMBUTIDO[n] / (100 + EMBUTIDO[n])),
               "pct_do_preco": round(EMBUTIDO[n] / (100 + EMBUTIDO[n]) * 100, 1), "pode_ser_menor": n in ICMS_REDUZIDO} for n, v in g.items()]
    grupos.sort(key=lambda x: -x["imposto_ano"])
    return {"total_ano": cent(sum(x["imposto_ano"] for x in grupos)), "gasto_ano": cent(sum(x["gasto_ano"] for x in grupos)),
            "meses": round(meses, 1), "grupos": grupos}


def diretos_lancados(itens, hoje):
    xs, _ = _janela(itens, hoje)
    out = {}
    for it in xs:
        n = direto(it)
        if n and it.get("categoria") not in ("Fatura do cartão", "Investimentos"):
            out[n] = cent(out.get(n, 0.0) - float(it["valor"]))
    return out


# ---------------------------------------------------------------- painel do ano

GRUPOS = {"renda": "Sobre o que você ganha", "bens": "Sobre o que você tem", "investimentos": "Sobre os investimentos",
          "consumo": "Embutido no que você compra"}


def painel(cad, itens, hoje, mensal=None, anual=None, renda_mes=0, meses_ir=(), rf_mes=0, empresa=None, casa=False, inss_ano=0):
    """O imposto que a pessoa paga em um ano. O total soma só valor exato: conta feita pela lei com os números da pessoa, boleto,
    carnê ou holerite informado e imposto lançado nos gastos (`EXATOS`). O que é previsão (IPVA sem o boleto, IPTU sem o carnê,
    imposto dentro dos preços) aparece à parte, em `previsto_ano`, com o que falta para virar exato. Nada é contado duas vezes:
    IPVA e IPTU cadastrados valem no lugar dos lançados nos gastos, e imposto pago direto não entra na estimativa do embutido."""
    linhas, falta = [], []
    add = lambda grupo, nome, valor, selo, como, **k: linhas.append({"grupo": grupo, "nome": nome, "valor": cent(valor), "selo": selo, "como": como, **k})
    pagos = diretos_lancados(itens, hoje)
    # renda
    clt = bool(mensal and mensal["tipo"] == "clt")
    n = mensal["no_ano"] if mensal else None
    renda_ano, renda_tipo = 0.0, None
    if anual:
        add("renda", "Imposto de renda", anual["devido"], "calculado",
            f"Declaração de {anual['ano']}, no modelo {'completo' if anual['melhor'] == 'completa' else 'simplificado'}, com os números que você informou.")
        renda_ano, renda_tipo = anual["rendimentos"] + (mensal["bruto"] if clt else 0.0), "bruta"
    elif mensal:
        add("renda", "Imposto de renda", n["ir"], "estimado" if n["previsao"] else "calculado",
            "Pela lei, no ano inteiro: 12 " + ("salários" + (" e o terço de férias" if n["terco"] else "") if clt else "meses")
            + f", no modelo {'completo' if n['modelo'] == 'completa' else 'simplificado'} da declaração." + (
                " A tabela do ano novo ainda não saiu por completo." if n["previsao"] else "")
            + " Se você tem outra renda ou gastos com saúde e escola, preencha a declaração anual: ela passa a valer aqui.")
        renda_ano, renda_tipo = n["rendimentos"] + (mensal["bruto"] if clt else 0.0), "bruta"
    ir_13 = anual["ir_13"] if anual and anual.get("ir_13") is not None else n["ir_13"] if clt else 0.0
    if ir_13:
        add("renda", "Imposto de renda do 13º", ir_13, "informado" if anual and anual.get("ir_13") is not None else "calculado",
            "Descontado do 13º, à parte da declaração. Não volta na restituição.")
    if anual and inss_ano:
        x13 = n["inss_13"] if clt else 0.0
        add("renda", "INSS", inss_ano + x13, "informado", "O INSS do ano que você informou na declaração" + (f", mais {_brl(x13)} do 13º" if x13 else "") + ". Conta para a sua aposentadoria.")
    elif mensal and mensal["inss"] > 0:
        add("renda", "INSS", n["inss"] + n["inss_13"], "calculado" if clt else "informado",
            f"{_brl(mensal['inss'])} por mês, 12 meses" + ((", mais o terço de férias" if n["terco"] else "") + " e o 13º." if clt else ".") + " Conta para a sua aposentadoria.")
    elif pagos.get("INSS"):
        add("renda", "INSS", pagos["INSS"], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    if not mensal and not anual:
        falta.append({"id": "salario", "texto": "Informe o salário para somar o imposto de renda e o INSS."})
        if renda_mes:
            renda_ano, renda_tipo = renda_mes * 12, "informada"
    # bens
    for v in cad["veiculos"]:
        x = ipva(v, _ano_do_painel(v, v.get("pago"), hoje))
        add("bens", f"IPVA: {v['nome']}", x["valor"], x["selo"], x["como"], nota=x["nota"], isento=x["isento"], minimo=x["minimo"], maximo=x["maximo"],
            exato={"texto": "Para o valor exato, informe o do boleto.", "item": f"veiculos:{v.get('id')}", "consulta": busca_ipva(v["uf"])})
    for im in cad["imoveis"]:
        x = iptu(im, _ano_do_painel(im, im.get("pago"), hoje))
        add("bens", f"IPTU: {im['nome']}", x["valor"], x["selo"], x["como"], exato={"texto": "Para o valor exato, informe o do carnê.", "item": f"imoveis:{im.get('id')}"})
    for o in cad["outros"]:
        x = outro(o, _ano_do_painel(o, True, hoje))
        add("bens", o["nome"], x["valor"], x["selo"], x["como"], exato={"texto": "Para o valor exato, atualize o valor e o ano.", "item": f"outros:{o.get('id')}"})
    if pagos.get("IPVA") and not cad["veiculos"]:
        add("bens", "IPVA", pagos["IPVA"], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    if pagos.get("IPTU") and not cad["imoveis"]:
        add("bens", "IPTU", pagos["IPTU"], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    for nome in ("ITBI", "ITCMD", "IOF", "Licenciamento"):
        if pagos.get(nome) and not any(contas.sem_acento(nome).lower() in contas.sem_acento(o["nome"]).lower() for o in cad["outros"]):
            add("bens", nome, pagos[nome], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    if not any(x["grupo"] == "bens" for x in linhas):
        falta.append({"id": "bens", "texto": "Cadastre o carro, a moto e a casa para somar o IPVA e o IPTU."})
    # investimentos
    corte = _mais_meses(hoje.replace(day=1), -11).isoformat()[:7]
    ganhos = cent(sum(m["imposto"] for m in meses_ir if corte <= m["mes"] <= hoje.isoformat()[:7]))
    if ganhos > 0:
        add("investimentos", "Venda de ações, FIIs e ETFs", ganhos, "calculado", "Pelas vendas registradas nos últimos 12 meses.")
    if rf_mes > 0:
        add("investimentos", "Renda fixa", rf_mes * 12 * 0.15, "estimado", "Pelo menos 15% do que rende em um ano. Já vem descontado quando você resgata; antes de 2 anos a alíquota é maior.",
            exato={"texto": "O valor exato vem no informe de rendimentos do banco."})
    if pagos.get("DARF e imposto de renda") and not mensal and not anual and not ganhos:
        add("renda", "DARF e imposto de renda", pagos["DARF e imposto de renda"], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    if pagos.get("DAS") and not empresa:
        add("renda", "DAS", pagos["DAS"], "pago", "O que você lançou nos gastos nos últimos 12 meses.")
    # consumo
    emb = embutidos(itens, hoje)
    if emb["total_ano"] > 0:
        add("consumo", "Imposto dentro dos preços (ICMS, PIS, Cofins, IPI e ISS)", emb["total_ano"], "estimado",
            f"Pelos {_brl(emb['gasto_ano'])} de compras por ano, no ritmo " + ("do último ano." if emb["meses"] >= 11.5 else "do que você já lançou."),
            exato={"texto": "Não existe valor exato: quem paga ao governo é a loja, e a própria nota fiscal traz só um valor aproximado."})
    else:
        falta.append({"id": "gastos", "texto": "Lance os gastos do mês para estimar o imposto embutido nas compras."})
    certas = [x for x in linhas if x["selo"] in EXATOS]
    prev = [x for x in linhas if x["selo"] not in EXATOS]
    for x in certas:
        x.pop("exato", None)
    total = cent(sum(x["valor"] for x in certas))
    grupos = [{"id": g, "nome": t, "total": cent(sum(x["valor"] for x in certas if x["grupo"] == g))} for g, t in GRUPOS.items()
              if any(x["grupo"] == g for x in certas)]
    por_100 = None  # só com tudo confirmado: com algo faltando, a conta sairia baixa demais
    if renda_ano > 0 and not casa and not any(f["id"] != "gastos" for f in falta) and not any(x["grupo"] in ("renda", "bens") for x in prev):
        por_100 = cent(total / renda_ano * 100)
    return {"ano": exercicio(hoje), "total_ano": total, "total_mes": cent(total / 12), "previsto_ano": cent(sum(x["valor"] for x in prev)),
            "linhas": linhas, "grupos": grupos, "falta": falta, "renda_ano": cent(renda_ano), "renda_tipo": renda_tipo,
            "por_100": por_100 if por_100 is None or por_100 <= 100 else None, "embutidos": emb, "casa": bool(casa), "empresa": _da_empresa(empresa)}


def _da_empresa(e):
    """O imposto da empresa fica à parte: sai do caixa dela, não da renda da pessoa."""
    if not e:
        return None
    if e.get("regime") == "mei" and e.get("das_mensal"):
        return {"nome": "DAS do MEI", "valor": cent(e["das_mensal"] * 12), "como": f"{_brl(e['das_mensal'])} por mês."}
    if e.get("regime") == "simples" and e.get("aliquota_efetiva") and e.get("rbt12"):
        return {"nome": "DAS do Simples", "valor": cent(e["rbt12"] * e["aliquota_efetiva"] / 100),
                "como": f"{_aliq(e['aliquota_efetiva'])} sobre {_brl(e['rbt12'])} de vendas em 12 meses."}
    return {"nome": "Impostos da empresa", "valor": None, "como": "Veja na área da empresa."}


# ---------------------------------------------------------------- vencimentos

def _datas(venc, n, hoje):
    """Datas das parcelas que ainda faltam. Se a data informada já passou inteira, usa o mesmo dia no ano seguinte."""
    d = date.fromisoformat(venc)
    base, anos = d, 0
    while _mais_meses(base, n - 1) < hoje and anos < 200:
        anos += 1
        base = _mais_meses(d, 12 * anos)
    return [(k + 1, _mais_meses(base, k)) for k in range(n) if _mais_meses(base, k) >= hoje], anos > 0


def calendario(cad, hoje, mensal=None, darfs=(), empresa=None, contas_itens=(), dias=365):
    """Próximos vencimentos. `na_lista` diz se já está nas contas do mês (mesmo nome e mesma data)."""
    ja = {(c.get("nome"), c.get("vencimento")): c.get("valor") for c in contas_itens}
    ev, sem_data = [], []
    def por(nome, valor, dt, aprox=False, conta=True, nota="", previsto=False):
        if dt <= hoje + timedelta(days=dias) and valor > 0:
            k = (nome[:80], dt.isoformat())
            if ja.get(k) and abs(ja[k] - cent(valor)) >= 0.01:
                nota = (f"Nas contas do mês está {_brl(ja[k])}: corrija lá. " + nota).strip()
            ev.append({"nome": k[0], "valor": cent(valor), "data": k[1], "aproximada": aprox, "conta": conta, "na_lista": k in ja, "nota": nota, "previsto": previsto})
    grupos = ([(f"IPVA: {v['nome']}", v, lambda a, v=v: ipva(v, a)) for v in cad["veiculos"]]
              + [(f"IPTU: {i['nome']}", i, lambda a, i=i: iptu(i, a)) for i in cad["imoveis"]]
              + [(o["nome"], o, lambda a, o=o: outro(o, a)) for o in cad["outros"]])
    for nome, x, conta_em in grupos:
        if not x.get("vencimento"):
            if conta_em(exercicio(hoje))["valor"] > 0:
                sem_data.append(nome)
            continue
        ds, aprox = _datas(x["vencimento"], x["parcelas"], hoje)
        for k, d in ds:
            r, n = conta_em(d.year), x["parcelas"]
            cada = math.floor(r["valor"] * 100 / n + 1e-6) / 100  # os centavos que sobram ficam na última: a soma das parcelas é sempre o imposto
            por(nome + (f" ({k}/{n})" if n > 1 else ""), cada if k < n else r["valor"] - cada * (n - 1), d, aprox,
                nota="Data do ano passado: confira a deste ano." if aprox else "", previsto=r["selo"] not in EXATOS)
    for m in darfs:
        por(f"DARF das vendas de {m['mes'][5:]}/{m['mes'][:4]} (código {m['codigo']})", m["darf"], date.fromisoformat(m["vencimento"]))
    if mensal and mensal["tipo"] == "autonomo":
        prox = _mais_meses(hoje.replace(day=1), 1)
        if mensal["ir"] > 0:
            por("Carnê-leão deste mês (DARF 0190)", mensal["ir"], ir.ultimo_dia_util(prox.year, prox.month))
        if mensal["inss"] > 0:
            por("INSS deste mês (guia do Meu INSS)", mensal["inss"], prox.replace(day=15))
    if empresa and empresa.get("regime") in ("mei", "simples"):
        v = empresa.get("das_mensal") or empresa.get("das_estimado_mes") or 0
        d20 = hoje.replace(day=20)
        por("DAS da empresa", v, d20 if hoje <= d20 else _mais_meses(d20, 1), conta=False, nota="Fica na área da empresa.")
    ev.sort(key=lambda e: (e["data"], e["nome"]))
    return {"itens": ev, "sem_data": sem_data}


# ---------------------------------------------------------------- impostos de onde a pessoa mora

def _entre(mn, mx):
    return _aliq(mn) if mn == mx else f"{_aliq(mn)} a {_aliq(mx)}"


def onde_mora(loc):
    """O que o estado e a cidade da pessoa cobram, com a alíquota, a fonte e a data. Nada aqui entra na soma do ano.
    selo: lei (lida na lei ou em página oficial), fontes (várias publicações dão o mesmo número),
    confirme (sem conferência na lei), faixa (mais de um valor) ou "" (sem alíquota única)."""
    if not loc:
        return None
    uf, est, cid = loc["uf"], [], []
    def add(lista, id_, nome, valor, texto, selo, fonte=None, data=REGRAS_DE, calc=None, busca=None):
        lista.append({"id": id_, "nome": nome, "valor": valor, "texto": texto, "selo": selo, "fonte": fonte, "data": data, "calc": calc, "busca": busca})
    # estado
    a, mn, mx = IPVA_CARRO[uf]
    x = locais.achado("ipva", uf)
    if x and not x["bate"]:
        mn, mx = min(mn, *x["valores"]), max(mx, *x["valores"])
    pv, el = IPVA_POR_VALOR.get(("carro", uf)), IPVA_ELETRICO.get(uf)
    add(est, "ipva", "IPVA de carro", _entre(mn, mx),
        (f"{_aliq(pv[1])} até {_brl(pv[0])} e {_aliq(pv[2])} acima." if pv else "Por ano, sobre o valor de tabela (FIPE)." if mn == mx else
         f"O app usa {_aliq(a)} e mostra a faixa: muda com o veículo, ou as fontes divergem.")
        + (f" Elétrico: {'isento' if el[0] == 0 else _aliq(el[0])}{' até ' + _brl(el[1]) if el[1] else ''}." if el else ""),
        "fontes" if mn == mx or (pv and (not x or x["bate"])) else "faixa", x["fonte"] if x else None, x["data"] if x else REGRAS_DE, "veiculos")
    a, mn, mx = IPVA_MOTO[uf]
    cc = MOTO_ISENTA_CC.get(uf)
    add(est, "ipva_moto", "IPVA de moto", _entre(mn, mx), (f"Moto de até {cc} cilindradas não paga." if cc else "Por ano, sobre o valor de tabela (FIPE)."), "fontes" if mn == mx else "faixa")
    (h1, h2), (d1, d2) = ITCMD[uf]
    prog = "Quem recebe mais paga mais. " if h1 != h2 or d1 != d2 else ""
    add(est, "itcmd", "Herança e doação (ITCMD)", _entre(h1, h2) if (h1, h2) == (d1, d2) else f"herança {_entre(h1, h2)}, doação {_entre(d1, d2)}",
        prog + (f"Doação de até {_brl(SP_DOACAO_ISENTA)} por ano é isenta." if uf == "SP" else "Imóvel paga no estado em que ele fica."),
        "fontes" if not prog else "faixa", calc="itcmd")
    a, mn, mx = locais.ICMS[uf]
    x = locais.achado("icms", uf)
    if x and not x["bate"]:
        mn, mx = min(mn, *x["valores"]), max(mx, *x["valores"])
    add(est, "icms", "ICMS nas compras", _entre(mn, mx), "Alíquota geral, já dentro do preço. Comida básica, remédio, luz e combustível têm outras."
        + (" Já soma os 2% do fundo de combate à pobreza." if uf == "RJ" else ""), "faixa" if mn != mx else "fontes", locais.FONTE_ICMS, x["data"] if x else locais.CONFERIDO)
    add(est, "importacao", "ICMS em site do exterior", "20%" if uf in ICMS_20 else "17%", "Cobrado em toda encomenda, até na de menos de US$ 50.", "fontes", calc="importacao")
    # cidade
    r = locais.regra_itbi(loc["ibge"])
    if r:
        faixa = r["minimo"] is not None
        add(cid, "itbi", "Compra de imóvel (ITBI)", _entre(r["minimo"], r["maximo"]) if faixa else _aliq(r["a"]),
            (f"Cai para {_aliq(r['cedo'][0])} {r['cedo'][1]}. " if r["cedo"] else "") + (f"A parte financiada pela casa própria paga {_aliq(r['sfh'][0])}. " if r["sfh"] else "") + r["obs"] or "Quem compra paga uma vez, antes de registrar o imóvel.",
            "faixa" if faixa else "lei" if r["lei"] else "confirme", r["fonte"], r["data"], "itbi", None if r["lei"] else locais.busca_itbi(loc))
    else:
        add(cid, "itbi", "Compra de imóvel (ITBI)", f"{_aliq(ITBI_MINIMO)} a {_aliq(ITBI_PADRAO)}", f"Ainda não tenho a alíquota de {loc['cidade']}. Quase todas as cidades cobram de 2% a 3%: procure a da sua e informe na conta.",
            "faixa", data=None, calc="itbi", busca=locais.busca_itbi(loc))
    add(cid, "iptu", "IPTU", "no carnê", "Cada prefeitura calcula pelo valor que ela dá ao imóvel. Cadastre o carnê para ele entrar na soma.", "", calc="imoveis", data=None)
    add(cid, "iss", "ISS nos serviços", "2% a 5%", "Já vem no preço de salão, academia, oficina e outros serviços. A lei nacional não deixa passar de 5%.", "faixa",
        "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp116.htm")
    return {**loc, "estado_nome": UFS[uf], "estado": est, "cidade_itens": cid}


def cidade_em_numeros(loc, arr):
    """Quanto a prefeitura arrecada de IPTU e de iluminação pública por casa. Referência: a média inclui loja, indústria e terreno."""
    m = locais.municipio(loc["ibge"])
    if not arr or not m or not arr.get("iptu"):
        return None
    casas = m["casas"] or None
    por = lambda v: cent(v / casas) if casas and v else None
    return {"ano": arr["ano"], "cidade": m["cidade"], "iptu": arr["iptu"], "iptu_por_casa": por(arr["iptu"]), "iluminacao_por_casa": por(arr.get("iluminacao")),
            "itbi": arr.get("itbi"), "iss": arr.get("iss"), "por_habitante": cent(sum(arr.get(k) or 0 for k in ("iptu", "itbi", "iss", "iluminacao")) / arr["populacao"]),
            "fonte": "https://siconfi.tesouro.gov.br/"}


# ---------------------------------------------------------------- o que muda em 2027

_CARTILHA = "https://www.gov.br/fazenda/pt-br/assuntos/noticias/2026/dezembro/arquivo/cartilha-cbs-perguntas-e-respostas/"
MUDANCAS_2027 = [
    {"titulo": "PIS e Cofins acabam e entra a CBS", "texto": "Desde 1º de janeiro. A CBS é de 10,4%, mais 0,1% do IBS, e aparece separada na nota. Ela substitui o "
     "PIS e a Cofins, que já vinham no preço; não é um imposto a mais. O IPI vai a zero para quase tudo. ICMS e ISS só começam a cair em 2029.", "fonte": _CARTILHA},
    {"titulo": "Comida básica sem CBS, saúde e educação com desconto", "texto": "Arroz, feijão, leite, carnes, ovos, frutas e pão francês têm alíquota zero. Saúde, educação e a "
     "maioria dos remédios pagam 60% menos (4,16%).", "fonte": _CARTILHA},
    {"titulo": "Dinheiro de volta para baixa renda", "texto": "Famílias no CadÚnico com até meio salário mínimo por pessoa recebem de volta toda a CBS da luz, água, esgoto, gás e "
     "telefone e 20% da CBS das outras compras. É automático: basta pedir CPF na nota. Quem cobra taxa ou manda link de cadastro está aplicando golpe.", "fonte": _CARTILHA},
    {"titulo": "Imposto Seletivo em 2 de fevereiro", "texto": "Incide em cigarro, bebida alcoólica, refrigerante, carro, loteria e apostas, no lugar do IPI.", "fonte": _CARTILHA},
    {"titulo": "MEI e quem trabalha por conta", "texto": "O limite do MEI sobe de R$ 81 mil para R$ 110 mil por ano. Quem trabalha sem CNPJ em atividade de MEI e fatura menos de "
     "R$ 55 mil por ano não paga CBS e não precisa abrir empresa.", "fonte": _CARTILHA},
    {"titulo": "Carro com 20 anos ou mais não paga IPVA", "texto": "Vale em todos os estados para carros, caminhonetes e mistos. Motos não estão na lista.",
     "fonte": "https://www.planalto.gov.br/ccivil_03/Constituicao/Emendas/Emc/emc137.htm"},
    {"titulo": "Compras em sites do exterior", "texto": "A CBS passa a valer também para compras de até US$ 50. O imposto de importação continua zero até esse valor nos sites do Remessa Conforme.",
     "fonte": "https://radardareformatributaria.com/impostos-compras-internacionais-2027-ibs-cbs/"},
    {"titulo": "Herança e doação", "texto": "A lei nacional manda cobrar mais de quem recebe mais, até 8%. Estados com alíquota única (como São Paulo, Minas Gerais e Paraná) precisam mudar "
     "a própria lei para aplicar.", "fonte": "https://www.seudinheiro.com/2026/financas-pessoais/mudanca-no-itcmd-em-2027-vai-deixar-o-imposto-sobre-heranca-mais-caro-veja-por-estado-mlim/"},
]
FONTE_EMBUTIDO = {"nome": "Siqueira, Nogueira e Luna (2021), com dados do IBGE de 2015", "url": "https://arxiv.org/abs/2107.09396"}
