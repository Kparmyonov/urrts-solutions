"""Ядро CBBA для потока заказов на складе (без ROS).

Отличия от ПР3:
  * набор заказов меняется: заказы появляются, берутся в работу и доставляются;
  * задачи адресуются идентификаторами (строки), а не индексами;
  * агент знает соседей только по радио и только с задержкой;
  * заказ, взятый роботом в работу («закреплённый»), из аукциона выходит;
  * победитель, которого давно не слышно, считается потерянным (этап 4).

Оценка маршрута: Σ R·λ^{t_завершения}, где t — время от «сейчас», включая
доезд до станции приёмки, погрузку, доезд до станции отгрузки и разгрузку.
"""
import math

EPS = 1e-9


class Order:
    def __init__(self, oid, pickup, drop, reward):
        self.id, self.pickup, self.drop, self.reward = oid, pickup, drop, float(reward)


class CbbaAgent:
    """Состояние агента: пакет, маршрут, ставки y, победители z, закреплённые заказы.

    start_station  — станция, в которой робот освободится (текущая или конец текущего заказа);
    start_delay    — через сколько секунд он там освободится.
    """

    def __init__(self, name, warehouse, capacity=3, discount=0.98, speed=0.3, handle_time=3.0):
        self.name = name
        self.wh = warehouse
        self.capacity = capacity
        self.discount = discount
        self.speed = speed
        self.handle_time = handle_time
        self.orders = {}           # id -> Order (известные открытые заказы)
        self.bundle, self.path = [], []
        self.y, self.z = {}, {}    # id -> ставка, id -> победитель ("" — нет)
        self.committed = set()     # заказы, взятые в работу кем-либо
        self.done = set()
        self.start_station = None
        self.start_delay = 0.0
        self.last_heard = {}       # робот -> время последнего сообщения

    # --- заказы ---------------------------------------------------------
    def add_order(self, order):
        if order.id in self.done or order.id in self.committed:
            return
        if order.id not in self.orders:
            self.orders[order.id] = order
            self.y.setdefault(order.id, 0.0)
            self.z.setdefault(order.id, "")

    def remove_order(self, oid, done=False):
        """Заказ закреплён или доставлен: убрать из аукциона, пакета и маршрута."""
        if done:
            self.done.add(oid)
        self.committed.add(oid)
        self.orders.pop(oid, None)
        if oid in self.bundle:
            k = self.bundle.index(oid)
            self._release_from(k, keep_first=False)
        self.path = [o for o in self.path if o in self.bundle]

    # --- оценка маршрута ------------------------------------------------
    def order_time(self, at_station, order):
        """Время выполнения заказа, начиная со станции at_station, с."""
        t = self.wh.station_distance(at_station, order.pickup) / self.speed
        t += self.handle_time
        t += self.wh.station_distance(order.pickup, order.drop) / self.speed
        t += self.handle_time
        return t

    def path_score(self, path):
        """Σ R·λ^t по маршруту из идентификаторов заказов."""
        t, at, s = self.start_delay, self.start_station, 0.0
        for oid in path:
            o = self.orders[oid]
            t += self.order_time(at, o)
            if math.isinf(t):
                return -math.inf
            s += o.reward * self.discount ** t
            at = o.drop
        return s

    # --- фаза 1: пакет ----------------------------------------------------
    def build_bundle(self):
        """Дополнить пакет, пока есть допустимые ставки и место.

        Для каждого открытого заказа вне маршрута: предельная выгода — наибольший
        прирост path_score по позициям вставки; ставка допустима, если выгода
        больше известной ставки y[o] на EPS. Взять заказ с наибольшей выгодой
        (при равенстве — меньший id), вставить в маршрут, добавить в конец пакета,
        y[o] = выгода, z[o] = self.name. Возвращает список добавленных заказов."""
        # >>> STUDENT ДЗ-э2-шаг1: как cbba_build_bundle в ПР3, но заказы — по id из self.orders,
        # >>> а закреплённые (self.committed) и доставленные (self.done) не рассматриваются.
        added = []
        while len(self.bundle) < self.capacity:
            base = self.path_score(self.path)
            best = None                                   # (выгода, id, позиция)
            for oid in sorted(self.orders):
                if oid in self.path or oid in self.committed or oid in self.done:
                    continue
                gain, pos = -math.inf, None
                for p in range(len(self.path) + 1):
                    cand = self.path[:p] + [oid] + self.path[p:]
                    c = self.path_score(cand) - base
                    if c > gain:
                        gain, pos = c, p
                if gain > self.y[oid] + EPS and (best is None or gain > best[0]):
                    best = (gain, oid, pos)
            if best is None:
                break
            gain, oid, pos = best
            self.path.insert(pos, oid)
            self.bundle.append(oid)
            self.y[oid] = gain
            self.z[oid] = self.name
            added.append(oid)
        return added
        # <<< STUDENT

    # --- фаза 2: консенсус ------------------------------------------------
    def _release_from(self, k, keep_first=False):
        """Освободить заказы пакета начиная с позиции k (не включая k при keep_first)."""
        start = k + 1 if keep_first else k
        for oid in self.bundle[start:]:
            if self.z.get(oid) == self.name:
                self.y[oid], self.z[oid] = 0.0, ""
        removed = set(self.bundle[k:])
        self.bundle = self.bundle[:k]
        self.path = [o for o in self.path if o not in removed]

    def consensus(self, neighbour_states, now, stale_after=3.0):
        """Слияние с состояниями соседей.

        neighbour_states — словарь {робот: dict(stamp, y: {id: ставка}, z: {id: победитель},
        committed: [ids])}. Состояния старше stale_after секунд игнорируются.
        1) Закреплённые соседями заказы — remove_order.
        2) Для каждого заказа из self.orders: наибольшая ставка среди себя и свежих
           соседей; при равенстве — лексикографически меньшее имя победителя;
           пустой победитель не выигрывает.
        3) Освобождение: первый заказ пакета, у которого z ≠ self.name, и все
           после него (у последующих своих — сброс y = 0, z = "").
        Возвращает True, если что-либо изменилось."""
        # >>> STUDENT ДЗ-э2-шаг2: как cbba_consensus в ПР3, но по словарям и только со свежими соседями.
        # >>> Не забудьте обновить self.last_heard[робот] = stamp для свежих состояний.
        # A relay's own stamp is not evidence that the bid owner is alive.
        # Only a newer direct message can reinstate an expired winner.
        if not hasattr(self, "_silent"):
            self._silent = set()
        fresh = {}
        for name, st in neighbour_states.items():
            if (now - st["stamp"] <= stale_after
                    and st["stamp"] >= self.last_heard.get(name, -math.inf)):
                fresh[name] = st
                if st["stamp"] > self.last_heard.get(name, -math.inf):
                    self._silent.discard(name)
                self.last_heard[name] = st["stamp"]

        old = (dict(self.y), dict(self.z), list(self.bundle), set(self.committed))

        for st in fresh.values():
            for oid in st.get("committed", []):
                if oid not in self.committed:
                    self.remove_order(oid)

        my_y, my_z = dict(self.y), dict(self.z)
        for oid in list(self.orders):
            best_y, best_z = my_y[oid], my_z[oid]
            for st in fresh.values():
                yk = st["y"].get(oid, 0.0)
                zk = st["z"].get(oid, "")
                if not zk or zk in self._silent:
                    continue
                if yk > best_y:
                    best_y, best_z = yk, zk
                elif yk == best_y and zk != "" and (best_z == "" or zk < best_z):
                    best_y, best_z = yk, zk
            self.y[oid], self.z[oid] = best_y, best_z

        for k, oid in enumerate(self.bundle):
            if self.z[oid] != self.name:
                self._release_from(k)
                break

        return (old != (dict(self.y), dict(self.z), list(self.bundle), set(self.committed)))
        # <<< STUDENT

    # --- этап 4: потерянные победители --------------------------------------
    def forget_silent_winners(self, now, lost_after):
        """Победитель, которого не слышно дольше lost_after секунд, считается отказавшим:
        его ставки сбрасываются (y = 0, z = ""), заказы возвращаются в аукцион.
        Робот, от которого не было ни одного сообщения, не считается потерянным до
        истечения lost_after от первого вызова. Возвращает список освобождённых заказов."""
        # >>> STUDENT ДЗ-э4-шаг1: храните момент первого вызова; себя не забывайте никогда.
        if not hasattr(self, "_first_forget_time"):
            self._first_forget_time = now

        released = []

        for oid in self.orders:
            winner = self.z[oid]

            if not winner or winner == self.name:
                continue

            if oid in self.committed or oid in self.done:
                continue

            last = self.last_heard.get(winner, self._first_forget_time)

            # ROS time is integral nanoseconds. Subtracting binary floats
            # can postpone a release by one entire auction period.
            if round(now * 1e9) - round(last * 1e9) >= round(lost_after * 1e9):
                self.y[oid] = 0.0
                self.z[oid] = ""
                if not hasattr(self, "_silent"):
                    self._silent = set()
                self._silent.add(winner)
                released.append(oid)

        return released
        # <<< STUDENT

    # --- обмен ------------------------------------------------------------
    def export_state(self, now):
        return {"stamp": now,
                "y": {o: self.y[o] for o in self.orders},
                "z": {o: self.z[o] for o in self.orders},
                "committed": sorted(self.committed)}

    def head(self):
        """Первый заказ маршрута — кандидат на взятие в работу."""
        return self.path[0] if self.path else None
