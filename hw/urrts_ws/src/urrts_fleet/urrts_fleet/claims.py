"""Distributed pre-commit for a fixed fleet. One proposal per robot and order ID.

A robot may initiate only before seeing ANY proposal for that ID. It then
acknowledges the smallest known (model time, robot ID) and forwards evidence.
A smaller proposal cannot be hidden behind a unanimous certificate: its
origin would never have acknowledged the larger one. No timeout grants.
"""
class Claims:
    def __init__(self, name, names):
        self.name = name
        self.members = frozenset(names)
        if name not in self.members:
            raise ValueError(name)
        self.best = {}
        self.acks = {}
        self.closed = set()

    def propose(self, oid, now):
        if oid in self.best or oid in self.closed:
            return False
        self.best[oid] = (now, self.name)
        self.acks[oid] = {self.name}
        return True

    def receive(self, packet):
        lost = []
        for oid, (stamp, owner, witnesses) in packet.items():
            if oid in self.closed or owner not in self.members:
                continue
            key = (stamp, owner)
            old = self.best.get(oid)
            if old is None or key < old:
                if old and old[1] == self.name:
                    lost.append((oid, owner))
                self.best[oid] = key
                self.acks[oid] = {self.name}
            if self.best[oid] == key:
                self.acks[oid].update(self.members.intersection(witnesses))
        return lost

    def ready(self, oid):
        return (oid in self.best and self.best[oid][1] == self.name
                and self.acks[oid] == self.members)

    def close(self, oid):
        self.closed.add(oid)
        self.best.pop(oid, None)
        self.acks.pop(oid, None)

    def packet(self):
        return {oid: [t, owner, sorted(self.acks[oid])]
                for oid, (t, owner) in self.best.items()}


def recovery_owner(names, age, timeout, slot):
    """Exclusive middle half of each slot. Requires bounded WMS/clock delay."""
    if timeout <= 0 or slot <= 0:
        raise ValueError("positive recovery timeout and slot required")
    if age < timeout:
        return None
    index, phase = divmod(age - timeout, slot)
    if slot / 4 <= phase < 3 * slot / 4:
        return names[int(index) % len(names)]
    return None


def validate_recovery(config, period):
    """The bound includes the event, snapshot refresh, delivery and clock skew."""
    import math
    slot = float(config["slot"])
    timeout = float(config["timeout"])
    bound = float(config.get("update_bound", 0))
    if (not all(math.isfinite(x) for x in (period, timeout, slot, bound))
            or period <= 0 or timeout <= 0 or bound < 0
            or slot / 2 <= period or slot / 4 <= bound):
        raise ValueError("Recovery requires a positive timeout and a slot large enough "
                         "for the auction period and the declared update bound")


def conflict(local, peer):
    """Compare two live assignments of the same version on the executor."""
    if not local or not peer or local["id"] != peer["id"] or local["robot"] == peer["robot"]:
        return None
    if local["loaded"]:
        return "both_loaded" if peer["loaded"] else None
    if peer["loaded"] or (peer["at"], peer["robot"]) < (local["at"], local["robot"]):
        return "yielded"
    return None
