"""Stationary tails per active robot, including single stalls while peers move."""

import json
import sys
from pathlib import Path
from validation_stats import table, save, trace


def analyze(root, out):
    result = []
    for path in sorted(root.rglob("result.json")):
        d = path.parent
        data = json.loads(path.read_text())
        previous, moved = {}, {}
        for r in table(d / "positions.csv"):
            n = r["robot"]
            pos = r["x"], r["y"]
            end = float(r["t"])
            if pos != previous.get(n):
                moved[n] = end
            previous[n] = pos
        for n, state in sorted(data["states"].items()):
            if (
                state[0]
                not in ("TO_DROP", "TO_PICKUP", "TO_HOME", "LOADING", "UNLOADING")
                or end - moved[n] < 30
            ):
                continue
            events = [
                e
                for e in trace(d, "traffic" + n)
                if e[0] <= end and e[1] in ("set_goal", "clear", "route", "exit")
            ]
            goal = next((e for e in reversed(events) if e[1] == "set_goal"), None)
            if goal is None:
                continue
            clear = next(
                (
                    e
                    for e in events
                    if e[-1] > goal[-1] and e[1] == "clear" and e[2] != goal[2]
                ),
                None,
            )
            last = next((e for e in reversed(events) if e[1] == "route"), None)
            result.append(
                [
                    str(d.relative_to(root)),
                    n,
                    *state,
                    round(end - moved[n], 3),
                    goal[0],
                    goal[2],
                    clear[2] if clear else None,
                    last[2] if last else None,
                    len(last[3]) if last else None,
                    last[5] if last else None,
                ]
            )
    save(
        out / "idle.csv",
        "run robot state order stationary last_goal goal_id late_clear_id want remaining active",
        result,
    )


if __name__ == "__main__":
    analyze(*map(Path, sys.argv[1:]))
