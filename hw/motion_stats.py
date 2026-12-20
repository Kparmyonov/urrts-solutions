"""Summarize read-only timing hooks. A grant match is by target and host time."""

import json
import statistics
import sys
from pathlib import Path
from validation_stats import save, trace


def q(values):
    return round(statistics.quantiles(values, n=20)[18], 4) if len(values) > 1 else None


def analyze(root, out):
    out.mkdir(exist_ok=True, parents=True)
    stats, actions, pairs = [], [], []
    for file in sorted(
        set(root.rglob("result.json")) | set(root.glob("*/result.json"))
    ):
        d = file.parent
        if not (d / "sim.jsonl.gz").exists():
            continue
        run = str(d.relative_to(root))
        m = json.loads(file.read_text())
        sim = list(trace(d, "sim"))
        by_target = {}
        preempt = race = late = all_grants = empty = old = 0
        age, relay, delay, interval = [], [], [], []
        for t, k, *rest in sim:
            if k == "relay":
                relay.append(t - rest[1])
        for n in sorted(m["states"]):
            last_goal = None
            last_rx = {}
            states = {}
            previous = None
            events = sorted(
                [*trace(d, "executor" + n), *trace(d, "traffic" + n)],
                key=lambda e: e[-1],
            )
            for e in events:
                t, k, *v = e
                if k == "tick":
                    if previous is not None:
                        interval.append(t - previous)
                    previous = t
                if k == "receive":
                    other, stamp = v[:2]
                    age.append(t - stamp)
                    old += stamp < last_rx.get(other, -1)
                    last_rx[other] = stamp
                    states[other, stamp] = v[2:4]
                if k == "grant":
                    cell, since, fresh = v[:3]
                    all_grants += 1
                    empty += not fresh
                    delay.append(t - since)
                    by_target.setdefault((n, tuple(cell)), []).append(
                        (
                            e[-1],
                            t,
                            fresh,
                            dict(last_rx),
                            since,
                            {
                                peer: states.get((peer, stamp))
                                for peer, stamp in fresh.items()
                            },
                        )
                    )
                if k == "commands" and v[0] == "TO_PICKUP" and ["cancel", None] in v[1]:
                    preempt += 1
                if k == "set_goal":
                    last_goal = v[0]
                if k == "clear" and v[0] != last_goal:
                    race += 1
                if k == "exit" and last_goal and v[0] != last_goal:
                    late += 1
                if k in (
                    "execute",
                    "set_goal",
                    "exit",
                    "clear",
                    "cancel_request",
                    "status",
                    "canceled",
                    "accepted",
                    "result",
                    "route",
                    "commands",
                ):
                    actions.append(
                        [run, n, t, e[-1], k, json.dumps(v[:-1], ensure_ascii=False)]
                    )
        same = swap = 0
        for t, k, *v in sim:
            if k not in ("same", "swap") or t > m["duration"]:
                continue
            same += k == "same"
            swap += k == "swap"
            a, b = v[0][:2], v[0][2:]
            candidates = []
            for n, peer, cell in ((a, b, v[1]), (b, a, v[2])):
                hit = next(
                    (
                        x
                        for x in reversed(by_target.get((n, tuple(cell)), []))
                        if x[0] <= v[-1]
                    ),
                    None,
                )
                if hit:
                    host, grant, fresh, rx, since, view = hit
                    candidates.append(
                        (
                            host,
                            n,
                            grant,
                            peer in fresh,
                            round(grant - rx[peer], 4) if peer in rx else None,
                            since,
                            fresh.get(peer),
                            view.get(peer),
                        )
                    )
            row = max(candidates)[1:] if candidates else [""] * 7
            earlier = min(candidates)[1:] if len(candidates) == 2 else [""] * 7
            pairs.append([run, t, k, v[0], v[1], v[2], v[3], *row, *earlier])
        stats.append(
            [
                run,
                m["scale"],
                m["orders_delivered"],
                m["duplicates"],
                same,
                swap,
                preempt,
                race,
                late,
                all_grants,
                empty,
                old,
                q(age),
                q(relay),
                q(delay),
                q(interval),
            ]
        )
    save(
        out / "motion.csv",
        "run scale deliveries duplicates same swap preempt late_clear late_exit grants empty reordered age95 relay95 wait95 tick95",
        stats,
    )
    save(out / "actions.csv", "run robot time host_ns event detail", actions)
    save(
        out / "conflicts.csv",
        "run time kind pair cell1 cell2 distance latest_robot grant peer_fresh peer_age since confirmed_stamp view previous_robot previous_grant previous_fresh previous_age previous_since previous_stamp previous_view",
        pairs,
    )


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
