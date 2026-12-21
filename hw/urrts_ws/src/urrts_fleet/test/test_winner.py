"""An incomplete radio state cannot displace an actual bidder."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from urrts_fleet.cbba_core import CbbaAgent, Order


def test_empty_winner_cannot_win_with_nonzero_bid():
    agent = CbbaAgent('r1', None)
    agent.add_order(Order('o', 'P1', 'D1', 10))
    agent.y['o'], agent.z['o'] = 1.0, 'r1'
    agent.consensus({'r2': {'stamp': 3, 'y': {'o': 2.0}, 'z': {'o': ''}}}, 3)
    assert (agent.y['o'], agent.z['o']) == (1.0, 'r1')


def test_relay_does_not_restore_silent_bid_and_owner_can_return():
    agent = CbbaAgent("r1", None)
    agent.add_order(Order("o", "P1", "D1", 10))
    bid = {"stamp": 2.1, "z": {"o": "r2"}, "y": {"o": 3.0}}
    agent.consensus({"r2": bid}, 2.1)
    assert agent.forget_silent_winners(8.099999999, 6) == []
    assert agent.forget_silent_winners(8.1, 6) == ["o"]
    agent.consensus({"r3": dict(bid, stamp=8.5)}, 8.5)
    assert agent.z["o"] == ""
    assert agent.forget_silent_winners(8.5, 6) == []
    agent.consensus({"r2": dict(bid, stamp=9.0)}, 9.0)
    assert agent.z["o"] == "r2"


def test_reordered_packet_cannot_move_deadline_back():
    a = CbbaAgent("r1", None)
    a.add_order(Order("o", "P1", "D1", 10))
    bid = {"stamp": 3, "z": {"o": "r2"}, "y": {"o": 1}}
    a.consensus({"r2": bid}, 3)
    a.consensus({"r2": dict(bid, stamp=2)}, 3.5)
    assert a.last_heard["r2"] == 3
    assert a.forget_silent_winners(8.5, 6) == []
