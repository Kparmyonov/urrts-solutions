"""Ubuntu host: python3 webots_retry.py [path-to-repo]. No changes to Git refs."""

import csv
import json
import math
import os
import shutil
import signal
import subprocess as sp
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from contextlib import ExitStack
from collections import defaultdict

ROBOTS = ("r1", "r2", "r3")
MODES = ("web", "web_fail", "sim_02", "sim_03")
JOBS = [
    ("web", 8, 61),
    ("web_fail", 8, 62),
    ("web", 9, 65),
    ("web_fail", 9, 66),
    ("web_fail", 7, 69),
]
REV = "2c41878c8b01775b4e76a16972b548639aecc2ea"


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def host():
    script = Path(__file__).resolve()
    repo = (
        Path(sys.argv[1]).expanduser()
        if len(sys.argv) > 1
        else Path.home() / "urrts-solutions"
    ).resolve()
    os.chdir(repo)
    cfg = repo / "docker/compose.nvidia-linux.yaml"
    require(
        cfg.exists(), f"Нет {cfg}. Нужна конфигурация NVIDIA из первого запуска Webots."
    )
    if sp.run(
        ["git", "rev-parse", "--verify", "-q", "refs/tags/hw4^{commit}"],
        stdout=sp.DEVNULL,
    ).returncode:
        sp.run(["git", "fetch", "origin", "tag", "hw4"], check=True)
    sha = sp.check_output(
        ["git", "rev-parse", "refs/tags/hw4^{commit}"], text=True
    ).strip()
    require(sha == REV, "Тег hw4 изменился. Проверьте версию перед сравнением.")
    require(shutil.disk_usage(repo).free > 1_000_000_000, "Свободно меньше 1 ГБ")
    with tempfile.TemporaryDirectory(prefix="urrts4-") as name:
        d = Path(name)
        auth = d / "display.auth"
        auth.touch(mode=0o600)
        cookie = sp.check_output(["xauth", "nlist", os.environ["DISPLAY"]])
        require(
            cookie.strip(), "Нет cookie X11, запускайте из терминала рабочего стола"
        )
        sp.run(
            ["xauth", "-f", str(auth), "nmerge", "-"],
            input=b"".join(b"ffff" + x[4:] + b"\n" for x in cookie.splitlines() if x),
            check=True,
        )
        os.environ["URRTS_XAUTH"] = str(auth)
        # Keep the host cookie outside the build mount.
        d = d / "build"
        d.mkdir()
        with (d / "src.tar").open("wb") as f:
            sp.run(
                ["git", "archive", sha, "hw/urrts_ws/src", "reports/hw/stage4"],
                stdout=f,
                check=True,
            )
        with tarfile.open(d / "src.tar") as tf:
            tf.extractall(d, filter="data")
        shutil.copyfile(script, d / "batch.py")
        logs = repo / "reports/hw/webots_retry"
        logs.mkdir(exist_ok=True, parents=True)
        print("Результаты:", logs, flush=True)
        cmd = [
            "docker",
            "compose",
            "-f",
            "compose.yaml",
            "-f",
            cfg.name,
            "run",
            "--rm",
            "--name",
            "urrts-webots-retry",
            "-v",
            f"{d}:/tmp/s4",
            "urrts",
            "bash",
            "-ec",
            """unset ROS_LOCALHOST_ONLY
source /opt/ros/jazzy/setup.bash
cd /tmp/s4/hw/urrts_ws
colcon build --symlink-install
source install/setup.bash
command -v webots
exec python3 -u /tmp/s4/batch.py --inside""",
        ]
        if (
            shutil.which("systemd-inhibit")
            and sp.run(
                ["systemd-inhibit", "--what=sleep", "true"], stderr=sp.DEVNULL
            ).returncode
            == 0
        ):
            cmd = ["systemd-inhibit", "--what=sleep", "--why=Webots stage4"] + cmd
        sp.run(cmd, cwd=repo / "docker", check=True)
    print("Готово:", repo / "reports/hw/webots_retry.tar.gz")


def observe(d, stack):
    import rclpy
    from geometry_msgs.msg import PoseStamped
    from nav_msgs.msg import Odometry
    from std_msgs.msg import Bool

    rclpy.init(args=[])
    stack.callback(lambda: rclpy.shutdown() if rclpy.ok() else None)
    node = rclpy.create_node("stage4_trajectory_recorder")
    stack.callback(node.destroy_node)
    pos = csv.writer(stack.enter_context((d / "positions.csv").open("w", newline="")))
    vel = csv.writer(stack.enter_context((d / "motion.csv").open("w", newline="")))
    pos.writerow(["t", "robot", "x", "y", "stopped"])
    vel.writerow(["t", "robot", "yaw", "v", "omega"])
    halted = set()
    last = {}
    coords = {}
    distance = defaultdict(float)
    states = {}
    from std_msgs.msg import String
    from urrts_interfaces.msg import RadioPacket
    from action_msgs.msg import GoalStatusArray

    trace = stack.enter_context((d / "trace.jsonl").open("w", buffering=1))
    seen = {}

    def write(key, value):
        if key != "events" and seen.get(key) == value:
            return
        seen[key] = value
        print(
            json.dumps([max(last.values(), default=0), key, value], ensure_ascii=False),
            file=trace,
        )

    def radio(m, key):
        if m.topic == "traffic":
            v = json.loads(m.payload)
            v.pop("stamp", None)
            write(key + "/" + m.sender, v)

    def state(m, n):
        states[n] = json.loads(m.data).get("state")
        write(n + "/executor", m.data)

    node.create_subscription(
        String, "/fleet/events", lambda m: write("events", m.data), 100
    )
    for n in ROBOTS:
        node.create_subscription(
            String, f"/{n}/executor", lambda m, n=n: state(m, n), 50
        )
        node.create_subscription(
            String, f"/{n}/assign", lambda m, n=n: write(n + "/assign", m.data), 50
        )
        for io in ("radio_in", "radio_out"):
            key = n + "/" + io
            node.create_subscription(
                RadioPacket, "/" + key, lambda m, key=key: radio(m, key), 100
            )
        for act in ("goto", "drive", "handle", "navigate_to_pose"):
            key = n + "/" + act + "/_action/status"
            node.create_subscription(
                GoalStatusArray,
                "/" + key,
                lambda m, key=key: write(key, [v.status for v in m.status_list]),
                30,
            )

    def graph():
        write("nodes", sorted(node.get_node_names_and_namespaces()))
        write(
            "links",
            {
                p: [node.count_publishers(p), node.count_subscribers(p)]
                for p in [
                    "/" + n + "/" + a
                    for n in ROBOTS
                    for a in ("executor", "assign", "radio_in", "radio_out", "pose")
                ]
                + ["/clock", "/fleet/orders"]
            },
        )
        print(
            "Путь, м:",
            {n: round(distance[n], 2) for n in ROBOTS},
            "Состояния:",
            states,
            flush=True,
        )

    node.create_timer(20.0, graph)

    def stamp(m):
        return round(m.header.stamp.sec + 1e-9 * m.header.stamp.nanosec, 6)

    def pose(m, n):
        t = stamp(m)
        p = m.pose.position
        pos.writerow([t, n, p.x, p.y, int(n in halted)])
        xy = (p.x, p.y)
        distance[n] += math.dist(coords.get(n, xy), xy)
        coords[n] = xy
        last[n] = t

    def odom(m, n):
        q = m.pose.pose.orientation
        vel.writerow(
            [
                stamp(m),
                n,
                2 * math.atan2(q.z, q.w),
                m.twist.twist.linear.x,
                m.twist.twist.angular.z,
            ]
        )

    for n in ROBOTS:
        node.create_subscription(
            PoseStamped, f"/{n}/pose", lambda m, n=n: pose(m, n), 100
        )
        node.create_subscription(Odometry, f"/{n}/odom", lambda m, n=n: odom(m, n), 100)
        node.create_subscription(
            Bool, f"/{n}/halt", lambda m, n=n: halted.add(n) if m.data else None, 10
        )
    return lambda: rclpy.spin_once(node, timeout_sec=0.15), last


def run(d, mode, seed, cfg, domain):
    web = mode.startswith("web")
    args = ["ros2", "launch"] + (
        ["urrts_webots", "fleet_webots.launch.py", "gui:=false"]
        if web
        else ["urrts_bringup", "fleet_sim.launch.py", "traffic:=true", "time_scale:=2"]
    )
    args.extend([f"config:={cfg}", f"seed:={seed}", "duration:=600", f"log_dir:={d}"])
    if mode == "web_fail":
        args.append("faults:=300:r2:stop")
    os.environ["ROS_DOMAIN_ID"] = str(domain)
    with ExitStack() as stack:
        if web:
            spin, last = observe(d, stack)
        log = stack.enter_context((d / "launch.log").open("w"))
        p = sp.Popen(args, stdout=log, stderr=sp.STDOUT, start_new_session=True)
        start = time.monotonic()
        report = 30
        try:
            while p.poll() is None:
                if web:
                    spin()
                else:
                    time.sleep(0.4)
                elapsed = time.monotonic() - start
                if elapsed >= report:
                    print("  ", int(elapsed), "с", last if web else "sim2d", flush=True)
                    report += 30
                if web and elapsed > 90:
                    require(len(last) == 3, "Не обнаружены все /pose")
                require(elapsed < 1500, "Тайм-аут запуска")
        finally:
            if p.poll() is None:
                for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(p.pid, sig)
                        p.wait(timeout=12)
                        break
                    except ProcessLookupError:
                        break
                    except sp.TimeoutExpired:
                        pass
    if p.returncode:
        print("Код завершения ros2 launch", p.returncode, "— проверяю файлы")


def validate(d, mode, seed):
    data = json.loads((d / "result.json").read_text())
    fail = mode == "web_fail"
    require(
        data["seed"] == seed
        and 598 <= data["time"] <= 603
        and data["faults"] == ("300:r2:stop" if fail else ""),
        f"{d}: неверные параметры",
    )
    with (d / "orders.csv").open() as f:
        orders = list(csv.DictReader(f))
    require(
        len(orders) > 0 and len(orders) >= data["orders_created"],
        f"{d}: неполный orders.csv",
    )
    stream = [
        (
            r["id"],
            r["pickup"],
            r["drop"],
            round(float(r["created"]) - float(orders[0]["created"]), 3),
        )
        for r in orders
    ]
    times = defaultdict(list)
    stop = None
    with (d / "positions.csv").open() as f:
        for r in csv.DictReader(f):
            t = float(r["t"])
            n = r["robot"]
            require(
                all(math.isfinite(float(r[k])) for k in ("t", "x", "y")), f"{d}: NaN"
            )
            if times[n]:
                require(t >= times[n][-1], f"{d}: сброс часов")
            times[n].append(t)
            if int(r["stopped"]):
                require(fail and n == "r2", f"{d}: неожиданный stop")
                if stop is None:
                    stop = t
    require(set(times) == set(ROBOTS), f"{d}: нет данных всех трёх роботов")
    for n, a in times.items():
        require(
            a[0] < 10
            and a[-1] >= 598
            and len(a) > 900
            and max(y - x for x, y in zip(a, a[1:])) < 5,
            f"{d}: неполная траектория {n}, {a[0]} .. {a[-1]} с",
        )
    if fail:
        require(
            stop is not None and 298 <= stop <= 304, f"{d}: проверь /r2/halt, t={stop}"
        )
    return dict(
        mode=mode,
        seed=seed,
        **{
            k: data[k]
            for k in (
                "time",
                "orders_created",
                "orders_delivered",
                "throughput_per_min",
                "lead_time_mean",
                "duplicates",
                "path_conflicts",
            )
        },
        halt_t=stop or "",
        positions=sum(map(len, times.values())),
    ), stream


def batch(root, repo):
    old = root / "reports/hw/stage4"
    out = repo / "reports/hw/webots_retry"
    out.mkdir(exist_ok=True, parents=True)
    cfg = root / "hw/urrts_ws/src/urrts_webots/config/warehouse_webots.yaml"
    script = Path(__file__).resolve()
    shutil.copyfile(script, out / "webots_retry.py")
    (out / "source.txt").write_text(
        f"hw4 {REV}, GUI off, ROS_LOCALHOST_ONLY unset. Full 600 s Webots runs. Original runs kept in stage4_extra."
    )
    rows = []
    for i, (mode, seed, domain) in enumerate(JOBS, 1):
        d = out / f"{mode}_{seed}"
        print(f"[{i}/5] {d.name}", flush=True)
        if d.exists():
            try:
                row, orders = validate(d, mode, seed)
            except (OSError, ValueError, RuntimeError, KeyError, IndexError):
                d.rename(out / f"partial_{d.name}_{time.time_ns()}")
            else:
                print("Уже завершён, пропускаю")
        if not d.exists():
            d.mkdir()
            sp.run(
                [
                    sys.executable,
                    "-u",
                    str(script),
                    "--one",
                    str(d),
                    mode,
                    str(seed),
                    str(cfg),
                    str(domain),
                ],
                check=True,
            )
            row, orders = validate(d, mode, seed)
        ref = (
            (old if seed == 7 else repo / "reports/hw/stage4_extra")
            / f"sim_02_{seed}"
            / "orders.csv"
        )
        row["same_orders"] = "unknown"
        if ref.is_file():
            with ref.open() as f:
                a = list(csv.DictReader(f))
            row["same_orders"] = orders == [
                (
                    r["id"],
                    r["pickup"],
                    r["drop"],
                    round(float(r["created"]) - float(a[0]["created"]), 3),
                )
                for r in a
            ]
        print(row, flush=True)
        rows.append(row)
        with (out / "summary.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerows(rows)
        if not row["orders_delivered"]:
            print("ВНИМАНИЕ: ноль доставок. Сохранены trace.jsonl и launch.log.")
        time.sleep(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        root = Path("/tmp/s4")
        repo = Path.home() / "ws"
        out = repo / "reports/hw/webots_retry"
        try:
            batch(root, repo)
        finally:
            with tarfile.open(out.parent / "webots_retry.tar.gz", "w:gz") as archive:
                archive.add(out, arcname="webots_retry")
    elif sys.argv[1:2] == ["--one"]:
        _, _, d, m, s, cfg, domain = sys.argv
        os.environ.pop("ROS_LOCALHOST_ONLY", None)
        run(Path(d), m, int(s), Path(cfg), int(domain))
    else:
        host()
