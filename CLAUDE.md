# Assistente Financeiro: contexto para quem (pessoa ou IA) for mexer no código

App de finanças pessoais em português do Brasil: carteira de investimentos com recomendações, simulação, gastos,
contas do mês, rentabilidade, proventos, fundamentos e avisos. Servidor FastAPI (`server.py`) e uma página única
(`index.html`, sem build). Publicado no Render a partir da `main` (deploy automático a cada commit), com os dados no
PostgreSQL do Neon (`DATABASE_URL`). Os valores das variáveis de ambiente ficam só no Render, nunca no repositório.

## Antes de mudar qualquer coisa

- Rode `sh testes/rodar_todos.sh` antes e depois. Os testes não usam internet (`testes/mocks.py` simula tudo).
- Para ver a interface: `python3 testes/servidor_teste.py` e abra http://127.0.0.1:8765.
- Textos da interface e mensagens ao usuário: português do Brasil, linguagem simples, sem jargão sem explicação.
- Seja honesto nos textos: nada de prometer retorno; quando um teste com o passado mostra que algo não funciona,
  a tela diz isso.

## Mapa dos arquivos

| Arquivo | Papel |
|---|---|
| `server.py` | Rotas da API, análise por ativo, carteira recomendada (IA ou regras), auditoria, avisos |
| `regras.py` | Motor de regras (funciona sem IA): alocação, escolha de ativos, gestão de risco, textos com fatos |
| `referencias.py` | Planos consagrados testados com dados do Brasil e as checagens da auditoria |
| `memoria.py` | Memória por usuário: recomendações anteriores e compras/vendas, para a IA ser coerente |
| `simulacao.py` | Histórico de preços (com limpeza), Monte Carlo, testes de estresse, série IPCA+ longo |
| `acertos.py` | Quanto o app acerta: teste dos sinais e da escolha de ações com o passado, histórico real |
| `simulador.py` | Simulador do passado (seguir o app mês a mês desde 2013) e a prova ao vivo mensal |
| `estrategias.py` | Estratégias que a pessoa pode escolher (recomendada, modelo só com ETFs, planos consagrados) e a regra de melhor decisão |
| `corretora.py` | Corretora simulada: o app dia a dia com ordens, custos, proventos e IR (estilo testador do MetaTrader) |
| `perfil.py` | Teste de perfil e a definição de cada tipo de investidor (`DEFINICOES`) |
| `empresa.py` | Versão para empresas: caixa, receber/pagar, previsão, DRE, ponto de equilíbrio, MEI e Simples Nacional |
| `copiloto.py` | Previsão do saldo dia a dia, conferência com o banco e respostas às perguntas (números conferidos) |
| `prova.py` | Prova rigorosa das sugestões: fora da amostra, janelas, bootstrap, Sharpe deflacionado, custos, permutação dos sinais |
| `checagem.py` | Confere se cada número citado pela IA existe nos dados que ela recebeu |
| `investimentos.py` | Rentabilidade (Dietz modificado), proventos, agenda de proventos e leitura das planilhas da B3 |
| `ir.py` | Imposto de renda: operações registradas, apuração mensal com DARF e declaração anual (ETF de renda fixa = `etf_rf`, IR na fonte, fora do DARF) |
| `rendafixa.py` | Comparador de renda fixa líquido (IOF antes de 30 dias, IR, custódia sobre o saldo, prazo mínimo de LCI/LCA) e vencimentos |
| `dividas.py` | Dívidas e empréstimos: plano de quitação (avalanche x bola de neve) e a conta à vista x parcelado |
| `irpf.py` | Imposto de renda do salário (INSS, IR retido, redução da Lei 15.270 para até R$ 5 mil, férias, 13º, conferência do holerite, carnê-leão) e declaração anual (completa x simplificada) |
| `impostos.py` | Todos os impostos da pessoa (aba Contas > Impostos): painel do ano, vencimentos, IPVA, IPTU, venda de bens, ITBI, ITCMD, compras no exterior, IOF, INSS por conta própria e o imposto embutido nas compras |
| `tabelas.py` | Atualização automática do salário mínimo, INSS e imposto de renda (Banco Central, INSS, Receita), com conferência; põe em vigor em `irpf.usar` |
| `locais.py`, `municipios.json` | Impostos por estado e município: ITBI de cada cidade, ICMS, arrecadação (Siconfi) e a conferência semanal em guias públicos, sem IA; lista do IBGE (`ferramentas/atualizar_municipios.py`) |
| `casa.py` | Casa compartilhada: convite por código e `casa.dono(uid)`, de quem são os gastos, cartões, contas do mês, orçamento, dívidas e saldo conferido |
| `fundamentos.py` | Indicadores de balanço e ranking (série de balanços do Yahoo e informe mensal dos FIIs na CVM, com conferências) |
| `gastos.py`, `contas.py` | Gastos por categoria, lançamento por frase (também pelo WhatsApp), cartões e faturas, contas do mês, boletos, extratos |
| `planos.py`, `usuarios.py`, `armazem.py` | Assinatura, contas de usuário, armazenamento (arquivo ou PostgreSQL) |
| `ativos.py`, `catalogo_b3.json` | Ativos que o app pode sugerir (UNIVERSO) e o catálogo completo da B3 (CATALOGO; `ferramentas/atualizar_catalogo.py`) |

## Regras que protegem as recomendações (não desligar)

1. A IA nunca é a palavra final. Toda carteira passa por `checagens_duras` (server.py) e `referencias.checar`:
   soma 100%, risco dentro do perfil, prazo curto em renda fixa, nenhum papel novo acima de 10%, ativos novos com
   liquidez/histórico/cotação atualizada e pior crise real dentro do limite do perfil. Se a da IA não passar, vale a
   das regras, e a tela mostra o motivo.
2. Números citados pela IA são conferidos (`checagem.py`); texto com número inventado é trocado pelo das regras.
3. A IA recebe os planos de referência (`referencias.planos_ref`) e a memória do usuário (`memoria.contexto`), e
   precisa explicar mudanças grandes. Mudança brusca sem motivo vira aviso na auditoria; as regras mantêm o nível
   de risco anterior quando a opção nova não é claramente melhor.
4. Sinais de compra/venda só viram aviso quando IA e regras concordam.
5. Mudança em regra de alocação ou escolha de ativos: rode o simulador (`simulador.tudo`) antes e depois e compare com o
   modelo fixo do perfil. Regra que piora o resultado nos três perfis não entra (foi assim que `AJUSTE_MOMENTO` foi
   desligado). Cuidado para não ajustar regra até "ganhar no passado": a prova que vale é a ao vivo.
6. Os tipos de investidor estão em `perfil.DEFINICOES` (nome, para quem, limite de queda, renda fixa mínima); o limite
   vira `server.PIOR_CRISE` e vale para três medidas: queda dia a dia na corretora, queda no simulador mês a mês e pior
   crise real; a renda fixa mínima vale na IA, na auditoria e no encaixe das estratégias. Mudança no modelo de um perfil
   (`server.PERFIS`, `NUCLEOS`, `ESCOLHE_ATIVOS`): candidatos e regra escritos antes de rodar, dentro do limite nas três
   medidas e da renda fixa mínima (`ferramentas/rodadas_perfis.py`, `ferramentas/refinar_perfis.py`). Se a busca
   igualar dois perfis ou empurrar tudo para o máximo de risco, é sinal de "ganhar no passado": não aplique. Depois, `ferramentas/simulacao_app.py` tem de mostrar a recomendada vencendo todas
   as estratégias que cabem no perfil, nos dois testes. Guarde o modelo anterior em `PERFIS_ANTERIOR` e o motivo em
   `REVISAO_MODELO`. Foi assim em 24/11/2026.
7. Estratégia escolhida pela pessoa (`estrategias.py`): só pode ser seguida se couber no perfil (maior queda e pior crise
   real dentro de `PIOR_CRISE`) e passar na auditoria; senão, vale a recomendada e a tela mostra o motivo.
8. Sempre que a pessoa descreve a situação dela (perfil, objetivo, prazo, aporte, meta, estratégia), a tela roda o teste
   pessoal (`server.teste_pessoal`) com os números dela, em todos os períodos reais desde 2013. Não tire esse gatilho.
9. Garantia de melhor decisão (`estrategias.dominantes`, `server._atualizar_padroes`): se uma estratégia disponível vencer
   a recomendada nas duas metades nos dois testes com dados reais (simulador e corretora), com queda não pior, a
   recomendada passa a segui-la. Não afrouxe a regra (margem de 0,2 ponto por metade, 1 ponto de queda) para "ganhar
   no passado".

10. Mudou qualquer coisa que gera sugestão (carteira, ordens, sinais, plano de compra)? Rode `python3 testes/test_rigor.py 1000`
   e `node testes/test_plano_tela.js 10000`. Toda regra nova que protege o dinheiro da pessoa vira uma propriedade em
   `test_rigor.py` (função `violacoes`). Resposta da IA com erro de estrutura é descartada inteira, nunca "consertada".

11. Prova rigorosa (`prova.py`, `ferramentas/prova_rigorosa.py`): critérios escritos antes de rodar; o resultado vai para a
   tela como saiu e não muda os modelos. Sinais de compra e venda só valem como sugestão (carteira da IA e avisos) quando
   a prova comprova vantagem (`server.sinais_comprovados`); em 29/11/2026 não comprovou (foram piores que o acaso).

12. Sem decisões precipitadas: quem segue a recomendação não pode receber ordem de troca na consulta seguinte, e venda só
   na direção certa (classe acima do recomendado, papel acima de 10% ou qualidade muito ruim). O que a pessoa tem fica
   (`regras.escolher_ativos`, `server.proteger_mantidos`); se isso reprovar na auditoria, vale o núcleo do perfil.
   `test_rigor.py` confere com centenas de carteiras. Nenhum ativo fixo para todo mundo (`WATCHLIST` vazia).

13. A IA explica, quem decide os percentuais é o modelo testado (`IA_DECIDE_PESOS = False`): não volte a deixar a IA
   escolher pesos sem que isso passe na prova rigorosa. Preço que não bate entre Yahoo e brapi (`conferir_preco`) não gera
   sinal nem ordem com quantidade. Venda acima de `VENDA_GRANDE` (10% do patrimônio) pede confirmação com o IR; queda forte
   (`QUEDA_MERCADO`, `QUEDA_ATIVO`) só acrescenta a sugestão de esperar 24 horas: o freio nunca tira nem muda a sugestão.

14. Carteira inteira ou nenhuma ordem: a carteira passa por `server.ler_posicoes` (código com `server.codigo`: maiúsculas,
   fracionário "PETR4F" vira "PETR4", repetidos somados; números conferidos em `conferir_numeros`, fora de `LIMITES_POS` é
   400). Se algum ativo fica fora das contas (sem cotação, código desconhecido, limite do grátis ou `MAX_ATIVOS`),
   `ordens_suspensas` zera todas as ordens e a tela diz o motivo. A resposta da carteira é de cada pessoa: o `uid` vai na
   chave do cache. Preço: o ativo que a pessoa tem usa o mesmo preço na sugerida e na ordem; ativo novo usa `preco_hoje`.
   IR de venda de ações (`regras.ir_venda`): a isenção de R$ 20 mil olha o total do mês (vendas do plano + `vendas_acoes_mes`),
   nunca cada venda sozinha; sem preço médio, nunca dizer que não há IR. Formato de código (`OKT`) aceita até 24 caracteres
   (TESOURO_PREFIXADO tem 17). Tudo isso está em `test_rigor.violacoes` e na seção 10.

## Armadilhas de dados já encontradas (o Yahoo erra)

- Cotações absurdas por poucos dias e desdobramentos não ajustados (ex.: XPML11 em jan/2026): `sim.limpar`.
- Salto de mais de 40% no último pregão não tem como ser confirmado: `sim.ultimo_confirmado` usa o pregão anterior e marca
  `preco_nao_confirmado` (sem sinal, sem ordem e sem sugerir como ativo novo).
- ETFs de renda fixa (IMAB11, B5P211, IRFM11, FIXA11) com preço parado de 2023 a 2025 e salto de ~50% em 2026:
  `sim.parado` os marca e eles não entram como ativo novo. Para títulos IPCA+ use a série `IPCA_LONGO`
  (IMA-B 5+ do Banco Central, série 12468, emendada com o ETF IB5M11).
- Units (TAEE11, KLBN11...): lucro por ação e valor de mercado do Yahoo misturam ação e unit. O P/L só aparece
  quando duas contas independentes batem (`fundamentos.indicadores`).
- No Render, o resumo do Yahoo (`.info`) responde 401: os balanços das ações vêm da série de demonstrativos
  (`fundamentos.balanco`, sem chave) e o P/VP dos FIIs do informe mensal à CVM (`fundamentos.vps_fii`). Petrobras e Vale
  publicam em dólar (`_ultimo` converte pelo dólar do dia; sem dólar, nada). Use `trailingNetIncome`: o lucro "dos
  ordinaristas" desconta as PN, mas a quantidade de ações conta ON e PN. O P/VP do Yahoo (`quarterlyPbRatio`) confere a
  quantidade de ações; o P/L do Yahoo não serve (usa o lucro sem as PN). `/api/saude?fontes=1` mostra cada fonte.
- Proventos de FIIs com anos faltando no Yahoo: ano zerado entre anos com pagamento é "sem dado".
- O IPCA do Banco Central (série 433) e o CDI (série 4391) têm limite de 10 anos por consulta.
- Preço ajustado do Yahoo embute os dividendos pagos depois: para dividend yield de uma data antiga, use o preço de
  tela reconstruído (`acertos._fator_div`), conferido com o preço sem ajuste. Retornos podem usar o preço ajustado.
- O IPCA de um mês só é divulgado uns 10 dias depois: em testes com o passado, no fim do mês t vale o IPCA de t-1.
- Em testes com o passado, nada pode depender de dados posteriores à data (nem o tamanho total da série).
  `testes/test_simulador.py` confere isso.

## Fluxo de trabalho

- Branch de trabalho, commit com mensagem em português explicando o porquê, pull request para a `main`.
- Juntar na `main` publica no ar (Render). Antes disso, confira os testes e, para mudanças visíveis, a interface.
- Não colocar segredos (chaves, `CODIGO_MESTRE`, `DATABASE_URL`, `WHATSAPP_*`) em arquivos do repositório.
- Regras de imposto em `ir.py` (isenção de R$ 20 mil, alíquotas, DARF, JCP 17,5% e dividendos acima de R$ 50 mil por
  mês a partir de 2026), `rendafixa.py` (`IOF`, `CARENCIA_LCI`) e em `empresa.py` (limite do MEI por ano em
  `LIMITES_MEI`/`limite_mei`, tabelas do Simples): mudou a lei, mude o código e os testes (`testes/test_novidades.py`,
  `testes/test_empresa.py`).
- Cartão (`gastos.fatura_de`): compra no dia do fechamento vai para a fatura seguinte; a parcela k cai k faturas depois da
  primeira; a fatura fechada continua contando até o vencimento ou até um lançamento "Fatura do cartão" de pelo menos 90%.
  A fatura nas contas do mês e no cartão conta uma vez só (`resumo`, `copiloto.previsao`). Parcelado sem cartão cadastrado
  (`gastos.adicionar_parcelado`): uma parcela por mês, nunca o valor inteiro no mês da compra. Parcelas e lançamentos com
  data futura ficam fora de `copiloto.gasto_diario` e entram na previsão no dia deles.
- Perguntas (`copiloto.responder_regras`): todo número da resposta tem de estar em `server.contexto_pessoa` (o
  `test_copiloto.py` confere com `checagem`). Pergunta sobre comprar ou vender um papel aponta para a carteira
  recomendada: nunca decide sozinha.
- Imposto de renda do salário (`irpf.py`): tabelas do ano em constantes no topo (INSS, mensal, anual, `REDUCAO_MES`,
  `REDUCAO_ANO`, simplificado). A redução da Lei 15.270 usa o rendimento tributável bruto. Mudou a tabela, mude as
  constantes e `testes/test_irpf.py`.
- Todos os impostos (`impostos.py`): alíquotas em constantes no topo, com a fonte e a data (`REGRAS_DE`, que aparece na tela).
  Onde as fontes ou a lei do estado dão mais de um valor, guarde a faixa (menor e maior) e mostre como estimativa: nunca um
  valor exato inventado. A alíquota ou o boleto da pessoa vencem a tabela. `painel` não pode contar nada em dobro: bem
  cadastrado vale no lugar do lançado nos gastos, e imposto pago direto (`DIRETOS`) não entra no embutido. Cadastro é da
  pessoa (`uid`); gastos e contas do mês são da casa. Em janeiro, revise: INSS por conta própria (salário mínimo), IPVA,
  UFESP e as regras de encomenda com a CBS. Mudou a tabela, mude `testes/test_impostos.py`.
- Exato ou previsão (`impostos.EXATOS`): o total do ano só soma `calculado`, `informado` e `pago`. `estimado` é previsão: fica em
  `previsto_ano`, com o texto do que falta (`exato`), e nunca entra em `total_ano`, `por_100` nem na resposta como valor certo. IPVA e
  IPTU só são exatos com o boleto ou o carnê do próprio ano (`ano_valor`) ou com isenção. Linha nova no painel: na dúvida, `estimado`.
- Centavos do salário (`irpf.py`): INSS corta na segunda casa em cada faixa (`_corta`, Manual do eSocial); imposto arredonda cada
  multiplicação com `cent` (meio centavo sobe). Não use `round` do Python em imposto: ele erra um centavo em contas como 1.790,635. Os
  exemplos oficiais em `test_irpf.py` não mudam para "fazer passar". O ano sai de `_no_ano` (12 salários e o terço de férias na
  declaração, 13º à parte), nunca do imposto do mês vezes 13. Holerite, informe e boleto da pessoa vencem a conta.
- Tabelas federais (`tabelas.py`): leia sempre `irpf.vigente()`, nunca as constantes direto (elas são só a reserva). Página lida só entra
  se passar em `conferir_*`: não afrouxe a conferência para "fazer passar"; se o governo mudou o formato, mude o leitor e guarde o trecho
  novo em `testes/paginas`. Cada tabela vale só a partir do ano dela; a anual segue o ano que se declara.
- Onde a pessoa mora (`locais.py`): `lei=True` só para alíquota lida na lei ou na página da prefeitura. Cidade sem alíquota conhecida
  sai como faixa. A conferência é de graça e continua assim: `GUIAS` são três páginas de formato fixo lidas com código comum uma vez por
  semana para o app inteiro (não por pessoa nem por cidade); não volte a usar IA nem busca paga aqui (o teste confere). Guia não é fonte
  oficial: não dá `lei=True`, e se diverge da tabela vira faixa, nunca troca o valor em silêncio. Não afrouxe `conferir_guia`; número
  velho no guia, já conferido na lei, vai em `GUIA_VELHO`. Média de arrecadação nunca entra na soma da pessoa. Mudou algo aqui, rode
  `testes/test_locais.py`.
- Casa compartilhada (`casa.py`): rota nova que lê ou grava gastos, cartões, contas do mês, finanças, dívidas ou saldo
  conferido usa `casa.dono(uid)`; carteira, IR, empresa, plano e PIN usam o `uid` da pessoa. Coleção nova da casa entra em
  `casa.COMPARTILHADO`. Coleção nova por pessoa entra em `usuarios.COLECOES_DO_USUARIO` (senão fica para trás ao apagar a
  conta). `testes/test_conta.py` confere.
- PIN do app: `auth()` responde 423 quando a sessão está travada; rota que precisa funcionar travada (sair, travar,
  destravar) confere a sessão com `usuarios.sessao_info`, sem `auth()`.
- Cálculo pesado e igual para todos (universo, panorama): use `guardado(chave, ttl, fn, ok, velho=...)`, que guarda no banco
  (o Render grátis desliga e perde a memória) e só guarda o que volta exatamente igual. O panorama não pode depender do
  universo (usa `mercado_ref`, só os 5 índices). Ao mudar algo assim, rode `testes/test_rapidez.py`.
- `corretora.py` ainda trata ETF de renda fixa com 15% no DARF (aproximação mantida para não mudar os resultados já
  comparados nas regras 5 e 9).
