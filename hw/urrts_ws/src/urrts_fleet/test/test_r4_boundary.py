"""Check the expiry boundary of an uncommitted CBBA bid without ROS."""
import sys
from pathlib import Path

src = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(src / p) for p in ("urrts_sim", "urrts_fleet")]
from urrts_fleet.cbba_core import CbbaAgent, Order
from urrts_sim.warehouse import Warehouse


def test_r4_boundary():
    wh = Warehouse.from_file(src / "urrts_bringup/config/warehouse.yaml")
    cc = wh.cfg["cbba"]
    period, limit = cc["period"], cc["lost_after"]
    a = CbbaAgent("r1", wh)
    a.start_station = "H1"
    a.add_order(Order("probe", "P1", "D1", 10))
    packet = dict(stamp=300.0, y={"probe": 50.0}, z={"probe": "r2"}, committed=[])
    a.consensus({"r2": packet}, 300.0, cc["stale_after"])
    assert a.z["probe"] == "r2"
    for i in range(round(limit / period)):
        now = 300.0 + period * i
        a.consensus({"r2": packet}, now, cc["stale_after"])
        assert a.forget_silent_winners(now, limit) == []
        assert a.z["probe"] == "r2"
    assert a.forget_silent_winners(300.0 + limit, limit) == ["probe"]
    assert a.z["probe"] == "" and a.y["probe"] == 0.0
    assert a.build_bundle() == ["probe"]
    assert a.z["probe"] == "r1"


if __name__ == "__main__":
    test_r4_boundary()
    print("R4 boundary OK")
