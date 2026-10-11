# Общие функции скриптов проверки. Подключается через `source`, сам не запускается.
#
# Статусы:
#   OK    — всё в порядке
#   TODO  — шаг ещё не написан (NotImplementedError), это не ошибка
#   PART  — шаг в работе: часть тестов падает на NotImplementedError, часть — на ошибках
#   WARN  — работает, но есть замечание
#   FAIL  — ошибка, которую нужно исправить

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SEED="${SEED:-7}"                 # номер бригады = зерно экспериментов
N_FAIL=0; N_WARN=0

if [ -t 1 ]; then
  C_OK=$'\e[32m'; C_TODO=$'\e[36m'; C_WARN=$'\e[33m'; C_FAIL=$'\e[31m'; C_B=$'\e[1m'; C_0=$'\e[0m'
else
  C_OK=; C_TODO=; C_WARN=; C_FAIL=; C_B=; C_0=
fi

section() { printf '\n%s== %s ==%s\n' "$C_B" "$1" "$C_0"; }
ok()   { printf '  %s[OK]  %s %s\n'   "$C_OK"   "$C_0" "$*"; }
todo() { printf '  %s[TODO]%s %s\n'   "$C_TODO" "$C_0" "$*"; }
part() { printf '  %s[PART]%s %s\n'   "$C_TODO" "$C_0" "$*"; }
warn() { printf '  %s[WARN]%s %s\n'   "$C_WARN" "$C_0" "$*"; N_WARN=$((N_WARN+1)); }
fail() { printf '  %s[FAIL]%s %s\n'   "$C_FAIL" "$C_0" "$*"; N_FAIL=$((N_FAIL+1)); }

summary() {
  printf '\n%sИтог:%s ошибок %d, замечаний %d\n' "$C_B" "$C_0" "$N_FAIL" "$N_WARN"
  [ "$N_FAIL" -eq 0 ]
}

# ROS 2 в неинтерактивном bash не подключён (~/.bashrc не читается) — подключаем сами.
source_ros() {
  if [ -z "${AMENT_PREFIX_PATH:-}" ] && [ -f /opt/ros/jazzy/setup.bash ]; then
    set +u; source /opt/ros/jazzy/setup.bash; set -u
  fi
}

# Разбор вывода unittest/pytest. Аргументы: <код возврата> <файл с выводом> <название>.
# Печатает строку статуса; возвращает 0 для OK/TODO/PART, 1 для FAIL.
classify() {
  local rc="$1" out="$2" name="$3" total bad ni passed
  if [ "$rc" -eq 0 ]; then
    total=$(grep -oE '^Ran [0-9]+|[0-9]+ passed' "$out" | grep -oE '[0-9]+' | head -1)
    ok "$name: пройдено ${total:-все}"
    return 0
  fi
  # unittest: "FAILED (failures=a, errors=b)"; pytest: "N failed"
  bad=$(grep -oE '(failures|errors)=[0-9]+' "$out" | grep -oE '[0-9]+' | awk '{s+=$1} END {if (NR) print s}')
  [ -z "$bad" ] && bad=$(grep -oE '[0-9]+ failed' "$out" | grep -oE '[0-9]+' | tail -1)
  ni=$(grep -cE '^(E +)?NotImplementedError' "$out")
  if [ -z "$bad" ]; then
    fail "$name: тесты не запустились (см. $out)"; return 1
  elif [ "$ni" -ge "$bad" ]; then
    total=$(grep -oE '^Ran [0-9]+' "$out" | grep -oE '[0-9]+' | head -1)
    passed=$(grep -oE '[0-9]+ passed' "$out" | grep -oE '[0-9]+' | head -1)
    if [ -n "$total" ]; then
      passed=$((total - bad))
    else
      passed=${passed:-0}
      total=$((passed + bad))
    fi
    todo "$name: пройдено $passed из $total, не реализовано шагов-тестов: $bad"; return 0
  elif [ "$ni" -gt 0 ]; then
    part "$name: не реализовано $ni, падает $((bad - ni)) (см. $out)"; return 0
  else
    fail "$name: падает $bad (см. $out)"; return 1
  fi
}
