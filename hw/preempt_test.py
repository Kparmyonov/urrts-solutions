"""Reproduce TO_HOME preemption on a real ROS action server with a frozen clock."""

import json
import sys
import time
from pathlib import Path
import rclpy
from rclpy.executors import MultiThreadedExecutor
from urrts_fleet.executor_node import ExecutorNode
from urrts_fleet.traffic_node import TrafficNode
from probe import observe


def run(folder, mode):
    folder.mkdir(parents=True)
    config = Path(__file__).parent / "urrts_ws/src/urrts_bringup/config/warehouse.yaml"
    rclpy.init(
        args=["--ros-args", "-p", f"config:={config}", "-p", "use_sim_time:=true"]
    )
    observe("traffic", folder, "r1")
    server = TrafficNode()
    client = ExecutorNode()
    pool = MultiThreadedExecutor(num_threads=4)
    pool.add_node(server)
    # Client callbacks run on a single thread, like executor_node.main.
    import threading

    def spin():
        try:
            pool.spin()
        except rclpy.executors.ExternalShutdownException:
            pass

    worker = threading.Thread(target=spin)
    worker.start()

    def until(pred):
        limit = time.monotonic() + 10
        while not pred():
            if time.monotonic() > limit:
                raise TimeoutError(mode)
            rclpy.spin_once(client, timeout_sec=0.01)

    try:
        assert client.goto.wait_for_server(timeout_sec=10)
        server.core.cell = server.wh.stations["D1"]
        client.fsm.at_home = False
        client.dispatch(("no_orders", None))
        if mode == "accepted":
            until(lambda: client.goal_handle is not None and server.goal_active)
        client.run(client.fsm.assign("test", "P1", "D1"))
        until(
            lambda: (
                server.core.goal == server.wh.stations["P1"]
                and client.goal_handle is not None
            )
        )
        # Observe for multiple server polling periods. No sleeps in the controller.
        stop = time.monotonic() + 0.5
        until(lambda: time.monotonic() >= stop)
        ok = (
            server.goal_active
            and bool(server.core.route)
            and server.core.goal == server.wh.stations["P1"]
        )
        print(
            mode,
            client.fsm.state,
            server.goal_active,
            server.core.goal,
            len(server.core.route),
            flush=True,
        )
        events = [
            json.loads(line)
            for line in (folder / "trafficr1.jsonl").read_text().splitlines()
        ]
        goals = [e for e in events if e[1] == "execute"]
        home = next(e[2] for e in goals if e[3] == "H1")
        pickup = next(e[-1] for e in goals if e[3] == "P1")
        finished = any(
            e[1] == "exit" and e[2] == home and e[-1] < pickup for e in events
        )
        print("home exit before pickup", finished, flush=True)
        return ok and finished
    finally:
        client.dispatch(("stop", None))
        stop = time.monotonic() + 0.25
        until(lambda: time.monotonic() >= stop)
        rclpy.shutdown()
        pool.shutdown(timeout_sec=2)
        worker.join(timeout=3)
        client.destroy_node()
        server.destroy_node()


if __name__ == "__main__":
    sys.exit(0 if run(Path(sys.argv[1]), sys.argv[2]) else 1)
