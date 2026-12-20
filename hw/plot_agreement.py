"""Generate the convergence figure from analyze_bags.py output."""

import csv
import statistics
import sys
from pathlib import Path

d = Path(sys.argv[1])
final = (d / "agreement.csv").exists()
if final:
    rows = [
        r
        for r in csv.DictReader((d / "agreement.csv").open())
        if int(r["order"][1:]) <= 6
    ]
else:
    rows = list(csv.DictReader((d / "convergence.csv").open()))
    runs = list(csv.DictReader((d / "bags.csv").open()))
parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="760" height="300">',
    '<rect width="100%" height="100%" fill="white"/>',
    '<g font-family="DejaVu Sans" font-size="16" fill="#16304a">',
    '<text x="20" y="24">Потери, %</text><text x="150" y="24">Согласовано из 18</text>',
    '<text x="490" y="24">Медиана времени, с</text>',
]
for i in range(6):
    prefix = ("radio" if final else "") + f"{10 * i}_"
    group = [r for r in rows if r["run"].startswith(prefix)]
    if final:
        waits = [
            float(r["committed"]) - float(r["created"]) for r in group if r["committed"]
        ]
        for r in group:
            r["seconds"] = r["delay"]
    else:
        waits = [float(r["wait"]) for r in runs if r["run"].startswith(prefix)]
    assert len(group) == 18 and (final or len(waits) == 3)
    values = [float(r["seconds"]) for r in group if r["seconds"]]
    median = statistics.median(values)
    print(
        i * 10,
        len(values),
        median,
        statistics.median(waits) if final else statistics.mean(waits),
    )
    y = 40 + 42 * i
    for x, width, value, color in [
        (150, 14 * len(values), len(values), "#236995"),
        (490, 38 * median, f"{median:.2f}".replace(".", ","), "#af5229"),
    ]:
        parts.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="22" fill="{color}"/>'
        )
        parts.append(f'<text x="{x + width + 8}" y="{y + 17}">{value}</text>')
    parts.append(f'<text x="50" y="{y + 17}">{i * 10}</text>')
(d / "agreement.svg").write_text("\n".join(parts + ["</g></svg>"]))
