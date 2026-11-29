# Lumen: sua inteligência artificial pessoal

O Lumen é uma IA que roda **no seu computador**. Ele não usa chave de nenhuma empresa de IA e não manda suas conversas
para ninguém. A personalidade é a de uma mente sintética calma, lógica e gentil, que pensa antes de responder, é
honesta quando não sabe e trabalha a sério no que você pede.

## O que ele faz

- **Conversa** numa tela no estilo dos grandes assistentes: conversas na lateral, busca, fixar, renomear, apagar,
  baixar a conversa, editar a pergunta, responder de novo, copiar, tema claro e escuro, e funciona no celular.
- **Pensa antes de responder** com modelos que raciocinam (qwen3, deepseek-r1). O raciocínio aparece em "Pensamento".
- **Usa ferramentas sozinho**: pesquisa na web (DuckDuckGo, sem chave), lê páginas e PDFs da internet, faz contas
  exatas, sabe a data e a hora e, se você ligar, roda código Python.
- **Lembra de você** entre conversas (Ajustes → Memória). Você vê e apaga tudo.
- **Lê seus documentos**: anexe PDF, texto, código ou CSV na conversa, ou mande para a base de conhecimento.
- **Vê imagens** com modelos que entendem imagens (ex.: gemma3).
- **Fala e ouve**: ditado por voz, leitura das respostas em voz alta e **modo conversa** (botão de ondas no topo):
  você fala, ele responde falando e volta a ouvir, sem usar as mãos.
- **Conecta com seus outros projetos** por uma API no formato da OpenAI, protegida pela **sua** chave.

## Sendo honesto sobre os limites

- **Ele não é melhor que o Claude, o ChatGPT ou o Gemini.** Esses modelos custam bilhões para treinar e rodam em
  supercomputadores. O Lumen usa modelos abertos (Qwen, Llama, Gemma, DeepSeek...), que são bons e melhoram rápido,
  mas ficam abaixo em raciocínio difícil, código longo e conhecimento geral.
- **A qualidade depende do seu computador.** Mais memória e uma placa de vídeo permitem modelos maiores e melhores.
  Num teste, um modelo pequeno (3B, sem placa de vídeo) não chamou a calculadora e errou uma conta de juros de cabeça.
  Modelos maiores usam as ferramentas com muito mais frequência. Use o maior modelo que seu computador aguentar.
- **Ele faz o que você pede**, mas pode errar. Confira informações importantes, principalmente números e dinheiro.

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
  suas memórias pessoais.
- Documentação interativa: http://127.0.0.1:7860/v1/docs

## Mudar nome e personalidade

- Nome: `LUMEN_NOME=Outro Nome` no `.env`.
- Personalidade: edite o texto em `persona.py`. Para ajustes rápidos, use Ajustes → Geral → Instruções personalizadas.

## Privacidade e segurança

- Conversas, memórias, documentos e a chave ficam em `~/.lumen` (no Windows, `C:\Users\SEU_USUARIO\.lumen`).
- Só sai do computador: o texto das pesquisas na web (para o DuckDuckGo) e as páginas que ele abre. Dá para desligar
  em Ajustes → Ferramentas.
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

## Para quem for mexer no código

| Arquivo | Papel |
|---|---|
| `app.py` | Servidor: tela, API interna e API no formato da OpenAI |
| `agente.py` | Ciclo de pensamento: conversa com o modelo, roda ferramentas, repete até ter a resposta |
| `motor.py` | Conexão com o Ollama ou com servidores no formato da OpenAI, com texto em tempo real |
| `ferramentas.py` | Busca na web, leitura de páginas, contas, memória, documentos e código |
| `persona.py` | Personalidade e instruções do sistema |
| `banco.py` | SQLite: conversas, memórias, documentos (busca por texto) e ajustes |
| `config.py` | Variáveis de ambiente e modelos sugeridos |
| `static/` | Tela (HTML, CSS e JavaScript puros, sem bibliotecas externas; funciona offline) |

Testes (sem internet e sem modelo de verdade; o Ollama e a web são simulados):

```
pip install -r requirements.txt pytest
python -m pytest testes -q
```
