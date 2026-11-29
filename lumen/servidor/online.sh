#!/bin/sh
# Coloca o Lumen deste computador na internet, com HTTPS, de graça, pelo Tailscale Funnel.
# Rode depois do instalar.sh (ou com o Lumen já aberto na porta 7860).
# Resultado: um endereço https://NOME.SEU-TAILNET.ts.net que abre de qualquer lugar (celular, outro computador).
set -e
cd "$(dirname "$0")"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
PORTA=${LUMEN_PORTA:-7860}
if [ -f .env ] && ! grep -q '^LUMEN_EXIGIR_CHAVE=1' .env; then
  echo "LUMEN_EXIGIR_CHAVE=1" >> .env   # online, toda entrada pede a chave
fi
if ! command -v tailscale >/dev/null 2>&1; then
  echo "Instalando o Tailscale (grátis para uso pessoal)..."
  curl -fsSL https://tailscale.com/install.sh | $SUDO sh
fi
echo "Entre na sua conta do Tailscale pelo link que vai aparecer (pode criar com Google ou GitHub)."
$SUDO tailscale up
echo "Ligando o Funnel (se aparecer um link pedindo para habilitar o Funnel, abra e aprove)..."
$SUDO tailscale funnel --bg "$PORTA"
$SUDO tailscale funnel status
cat <<FIM

Pronto: o endereço https://... acima abre o seu Lumen de qualquer lugar. Ele pede a sua chave.
Com HTTPS, o microfone funciona no celular e dá para "Adicionar à tela inicial".
Para tirar da internet:  sudo tailscale funnel --https=443 off
FIM
