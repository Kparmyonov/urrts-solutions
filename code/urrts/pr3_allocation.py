"""ПР3. Распределение задач в группе роботов (пособие, гл. 10 и §9.7; лекции 9–10).

Шаги бригады:
    шаг 1 — жадное назначение и сравнение с оптимальным (венгерский алгоритм);
    шаг 2 — последовательный одиночный аукцион (SSI) с маршрутами из нескольких задач;
    шаг 3 — CBBA, фаза построения пакета (bundle);
    шаг 4 — CBBA, фаза консенсуса и освобождение потерянных задач.

Модель: робот стартует в точке, объезжает свои задачи по маршруту с постоянной
скоростью. Задача j имеет награду R_j, которая дисконтируется временем
прибытия: робот получает R_j·λ^{t_j}. Такая оценка обладает свойством
«убывающей предельной выгоды», при котором CBBA гарантированно сходится
к бесконфликтному распределению не хуже 50 % оптимума (Choi, Brunet, How, 2009).
"""
import numpy as np
from scipy.optimize import linear_sum_assignment


# ---------------------------------------------------------------------------
# Шаг 1. Назначения «один робот — одна задача»
# ---------------------------------------------------------------------------

def cost_matrix(robots, tasks):
    """C[i, j] — евклидово расстояние от робота i до задачи j."""
    r = np.asarray(robots, dtype=float)
    t = np.asarray(tasks, dtype=float)
    return np.linalg.norm(r[:, None, :] - t[None, :, :], axis=2)


def optimal_assignment(C):
    """Оптимальное назначение (венгерский алгоритм, пособие §10.2).
    Возвращает словарь {робот: задача} и суммарную стоимость."""
    rows, cols = linear_sum_assignment(np.asarray(C))
    return {int(i): int(j) for i, j in zip(rows, cols)}, float(np.asarray(C)[rows, cols].sum())


def greedy_assignment(C):
    """Жадное назначение: пока есть свободные робот и задача, выбрать пару
    с наименьшей стоимостью среди свободных. При равенстве — меньший номер
    робота, затем меньший номер задачи.
    Возвращает словарь {робот: задача} и суммарную стоимость."""
    # >>> STUDENT ПР3-шаг1: число пар = min(число роботов, число задач).
    C = np.asarray(C, dtype=float)
    work = C.copy()
    result, total = {}, 0.0
    for _ in range(min(C.shape)):
        i, j = np.unravel_index(np.argmin(work), work.shape)
        result[int(i)] = int(j)
        total += C[i, j]
        work[i, :] = np.inf    # робот занят
        work[:, j] = np.inf    # задача занята
    return result, total
    # <<< STUDENT


# ---------------------------------------------------------------------------
# Шаг 2. Последовательный одиночный аукцион (SSI)
# ---------------------------------------------------------------------------

def route_length(start, route, tasks):
    """Длина маршрута start → tasks[route[0]] → … (без возврата)."""
    pts = [np.asarray(start, dtype=float)] + [np.asarray(tasks[j], dtype=float) for j in route]
    return float(sum(np.linalg.norm(pts[k + 1] - pts[k]) for k in range(len(pts) - 1)))


def best_insertion(start, route, tasks, j):
    """Лучшая позиция вставки задачи j в маршрут и прирост длины.
    Возвращает (позиция, прирост): новый маршрут = route[:pos] + [j] + route[pos:].
    При равенстве — меньшая позиция."""
    # >>> STUDENT ПР3-шаг2: перебор позиций 0 … len(route).
    best_pos = 0
    best_len = np.inf
    route_len = route_length(start, route, tasks)
    for pos in range(len(route)+1):
        new_route = route[:pos] + [j] + route[pos:]
        new_route_len = route_length(start, new_route, tasks)
        if new_route_len < best_len:
            best_pos = pos
            best_len = new_route_len
    return best_pos, best_len - route_len
    # <<< STUDENT


def ssi_auction(robots, tasks):
    """SSI-аукцион с критерием MiniSum (сумма длин маршрутов).

    В каждом раунде каждый робот ставку на каждую свободную задачу — прирост
    длины своего маршрута при лучшей вставке. Выигрывает наименьшая ставка
    во всём раунде (при равенстве — меньший номер робота, затем задачи),
    задача вставляется в маршрут победителя. Раундов столько, сколько задач.
    Возвращает (список маршрутов по роботам, число раундов, число ставок)."""
    # >>> STUDENT ПР3-шаг2: ставки считаются по маршрутам, текущим на начало раунда.
    n_r, n_t = len(robots), len(tasks)
    routes = [[] for _ in range(n_r)]
    free = list(range(n_t))
    bids = 0
    for _ in range(n_t):
        best = None                       # (ставка, робот, задача, позиция)
        for i in range(n_r):
            for j in free:
                pos, inc = best_insertion(robots[i], routes[i], tasks, j)
                bids += 1
                key = (inc, i, j)
                if best is None or key < best[:3]:
                    best = (inc, i, j, pos)
        inc, i, j, pos = best
        routes[i].insert(pos, j)
        free.remove(j)
    return routes, n_t, bids
    # <<< STUDENT


def total_length(robots, routes, tasks):
    return float(sum(route_length(robots[i], r, tasks) for i, r in enumerate(routes)))


def makespan(robots, routes, tasks):
    return float(max(route_length(robots[i], r, tasks) for i, r in enumerate(routes)))


# ---------------------------------------------------------------------------
# Шаги 3–4. CBBA
# ---------------------------------------------------------------------------

def path_score(start, path, tasks, rewards, speed=1.0, lam=0.95):
    """Оценка маршрута: Σ R_j · λ^{t_j}, t_j — время прибытия к задаче j."""
    t, pos, s = 0.0, np.asarray(start, dtype=float), 0.0
    for j in path:
        q = np.asarray(tasks[j], dtype=float)
        t += np.linalg.norm(q - pos) / speed
        s += rewards[j] * lam ** t
        pos = q
    return float(s)


class CBBAAgent:
    """Состояние агента CBBA: пакет b (в порядке добавления), маршрут p,
    вектор выигрышных ставок y и вектор победителей z (−1 — нет победителя)."""

    def __init__(self, idx, start, n_tasks, capacity):
        self.idx = idx
        self.start = np.asarray(start, dtype=float)
        self.capacity = capacity
        self.bundle, self.path = [], []
        self.y = np.zeros(n_tasks)
        self.z = -np.ones(n_tasks, dtype=int)


def cbba_build_bundle(agent, tasks, rewards, speed=1.0, lam=0.95):
    """Фаза 1 CBBA (пособие, §10.4.2): пока пакет не заполнен, для каждой задачи j
    вне маршрута вычислить предельную выгоду
        c_j = max по позициям вставки [ path_score(p ⊕ j) − path_score(p) ],
    ставку допускать, только если c_j > y_j (агент перебивает известного победителя;
    для своих же задач j уже в маршруте ставку не пересчитывать).
    Выбрать задачу с наибольшей c_j (при равенстве — меньший номер), вставить
    в маршрут на лучшую позицию, добавить в конец пакета, y_j = c_j, z_j = свой номер.
    Остановиться, если допустимых ставок нет. Меняет agent на месте."""
    # >>> STUDENT ПР3-шаг3: сравнение c_j > y_j — строгое, с допуском 1e-12.
    while len(agent.bundle) < agent.capacity:
        base = path_score(agent.start, agent.path, tasks, rewards, speed, lam)
        best_j, best_c, best_pos = None, -np.inf, None
        for j in range(len(tasks)):
            if j in agent.path:
                continue
            # лучшая вставка j в path
            c_j, pos_j = -np.inf, None
            for pos in range(len(agent.path) + 1):
                cand = agent.path[:pos] + [j] + agent.path[pos:]
                c = path_score(agent.start, cand, tasks, rewards, speed, lam) - base
                if c > c_j:
                    c_j, pos_j = c, pos
            if c_j > agent.y[j] + 1e-12 and c_j > best_c:   # допустима и лучшая
                best_j, best_c, best_pos = j, c_j, pos_j
        if best_j is None:
            break
        agent.path.insert(best_pos, best_j)
        agent.bundle.append(best_j)
        agent.y[best_j] = best_c
        agent.z[best_j] = agent.idx
    # <<< STUDENT


def cbba_consensus(agents, A):
    """Фаза 2 CBBA, синхронная версия с максимумом по соседям.

    Для каждого агента i и задачи j: среди i и его соседей по A (состояния —
    на НАЧАЛО фазы) выбрать наибольшую ставку y_kj; при равенстве ставок
    побеждает меньший номер победителя z_kj (−1 не побеждает). Записать
    y_ij, z_ij. Затем освобождение: найти в пакете i первую задачу, у которой
    z_ij ≠ i; она и все задачи после неё в пакете удаляются из пакета и маршрута;
    для задач ПОСЛЕ первой потерянной, которые агент ещё считал своими (z_ij = i),
    сбросить y_ij = 0, z_ij = −1 (их ставки были рассчитаны от уже неверного маршрута).
    Возвращает True, если хоть что-то изменилось."""
    # >>> STUDENT ПР3-шаг4: сначала снимите копии y и z всех агентов, потом обновляйте.
    n = len(agents)
    A = np.asarray(A)
    ys = [ag.y.copy() for ag in agents]
    zs = [ag.z.copy() for ag in agents]
    changed = False

    for i, ag in enumerate(agents):
        old = (ag.y.copy(), ag.z.copy(), list(ag.bundle))
        group = [i] + [k for k in range(n) if A[i, k] > 0 and k != i]

        for j in range(len(ag.y)):
            best_y, best_z = ag.y[j], ag.z[j]
            for k in group:
                # сравните (ys[k][j], zs[k][j]) с текущим лучшим:
                # больше y; при равенстве y — меньше z, но z == -1 хуже любого
                if ys[k][j] > best_y:
                    best_y = ys[k][j]
                    best_z = zs[k][j]
                elif ys[k][j] == best_y and zs[k][j] != -1 and (best_z == -1 or zs[k][j] < best_z):
                    best_y = ys[k][j]
                    best_z = zs[k][j]

            ag.y[j], ag.z[j] = best_y, best_z

        for pos, j in enumerate(ag.bundle):
            if ag.z[j] != ag.idx:
                released = ag.bundle[pos:]
                ag.bundle = ag.bundle[:pos]
                ag.path = [t for t in ag.path if t not in released]
                for t in released:
                    if ag.z[t] == ag.idx:       # считал своей — сбросить
                        ag.y[t], ag.z[t] = 0.0, -1
                break

        if not (np.array_equal(old[0], ag.y) and np.array_equal(old[1], ag.z) and old[2] == ag.bundle):
            changed = True
    return changed
    # <<< STUDENT


def run_cbba(starts, tasks, rewards, A, capacity=3, max_rounds=200, speed=1.0, lam=0.95):
    """Итерации «пакет — консенсус» до стабилизации.
    Возвращает (агенты, число итераций, число сообщений = итерации × число рёбер × 2)."""
    agents = [CBBAAgent(i, s, len(tasks), capacity) for i, s in enumerate(starts)]
    edges = int(np.count_nonzero(np.triu(np.asarray(A), 1)))
    for it in range(1, max_rounds + 1):
        for ag in agents:
            cbba_build_bundle(ag, tasks, rewards, speed, lam)
        if not cbba_consensus(agents, A):
            return agents, it, it * edges * 2
    return agents, max_rounds, max_rounds * edges * 2


def is_conflict_free(agents):
    """Каждая задача не более чем у одного агента, и все агенты согласны о победителях."""
    owner = {}
    for ag in agents:
        for j in ag.path:
            if j in owner:
                return False
            owner[j] = ag.idx
    for ag in agents:
        for j, w in owner.items():
            if ag.z[j] != w:
                return False
    return True


def total_score(agents, tasks, rewards, speed=1.0, lam=0.95):
    return float(sum(path_score(a.start, a.path, tasks, rewards, speed, lam) for a in agents))
