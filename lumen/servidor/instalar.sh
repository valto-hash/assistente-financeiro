#!/bin/sh
# Instala o Lumen num computador Linux (Ubuntu ou Debian) que vai ficar ligado servindo de "servidor" em casa.
# Uso, dentro da pasta lumen/servidor:   sh instalar.sh
set -e
cd "$(dirname "$0")"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

if ! command -v docker >/dev/null 2>&1; then
  echo "Instalando o Docker (programa que roda o Lumen e o Ollama isolados)..."
  curl -fsSL https://get.docker.com | $SUDO sh
fi

ARQS="-f docker-compose.yml"
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi >/dev/null 2>&1; then
  echo "Placa de vídeo NVIDIA encontrada."
  if ! command -v nvidia-ctk >/dev/null 2>&1; then
    echo "Instalando o suporte do Docker à placa de vídeo..."
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | $SUDO gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
    curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
      | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
      | $SUDO tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
    $SUDO apt-get update -q && $SUDO apt-get install -y -q nvidia-container-toolkit
    $SUDO nvidia-ctk runtime configure --runtime=docker && $SUDO systemctl restart docker
  fi
  ARQS="$ARQS -f gpu.yml"
elif lspci 2>/dev/null | grep -qi nvidia; then
  echo "Há uma placa NVIDIA, mas o driver não está instalado. Rode: sudo ubuntu-drivers autoinstall, reinicie e rode este script de novo."
  echo "(Ou continue: o Lumen funciona no processador, só que mais devagar.)"
fi

if [ ! -f .env ]; then
  CHAVE="lumen-$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 40)"
  printf 'LUMEN_CHAVE_API=%s\n# LUMEN_NOME=Lumen\n# LUMEN_PORTA=7860\n' "$CHAVE" > .env
  chmod 600 .env
fi
CHAVE=$(grep '^LUMEN_CHAVE_API=' .env | cut -d= -f2)

echo "Subindo o Lumen e o Ollama (a primeira vez demora alguns minutos)..."
$SUDO docker compose $ARQS up -d --build

RAM=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
MODELO=${MODELO:-qwen3:8b}
[ "$RAM" -lt 12 ] && MODELO=${MODELO_PEQUENO:-qwen3:4b}
echo "Baixando o modelo $MODELO (alguns GB; pode demorar)..."
$SUDO docker compose $ARQS exec -T ollama ollama pull "$MODELO" || echo "Não deu para baixar agora; baixe depois pela tela (Ajustes → Modelos)."

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
cat <<FIM

Pronto! O Lumen está rodando neste computador.

  Tela (de qualquer aparelho na mesma rede Wi-Fi):  http://$IP:${LUMEN_PORTA:-7860}
  Sua chave (guarde como senha):                    $CHAVE

  No seu computador principal, para o Lumen cuidar dele, rode dentro da pasta lumen:
    python ponte.py --servidor http://$IP:${LUMEN_PORTA:-7860} --chave $CHAVE

  No celular, de qualquer lugar: configure o Telegram em Ajustes → Celular.
  Para ligar e desligar:  docker compose $ARQS stop   |   docker compose $ARQS start
FIM
