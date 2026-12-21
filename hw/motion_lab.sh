#!/bin/bash
# Host launcher. Only patch new disposable copies, even when called from the repo.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:?original, fixed or nav}
shift
test "$(df -Pk /tmp | awk 'END {print $4}')" -gt 2097152
lab=$(mktemp -d /tmp/urrts-motion.XXXXXXXX)
echo "Журналы $lab"
mkdir -p "$lab/hw/urrts_ws" "$lab/reports/hw/stage4"
cp -r hw/urrts_ws/src "$lab/hw/urrts_ws/"
cp hw/*.py hw/validate_series.sh hw/combined_profile.yaml "$lab/hw/"
cp reports/hw/stage4/warehouse_03.yaml "$lab/reports/hw/stage4/"
# Restore the pre-integration state only in the throwaway copy.
for name in preempt nav_ack; do
    input="hw/experimental/$name.patch"
    if patch --dry-run -R -f -d "$lab" -p1 <"$input" >/dev/null; then
        patch -R -f -d "$lab" -p1 <"$input"
    else
        patch --dry-run -f -d "$lab" -p1 <"$input" >/dev/null
    fi
done
case "$mode" in
    original) ;;
    fixed) patch -d "$lab" -p1 <hw/experimental/preempt.patch ;;
    nav)
        patch -d "$lab" -p1 <hw/experimental/nav_ack.patch
        cp -r docker "$lab/"
        sed 's/("web", "web_fail")/("web",)/' hw/validate_webots.sh >"$lab/hw/validate_webots.sh"
        exec bash "$lab/hw/validate_webots.sh" "$lab/web"
        ;;
    *) exit 2 ;;
esac
docker run --rm -v "$lab:/work" -e MOTION_SCALE -e SEEDS -e BASE urrts:dev bash -ec '
cd /work
source /opt/ros/jazzy/setup.bash
(cd hw/urrts_ws && colcon build --symlink-install)
source hw/urrts_ws/install/setup.bash
unset ROS_LOCALHOST_ONLY
export MOTION_TRACE=1
if [ "$#" -gt 0 ]; then
    bash hw/validate_series.sh /work/results "$@"
else
    python3 -m pytest -q hw/urrts_ws/src/urrts_fleet/test
    export PREEMPT_TEST=1 ROS_DOMAIN_ID=36
    rc=0
    for mode in accepted pending; do
        timeout 32 python3 hw/preempt_test.py "/work/$mode" "$mode" || rc=1
    done
    exit "$rc"
fi' bash "$@"
