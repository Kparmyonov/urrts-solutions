import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from urrts_fleet.claims import Claims


class TestClaims(unittest.TestCase):
    def setUp(self):
        names = ["r1", "r2", "r3", "r4"]
        self.nodes = [Claims(n, names) for n in names]

    def test_equal_time_and_reordered_packets(self):
        a, b, c, d = self.nodes
        a.propose("o", 1)
        b.propose("o", 1)
        old = b.packet()
        self.assertEqual(b.receive(a.packet()), [("o", "r1")])
        self.assertFalse(b.propose("o", 2))
        c.receive(b.packet())
        d.receive(c.packet())
        a.receive(d.packet())
        a.receive(old)
        self.assertTrue(a.ready("o"))
        self.assertFalse(b.ready("o"))
        a.close("o")
        a.receive(old)
        self.assertNotIn("o", a.packet())
        self.assertTrue(a.propose("o~1", 3))

    def test_priority_and_partition(self):
        a, b, c, d = self.nodes
        a.propose("x", 10)
        b.propose("x", 9)
        for node in (c, d):
            node.receive(a.packet())
            a.receive(node.packet())
        self.assertFalse(a.ready("x"))
        self.assertEqual(a.receive(b.packet()), [("x", "r2")])
        b.receive(a.packet())
        self.assertFalse(b.ready("x"))  # no stale votes for r2
        for node in (c, d):
            node.receive(b.packet())
            b.receive(node.packet())
        self.assertTrue(b.ready("x"))

    def test_random_delivery(self):
        for seed in range(100):
            rng = random.Random(seed)
            seen = set()
            oid = str(seed)
            messages = []
            for t in range(40):
                src, dst = rng.sample(self.nodes, 2)
                src.propose(oid, t // 5)
                messages.append(json.loads(json.dumps(src.packet())))
                dst.receive(rng.choice(messages))
                seen.update(n.name for n in self.nodes if n.ready(oid))
            for _ in range(2):
                for a in self.nodes:
                    for b in self.nodes:
                        b.receive(a.packet())
            seen.update(n.name for n in self.nodes if n.ready(oid))
            self.assertEqual(len(seen), 1)
            for n in self.nodes:
                n.close(oid)


if __name__ == "__main__":
    unittest.main()


def test_recovery_after_owner_crash():
    from urrts_fleet.claims import recovery_owner
    names = ['r1', 'r2', 'r3', 'r4']
    nodes = [Claims(n, names) for n in names]
    nodes[0].propose('x', 1)
    for node in nodes[1:]:
        node.receive(nodes[0].packet())
    # No surviving node can finalize by unanimity.
    assert not any(n.ready('x') for n in nodes[1:])
    assert [recovery_owner(names, t, 10, 4) for t in (9,10,11,13,14,15,19,23,27)] == [
        None, None, 'r1', None, None, 'r2', 'r3', 'r4', 'r1']


def test_reconnect_after_long_partition():
    a, b = [Claims(n, ['a','b']) for n in ['a','b']]
    a.propose('o', 1)
    b.propose('o', 2)
    assert not a.ready('o') and not b.ready('o')
    assert b.receive(a.packet()) == [('o','a')]
    a.receive(b.packet())
    assert a.ready('o') and not b.ready('o')


def test_recovery_rejects_slots_without_refresh_margin():
    import pytest
    from urrts_fleet.claims import validate_recovery
    for slot in [4, 20, 24]:
        with pytest.raises(ValueError):
            validate_recovery(dict(timeout=10, slot=slot, update_bound=6), .5)
    validate_recovery(dict(timeout=10, slot=28, update_bound=6), .5)


def test_recovery_keeps_younger_claim_and_uses_oldest_open_order():
    """Run against actual node methods with a stub only for ROS publishers."""
    import pytest
    from types import SimpleNamespace
    from unittest.mock import Mock
    pytest.importorskip("rclpy")
    from urrts_fleet.cbba_node import CbbaNode
    from urrts_fleet.cbba_core import CbbaAgent

    def order(oid, sec):
        return SimpleNamespace(id=oid, created=SimpleNamespace(sec=sec, nanosec=0),
                               pickup="P1", drop="D1")

    class Fixture:
        recover = CbbaNode.recover
        withdraw = CbbaNode.withdraw
        finalize = CbbaNode.finalize

    robot = Fixture()
    robot.name = "r1"
    robot.wh = SimpleNamespace(cfg={"robots": {"names": ["r1", "r2"]}})
    robot.agent = CbbaAgent(robot.name, None)
    robot.claims = Claims(robot.name, ["r1", "r2"])
    robot.recovery = {"timeout": 10, "slot": 4}
    robot.candidate = order("new", 10)
    robot.claims.propose("new", 11)
    robot.open_snapshot = {"new": robot.candidate, "second": order("second", 1),
                           "old": order("old", 0)}
    robot.assign_pub = Mock()
    robot.events = Mock()
    robot.snapshot_time = 11.8
    robot.recover(12, False)
    assert robot.pending == "old"
    assert robot.candidate.id == "new"
    assert robot.agent.committed == {"old"}
    robot.assign_pub.publish.assert_called_once()
    # Reception too long ago: the next eligible order must wait.
    robot.recover(13, False)
    robot.assign_pub.publish.assert_called_once()
