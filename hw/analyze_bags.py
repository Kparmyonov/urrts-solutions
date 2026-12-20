"""Run inside sourced Jazzy. Arguments: recording root, output directory."""

import csv
import json
import sys
import re
from collections import defaultdict, Counter
from pathlib import Path

import rosbag2_py as bag
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
import yaml


def analyze(d):
    reader = bag.SequentialReader()
    reader.open(
        bag.StorageOptions(uri=str(d / "bag"), storage_id="mcap"),
        bag.ConverterOptions("", ""),
    )
    types = {x.name: get_message(x.type) for x in reader.get_all_topics_and_types()}
    ticks = defaultdict(dict)
    events, incoming, assigned = [], defaultdict(list), []
    stop = None
    now = conflicts = 0
    while reader.has_next():
        topic, raw, _ = reader.read_next()
        if topic.endswith("/pose") or topic.endswith("/executor"):
            continue
        msg = deserialize_message(raw, types[topic])
        if topic == "/clock":
            now = round(msg.clock.sec + msg.clock.nanosec * 1e-9, 3)
        elif topic == "/r2/stop":
            stop = now
        elif topic == "/fleet/events":
            events.append((now, json.loads(msg.data)))
        elif topic.endswith("/assign"):
            assigned.append((topic.split("/")[1], json.loads(msg.data)["id"]))
        elif topic == "/sim/conflicts":
            conflicts = max(conflicts, msg.data)
        elif topic.endswith(("radio_in", "radio_out")) and msg.topic == "cbba":
            state = json.loads(msg.payload)
            t = round(state["stamp"], 3)
            if topic.endswith("out"):
                ticks[round(t * 2)][msg.sender] = (t, state["z"])
            elif msg.sender == "r2":
                incoming[topic.split("/")[1]].append(t)
    cfg = yaml.safe_load((d / "config.yaml").read_text())
    m = json.loads((d / "result.json").read_text())
    with (d / "orders.csv").open() as f:
        orders = list(csv.DictReader(f))
    stop_msg = stop
    if m["faults"]:
        stop = float(
            re.search(
                r"\[t=([0-9.]+)\] отказ stop у r2", (d / "launch.log").read_text()
            ).group(1)
        )
    assert m["seed"] == int(d.name.split("_")[-1])
    batch = orders[: cfg["orders"]["first_batch"]]
    commits = [(e["robot"], e["order"]) for _, e in events if e["event"] == "committed"]
    delivered = [
        e["order"].split("~")[0] for _, e in events if e["event"] == "delivered"
    ]
    assert len(set(delivered)) == m["orders_delivered"] and Counter(commits) == Counter(
        assigned
    ), d
    assert conflicts == m["path_conflicts"] and len(batch) == 6
    common = {}
    for k, states in ticks.items():
        stamps = [v[0] for v in states.values()]
        if len(states) == 4 and max(stamps) - min(stamps) <= 0.2:
            common[k] = (max(stamps), [v[1] for v in states.values()])
    if stop is None:
        for o in batch:
            oid = o["id"]
            prev = None
            delay = ""
            for k, (t, z) in sorted(common.items()):
                winners = {v.get(oid) for v in z}
                if len(winners) != 1 or not next(iter(winners)):
                    continue
                w = winners.pop()
                if prev == (k - 1, w) and t < float(o["committed"] or "inf"):
                    delay = round(t - float(o["created"]), 3)
                    break
                prev = k, w
            convergence.writerow([d.name, oid, delay, len(common)])
    else:
        for n in ("r1", "r3", "r4"):
            series = sorted(row[n] for row in ticks.values() if n in row)
            before = [(t, z) for t, z in series if t <= stop + 0.1]
            if not before:
                continue
            t0, z = before[-1]
            for oid, w in z.items():
                if w == "r2":
                    change = next(
                        (
                            (t, v[oid])
                            for t, v in series
                            if t > t0 and oid in v and v[oid] != w
                        ),
                        None,
                    )
                    resets.writerow(
                        [
                            d.name,
                            n,
                            oid,
                            stop,
                            max(incoming[n], default=""),
                            t0,
                            *(change or ("", "")),
                            round(change[0] - stop, 3) if change else "",
                        ]
                    )
    summary.writerow(
        [
            d.name,
            cfg["robots"]["radio_drop"],
            len(commits),
            len(set(n for n, _ in commits)),
            len(delivered),
            len(delivered) - len(set(delivered)),
            m["duplicates"],
            conflicts,
            stop,
            stop_msg,
            sum(t > (stop or 0) and e["event"] == "delivered" for t, e in events),
            m["wait_commit_mean"],
            m["throughput_per_min"],
        ]
    )
    for t, e in events:
        timeline.writerow([d.name, t, e["robot"], e["event"], e["order"]])


root, out = map(Path, sys.argv[1:])
out.mkdir(exist_ok=True)


def writer(name, header):
    w = csv.writer((out / (name + ".csv")).open("w"), lineterminator="\n")
    w.writerow(header.split())
    return w


summary = writer(
    "bags",
    "run drop commits agents deliveries repeated duplicates conflicts stop stop_msg after_start_or_stop wait throughput",
)
convergence = writer("convergence", "run order seconds complete_rounds")
resets = writer("reset", "run agent order stop last_in last_before change winner delay")
timeline = writer("events", "run clock robot event order")
for meta in sorted(root.glob("*/bag/metadata.yaml")):
    analyze(meta.parents[1])

# Compare order streams with the same seed across increasing loss levels.
for seed in [7, 8, 9]:
    reference = None
    for drop in range(0, 51, 10):
        with (root / f"{drop}_{seed}" / "orders.csv").open() as f:
            rows = list(csv.DictReader(f))
        stream = [
            (
                r["id"],
                r["pickup"],
                r["drop"],
                round(float(r["created"]) - float(rows[0]["created"]), 3),
            )
            for r in rows
        ]
        if reference is None:
            reference = stream
        assert stream == reference, (seed, drop, stream, reference)
    print(seed, len(reference))
