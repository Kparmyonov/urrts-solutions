"""Generate full Sim2D and Webots configs without modifying historical inputs."""
from pathlib import Path
import yaml


def main():
    root = Path(__file__).resolve().parent
    overlay = yaml.safe_load((root / "combined_profile.yaml").read_text())
    source = root / "urrts_ws/src"
    output = root / "final_configs"
    output.mkdir(exist_ok=True)
    for name in ("urrts_bringup/config/warehouse.yaml", "urrts_webots/config/warehouse_webots.yaml"):
        config = yaml.safe_load((source / name).read_text())
        for section in ("cbba", "traffic"):
            config[section].update(overlay[section])
        target = output / Path(name).name
        content = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)
        if target.exists() and target.read_text() != content:
            raise SystemExit(f"Сохраните предыдущую конфигурацию отдельно: {target}")
        target.write_text(content)
        print(target)


if __name__ == "__main__":
    main()
