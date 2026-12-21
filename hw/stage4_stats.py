"""Run from hw/. Input: reports/hw/stage4. Only the standard library is needed."""

import json
import csv
import statistics
from pathlib import Path
from collections import defaultdict

root = Path(__file__).resolve().parents[1] / "reports/hw/stage4"


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def save(name, rows):
    with (root / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def telemetry(d, name):
    phases = {}
    for line in (d / "trace.jsonl").read_text().splitlines():
        t, k, v = json.loads(line)
        if not k.endswith("/executor"):
            continue
        state = json.loads(v)
        if state["state"] in ("TO_DROP", "UNLOADING"):
            phases.setdefault(
                (k.split("/")[0], state["order"].split("~")[0], state["state"]), t
            )
    speed = defaultdict(list)
    for r in table(d / "motion.csv"):
        speed[r["robot"]].append(
            (float(r["t"]), abs(float(r["v"])), abs(float(r["omega"])))
        )
    for o in table(d / "orders.csv"):
        n = o["robot"]
        key = (n, o["id"])
        if not o["delivered"] or float(o["delivered"]) > 600:
            continue
        a, b = [phases[key + (s,)] for s in ("TO_DROP", "UNLOADING")]
        # Rows 3, 4 and 7 are open, both end columns are free.
        rows = {"1": 3, "2": 4, "3": 7}
        shortest = 0.5 * (15 + abs(rows[o["pickup"][1]] - rows[o["drop"][1]]))
        t = defaultdict(float)
        for (x, u, w), (y, v, z) in zip(speed[n], speed[n][1:]):
            dt = min(y, b) - max(x, a)
            if dt <= 0 or y - x > 0.25:
                continue
            vel = (u + v) / 2
            accel = (v - u) / (y - x)
            cat = (
                ("turn" if (w + z) / 2 >= 0.15 else "idle")
                if vel < 0.02
                else ("accel" if accel > 0.1 else "brake" if accel < -0.1 else "drive")
            )
            t[cat] += dt
            t["distance"] += dt * vel
            if cat in ("accel", "brake"):
                t[cat + "_loss"] += dt * max(0, 1 - vel / 0.2)
        yield dict(
            run=name,
            robot=n,
            order=o["id"],
            start=a,
            end=b,
            shortest_m=shortest,
            **{
                k: round(t[k], 4)
                for k in (
                    "distance",
                    "turn",
                    "accel",
                    "brake",
                    "drive",
                    "idle",
                    "accel_loss",
                    "brake_loss",
                )
            },
        )


def main():
    summary = []
    details = []
    streams = {}
    for mode in ("sim_03", "sim_02", "web", "web_fail"):
        for seed in [7, 8, 9]:
            name = f"{mode}_{seed}"
            if name == "web_fail_7":
                name += "_repeat"
            d = root / name
            m = json.loads((d / "result.json").read_text())
            orders = table(d / "orders.csv")
            seq = [
                (
                    r["id"],
                    r["pickup"],
                    r["drop"],
                    round(float(r["created"]) - float(orders[0]["created"]), 3),
                )
                for r in orders
            ]
            assert (
                seq == streams.setdefault(seed, seq)
                and m["seed"] == seed
                and 598 < m["time"] < 603
            ), name
            assert m["faults"] == ("300:r2:stop" if mode == "web_fail" else "")
            pos = table(d / "positions.csv")
            for n in ("r1", "r2", "r3"):
                stamps = [float(r["t"]) for r in pos if r["robot"] == n]
                assert (
                    stamps[0] < 10
                    and stamps[-1] >= 598
                    and max(y - x for x, y in zip(stamps, stamps[1:])) < 5
                ), name
            stop = next(
                (
                    float(r["t"])
                    for r in pos
                    if r["robot"] == "r2" and int(r["stopped"])
                ),
                0,
            )
            if mode == "web_fail":
                assert 298 < stop < 304
            after = sum(300 < float(r["delivered"] or 0) <= m["time"] for r in orders)
            summary.append(dict(run=name, **m, halt_t=stop or "", after300=after))
            if (d / "motion.csv").exists():
                details.extend(telemetry(d, name))
        print(
            mode,
            [
                (q["orders_delivered"], q["after300"], q["releases"])
                for q in summary[-3:]
            ],
            *[
                round(statistics.mean(q[k] for q in summary[-3:]), 3)
                for k in ("throughput_per_min", "lead_time_mean", "wait_commit_mean")
            ],
        )
    save("summary12.csv", summary)
    save("loaded_trips.csv", details)
    for group in ("web_", "web_fail_"):
        a = [
            r
            for r in details
            if r["run"].startswith(group) and ("fail" in group) == ("fail" in r["run"])
        ]
        print(
            group,
            len(a),
            sum(r["distance"] > r["shortest_m"] + 0.5 for r in a),
            round(sum(max(0, r["distance"] - r["shortest_m"]) for r in a), 2),
        )
        print({k: round(statistics.mean(r[k] for r in a), 3) for k in list(a[0])[3:]})


if __name__ == "__main__":
    main()
