import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from urrts_fleet.claims import Claims, conflict
from urrts_fleet.executor_core import Executor


def owner(robot, at=1, loaded=False):
    return dict(id="o001", robot=robot, at=at, loaded=loaded)


def test_priority():
    a, b = owner("r1"), owner("r2")
    assert conflict(a, b) is None
    assert conflict(b, a) == "yielded"
    assert conflict(a, owner("r2", 0)) == "yielded"
    b["loaded"] = True
    assert conflict(a, b) == "yielded"
    assert conflict(b, a) is None
    a["loaded"] = True
    assert conflict(a, b) == "both_loaded"
    assert conflict(a, dict(b, id="o001~1")) is None


@pytest.mark.parametrize("steps", range(4))
def test_cancel_before_load_only(steps):
    f = Executor("H")
    f.assign("o001", "P", "D")
    for event in ["arrived", "handled", "arrived"][:steps]:
        f.step((event, None))
    assert not f.step(("yield", "other"))
    result = f.step(("yield", "o001"))
    assert not f.step(("yield", "o001"))
    if steps < 2:
        assert result == [("cancel", None), ("yielded", "o001")]
        assert f.state == "IDLE" and f.order is None
    else:
        assert not result and f.order == "o001"


def test_reconnect_reordering_and_cancel_barrier():
    pytest.importorskip("rclpy")
    from urrts_fleet.cbba_node import CbbaNode
    from urrts_fleet.executor_node import ExecutorNode

    class Robot:
        assignment = ExecutorNode.assignment
        dispatch = ExecutorNode.dispatch
        run = ExecutorNode.run
        on_assign = ExecutorNode.on_assign
        name = "r2"
        commit_time = 1
        cancel_pending = awaiting_accept = False
        goal_handle = Mock()
        publish_state = Mock()
        events = Mock()

    robot = Robot()
    robot.fsm = Executor("H")
    robot.fsm.assign("o001", "P", "D")
    node = SimpleNamespace(neigh={}, claims=Claims("r2", ["r1", "r2"]),
                           pending=None, exec_state={"order": "o001"},
                           assign_pub=SimpleNamespace(publish=robot.on_assign),
                           now=lambda: 20, assignment_age=7)

    def packet(t, seq, assignment):
        data = dict(stamp=t, seq=seq, assignment=assignment)
        CbbaNode.on_radio(node, SimpleNamespace(topic="cbba", sender="r1",
                                               payload=json.dumps(data)))

    packet(2, 1, owner("r1"))
    packet(19, 3, None)
    packet(19, 2, owner("r1"))
    assert robot.fsm.order == "o001"
    packet(19.5, 4, owner("r1"))
    packet(20, 5, owner("r1"))
    assert robot.fsm.state == "IDLE" and robot.cancel_pending
    robot.goal_handle.cancel_goal_async.assert_called_once()
    robot.events.publish.assert_called_once()
    assert json.loads(robot.events.publish.call_args.args[0].data)["event"] == "yielded"


@pytest.mark.parametrize("failure_first", [False, True])
def test_failure_and_yield(failure_first):
    rclpy = pytest.importorskip("rclpy")
    from urrts_fleet.order_source_node import OrderSource
    from std_msgs.msg import String

    rclpy.init()
    try:
        node = OrderSource.__new__(OrderSource)
        rclpy.node.Node.__init__(node, "source_test")
        try:
            node.info = {"o001": dict(committed=None, delivered=None, reissues=0,
                                      pickup="P", drop="D")}
            node.commits, node.open = {}, {}
            node.duplicates = node.releases = 0
            node.departed, node.release_requested, node.resolved = set(), set(), set()
            node.reward = 1.0

            def send(robot, event):
                node.on_event(String(data=json.dumps(dict(robot=robot, event=event, order="o001"))))

            send("r1", "committed")
            send("r2", "committed")
            events = [("r2", "yielded"), ("r1", "released")]
            if failure_first:
                events.reverse()
            send(*events[0])
            assert not node.open
            send(*events[1])
            for event in events:
                send(*event)
            send("r1", "committed")
            assert node.info["o001"]["committed"] is None
            assert list(node.open) == ["o001~1"]
            assert node.duplicates == node.releases == len(node.resolved) == 1
        finally:
            node.destroy_node()
    finally:
        rclpy.shutdown()


def test_long_latency_and_two_loaded():
    pytest.importorskip("rclpy")
    from urrts_fleet.cbba_node import CbbaNode
    from urrts_fleet.executor_node import ExecutorNode

    robot = SimpleNamespace(assignment=lambda: owner("r2", loaded=True),
                            reported=set(), publish_event=Mock(), dispatch=Mock())
    node = SimpleNamespace(neigh={}, claims=Claims("r2", ["r1", "r2"]),
                           pending=None, exec_state={"order": "o001"},
                           assign_pub=SimpleNamespace(publish=lambda msg: ExecutorNode.on_assign(robot, msg)),
                           now=lambda: 20, assignment_age=7)
    for seq in (1, 2):
        data = dict(stamp=16, seq=seq, assignment=owner("r1", loaded=True))
        CbbaNode.on_radio(node, SimpleNamespace(topic="cbba", sender="r1",
                                               payload=json.dumps(data)))
    robot.dispatch.assert_not_called()
    robot.publish_event.assert_called_once_with("both_loaded", "o001")
