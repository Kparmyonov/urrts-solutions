"""Read-only action and radio timing hooks for probe.py (Python 3.12)."""

import json
import sys


def install(role, watch, emit, start, end, line):
    from urrts_fleet.traffic_node import TrafficNode
    from urrts_fleet.traffic_core import Traffic
    from urrts_fleet.executor_node import ExecutorNode
    from urrts_sim.sim2d_node import Sim2D
    from rclpy.action.client import ClientGoalHandle
    from rclpy.action.server import ServerGoalHandle

    def uid(gh):
        return bytes(gh.goal_id.uuid).hex() if gh else None

    if role == "executor":
        ref = []

        def commands(v, _):
            n = v["self"]
            ref[:] = [n]
            emit(n.now(), "commands", n.fsm.state, v["cmds"], uid(n.goal_handle))

        watch(ExecutorNode.run, start, commands)

        def cancel(v, _):
            emit(ref[0].now(), "cancel_request", uid(v["self"]))

        watch(ClientGoalHandle.cancel_goal_async, start, cancel)

        def accepted(v, _):
            emit(
                v["self"].now(),
                "accepted",
                uid(v["fut"].result()),
                v["kind"],
                v["station"],
            )

        watch(ExecutorNode.on_goal, start, accepted)

        def result(v, _):
            emit(v["self"].now(), "result", uid(v["gh"]), v["fut"].result().status)

        watch(ExecutorNode.on_result, start, result)

    if role == "traffic":
        ref = []

        def execute(v, _):
            n = v["self"]
            ref[:] = [n]
            emit(n.now(), "execute", uid(v["gh"]), v["gh"].request.station)

        watch(TrafficNode.execute, start, execute)

        def done(v, _, res):
            emit(v["self"].now(), "exit", uid(v["gh"]), res.message)

        watch(TrafficNode.execute, end, done)

        def update(v, _, res):
            c = v["self"]
            f = sys._getframe(2)
            fn = f.f_code.co_name
            frame = f.f_back
            gh = frame.f_locals.get("gh") if frame else None
            if ref:
                emit(ref[0].now(), fn, uid(gh), c.goal, c.route, c.want, c.reserved)

        for func in (
            Traffic.clear,
            Traffic.set_goal,
            Traffic.arrived,
            Traffic.replan_around,
        ):
            watch(func, end, update)

        def ack(v, _):
            if ref:
                emit(ref[0].now(), "canceled", uid(v["self"]))

        watch(ServerGoalHandle.canceled, start, ack)

        def event(v, _, res):
            if ref:
                emit(ref[0].now(), "status", uid(v["self"]), v["self"].status)

        watch(ServerGoalHandle._update_state, end, event)
        prev = []

        def tick(v, _, res):
            n = v["self"]
            emit(n.now(), "tick")
            c = n.core
            state = [c.want, list(c.route), list(c.reserved), n.goal_active, n.driving]
            if prev != state:
                emit(n.now(), "route", *state)
                prev[:] = state

        watch(TrafficNode.tick, end, tick)
    if role == "sim":

        def relay(v, _):
            p = v["msg"]
            if p.topic == "traffic":
                emit(v["self"].t, "relay", p.sender, json.loads(p.payload)["stamp"])

        watch(Sim2D.on_radio, start, relay)
