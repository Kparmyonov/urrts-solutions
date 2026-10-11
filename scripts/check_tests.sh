#!/bin/bash
# Тесты преподавателя на текущем коде: практикум (unittest) и ядра ДЗ (pytest),
# плюс проверка, что файлы тестов не изменены. Запускать внутри контейнера.
#   scripts/check_tests.sh            — всё
#   scripts/check_tests.sh pr         — только практикум
#   scripts/check_tests.sh hw         — только ДЗ
set -u
source "$(dirname "$0")/lib.sh"
WHAT="${1:-all}"
LOG="$(mktemp -d /tmp/urrts_tests.XXXX)"

section "Файлы тестов не изменены"
if (cd "$ROOT" && sha256sum --quiet -c scripts/tests.sha256 >/dev/null 2>&1); then
  ok "все $(wc -l < "$ROOT/scripts/tests.sha256") файлов совпадают с выданными"
else
  fail "тесты отличаются от выданных — работа не будет засчитана:"
  (cd "$ROOT" && sha256sum -c scripts/tests.sha256 2>/dev/null | grep -v ': OK$' | sed 's/^/         /')
fi

if [ "$WHAT" = all ] || [ "$WHAT" = pr ]; then
  section "Практикум: code/tests"
  for m in common pr1 pr2 pr3 pr4 pr5 pr6; do
    out="$LOG/test_$m.txt"
    (cd "$ROOT/code" && python3 -m unittest "tests.test_$m" >"$out" 2>&1); rc=$?
    classify "$rc" "$out" "test_$m"
  done
fi

if [ "$WHAT" = all ] || [ "$WHAT" = hw ]; then
  section "ДЗ: hw/urrts_ws"
  source_ros
  ws="$ROOT/hw/urrts_ws"
  if (cd "$ws" && colcon build --symlink-install >"$LOG/colcon.txt" 2>&1); then
    ok "colcon build: $(grep -oE '[0-9]+ packages finished' "$LOG/colcon.txt")"
    set +u; source "$ws/install/setup.bash"; set -u
    for t in cbba_core executor_core traffic_core; do
      out="$LOG/test_$t.txt"
      (cd "$ws" && python3 -m pytest -q "src/urrts_fleet/test/test_$t.py" >"$out" 2>&1); rc=$?
      classify "$rc" "$out" "test_$t"
    done
  else
    fail "colcon build упал (см. $LOG/colcon.txt)"
  fi
fi

echo; echo "Подробный вывод: $LOG"
summary
