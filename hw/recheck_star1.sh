#!/bin/bash
# Host, after final20.sh build. Use a new directory for every repetition.
set -eu
cd "$(dirname "$0")/.."
out=$(realpath "$FINAL20_OUT")/stress
mkdir "$out"
cp reports/hw/star1_stress/range_3/{base,guard}.yaml "$out/"
docker compose -f docker/compose.yaml run --rm -T -v "$(realpath "$1"):/home/ubuntu/ws" -v "$out:/results" urrts bash -ec '
source /opt/ros/jazzy/setup.bash
source hw/urrts_ws/install/setup.bash
unset ROS_LOCALHOST_ONLY
domain=80
run_case() {
    mkdir "$d"
    ROS_DOMAIN_ID=$domain ros2 launch urrts_bringup fleet_sim.launch.py config:=/results/$mode.yaml seed:=$seed duration:=600 time_scale:=4 traffic:=true log_dir:=$d >"$d/launch.log" 2>&1
}
for mode in guard base; do
    for seed in 7 8 9; do
        domain=$((domain+1))
        d=/results/${mode}_$seed
        run_case &
    done
done
wait
for mode in guard base; do
    for seed in 7 8 9; do
        d=/results/${mode}_$seed
        test -s "$d/result.json"
        if ! python3 -c "import json,sys; sys.exit(not 598 <= json.load(open(sys.argv[1]))[\"time\"] <= 603)" "$d/result.json"; then
            domain=$((domain+1))
            d=${d}_repeat
            run_case
        fi
    done
done'
python3 hw/check_star1_stress.py "$out"
