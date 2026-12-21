"""Cross-check configured speeds against measured motion and count commitments."""

import math
import sys
from pathlib import Path
import yaml
from validation_stats import table, save


def analyze(root, out):
    rows = []
    for path in sorted(root.glob("*/config.yaml")):
        d = path.parent
        if not d.name.startswith(("fast", "uniform")):
            continue
        config = yaml.safe_load(path.read_text())
        robots, cbba = config["robots"], config["cbba"]
        orders = table(d / "orders.csv")
        last, vmax = {}, {}
        for r in table(d / "positions.csv"):
            n = r["robot"]
            t = float(r["t"])
            xy = float(r["x"]), float(r["y"])
            if n in last and t > last[n][0]:
                v = math.dist(xy, last[n][1]) / (t - last[n][0])
                vmax[n] = max(vmax.get(n, 0), v)
            last[n] = t, xy
        for n in robots["names"]:
            mine = [o for o in orders if o["robot"] == n]
            rows.append(
                [
                    d.name,
                    n,
                    robots.get("speed_by_robot", {}).get(n, robots["speed"]),
                    cbba.get("capacity_by_robot", {}).get(n, cbba["capacity"]),
                    round(vmax[n], 4),
                    len(mine),
                    sum(bool(o["delivered"]) for o in mine),
                ]
            )
    save(out / "mix.csv", "run robot speed capacity vmax assigned delivered", rows)


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
