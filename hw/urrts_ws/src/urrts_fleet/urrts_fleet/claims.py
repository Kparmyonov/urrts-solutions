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
