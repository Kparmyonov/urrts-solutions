"""Агент CBBA на роботе (логический уровень).

Каждые period секунд: взять новые заказы из /fleet/orders, построить пакет,
слить с состояниями соседей, услышанными по радио, забыть молчащих победителей,
разослать своё состояние в /<робот>/radio_out. Если исполнитель свободен,
а первый заказ маршрута выигран и не оспаривался commit_after секунд, —
закрепить заказ: отдать исполнителю в /<робот>/assign и сообщить в /fleet/events.
"""
import json

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from urrts_interfaces.msg import OrderArray, RadioPacket
from urrts_sim.warehouse import Warehouse

from .claims import Claims, recovery_owner, validate_recovery
from .cbba_core import CbbaAgent, Order


class CbbaNode(Node):
    def __init__(self):
        super().__init__("cbba")
        self.declare_parameter("config", "")
        self.declare_parameter("robot", "r1")
        self.wh = Warehouse.from_file(self.get_parameter("config").value)
        self.name = self.get_parameter("robot").value
        cc, rc = self.wh.cfg["cbba"], self.wh.cfg["robots"]
        self.agent = CbbaAgent(self.name, self.wh, capacity=self.wh.bundle_capacity(self.name), discount=float(cc["discount"]),
                               speed=self.wh.robot_speed(self.name), handle_time=float(rc["handle_time"]))
        self.claims = Claims(self.name, rc["names"]) if cc.get("claim_guard", False) else None
        self.candidate = None
        self.recovery = cc.get("claim_recovery") if self.claims else None
        if self.recovery:
            validate_recovery(self.recovery, float(cc["period"]))
        self.open_snapshot = {}
        self.snapshot_time = None
        self.stale_after = float(cc["stale_after"])
        # Allow the configured propagation delay even on slow radio links.
        self.assignment_age = self.stale_after + float(rc.get("radio_latency", 0))
        self.commit_after = float(cc["commit_after"])
        self.lost_after = float(cc["lost_after"])
        home = rc["homes"][rc["names"].index(self.name)]
        self.agent.start_station = home
        self.exec_state = {"state": "IDLE", "station": home, "free_in": 0.0}
        self.neigh = {}
        self.sequence = 0
        self.head_since = (None, 0.0)
        self.pending = None       # заказ отдан исполнителю, ждём смены его состояния
        self.t_start = None       # момент первого такта: до t_start + stale_after заказы не закрепляются
        self.events = self.create_publisher(String, "/fleet/events", 50)
        self.assign_pub = self.create_publisher(String, "assign", 10)
        self.radio = self.create_publisher(RadioPacket, "radio_out", 50)
        self.create_subscription(OrderArray, "/fleet/orders", self.on_orders, 10)
        self.create_subscription(RadioPacket, "radio_in", self.on_radio, 100)
        self.create_subscription(String, "executor", self.on_executor, 10)
        self.create_timer(float(cc["period"]), self.tick)

    def now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def on_orders(self, msg):
        if self.recovery:
            self.open_snapshot = {o.id: o for o in msg.open}
            self.snapshot_time = self.now()
        for oid in msg.done:
            if self.claims:
                if oid in (self.pending, self.exec_state.get("order")):
                    self.assign_pub.publish(String(data=json.dumps({"completed": oid})))
                self.claims.close(oid)
                if self.candidate and self.candidate.id == oid:
                    self.candidate = None
            if oid in self.agent.orders or oid in self.agent.bundle:
                self.agent.remove_order(oid, done=True)
        for o in msg.open:
            if self.claims and (o.id in self.claims.best or o.id in self.claims.closed):
                continue
            self.agent.add_order(Order(o.id, o.pickup, o.drop, o.reward))

    def on_radio(self, pkt):
        if pkt.topic != "cbba":
            return
        st = json.loads(pkt.payload)
        prev = self.neigh.get(pkt.sender, {})
        if (st["stamp"], st.get("seq", 0)) <= (prev.get("stamp", -1), prev.get("seq", 0)):
            return
        self.neigh[pkt.sender] = st
        if self.claims:
            peer = st.get("assignment")
            if (peer and peer["robot"] == pkt.sender and self.now() - st["stamp"] <= self.assignment_age
                    and peer["id"] in (self.pending, self.exec_state.get("order"))):
                self.assign_pub.publish(String(data=json.dumps({"peer": peer})))
            for oid, winner in self.claims.receive(st.get("claims", {})):
                if self.candidate and self.candidate.id == oid:
                    self.candidate = None
                    self.events.publish(String(data=json.dumps(dict(
                        robot=self.name, event="prevented", order=oid, winner=winner))))
                    self.get_logger().info(f"STAR1_YIELD {oid} {self.name} -> {winner}")
            for oid in self.claims.best:
                self.withdraw(oid)

    def withdraw(self, oid):
        # Remove the provisional order and release dependent bids.
        # Do not publish released: that would create a new copy of the order.
        ag = self.agent
        if oid in ag.bundle:
            ag._release_from(ag.bundle.index(oid))
        ag.orders.pop(oid, None)
        ag.y.pop(oid, None)
        ag.z.pop(oid, None)

    def on_executor(self, msg):
        self.exec_state = json.loads(msg.data)
        if self.pending and self.exec_state["state"] != "IDLE" and self.exec_state["state"] != "TO_HOME":
            self.pending = None

    def tick(self):
        now = self.now()
        if now <= 0.0:
            return
        if self.t_start is None:
            self.t_start = now
        ag = self.agent
        busy = self.exec_state["state"] not in ("IDLE", "TO_HOME") or self.pending is not None
        if busy:
            ag.start_station = self.exec_state.get("drop") or self.exec_state["station"]
            ag.start_delay = float(self.exec_state.get("free_in", 0.0))
        else:
            ag.start_station, ag.start_delay = self.exec_state["station"], 0.0
        ag.build_bundle()
        ag.consensus(self.neigh, now, self.stale_after)
        ag.forget_silent_winners(now, self.lost_after)
        if self.recovery:
            self.recover(now, busy)
            busy = busy or self.pending is not None
        ag.build_bundle()
        if self.claims:
            for oid in ag.committed - self.claims.closed:
                self.claims.close(oid)
            if self.candidate and self.candidate.id in self.claims.closed:
                self.candidate = None
        if self.candidate:
            if not busy and self.claims.ready(self.candidate.id):
                self.finalize(self.candidate, now)
        else:
            self.maybe_commit(now, busy)
        st = ag.export_state(now)
        if self.claims:
            self.sequence += 1
            st.update(seq=self.sequence, assignment=self.exec_state.get("assignment"))
            st["claims"] = self.claims.packet()
        if rclpy.ok():
            self.radio.publish(RadioPacket(sender=self.name, topic="cbba", payload=json.dumps(st)))

    def recover(self, now, busy):
        # One clock and bounded infrastructure latency are required. The
        # source only advertises open orders. All scheduling is local.
        timeout = float(self.recovery["timeout"])
        slot = float(self.recovery["slot"])
        names = self.wh.cfg["robots"]["names"]
        if self.candidate and self.candidate.id not in self.open_snapshot:
            self.claims.close(self.candidate.id)
            self.candidate = None
        for o in sorted(self.open_snapshot.values(),
                        key=lambda o: (o.created.sec, o.created.nanosec, o.id)):
            oid = o.id
            age = now - (o.created.sec + o.created.nanosec * 1e-9)
            owner = recovery_owner(names, age, timeout, slot)
            if age < timeout:
                continue
            self.withdraw(oid)
            self.claims.close(oid)
            if self.candidate and self.candidate.id == oid:
                self.candidate = None
            if (not busy and owner == self.name and oid not in self.agent.committed
                    and now - self.snapshot_time < slot / 4):
                self.finalize(o, now)
                busy = True

    def maybe_commit(self, now, busy):
        """Закрепить первый заказ маршрута за роботом, если исполнитель свободен,
        выигрыш стабилен commit_after секунд и все свежие соседи это подтвердили:
        их последние состояния отправлены уже после того, как заказ стал нашим.
        Без подтверждения два робота под нагрузкой (или на границе дальности связи)
        закрепляют один заказ: каждый считает себя победителем по устаревшим данным."""
        ag = self.agent
        head = ag.head()
        if head is None or ag.z.get(head) != self.name:
            self.head_since = (None, now)
            return
        if self.head_since[0] != head:
            self.head_since = (head, now)
            return
        if busy or now - self.head_since[1] < self.commit_after:
            return
        if now - self.t_start < self.stale_after:
            return                # прогрев: соседи ещё не услышаны
        for st in self.neigh.values():
            if now - st["stamp"] <= self.stale_after and st["stamp"] <= self.head_since[1]:
                return            # сосед ещё не мог узнать о нашем выигрыше
        o = ag.orders[head]
        if self.claims:
            if self.claims.propose(head, now):
                self.candidate = o
                self.withdraw(head)
                self.head_since = (None, now)
                self.get_logger().info(f"STAR1_CLAIM {head} {self.name}")
            return
        self.finalize(o, now)

    def finalize(self, o, now):
        if self.claims:
            self.claims.close(o.id)
            # Do not abandon another live proposal when recovering older work.
            if self.candidate and self.candidate.id == o.id:
                self.candidate = None
        self.agent.remove_order(o.id)
        self.pending = o.id
        self.head_since = (None, now)
        self.assign_pub.publish(String(data=json.dumps({"id": o.id, "at": now, "pickup": o.pickup, "drop": o.drop})))
        self.events.publish(String(data=json.dumps({"robot": self.name, "event": "committed", "order": o.id})))


def main():
    rclpy.init()
    node = CbbaNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException, RuntimeError):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
