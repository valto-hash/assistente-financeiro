"""Prova rigorosa das sugestões de investimento, com dados reais. REGISTRADA ANTES DE RODAR (29/11/2026).

Pergunta: as carteiras recomendadas de cada perfil e os sinais de compra e venda são bons de verdade, ou o resultado
foi sorte do período e de ter testado muitas carteiras antes de escolher?

O QUE É TESTADO
- A carteira recomendada de cada perfil (server.PERFIS e server.NUCLEOS, só ETFs e títulos), com as regras de operação
  e os custos do simulador mês a mês, de 2013 até hoje.
- Os sinais de compra e venda das regras (acertos.sinais_serie) em todos os ativos da lista do app, 20 anos.

CRITÉRIOS (todos precisam passar para a carteira do perfil ser "aprovada"; valores em prova.CRITERIOS):
1. Fora da amostra: de 2020 até hoje (as carteiras foram escolhidas só com 2013-2019), rendeu mais que o CDI.
2. Janelas de 5 anos, uma começando a cada mês: venceu o CDI em pelo menos 75% delas; e venceu a melhor alternativa que
   o app oferece e cabe no perfil (planos consagrados) em pelo menos 50% delas.
3. Bootstrap em blocos de 12 meses (10.000 histórias alternativas, semente fixa): rendeu mais que o CDI em pelo menos 90%.
4. Sharpe deflacionado (Bailey e López de Prado, 2014) do ganho mensal sobre o CDI, contando 1.000 carteiras testadas na
   escolha e a variância dos Sharpes das carteiras da rodada 1 do perfil: pelo menos 95%.
5. Com custos três vezes maiores (0,3% por operação), ainda vence o CDI no período todo e fora da amostra.
Sinais (critério 6): a vantagem média dos sinais de compra (e, à parte, dos de venda) sobre a média de todos os meses só
conta como comprovada com p < 0,05 num teste de permutação (sinais deslocados no tempo, 2.000 vezes).

O QUE ACONTECE COM O RESULTADO
- Nada no modelo dos perfis muda por causa desta prova (mudar aqui seria ajustar até "ganhar no passado").
- A tela de Confiabilidade mostra cada critério, passou ou não, com os números. Critério que falha aparece como falha.
- Se os sinais não tiverem vantagem comprovada, a tela diz isso ao lado de cada sinal.

Uso, na raiz do repositório: python3 ferramentas/prova_rigorosa.py   (precisa de internet)
Resultado: ferramentas/prova_rigorosa_resultado.txt e .json
"""
import json, os, sys, tempfile, time
os.environ["DATA_DIR"] = tempfile.mkdtemp(); os.environ["APP_TOKEN"] = ""
os.environ.pop("ANTHROPIC_API_KEY", None)
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
sys.path.insert(0, AQUI)
import itertools
import server, simulador, prova  # noqa: E402
from ativos import UNIVERSO, RF  # noqa: E402
import rodadas_perfis as R1  # noqa: E402  (as carteiras candidatas da rodada 1)


def grade_rodada1(p):
    mixes = {"atual": R1.mix_atual(p), **R1.MIX}
    out = []
    for rf, div, (mn, mx), camb in itertools.product(R1.RF_NIVEIS[p], R1.RF_DIV, mixes.items(), R1.CAMBIO):
        if mx[3] == 0 and camb == "ouro":
            continue
        out.append(R1.pesos_cand(rf, div, mx, camb))
    return out


def main():
    t0 = time.time()
    d = simulador.preparar()
    print(f"dados: {d['meses'][0]:%m/%Y} a {d['meses'][-1]:%m/%Y} ({time.time() - t0:.0f}s)", flush=True)
    res = {"registrada": "29/11/2026", "criterios": prova.CRITERIOS, "perfis": {}}
    linhas = []
    for p in server.PERFIS:
        pesos = simulador.fixo_de(server.PERFIS[p], server.NUCLEOS[p])
        est = server.estrategias_perfil(p)["estrategias"]
        alts = {e["nome"]: e["ativos"] for e in est if e["cabe"] and e["id"] not in ("app", "cdi", "modelo_fixo")}
        var_sr, n_grade = prova.var_sharpe(d, grade_rodada1(p))
        r = prova.avaliar_carteira(d, pesos, alts, var_sr)
        r["carteiras_na_grade"] = n_grade
        res["perfis"][p] = r
        linhas.append(f"\n===== {p.upper()} ({'APROVADA' if r['aprovada'] else 'NÃO APROVADA EM TODOS OS CRITÉRIOS'})")
        linhas.append(f"  {r['periodo']['desde']} a {r['periodo']['ate']}: {r['aa']:.2f}% ao ano; CDI {r['cdi_aa']:.2f}%; alternativas que cabem: {r['alternativas_aa']}")
        linhas.append(f"  fora da amostra (2020-): {r['fora_amostra']}")
        linhas.append(f"  janelas de 5 anos: CDI {r['janelas_5a']['cdi']}; melhor alternativa: {r['janelas_5a']['melhor_alternativa']}")
        for k, v in r["janelas_5a"]["alternativas"].items():
            linhas.append(f"    contra {k}: {v}")
        linhas.append(f"  bootstrap: {r['bootstrap']}")
        linhas.append(f"  Sharpe do ganho mensal sobre o CDI {r['sharpe_excesso_mensal']}; probabilístico {r['sharpe_probabilistico']}; "
                      f"deflacionado {r['sharpe_deflacionado']} ({r['tentativas']} tentativas; variância {var_sr:.5f} em {n_grade} carteiras da grade)")
        linhas.append(f"  custos 3x: {r['custo_3x']}")
        for c in r["criterios"]:
            linhas.append(f"  [{'PASSOU' if c['ok'] else 'FALHOU'}] {c['nome']}: {c['valor']}")
        print("\n".join(linhas[-(9 + len(r['janelas_5a']['alternativas']) + len(r['criterios'])):]), flush=True)
    cods = [a for a, v in UNIVERSO.items() if a not in RF and a != "DOLAR"]
    obs = prova.observacoes_sinais(cods)
    ts = prova.teste_sinais(obs, n=2000)
    res["sinais"] = ts
    linhas.append(f"\n===== SINAIS DE COMPRA E VENDA ({ts['ativos']} ativos, 12 meses depois, {ts['permutacoes']} permutações)")
    for t in ("COMPRAR", "VENDER"):
        x = ts[t]
        linhas.append(f"  {t}: {x['sinais']} sinais; vantagem sobre a média de todos os meses {x['vantagem_sobre_media_pp']} pontos; "
                      f"p = {x['p_valor']} -> {'COMPROVADA' if x['comprovado'] else 'NÃO COMPROVADA'}")
    print("\n".join(linhas[-3:]), flush=True)
    open(os.path.join(AQUI, "prova_rigorosa_resultado.txt"), "w").write("\n".join(linhas).strip() + f"\n\n({time.time() - t0:.0f}s)\n")
    json.dump(res, open(os.path.join(AQUI, "prova_rigorosa_resultado.json"), "w"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
