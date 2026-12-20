"""Read-only Python 3.12 probes for the validation launcher. No node files patched."""

import inspect
import json
import math
import sys
import time
from itertools import combinations
from pathlib import Path


def observe(role, directory, robot):
    from urrts_sim.sim2d_node import Sim2D
    from urrts_fleet.cbba_node import CbbaNode
    from urrts_fleet.executor_node import ExecutorNode
    from urrts_fleet.traffic_node import TrafficNode
    from urrts_fleet.traffic_core import Traffic
    from urrts_fleet.cbba_core import CbbaAgent

    log = (directory / (role + robot + ".jsonl")).open("x", buffering=1)

    def emit(t, key, *args):
        print(
            json.dumps(
                [round(t, 9), key, *args, time.monotonic_ns()], separators=(",", ":")
            ),
            file=log,
        )

    mon = sys.monitoring
    tool = mon.PROFILER_ID
    mon.use_tool_id(tool, "warehouse observer")
    hooks = {}

    def watch(fun, event, callback):
        hooks[fun.__code__, event] = callback
        mon.set_local_events(
            tool, fun.__code__, mon.get_local_events(tool, fun.__code__) | event
        )

    def handler(event):
        def call(code, offset, *rest):
            hooks[code, event](sys._getframe(1).f_locals, offset, *rest)

        return call

    start, end, line = mon.events.PY_START, mon.events.PY_RETURN, mon.events.LINE
    for event in (start, end, line):
        mon.register_callback(tool, event, handler(event))
    if __import__("os").getenv("MOTION_TRACE"):
        from motion_probe import install

        install(role, watch, emit, start, end, line)
        if role == "traffic" and __import__("os").getenv("PREEMPT_TEST"):
            install("executor", watch, emit, start, end, line)
    if role == "world":
        from urrts_webots.world_node import World

        def world_inject(v, _):
            emit(v["self"].now(), "inject", v["req"].robot, v["req"].fault)

        watch(World.on_inject, start, world_inject)
    if role == "sim":

        def handle(v, _):
            emit(
                v["self"].t,
                "handle_start",
                v["name"],
                bytes(v["gh"].goal_id.uuid).hex(),
            )

        def handled(v, _, res):
            emit(
                v["self"].t,
                "handle_end",
                v["name"],
                bytes(v["gh"].goal_id.uuid).hex(),
                res.success,
            )

        watch(Sim2D._exec_handle, start, handle)
        watch(Sim2D._exec_handle, end, handled)
        # The next callback after the assignment may be outside the lock.
        # Sample the line itself, while the simulator holds the model lock.
        lines, first = inspect.getsourcelines(Sim2D.on_inject)
        at = {
            first + i
            for i, s in enumerate(lines)
            if "r.stopped = True" in s or "r.muted =" in s
        }

        def inject(v, n):
            if n in at:
                emit(v["self"].t, "inject", v["req"].robot, v["req"].fault)

        watch(Sim2D.on_inject, line, inject)
        close = set()

        def step(v, _):
            sim = v["self"]
            for a, b in combinations(sim.robots.values(), 2):
                key = a.name + b.name
                same = a.cell == b.cell
                swap = (
                    a.cell == b.prev_cell
                    and b.cell == a.prev_cell
                    and a.cell != a.prev_cell
                )
                distance = math.hypot(a.x - b.x, a.y - b.y)
                if (same and (a.cell != a.prev_cell or b.cell != b.prev_cell)) or swap:
                    emit(
                        sim.t,
                        "swap" if swap else "same",
                        key,
                        a.cell,
                        b.cell,
                        round(distance, 4),
                    )
                if distance < 0.25:
                    if key not in close:
                        emit(sim.t, "near", key)
                        close.add(key)
                elif key in close:
                    close.remove(key)
                    emit(sim.t, "apart", key)

        watch(Sim2D.count_conflicts, start, step)
    if role == "executor":

        def handle_request(v, _):
            n = v["self"]
            emit(n.now(), "handle_send", n.handle_client.server_is_ready(), v["pick"])

        watch(ExecutorNode.send_handle, start, handle_request)
        last_pose = [-1]

        def clock(v, _):
            n = v["self"]
            stamp = v["msg"].header.stamp
            if stamp.sec != last_pose[0]:
                last_pose[0] = stamp.sec
                emit(
                    n.now(),
                    "clock",
                    stamp.sec + stamp.nanosec / 1e9,
                    n.handle_client.server_is_ready(),
                )

        watch(ExecutorNode.on_pose, start, clock)

        def dispatched(v, _):
            if v["event"][0] == "stop":
                n = v["self"]
                emit(n.now(), "stop", n.fsm.state, n.fsm.order)

        watch(ExecutorNode.dispatch, start, dispatched)
    if role == "cbba":

        def rx(v, _):
            p = v["pkt"]
            if p.topic == "cbba" and p.sender == "r2":
                s = json.loads(p.payload)
                emit(
                    v["self"].now(),
                    "rx",
                    s["stamp"],
                    [o for o, w in s["z"].items() if w == "r2"],
                )

        watch(CbbaNode.on_radio, start, rx)
        previous = {}

        def before(v, _):
            a = v["self"]
            previous.clear()
            previous.update(
                {o: w for o, w in a.z.items() if w == "r2" and o in a.orders}
            )

        watch(CbbaAgent.forget_silent_winners, start, before)
        pending = set()

        def reset(v, _, result):
            for oid in result or ():
                if oid in previous:
                    a = v["self"]
                    emit(
                        node[0].now(),
                        "reset",
                        oid,
                        a.last_heard.get("r2"),
                        a.z[oid],
                        a.y[oid],
                    )
                    pending.add(oid)

        watch(CbbaAgent.forget_silent_winners, end, reset)

        def auction(v, _):
            a = v["self"]
            for oid in pending:
                if oid in a.orders and not a.z[oid]:
                    emit(node[0].now(), "auction", oid)

        node = []

        def begin(v, _):
            node[:] = [v["self"]]

        watch(CbbaNode.tick, start, begin)
        watch(CbbaAgent.build_bundle, start, auction)

        def published(v, _, result):
            if "st" in v:
                z = v["st"]["z"]
                emit(v["self"].now(), "z", z)
                pending.clear()

        watch(CbbaNode.tick, end, published)
    if role == "traffic":

        def decision(v, _, result):
            if result:
                emit(
                    v["now"],
                    "grant",
                    v["cell"],
                    v["self"].want_since,
                    {n: s["stamp"] for n, s in v["neighbours"].items()},
                )

        watch(Traffic.may_enter, end, decision)

        def incoming(v, _):
            p = v["pkt"]
            if p.topic == "traffic":
                s = json.loads(p.payload)
                emit(
                    v["self"].now(),
                    "receive",
                    p.sender,
                    s["stamp"],
                    s["holds"],
                    s["want"],
                )

        watch(TrafficNode.on_radio, start, incoming)


if __name__ == "__main__":
    role, folder, robot = sys.argv[1:4]
    del sys.argv[1:4]
    import importlib

    module = importlib.import_module(
        "urrts_sim.sim2d_node" if role == "sim" else "urrts_fleet." + role + "_node"
    )
    if role != "order_source":
        observe(role, Path(folder), robot)
    module.main()
