@echo off
rem Abre o Claude Code OFICIAL (da Anthropic) usando a SUA IA, pelo Lumen. Não precisa de chave da Anthropic.
rem Instale o Claude Code uma vez:  npm install -g @anthropic-ai/claude-code
rem Se o Lumen estiver em outro computador ou online, troque o endereço abaixo e cole a chave.
set LUMEN_URL=http://127.0.0.1:7860
set CHAVE=
if "%CHAVE%"=="" if exist "%USERPROFILE%\.lumen\chave_api.txt" set /p CHAVE=<"%USERPROFILE%\.lumen\chave_api.txt"
set CLAUDE_CODE_USE_BEDROCK=
set CLAUDE_CODE_USE_VERTEX=
set ANTHROPIC_API_KEY=
set ANTHROPIC_BASE_URL=%LUMEN_URL%
set ANTHROPIC_AUTH_TOKEN=%CHAVE%
set CLAUDE_CODE_MAX_CONTEXT_TOKENS=32768
set ANTHROPIC_DEFAULT_HAIKU_MODEL=lumen-rapido
set DISABLE_TELEMETRY=1
set CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
claude --model lumen %*
