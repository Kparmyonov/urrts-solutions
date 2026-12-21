"""Use the first complete run of each Webots scenario, preserving rejected runs."""
import csv
import sys
from pathlib import Path
from webots_retry import validate


def main(output, *roots):
    streams = {}
    rows = []
    for mode in ("web", "web_fail"):
        for seed in (7, 8, 9):
            for root in roots:
                d = root / f"{mode}_{seed}"
                try:
                    row, orders = validate(d, mode, seed)
                except (OSError, ValueError, RuntimeError, KeyError) as exc:
                    print(exc, file=sys.stderr)
                    continue
                other = streams.setdefault(seed, orders)
                n = min(len(other), len(orders))
                assert other[:n] == orders[:n], (d, "order prefix differs")
                rows.append(dict(folder=root.name, **row, common=n))
                break
            else:
                raise RuntimeError(f"No valid run for {mode} {seed}")
    with output.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
