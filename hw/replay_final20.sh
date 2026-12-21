#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=reports/hw/final20
t=$(mktemp -d)
echo "Проверка в $t"
mkdir "$t/data" "$t/stats"
for archive in "$root"/raw/*.tar.gz; do
    tar -xzf "$archive" -C "$t/data"
done
for d in "$t/data/"*_[789]; do
    base="$root/$(basename "$d")"
    for file in result.json orders.csv positions.csv; do
        # The checked-out text copy can use LF instead of the original CRLF.
        diff --strip-trailing-cr "$d/$file" "$base/$file"
    done
done
python3 hw/final_stats.py "$t/data" "$t/stats"
for file in "$t/stats/"*.csv; do
    cmp "$file" "$root/$(basename "$file")"
done
test "$(wc -l <"$t/stats/runs.csv")" -eq 13
echo "Все 12 запусков и таблицы сверены"
