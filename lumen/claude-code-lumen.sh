#!/bin/sh
# Abre o Claude Code OFICIAL (da Anthropic) usando a SUA IA, pelo Lumen. Não precisa de chave da Anthropic.
# Instale o Claude Code uma vez:  npm install -g @anthropic-ai/claude-code
# Uso, dentro da pasta do seu projeto:  sh /caminho/para/lumen/claude-code-lumen.sh
LUMEN_URL=${LUMEN_URL:-http://127.0.0.1:7860}
CHAVE=${LUMEN_CHAVE_API:-$(cat "$HOME/.lumen/chave_api.txt" 2>/dev/null)}
[ -z "$CHAVE" ] && { echo "Não achei a chave do Lumen. Defina LUMEN_CHAVE_API ou abra o Lumen uma vez neste computador."; exit 1; }
command -v claude >/dev/null 2>&1 || { echo "Instale o Claude Code oficial: npm install -g @anthropic-ai/claude-code"; exit 1; }
unset CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX ANTHROPIC_API_KEY
export ANTHROPIC_BASE_URL="$LUMEN_URL" ANTHROPIC_AUTH_TOKEN="$CHAVE"
export CLAUDE_CODE_MAX_CONTEXT_TOKENS=${CONTEXTO:-32768}   # igual ao OLLAMA_CONTEXT_LENGTH do Ollama
export ANTHROPIC_DEFAULT_HAIKU_MODEL=lumen-rapido          # tarefas pequenas num modelo leve (o Lumen escolhe qual)
export DISABLE_TELEMETRY=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
exec claude --model "${MODELO:-lumen}" "$@"
