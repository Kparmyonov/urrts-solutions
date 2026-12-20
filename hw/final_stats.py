"""Recompute the acceptance checks for Sim2D and Webots in final20."""

import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations, groupby
from pathlib import Path
import yaml
from validation_stats import table, save, trace, fault_rows
from webots_retry import validate


def analyze(root, out):
    out.mkdir(exist_ok=True, parents=True)
    results, robots, deadlines, orders, episodes, checks, errors = (
        [],
        [],
        [],
        {},
        [],
        [],
        [],
    )
    snapshots = []
    for file in sorted(root.glob("*/result.json")):
        d = file.parent
        name = d.name
        web = name.startswith("web")
        fail = "_fail_" in name
        seed = int(name[-1])
        cfg = yaml.safe_load((d / "config.yaml").read_text())
        names = cfg["robots"]["names"]
        m = json.loads(file.read_text())
        if web:
            validate(d, "web_fail" if fail else "web", seed)
        expected = (
            Path(__file__).parent
            / "final_configs"
            / ("warehouse_webots.yaml" if web else "warehouse.yaml")
        )
        assert cfg == yaml.safe_load(expected.read_text())
        assert m["seed"] == seed and m["faults"] == ("300:r2:stop" if fail else "")
        assert 598 <= m["time"] <= 603
        if not web:
            assert json.loads((d / "sim2d.json").read_text())["scale"] == 1
        obs = d if web else d / "monitor"
        events = [
            (e[0], json.loads(e[2])) for e in trace(obs, "trace") if e[1] == "events"
        ]
        commits = Counter(e["order"] for _, e in events if e["event"] == "committed")
        delivered = [(t, e) for t, e in events if e["event"] == "delivered"]
        times = [t for t, e in delivered]
        unique = Counter(e["order"].split("~")[0] for _, e in delivered)
        o = table(d / "orders.csv")
        assert len(o) >= m["orders_created"]
        orders[name] = [
            (
                v["id"],
                v["pickup"],
                v["drop"],
                round(float(v["created"]) - float(o[0]["created"]), 3),
            )
            for v in o
        ]
        latest, points, moved, stopped = {}, {}, {}, {}
        longest = defaultdict(float)
        active = {}
        closest = math.inf
        same = swap = near = 0
        prev = {}
        samples = defaultdict(list)
        for t, group in groupby(table(d / "positions.csv"), lambda r: float(r["t"])):
            if t > 600:
                continue
            xy = {}
            for r in group:
                n = r["robot"]
                samples[n].append(t)
                pt = float(r["x"]), float(r["y"])
                if n in moved:
                    longest[n] = max(longest[n], t - moved[n])
                if n not in points or math.dist(points[n], pt) >= 0.01:
                    moved[n] = t
                    points[n] = pt
                latest[n] = t
                xy[n] = pt
                if int(r["stopped"]):
                    stopped.setdefault(n, t)
            cells = {n: tuple(round(v * 2) for v in pt) for n, pt in xy.items()}
            for a, b in combinations(sorted(xy), 2):
                k = a + b
                dist = math.dist(xy[a], xy[b])
                closest = min(closest, dist)
                same += cells[a] == cells[b] and (
                    prev.get(a) != cells[a] or prev.get(b) != cells[b]
                )
                swap += (
                    cells[a] != cells[b]
                    and prev.get(a) == cells[b]
                    and prev.get(b) == cells[a]
                )
                if dist < 0.25:
                    if k not in active or t - active[k][3] > (0.15 if web else 0.8):
                        near += 1
                        active[k] = [name, k, t, t, dist]
                        episodes.append(active[k])
                    active[k][3] = t
                    active[k][4] = min(dist, active[k][4])
                else:
                    active.pop(k, None)
            prev.update(cells)
        sim = list(trace(d, "world" if web else "sim"))
        if not web:
            same, swap, near = [
                sum(e[1] == k and e[0] <= 600 for e in sim)
                for k in ("same", "swap", "near")
            ]
            # Full-rate poses from the independent recorder supplement the sparse CSV.
            for t, rows in groupby(table(obs / "positions.csv"), lambda r: r["t"]):
                if float(t) <= 600:
                    coords = [(float(r["x"]), float(r["y"])) for r in rows]
                    closest = min(
                        [closest]
                        + [math.dist(a, b) for a, b in combinations(coords, 2)]
                    )
        failure = next((e[0] for e in sim if e[1] == "inject" and e[3] == "stop"), None)
        if fail and failure is not None:
            deadlines.extend(fault_rows(d, sim, names))
            injected = next(e[-1] for e in sim if e[1] == "inject" and e[3] == "stop")
            status = next(
                (e for e in trace(d, "executorr2") if e[1] == "stop"),
                [None, None, None, None],
            )
            for n in names:
                last = max(
                    (
                        e
                        for e in trace(d, "cbba" + n)
                        if e[1] == "z" and e[-1] <= injected
                    ),
                    key=lambda e: e[-1],
                )
                winning = [k for k, v in last[2].items() if v == "r2"]
                snapshots.append(
                    [
                        name,
                        n,
                        failure,
                        status[0],
                        status[2],
                        status[3],
                        last[0],
                        len(winning),
                        " ".join(winning),
                    ]
                )
        stop = None
        for n in names:
            cb = json.loads((d / f"cbba{n}.json").read_text())
            tr = json.loads((d / f"traffic{n}.json").read_text())
            assert (
                cb["guard"]
                and cb["recovery"] == cfg["cbba"]["claim_recovery"]
                and cb["lost_after"] == 6
            )
            assert (
                cb["timer_ns"] == [50000000]
                and tr["stale_after"] == 8
                and cb["use_sim_time"]
                and tr["use_sim_time"]
            )
            assert all(Path(k["config"]).name == expected.name for k in (tr, cb))
            if web:
                assert any(
                    "Integer value is: 250" in f.read_text()
                    for f in d.glob(n + "-nav*.txt")
                )
            assert latest[n] >= 598 and samples[n][0] < 10
            a = list(trace(d, "executor" + n))
            sends = [e for e in a if e[1] == "handle_send"]
            accepted = {e[2] for e in a if e[1] == "accepted" and e[3] == "handle"}
            done = {e[2] for e in a if e[1] == "result"}
            clocks = [e for e in a if e[1] == "clock"]
            state = next((e[2] for e in reversed(a) if e[1] == "commands"), "")
            if n == "r2":
                stop = next((e[0] for e in a if e[1] == "stop"), None)
            server = {e[3] for e in sim if e[1] == "handle_end" and e[2] == n}
            robots.append(
                [
                    name,
                    n,
                    state,
                    round(latest[n] - moved[n], 3),
                    round(longest[n], 3),
                    stopped.get(n),
                    len(sends),
                    sum(not e[2] for e in sends),
                    len(accepted),
                    len(accepted & done),
                    len(server) if not web else None,
                    len(clocks),
                    sum(e[0] == 0 and e[2] > 1 for e in clocks),
                    round(max(abs(e[0] - e[2]) for e in clocks), 4),
                    round(max(y - x for x, y in zip(samples[n], samples[n][1:])), 4),
                ]
            )
        log = (d / "launch.log").read_text()
        assert "ИТОГ" in log

        runtime = log.split("ИТОГ")[0]
        finished = False
        for line in log.splitlines():
            finished |= "ИТОГ" in line
            if (
                "[ERROR]" in line
                or "Traceback" in line
                or "Timed out while waiting for action server" in line
            ):
                errors.append([name, "shutdown" if finished else "run", line.strip()])
        results.append(
            [
                name,
                m["orders_created"],
                m["orders_delivered"],
                len(unique),
                m["duplicates"],
                sum(x - 1 for x in commits.values()),
                len(times) - len(unique),
                m["path_conflicts"],
                same,
                swap,
                near,
                round(closest, 5),
                failure,
                stop,
                sum(t > 300 and e["robot"] != "r2" for t, e in delivered),
                times[-1] if times else None,
                round(max(y - x for x, y in zip([0] + times, times + [600])), 3),
                runtime.count("[ERROR]"),
                runtime.count("acknowledge goal request for follow_path"),
                runtime.count("Traceback"),
            ]
        )
    for name, stream in orders.items():
        if "_fail_" in name:
            other = orders[name.replace("_fail_", "_")]
            checks.append(
                [
                    name,
                    len(stream),
                    len(other),
                    stream == other,
                    sum(a != b for a, b in zip(stream, other)),
                ]
            )
    save(
        out / "runs.csv",
        "run created delivered unique_events duplicates excess_commit excess_delivery counter same swap near min_m fault stop other_after300 last_delivery max_gap errors ack_timeouts tracebacks",
        results,
    )
    save(
        out / "robots.csv",
        "run robot state stationary_s max_stationary_s halt sends unavailable accepted results server_results clocks zero_clock max_clock_gap max_pose_gap",
        robots,
    )
    save(
        out / "deadlines.csv",
        "run robot order failure stop last_bid_rx last_bid_stamp last_heard reset auction published winner delay passed repeated at_failure reason",
        deadlines,
    )
    save(
        out / "orders_check.csv",
        "run count baseline identical differing_common",
        checks,
    )
    save(
        out / "snapshots.csv",
        "run robot fault stop state_r2 order_r2 last_z winner_count orders",
        snapshots,
    )
    save(out / "near.csv", "run pair start end min_m", episodes)
    save(out / "errors.csv", "run phase message", errors)


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
