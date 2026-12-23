#!/bin/sh
# Roda todas as baterias de teste do servidor, sem rede (preços, Banco Central e IA simulados em testes/mocks.py).
# Uso, na raiz do repositório: sh testes/rodar_todos.sh
# Para o modo PostgreSQL de test_lancamento.py, suba um Postgres local (teste/teste, banco carteira_teste) e rode
# "python3 testes/test_lancamento.py banco".
# test_rigor.py: propriedades das recomendações em carteiras aleatórias e com IA que erra (python3 testes/test_rigor.py 200
# para mais carteiras). test_plano_tela.js: o plano de compra da tela em milhares de carteiras (precisa de Node e Playwright).
cd "$(dirname "$0")/.." || exit 1
falhou=0
for t in test_simulador test_estrategias test_corretora test_garantias test_diferenciais test_fundamentos test_trader test_mestre test_confiab test_lancamento test_novidades test_copiloto test_empresa test_irpf test_impostos test_locais test_conta test_rapidez test_rigor test_prova; do
  printf '%-22s ' "$t"
  saida=$(python3 "testes/$t.py" arquivo 2>&1)
  if echo "$saida" | grep -q "TUDO OK"; then echo "ok"; else echo "FALHOU"; echo "$saida" | grep -E "FALHA|Traceback|Error" | head -5; falhou=1; fi
done
if command -v node >/dev/null 2>&1 && node -e "require('playwright')" >/dev/null 2>&1; then
  printf '%-22s ' "test_plano_tela"
  saida=$(node testes/test_plano_tela.js 2>&1)
  if echo "$saida" | grep -q "TUDO OK"; then echo "ok"; else echo "FALHOU"; echo "$saida" | grep -E "FALHA" | head -5; falhou=1; fi
else
  echo "test_plano_tela        pulado (precisa de Node e Playwright)"
fi
exit $falhou
