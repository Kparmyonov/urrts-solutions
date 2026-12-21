"""Activated only in child processes of final20.py via a private PYTHONPATH."""

import os
import sys
from pathlib import Path


def attach(role, folder):
    import json
    from importlib import import_module
    from probe import observe

    module, cls = {
        "executor": ("urrts_fleet.executor_node", "ExecutorNode"),
        "traffic": ("urrts_fleet.traffic_node", "TrafficNode"),
        "cbba": ("urrts_fleet.cbba_node", "CbbaNode"),
        "world": ("urrts_webots.world_node", "World"),
        "sim2d": ("urrts_sim.sim2d_node", "Sim2D"),
    }[role]
    ctor = getattr(import_module(module), cls).__init__.__code__
    mon = sys.monitoring
    event = mon.events.PY_RETURN

    def ready(code, offset, result):
        n = sys._getframe(1).f_locals["self"]
        name = n.name if role in ("executor", "traffic", "cbba") else ""
        settings = {
            "config": n.get_parameter("config").value,
            "use_sim_time": n.get_parameter("use_sim_time").value,
            "timer_ns": [t.timer_period_ns for t in n.timers],
        }
        if role == "cbba":
            settings.update(
                guard=n.claims is not None, recovery=n.recovery, lost_after=n.lost_after
            )
        if role == "traffic":
            settings.update(stale_after=n.core.stale_after)
        if role == "sim2d":
            settings.update(scale=n.time_scale)
        (folder / f"{role}{name}.json").write_text(json.dumps(settings))
        observe("sim" if role == "sim2d" else role, folder, name)

    mon.use_tool_id(4, "final parameters")
    mon.register_callback(4, event, ready)
    mon.set_local_events(4, ctor, event)


if os.getenv("URRTS_FINAL_TRACE") and Path(sys.argv[0]).name in (
    "executor",
    "traffic",
    "cbba",
    "sim2d",
    "world",
):
    attach(Path(sys.argv[0]).name, Path(os.environ["URRTS_FINAL_TRACE"]))


if os.getenv("VERIFY_MODE") == "double" and Path(sys.argv[0]).name == "cbba":
    from urrts_fleet.cbba_node import CbbaNode

    original = CbbaNode.on_orders

    def force_double(node, msg):
        original(node, msg)
        if node.name in ("r1", "r2") and not hasattr(node, "_forced"):
            for order in msg.open:
                if order.id == "o001":
                    node._forced = True
                    node.finalize(order, node.now())
                    break

    CbbaNode.on_orders = force_double

if os.getenv("VERIFY_MODE") in ("r4", "double") and Path(sys.argv[0]).name == "order_source":
    import json
    from urrts_fleet.order_source_node import OrderSource

    receive = OrderSource.on_event

    def record(node, msg):
        path = Path(os.environ["URRTS_FINAL_TRACE"]) / "events.ndjson"
        with path.open("a") as out:
            print(json.dumps(dict(json.loads(msg.data), time=node.now())), file=out)
        receive(node, msg)

    OrderSource.on_event = record
