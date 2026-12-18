"""Star 5. Run in a sourced ROS 2 workspace."""
import csv
import json
import copy
import subprocess
from pathlib import Path

import yaml

hw = Path(__file__).resolve().parent
base = hw / "urrts_ws/src/urrts_bringup/config/warehouse.yaml"
out = hw.parent / "reports/hw/star5_x8"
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
                   "time_scale:=8", "traffic:=true", f"log_dir:={folder}"]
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
    marker.touch()
    return row


for mode, fast in [("uniform", []), ("fast12", ["r1", "r2"]), ("fast34", ["r3", "r4"])]:
    current = copy.deepcopy(config)
    robots, cbba = current["robots"], current["cbba"]
    robots["speed_by_robot"] = {r: 2 * robots["speed"] for r in fast}
    cbba["capacity_by_robot"] = {r: 2 * cbba["capacity"] for r in fast}
    cfg = out / (mode + ".yaml")
    if cfg.exists() and yaml.safe_load(cfg.read_text()) != current:
        raise ValueError(f"Different configuration already present: {cfg}")
    cfg.write_text(yaml.safe_dump(current, sort_keys=False))
    for seed in (7, 8, 9):
        print(mode, seed, flush=True)
        row = run(mode, seed, cfg)
        folder = out / f"{mode}_seed_{seed}"
        with (folder / "orders.csv").open() as stream:
            orders = list(csv.DictReader(stream))
        for robot in robots["names"]:
            mine = [o for o in orders if o["robot"] == robot]
            row[robot + "_assigned"] = len(mine)
            row[robot + "_delivered"] = sum(bool(o["delivered"]) for o in mine)
        rows.append(row)
        write_csv("summary.csv", rows)
        print(row, flush=True)
