"""Recompute the acceptance tables from the raw validation directories."""

import csv
import gzip
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


def trace(d, name):
    with gzip.open(d / (name + ".jsonl.gz"), "rt") as f:
        for line in f:
            yield json.loads(line)


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def save(file, fields, rows):
    with file.open("w") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(fields.split())
        out.writerows(rows)


def fault_rows(d, sim, names):
    # Compare model times in integer ns. Host monotonic stamps only order
    # callbacks from different processes. Never use them as model seconds.
    failure = next(e for e in sim if e[1] == "inject" and e[3] == "stop")
    t = failure[0]
    stop = next((x[0] for x in trace(d, "executorr2") if x[1] == "stop"), None)
    for n in names:
        if n == "r2":
            continue
        data = list(trace(d, "cbba" + n))
        initial = {}
        for e in data:
            if e[1] == "z" and e[-1] <= failure[-1]:
                initial = e[2]
        relevant = {o for o, w in initial.items() if w == "r2"}
        seen = set()
        for i, e in enumerate(data):
            if e[1] != "reset" or e[-1] < failure[-1]:
                continue
            oid = e[2]
            assert e[4:6] == ["", 0]
            direct = next(
                (p for p in reversed(data[:i]) if p[1] == "rx" and oid in p[3]), None
            )
            auction = next(
                (p for p in data[i + 1 :] if p[1] == "auction" and p[2] == oid), None
            )
            pub = next((p for p in data[i + 1 :] if p[1] == "z"), None)
            assert auction and pub and e[-1] <= auction[-1] <= pub[-1]
            ns = round(auction[0] * 1e9) - round(t * 1e9)
            yield [
                d.name,
                n,
                oid,
                t,
                stop,
                direct[0] if direct else None,
                round(direct[2], 9) if direct else None,
                e[3],
                e[0],
                auction[0],
                pub[0],
                pub[2].get(oid, "removed"),
                ns / 1e9,
                int(ns <= 6000000000),
                int(oid in seen),
                int(oid in relevant),
                "reset",
            ]
            seen.add(oid)
        for oid in sorted(relevant - seen):
            change = next(
                (
                    p
                    for p in data
                    if p[1] == "z" and p[-1] > failure[-1] and p[2].get(oid) != "r2"
                ),
                None,
            )
            yield [
                d.name,
                n,
                oid,
                t,
                stop,
                None,
                None,
                None,
                None,
                None,
                change[0] if change else None,
                change[2].get(oid, "removed") if change else None,
                None,
                None,
                0,
                1,
                "other" if change else "unresolved",
            ]


def agreement(d, orders, names):
    """Two complete successive epochs of matching, non-empty local winners."""
    rounds = defaultdict(dict)
    for name in names:
        for t, kind, *fields in trace(d, "cbba" + name):
            if kind == "z":
                rounds[round(t * 2)][name] = (t, fields[0])
    for row in orders:
        oid = row["id"]
        prev = None
        delay = None
        for epoch, views in sorted(rounds.items()):
            times = [t for t, z in views.values()]
            if max(times) >= float(row["committed"] or "inf"):
                break
            if len(views) != len(names) or max(times) - min(times) > 0.2:
                continue
            winners = {z.get(oid) for t, z in views.values()}
            if len(winners) == 1 and (w := winners.pop()):
                if prev == (epoch - 1, w):
                    delay = round(max(times) - float(row["created"]), 4)
                    break
                prev = epoch, w
        yield [d.name, oid, delay, row["created"], row["committed"], row["delivered"]]


def summarize(root, out):
    agree = []
    summary, deadlines, queue, grants = [], [], [], []
    for file in sorted(root.glob("*/result.json")):
        d = file.parent
        if not (d / "sim.jsonl.gz").exists():
            continue
        m = json.loads(file.read_text())
        sim = list(trace(d, "sim"))
        names = sorted(m["states"])
        if m["case"].startswith("r4") or m["case"] == "profile_fail":
            deadlines.extend(fault_rows(d, sim, names))
        events = [e for e in trace(d, "events") if e[1] == "event"]
        orders = table(d / "orders.csv")
        if m["case"].startswith("radio"):
            agree.extend(agreement(d, orders, names))
        deliveries = Counter(
            e[2]["order"].split("~")[0] for e in events if e[2]["event"] == "delivered"
        )
        commits = Counter(e[2]["order"] for e in events if e[2]["event"] == "committed")
        stops = [e for n in names for e in trace(d, "executor" + n) if e[1] == "stop"]
        failures = [v for v in sim if v[1] == "inject" and v[3] == "stop"]
        if m["duration"] == 190:
            for o in orders:
                oid = o["id"]
                history = [e[2] for e in events if e[2]["order"].split("~")[0] == oid]
                states = [
                    n + "=" + state
                    for n, (state, order) in m["states"].items()
                    if order.split("~")[0] == oid
                ]
                status = (
                    "delivered"
                    if deliveries[oid]
                    else ",".join(states) or ("open" if not o["committed"] else "check")
                )
                queue.append(
                    [
                        d.name,
                        oid,
                        status,
                        deliveries[oid],
                        o["reissues"],
                        " ".join(
                            h["robot"] + ":" + h["event"] + ":" + h["order"]
                            for h in history
                        ),
                    ]
                )
        ages = []
        empty = total = 0
        for n in names:
            last = {}
            for e in trace(d, "traffic" + n):
                if e[1] == "receive":
                    ages.append(e[0] - e[3])
                    last[e[2]] = e[3]
                if e[1] == "grant":
                    total += 1
                    empty += not e[4]
                    if not e[4]:
                        grants.append(
                            [
                                d.name,
                                n,
                                e[0],
                                str(e[2]),
                                round(e[0] - max(last.values()), 4) if last else None,
                            ]
                        )
        counts = Counter(e[1] for e in sim if e[0] <= m["duration"])
        overlap = sum(
            e[1] == "same" and e[5] == 0 and e[0] <= m["duration"] for e in sim
        )
        far = sum(
            e[1] == "same" and e[5] >= 0.25 and e[0] <= m["duration"] for e in sim
        )
        claims = (d / "launch.log").read_text()
        summary.append(
            [
                d.name,
                m["scale"],
                m["duration"],
                m["time"],
                m["orders_created"],
                m["orders_delivered"],
                m["orders_open"],
                m["releases"],
                m["duplicates"],
                sum(v - 1 for v in commits.values()),
                sum(v - 1 for v in deliveries.values()),
                m["path_conflicts"],
                counts["same"],
                counts["swap"],
                counts["near"],
                overlap,
                far,
                total,
                empty,
                round(statistics.quantiles(ages, n=20)[18], 4)
                if len(ages) > 1
                else None,
                failures[0][0] if failures else None,
                stops[0][0] if stops else None,
                stops[0][2] if stops else "",
                claims.count("STAR1_CLAIM "),
                claims.count("STAR1_YIELD "),
            ]
        )
    out.mkdir(exist_ok=True)
    save(
        out / "runs.csv",
        "run scale duration metric_time created delivered open releases duplicates repeat_commit repeat_delivery path_conflicts same swap near overlap far grants empty_grants age_p95 failure stop state claims yields",
        summary,
    )
    save(
        out / "deadlines.csv",
        "run robot order failure stop last_bid_rx last_bid_stamp last_heard reset auction published winner delay passed repeated at_failure reason",
        deadlines,
    )
    save(out / "queue.csv", "run order status deliveries reissues events", queue)
    save(out / "empty_grants.csv", "run robot t target newest_age", grants)
    save(out / "agreement.csv", "run order delay created committed delivered", agree)
    groups = defaultdict(list)
    for row in table(out / "runs.csv"):
        groups[row["run"].rsplit("_", 1)[0]].append(row)
    for case, rows in groups.items():
        print(
            case,
            len(rows),
            *[
                sum(int(r[k]) for r in rows)
                for k in (
                    "delivered",
                    "duplicates",
                    "path_conflicts",
                    "same",
                    "swap",
                    "near",
                    "overlap",
                    "far",
                    "empty_grants",
                    "grants",
                )
            ],
            [r["age_p95"] for r in rows],
        )


if __name__ == "__main__":
    summarize(*map(Path, sys.argv[1:]))
