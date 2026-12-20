#!/bin/bash
# Запуск в подключённом окружении ROS, отдельный каталог для каждого опыта.
set -e
unset ROS_LOCALHOST_ONLY
root=$(realpath "$1")
seed=$2
export ROS_DOMAIN_ID=$((${DOMAIN_BASE:-80}+seed))
cfg=$(dirname "$0")/urrts_ws/src/urrts_bringup/config/warehouse.yaml
for drop in ${MODES:-fault 0 10 20 30 40 50}; do
    d="$root/${drop}_$seed"
    mkdir "$d"
    duration=18
    args=()
    if [[ $drop == recovery ]]; then
        duration=110
        args=(faults:=2:r2:stop)
        sed "/^cbba:/a\\  claim_guard: true\\n  claim_recovery: {timeout: 10, slot: 4}" "$cfg" > "$d/config.yaml"
    elif [[ $drop == *fault ]]; then
        duration=95
        args=(faults:=2:r2:stop)
        cp "$cfg" "$d/config.yaml"
    else
        sed "s/radio_drop: 0.0/radio_drop: 0.$drop/" "$cfg" > "$d/config.yaml"
    fi
    ros2 bag record -o "$d/bag" --topics /clock /fleet/{events,orders,metrics} /sim/conflicts /r{1..4}/{radio_in,radio_out,executor,assign,pose,stop} >"$d/record.log" 2>&1 &
    pid=$!
    trap 'kill -TERM "$pid" || true; wait "$pid" || true' EXIT
    sleep 2
    ros2 launch urrts_bringup fleet_sim.launch.py seed:="$seed" duration:="$duration" time_scale:=1 traffic:=true config:="$d/config.yaml" log_dir:="$d" "${args[@]}" >"$d/launch.log" 2>&1
    kill -TERM "$pid"
    wait "$pid"
    trap - EXIT
    test -s "$d/result.json"
done
