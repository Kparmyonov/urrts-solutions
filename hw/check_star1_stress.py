"""Summarize six paired runs, using a repeat only for a short observation."""
import csv
import json
import sys
from pathlib import Path


def summarize(root):
    fields = ("seed", "time", "orders_created", "orders_delivered", "duplicates",
              "prevented", "resolved", "path_conflicts")
    rows = []
    for mode in ("base", "guard"):
        for seed in (7, 8, 9):
            folder = root / f"{mode}_{seed}"
            data = json.loads((folder / "result.json").read_text())
            if not 598 <= data["time"] <= 603:
                folder = root / f"{mode}_{seed}_repeat"
                data = json.loads((folder / "result.json").read_text())
            assert data["seed"] == seed and not data["faults"]
            assert 598 <= data["time"] <= 603
            log = (folder / "launch.log").read_text().split("ИТОГ")[0]
            assert "[ERROR]" not in log and "Traceback" not in log
            assert log.count("STAR1_YIELD ") == data["prevented"]
            if mode == "guard":
                assert "STAR1_CLAIM " in log
            rows.append([folder.name, *(data[k] for k in fields)])
    with (root / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["run", *fields])
        writer.writerows(rows)


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
