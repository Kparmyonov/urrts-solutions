#!/bin/bash
# Один раз на каждой машине (на хосте, НЕ в контейнере):
#   scripts/setup_docker.sh
# Определяет, где мы (WSL или родной Linux) и есть ли NVIDIA, и пишет docker/.env.
# После этого одни и те же команды работают везде:
#   cd docker && docker compose build && docker compose run --rm urrts
set -eu

DOCKER_DIR="$(cd "$(dirname "$0")/../docker" && pwd)"
ENV_FILE="$DOCKER_DIR/.env"

if [ -f /.dockerenv ]; then
  echo "Запускайте на хосте (в WSL/Ubuntu), а не внутри контейнера." >&2; exit 1
fi

# 1. Среда: WSL2 или обычный Linux
if grep -qi microsoft /proc/version 2>/dev/null || [ -d /mnt/wslg ]; then
  env_kind=wsl
else
  env_kind=linux
fi

# 2. Видеокарта NVIDIA: nvidia-smi должен не просто существовать, но и отвечать
has_nvidia=no
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
  has_nvidia=yes
fi

# 3. Набор compose-файлов (порядок важен: поздние переопределяют ранние)
files="compose.yaml"
case "$env_kind" in
  wsl)   files="$files:compose.wslg.yaml"
         [ "$has_nvidia" = yes ] && files="$files:compose.nvidia-wsl.yaml" ;;
  linux) files="$files:compose.linux.yaml" ;;
esac

cat > "$ENV_FILE" <<EOF
# Создан scripts/setup_docker.sh — не коммитить, на каждой машине свой.
# среда: $env_kind, NVIDIA: $has_nvidia
COMPOSE_FILE=$files
HOST_UID=$(id -u)
HOST_GID=$(id -g)
EOF

echo "Записан $ENV_FILE:"; sed 's/^/  /' "$ENV_FILE"
echo
echo "Дальше:  cd $DOCKER_DIR && docker compose build && docker compose run --rm urrts"
echo "Проверка итоговой конфигурации:  docker compose config"
