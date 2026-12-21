#!/bin/bash
# Host Ubuntu/X11. Use a fresh copy of the current code, never fetch a tag.
set -e
d=$(realpath "$1")
previous=${2:+$(realpath "$2")}
cd "$(dirname "$0")/../docker"
cfg=${NVIDIA_COMPOSE:-$HOME/urrts-solutions/docker/compose.nvidia-linux.yaml}
test -r "$cfg"
test "$(df -Pk . | awk 'END {print $4}')" -gt 2097152
export URRTS_XAUTH=$(mktemp)
trap 'unlink "$URRTS_XAUTH"' EXIT
cookie=$(xauth nlist "$DISPLAY")
test -n "$cookie"
echo "$cookie" | sed 's/^..../ffff/' | xauth -f "$URRTS_XAUTH" nmerge -
mkdir "$d"
PYTHONPATH=../hw python3 - "$previous" > "$d/cases" <<'PYTHON'
import sys
from pathlib import Path
from webots_retry import validate
for mode in ("web", "web_fail"):
    for seed in (7, 8, 9):
        if sys.argv[1]:
            try:
                validate(Path(sys.argv[1]) / f"{mode}_{seed}", mode, seed)
                continue
            except (OSError, ValueError, RuntimeError, KeyError, AssertionError) as exc:
                print(exc, file=sys.stderr)
        print(mode, seed)
PYTHON
test -s "$d/cases" || exit 0
cp -r ../hw/urrts_ws/src ../hw/webots_retry.py "$d/"
docker compose -f compose.yaml -f "$cfg" run --rm -T -v "$d:/check" urrts bash -ec '
unset ROS_LOCALHOST_ONLY
source /opt/ros/jazzy/setup.bash
cd /check
colcon build --symlink-install
source install/setup.bash
cfg=/check/src/urrts_webots/config/warehouse_webots.yaml
while read -r mode seed <&3; do
    dest=/check/${mode}_$seed
    mkdir "$dest"
    python3 -u webots_retry.py --one "$dest" "$mode" "$seed" "$cfg" $((100+seed)) || echo "Check $dest"
done 3<cases'
