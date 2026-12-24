# Assistente Financeiro

Carteira de investimentos com recomendações explicadas, simulação do futuro, contas do mês e avisos no celular.
Cada pessoa tem a própria conta (e-mail e senha ou Google): carteira, contas e avisos ficam separados e guardados no servidor.

- **Teste de perfil** ao criar a conta: perfil de investidor (tolerância a perdas limitada pelo prazo, reserva e idade) e objetivo.
- **Carteira recomendada** por regras (ou com IA no Premium): escolhe o nível de risco testando 5 opções em 2.000 cenários e
  nas crises reais (2008, 2015, 2020…), escolhe ativos pela qualidade de longo prazo, um por setor, e diz o que fazer com
  cada ativo em **cotas inteiras**, preferindo os próximos aportes a vender (evita IR).
- **81 ativos** organizados por tipo e setor (ações, FIIs, ETFs, exterior, dólar e ouro) e 7 tipos de renda fixa,
  com busca; qualquer outro código da B3 também pode ser acompanhado.
- **Planos:** Grátis (até 5 investimentos, simulação de 10 anos, 5 contas, análises por regras) e Premium (tudo, com IA
  quando o servidor tem chave), com 7 dias de teste. Cobrança pelo Google Play (app Android) e Mercado Pago (site).
- Pronto para a **Google Play** como app Android (TWA): veja [docs/PUBLICAR_NA_PLAY.md](docs/PUBLICAR_NA_PLAY.md).
- Roda em qualquer servidor com Docker: veja [docs/HOSPEDAGEM.md](docs/HOSPEDAGEM.md).

## Rodar

```bash
cp .env.example .env               # preencha
docker compose up -d --build       # app + PostgreSQL + HTTPS automático (precisa de um domínio apontando para o servidor)
```
Só o app (com um PostgreSQL externo em `DATABASE_URL`): `docker build -t assistente . && docker run -p 8000:8000 --env-file .env assistente`.
Para testar no computador: `pip install -r requirements.txt && uvicorn server:app --reload` (os dados ficam na pasta `dados/`).

`/api/saude` mostra se o servidor está no ar e se o armazenamento é permanente.

## Configuração (variáveis de ambiente)

Todas estão em [.env.example](.env.example), com explicação. As principais:

| Variável | Para quê |
|---|---|
| `DATABASE_URL` | PostgreSQL onde ficam contas, carteiras, planos e avisos (recomendado; ex.: Neon, gratuito). Sem ele, os dados ficam em arquivos em `DATA_DIR`, que precisa ser um disco permanente: **no Render grátis o disco é apagado a cada atualização**. O app avisa os administradores quando os dados estão em risco. |
| `ADMIN_EMAILS` | E-mails dos administradores: sempre Premium, veem o diagnóstico do armazenamento e podem exportar todos os dados (menu da conta). |
| `APP_NOME`, `APP_URL`, `RESPONSAVEL`, `CONTATO_EMAIL` | Nome do app, endereço público e dados do responsável (aparecem na política de privacidade e nos termos). |
| `CODIGO_CONVITE` (ou `APP_TOKEN`) | Código exigido para criar conta. Vazio = cadastro aberto (o normal na Play Store). |
| `GOOGLE_CLIENT_ID` | Liga o "Entrar com o Google" (ID do cliente OAuth do tipo Aplicativo da Web, no Google Cloud). |
| `SMTP_HOST`, `SMTP_PORTA`, `SMTP_USUARIO`, `SMTP_SENHA`, `SMTP_REMETENTE` | E-mail para o "esqueci minha senha" (código de 6 dígitos). |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_NUMERO` | Lançar gastos pelo WhatsApp (API oficial da Meta, WhatsApp Cloud). Sem as quatro primeiras, o recurso fica desligado e não aparece na tela. Webhook: `/api/whatsapp/webhook`. |
| `ASSINATURA`, `TESTE_GRATIS_DIAS`, `PRECO_MENSAL`, `PRECO_ANUAL`, `CODIGOS_PREMIUM` | Planos: `ASSINATURA=nao` deixa todos Premium (uso pessoal); dias de teste (7); preços (14,90 e 119,90); códigos promocionais `CODIGO:dias`. |
| `CODIGO_MESTRE` | Seu código de acesso completo, sem pagar (mínimo 8 caracteres). No app: menu da conta, toque 5 vezes em "Versão" e digite o código. Nunca coloque o valor no código ou no GitHub; trocar o código revoga quem usou o antigo. |
| `ANDROID_PACKAGE`, `ANDROID_SHA256`, `PLAY_PRODUTO_MENSAL`, `PLAY_PRODUTO_ANUAL`, `GOOGLE_PLAY_CONTA_SERVICO`, `RTDN_CHAVE` | App Android e assinatura pelo Google Play (veja o guia de publicação). |
| `MERCADOPAGO_TOKEN` | Assinatura pelo site com o Mercado Pago (quem usa pelo navegador, fora do app da Play Store). |
| `ANTHROPIC_API_KEY` | Opcional. Com ela, o Premium tem análises com IA (Claude). Sem ela, tudo funciona pelo motor de regras. `USAR_IA=nao` desliga a IA mesmo com a chave. |
| `MODEL`, `MODELO_DECISOES`, `EFFORT_DECISOES` | Modelos do Claude: análises (padrão `claude-sonnet-5-5`) e carteira recomendada (padrão `claude-opus-5-5`, `high`). Para gastar menos: `MODELO_DECISOES=claude-haiku-5-5` e `EFFORT_DECISOES=low`. |
| `CRON_CHAVE`, `AVISOS_INTERVALO_MIN`, `AVISOS_AUTOMATICOS` | Avisos automáticos (a cada 30 min). Em hospedagens que desligam o servidor sem uso, chame `POST /api/cron/avisos` com o cabeçalho `X-Cron-Chave` de um agendador externo. |
| `BRAPI_TOKEN` | Opcional. Chave da brapi.dev, a segunda fonte de cotação (dados da B3) usada para conferir o preço do Yahoo antes de calcular ordens. Sem ela, a brapi só responde alguns papéis; os outros ficam "conferidos só no Yahoo" (a tela mostra quantos). |
| `VAPID_CHAVE_PRIVADA`, `VAPID_CONTATO` | Notificações push (a chave é gerada e guardada sozinha se não for definida). |

Notificações no celular exigem o app servido por HTTPS. No iPhone, só funcionam com o app adicionado à Tela de Início
(Compartilhar → Adicionar à Tela de Início).

## Dados que não se perdem

- No servidor: PostgreSQL (`DATABASE_URL`) ou disco permanente. Para mudar de servidor: menu da conta > *Exportar todos
  os dados* (administrador) e `python armazem.py importar backup.jsonl` no servidor novo.
- No aparelho: a carteira também fica guardada no celular (o app pede ao navegador para não apagá-la). Se o servidor
  perder a conta, basta criar a conta de novo com o mesmo e-mail (ou entrar com o Google): ela volta com o mesmo
  identificador e o aparelho reenvia os dados.

## Simulador do passado (eficácia do app)

Na aba Mercado: e se alguém tivesse seguido o app desde jan/2013, com R$ 10 mil no início e R$ 1.000 por mês? No fim
de cada mês o app recebe só os dados daquela data (preços, proventos, Selic e IPCA da época), monta a carteira com as
regras de hoje e a pessoa simulada segue as regras de operação do app (aportes no que está abaixo do recomendado,
vendas só quando o app mandaria, 0,1% de custo por operação). O mesmo dinheiro vai para o modelo fixo do perfil só com
ETFs, para o CDI e para os planos consagrados que cabem no perfil. Mostra patrimônio final, retorno ao ano, maior
queda, custos e o IR estimado das vendas.

O que o simulador mudou: ajustar a alocação pela tendência e pelo juro do momento deixava o resultado menor nos três
perfis, então foi desligado (`regras.AJUSTE_MOMENTO`); com 4% ou mais em dólar e ouro, a carteira passa a ter os dois.
A tela mostra também a versão antiga.

### Os três tipos de investidor (reformulados em 24/11/2026)

Cada perfil tem uma definição só (`perfil.DEFINICOES`, a mesma na tela, no teste de perfil, na IA e na auditoria): para
quem é, quanto aceita cair e a renda fixa mínima. O limite de queda vale para três medidas ao mesmo tempo: a maior queda
dia a dia de 2013 até hoje na corretora simulada, a maior queda no simulador mês a mês e a pior crise real testada
(2008, 2015, 2020...).

| Perfil | Para quem | Aceita cair até | Renda fixa mínima | Carteira recomendada (só ETFs e títulos) |
|---|---|---|---|---|
| Conservador | pode precisar do dinheiro em pouco tempo, está montando a reserva ou não ficaria tranquilo vendo o dinheiro cair | 8% | 70% | 70% renda fixa (Tesouro Selic 70%, LCI 30%), 6% ações, 16,5% exterior, 7,5% ouro |
| Moderado | investe por alguns anos, já tem reserva e aceita quedas de vez em quando para render mais | 18% | 40% | 40% renda fixa (85% Tesouro IPCA+, 15% Selic), 12% ações, 33% exterior, 15% dólar e ouro |
| Arrojado | investe por muitos anos, tem a reserva completa e não precisaria vender numa crise | 30% | 15% | 15% renda fixa (85% Tesouro IPCA+), 17% ações, 46,75% exterior, 21,25% dólar e ouro |

Como chegaram aqui (regras escritas antes de cada rodada, resultados em `ferramentas/*_resultado.txt`):
- rodada 1 (`ferramentas/rodadas_perfis.py`): 639 carteiras de ETFs e títulos; elegíveis só as que respeitam o limite
  nas três medidas; escolhida a de maior retorno na corretora em 2013-2019 (a 2ª metade só conferiu);
- rodada 3 (`ferramentas/refinar_perfis.py`): refinamento até nenhuma carteira vizinha ser claramente melhor. Sem uma
  renda fixa mínima, levou moderado e arrojado à mesma carteira, com 85% em risco: o teste "ganhando no passado" (o dólar
  e o ouro subiram justamente nas crises brasileiras). Não foi aplicada;
- rodada 4: o mesmo refinamento com a renda fixa mínima de cada perfil; convergiu em duas voltas. É a carteira de hoje;
- em todas, escolher ações individuais além dos ETFs foi testado e não melhorou nenhum perfil, então o app não faz isso.

O app depois das mudanças (`ferramentas/simulacao_app.py`, 24/11/2026; R$ 10 mil em 2013 + R$ 1.000 por mês; a
corretora já com custos e imposto pago):

| Perfil | Simulador mês a mês | Corretora dia a dia | Maior queda dia a dia | Se o real não tivesse se desvalorizado (pior crise) | Melhor alternativa que cabe (corretora) | Vence o CDI em janelas de 5 anos |
|---|---|---|---|---|---|---|
| Conservador | R$ 477 mil | R$ 457 mil | -6,0% | -7,9% | 100% CDI: R$ 378 mil | 100% |
| Moderado | R$ 525 mil | R$ 515 mil | -16,7% | -26,0% | All Weather: R$ 460 mil | 86% |
| Arrojado | R$ 606 mil | R$ 604 mil | -17,1% | -32,5% | 60/40: R$ 484 mil | 92% |

Em cada perfil, a recomendada respeita o limite e termina com mais dinheiro que todas as outras estratégias que o app
oferece e cabem no perfil, nos dois testes; nenhuma a domina. Pontos honestos:
- muitas carteiras foram testadas e as escolhas usaram o mesmo período, então parte da vantagem pode ser sorte dele;
  a prova ao vivo (carteira de cada mês guardada antes de o mês acontecer) é o teste que vale;
- o dólar e o ouro subiram em todas as crises brasileiras testadas e seguraram as quedas. Se numa crise o real não se
  desvalorizar, a queda pode ser bem maior: em 2008, com o S&P 500 e o ouro pela variação em dólar, o moderado teria
  caído 26% e o arrojado 32,5%, acima dos limites deles. O app mostra esse número em cada estratégia;
- nos testes, o arrojado caiu quase o mesmo que o moderado (17,1% contra 16,7% dia a dia); o limite dele é maior porque
  a proteção do câmbio pode não se repetir;
- nenhuma carteira tem fundos imobiliários: nos testes, eles não melhoraram nenhum perfil.

### Teste com a sua descrição

Sempre que a pessoa descreve a situação dela (perfil, objetivo, prazo, aporte, meta ou estratégia), a aba Investir
testa a carteira que ela segue, e todas as outras que cabem no perfil dela, com os números dela: o valor que tem, o
aporte por mês e o prazo (`server.teste_pessoal`, `POST /api/teste_pessoal`). Usa todos os períodos reais desde 2013,
um começando a cada 3 meses, com as regras e os custos de operação do simulador. Mostra quanto ela teria no período do
meio, no pior e no melhor, a maior queda no caminho, em quantos períodos chegou à meta e venceu o CDI, e sugere outra
estratégia só quando ela foi claramente melhor para aquela descrição (mais chance de chegar à meta, ou mais dinheiro no
período do meio, sem um pior caso mais baixo). Prazo maior que o histórico disponível é limitado e avisado.

### Escolher a estratégia

Na aba Investir, a pessoa escolhe qual estratégia seguir (`estrategias.py`, `GET /api/estrategias`): a recomendada pelo
app (padrão), o modelo do perfil só com ETFs e títulos, ou um dos 11 planos consagrados. Cada uma mostra a divisão, a
ideia, o teste com o passado (mesmo período e mesmo método para todas), a pior crise real e, quando já calculado, o
resultado no simulador. Só podem ser escolhidas as que cabem no perfil pelos critérios da auditoria (maior queda e pior
crise dentro do limite); com objetivo de curto prazo, também é preciso ter 85% ou mais em renda fixa. A carteira de uma
estratégia de divisão fixa não usa IA: é montada com os mesmos ETFs e títulos do teste, passa pela auditoria completa e
garante a reserva de emergência. Se ela não couber (mudou o perfil, objetivo de curto prazo), vale a recomendada e a tela
diz o motivo. A escolha fica salva com a carteira no servidor, entra na memória (trocar de estratégia não vira aviso de
incoerência), aparece destacada no simulador, e a prova ao vivo guarda todo mês também a carteira de cada plano.

Como essas mudanças saíram de testes com o passado, existe a **prova ao vivo**: todo mês
o app guarda a carteira que recomendaria para cada perfil, antes de o mês acontecer, e o resultado real aparece depois.
Limites: a IA não entra (ela sabe o que aconteceu depois), lista de ativos de hoje (viés de sobrevivência), valores antes
do IR. O resultado fica guardado no banco por 7 dias (`simulador.py`).

### Corretora simulada (como o testador de estratégias do MetaTrader)

Na aba Mercado, o segundo teste com dados reais (`corretora.py`, `GET /api/corretora`): as mesmas decisões do app (e do
modelo fixo e de cada plano), mas executadas como numa conta de corretora, dia a dia, desde 2013. As ordens saem no
pregão seguinte à decisão, pelo preço de tela da época, em quantidades inteiras de cotas, com emolumentos da B3 (0,03%),
diferença entre compra e venda (0,05%), custódia do Tesouro (0,20% ao ano, descontada do título), câmbio do dólar (0,5%),
proventos caindo na conta e o imposto de renda pago como a Receita manda (ações com a isenção de R$ 20 mil por mês, ETFs
15%, FIIs 20%, prejuízo compensado, tabela regressiva no Tesouro e no CDB, LCI isenta). O relatório segue o do
MetaTrader: patrimônio, lucro líquido, retorno de cada metade, maior queda dia a dia, ordens, vendas com lucro, fator de
lucro, custos, imposto pago e o que ainda seria pago no resgate, além das últimas ordens e da posição final.

Resultado de 24/11/2026, com os perfis da rodada 4 (R$ 10 mil em fev/2013 e R$ 1.000 por mês, já descontados custos e
imposto pago): conservador R$ 457 mil, moderado R$ 515 mil, arrojado R$ 604 mil, contra R$ 378 mil no CDI na mesma
corretora. Dia a dia as quedas aparecem maiores que no teste mês a mês, porque as cotações oscilam dentro do mês; por
isso o limite de cada perfil é conferido também dia a dia.

### Garantia de melhor decisão

Regra fixada antes de rodar com dados reais (`estrategias.dominantes`, `ferramentas/melhor_estrategia.py`): se uma
estratégia que a pessoa pode escolher no perfil render mais que a recomendada nas duas metades do período (2013-2019 e
2020 em diante, por 0,2 ponto ou mais em cada), nos dois testes (simulador e corretora), sem cair mais de 1 ponto além
dela e terminando com mais dinheiro, a recomendada do perfil passa a seguir essa estratégia, e a tela explica o motivo. Uma estratégia só "cabe" no perfil
se as três medidas de queda ficarem dentro do limite dele.
A conferência roda sozinha toda vez que os testes são refeitos (uma vez por semana) e fica guardada no banco
(`decisao/padrao`). Em 24/11/2026, com os perfis reformulados, a recomendada terminou com mais dinheiro que todas as
alternativas que cabem em cada perfil, nos dois testes, e nenhuma a domina. Ninguém garante o futuro: a garantia é que a
recomendada nunca fica atrás de uma alternativa disponível que se mostrou melhor de forma consistente nos testes.

### Quanto você ganha com cada FII e ação

Na aba Ativos, o app pergunta quanto a pessoa recebe por mês de proventos de cada ação e FII (campo `renda` da posição;
ETFs ficam de fora, porque não distribuem). Mostra ao lado o que o histórico de 12 meses indica e avisa quando os dois
são muito diferentes; o cartão de cada ativo mostra o rendimento sobre o que foi pago. A carteira recomendada usa isso: a
IA recebe o informado e o estimado, e toda sugestão de venda ou redução diz quanto de renda por mês a pessoa deixaria de
receber.

## Falhas corrigidas na parte financeira e o que veio dos concorrentes (08/12/2026)

Contas conferidas com as regras de 2026 e com casos difíceis (fechamento no dia 30, virada do ano, parcelas, imposto).

**Falhas corrigidas**

- **Renda fixa:** o comparador não descontava o **IOF** dos resgates antes de 30 dias (tabela regressiva de 96% a 0%
  do rendimento). Agora desconta, e o IR é calculado sobre o que sobra. LCI e LCA têm **prazo mínimo de 6 meses**
  (regra do CMN desde 2025): abaixo disso aparecem como "Prazo curto demais" e não são escolhidas como a melhor. A
  custódia de 0,2% ao ano do Tesouro agora incide sobre o saldo de cada mês (o Tesouro Selic é isento até R$ 10 mil).
- **Imposto de renda:** ETFs de renda fixa (IMAB11, B5P211, FIXA11...) têm o IR **retido na fonte**: não entram mais no
  DARF nem nas perdas a compensar (antes eram tratados como ações, com 15%). A declaração anual avisa sobre o **JCP com
  17,5%** retido a partir de 2026 e sobre **dividendos acima de R$ 50 mil por mês da mesma empresa** (10% retidos sobre
  o total, lei de 2025).
- **MEI:** o limite sobe para R$ 110 mil em 2027 e R$ 140 mil a partir de 2028 (lei complementar de 2026). O app usa o
  limite de cada ano e avisa a partir de outubro quando o do ano seguinte é maior.
- **Cartão de crédito:** compra parcelada feita no dia do fechamento pulava uma fatura (29/01 com fechamento dia 30 dava
  parcelas em fev, abr, abr). A fatura fechada **sumia** entre o fechamento e o vencimento, justamente quando ainda falta
  pagar: agora continua contando no limite e na previsão do saldo até o pagamento ("Fatura do cartão") ou o vencimento.
- **Lançamento por frase:** "3 vezes de 1.000,00" virava R$ 3,00; "10x de 240" virava R$ 240 em vez de R$ 2.400.
- **Contagem dupla:** quem lançava as compras do cartão e também o pagamento da fatura via a fatura contada duas vezes
  na sobra do mês e na previsão do saldo (a fatura nas contas do mês e no cartão). Agora conta uma vez só.
- **Número inválido:** a API aceitava "NaN" e "Infinity" como valor. Um lançamento assim era gravado (no armazenamento em
  arquivo) e depois a lista de gastos inteira daquela pessoa dava erro. Agora toda entrada recusa esses valores.
- **Valores grandes no celular:** R$ 1.234.567,89 passava da borda dos quadros. Agora o número diminui até caber; quem
  cabe continua do tamanho normal.

**O que faltava em relação aos concorrentes (Mobills, Organizze, Olivia, Kinvo, Gorila)**

- **Modo privado:** o olho no topo esconde todos os valores (útil em lugar público). Fica lembrado no aparelho.
- **Dívidas e empréstimos:** a pessoa anota cada dívida (saldo, juros, parcela) e o app mostra em quantos meses quita e
  quanto paga de juros pelos métodos avalanche (juros mais altos primeiro, menos juros) e bola de neve (menor saldo
  primeiro), quanto economiza com um valor a mais por mês e avisos de parcela que nem cobre os juros ou de juros de
  rotativo (`dividas.py`, aba Contas).
- **À vista ou parcelado:** compara o desconto à vista com as parcelas "sem juros", deixando o dinheiro rendendo como
  um CDB de 100% do CDI (já sem IR) até cada parcela, e mostra os juros escondidos no parcelado.
- **Assinaturas:** o app encontra as cobranças que se repetem todo mês (streaming, academia, aplicativos), soma quanto
  custam por mês e por ano e avisa quando o preço subiu.

**O que ficou de fora, e por quê**

- **Conexão automática com o banco (Open Finance):** exige contrato com um agregador autorizado (Pluggy, Belvo) e custa
  por conta conectada. Enquanto isso, a importação de extrato (OFX, CSV) e o lançamento por frase cobrem o caso.

A conta compartilhada e a senha do app (PIN) vieram logo depois: veja a seção seguinte.

## Usando o dia a dia como uma pessoa usaria (09/12/2026, segunda rodada)

Roteiro no celular (390 e 360 px, claro e escuro) e no computador: anotar PETR4 e Tesouro Selic, lançar gastos por
frase, informar o saldo, adicionar uma conta do mês, fazer perguntas e abrir o Mercado. O que atrapalhava e mudou:
- **Compra parcelada sem cartão cadastrado:** "comprei TV 2400 em 10x no cartão" entrava inteira no mês. Os gastos de
  dezembro mostravam R$ 2.663,65 em vez de R$ 503,65. O ritmo de gastos do dia a dia subia para R$ 190 por dia, e a
  previsão dizia que a conta ficaria negativa em duas semanas. Agora cada parcela fica no mês dela
  (`gastos.adicionar_parcelado`, com "(1/10)" no nome) e a tela sugere cadastrar o cartão para as parcelas irem para a
  fatura certa. Parcelas e lançamentos com data futura ficam fora da média do dia a dia e entram na previsão do saldo
  no dia de cada um. O WhatsApp avisa "uma parcela por mês".
- **"paguei a conta de luz 187,35 dia 5":** o "dia 5" era ignorado (ia para hoje), luz caía em Outros e o nome saía
  "Conta luz". Agora vai para o dia 5, em Contas da casa (luz, gás, botijão e esgoto também), com o nome "Conta de luz".
  "dia 5" nunca é confundido com o valor, mesmo no começo da frase. Se o verbo está no passado e o dia ainda não chegou,
  é o mês passado. "Gastei 25 no Dia" continua sendo o supermercado.
- **Previsão desatualizada:** depois de adicionar, excluir ou pagar uma conta do mês, o quadro "Previsão do saldo"
  continuava com o número anterior (R$ 86,21 por dia), enquanto a resposta da pergunta já dizia R$ 82,76. Agora o
  quadro se refaz.
- **Perguntas sem resposta:** "quanto rende meu Tesouro Selic?" e "quanto rendem minhas aplicações?" agora respondem
  com o saldo, a taxa e quanto rende por mês, com a mesma conta de Meus ativos (e a soma, conferível). "Vale a pena
  vender PETR4?" explica que quem decide é a carteira recomendada e testada (aba Investir) e mostra o que a pessoa
  registrou. A resposta não diz para comprar nem vender um papel sozinho. A nota "Números conferidos" só aparece quando
  a resposta tem números.
- **Tela pequena:** no quadro, "-R$ 6.061,70" quebrava a linha depois do sinal de menos. Agora o número fica inteiro e
  diminui até caber. As sugestões de pergunta longas passavam da borda do cartão em 360 px; agora quebram a linha.
- Testes em `testes/test_copiloto.py`.

## Fundamentos funcionando no ar (09/12/2026)

No servidor do Render, o Yahoo recusa o pedido de resumo da empresa (`.info`, erro 401): o ranking de ações e a ficha
de fundamentos ficavam sem P/L, P/VP, ROE e margens. Agora:
- **Ações:** os indicadores saem da série de demonstrativos do Yahoo (`fundamentos.balanco`), que não exige a chave do
  resumo. O app calcula P/L, P/VP, ROE, margens, payout, dívida líquida/EBITDA e crescimento da receita com os últimos
  12 meses de balanço. Conferido com dados reais: onde o resumo do Yahoo estava certo, a diferença ficou perto de 0,1%; e
  corrige casos em que ele errava.
- **Balanço em dólar:** Petrobras e Vale publicam em dólar. O valor é convertido pelo dólar do dia (o resumo antigo
  mostrava P/L 70 para a Vale). Sem a cotação do dólar, o indicador não aparece.
- **Lucro de todos os sócios:** o "lucro dos ordinaristas" do Yahoo desconta a parte das preferenciais, enquanto a
  quantidade de ações conta as duas; o P/L do Bradesco saía quase o dobro do certo.
- **Quantidade de ações conferida:** o P/VP calculado pelo app tem de bater (até 30%) com o P/VP do próprio Yahoo, levado
  ao preço de hoje. Nas units (TAEE11, KLBN11...), quando essa conta não existe, os proventos por unit das cotações têm de
  bater com os proventos pagos no balanço. Sem confirmação, P/L, P/VP e valor de mercado ficam escondidos e a tela diz
  por quê. Balanço com mais de 15 meses não vira indicador.
- **FIIs e Fiagros:** o P/VP vem do informe mensal que cada fundo entrega à CVM (dados abertos, fonte oficial), não do
  Yahoo. A tela mostra o mês do informe. Fundos novos com código que não dá para ligar ao ISIN ficam sem P/VP.
- **Se uma fonte cair:** o resumo do Yahoo continua como reserva (depois de 5 recusas seguidas, o app para de insistir
  por 1 hora); a CVM fora do ar espera 10 minutos antes de nova tentativa. `/api/saude?fontes=1` mostra se cada fonte
  respondeu e quando. Testes em `testes/test_fundamentos.py`.

**Usando o app como uma pessoa nova** (cadastro pela tela, teste de perfil e todas as abas, no celular):
- Depois do teste de perfil (ou de trocar o perfil ou o objetivo), a carteira anterior ficava apagada na tela sem
  explicação. Para quem terminava o teste depois de a carteira aparecer, a tela ainda mostrava "Perfil não informado:
  usei o perfil moderado" e o convite "Faça o teste de perfil", às vezes por minutos no Render. Agora o topo do Resumo e
  do Investir diz "Montando a carteira para o perfil Conservador…" (e que os números abaixo ainda são os anteriores), e o
  convite some na hora.
- O teste "quanto o app acerta" e o teste da escolha de ações (aba Mercado) eram refeitos a cada vez que o Render ligava
  o servidor (minutos de espera). Agora ficam guardados no banco como o panorama e voltam iguais depois de reiniciar
  (`testes/test_rapidez.py`). O simulador, a corretora simulada e a prova estatística já ficavam guardados por 7 dias.
- No celular, a etiqueta "Vai precisar do dinheiro logo: prioridade para segurança e liquidez" saía do quadro; agora
  quebra a linha. "Em relação à recomendação de hoje" (parecia falar da atual) virou "Em relação à recomendação anterior,
  feita hoje".

## Leitura das notícias e carteira mais rápidas (08/12/2026)

No Render grátis o servidor desliga depois de 15 minutos sem uso, e cada visita refazia tudo do zero. Nos registros,
a carteira levou cerca de 3,5 minutos para ficar pronta depois de o servidor ligar: 2 minutos só na etapa "Lendo as
notícias do mercado", que esperava o download do histórico de mais de 400 ativos para usar 5 deles.
- A leitura das notícias baixa só os 5 índices que mostra (IBOV, IFIX, S&P 500 em reais, dólar e ouro) e busca manchetes,
  taxas e índices ao mesmo tempo: no teste local, de 48 s para 5 s (mais o tempo da IA, para quem é Premium).
- O panorama e as métricas dos ativos ficam guardados no banco (`server.guardado`, coleção `cache_servidor`) e valem
  depois que o servidor reinicia: no teste local, a carteira com o servidor recém-ligado caiu de 57 s para 13 s. Até 12 horas,
  a última leitura aparece na hora (com o horário dela e um aviso) enquanto a nova é feita em segundo plano.
- Só se guarda o que volta do banco exatamente igual, e os históricos baixados em lotes dão as mesmas métricas que
  baixados de uma vez (`testes/test_rapidez.py`): nenhum número da recomendação muda.
- Ao ligar, o servidor já busca as taxas e traz do banco o que estiver guardado; o cálculo pesado só começa quando alguém
  abre a carteira ou o mercado (quem usa só gastos não fica com o servidor ocupado), e a leitura pela IA só quando alguém
  do Premium pede (sem custo de IA à toa). Os planos de referência são calculados junto com o resto. `AQUECER=nao` desliga.
- Na tela, a mensagem de carregamento troca também na aba Investir (antes ficava parada em "Lendo as notícias do
  mercado…"), e o horário do panorama sai na hora do Brasil (antes saía 3 horas adiantado).

## Falhas achadas nos testes da sugestão de investimentos (08/12/2026)

Bateria nova com casos extremos (entradas erradas, ativos repetidos, cotação que falha, preço velho, várias vendas no
mesmo mês, objetivos escritos de jeitos diferentes) e um teste com cotações reais do Yahoo e da brapi, conferidas por
fora do app. Cada falha virou uma regra conferida em `testes/test_rigor.py` (função `violacoes` e seção 10).

**Falhas que podiam levar a uma ordem errada**

- **A resposta de uma pessoa podia aparecer para outra:** a carteira recomendada ficava guardada por 30 minutos pela
  carteira, sem dizer de quem era. Duas pessoas com a mesma carteira recebiam o texto montado com a memória da primeira.
- **Mesmo ativo escrito duas vezes** ("petr4" e "PETR4", ou "PETR4F" do fracionário): um lote apagava o outro, e o
  total e as vendas saíam errados. Agora viram uma posição só (quantidades somadas, preço médio ponderado).
- **Parte da carteira fora das contas:** quando um ativo não cotava, tinha código inválido ou passava do limite do
  plano, o app calculava as ordens com o total incompleto (podia mandar comprar o que a pessoa já tem demais). Agora
  nenhuma ordem com valor ou quantidade é calculada até a carteira entrar inteira, e a tela diz o motivo
  (`server.ordens_suspensas`).
- **Preço velho:** a carteira sugerida usava o preço guardado da lista de ativos (até 12 horas antes), enquanto a
  ordem usava o de agora. Os ativos que a pessoa tem usam o mesmo preço nos dois lugares, e os ativos novos, a
  cotação do dia (`server.preco_hoje`, que não usa um último pregão que não dá para confirmar).
- **Imposto de renda:** cada venda de ações era comparada sozinha com a isenção de R$ 20 mil; duas vendas de R$ 15 mil
  apareciam como "isentas", mas juntas passam do limite. Agora conta o total do mês (as vendas do plano e as já
  registradas no app) e sugere dividir entre os meses quando compensa. ETF de ouro (GOLD11) e BDR pagam 15% sem
  isenção; FI-Infra é isento; sem o preço médio, o app não diz mais que "não há IR".
- **Números inválidos:** quantidade negativa, preço médio negativo, "NaN", "Infinity" ou valores absurdos davam erro no
  servidor ou entravam nas contas. Agora são recusados com uma mensagem em português dizendo qual campo corrigir.
- **Objetivo:** "1 mês", "seis meses", "um ano e meio" e "até dezembro de 2027" ficavam sem prazo, e a proteção de prazo
  curto (85% ou mais em renda fixa) não era aplicada. "Reserva de 6 meses de gastos" era lida como prazo de 6 meses e
  deixava a aposentadoria toda em renda fixa; "aposentar aos 60 anos" virava prazo de 60 anos; "500 por mês" sem "R$"
  não era entendido como aporte.
- **Perfil:** "Arrojado" ou "arrojado " (com espaço) virava moderado sem aviso.
- **Tesouro Prefixado:** o código tem 17 letras e a conferência de formato aceitava até 15. A simulação ignorava esse
  título e a carteira salva no servidor o descartava.
- **Carteira enorme:** sem limite, 300 ativos levavam a 300 análises e o servidor podia cortar a resposta no meio. O app
  analisa até 80 de uma vez (`server.MAX_ATIVOS`) e avisa o que ficou de fora, sem calcular ordens.
- **Reserva de emergência:** com esse objetivo, o perfil conservador recebia 10% em ações, ouro e exterior. A reserva é
  o dinheiro dos imprevistos e agora fica toda em renda fixa com resgate no mesmo dia (os modelos dos perfis e o
  simulador não mudam: eles não usam o objetivo).
- **Estratégia guardada no aparelho que o perfil não oferece mais** ("Modelo do perfil, só ETFs e títulos", hoje igual à
  recomendada): a tela dizia "Não consegui carregar os dados desta estratégia". Agora diz que é a mesma carteira.
- **Tela:** com o plano suspenso, "Copiar plano" copiava um plano vazio (agora explica o motivo); no computador, o ícone
  da linha "Cotações: N conferidas em duas fontes" ocupava a largura do quadro.

**Teste com dados reais:** carteiras realistas (diversificada, concentrada, com dólar, VOO e fracionário, prazo curto,
só caixa, FIIs com prefixado) contra as cotações de verdade, com os preços conferidos direto no Yahoo, cotas inteiras,
valor = cotas x preço e os textos de imposto.

## Alíquotas da cidade e do estado sem IA e sem custo (24/12/2026)

- **O que saiu:** a pesquisa na internet feita pela IA para achar ITBI, IPVA e ICMS. Cada uma custava alguns centavos, só rodava no Premium e
  tinha teto por dia (`BUSCAS_IMPOSTO_DIA`, que não existe mais).
- **O que entrou** (`locais.py`): uma vez por semana o app lê três páginas públicas de formato fixo, com código comum: ITBI de 46 cidades
  (Estimei), IPVA dos 27 estados (Gringo) e ICMS dos 27 estados (Mobills). São três leituras para o app inteiro, valem para todos, no plano
  grátis também, e nada da pessoa sai do app.
- **Guia não é fonte oficial.** Se bate com a tabela, só renova a data. Se diverge, o app mostra os dois números e pede para conferir na
  prefeitura. Página fora do ar, com menos lugares do que devia ou com mais de um quarto dos números diferentes é recusada inteira, e fica
  o que já se sabia. No dia da troca, os guias batiam com a tabela em tudo, menos no ICMS do Rio Grande do Norte, que está velho no guia
  (18%; a lei diz 20% desde 20/03/2025).
- **Mais 23 cidades na tabela do ITBI**, pesquisadas uma a uma: agora são 77, onde ficam 37% das casas do país (eram 54, com 33%). Em 31 a
  alíquota foi lida na lei ou na página da prefeitura; nas outras a tela pede para confirmar.
- **Cidade que o app não conhece:** continua a faixa de 2% a 3%, agora com um atalho que abre a busca do Google só em sites do governo do
  estado. Quem abre é a pessoa.
- **O que foi testado e não entrou:** diários oficiais (serviço fora do ar), sistemas de leis das câmaras (28 de 90 cidades respondem, sem a
  alíquota) e a leitura automática do site de cada prefeitura (3 respostas em 114 cidades, uma delas errada). Alguns guias foram descartados por números errados.
- As outras funções da IA (análises, perguntas, leitura de boletos) não mudaram e continuam usando a chave paga.

## Impostos com valor exato (24/12/2026)

O total de imposto do ano (Contas > Impostos) agora soma **só valor exato**. Antes ele misturava contas certas com estimativas.

- **O que entra na soma:** conta feita pela lei com os números da pessoa (salário, declaração, venda de ações), valor de boleto,
  carnê ou holerite que ela informou e imposto lançado nos gastos.
- **O que fica fora, em "Previsões":** IPVA sem o boleto, IPTU sem o carnê, renda fixa e o imposto dentro dos preços. Cada um diz o que
  falta para virar exato. O imposto dentro dos preços não tem valor exato: a própria nota fiscal traz um valor aproximado.
- **IPVA só é exato com o boleto.** O estado usa a tabela FIPE de um mês que ele escolhe, e a consulta grátis da FIPE só traz o mês
  atual. Com a FIPE digitada, o app dá uma previsão. O boleto e o carnê valem para o ano deles: na virada do ano viram previsão até
  a pessoa informar os novos.
- **Salário centavo a centavo:** o INSS corta os centavos em cada faixa, como manda o Manual do eSocial (antes o app arredondava só no
  fim e errava até 2 centavos), e o imposto arredonda como nos exemplos da Receita. Os exemplos oficiais são testes fixos em
  `testes/test_irpf.py`.
- **Ano inteiro de verdade:** antes era 13 vezes o imposto do mês. Agora são 12 salários mais o terço de férias, pela tabela da
  declaração, e o 13º à parte. Quem ganha R$ 5.000 por mês não paga nada no mês, mas o terço de férias passa o ano de R$ 60 mil e a
  declaração dá R$ 458,21. A pessoa escolhe se tira 30 dias, se vende 10 ou se não tem férias no ano.
- **Holerite:** a pessoa pode informar o INSS e o imposto do holerite. Eles passam a valer, e o app diz se batem com a conta da lei.
- **Parcelas** do IPVA e do IPTU somam o boleto até o centavo, e o app avisa quando a conta do mês ficou com um valor antigo.

## Impostos da sua cidade e do seu estado, com tabelas que se atualizam (23/12/2026)

- **Onde você mora** (Contas > Impostos): a pessoa escolhe o estado e a cidade (os 5.571 municípios do IBGE, `municipios.json`) e o
  app mostra o que cada um cobra: IPVA, herança e doação, ICMS e compras do exterior no estado; ITBI, IPTU e ISS na cidade. Cada
  linha tem a data, a fonte e um selo que diz o quanto dá para confiar. O boleto e a alíquota da pessoa valem mais.
- **Compra de imóvel (ITBI) pela lei da cidade** (`locais.py`): as 27 capitais e outras cidades grandes, com desconto por pagar antes
  e alíquota menor na parte financiada, quando existem. Em 16 capitais a alíquota foi lida na lei ou na página da prefeitura; nas
  outras vem de guia ou notícia e a tela pede para confirmar. Cidade fora da lista sai como faixa de 2% a 3%, nunca um valor inventado.
- **IPTU:** não há tabela; cada prefeitura calcula pelo valor que dá ao imóvel. Vale o carnê. Como referência, a tela mostra quanto a
  prefeitura arrecadou (Tesouro Nacional), avisando que a média junta lojas e terrenos. Ela não entra na soma da pessoa.
- **Atualização automática** (`tabelas.py`): uma vez por dia o app lê o salário mínimo (Banco Central), o INSS (página do INSS) e o
  imposto de renda (página da Receita). Só troca se os números passarem na conferência: faixas em ordem, imposto sem salto de uma
  faixa para a outra, variação possível. Página fora do ar ou estranha: fica a tabela anterior. A de 2027 publicada antes só vale em
  1º de janeiro. A tela mostra quando cada uma foi conferida e o que mudou.
- **Alíquotas que o governo não publica em tabela única** (ITBI, IPVA, ICMS): conferidas toda semana em guias públicos (veja "Alíquotas da cidade e do estado sem IA e sem custo").
- **Correção:** três deduções da declaração anual estavam arredondadas; a diferença era de até R$ 0,10.
- **Limites:** herança e doação (ITCMD), IPVA de moto e a calculadora de ICMS do exterior ainda dependem de revisão à mão.

## Todos os impostos num lugar só (23/12/2026)

A aba Contas ganhou a parte **Impostos** (`impostos.py`), que soma tudo o que a pessoa paga em um ano:

- **Painel do ano:** imposto de renda e INSS do salário, IPVA, IPTU e outras taxas, imposto dos investimentos e o que vem
  embutido no preço das compras, com o total por ano, por mês e de cada R$ 100 da renda. Cada linha diz como foi calculada
  e se é estimativa. Nada conta duas vezes (o IPVA cadastrado vale no lugar do lançado nos gastos) e o app pede o que falta
  em vez de mostrar um número baixo demais. O DAS da empresa aparece à parte.
- **Carro, moto, casa e taxas:** IPVA pelas regras do estado (idade, elétrico, moto pequena, faixa de valor), IPTU pelo carnê
  ou pelo valor venal. Os vencimentos, com parcelas, viram contas do mês com um toque, e o app avisa antes.
- **Contas avulsas:** venda de imóvel ou carro (isenções de R$ 440 mil e R$ 35 mil, compra de outro imóvel em 180 dias,
  redução pelo tempo e DARF 4600), compra em site do exterior (2026 e, a partir de janeiro, com a CBS), ITBI, herança e
  doação, IOF do cartão lá fora e de empréstimo, INSS por conta própria. O que é digitado nessas contas não é guardado.
- **O que muda em 2027:** CBS, Imposto Seletivo, cashback, MEI, IPVA de carros com 20 anos e compras no exterior, com a fonte.
- **Limites, ditos na tela:** onde as fontes divergem ou o estado cobra por faixa, a conta sai como faixa e pede para conferir;
  o embutido usa a média das famílias em um estudo com dados de 2015; as tabelas de INSS e IR de 2027 ainda não saíram. As
  fontes e datas estão no topo do `impostos.py`; `testes/test_impostos.py` usa os exemplos publicados por elas.

## Imposto de renda do salário, senha do app (PIN) e casa compartilhada (08/12/2026)

- **Imposto de renda do salário** (`irpf.py`, aba Contas): com o salário bruto, o app mostra o INSS, o IR retido e o
  líquido do mês, com as tabelas de 2026 (INSS da portaria de 2026; tabela mensal do IR com o desconto simplificado de
  R$ 607,20 e R$ 189,59 por dependente) e a **redução da Lei 15.270/2025**: quem ganha até R$ 5 mil por mês não paga, e
  a redução diminui aos poucos até R$ 7.350. A redução usa o rendimento tributável (o bruto), não a base depois das
  deduções. Para autônomo ou aluguel, o mesmo cálculo vira o carnê-leão (DARF 0190), com o livro-caixa. A **declaração
  anual** compara o modelo completo (dependentes, saúde, educação até R$ 3.561,50 por pessoa, pensão, PGBL até 12%) com o
  simplificado (20%, até R$ 17.640 a partir do ano-calendário 2026), aplica a redução anual (até R$ 60 mil não paga,
  some aos poucos até R$ 88.200) e diz se sobra imposto a pagar ou a restituir. Os gastos de Saúde e Educação lançados no
  ano entram como sugestão, separando o que não deduz (farmácia, academia). Valores conferidos em `testes/test_irpf.py`.
  O imposto dos investimentos continua no `ir.py` (DARF mensal e declaração dos bens).
- **Senha do app (PIN):** quem pega o celular com o app aberto não vê as finanças. Com o PIN ligado, o app trava ao abrir
  e ao voltar depois de 1 a 60 minutos fora da tela, e o **servidor** não entrega nenhum dado (responde 423) até o PIN
  certo; não é só uma tela por cima. Cinco PINs errados encerram a sessão, e aí só entra quem sabe a senha da conta. A
  trava é por aparelho. O PIN tem de 4 a 8 números, não pode ser óbvio (1111, 1234) e fica guardado só como hash. Os
  erros de PIN não contam no limite de tentativas por IP, para não travar o login de quem usa o mesmo Wi-Fi.
- **Casa compartilhada (família):** a pessoa gera um código de convite no menu da conta (8 letras, uso único, vale 48
  horas, guardado só como hash) e quem mora com ela entra com o código. Daí em diante as duas veem e lançam nos mesmos
  gastos, cartões, contas do mês, renda e reserva, dívidas e saldo conferido (`casa.py`); cada gasto mostra quem lançou e
  os avisos de contas a vencer chegam a todos da casa. Investimentos, imposto de renda, empresa, assinatura e PIN
  continuam de cada pessoa. Quem entra não perde nada: os próprios lançamentos ficam guardados e voltam se sair da casa.
  Quem criou a casa pode remover alguém; se apagar a conta, a casa passa para quem entrou primeiro, com os dados da casa.
  Até 6 pessoas por casa.

## Para quem não pretende investir, e mais segurança nas contas (08/12/2026)

- **"Você pretende investir?"**: o app pergunta na primeira entrada. Quem responde "não" usa uma versão só de organização
  e planejamento: abas Resumo e Contas (gastos, lançamento por frase ou voz, contas do mês, cartões, previsão do saldo,
  orçamento, reserva de emergência e "Pergunte ao app"). As abas de investimento somem e o app nem carrega dados de mercado.
  A resposta fica na conta (`investe` em `/api/carteira`) e muda no menu da conta. Quem já tem investimentos anotados
  continua com o app completo, sem ser perguntado.
- **Senha e código do app autenticador**: além do limite por IP, 20 erros numa mesma conta a bloqueiam por 1 hora, de
  qualquer IP. O IP vem do `CF-Connecting-IP` (escrito pela Cloudflare, na frente do Render), não do primeiro item do
  `X-Forwarded-For`, que quem chama pode inventar.
- **Cabeçalhos de segurança**: a página não abre dentro de outro site (clickjacking), `nosniff`, HTTPS obrigatório e
  política de referência. `HEAD /` e `/favicon.ico` respondem (antes davam 405 e 404 nos registros do Render).

## Mais segurança nas sugestões, sem tirar nenhuma (29/11/2026)

1. **A IA explica, o modelo testado decide os percentuais.** A carteira recomendada usa sempre os pesos do modelo do perfil e
   das regras (os que passaram no simulador, na corretora simulada e na prova rigorosa). A IA continua escrevendo os motivos,
   o "por quê" e o "contra" de cada ativo, e os números dela continuam conferidos. Na tela: "Pesos testados · textos da IA".
   (`server.IA_DECIDE_PESOS = False`; `test_rigor.py` confere que, com ou sem IA, os percentuais são exatamente os mesmos.)
2. **Cotação conferida em duas fontes.** O preço do Yahoo é comparado com o da brapi.dev (B3). Bate se ficar a até 3% do
   preço de agora ou do fechamento anterior, ou dentro da faixa do dia. Se não bater, o ativo fica sem sinal e sem ordem
   com quantidade (e não é sugerido como novo) até as fontes concordarem; a tela diz o porquê. Se a segunda fonte não
   responder, o app segue com o Yahoo e mostra "só no Yahoo" (`server.conferir_preco`).
3. **Freio nas vendas.** Venda acima de 10% do patrimônio só entra no plano copiado depois de a pessoa marcar que leu o IR
   estimado. Depois de queda forte (Ibovespa −5% ou o próprio ativo −10% em 5 pregões), as vendas continuam no plano, iguais,
   com a sugestão de esperar 24 horas e conferir de novo: vender no susto costuma sair no pior preço (`server.freio_venda`).

## Todos os ativos da B3 e decisões sem precipitação (29/11/2026)

- **Sem ativos fixos:** antes, PETR4, ITUB4, BBAS3, GARE11, CPTS11, VOO, dólar, Tesouro Selic e Porquinho do Inter (a carteira
  de quem criou o app) apareciam em "Meus ativos" de todo mundo. Agora cada pessoa vê só o que tem ou adicionou
  (`WATCHLIST` vazia; dá para configurar no Render, se um dia for útil).
- **Catálogo completo** (`catalogo_b3.json`, gerado por `ferramentas/atualizar_catalogo.py` a partir da brapi.dev): 1.930
  ativos da B3 (ações, units, FIIs, Fiagro, FI-Infra, ETFs, BDRs, FIP, FIDC) para acompanhar e analisar. 444 podem ser
  sugeridos como compra nova (eram 81): os que negociam pelo menos R$ 1 milhão por dia e não são cripto, FIP, FIDC ou
  FI-Infra. Mesmo assim, um ativo novo só entra se passar na regra de qualidade: 3 anos de histórico, preço atualizado e
  confirmado e liquidez mínima da classe (ações R$ 10 mi/dia, FIIs e BDRs R$ 2 mi, ETFs R$ 1 mi). Liquidez desconhecida
  não basta. BDR conta como papel individual (no máximo 10% quando é novo) e paga 15% de IR sem isenção; FI-Infra é
  isento para pessoa física.
- **Sem vai e volta:** os testes acharam que quem seguia a recomendação recebia, na consulta seguinte, ordem de trocar
  um ativo por outro da mesma classe (ex.: vender Tesouro Selic para comprar IPCA+, vender BOVA11 para comprar DIVO11),
  com IR e custo. Agora, em cada classe, o que a pessoa tem fica no tamanho atual (até o recomendado; acima dele, tudo
  diminui na mesma proporção) e só o espaço que falta vai para o núcleo do perfil (`regras.escolher_ativos` e a trava
  `server.proteger_mantidos`, que vale também para a carteira da IA). Venda só quando a classe passa do recomendado,
  um papel passa de 10% da carteira ou a qualidade é muito ruim.
- **Rede de segurança final:** se a carteira das regras (que preserva o que a pessoa tem) reprovar numa checagem que
  bloqueia, vale o núcleo do perfil sem contar os ativos atuais, e a tela explica.
- **IA:** resposta que concentra mais de 10% num papel novo ou sai mais de 10 pontos do perfil é descartada inteira.
- **Simulador do passado** (regra 5), antes e depois, dados reais: conservador R$ 476.634 -> R$ 476.715; moderado
  R$ 525.370 -> R$ 527.103; arrojado R$ 606.015 -> R$ 611.359; mesmas quedas. A mudança veio dos testes de precipitação,
  não do resultado do passado.
- **Testes novos** em `testes/test_rigor.py`: carteiras com ativos de toda a B3 (nenhuma compra indevida), "seguiu a
  recomendação e perguntou de novo" sem ordem de venda (também com 2% de desvio) e venda só na direção certa.

## Prova rigorosa das sugestões de investimento (29/11/2026)

As carteiras e os sinais são bons de verdade ou foi sorte? Seis critérios escritos e registrados antes de rodar
(`ferramentas/prova_rigorosa.py`, commit anterior ao resultado), com dados reais de 2013 a hoje; a régua (`prova.py`) tem
testes com valores conferidos à mão (`testes/test_prova.py`). O servidor refaz a prova toda semana (`/api/prova`) e a tela
mostra cada critério em Mercado > Prova rigorosa.

| | Conservador | Moderado | Arrojado |
|---|---|---|---|
| Fora da amostra (2020-hoje), contra o CDI | 12,7% x 10,1% ao ano | 12,0% x 10,1% | 14,8% x 10,1% |
| Janelas de 5 anos vencendo o CDI | 100% | 86% | 92% |
| Janelas vencendo a melhor alternativa do perfil | (nenhuma cabe) | 92% (All Weather) | 96% (60/40) |
| Bootstrap: chance de vencer o CDI | 99% | 98% | 98% |
| Sharpe deflacionado (mínimo 95%) | 23% (falhou) | 53% (falhou) | 72% (falhou) |
| Custos 3x ainda vencem o CDI | sim | sim | sim |

Leitura honesta: a vantagem das carteiras sobre o CDI é robusta (fora da amostra, janelas, reembaralhamento e custos),
mas não dá para afirmar que a carteira escolhida em cada perfil seja melhor que as vizinhas testadas, e não só a que teve
mais sorte entre ~1.000 tentativas. Nada no modelo mudou por causa disso (seria ajustar até "ganhar no passado").

Sinais de compra e venda (73 ativos, 12 meses depois, 2.000 permutações): depois de um sinal de compra, os ativos
renderam 2,7 pontos a menos que num mês qualquer; depois de um sinal de venda, 4,96 pontos a mais (p = 0,999 e 1,0).
Os sinais foram piores que o acaso. Por isso, enquanto uma prova não comprovar vantagem (`server.sinais_comprovados`),
eles aparecem só como informação: não mudam a carteira da IA e não viram aviso de compra ou venda. Se a prova semanal
comprovar vantagem com dados novos, voltam a valer sozinhos.

## Testes rigorosos das sugestões (29/11/2026)

É dinheiro de verdade: além dos testes de cada parte, duas baterias conferem propriedades que nunca podem falhar.

`testes/test_rigor.py` (200 carteiras aleatórias e extremas por padrão; `python3 testes/test_rigor.py 1000` para mais):
pesos somam 100% e nenhum é negativo; só ativos conhecidos; divisão por classe bate com os ativos e respeita a renda fixa
mínima do perfil; nenhum papel novo acima de 10%; nenhuma checagem que bloqueia reprovada na carteira mostrada; ordens na
direção do peso recomendado, nunca vendendo mais cotas do que a pessoa tem, em cotas inteiras e com valor = cotas x preço;
reserva de emergência coberta; prazo e valor do objetivo iguais aos do texto; nenhum número inventado na tela; mesma
entrada, mesma resposta. Inclui uma IA "maliciosa" que erra de 10 jeitos na carteira e de 6 nos sinais, e uma cotação
errada (100 vezes maior) no último pregão.

`testes/test_plano_tela.js` (Node + Playwright): roda a função do plano de compra e do rebalanceamento da própria tela
em milhares de carteiras: total investido + sobra = valor informado, nada negativo, cotas inteiras, nada comprado sem
cotação, nenhuma venda maior do que a posição.

O que essas baterias acharam e foi corrigido:
- a busca do nível de risco pela meta podia deixar o conservador abaixo da renda fixa mínima (60% em vez de 70%) e
  deixar dinheiro de curto prazo com menos de 85% em renda fixa: agora respeita os dois, e dinheiro com prazo de até
  5 anos só pode ficar mais seguro; se ainda assim reprovar na auditoria, a otimização é descartada;
- a IA podia entender o objetivo errado (ex.: 5 anos quando a pessoa escreveu 20) e montar a carteira em cima disso:
  agora prazo, valor e aporte têm de estar no texto; se não estiverem, valem as regras;
- resposta da IA com pesos que não somam 100%, peso negativo, ativo inexistente ou classes erradas era corrigida em
  silêncio: agora é descartada inteira e vale a das regras, com o motivo na auditoria;
- confiança da IA fora de 0 a 100 (ex.: -30% ou 500%) aparecia na tela; decisão inválida virava "manter" com a
  confiança da resposta inválida: agora a resposta inválida é descartada;
- cotação com salto de mais de 40% no último pregão (sem dias seguintes para confirmar) era aceita: agora o app usa o
  preço anterior, não dá sinal e não gera ordem até confirmar;
- centavos sumiam do plano de compra (ex.: R$ 100 viravam R$ 99,70 nas linhas): agora toda diferença aparece na sobra.

## Versão para empresas (29/11/2026)

Para MEI, microempresa e pequena empresa (`empresa.py`, aba Empresa; troca no topo entre Pessoal e Empresa, ou em Minha
conta). Fica na mesma conta, com os dados separados das finanças pessoais. É do Premium.

- **Caixa da empresa**: saldo informado + o que foi pago e recebido; quantos dias a empresa aguenta sem vender.
- **Contas a receber e a pagar**, com os atrasados em destaque, "Recebi"/"Paguei" num toque e despesas que se repetem
  todo mês (aluguel, contador).
- **Previsão do caixa** dia a dia por 60 dias; contas atrasadas a pagar entram no dia seguinte e recebimentos atrasados
  ficam de fora (viram aviso), para a previsão não contar com dinheiro incerto.
- **Resultado do mês** (DRE pelo caixa): vendas, impostos, custos variáveis, despesas fixas, lucro e margem; retiradas
  dos sócios, aportes, empréstimos e equipamentos não entram no lucro. **Ponto de equilíbrio** pela média dos meses.
- **Impostos**: MEI (limite de R$ 81 mil por ano, proporcional no ano de abertura; avisos de 80%, de passar até 20% e de
  passar mais de 20%) e Simples Nacional (alíquota efetiva pela tabela da LC 155/2016, anexos I a V, fator R do anexo V,
  DAS estimado do mês). Os valores da lei ficam no começo de `empresa.py`.
- Lançamento por frase ("vendi 350 no pix para a Maria", "pagar 1200 de aluguel dia 10/12") e planilha para o contador.
- Não emite nota fiscal nem substitui o contador; a tela diz isso.

## Teste do app inteiro (29/11/2026)

Varredura automática de todas as abas (celular e computador, claro e escuro) e conferência das telas. Corrigido:
- teste com a sua descrição quebrava (divisão por zero) para quem começa do zero, só com aporte por mês;
- com prazo maior que o histórico, a tela dizia "meta alcançada em 0% dos períodos"; agora diz que o teste não mede a meta;
- parcelas futuras do cartão apareciam como "últimos meses" nos gastos e distorciam a média;
- saldo informado hoje ignorava o que foi lançado depois, no mesmo dia;
- "Tudo pago este mês" aparecia quando não havia conta no mês;
- tabelas largas no celular: sombra na borda indica que dá para rolar e células mais compactas em telas pequenas.

## O que nenhum outro app junta (29/11/2026)

Pesquisa de 29/11/2026 nos apps mais usados (Mobills, Organizze, Kinvo, Investidor10) e nas reclamações do Reclame Aqui:
os problemas mais comuns são saldo do app diferente do banco, sincronização que falha, suporte que não responde e IA que
promete o que não entrega. Os apps de gastos não cuidam dos investimentos; os de investimentos não cuidam dos gastos.
O que entrou para resolver isso (`copiloto.py`):

- **Previsão do saldo dia a dia** (aba Contas): parte do saldo que a pessoa informa, soma o salário no dia de costume,
  tira as contas do mês, as faturas dos cartões e a média dos gastos do dia a dia. Diz **quanto dá para gastar por dia até
  o salário** sem ficar no vermelho e avisa a data em que a conta ficaria negativa.
- **Conferência com o banco**: a pessoa digita o saldo que o banco mostra; o app diz a diferença, aponta lançamentos
  repetidos e o valor igual à diferença, e passa a contar do saldo real (resolve a queixa número um dos concorrentes).
- **Pergunte ao app** (aba Resumo e WhatsApp): perguntas como "quanto posso gastar por dia?", "tenho imposto para pagar?".
  A resposta usa só os números da pessoa; se a IA citar um número que não está nos dados dela, vale a resposta das regras
  (`checagem.py`). Funciona sem IA.
- **Planejar o imposto do mês** (`ir.planejar`, aba Meus ativos): quanto ainda dá para vender em ações sem imposto
  (isenção de R$ 20 mil), que lucro cabe nessa folga e quanto um prejuízo não realizado abateria do imposto do mês.
  Não sugere vender só por causa do imposto.

Open Finance (bancos sincronizados sozinhos) continua pendente: precisa de contrato com um agregador (Belvo, Pluggy) e
das chaves dele no Render. A documentação da Belvo não pôde ser lida desta sessão, então nada foi escrito por suposição.

## O que veio da comparação com os concorrentes (28/11/2026)

- **Imposto de renda** (`ir.py`, aba Meus ativos): apuração mês a mês das vendas de ações, ETFs, BDRs e FIIs com as regras da
  Receita (ações isentas quando as vendas do mês somam até R$ 20 mil; 15% em ações, ETFs e BDRs; 20% em FIIs e day trade;
  prejuízo guardado por tipo e abatido depois; DARF código 6015 até o último dia útil do mês seguinte; abaixo de R$ 10 fica
  para o mês seguinte). Monta a declaração anual: bens e direitos pelo custo, dividendos e rendimentos de FIIs isentos, JCP
  em tributação exclusiva. Usa a planilha da B3 e as compras e vendas registradas no app (`/api/operacoes`). Avisa que
  não substitui um contador.
- **Lançamento rápido** por frase ou voz ("gastei 52,90 no mercado ontem", "comprei TV 2400 em 10x no cartão"):
  `gastos.interpretar`, `/api/gastos/rapido`. A voz usa o reconhecimento do navegador.
- **Cartões de crédito**: fechamento, vencimento e limite; compra parcelada vira uma parcela em cada fatura
  (`gastos.adicionar_compra`, `gastos.faturas`, `/api/cartoes`).
- **WhatsApp**: a pessoa liga o número com um código de 6 dígitos ("vincular 123456") e manda os gastos como mensagem;
  o app confere a assinatura da Meta em cada mensagem e responde o que anotou. Precisa de uma conta do WhatsApp Business
  (variáveis acima).
- **Agenda de proventos** (`investimentos.agenda`): o que cada FII e ação pagou em 12 meses e a próxima data-com,
  estimada pelo costume de cada um (a tela diz que é estimativa).
- **Comparador de renda fixa** (`rendafixa.py`, aba Mercado): CDB, LCI/LCA, Tesouro Selic, prefixado e IPCA+ pelo valor
  líquido no fim do prazo (tabela regressiva de IR, isenção de LCI/LCA, custódia de 0,20% ao ano no Tesouro) e quanto
  cada um equivale em CDB % do CDI. **Vencimentos**: a pessoa informa a data de cada título e o app mostra o que vence.
- **Planilhas** (CSV para Excel e Google Planilhas): carteira, compras e vendas, imposto e gastos (`/api/exportar/{tipo}`).
- **Verificação em duas etapas** com app autenticador (TOTP, RFC 6238, em `usuarios.py`): com ela ligada, entrar com
  senha, com Google ou criar nova senha pede também o código.

Não feito, porque depende de contrato ou conta de quem publica: Open Finance (sincronizar bancos e corretoras
automaticamente, por um agregador como Pluggy ou Belvo), app nas lojas (contas de desenvolvedor Google Play e Apple),
fundos de investimento e criptomoedas. (A conta compartilhada da família veio depois: veja acima.)

## Auditoria das recomendações, planos consagrados e memória

- **Auditoria:** toda carteira recomendada (da IA ou das regras) passa por checagens objetivas antes de aparecer: soma
  100%, risco dentro do perfil, dinheiro de curto prazo em renda fixa, nenhum papel novo acima de 10%, ativos novos com
  liquidez, histórico e cotação atualizada, e a pior crise real dentro do limite do perfil. Se a carteira da IA não
  passar, o app usa a das regras e mostra o motivo. A tela "Investir" mostra cada checagem.
- **Planos consagrados (11):** 100% CDI, Portfólio Permanente (Harry Browne), All Weather (Ray Dalio), 60/40, Três
  fundos (Bogleheads), Renda e crescimento 35/65 (inspirada no Vanguard Wellesley), Golden Butterfly, Coffeehouse
  (Bill Schultheis), Carteira de Swensen (Yale), Core Four (Rick Ferri) e 100% bolsa brasileira. Adaptados com ativos
  brasileiros e testados com dados reais de 04/2011 até hoje (rebalanceamento anual, sem custos nem impostos), com o
  resultado de cada metade do período. A carteira recomendada é testada do mesmo jeito e comparada com TODOS os planos
  que cabem no perfil (maior queda dentro do limite): avisa se algum foi melhor e menos arriscado (lista todos), mostra
  a posição dela entre eles e se ela bateu o CDI nas duas metades. A tela tem um gráfico de retorno x maior queda.
  A IA recebe todos esses números e precisa comparar a carteira dela com pelo menos três planos.
- **Memória:** o app guarda as últimas recomendações de cada pessoa e as compras e vendas registradas. A IA recebe esse
  resumo e precisa explicar mudanças grandes; mudança brusca sem motivo vira aviso, e as regras mantêm o nível de
  risco anterior quando a opção nova não é claramente melhor.
- **Títulos IPCA+:** simulados pelo IMA-B 5+ do Banco Central (2005-2023) emendado com o ETF IB5M11. Os ETFs de renda
  fixa do Yahoo (IMAB11, B5P211, IRFM11, FIXA11) ficaram com o preço parado de 2023 a 2025 e são marcados como não
  confiáveis.

## Testes

`sh testes/rodar_todos.sh` roda tudo sem internet. Veja `testes/LEIAME.md`. O contexto para quem for mexer no código
(pessoa ou IA) está em `CLAUDE.md`.

## Gastos, rentabilidade e fundamentos

- **Gastos do dia a dia** (aba Contas): lançamentos à mão ou importados do extrato do banco e da fatura do cartão (OFX
  ou CSV), com categoria automática pela descrição (iFood -> Alimentação fora, Uber -> Transporte...). Quando a pessoa
  corrige uma categoria, o app aprende e aplica aos parecidos. Limite por categoria com aviso ao passar de 80% e de
  100%, comparação com o mês anterior e com a média, e gráfico dos últimos meses. Pagamento de fatura e aplicações não
  contam como gasto (a fatura é a soma das compras; aplicar é guardar). Importar o mesmo extrato duas vezes não duplica.
- **Rentabilidade e proventos** (Resumo): a carteira contra CDI, Ibovespa e IPCA em 1, 3, 6, 12 e 24 meses, com
  gráfico e "% do CDI". Sem histórico, mede a carteira de hoje; com as compras e vendas importadas da B3, mostra o
  resultado real desde a primeira compra (Dietz modificado, mês a mês). Proventos dos últimos 12 meses por mês e por
  ativo, com retorno sobre o preço pago, e a projeção dos próximos 12 meses.
- **Importar da B3** (Ativos): planilhas da Área do Investidor (Posição, Negociação e Movimentação, em Excel ou CSV),
  reconhecidas pelo nome das colunas. Soma o mesmo ativo em corretoras diferentes, lê Tesouro Direto e CDB/LCI/LCA,
  calcula o preço médio e guarda os proventos recebidos. Não duplica ao importar de novo. A planilha é descartada.
- **Fundamentos e ranking** (Ativos e Mercado): P/L, P/VP, dividend yield, ROE, margens, dívida líquida/EBITDA, payout,
  crescimento da receita, valor de mercado e liquidez, cada um com a mediana do setor e uma explicação; proventos por
  ano (10 anos), dividend yield médio de 5 anos e crescimento dos proventos. Ranking das ações e dos FIIs da lista,
  ordenável e filtrável por setor. Os balanços das ações vêm da série de demonstrativos do Yahoo Finance e o valor
  patrimonial dos FIIs, do informe mensal à CVM: preço, dividend yield, liquidez e os indicadores são calculados pelo app,
  e P/L, P/VP e valor de mercado só aparecem quando duas contas independentes batem.

## Regras de gestão de risco

Valem com ou sem IA (e a IA recebe as mesmas regras e só os ativos que passam nelas):

- **Dados limpos:** cotações erradas do Yahoo são corrigidas antes de qualquer conta. Um salto de mais de 40% num dia que
  se desfaz em até 10 pregões sai da série; um salto de mais de 90% para baixo ou de 400% para cima num único dia é
  tratado como desdobramento ou grupamento não ajustado. Quedas reais, mesmo grandes, ficam.
- **Liquidez:** ativo novo só entra se negociar ao menos R$ 10 milhões por dia (ações) ou R$ 2 milhões (FIIs), pela
  mediana de 3 meses. Os que a pessoa já tem não são vendidos por isso, mas recebem alerta.
- **Histórico mínimo:** ativo novo precisa de 3 anos na bolsa.
- **Peso pelo risco:** nenhum papel individual passa de 10% da carteira; no máximo um novo por setor; quem oscila mais
  que o normal da classe (30% ao ano em ações, 15% em FIIs) entra com peso proporcionalmente menor (até a metade).
  Alerta quando ações e FIIs de um mesmo setor somam mais de 25% da carteira.
- **Armadilha de dividendos:** dividend yield muito acima do normal, ou alto porque o preço despencou, recebe aviso de
  que pode não se repetir. É só aviso: no teste com o passado, penalizar esses casos na escolha não melhorou o resultado.
- **Sem migalhas:** ativo novo que ficaria com menos de 1,5% da carteira vai para a renda fixa.

## Primeira conta

A primeira conta criada herda a carteira salva na época em que o app tinha uma senha única. Ativos que estavam só no
navegador de um aparelho são oferecidos para a pessoa que entrar nele (ela confirma se são dela).

## Quanto o app acerta

Nenhuma ferramenta acerta o mercado sempre. O app mede os próprios acertos e mostra o resultado na aba Mercado:

- **Teste com o passado:** as regras de indicadores são aplicadas no início de cada mês dos últimos 20 anos, só com os
  dados de cada data, e o resultado é medido 3, 6 e 12 meses depois contra o CDI (série 4391 do Banco Central). Um sinal
  de compra acerta quando o ativo rende mais que o CDI; um de venda, quando rende menos. A "taxa base" mostra com que
  frequência o ativo bate o CDI sem sinal nenhum. A IA não entra nesse teste, porque ela já sabe o que aconteceu depois.
- **Teste da escolha de ações e FIIs:** a regra que escolhe os complementos da carteira (retorno de 3 anos acima do CDI
  por unidade de risco, um papel por setor) é aplicada no fim de cada mês do passado e comparada com comprar todos os
  papéis da lista em partes iguais. Com os dados de novembro de 2026: nas ações, as escolhidas ganharam da lista em 55%
  dos meses, +2,3 p.p. ao ano em média (vantagem maior até 2014 do que depois); nos FIIs, escolher não ajudou. Por isso
  ações e FIIs individuais são só complemento (até 10% cada) e o núcleo fica em ETFs e fundos amplos. A lista só tem
  quem existe hoje (viés de sobrevivência), então a comparação justa é escolhidos x lista toda, não x Ibovespa.
- **Histórico real:** cada sinal de compra ou venda (da IA e das regras) é guardado com data e preço e conferido depois
  de 3, 6 e 12 meses, separado por quem deu o sinal: IA, regras ou as duas juntas.
- **Segunda opinião:** toda análise da IA é comparada com a das regras. Quando discordam, o app mostra "opiniões
  divergentes, confiança baixa" e não manda aviso de compra ou venda; o aviso só sai quando as duas concordam.
- **Checagem dos números:** cada número citado num texto da IA precisa existir nos dados que o app calculou ou recebeu.
  Se não existir, o texto é trocado pela explicação das regras, e a tela diz quantos textos foram conferidos e trocados.
