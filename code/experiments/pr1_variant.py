"""ПР1, вариант 7. Консенсус с шумом связи.

К значению каждого соседа при приёме добавляется гауссов шум N(0, σ²), свой на каждое
сообщение. Как ведут себя рассогласование и среднее группы? Сравниваем σ = 0, 0.01, 0.1.

    python experiments/pr1_variant.py [--seed N] [--out каталог] [--quick]
"""
import os

import numpy as np
import matplotlib.pyplot as plt

from _common import parse, write_table, done
from urrts import graph, plot
from urrts import pr1_consensus as pr1

N = 12            # роботов
RADIUS = 0.45     # радиус связи случайного геометрического графа, как в Э1
SIGMAS = (0.0, 0.01, 0.1)


def noisy_consensus_step(x, A, eps, sigma, rng):
    """Шаг консенсуса, где робот i получает от соседа j значение xⱼ + nᵢⱼ, nᵢⱼ ~ N(0, σ²).

    xᵢ⁺ = xᵢ + ε Σⱼ aᵢⱼ (xⱼ + nᵢⱼ − xᵢ) = (обычный шаг) + ε Σⱼ aᵢⱼ nᵢⱼ."""
    noise = rng.normal(0.0, sigma, size=A.shape)
    return pr1.consensus_step(x, A, eps) + eps*((A*noise).sum(axis=1))


def one_run(A, x0, eps, sigma, steps, rng):
    """Один прогон → (рассогласование (steps+1,), уход среднего |x̄(k) − x̄(0)| (steps+1,))."""
    x = np.asarray(x0, dtype=float)
    dis, drift = [], []
    for _ in range(steps + 1):
        dis.append(pr1.disagreement(x))
        drift.append(abs(x.mean()-x0.mean()))
        x = noisy_consensus_step(x, A, eps, sigma, rng)
    return np.array(dis), np.array(drift)


def theory_drift(A, eps, sigma, k):
    """Теоретический СКО ухода среднего: (εσ/N)·√(k·Σdᵢ)."""
    return eps * sigma / len(A) * np.sqrt(k * A.sum())


if __name__ == "__main__":
    args = parse("ПР1")
    rng = np.random.default_rng(args.seed)
    runs = 5 if args.quick else 20
    steps = 500 if args.quick else 2000
    k = np.arange(steps + 1)

    # один и тот же набор графов и начальных значений для всех σ — сравнение честное
    cases = []
    for _ in range(runs):
        _, A = graph.random_geometric_graph(N, RADIUS, rng)
        cases.append((A, rng.normal(size=N)))

    rows = []
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    for sigma in SIGMAS:
        D, M, th = [], [], []
        for A, x0 in cases:
            eps = 0.5 * pr1.max_consensus_step(A)
            d, m = one_run(A, x0, eps, sigma, steps, rng)
            D.append(d)
            M.append(m)
            th.append(theory_drift(A, eps, sigma, k))
        D, M, th = np.array(D), np.array(M), np.array(th)      # (runs, steps+1)

        label = "σ = %g" % sigma
        ax1.semilogy(k, np.median(D, axis=0), label=label)
        if sigma > 0:
            line, = ax2.loglog(k[1:], np.sqrt(np.mean(M ** 2, axis=0))[1:], label=label)
            ax2.loglog(k[1:], th.mean(axis=0)[1:], "--", color=line.get_color(),
                       label=label + ", теория")

        # «пол» рассогласования — среднее по второй половине прогона (переходный процесс уже прошёл)
        floor = D[:, steps // 2:].mean(axis=1)
        rows.append([sigma, float(floor.mean()), float(floor.std()),
                     float(np.sqrt(np.mean(M[:, -1] ** 2))), float(th[:, -1].mean())])

    ax1.set_xlabel("итерация k")
    ax1.set_ylabel("‖x − x̄‖, медиана по прогонам")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("итерация k")
    ax2.set_ylabel("СКО |x̄(k) − x̄(0)|")
    ax2.grid(alpha=0.3)
    ax2.legend()
    fig.suptitle("Консенсус с шумом связи, N = %d, %d прогонов" % (N, runs))
    path = os.path.join(args.out, "variant7_noise.png")
    plot.save(path, fig)
    done(path)
    write_table(os.path.join(args.out, "variant7_noise.csv"),
                ["sigma", "пол_рассогласования", "разброс_пола", "уход_среднего_СКО_в_конце",
                 "уход_среднего_теория"],
                [[r[0]] + [round(v, 5) for v in r[1:]] for r in rows])