"""Refaz municipios.json: os 5.571 municípios do Brasil (código do IBGE, nome e quantas casas ocupadas tinham no Censo 2022).

É a lista em que a pessoa escolhe onde mora (aba Contas > Impostos). As casas servem para a média de IPTU por domicílio.
Fontes: IBGE, API de localidades e agregado 4712 do SIDRA. Rode quando surgir município novo (é raro):
    python3 ferramentas/atualizar_municipios.py
"""
import json
import os
import sys

import requests

MUNICIPIOS = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado"
CASAS = "https://servicodados.ibge.gov.br/api/v3/agregados/4712/periodos/2022/variaveis/381?localidades=N6[all]"
SAIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "municipios.json")


def montar(municipios, casas):
    """{"SP": [[3550308, "São Paulo", 4307665], ...]} em ordem alfabética; casas = 0 quando o Censo não tem o município."""
    n = {int(s["localidade"]["id"]): s["serie"].get("2022", "0") for s in casas[0]["resultados"][0]["series"]}
    out = {}
    for m in municipios:
        i = int(m["municipio-id"])
        v = str(n.get(i, "0"))
        out.setdefault(m["UF-sigla"], []).append([i, m["municipio-nome"], int(v) if v.isdigit() else 0])
    return {uf: sorted(out[uf], key=lambda x: x[1]) for uf in sorted(out)}


if __name__ == "__main__":
    def baixar(url):
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        return r.json()
    d = montar(baixar(MUNICIPIOS), baixar(CASAS))
    total = sum(len(v) for v in d.values())
    if len(d) != 27 or total < 5560:
        sys.exit(f"resposta incompleta do IBGE: {len(d)} estados e {total} municípios; municipios.json não foi mudado")
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write("{" + ",\n".join(json.dumps(uf) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":")) for uf, v in d.items()) + "}\n")
    print(f"{total} municípios em {len(d)} estados; sem número de casas: {[m[1] for v in d.values() for m in v if not m[2]]}")
