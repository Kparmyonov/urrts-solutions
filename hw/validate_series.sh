#!/bin/bash
# Run after sourcing the workspace. Separate workers use separate DDS domains.
set -e
unset ROS_LOCALHOST_ONLY
base=${BASE:-60}
pids=()
mkdir -p "$1"
for seed in ${SEEDS:-7 8 9}; do
    ROS_DOMAIN_ID=$((base+seed)) python3 "$(dirname "$0")/validate_fleet.py" "$1" "$seed" "${@:2}" &
    pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
