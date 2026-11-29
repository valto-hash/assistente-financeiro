# Lumen: sua inteligência artificial pessoal

O Lumen é uma IA que roda **no seu computador**. Ele não usa chave de nenhuma empresa de IA e não manda suas conversas
para ninguém. A personalidade é a de uma mente sintética calma, lógica e gentil, que pensa antes de responder, é
honesta quando não sabe e trabalha a sério no que você pede.

## O que ele faz

- **Conversa** numa tela no estilo dos grandes assistentes: conversas na lateral, busca, fixar, renomear, apagar,
  baixar a conversa, editar a pergunta, responder de novo, copiar, tema claro e escuro, e funciona no celular.
- **Pensa antes de responder** com modelos que raciocinam (qwen3, deepseek-r1). O raciocínio aparece em "Pensamento".
- **Usa ferramentas sozinho**: pesquisa na web (DuckDuckGo, sem chave), pesquisa completa que já lê as melhores páginas,
  lê páginas e PDFs, faz contas exatas, sabe a data e a hora e, se você ligar, roda código Python. Roda várias
  ferramentas ao mesmo tempo.
- **Funciona com qualquer modelo**: quem não sabe chamar ferramentas usa um modo por texto, que entende até os erros de
  formato comuns de modelos pequenos.
- **Lembra de você** entre conversas e **aprende sozinho** quando você conta algo sobre si (nunca senhas, documentos ou
  cartões). Procura em conversas antigas quando você cita algo que já falaram. Você vê e apaga tudo em Ajustes → Memória.
- **Não esquece o começo de conversas longas**: quando a conversa não cabe mais, ele resume o início em vez de descartar.
- **Escolhe o modelo certo**: imagem vai para um modelo que enxerga; títulos e memória usam um modelo menor e rápido.
- **Cuida do seu computador** (se você ligar): acha, lê e organiza arquivos, abre programas e sites, roda comandos,
  mostra notificações e informações do sistema. Toda ação que muda algo pede sua aprovação com um clique.
- **Lembretes e tarefas agendadas**: "me lembre sexta às 10h", "todo dia útil às 8h me mande as notícias". Na hora,
  avisa no computador, na tela e no celular.
- **No celular**: pelo Telegram de qualquer lugar (conversa, fotos, PDFs, lembretes e aprovações com um toque), pela
  Siri ou pelo Google Assistente com um atalho, ou pela própria tela no navegador.
- **Lê seus documentos**: anexe PDF, texto, código ou CSV na conversa, ou mande para a base de conhecimento.
- **Vê imagens** com modelos que entendem imagens (ex.: gemma3).
- **Fala e ouve**: ditado por voz, leitura das respostas em voz alta e **modo conversa** (botão de ondas no topo):
  você fala, ele responde falando e volta a ouvir, sem usar as mãos.
- **Conecta com seus outros projetos** por uma API no formato da OpenAI, protegida pela **sua** chave.
- **Habilidades**: guias de como fazer bem cada tipo de tarefa (programar, pesquisar, finanças, escrever, estudar,
  planejar, analisar dados, cuidar do computador, saúde, decisões). Ele lê o guia certo sozinho; você cria os seus.
- **Aprende com você**: 👎 com um comentário vira uma regra na hora; 👍 vira exemplo para treinar o modelo (grátis).
- **Modo economia** para não esquentar o computador, e **modo servidor** para rodar num computador velho de casa.

## Sendo honesto sobre os limites

- **Ele não é melhor que o Claude, o ChatGPT ou o Gemini.** Esses modelos custam bilhões para treinar e rodam em
  supercomputadores. O Lumen usa modelos abertos (Qwen, Llama, Gemma, DeepSeek...), que são bons e melhoram rápido,
  mas ficam abaixo em raciocínio difícil, código longo e conhecimento geral.
- **A qualidade depende do seu computador.** Mais memória e uma placa de vídeo permitem modelos maiores e melhores.
  Num teste, um modelo pequeno (3B, sem placa de vídeo) não chamou a calculadora e errou uma conta de juros de cabeça.
  Modelos maiores usam as ferramentas com muito mais frequência. Use o maior modelo que seu computador aguentar.
- **Ele faz o que você pede**, mas pode errar. Confira informações importantes, principalmente números e dinheiro.
- Nos testes com o modelo pequeno, o modo de ferramentas por texto fez ele usar a calculadora e acertar a conta de
  juros, e achar e ler um arquivo do computador. Mas em outra tentativa ele chutou a pasta errada. Com o modelo
  recomendado (qwen3:8b ou maior), as ferramentas são chamadas pelo jeito nativo, que é bem mais confiável.

## Instalar (uns 10 minutos)

1. **Instale o Ollama** (grátis), que é quem roda os modelos: https://ollama.com/download. Abra-o depois de instalar.
2. **Instale o Python 3.10 ou mais novo**, se ainda não tiver: https://www.python.org/downloads/
   (no Windows, marque "Add Python to PATH").
3. **Abra o Lumen**:
   - Windows: dê dois cliques em `iniciar.bat`.
   - Mac ou Linux: no terminal, dentro desta pasta, rode `sh iniciar.sh`.

O navegador abre em http://127.0.0.1:7860. Na primeira vez, clique em **Baixar** no modelo recomendado para o seu
computador. Pronto.

### Qual modelo escolher

| Memória do computador | Modelo | Observação |
|---|---|---|
| 8 GB | `qwen3:4b` | Leve. Usa ferramentas. |
| 16 GB | `qwen3:8b` | O melhor equilíbrio para a maioria. |
| 24 a 32 GB ou placa de vídeo com 12 GB+ | `qwen3:14b` ou `qwen3:30b` | Bem mais inteligente. |
| 48 GB+ ou placa de vídeo com 24 GB+ | `qwen3:32b` | O mais forte da lista. |
| Para entender imagens | `gemma3:12b` | Vê fotos e prints, mas não usa ferramentas. |

Qualquer modelo do catálogo do Ollama (https://ollama.com/search) pode ser baixado em Ajustes → Modelos → "Outro
modelo". Modelos novos saem o tempo todo: quando sair um melhor, é só baixar e escolher no topo da tela.

## Sem gastar nada e sem "fritar" o computador

Rodar IA esquenta o computador e deixa ele lento enquanto responde. Ele não estraga por isso: os computadores reduzem
a velocidade sozinhos quando esquentam. Mas dá para evitar o incômodo. Três caminhos gratuitos:

1. **Modo economia** (Ajustes → Geral → Uso do computador): usa metade ou um quarto do processador e tira o modelo da
   memória logo depois de responder. Junte com um modelo menor (`qwen3:4b`). Respostas um pouco mais lentas, computador
   frio e livre.
2. **Um computador velho em casa como servidor** (o melhor): o Lumen e o modelo rodam nele, ligado o tempo todo; o seu
   computador principal fica leve. Pelo celular, você usa de qualquer lugar pelo Telegram, e os lembretes funcionam
   mesmo com o computador principal desligado. Veja "Modo servidor" abaixo.
3. **Oracle Cloud "Always Free"** (por sua conta e risco): a Oracle oferece máquinas grátis com processador ARM, sem
   placa de vídeo. Mas há relatos em 2026 de que o limite grátis caiu pela metade (não confirmado pela Oracle), o
   cadastro pede cartão de crédito para verificação, e a Oracle pode recuperar máquinas grátis que passam dias com
   uso baixo de processador, o que é o caso de um servidor de IA parado. Sem placa de vídeo, fica lento.

Servidores com placa de vídeo custam dinheiro (em 2026, algo como US$ 0,30 a 0,90 por hora, ou uns € 230 por mês num
servidor dedicado), por isso não entram aqui.

## Modo servidor (um computador velho em casa)

No computador que vai ficar ligado (Linux Ubuntu ou Debian; com 16 GB de memória já roda bem o `qwen3:8b`; com placa
de vídeo NVIDIA, muito mais rápido):

```
cd lumen/servidor
sh instalar.sh
```

Ele instala o Docker se precisar, usa a placa de vídeo se houver, cria a sua chave, baixa o modelo e mostra o endereço.
Testado aqui com Docker e o Ollama de verdade: a conversa, as ferramentas e a ponte funcionaram.

**A ponte** deixa o Lumen do servidor cuidar do seu computador principal (achar arquivos, abrir programas,
notificações), sem pesar nele. No computador principal, dentro da pasta `lumen`:

```
python ponte.py --servidor http://IP-DO-SERVIDOR:7860 --chave SUA_CHAVE
```

No Windows, edite as duas linhas de `iniciar-ponte.bat` e dê dois cliques. A ponte só usa o Python, sem instalar
nada, e não abre nenhuma porta no seu computador: é ela que busca os pedidos. As pastas permitidas
(`--pastas ~/Documentos,~/Downloads`) e o modo `--somente-leitura` são decididos no seu computador, não no servidor.
As ações que mudam algo continuam pedindo sua aprovação (na tela ou no Telegram), e pedidos com mais de 90 segundos
são ignorados.

Se o computador velho for Windows: em vez do Docker, rode `iniciar.bat` nele com um `.env` contendo
`LUMEN_HOST=0.0.0.0`, `LUMEN_COMPUTADOR=ponte` e `LUMEN_EXIGIR_CHAVE=1`.

### Sem Ollama

Funciona com qualquer programa local que imite a API da OpenAI, como LM Studio, llama.cpp ou vLLM. Crie um arquivo
`.env` (veja `.env.exemplo`) com:

```
LUMEN_MOTOR=openai
LUMEN_MOTOR_URL=http://127.0.0.1:1234/v1
```

### Em um servidor (Docker)

`docker compose up -d` sobe o Ollama e o Lumen juntos. Como ele fica acessível pela rede, toda chamada exige a chave
(o arquivo `chave_api.txt` no volume `lumen`).

## Usar no celular

Coloque `LUMEN_HOST=0.0.0.0` no `.env`, reinicie e abra `http://IP-DO-COMPUTADOR:7860` no celular (mesma rede
Wi-Fi). A tela pede a chave uma vez. No celular, use "Adicionar à tela inicial" para virar um app.

## Assistente do computador

Ligue em Ajustes → Computador. A partir daí você pode pedir coisas como:

- "Quanto espaço livre eu tenho? E a bateria?"
- "Ache o contrato de aluguel e me diga quando vence."
- "Organize os PDFs da pasta Downloads numa pasta chamada PDFs."
- "Abra o Spotify" ou "abra o site do meu banco".
- "Crie um arquivo notas.md na Área de Trabalho com a lista do mercado."

Como fica seguro:

- Ler e procurar acontece direto. **Escrever, mover, criar pasta, abrir e rodar comandos pedem aprovação**: aparece um
  cartão mostrando exatamente o que vai ser feito, com Aprovar, Sempre permitir e Negar. Pelo Telegram, chegam os
  mesmos botões.
- Ele só mexe nas pastas permitidas (padrão: sua pasta pessoal). Pastas de senhas e chaves (.ssh, perfis de
  navegador, a pasta do Lumen) são sempre bloqueadas.
- Ele não tem ferramenta de apagar. Para apagar, ele precisaria rodar um comando, e comando sempre pede aprovação.
- Texto que vem da internet e de arquivos é marcado como "informação, não ordem", para dificultar que uma página
  tente enganá-lo.
- Tarefas agendadas rodam sem ninguém olhando, então nelas as ações que pedem aprovação são negadas automaticamente.
- O "modo autônomo" (agir sem perguntar) existe, mas vem desligado e pede confirmação para ligar.

## No celular

### Telegram (o mais completo)

Funciona de qualquer lugar e **não abre seu computador para a internet**: é o Lumen que busca as mensagens no Telegram.

1. No Telegram, fale com o **@BotFather**, mande `/newbot` e escolha um nome. Ele te dá um token.
2. Em Ajustes → Celular, cole o token e clique em Conectar.
3. Abra o seu bot e mande o código de 6 números que aparece na tela (vale 15 minutos).

Pronto: converse, mande fotos e PDFs, receba os lembretes e aprove ações do computador com um toque. Só os celulares
pareados conseguem falar com ele. As mensagens passam pelos servidores do Telegram. Áudio ainda não é entendido: use
o ditado do teclado do celular.

### Siri ou Google Assistente

O endereço `/api/atalho` recebe `{"texto": "sua pergunta"}` (com o cabeçalho `Authorization: Bearer SUA_CHAVE`) e
devolve `{"resposta": "..."}`. Monte um atalho no app **Atalhos** do iPhone (ditar texto → obter conteúdo de URL →
falar a resposta) ou no app **HTTP Shortcuts** do Android. Ajustes → Celular tem o passo a passo. O celular precisa
alcançar o computador: na mesma rede Wi-Fi ou, de qualquer lugar, pelo **Tailscale** (grátis).

### A tela no navegador do celular

Veja "Usar no celular" abaixo. Para usar o microfone no celular, o navegador exige HTTPS: com o Tailscale, rode
`tailscale serve 7860` e abra o endereço `https://` que ele mostrar.

## Lembretes e tarefas

Peça na conversa ("me lembre de pagar o boleto dia 5 às 10h", "todo dia útil às 8h me mande a previsão do tempo") ou
crie em Ajustes → Lembretes. Há dois tipos: **aviso** (só lembra) e **tarefa** (o Lumen faz o pedido na hora e manda o
resultado). Repetições: todo dia, dias úteis, toda semana, todo mês. Os avisos aparecem como notificação do sistema,
na tela aberta e no Telegram. Se o computador estava desligado, o lembrete dispara quando ele voltar.

## Conectar seus outros projetos

O Lumen responde no mesmo formato da OpenAI. Qualquer biblioteca que fala com a OpenAI fala com ele: troque o endereço
e use a sua chave (Ajustes → Conectar projetos mostra a chave e exemplos prontos).

```python
from openai import OpenAI  # pip install openai

lumen = OpenAI(base_url="http://127.0.0.1:7860/v1", api_key="SUA_CHAVE_DO_LUMEN")
r = lumen.chat.completions.create(model="lumen", messages=[{"role": "user", "content": "Olá!"}])
print(r.choices[0].message.content)
```

Sem instalar nada: `exemplos/conectar.py` usa só o Python padrão.

- `model`: `"lumen"` usa o modelo escolhido na tela; ou passe o nome de um modelo instalado.
- `stream: true` funciona igual à OpenAI.
- Se o seu projeto mandar as próprias `tools`, o Lumen devolve as chamadas para o seu projeto executar (como a OpenAI).
- Sem `tools`, ele usa as ferramentas dele. Opções extras no corpo do pedido:
  `"lumen": {"ferramentas": true, "web": true, "persona": true, "memoria": false, "pensar": false}`.
  Pela API, ele não grava memórias, a menos que você peça (`"memoria": true`), para um projeto não misturar dados nas
  suas memórias pessoais. Pela API ele também nunca controla o computador nem cria lembretes.
- Documentação interativa: http://127.0.0.1:7860/v1/docs

## Claude Code oficial com a sua IA

O Claude Code (o programa oficial da Anthropic) pode trabalhar com o seu Lumen no lugar do Claude, **sem chave da
Anthropic**. Isso usa um recurso oficial do Ollama (versão 0.14 ou mais nova), e o Lumen fica no meio para conferir a
sua chave e escolher o modelo. Assim funciona também com o Lumen online.

1. Instale o Claude Code uma vez: `npm install -g @anthropic-ai/claude-code`.
2. Deixe o contexto do Ollama em 32768 (no app do Ollama: Settings → Context length; no modo servidor já vem assim).
3. Dentro da pasta do seu projeto, rode `sh /caminho/do/lumen/claude-code-lumen.sh` (no Windows: edite e rode
   `claude-code-lumen.bat`). Para usar um Lumen em outro computador ou online, defina `LUMEN_URL` e `LUMEN_CHAVE_API`.

Testado aqui: o Claude Code oficial (versão 2.1.332) conversou e leu arquivos do projeto através do Lumen, com o
Ollama de verdade. **Mas a inteligência continua sendo a do seu modelo**: no teste, o modelo pequeno de 3B leu uma
função chamada `dobro` que multiplica por 3 e respondeu que ela "duplica". O Claude Code organiza o trabalho; não deixa
o modelo tão bom quanto o Claude. Com modelo grande (como `qwen3-coder:30b`) o resultado é bem melhor, e cada resposta
leva minutos sem placa de vídeo, porque as instruções do Claude Code são longas.

O repositório com o "código vazado do Claude Code" não é usado aqui: aquele código é da Anthropic e não tem licença
para ser copiado. O caminho acima usa o programa oficial, do jeito que o próprio Ollama documenta.

## Online de graça (Tailscale Funnel)

Para o Lumen abrir de qualquer lugar pela internet, com HTTPS, sem pagar servidor: deixe ligado um computador de casa
com o Lumen (veja "Modo servidor") e rode nele `sh servidor/online.sh`. O script instala o Tailscale (grátis para uso
pessoal; o Funnel ainda está em fase beta), pede para você entrar na sua conta e publica o Lumen num endereço
`https://NOME.ts.net`.

- Online, **toda entrada pede a chave**. Pedidos que chegam por túnel nunca são tratados como "do próprio
  computador", e quem erra a chave 30 vezes em 10 minutos fica bloqueado por um tempo.
- Com HTTPS, o microfone funciona no celular, dá para instalar como app e o atalho da Siri funciona fora de casa.
- O Telegram continua funcionando sem nada disso.
- O `online.sh` não pôde ser testado aqui (precisa da sua conta do Tailscale).

## Modo programador (projetos de código)

Clique em **Projeto** no topo da tela e informe a pasta de um projeto de código. Nessa conversa, o Lumen trabalha
como um assistente de programação:

- Lê as instruções do projeto, se houver um arquivo `LUMEN.md`, `AGENTS.md` ou `CLAUDE.md` na raiz, e olha a lista
  de arquivos.
- Procura no código (`buscar_texto`, como o grep), lê os arquivos com números de linha e monta um **plano** com os
  passos, que aparece na tela e é atualizado ao vivo.
- **Edita trechos exatos** dos arquivos. Antes de cada edição, você vê o que sai (em vermelho) e o que entra (em verde)
  e aprova. Se o trecho não existir ou aparecer mais de uma vez, nada é mudado, e ele recebe as linhas reais do arquivo
  para tentar de novo.
- **Roda os testes e o programa** dentro da pasta do projeto (com sua aprovação) e corrige até passar, sem dizer que
  funcionou sem ter rodado.
- Não deixa o modelo repetir a mesma ação em círculo: na terceira vez igual, ele é obrigado a mudar de abordagem.

Para programar, o modelo faz muita diferença: o melhor da lista para isso é o `qwen3-coder:30b` (com 24 GB de memória
ou placa de vídeo boa); o `qwen3:8b` dá conta de tarefas simples. Num teste aqui, o modelo pequeno de 3B achou e
corrigiu um defeito e rodou o teste com sucesso, mas só na terceira tentativa: nas duas primeiras, ele se confundiu.

Esse modo foi escrito do zero para o Lumen. Ele não usa código do Claude Code.

## Habilidades

Em Ajustes → Habilidades estão os guias que vêm com o Lumen: programação, pesquisa, finanças (Brasil), escrita,
estudos, planejamento, dados, computador, saúde e decisões. Quando a sua mensagem fala do assunto, o guia entra nas
instruções antes de ele responder; ele também pode consultar qualquer guia sozinho. Crie os seus (ex.: "relatório do
trabalho") ou personalize um do Lumen: a sua versão passa a valer. Ficam em `~/.lumen/habilidades/`.

## Treinar com você

- 👎 numa resposta, com um comentário ("respostas mais curtas"), vira uma regra que ele segue na hora (aparece em
  Memória).
- 👍 marca a resposta como exemplo. Com uns 50 a 100 exemplos, dá para ajustar o próprio modelo ao seu jeito, de graça,
  no Google Colab: veja `treino/LEIAME.md`. Isso ajusta estilo e formato, não torna o modelo muito mais inteligente.
- Não dá para "copiar" o Claude para dentro do Lumen: o conhecimento dele está em pesos que não são públicos, e os
  termos de uso da Anthropic não permitem usar as respostas do Claude para treinar outro modelo. O que eu pude fazer foi
  escrever as instruções, a personalidade e as habilidades, que guiam o modelo aberto.

## Mudar nome e personalidade

- Nome: `LUMEN_NOME=Outro Nome` no `.env`.
- Personalidade: edite o texto em `persona.py`. Para ajustes rápidos, use Ajustes → Geral → Instruções personalizadas.

## Privacidade e segurança

- Conversas, memórias, documentos e a chave ficam em `~/.lumen` (no Windows, `C:\Users\SEU_USUARIO\.lumen`).
- Só sai do computador: o texto das pesquisas na web (para o DuckDuckGo), as páginas que ele abre e, se você ligar o
  Telegram, as conversas feitas por lá. Dá para desligar em Ajustes.
- O token do Telegram fica só no banco local e nunca volta para a tela.
- O reconhecimento de voz do Chrome e do Edge usa o servidor do Google ou da Microsoft. A leitura em voz alta é local.
- Por padrão, a tela só abre no próprio computador. De fora, exige a chave.
- A ferramenta de leitura de páginas não abre endereços da sua rede interna (roteador, outros serviços do computador).
- Rodar código vem desligado. Ligado, o código roda com as suas permissões: um texto malicioso de uma página da web pode
  tentar enganar o modelo. Ligue só quando for usar.

## Problemas comuns

- **"Não consegui falar com o Ollama"**: abra o Ollama (ícone perto do relógio) e clique em "Já instalei, tentar de novo".
- **Muito lento**: use um modelo menor ou desligue "Pensar antes de responder" em Ajustes → Geral.
- **Não pesquisa na web**: o modelo precisa saber usar ferramentas (qwen3, llama3.1, qwen2.5). Modelos que não sabem
  mostram um aviso na conversa.
- **Microfone não funciona**: use Chrome ou Edge e permita o microfone. O Firefox não tem reconhecimento de voz.
  No celular, o microfone só funciona com HTTPS (veja Tailscale acima).
- **Telegram não responde**: veja o aviso em Ajustes → Celular. O computador precisa estar ligado com o Lumen aberto.

## Para quem for mexer no código

| Arquivo | Papel |
|---|---|
| `app.py` | Servidor: tela, API interna e API no formato da OpenAI |
| `nucleo.py` | O cérebro compartilhado: escolhe modelos, monta instruções, resume conversas, aprende, aprovações e avisos |
| `agente.py` | Ciclo de pensamento: ferramentas nativas ou por texto, em paralelo, repete até ter a resposta |
| `computador.py` | Arquivos, programas, comandos, informações do sistema e notificações, com pastas protegidas |
| `lembretes.py` | Datas em português, repetições e o agendador |
| `telegram.py` | O bot do Telegram: pareamento, conversa, fotos, PDFs, aprovações por botão e avisos |
| `habilidades.py`, `habilidades/` | Os guias de cada tipo de tarefa e como são escolhidos |
| `ponte.py` | Programa leve que liga o seu computador a um Lumen que roda em outra máquina |
| `servidor/` | Instalação em um computador de casa com Docker (`instalar.sh`) e publicação na internet (`online.sh`) |
| `claude-code-lumen.sh`, `.bat` | Abrem o Claude Code oficial usando a sua IA pelo Lumen |
| `treino/` | Guia e script para treinar o modelo com as suas avaliações no Colab grátis |
| `motor.py` | Conexão com o Ollama ou com servidores no formato da OpenAI, com texto em tempo real |
| `ferramentas.py` | Definição e execução de todas as ferramentas, e quais pedem aprovação |
| `persona.py` | Personalidade e instruções do sistema |
| `banco.py` | SQLite: conversas, memórias, documentos (busca por texto) e ajustes |
| `config.py` | Variáveis de ambiente e modelos sugeridos |
| `static/` | Tela (HTML, CSS e JavaScript puros, sem bibliotecas externas; funciona offline) |

Testes (sem internet e sem modelo de verdade; o Ollama e a web são simulados):

```
pip install -r requirements.txt pytest
python -m pytest testes -q
```
