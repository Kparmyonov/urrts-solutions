"""Variant 7. Run inside the sourced ROS 2 workspace with python3 hw/run_radio.py."""
import csv
import json
import statistics
import subprocess
from pathlib import Path

import yaml

hw = Path(__file__).resolve().parent
base = hw / "urrts_ws/src/urrts_bringup/config/warehouse.yaml"
out = hw.parent / "reports/hw/radio_x2"
out.mkdir(parents=True, exist_ok=True)
config = yaml.safe_load(base.read_text())
fields = ["orders_created", "orders_delivered", "throughput_per_min", "lead_time_mean",
          "wait_commit_mean", "duplicates", "releases", "path_conflicts"]
rows = []


def write_csv(name, records):
    tmp = out / (name + ".tmp")
    with tmp.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    tmp.replace(out / name)


def run(percent, seed, cfg):
    folder = out / f"drop_{percent:02d}_seed_{seed}"
    marker = folder / "complete"
    if not marker.exists():
        if folder.exists():
            index = 1
            while (out / f"{folder.name}_partial_{index}").exists():
                index += 1
            folder.rename(out / f"{folder.name}_partial_{index}")
        folder.mkdir()
        command = ["ros2", "launch", "urrts_bringup", "fleet_sim.launch.py",
                   f"config:={cfg}", f"seed:={seed}", "duration:=600",
                   "time_scale:=2", "traffic:=true", f"log_dir:={folder}"]
        with (folder / "launch.log").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    data = json.loads((folder / "result.json").read_text())
    if data["seed"] != seed or not 598 <= data["time"] <= 603 or data["faults"]:
        raise ValueError(f"Check parameters or duration in {folder}")
    for name in ("positions.csv", "orders.csv"):
        with (folder / name).open() as stream:
            if next(csv.DictReader(stream), None) is None:
                raise ValueError(f"Empty {folder / name}")
    row = {"drop_pct": percent, "seed": seed, **{key: data[key] for key in fields}}
    marker.touch()
    return row


summary = []
for percent in range(0, 51, 10):
    cfg = out / f"radio_{percent:02d}.yaml"
    config["robots"]["radio_drop"] = percent / 100
    if cfg.exists() and yaml.safe_load(cfg.read_text()) != config:
        raise SystemExit(f"Configuration changed. Archive {out} before restarting.")
    cfg.write_text(yaml.safe_dump(config, sort_keys=False))
    for seed in (7, 8, 9):
        print(f"[{len(rows)+1}/18] loss={percent}% seed={seed}", flush=True)
        row = run(percent, seed, cfg)
        rows.append(row)
        write_csv("runs.csv", rows)
        print(row, flush=True)
    stats = {"drop_pct": percent}
    for key in fields:
        values = [r[key] for r in rows[-3:] if r[key] is not None]
        stats[key + "_n"] = len(values)
        stats[key + "_mean"] = statistics.mean(values) if values else None
        stats[key + "_sd"] = statistics.stdev(values) if len(values) > 1 else None
    summary.append(stats)
    write_csv("summary.csv", summary)
print("Completed 18 runs:", out)
