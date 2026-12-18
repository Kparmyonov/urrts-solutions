"""Star 1. Run in a sourced ROS 2 workspace."""
import csv
import json
import argparse
import subprocess
from pathlib import Path

import yaml

hw = Path(__file__).resolve().parent
base = hw / "urrts_ws/src/urrts_bringup/config/warehouse.yaml"
parser = argparse.ArgumentParser()
parser.add_argument("--radius", type=float, default=3.0)
parser.add_argument("--pilot", action="store_true", help="run only seed 7")
args = parser.parse_args()
if not 0 < args.radius <= 10:
    parser.error("Choose a positive radius up to 10 m")
out = hw.parent / "reports/hw/star1_stress" / f"range_{args.radius:g}"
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


def run(mode, seed, cfg):
    folder = out / f"{mode}_seed_{seed}"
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
                   "time_scale:=4", "traffic:=true", f"log_dir:={folder}"]
        with (folder / "launch.log").open("w") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
    data = json.loads((folder / "result.json").read_text())
    if data["seed"] != seed or not 598 <= data["time"] <= 603 or data["faults"]:
        raise ValueError(f"Check parameters or duration in {folder}")
    for name in ("positions.csv", "orders.csv"):
        with (folder / name).open() as stream:
            if next(csv.DictReader(stream), None) is None:
                raise ValueError(f"Empty {folder / name}")
    row = {"mode": mode, "seed": seed, **{key: data[key] for key in fields}}
    log = (folder / "launch.log").read_text(errors="replace")
    row["claims"] = log.count("STAR1_CLAIM ")
    row["yields"] = log.count("STAR1_YIELD ")
    if mode == "guard" and not row["claims"]:
        raise RuntimeError("No guarded claims recorded. Check build, config and launch.log")
    marker.touch()
    return row


config["robots"]["radio_range"] = args.radius
config["robots"]["radio_drop"] = 0.0
config["robots"]["radio_latency"] = 4.0
config["orders"]["first_batch"] = 1
config["orders"]["rate"] = 0.01
for seed in ([7] if args.pilot else [7, 8, 9]):
    pair = []
    for mode in ("base", "guard"):
        config["cbba"]["claim_guard"] = mode == "guard"
        cfg = out / (mode + ".yaml")
        if cfg.exists() and yaml.safe_load(cfg.read_text()) != config:
            raise ValueError(f"Different configuration already present: {cfg}")
        cfg.write_text(yaml.safe_dump(config, sort_keys=False))
        print(mode, seed, args.radius, flush=True)
        row = run(mode, seed, cfg)
        folder = out / f"{mode}_seed_{seed}"
        with (folder / "orders.csv").open() as stream:
            orders = list(csv.DictReader(stream))
        pair.append([(r["id"], r["pickup"], r["drop"],
                      round(float(r["created"]) - float(orders[0]["created"]), 3))
                     for r in orders])
        rows.append(row)
        write_csv("pilot.csv" if args.pilot else "summary.csv", rows)
        print(row, flush=True)
    if pair[0] != pair[1]:
        raise RuntimeError(f"Different input streams for seed {seed}")
    if not rows[-1]["orders_delivered"]:
        print("WARNING: no deliveries, check connectivity")
if not any(r["duplicates"] for r in rows if r["mode"] == "base"):
    print("No baseline duplicates. Repeat at a shorter radius.")
