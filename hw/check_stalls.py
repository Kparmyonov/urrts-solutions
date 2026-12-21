"""Measure stationary tails from Sim2D CSV and last observed reservation requests."""

import json
import sys
from pathlib import Path
from validation_stats import table, trace, save


def analyze(root, out):
    rows = []
    for path in sorted(root.glob("*/result.json")):
        d = path.parent
        m = json.loads(path.read_text())
        if m["duration"] < 190:
            continue
        moved, positions, views = {}, {}, {}
        for r in table(d / "positions.csv"):
            n = r["robot"]
            xy = r["x"], r["y"]
            if positions.get(n) != xy:
                moved[n] = float(r["t"])
            positions[n] = xy
            end = float(r["t"])
        if end - max(moved.values()) < 30:
            continue
        for observer in positions:
            for t, kind, *data in trace(d, "traffic" + observer):
                if kind == "receive" and t <= end:
                    n, stamp, holds, want, _ = data
                    if stamp > views.get(n, [-1])[0]:
                        views[n] = stamp, holds, want
        for n in sorted(positions):
            rows.append(
                [
                    d.name,
                    n,
                    end,
                    moved[n],
                    round(end - max(moved.values()), 3),
                    *m["states"][n],
                    *views.get(n, ["", "", ""]),
                ]
            )
    save(
        out / "stalls.csv",
        "run robot end last_move fleet_idle state order stamp holds want",
        rows,
    )


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
