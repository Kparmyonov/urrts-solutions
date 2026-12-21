"""Measure actual injection phase relative to adjacent local CBBA publications."""

from pathlib import Path
import sys
from validation_stats import table, save, trace


def analyze(root, out):
    results = []
    for r in table(out / "deadlines.csv"):
        if r["reason"] != "reset":
            continue
        d = root / r["run"]
        failure = next(e[-1] for e in trace(d, "sim") if e[1] == "inject")
        stamps = [e[-1] for e in trace(d, "cbba" + r["robot"]) if e[1] == "z"]
        lo = max(t for t in stamps if t < failure)
        hi = min(t for t in stamps if t >= failure)
        results.append(
            [
                r["run"],
                r["robot"],
                r["order"],
                r["failure"],
                round((failure - lo) / 1e6, 3),
                round((hi - lo) / 1e6, 3),
                round((failure - lo) / (hi - lo), 5),
                r["delay"],
                r["passed"],
            ]
        )
    save(
        out / "phases.csv",
        "run robot order model_fault offset_ms interval_ms fraction delay passed",
        results,
    )


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
