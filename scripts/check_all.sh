#!/bin/bash
# Все проверки подряд. Запускать внутри контейнера:  scripts/check_all.sh [--fast]
cd "$(dirname "$0")" || exit 1
rc=0
for s in check_env.sh check_tests.sh; do
  ./"$s" || rc=1
done
./check_requirements.sh "$@" || rc=1
echo
[ $rc -eq 0 ] && echo "Все проверки пройдены." || echo "Есть ошибки — см. [FAIL] выше."
exit $rc
