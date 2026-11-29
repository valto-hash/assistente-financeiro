# Treinar o Lumen com você (grátis)

O Lumen melhora de três jeitos. Os dois primeiros funcionam sozinhos e já estão ligados.

1. **Na hora, pelas suas avaliações.** Marque 👎 numa resposta e diga o que estava errado (ex.: "respostas mais
   curtas", "não use termos em inglês"). Isso vira uma regra que o Lumen segue em todas as conversas (aparece em
   Ajustes → Memória, onde você pode apagar).
2. **Habilidades.** Guias de como fazer bem cada tipo de tarefa (programar, pesquisar, finanças, escrever...).
   Você pode criar os seus em Ajustes → Habilidades.
3. **Treino de verdade (opcional).** As respostas que você marca com 👍 viram exemplos para ajustar o próprio modelo
   ao seu jeito. Veja abaixo.

## Treino no Google Colab (grátis)

Siga o passo a passo no começo de `treinar_colab.py`. Resumo: baixe os exemplos em Ajustes → Treinar, rode o script
num notebook do Colab com GPU T4 gratuita e importe o resultado no Ollama com `ollama create`.

### O que esperar (com honestidade)

- O treino ajusta **estilo e formato**: tom, tamanho das respostas, jeito de organizar, termos que você prefere.
  Ele **não** torna o modelo muito mais inteligente. Para isso, o que funciona é um modelo maior.
- Precisa de pelo menos uns **50 a 100 exemplos bons**. Com poucos, quase não muda, ou piora.
- Compare o modelo treinado com o original nas mesmas perguntas antes de trocar de vez.
- O Colab grátis tem limite de uso por dia e pode desconectar. Um treino pequeno leva de 10 a 40 minutos.
- O script segue os exemplos oficiais do Unsloth, mas **não foi testado** onde o Lumen foi feito (não havia placa de
  vídeo). Se algo mudou na biblioteca, use o notebook oficial do Unsloth para Qwen3 e só troque os dados pelo seu
  `lumen_treino.jsonl`.
- Se o modelo treinado perder o suporte a ferramentas no Ollama, o Lumen percebe e passa a usar as ferramentas
  pelo modo de texto automaticamente.

### Por que não dá para "copiar" o Claude

O conhecimento do Claude está nos pesos dele, que não são públicos, e os termos de uso da Anthropic não permitem usar
as respostas do Claude para treinar outro modelo de IA. Por isso os exemplos de treino vêm só das **suas** conversas
com o Lumen (feitas por modelos abertos), avaliadas por você.
