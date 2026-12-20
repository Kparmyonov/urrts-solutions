#!/bin/bash
# Запуск с рабочего стола Ubuntu. Каждый вызов создаёт отдельный журнал.
set -e
cd "$(dirname "$0")/../docker"
cfg=${NVIDIA_COMPOSE:-$HOME/urrts-solutions/docker/compose.nvidia-linux.yaml}
test -r "$cfg"
test "$(df -Pk . | awk 'END {print $4}')" -gt 1048576
export URRTS_XAUTH=$(mktemp)
trap 'unlink "$URRTS_XAUTH"' EXIT
cookie=$(xauth nlist "$DISPLAY")
test -n "$cookie"
echo "$cookie" | sed 's/^..../ffff/' | xauth -f "$URRTS_XAUTH" nmerge -
d=$(mktemp -d "$HOME/urrts-demo.XXXXXX")
echo "Журналы $d"
cp -r ../hw/urrts_ws/src "$d/"
cp ../hw/final_configs/warehouse_webots.yaml "$d/"
docker compose -f compose.yaml -f "$cfg" run --rm -T -v "$d:/demo" urrts bash -ec '
unset ROS_LOCALHOST_ONLY
export ROS_DOMAIN_ID=72
source /opt/ros/jazzy/setup.bash
cd /demo
colcon build --symlink-install
source install/setup.bash
ros2 topic echo /fleet/events std_msgs/msg/String --field data &
watcher=$!
trap "kill $watcher || true" EXIT
set -o pipefail
ros2 launch urrts_webots fleet_webots.launch.py gui:=true config:=/demo/warehouse_webots.yaml seed:=7 duration:=180 faults:=75:r2:stop log_dir:=/demo/log 2>&1 | tee /demo/launch.log | grep --line-buffered -E "ERROR|WARN|ИТОГ|stop|прогон"
test -s /demo/log/result.json'
