"""Reconstruct close episodes only from poses sharing the same model timestamp."""

import csv
import json
import math
import sys
from itertools import combinations, groupby
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "reports/hw"
target = root / "audit/paths.csv"
historical = len(sys.argv) == 1
if not historical:
    root, target = map(Path, sys.argv[1:])
with target.open("w") as stream:
    out = csv.writer(stream, lineterminator="\n")
    out.writerow(
        [
            "run",
            "counter",
            "samples",
            "cell_pairs",
            "pair",
            "begin",
            "end",
            "min_m",
            "same_cell",
            "stopped",
            "max_mps",
        ]
    )
    for file in sorted(root.rglob("positions.csv")):
        d = file.parent
        if historical and "final20" in d.parts:
            continue
        if not (d / "result.json").exists() or (historical and d.name == "web_fail_7"):
            continue
        count = json.loads((d / "result.json").read_text()).get("path_conflicts")
        episodes, active, last, speed = [], {}, {}, {}
        samples = cells = 0
        with file.open() as f:
            for t, rows in groupby(csv.DictReader(f), lambda r: float(r["t"])):
                if t > 600:
                    continue
                xy, stopped = {}, set()
                for r in rows:
                    n = r["robot"]
                    xy[n] = float(r["x"]), float(r["y"])
                    if int(r["stopped"]):
                        stopped.add(n)
                    if n in last and t > last[n][0]:
                        speed[n] = max(
                            speed.get(n, 0),
                            math.dist(xy[n], last[n][1]) / (t - last[n][0]),
                        )
                    last[n] = t, xy[n]
                samples += len(xy) >= 2
                for a, b in combinations(sorted(xy), 2):
                    pair = a + b
                    dist = math.dist(xy[a], xy[b])
                    same = all(
                        round(x * 2) == round(y * 2) for x, y in zip(xy[a], xy[b])
                    )
                    cells += same
                    if dist >= 0.25:
                        active.pop(pair, None)
                        continue
                    if pair not in active or t - active[pair][2] > (
                        0.15 if d.name.startswith("web") else 0.8
                    ):
                        active[pair] = [pair, t, t, dist, 0, 0]
                        episodes.append(active[pair])
                    ep = active[pair]
                    ep[2:4] = t, min(ep[3], dist)
                    ep[4] |= same
                    ep[5] |= bool({a, b} & stopped)
        for ep in episodes or [[""] * 6]:
            out.writerow(
                [
                    str(d.relative_to(root)),
                    count,
                    samples,
                    cells,
                    *ep,
                    " ".join(f"{n}={v:.3f}" for n, v in sorted(speed.items())),
                ]
            )
