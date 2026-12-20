#!/bin/bash
# Исходный сценарий курса использует ~/urrts_logs и очищает каталоги.
set -e
here=$(cd "$(dirname "$0")" && pwd)
export WS=${WS:-$here/urrts_ws}
export HOME=$(mktemp -d "$HOME/series.XXXXXX")
mkdir "$HOME/urrts_logs"
echo "Результаты $HOME/urrts_logs"
if ! command -v column >/dev/null; then
    column() { cat "${@: -1}"; }
    export -f column
fi
bash "$here/run_series.sh" "$@"
test "$(wc -l < "$HOME/urrts_logs/${1}_summary.csv")" -eq "$(($#-1))"
