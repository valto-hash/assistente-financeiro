"""Impostos conforme o estado e o município em que a pessoa mora: lista de municípios, ITBI de cada cidade, ICMS de cada estado,
quanto a prefeitura arrecada e a conferência semanal das alíquotas em guias públicos (de graça, sem IA).

De onde vem cada coisa:
- Municípios e número de casas: IBGE (`municipios.json`, refeito por `ferramentas/atualizar_municipios.py`).
- ITBI: não existe tabela nacional; cada prefeitura tem a sua lei. `ITBI` guarda as 27 capitais e outras cidades grandes, cada uma com
  a fonte. `lei=True` só quando a alíquota foi lida na página da prefeitura ou no texto da lei; nas outras, a fonte é um guia ou a
  imprensa e a tela pede para conferir. Cidade fora da tabela: faixa de 2% a 3%, dita como estimativa, nunca um valor inventado.
- ICMS geral: dez tabelas comparadas; onde elas divergem fica a faixa.
- IPTU, ITBI, ISS e iluminação pública arrecadados: Tesouro Nacional (Siconfi, Declaração de Contas Anuais). A média por casa inclui
  loja, indústria e terreno: serve de referência, nunca entra na soma da pessoa.
- `GUIAS`: três páginas públicas de formato fixo (ITBI das cidades, IPVA e ICMS dos estados), lidas com código comum uma vez por semana
  para todo mundo. Não custa nada por consulta e nada da pessoa sai do app. Guia não é fonte oficial: se bate com a tabela, só renova a
  data; se diverge, vira faixa e a tela pede conferência. Nunca troca o valor em silêncio nem ganha o selo de lei.
- Cidade que nem a tabela nem o guia têm: a tela dá um atalho de busca (`busca_itbi`) nas páginas do governo do estado; quem abre é a pessoa.
"""
import json
import os
import re
import threading
import time
from datetime import date
from html.parser import HTMLParser
from urllib.parse import quote_plus

import requests

import armazem
import contas

CONFERIDO = "2026-12-23"  # quando as tabelas ITBI e ICMS deste arquivo foram conferidas (cidade com outra data leva a dela)
_AQUI = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_AQUI, "municipios.json"), encoding="utf-8") as _f:
    MUNICIPIOS = json.load(_f)  # {"SP": [[código do IBGE, nome, casas no Censo 2022], ...]}
_POR_COD = {m[0]: (uf, m[1], m[2]) for uf, ms in MUNICIPIOS.items() for m in ms}

ISS_MIN, ISS_MAX = 2.0, 5.0  # LC 116/2003 (art. 8º e 8º-A)


def _g(slug):
    return f"https://estimei.com.br/itbi/{slug}/"


def _c(a, fonte, lei=False, cedo=None, sfh=None, obs="", data=CONFERIDO):
    """a: alíquota geral, em %. cedo: (alíquota menor, condição). sfh: (alíquota da parte financiada, até quanto financiado, até que valor
    de imóvel), com None onde não há limite."""
    return {"a": a, "fonte": fonte, "lei": lei, "cedo": cedo, "sfh": sfh, "obs": obs, "data": data}


ITBI = {
    # ---- capitais
    ("AC", "Rio Branco"): _c(2, "https://www.legisweb.com.br/legislacao/?id=177944", True, sfh=(0.5, None, None)),
    ("AL", "Maceió"): _c(3, "https://www.contabeis.com.br/legislacao/65063/lei-6302-2014/", cedo=(2, "se der entrada no pedido em até 30 dias da escritura"),
                         obs="Há guias que citam só os 2%."),
    ("AP", "Macapá"): _c(2, "https://macapa.ap.gov.br/portal/wp-content/uploads/2023/03/LEI_COMPLEMENTAR_N_144_2021_PMM_com_alteracoes.pdf", True, sfh=(1, None, None)),
    ("AM", "Manaus"): _c(2, "https://www.legisweb.com.br/legislacao/?id=175818", cedo=(1.8, "se pagar antes da escritura")),
    ("BA", "Salvador"): _c(3, "https://servicosweb.sefaz.salvador.ba.gov.br/sistema/chat/FAQ/base_calculo_avaliacao_aliquotas.asp", True,
                           obs="Imóvel popular paga 1%. Em Salvador o imposto se chama ITIV."),
    ("CE", "Fortaleza"): _c(4, "https://www.sefin.fortaleza.ce.gov.br/Canal/16/Generico/1167/Ler", True, cedo=(2, "se pagar antes da escritura ou do contrato"),
                            sfh=(0.5, 390672.24, None)),
    ("DF", "Brasília"): _c(2, "https://www.sinj.df.gov.br/sinj/Norma/651811d6a0e34abebfc0dfab75c990dd/Decreto_46695_27_12_2024.html", True,
                           obs="A primeira venda de imóvel novo paga 1%: nesse caso, informe a alíquota."),
    ("ES", "Vitória"): _c(2, "https://www.vitoria.es.gov.br/cidadao/itbi", True, obs="Compra por cooperativa habitacional paga 1%."),
    ("GO", "Goiânia"): _c(2, "https://itbi.goiania.go.gov.br/sistemas/sisti/html/sisti00099h1.htm", True),
    ("MA", "São Luís"): _c(2, "https://www.legisweb.com.br/legislacao/?id=357666", True, sfh=(0.5, 50000, None)),
    ("MT", "Cuiabá"): _c(2, "https://portalfazenda.cuiaba.mt.gov.br/portalfazenda/Assets/Documentos/LeisIptu/1%20-%20Lei%20Complementar%20n%C2%B0%2043%20de%2023%20de%20dezembro%20de%201997.pdf",
                         True, sfh=(0.5, None, None)),
    ("MS", "Campo Grande"): _c(2, "https://www.campogrande.ms.gov.br/sefaz/itbi/", True, sfh=(0.5, None, None)),
    ("MG", "Belo Horizonte"): _c(3, "https://prefeitura.pbh.gov.br/fazenda/tributos/itbi", True, obs="A primeira casa de menor valor pode ter 50% de desconto: veja na prefeitura."),
    ("PA", "Belém"): _c(3, "https://diariodopara.com.br/seu-bolso/belem-oferece-desconto-de-50-no-itbi-antes-de-aumento-do-imposto/",
                        cedo=(1.5, "se pagar em até 60 dias da compra"), obs="A alíquota subiu de 2% para 3% em agosto de 2026."),
    ("PB", "João Pessoa"): _c(3, "https://paraibabusiness.com.br/itbi-2026-tem-30-de-desconto-em-joao-pessoa/", obs="Em 2026 houve desconto de 30% por tempo limitado."),
    ("PR", "Curitiba"): _c(2.7, "https://www.curitiba.pr.gov.br/servicos/itbi-base-de-calculo-e-aliquotas/administracao-regional-pinheirinho/512",
                           obs="Imóvel residencial financiado de até R$ 220 mil paga menos ou nada."),
    ("PE", "Recife"): _c(3, "https://recifeemdia.recife.pe.gov.br/faq", True, cedo=(1.8, "se pedir em até 180 dias do contrato (ou do habite-se, no imóvel novo)"),
                         sfh=(1, 1036600.33, None), obs="Em dezembro de 2026 a Câmara aprovou baixar para 2,5% e 1,5%: confira se já vale."),
    ("PI", "Teresina"): _c(2, "https://novoitbie.teresina.pi.gov.br/itbi/paginas/portal/faq.html"),
    ("RJ", "Rio de Janeiro"): _c(3, "https://carioca.rio/servicos/itbi-simulacao-de-valor-e-pedido-de-guia/"),
    ("RN", "Natal"): _c(3, "https://www.contabeis.com.br/legislacao/1246163/decreto-11089-2016/", True, obs="Em Natal o imposto se chama ITIV, e às vezes há desconto por tempo limitado."),
    ("RS", "Porto Alegre"): _c(3, "https://prefeitura.poa.br/carta-de-servicos/itbi-imposto-sobre-transmissao-de-bens-imoveis", True, sfh=(0.5, 410794.80, None)),
    ("RO", "Porto Velho"): _c(2, "https://sapl.portovelho.ro.leg.br/media/sapl/public/normajuridica/2021/14805/lei_comp._no_878_de_17.12.2021.pdf", True),
    ("RR", "Boa Vista"): _c(1.5, _g("boa-vista"), obs="Há fonte que cita 2,5%."),
    ("SC", "Florianópolis"): _c(2, "https://www.pmf.sc.gov.br/servicos/index.php?pagina=servpagina&id=5246", sfh=(0.5, 259540.29, None)),
    ("SP", "São Paulo"): _c(3, "https://prefeitura.sp.gov.br/web/fazenda/w/servicos/itbi/2513", True, sfh=(0.5, 120968, 725808)),
    ("SE", "Aracaju"): _c(2, _g("aracaju"), obs="Há fonte que cita 3%."),
    ("TO", "Palmas"): _c(2, "https://legislativo.palmas.to.gov.br/media/leis/lei-complementar-285-2013-10-31-15-9-2022-14-56-38.pdf", obs="Imóvel rural paga 3%."),
    # ---- outras cidades grandes (guia que cita a lei de cada uma)
    ("PA", "Ananindeua"): _c(3, _g("ananindeua"), cedo=(2, "se pagar até a escritura"), sfh=(1, None, None)),
    ("GO", "Aparecida de Goiânia"): _c(2.5, _g("aparecida-de-goiania")),
    ("SP", "Campinas"): _c(2.7, _g("campinas")),
    ("RJ", "Campos dos Goytacazes"): _c(2, _g("campos-dos-goytacazes")),
    ("RS", "Caxias do Sul"): _c(2, _g("caxias-do-sul"), obs="A parte financiada pela casa própria paga 0,5% até um limite."),
    ("MG", "Contagem"): _c(3, _g("contagem")),
    ("RJ", "Duque de Caxias"): _c(2, _g("duque-de-caxias"), obs="Com financiamento de banco público, a parte financiada paga 0,5%."),
    ("BA", "Feira de Santana"): _c(3, _g("feira-de-santana"), obs="Pela casa própria (SFH) paga 1,5%, e imóvel popular, 1%."),
    ("SP", "Guarulhos"): _c(3, _g("guarulhos")),
    ("PE", "Jaboatão dos Guararapes"): _c(2, _g("jaboatao-dos-guararapes"), obs="A parte financiada pela casa própria paga 1% até um limite."),
    ("SC", "Joinville"): _c(2, _g("joinville"), obs="Imóvel financiado de menor valor paga 0,5% na parte financiada."),
    ("MG", "Juiz de Fora"): _c(2, _g("juiz-de-fora"), obs="Há desconto para compra financiada: veja na prefeitura."),
    ("PR", "Londrina"): _c(2, _g("londrina"), obs="A parte financiada pela casa própria paga de 0,5% a 2%, conforme o valor."),
    ("RJ", "Niterói"): _c(2, _g("niteroi"), sfh=(0.5, None, 306672.67)),
    ("RJ", "Nova Friburgo"): _c(3.5, "https://estimei.com.br/itbi/"),
    ("RJ", "Nova Iguaçu"): _c(2, _g("nova-iguacu")),
    ("SP", "Osasco"): _c(2.6, _g("osasco"), obs="A parte financiada pela casa própria paga 1% até um limite."),
    ("SP", "Ribeirão Preto"): _c(2, _g("ribeirao-preto")),
    ("SP", "Santo André"): _c(2, _g("santo-andre"), obs="A parte financiada pela casa própria paga 0,5% até um limite."),
    ("SP", "São Bernardo do Campo"): _c(2.5, _g("sao-bernardo-do-campo"), obs="A parte financiada pela casa própria paga de 0,5% a 2,5%, conforme o valor."),
    ("RJ", "São Gonçalo"): _c(2, _g("sao-goncalo")),
    ("SP", "São José do Rio Preto"): _c(2, _g("sao-jose-do-rio-preto")),
    ("SP", "São José dos Campos"): _c(2, _g("sao-jose-dos-campos"), sfh=(0.5, None, None)),
    ("ES", "Serra"): _c(2, _g("serra")),
    ("SP", "Sorocaba"): _c(2.5, _g("sorocaba"), obs="Quem não tem outro imóvel na cidade paga menos (0,5% a 2%) até cerca de R$ 425 mil."),
    ("MG", "Uberlândia"): _c(2, _g("uberlandia"), obs="Para menor renda, a parte financiada paga 0,5%."),
    ("ES", "Vila Velha"): _c(2, _g("vila-velha")),
}

# Mais cidades grandes, pesquisadas uma a uma. lei=True: o número foi lido na lei ou na página da prefeitura; nas outras a página oficial
# não abriu para conferir e o número veio de notícia ou do resumo dela no buscador.
_D = "2026-12-24"
ITBI.update({
    ("GO", "Anápolis"): _c(1.5, "https://www.jornalopcao.com.br/cidade/proprietarios-tem-ate-24-de-junho-para-pagar-itbi-com-aliquota-reduzida-em-anapolis-838371/", data=_D),
    ("SP", "Barueri"): _c(5, "https://www.barueri.sp.gov.br/sites/sfn/materias/itbi_imposto_transmissao.aspx", True, sfh=(1, None, None), data=_D),
    ("MG", "Betim"): _c(2, "https://sistemas.betim.mg.gov.br/portalservicos/arquivos/perguntas_itbi.pdf", True, sfh=(0.5, None, None), data=_D),
    ("PB", "Campina Grande"): _c(2, "https://campinagrande.pb.gov.br/wp-content/uploads/2021/12/Co%CC%81digo-Tribruuta%CC%81rio-CG_LC-no-116-atualizada-LC-119-121-124-126-135-Versa%CC%83o-Compilada.pdf",
                                 True, sfh=(0.5, None, None), data=_D),
    ("RS", "Canoas"): _c(3, "https://www.canoas.rs.gov.br/wp-content/uploads/2018/04/LEI_N_5503_10.pdf", True, sfh=(0.5, None, None), data=_D),
    ("PE", "Caruaru"): _c(2, "https://caruaru.pe.gov.br/cartadeservico/itbi-imposto-de-transmissao-de-bens-e-imoveis/", data=_D),
    ("PR", "Cascavel"): _c(2, "https://prefa.cascavel.pr.gov.br/cidadao/noticia/mutuarios-da-cohavel-serao-isentos-do-itbi-ao-transferir-imovel", data=_D),
    ("PR", "Foz do Iguaçu"): _c(2, "https://sapl.fozdoiguacu.pr.leg.br/ta/1463/text", data=_D),
    ("SP", "Franca"): _c(2, "https://www3.franca.sp.gov.br/phocadownload/3%20-%20Apndice%20-%20Legislao%20Tributria%20de%20Franca.pdf", True, sfh=(0.5, None, None), data=_D),
    ("SP", "Jundiaí"): _c(2.5, "https://jundiai.sp.gov.br/financas/itbi/perguntas-frequentes/", True, sfh=(1.5, 120000, None),
                          obs="O desconto da parte financiada vale para 60 parcelas ou mais.", data=_D),
    ("SP", "Limeira"): _c(3, "https://www.limeira.sp.leg.br/noticias/view/2025-08-21_itbi-comissao-de-orcamento-debate-alteracoes-na-aliquota-em-reuniao-publica-na-camara", data=_D),
    ("SP", "Mogi das Cruzes"): _c(2, "https://www.mogidascruzes.sp.gov.br/pagina/secretaria-de-financas/perguntas-frequentes-itbi", sfh=(0.5, None, None), data=_D),
    ("MG", "Montes Claros"): _c(2.5, "https://financas.montesclaros.mg.gov.br/pagina/perguntas-frequentes-itbi-online", True,
                                obs="Em zona de interesse social (ZEIS) paga 1%, ou 0,5% se for financiado, a pedido.", data=_D),
    ("PE", "Olinda"): _c(2, "https://olinda.pe.gov.br/noticias/refis-2026-prazo-para-negociar-dividas-com-a-prefeitura-de-olinda-termina-este-mes", True, data=_D),
    ("RS", "Pelotas"): _c(3, "https://www.pelotas.com.br/noticia/aliquota-do-itbi-se-mantem-em-2-ate-o-fim-de-marco", True, data=_D),
    ("PE", "Petrolina"): _c(3, "https://petrolina.pe.gov.br/wp-content/uploads/2019/01/CTM-Petrolina-LCM-n%C2%BA-017-2013-atualizado-2018.pdf", True,
                            obs="Na compra financiada pela casa própria (SFH), paga 1% da parte financiada e 2% do resto.", data=_D),
    ("RJ", "Petrópolis"): _c(2, "https://www.petropolis.rj.gov.br/pmp/index.php/noticias/item/23591-pagamento-de-itbi-pode-ser-realizado-com-cartao-de-credito",
                             sfh=(0.5, None, None), data=_D),
    ("SP", "Piracicaba"): _c(3, "https://piracicaba.sp.gov.br/wp-content/uploads/2026/10/Relatorio-1o-Quadrimestre-2026-assinado.pdf", True, data=_D),
    ("MG", "Ribeirão das Neves"): _c(2, "https://www.ribeiraodasneves.mg.gov.br/src/pages/itbi.html", True, data=_D),
    ("RS", "Santa Maria"): _c(2.15, "https://www.santamaria.rs.gov.br/fazenda/160-duvidas-frequentes", sfh=(1, None, None), data=_D),
    ("SP", "Santos"): _c(2, "https://www.santos.sp.gov.br/static/files_www/files/portal_files/SEFIN/ctm_2025.pdf", True, sfh=(1, None, None), data=_D),
    ("SC", "São José"): _c(2, "https://saojose.sc.gov.br/itbi-reducao-itbi-lei-034-2009/", True, obs="Em alguns casos há redução para 0,5% a 1%, a pedido.", data=_D),
    ("MG", "Uberaba"): _c(2, "https://www.uberaba.mg.gov.br/portal/conteudo,36310", True, data=_D),
})

# ICMS geral de cada estado em 2026: (alíquota mais citada, menor, maior), já com o fundo de pobreza quando vale para tudo (RJ)
ICMS = {"AC": (19, 19, 19), "AL": (20.5, 19, 21.5), "AP": (18, 18, 18), "AM": (20, 20, 20), "BA": (20.5, 20.5, 20.5), "CE": (20, 20, 20),
        "DF": (20, 20, 20), "ES": (17, 17, 17), "GO": (19, 19, 19), "MA": (23, 22, 23), "MT": (17, 17, 17), "MS": (17, 17, 17),
        "MG": (18, 18, 18), "PA": (19, 19, 19), "PB": (20, 20, 20), "PR": (19.5, 19.5, 19.5), "PE": (20.5, 20.5, 20.5), "PI": (22.5, 21, 22.5),
        "RJ": (22, 20, 22), "RN": (20, 20, 20), "RS": (17, 17, 17), "RO": (19.5, 17.5, 19.5), "RR": (20, 20, 20), "SC": (17, 17, 17),
        "SP": (18, 18, 18), "SE": (19, 19, 20), "TO": (20, 20, 20)}
FONTE_ICMS = "https://www.mobills.com.br/tabelas/icms/"


# ---------------------------------------------------------------- municípios

def municipio(ibge):
    """{"ibge", "cidade", "uf", "casas"} ou None."""
    try:
        cod = int(ibge)
    except (TypeError, ValueError, OverflowError):
        return None
    m = _POR_COD.get(cod)
    return {"ibge": cod, "cidade": m[1], "uf": m[0], "casas": m[2]} if m else None


def limpar_local(ibge):
    m = municipio(ibge)
    if not m:
        raise ValueError("Escolha a cidade na lista.")
    return {k: m[k] for k in ("uf", "ibge", "cidade")}


def busca_itbi(m):
    """Atalho para a pessoa procurar a alíquota nas páginas do governo do estado e das prefeituras dele. Só abre se ela tocar."""
    return "https://www.google.com/search?q=" + quote_plus(f"alíquota do ITBI em {m['cidade']} site:{m['uf'].lower()}.gov.br")


# ---------------------------------------------------------------- conferência em guias públicos (vale para todo mundo, sem custo)

COL, DOC = "tabelas_impostos", "locais"
SEMANA, FALHA = 7 * 24 * 3600, 6 * 3600  # lê uma vez por semana; se falhar, tenta de novo em 6 horas
# página, menor e maior alíquota possíveis e quantos lugares ela precisa trazer para valer
GUIAS = {"itbi": {"nome": "ITBI das cidades", "url": "https://estimei.com.br/itbi/", "limites": (0.5, 5.0), "lugares": 40},
         "ipva": {"nome": "IPVA dos estados", "url": "https://gringo.com.vc/blog/calcular-ipva/", "limites": (1.0, 4.5), "lugares": 25},
         "icms": {"nome": "ICMS dos estados", "url": FONTE_ICMS, "limites": (15.0, 24.0), "lugares": 25}}
MAX_DIF = 0.25  # mais de um quarto diferente da tabela do app: a página mudou de formato ou foi lida errado, não a lei de todo mundo
# número velho no guia, já conferido na lei: enquanto ele repetir este valor, não conta. RN: 20% desde 20/03/2025 (Lei 11.999/2024)
GUIA_VELHO = {"icms:RN": 18.0}
_PCT = re.compile(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%")
_doc, _lido, _trava, _rodando = {}, False, threading.Lock(), threading.Lock()


class _Tabela(HTMLParser):
    """As linhas de todas as tabelas da página, cada uma como lista de textos."""
    def __init__(self):
        super().__init__()
        self.linhas, self.dentro = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.linhas.append([])
        elif tag in ("td", "th") and self.linhas:
            self.linhas[-1].append("")
        self.dentro = tag in ("td", "th") or (self.dentro and tag != "tr")

    def handle_endtag(self, tag):
        self.dentro = self.dentro and tag not in ("td", "th", "tr")

    def handle_data(self, d):
        if self.dentro and self.linhas and self.linhas[-1]:
            self.linhas[-1][-1] += d


def _linhas(html):
    p = _Tabela()
    p.feed(html)
    return [[re.sub(r"\s+", " ", c).strip() for c in ln] for ln in p.linhas]


def _pcts(texto):
    return [float(x.replace(",", ".")) for x in _PCT.findall(texto)]


def _chave(uf, nome):
    return uf, contas.sem_acento(nome).lower()


def ler_itbi(html):
    """Tabela "Cidade (UF) | alíquota". O que o próprio guia marca como estimativa não serve para conferir."""
    por_nome = {_chave(uf, m[1]): m[0] for uf, ms in MUNICIPIOS.items() for m in ms}
    out = {}
    for ln in _linhas(html):
        m = re.fullmatch(r"(.+?) \(([A-Z]{2})\)", ln[0]) if len(ln) > 1 else None
        cod = m and por_nome.get(_chave(m[2], m[1]))
        if cod and _pcts(ln[1]) and "estimativa" not in ln[1].lower():
            out[str(cod)] = _pcts(ln[1])
    return out


def ler_ipva(html):
    """Tabela "UF | Carros | Motos | ...": só a coluna dos carros."""
    ls = _linhas(html)
    col = next((ln.index("Carros") for ln in ls if "Carros" in ln), None)
    return {ln[0]: _pcts(ln[col]) for ln in ls if col and len(ln) > col and ln[0] in MUNICIPIOS and _pcts(ln[col])}


def ler_icms(html):
    """Tabela origem x destino: a alíquota de dentro do estado é a da diagonal."""
    ls = _linhas(html)
    ufs = next((x for x in ([c for c in ln if c in MUNICIPIOS] for ln in ls) if len(x) == 27), None)
    out = {}
    for ln in ls if ufs else []:
        i = next((i for i, c in enumerate(ln[:3]) if c in MUNICIPIOS), None)
        if i is not None and len(ln) == i + 28 and ln[i] not in out:
            v = _pcts(ln[i + 1 + ufs.index(ln[i])])
            if v:
                out[ln[i]] = v
    return out


def bate(tipo, lugar, valores):
    """O guia diz o mesmo que a tabela do app? None quando a tabela não tem esse lugar."""
    igual = lambda x, y: abs(x - y) < 0.001
    if tipo == "itbi":
        m = municipio(lugar)
        r = m and ITBI.get((m["uf"], m["cidade"]))
        return any(igual(max(valores), x) for x in (r["a"], *(r["cedo"] or ())[:1])) if r else None
    if tipo == "icms":
        _, mn, mx = ICMS[lugar]
    else:
        import impostos  # aqui dentro porque `impostos` também usa este módulo
        _, mn, mx = impostos.IPVA_CARRO[lugar]
    return any(mn - 0.001 <= v <= mx + 0.001 for v in valores)  # um valor por combustível é comum: basta o do carro comum aparecer


def conferir_guia(tipo, lidos):
    """Tira o que está fora dos limites e recusa a página inteira se ela não parece a tabela esperada."""
    menor, maior = GUIAS[tipo]["limites"]
    bons = {k: v for k, v in lidos.items() if all(menor <= x <= maior for x in v)}
    if len(bons) < GUIAS[tipo]["lugares"]:
        raise ValueError(f"só {len(bons)} lugares legíveis na página")
    com = [bate(tipo, k, v) for k, v in bons.items()]
    dif, n = com.count(False), len(com) - com.count(None)
    if not n or dif / n > MAX_DIF:
        raise ValueError(f"{dif} de {n} diferentes da tabela do app: página lida errado")
    return bons


def baixar(url):
    r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.content.decode("utf-8", "replace")


def atualizar(doc, hoje, agora):
    """Lê os três guias e devolve o documento novo. O que falhar continua com o que já se sabia e a data antiga."""
    guias = {}
    for tipo, g in GUIAS.items():
        antes = (doc.get("guias") or {}).get(tipo) or {}
        try:
            lidos = conferir_guia(tipo, LEITORES[tipo](baixar(g["url"])))
            guias[tipo] = {"itens": lidos, "data": hoje.isoformat(), "tentou": agora, "ok": True, "erro": None}
        except Exception as e:  # noqa: BLE001 - site fora do ar, formato novo ou número estranho
            guias[tipo] = {**antes, "tentou": agora, "ok": False, "erro": repr(e)[:150]}
    return {"guias": guias}


LEITORES = {"itbi": ler_itbi, "ipva": ler_ipva, "icms": ler_icms}


def carregar():
    global _doc, _lido
    with _trava:
        if not _lido:
            try:
                _doc = (armazem.ler(COL, DOC) or {}).get("dados") or {}
                _lido = True
            except Exception as e:  # noqa: BLE001
                print("impostos locais: banco indisponível:", repr(e)[:150], flush=True)


def renovar(hoje=None):
    """Lê os guias agora e guarda. Uma vez por semana para o app inteiro, não por pessoa nem por cidade."""
    global _doc
    if not _rodando.acquire(blocking=False):
        return False
    try:
        novo = atualizar(_doc, hoje or date.today(), time.time())
        with _trava:
            _doc = novo
        for tipo, g in novo["guias"].items():
            if not g["ok"]:
                print(f"impostos locais: {GUIAS[tipo]['nome']}: {g['erro']}", flush=True)
        armazem.gravar(COL, DOC, novo)
        return True
    except Exception as e:  # noqa: BLE001
        print("impostos locais: falha ao guardar:", repr(e)[:150], flush=True)
        return False
    finally:
        _rodando.release()


def em_dia():
    """Chamada a cada consulta de imposto: usa o que já se sabe e, se passou da hora, confere os guias em segundo plano."""
    carregar()
    gs, agora = _doc.get("guias") or {}, time.time()
    if any(agora - (gs.get(k) or {}).get("tentou", 0) > (SEMANA if (gs.get(k) or {}).get("ok") else FALHA) for k in GUIAS) and not _rodando.locked():
        threading.Thread(target=renovar, daemon=True).start()


def situacao():
    """Para a tela: de quando é a última conferência de cada guia."""
    gs = _doc.get("guias") or {}
    return [{"id": k, "nome": g["nome"], "fonte": g["url"], "conferida": (gs.get(k) or {}).get("data"), "ok": bool((gs.get(k) or {}).get("ok")),
             "lidos": len((gs.get(k) or {}).get("itens") or {})} for k, g in GUIAS.items()]


def achado(tipo, lugar):
    """O que o guia diz desse lugar: {"valores", "bate", "fonte", "data"}, ou None."""
    g = (_doc.get("guias") or {}).get(tipo) or {}
    v = (g.get("itens") or {}).get(str(lugar))
    if not v or GUIA_VELHO.get(f"{tipo}:{lugar}") == max(v):
        return None
    return {"valores": v, "bate": bate(tipo, lugar, v), "fonte": GUIAS[tipo]["url"], "data": g["data"]}


def regra_itbi(ibge):
    """A alíquota do ITBI da cidade com tudo o que se sabe dela, ou None quando ninguém achou."""
    m = municipio(ibge)
    if not m:
        return None
    r, x = ITBI.get((m["uf"], m["cidade"])), achado("itbi", m["ibge"])
    if not r and not x:
        return None
    if not r:  # cidade que só o guia tem
        a, b = min(x["valores"]), max(x["valores"])
        return {**_c(b, x["fonte"], data=x["data"]), "minimo": a if a < b else None, "maximo": b if a < b else None, "origem": "guia"}
    out = {**r, "minimo": None, "maximo": None, "origem": "tabela"}
    if x and x["bate"] and r["fonte"].startswith(x["fonte"]):  # a fonte já era o guia: a data é a da última leitura
        out["data"] = x["data"]
    elif x and not x["bate"]:
        v, todos = max(x["valores"]), [r["a"], max(x["valores"]), *(r["cedo"] or ())[:1]]
        out.update(lei=False, cedo=None, minimo=min(todos), maximo=max(todos), fonte=x["fonte"], data=x["data"],
                   obs=f"Um guia público cita {_pc(v)}, diferente dos {_pc(r['a'])} da tabela do app: confira na prefeitura. {r['obs']}".strip())
    return out


def _pc(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


# ---------------------------------------------------------------- quanto a prefeitura arrecada

URL_DCA = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca"
_CONTAS = {"iptu": "RO1.1.1.2.50.0.0", "itbi": "RO1.1.1.2.53.0.0", "iss": "RO1.1.1.4.51.1.0", "iluminacao": "RO1.2.4.0.00.0.0"}


def ler_dca(itens):
    """Linhas da Declaração de Contas Anuais -> {"populacao", "iptu", ...} em reais por ano, ou None se a cidade não declarou."""
    brutas = {x.get("cod_conta"): x.get("valor") for x in itens or [] if str(x.get("coluna", "")).startswith("Receitas Brutas")}
    pop = next((x.get("populacao") for x in itens or [] if x.get("populacao")), 0)
    out = {k: round(float(brutas[c]), 2) for k, c in _CONTAS.items() if isinstance(brutas.get(c), (int, float)) and brutas[c] > 0}
    return {"populacao": int(pop), **out} if pop and "iptu" in out else None


def arrecadacao(ibge, hoje=None):
    """IPTU, ITBI, ISS e iluminação pública do último ano declarado ao Tesouro. {} quando a cidade não tem dados (vale guardar)."""
    ano = (hoje or date.today()).year
    for a in (ano - 1, ano - 2):
        r = requests.get(URL_DCA, params={"an_exercicio": a, "id_ente": int(ibge), "no_anexo": "DCA-Anexo I-C"}, timeout=25)
        r.raise_for_status()
        x = ler_dca(r.json().get("items"))
        if x:
            return {"ano": a, **x}
    return {}
