#!/bin/bash
# Проверка окружения: всё ли установлено и работает. Запускать внутри контейнера.
#   scripts/check_env.sh
set -u
source "$(dirname "$0")/lib.sh"

section "Контейнер"
if [ -f /.dockerenv ]; then ok "запущено в контейнере"; else warn "похоже, не в контейнере: проверки рассчитаны на docker compose run"; fi

# uid владельца репозитория должен совпадать с нашим — иначе файлы из контейнера будут чужими
repo_uid=$(stat -c %u "$ROOT"); my_uid=$(id -u)
if [ "$repo_uid" = "$my_uid" ]; then ok "uid $my_uid совпадает с владельцем репозитория"
else fail "uid в контейнере $my_uid, владелец репозитория $repo_uid: запустите scripts/setup_docker.sh (на хосте) и docker compose build"; fi

for d in "$HOME/.cache" "$HOME/.config"; do
  if [ -w "$d" ]; then ok "$d доступен на запись"
  else fail "$d недоступен на запись: docker volume rm docker_webots-cache docker_webots-config"; fi
done

section "Python (практикум)"
if py=$(python3 -c 'import sys,numpy,scipy,matplotlib,pytest; print(sys.version.split()[0], numpy.__version__, scipy.__version__, matplotlib.__version__, pytest.__version__)' 2>&1); then
  read -r v_py v_np v_sp v_mpl v_pt <<<"$py"
  ok "Python $v_py, numpy $v_np, scipy $v_sp, matplotlib $v_mpl, pytest $v_pt"
else
  fail "не хватает Python-пакетов: $py"
fi

section "ROS 2 (ДЗ)"
source_ros
if [ "${ROS_DISTRO:-}" = "jazzy" ]; then ok "ROS 2 $ROS_DISTRO"; else fail "ROS 2 Jazzy не найден (/opt/ros/jazzy)"; fi
if command -v colcon >/dev/null; then ok "colcon"; else fail "colcon не установлен"; fi
if command -v ros2 >/dev/null; then
  pkgs=$(ros2 pkg list 2>/dev/null)
  for p in nav2_bringup nav2_bt_navigator webots_ros2_driver; do
    if grep -qx "$p" <<<"$pkgs"; then ok "пакет $p"; else fail "нет ROS-пакета $p"; fi
  done
fi

section "Webots"
if command -v webots >/dev/null; then
  v=$(webots --version 2>/dev/null | grep -oE 'R[0-9]{4}[a-z]')
  if [ "$v" = "R2025a" ]; then ok "Webots $v"; else fail "Webots ${v:-?}, нужен R2025a"; fi
else
  fail "webots не найден"
fi
if [ -x "${WEBOTS_HOME:-/nonexistent}/webots" ]; then ok "WEBOTS_HOME=$WEBOTS_HOME"; else fail "WEBOTS_HOME не задан или неверен"; fi

section "Графика"
if ! command -v glxinfo >/dev/null; then
  warn "glxinfo не установлен (mesa-utils) — графику не проверить"
elif ! r=$(glxinfo -B 2>/dev/null | grep 'renderer string'); then
  warn "нет доступа к дисплею: окна не откроются, прогоны без окна (run.py run) работают"
elif grep -qi llvmpipe <<<"$r"; then
  warn "программный рендеринг (llvmpipe): на машине без NVIDIA это нормально; с NVIDIA перезапустите scripts/setup_docker.sh на хосте"
else
  ok "${r#*: }"
fi

section "Инструменты"
if command -v git >/dev/null; then ok "git $(git --version | awk '{print $3}')"
else warn "git нет в образе: scripts/check_requirements.sh не запустится (добавьте git в Dockerfile)"; fi

summary
