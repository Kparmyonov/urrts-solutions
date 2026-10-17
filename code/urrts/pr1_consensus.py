"""ПР1. Консенсус, формация и сохранение связности (пособие, гл. 4; лекции 3–4).

Шаги бригады:
    шаг 1 — лапласиан и алгебраическая связность λ₂;
    шаг 2 — дискретный протокол консенсуса и допустимый шаг ε;
    шаг 3 — управление формацией по смещениям;
    шаг 4 — сближение с сохранением связности (веса, растущие у границы дальности);
    шаг 5 — устойчивый к злонамеренным соседям консенсус W-MSR (★, гл. 16 §16.8.3).
"""
import numpy as np


def laplacian(A):
    """Лапласиан L = D − A взвешенного неориентированного графа."""
    # >>> STUDENT ПР1-шаг1: L = D − A, где D — диагональная матрица степеней (сумм строк A).
    return np.diag(A.sum(axis=1)) - A
    # <<< STUDENT


def algebraic_connectivity(A):
    """Алгебраическая связность λ₂ — второе по возрастанию собственное число L.
    λ₂ > 0 тогда и только тогда, когда граф связен (теорема Фидлера)."""
    # >>> STUDENT ПР1-шаг1: собственные числа симметричной матрицы — np.linalg.eigvalsh (уже отсортированы).
    # >>> Для графа из одной вершины верните 0.0.
    if A.shape[0] < 2:
        return 0.0
    lambdas = np.linalg.eigvalsh(laplacian(A))
    lamda2 = float(lambdas[1])
    return max(lamda2, 0.0)
    # <<< STUDENT


def max_consensus_step(A):
    """Наибольший шаг ε, при котором P = I − εL — стохастическая матрица
    с положительной диагональю: ε < 1 / Δ_max (Δ_max — наибольшая степень).
    Возвращает 1 / Δ_max (граница, сам шаг берут строго меньше)."""
    # >>> STUDENT ПР1-шаг2: наибольшая взвешенная степень; для графа без рёбер верните np.inf.
    d_max = A.sum(axis=1).max()
    if d_max == 0.0:
        return np.inf
    return 1/d_max
    # <<< STUDENT


def consensus_step(x, A, eps):
    """Один шаг x⁺ = x − εLx. x — вектор (N,) или матрица (N, d) состояний."""
    # >>> STUDENT ПР1-шаг2: реализуйте через лапласиан; для (N, d) — по каждому столбцу (L @ x так и работает).
    return x - eps*(laplacian(A) @ x)
    # <<< STUDENT


def run_consensus(x0, A, eps, steps):
    """Итерации консенсуса; возвращает массив (steps+1, N[, d])."""
    xs = [np.asarray(x0, dtype=float)]
    for _ in range(steps):
        xs.append(consensus_step(xs[-1], A, eps))
    return np.array(xs)


def disagreement(x):
    """Норма рассогласования ‖x − x̄·1‖ (для (N, d) — по всем координатам)."""
    x = np.asarray(x, dtype=float)
    return float(np.linalg.norm(x - x.mean(axis=0)))


def formation_velocity(p, A, offsets, gain=1.0):
    """Формация по смещениям: uᵢ = −k Σⱼ aᵢⱼ ((pᵢ − δᵢ) − (pⱼ − δⱼ)).

    offsets — желаемые смещения δᵢ относительно общего центра, (N, 2).
    Замена ξᵢ = pᵢ − δᵢ сводит задачу к консенсусу по ξ, поэтому формация
    собирается при любом связном графе, а её положение не задано заранее."""
    # >>> STUDENT ПР1-шаг3: выразите через laplacian и замену ξ = p − δ.
    xi = np.asarray(p, dtype=float) - np.asarray(offsets, dtype=float)
    return -gain*(laplacian(A) @ xi)
    # <<< STUDENT


def formation_error(p, offsets):
    """Среднеквадратичная ошибка формы: отклонение ξᵢ = pᵢ − δᵢ от их среднего, м."""
    xi = np.asarray(p, dtype=float) - np.asarray(offsets, dtype=float)
    return float(np.sqrt(np.mean(np.sum((xi - xi.mean(axis=0)) ** 2, axis=1))))


def connectivity_weight(d, radius):
    """Вес ребра, сохраняющего связность: w(d) = (2R − d) / (R − d)²
    (Ji, Egerstedt, 2007). Вес растёт до бесконечности при d → R,
    поэтому ребро, существовавшее в начале, не рвётся."""
    # >>> STUDENT ПР1-шаг4: формула выше; при d ≥ R верните 0.0 (ребра нет).
    if d >= radius:
        return 0.0
    return (2*radius - d) / (radius - d)**2
    # <<< STUDENT


def rendezvous_velocity(p, A_init, radius, gain=1.0):
    """Сближение с сохранением связности: uᵢ = −k Σⱼ w(dᵢⱼ)(pᵢ − pⱼ) по рёбрам
    НАЧАЛЬНОГО графа A_init (новые рёбра не добавляются — это гарантирует,
    что ни одно из исходных рёбер не порвётся)."""
    # >>> STUDENT ПР1-шаг4: цикл по рёбрам A_init; dᵢⱼ = ‖pᵢ − pⱼ‖, вес connectivity_weight.
    p = np.asarray(p, dtype=float)
    u = np.zeros_like(p)
    for i, j in zip(*np.nonzero(A_init)):
        diff = p[i] - p[j]
        d = float(np.linalg.norm(diff))
        u[i] -= gain*connectivity_weight(d, radius)*diff
    return u
    # <<< STUDENT


def wmsr_step(x, A, F, eps, malicious=()):
    """Шаг W-MSR (Weighted Mean-Subsequence-Reduced), скалярное состояние.

    Нормальный агент i сортирует значения соседей, отбрасывает до F значений
    больше своего (наибольших) и до F значений меньше своего (наименьших),
    затем делает шаг консенсуса по оставшимся соседям. Злонамеренные агенты
    (malicious) свои значения не обновляют (их поведение задаёт вызывающий).
    Гарантия сходимости: граф (2F+1)-робастен (LeBlanc et al., 2013)."""
    # >>> STUDENT ПР1-шаг5: для каждого нормального i — соседи j, значения x[j];
    # >>> среди x[j] > x[i] отбросить F наибольших, среди x[j] < x[i] — F наименьших;
    # >>> x⁺ᵢ = xᵢ + ε Σ (xⱼ − xᵢ) по оставшимся.
    x = np.asarray(x, dtype=float)
    x_new = x.copy()
    for i in range(len(x)):
        if i in malicious:
            continue
        nbr = np.sort(x[A[i]>0])
        upper = nbr[nbr > x[i]]
        lower = nbr[nbr < x[i]]
        equal = nbr[nbr == x[i]]
        kept = np.concatenate([ lower[F:], equal, upper[:len(upper)-F]])
        x_new[i] = x[i] + eps * (kept - x[i]).sum()
    return x_new
    # <<< STUDENT
