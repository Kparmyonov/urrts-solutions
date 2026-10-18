"""ПР1. Графики по журналам Webots: траектории и ошибка формы во времени.

Сначала прогоны:
    python webots/run.py run pr1_formation --seed 7
    python webots/run.py run pr1_formation_fail --seed 7
Потом:
    python experiments/pr1_webots.py
"""
import os

import numpy as np
import matplotlib.pyplot as plt

from _common import parse, done, HERE
from urrts import plot
from urrts import pr1_consensus as pr1

LOGS = os.path.join(os.path.dirname(HERE), "reports", "webots")
SCENARIOS = {"pr1_formation": None, "pr1_formation_fail": 20.0}   # сценарий → момент отказа, с
N = 6
SIZE = 0.2                                                         # радиус шестиугольника, как в run.py


def hexagon_offsets(n, size):
    """Смещения δᵢ вершин правильного n-угольника радиуса size, (n, 2)."""
    ang = 2 * np.pi * np.arange(n) / n
    return size * np.c_[np.cos(ang), np.sin(ang)]


def load_log(path):
    """Журнал Webots → (t, P): t — моменты времени (T,), P — позиции (T, N, 2).

    В CSV по строке на робота на каждый момент: t, robot, x, y."""
    d = np.genfromtxt(path, delimiter=",", names=True)
    times = np.unique(d["t"])
    P = np.zeros((len(times), N, 2))
    for k, t in enumerate(times):
        rows = d[d["t"] == t]
        rows = rows[np.argsort(rows["robot"])]
        P[k] = np.c_[rows["x"], rows["y"]]
    return times, P


def plot_trajectories(ax, P, title):
    """По линии на робота; кружок — старт, крестик — финиш."""
    for i in range(N):
        x, y = P[:, i, 0], P[:, i, 1]            # робот i во все моменты времени
        line, = ax.plot(x, y, lw=1, label="робот %d" % i)
        c = line.get_color()                       # отметки того же цвета, что и линия
        ax.plot(x[0], y[0], "o", color=c)          # старт
        ax.plot(x[-1], y[-1], "x", color=c, ms=8)  # финиш
    ax.legend(fontsize=7)
    ax.set_aspect("equal")
    ax.set_xlabel("x, м")
    ax.set_ylabel("y, м")
    ax.set_title(title)
    ax.grid(alpha=0.3)


def plot_error(ax, t, err, t_fail):
    """Ошибка формы во времени (логарифмическая шкала), порог 2 см, момент отказа."""
    ax.semilogy(t, err)
    ax.axhline(0.02, color="gray", ls="--", lw=0.8, label="2 см")
    if t_fail is not None:
        ax.axvline(t_fail, color="tab:red", ls=":", label="отказ робота 2")
    ax.set_xlabel("t, с")
    ax.set_ylabel("ошибка формы, м")
    ax.grid(alpha=0.3)
    ax.legend()


if __name__ == "__main__":
    args = parse("ПР1")
    offsets = hexagon_offsets(N, SIZE)
    for name, t_fail in SCENARIOS.items():
        path = os.path.join(LOGS, name + ".csv")
        if not os.path.exists(path):
            print("нет журнала", path, "— сначала прогон Webots")
            continue
        t, P = load_log(path)
        err = [pr1.formation_error(P[k], offsets) for k in range(len(t))]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
        plot_trajectories(ax1, P, name)
        plot_error(ax2, t, err, t_fail)
        out = os.path.join(args.out, "webots_" + name + ".png")
        plot.save(out, fig)
        done(out)
        print("  ошибка в конце: %.4f м" % err[-1])
        if t_fail is not None:
            print("  ошибка в момент отказа: %.4f м" % err[np.argmin(abs(t - t_fail))])