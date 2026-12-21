"""Associate an order interrupt with both action UUIDs using host timestamps."""

import json
import sys
from pathlib import Path
from validation_stats import table, save


def analyze(folder):
    events = {}
    for row in table(folder / "actions.csv"):
        key = row["run"], row["robot"]
        events.setdefault(key, []).append(
            (int(row["host_ns"]), row["event"], json.loads(row["detail"]), row["time"])
        )
    result = []
    for key, seq in sorted(events.items()):
        for i, (stamp, kind, data, t) in enumerate(seq):
            if (
                kind != "commands"
                or data[0] != "TO_PICKUP"
                or ["cancel", None] not in data[1]
            ):
                continue
            end = next(
                (k for k in range(i + 1, len(seq)) if seq[k][1] == "commands"), len(seq)
            )
            dest = next(v for cmd, v in data[1] if cmd == "goto")
            old = data[2] or next(
                (
                    v[0]
                    for _, k, v, _ in seq[i:end]
                    if k == "accepted" and v[2].startswith("H")
                ),
                None,
            )
            new = next(
                (v[0] for _, k, v, _ in seq[i:end] if k == "execute" and v[1] == dest),
                None,
            )

            def offset(event, uid, status=None):
                return next(
                    (
                        round((s - stamp) / 1e6, 4)
                        for s, k, v, _ in seq[i:]
                        if k == event
                        and uid
                        and v[0] == uid
                        and (status is None or v[1] == status)
                    ),
                    None,
                )

            a, b = offset("exit", old), offset("execute", new)
            result.append(
                [
                    *key,
                    t,
                    old,
                    new,
                    data[2] is None,
                    offset("cancel_request", old),
                    offset("status", old, 3),
                    offset("clear", old),
                    offset("status", old, 5),
                    a,
                    b,
                    offset("set_goal", new),
                    a < b if a is not None and b is not None else None,
                ]
            )
    save(
        folder / "interrupts.csv",
        "run robot t old new pending cancel_ms canceling_ms clear_ms canceled_ms exit_ms execute_ms set_goal_ms serialized",
        result,
    )


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        analyze(Path(arg))
