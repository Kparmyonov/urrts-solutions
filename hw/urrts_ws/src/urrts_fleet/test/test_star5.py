import sys
import unittest
from pathlib import Path

src = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(src / p) for p in ("urrts_sim", "urrts_fleet")]
from urrts_sim.warehouse import Warehouse
from urrts_fleet.cbba_core import CbbaAgent, Order


class MixedFleet(unittest.TestCase):
    def setUp(self):
        self.w = Warehouse.from_file(src / "urrts_bringup/config/warehouse.yaml")
        self.w.cfg["robots"]["speed_by_robot"] = {"r1": 0.6}
        self.w.cfg["cbba"]["capacity_by_robot"] = {"r1": 6}

    def agent(self, name):
        a = CbbaAgent(name, self.w, capacity=self.w.bundle_capacity(name),
                      speed=self.w.robot_speed(name))
        a.start_station = "H1"
        return a

    def test_limits(self):
        for name, limit in (("r1", 6), ("r2", 3)):
            a = self.agent(name)
            for i in range(8):
                a.add_order(Order(str(i), "P1", "D1", 10))
            a.build_bundle()
            self.assertEqual(len(a.bundle), limit)

    def test_travel(self):
        order = Order("a", "P1", "D1", 10)
        fast, slow = self.agent("r1"), self.agent("r2")
        self.assertAlmostEqual(2 * (fast.order_time("H1", order) - 6),
                               slow.order_time("H1", order) - 6)
        for a in (fast, slow):
            a.add_order(order)
            a.build_bundle()
        self.assertGreater(fast.y["a"], slow.y["a"])

    def test_validation(self):
        self.w.cfg["robots"]["speed_by_robot"]["r1"] = 0
        self.w.cfg["cbba"]["capacity_by_robot"]["r1"] = 1.5
        with self.assertRaises(ValueError):
            self.w.robot_speed("r1")
        with self.assertRaises(ValueError):
            self.w.bundle_capacity("r1")


if __name__ == "__main__":
    unittest.main()
