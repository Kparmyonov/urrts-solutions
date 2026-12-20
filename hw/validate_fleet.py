"""ROS 2 bench. Run in a sourced workspace, one ROS_DOMAIN_ID per worker."""

import gzip
import json
import os
import signal
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
import yaml
import rclpy
from rclpy.parameter import Parameter
from std_msgs.msg import String
from urrts_interfaces.msg import OrderArray
from urrts_interfaces.srv import InjectFault

here = Path(__file__).resolve().parent


def run(root, case, seed):
    d = root / f"{case}_{seed}"
    d.mkdir()
    cfg = here / "urrts_ws/src/urrts_bringup/config/warehouse.yaml"
    if case == "sim02":
        cfg = here / "urrts_ws/src/urrts_webots/config/warehouse_webots.yaml"
    if case.startswith("sim03"):
        cfg = here.parent / "reports/hw/stage4/warehouse_03.yaml"
    c = yaml.safe_load(cfg.read_text())
    rc, cc = c["robots"], c["cbba"]
    names = rc["names"]
    short = case in (
        "before",
        "after",
        "partition",
        "delay",
        "outage",
        "permanent",
        "lag",
        "slowfeed",
    )
    duration = 190 if short else 600
    scale = 4 if short else 8
    if case in ("profile", "profile_fail"):
        scale = 1
        for key, values in yaml.safe_load(
            (here / "combined_profile.yaml").read_text()
        ).items():
            c[key].update(values)
        assert cc["lost_after"] == 6.0
    if case.startswith("r4"):
        duration, scale = 14, 1
    if case.startswith("loss"):
        rc["radio_drop"] = 0.3
        duration, scale = 18, 1
    if case.startswith("sim03") or case == "sim02":
        scale = 2
    phase = int(case.removeprefix("r4phase")) if case.startswith("r4phase") else None
    if phase is not None or case in ("r4warm", "r4bound", "r4tick", "r4limit"):
        duration = 24
        c["orders"]["first_batch"] = 12
        cc["commit_after"] = 10.0
    if phase is not None or case in ("r4tick", "r4limit"):
        cc["period"] = 0.05
    if case == "r4fast":
        cc["period"] = 0.1
    if case.startswith("radio"):
        scale = 2
        rc["radio_drop"] = int(case[5:]) / 100
    if case.startswith("fast"):
        fast = names[:2] if "12" in case else names[2:]
        rc["speed_by_robot"] = {n: 0.6 for n in fast}
        cc["capacity_by_robot"] = {n: 6 for n in fast}
    if case.endswith("x4"):
        scale = 4
    if "longttl" in case:
        c["traffic"]["stale_after"] = 8.0
    if "settle" in case:
        c["traffic"]["settle"] = 0.6
    if "latency" in case:
        rc["radio_latency"] = 0.45
    if case.startswith("stress"):
        rc.update(radio_range=3.0, radio_latency=4.0)
        c["orders"].update(first_batch=1, rate=0.01)
        cc["claim_guard"] = case == "stress_on"
        scale = 4
    if short:
        c["orders"]["first_batch"] = 3
    if short or "guard" in case:
        cc.update(
            claim_guard=True,
            claim_recovery={
                "timeout": 10,
                "slot": 28 if case == "slowfeed" else 4,
                "update_bound": 6 if case == "slowfeed" else 0.9,
            },
        )
    scale = int(os.getenv("MOTION_SCALE", scale))
    duration = int(os.getenv("MOTION_DURATION", duration))
    delay = 5 if case in ("delay", "slowfeed") else 0
    (d / "config.yaml").write_text(yaml.safe_dump(c, sort_keys=False))
    children = []
    log = (d / "launch.log").open("x")
    trace = (d / "events.jsonl").open("x", buffering=1)

    def spawn(role, n="", **options):
        cmd = ["python3", str(here / "probe.py"), role, str(d), n, "--ros-args"]
        if n:
            cmd += ["-r", "__ns:=/" + n]
            options["robot"] = n
        if role != "sim":
            options["use_sim_time"] = "true"
        if delay and role == "cbba":
            cmd += ["-r", "/fleet/orders:=/delayed"]
        for k, v in dict(config=d / "config.yaml", **options).items():
            cmd += ["-p", f"{k}:={v}"]
        children.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT))

    rclpy.init(args=[])
    monitor = rclpy.create_node(
        "acceptance", parameter_overrides=[Parameter("use_sim_time", value=True)]
    )

    def now():
        return round(monitor.get_clock().now().nanoseconds / 1e9, 4)

    def record(kind, *args):
        print(json.dumps([now(), kind, *args]), file=trace)

    client = monitor.create_client(InjectFault, "/sim/inject")
    pubs = {
        n: monitor.create_publisher(String, f"/{n}/stop", 10)
        for n in names
        if case != "r4once"
    }
    states = {}

    def state(m, n):
        s = json.loads(m.data)
        val = s["state"], s["order"]
        if states.get(n) != val:
            states[n] = val
            record("state", n, *val)

    for n in names:
        monitor.create_subscription(
            String, f"/{n}/executor", lambda m, n=n: state(m, n), 100
        )
    monitor.create_subscription(
        String, "/fleet/events", lambda m: record("event", json.loads(m.data)), 100
    )
    metrics = {}
    monitor.create_subscription(
        String, "/fleet/metrics", lambda m: metrics.update(json.loads(m.data)), 100
    )
    delayed = deque()
    if delay:
        proxy = monitor.create_publisher(OrderArray, "/delayed", 10)
        monitor.create_subscription(
            OrderArray,
            "/fleet/orders",
            lambda m: delayed.append((now() + delay, m)),
            100,
        )
    futures = []

    def inject(n, action):
        record("request", n, action)
        futures.append(client.call_async(InjectFault.Request(robot=n, fault=action)))

    try:
        for n in names:
            for role in ("executor", "traffic", "cbba"):
                spawn(role, n)
        spawn(
            "order_source",
            seed=seed,
            log_dir=d,
            stop_orders_after=0.0 if short or case.startswith("r4") else 1e9,
        )
        deadline = time.monotonic() + 50
        while (
            not all(pub.get_subscription_count() for pub in pubs.values())
            or monitor.count_subscribers("/fleet/orders") < (1 if delay else len(names))
            or monitor.count_publishers("/fleet/metrics") < 1
        ):
            if time.monotonic() > deadline or any(
                p.poll() is not None for p in children
            ):
                raise RuntimeError("discovery failed")
            rclpy.spin_once(monitor, timeout_sec=0.1)
        spawn(
            "sim", time_scale=float(scale), seed=seed, drive_action="drive", log_dir=d
        )
        deadline = time.monotonic() + duration / scale * 2 + 45
        stopped = None
        last = -1
        muted = False
        restored = False
        trigger = None
        while now() < duration + 0.15:
            rclpy.spin_once(monitor, timeout_sec=0.001 if phase is not None else 0.04)
            t = now()
            if time.monotonic() > deadline or any(
                p.poll() is not None for p in children
            ):
                raise RuntimeError(f"node stopped or deadline at {t}")
            while delayed and delayed[0][0] <= t:
                proxy.publish(delayed.popleft()[1])
            if (
                not muted
                and case in ("partition", "outage", "lag", "delay", "slowfeed")
                and t >= 0.2
            ):
                for n in names:
                    inject(n, "mute")
                muted = True
            if (
                muted
                and not restored
                and case not in ("outage", "delay", "slowfeed")
                and t >= (8 if case == "partition" else 35)
            ):
                for n in names:
                    inject(n, "unmute")
                restored = True
            if phase is not None and trigger is None and t >= 7.05:
                trigger = time.monotonic() + phase / 1000
            if phase is not None and (trigger is None or time.monotonic() < trigger):
                continue
            if not stopped and client.service_is_ready():
                if (
                    case.startswith("r4") or case in ("permanent", "profile_fail")
                ) and t >= (
                    {
                        "profile_fail": 300.0,
                        "r4edge": 2.05,
                        "r4warm": 7.25,
                        "r4bound": 7.05,
                        "r4tick": 7.25,
                        "r4limit": 7.05,
                    }.get(case, 2.25)
                ):
                    stopped = "r2"
                if case in ("before", "after"):
                    target = "TO_PICKUP" if case == "before" else "TO_DROP"
                    stopped = next(
                        (n for n, s in states.items() if s[0] == target), None
                    )
                if stopped:
                    inject(stopped, "stop")
            if (
                stopped
                and futures[-1].done()
                and states.get(stopped, ("",))[0] != "FAILED"
                and t - last >= 0.2
            ):
                if case == "r4once" and last < 0:
                    pubs[stopped] = monitor.create_publisher(
                        String, f"/{stopped}/stop", 10
                    )
                if case != "r4once" or last < 0:
                    pubs[stopped].publish(String(data="stop"))
                    record("stop_tx", stopped)
                last = t
        if case in ("partition", "lag"):
            assert muted and restored
        assert metrics and all(f.done() and f.result().ok for f in futures)
        if case in ("before", "after", "permanent", "profile_fail") or case.startswith(
            "r4"
        ):
            assert stopped and (case == "r4once" or states[stopped][0] == "FAILED")
        metrics.update(
            seed=seed,
            scale=scale,
            case=case,
            stopped=stopped,
            states=states,
            delay=delay,
            duration=duration,
        )
        (d / "result.json").write_text(json.dumps(metrics, indent=2))
        print(
            d.name,
            metrics["orders_delivered"],
            metrics["duplicates"],
            metrics["path_conflicts"],
            flush=True,
        )
    finally:
        for p in children:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
        for p in children:
            try:
                p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        monitor.destroy_node()
        rclpy.shutdown()
        trace.close()
        log.close()
        for f in d.glob("*.jsonl"):
            with gzip.open(str(f) + ".gz", "xb", compresslevel=2) as stream:
                stream.write(f.read_bytes())
            f.unlink()


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    root.mkdir(exist_ok=True)
    seed = int(sys.argv[2])
    os.environ.setdefault("ROS_DOMAIN_ID", str(60 + seed))
    for case in sys.argv[3:]:
        run(root, case, seed)
