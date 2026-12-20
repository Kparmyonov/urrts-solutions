#!/bin/bash
# Host. Build once in a new directory, then run one mode per invocation.
set -e
cd "$(dirname "$0")/.."
lab=$(realpath "$1")
out=$(realpath "${FINAL20_OUT:-reports/hw/final20}")
shift
mkdir -p "$out"
df -h .
test "$(df -Pk . | awk 'END {print $4}')" -gt 2097152
if [[ $1 == build ]]; then
    mkdir "$lab"
    cp -r hw scripts code "$lab/"
fi
test -d "$lab/hw"
cfg=${NVIDIA_COMPOSE:-$HOME/urrts-solutions/docker/compose.nvidia-linux.yaml}
export URRTS_XAUTH=$(mktemp)
trap 'unlink "$URRTS_XAUTH"' EXIT
cookie=$(xauth nlist "$DISPLAY")
test -n "$cookie"
echo "$cookie" | sed 's/^..../ffff/' | xauth -f "$URRTS_XAUTH" nmerge -
docker compose -f docker/compose.yaml -f "$cfg" run --rm -T -v "$lab:/home/ubuntu/ws" -v "$out:/results" urrts bash -ec '
cd ~/ws
unset ROS_LOCALHOST_ONLY
source /opt/ros/jazzy/setup.bash
if [[ $1 == build ]]; then
  bash scripts/check_tests.sh hw
  (cd hw/urrts_ws && colcon build --symlink-install)
fi
source hw/urrts_ws/install/setup.bash
cmp hw/urrts_ws/src/urrts_webots/config/nav2_robot.yaml "$(ros2 pkg prefix --share urrts_webots)/config/nav2_robot.yaml"
if [[ $1 == build ]]; then
  dpkg-query -W ros-jazzy-nav2-bt-navigator
  python3 -m pytest -q hw/urrts_ws/src/urrts_fleet/test
  export MOTION_TRACE=1 PREEMPT_TEST=1 ROS_DOMAIN_ID=36
  for s in accepted pending; do timeout 32 python3 hw/preempt_test.py /results/tests/$s "$s"; done
else
  python3 -u hw/final20.py "$@"
fi' bash "$@"
