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
