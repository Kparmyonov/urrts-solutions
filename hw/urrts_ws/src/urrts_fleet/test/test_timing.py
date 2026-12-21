"""Counterexamples for stale reservations and clock-based acknowledgements."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from urrts_fleet.traffic_core import Traffic


def test_expired_peer_cannot_be_distinguished_from_a_departure():
    t = Traffic("r2", None, stale_after=2)
    t.want, t.want_since = (3, 0), 138.45
    delayed = {"r1": {"stamp": 134.95, "holds": [[3, 0]], "want": None}}
    assert not t.fresh(delayed, 138.8)
    # A longer retention window must block this particular stale entry.
    t.stale_after = 8
    assert not t.may_enter(t.want, t.fresh(delayed, 138.8), 138.8)


def test_delay_longer_than_settle_does_not_override_held_cell():
    t = Traffic("r3", None, settle=.3)
    t.want, t.want_since = (4, 9), 1.
    peer = {"r2": {"stamp": 1.4, "holds": [[4, 9]], "want": None}}
    assert not t.may_enter(t.want, t.fresh(peer, 1.85), 1.85)
