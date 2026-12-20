"""Replay targeted Sim2D evidence. Run with the FINAL20_OUT directory."""
import csv
import gzip
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
config = Path(__file__).parent / "final_configs/warehouse.yaml"


def trace(folder, name):
    with gzip.open(folder / (name + ".jsonl.gz")) as f:
        return [json.loads(line) for line in f]


def check_r4(seed):
    d = root / f"r4_{seed}"
    assert (d / "config.yaml").read_bytes() == config.read_bytes()
    result = json.loads((d / "result.json").read_text())
    assert result["seed"] == seed and result["time"] >= 11
    assert result["faults"] == "2:r2:stop"
    stop = next(row for row in trace(d, "sim") if row[1:4] == ["inject", "r2", "stop"])
    assert any(row[1:4] == ["stop", "IDLE", None] for row in trace(d, "executorr2"))
    snapshots = {}
    for robot in ("r1", "r2", "r3", "r4"):
        snapshots[robot] = [row for row in trace(d, "cbba" + robot) if row[1] == "z"]
    # Monotonic host timestamps disambiguate events on the same simulation tick.
    before = {r: [row for row in rows if row[-1] < stop[-1]][-1][2]
              for r, rows in snapshots.items()}
    wins = [o for o, w in before["r2"].items() if w == "r2"]
    assert wins
    with (d / "orders.csv").open() as f:
        orders = {row["id"]: row for row in csv.DictReader(f)}
    for oid in wins:
        assert not orders[oid]["committed"] or float(orders[oid]["committed"]) > stop[0]
        for r in ("r1", "r3", "r4"):
            assert before[r][oid] == "r2"
            after = [row for row in snapshots[r] if row[-1] > stop[-1]]
            # Require a real replacement bid, not disappearance from the bundle.
            t, _, z, _ = next(row for row in after if row[2].get(oid) in ("r1", "r3", "r4"))
            assert all(row[2].get(oid) != "r2" for row in after if row[0] >= t)
            elapsed = round(t - stop[0], 9)
            assert 0 <= elapsed <= 6
            print(f"{seed},{oid},{r},{stop[0]:.2f},{t:.2f},{z[oid]},{elapsed:.2f}")


def check_double():
    d = root / "double_7"
    assert (d / "config.yaml").read_bytes() == config.read_bytes()
    events = [json.loads(line) for line in (d / "events.ndjson").read_text().splitlines()]
    case = [e for e in events if e["order"].split("~")[0] == "o001"]
    assert all(e["order"] == "o001" for e in case)
    assert [e["event"] for e in case] == ["committed", "committed", "yielded", "delivered"]
    a, b, lost, done = case
    assert {a["robot"], b["robot"]} == {"r1", "r2"}
    assert done["robot"] == lost["winner"] != lost["robot"]
    assert any(e["robot"] == lost["robot"] and e["event"] == "committed"
               and e["time"] > lost["time"] for e in events)
    result = json.loads((d / "result.json").read_text())
    assert result["duplicates"] == result["resolved"] == 1
    assert result["time"] >= 98 and result["seed"] == 7
    assert result["releases"] == 0
    assert (lost["time"] < done["time"] and done["robot"] in {"r1", "r2"})
    with (d / "orders.csv").open() as f:
        assert next(row for row in csv.DictReader(f) if row["id"] == "o001")["reissues"] == "0"


if __name__ == "__main__":
    print("seed,order,observer,stop_s,bid_s,winner,elapsed_s")
    for seed in (7, 8, 9):
        check_r4(seed)
    check_double()
