"""Instrument the unmodified course launches and keep every attempt."""

import gzip
import json
import os
import shutil
import signal
import subprocess as sp
import sys
import time
from contextlib import ExitStack
from pathlib import Path
import yaml
import webots_retry

here = Path(__file__).resolve().parent


def run(mode, seed):
    web = mode.startswith("web")
    assert mode in ("r4", "double", "sim", "sim_fail", "web", "web_fail") and seed in (7, 8, 9)
    root = Path("/results")
    assert shutil.disk_usage(root).free > 2 * 1024**3
    d = root / f"{mode}_{seed}"
    d.mkdir()
    cfg = (
        here / "final_configs" / ("warehouse_webots.yaml" if web else "warehouse.yaml")
    )
    shutil.copyfile(cfg, d / "config.yaml")
    names = yaml.safe_load(cfg.read_text())["robots"]["names"]
    webots_retry.ROBOTS = tuple(names)
    args = ["ros2", "launch"] + (
        ["urrts_webots", "fleet_webots.launch.py", "gui:=false"]
        if web
        else [
            "urrts_bringup",
            "fleet_sim.launch.py",
            "traffic:=true",
            "time_scale:=1.0",
        ]
    )
    args.extend([f"config:={cfg}", f"seed:={seed}", "duration:=600", f"log_dir:={d}"])
    if mode in ("r4", "double"):
        args.remove("duration:=600")
        args.append("duration:=12" if mode == "r4" else "duration:=100")
        if mode == "r4":
            args.append("faults:=2:r2:stop")
    if mode.endswith("_fail"):
        args.append("faults:=300:r2:stop")
    os.environ["ROS_DOMAIN_ID"] = str((100 if web else 60) + seed)
    env = dict(
        os.environ,
        VERIFY_MODE=mode,
        URRTS_FINAL_TRACE=str(d),
        MOTION_TRACE="1",
        PYTHONPATH=f"{here}/final_probe:{here}:" + os.environ.get("PYTHONPATH", ""),
    )
    (d / "command.json").write_text(json.dumps(args))
    obs = d if web else d / "monitor"
    obs.mkdir(exist_ok=True)
    with ExitStack() as stack:
        spin, last = webots_retry.observe(obs, stack)
        log = stack.enter_context((d / "launch.log").open("x"))
        p = sp.Popen(
            args, env=env, stdout=log, stderr=sp.STDOUT, start_new_session=True
        )
        start = time.monotonic()
        checks = []
        try:
            while p.poll() is None:
                spin()
                if web and not checks and min(last.values(), default=0) > 20:
                    checks.append(
                        sp.Popen(
                            [
                                "bash",
                                "-c",
                                """
for n in "$@"; do
    for attempt in 1 2 3; do
        value=$(ros2 param get "/$n/bt_navigator" default_server_timeout 2>&1)
        echo "$value" >>"$0/$n-nav.txt"
        [[ "$value" == "Integer value is: 250" ]] && break
    done
done
""",
                                str(d),
                                *names,
                            ]
                        )
                    )
                if time.monotonic() - start > 1500:
                    raise TimeoutError(mode)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGINT)
                p.wait(timeout=45)
            for check in checks:
                check.wait(timeout=10)
    for f in d.rglob("*.jsonl"):
        with (
            f.open("rb") as src,
            gzip.open(str(f) + ".gz", "xb", compresslevel=3) as dest,
        ):
            shutil.copyfileobj(src, dest)
        f.unlink()
    print(mode, seed, (d / "result.json").read_text())


if __name__ == "__main__":
    for key in sys.argv[1:]:
        mode, seed = key.rsplit("_", 1)
        run(mode, int(seed))
