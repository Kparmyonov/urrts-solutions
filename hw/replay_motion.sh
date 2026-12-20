#!/bin/bash
# Rebuild the tables in a fresh directory, without launching ROS.
set -euo pipefail
cd "$(dirname "$0")/.."
v=reports/hw/motion
t=$(mktemp -d)
echo "Проверка в $t"
mkdir "$t/data" "$t/output" "$t/archive"
for bundle in "$v"/*.tar.gz; do tar -xzf "$bundle" -C "$t/data"; done
tar -xzf reports/hw/validation/final/fleet.tar.gz -C "$t/archive" --wildcards 'uniform*' 'fast*'
python3 hw/motion_stats.py "$t/archive" "$t/output/historical"
for series in base before after scales compare; do
    python3 hw/motion_stats.py "$t/data/$series" "$t/output/$series"
    python3 hw/check_preemptions.py "$t/output/$series"
    python3 hw/check_idle.py "$t/data/$series" "$t/output/$series"
    if [[ $series == before || $series == after || $series == compare ]]; then
        python3 hw/check_stalls.py "$t/data/$series" "$t/output/$series"
    fi
done
python3 hw/validation_stats.py "$t/data/phases" "$t/output/phases"
python3 hw/check_phases.py "$t/data/phases" "$t/output/phases"
python3 hw/check_paths.py "$t/data/web" "$t/output/web.csv"
for f in "$t/output/"*.csv "$t/output/"*/*.csv; do
    cmp "$f" "$v/${f#"$t/output/"}"
done
echo "Таблицы совпали"
