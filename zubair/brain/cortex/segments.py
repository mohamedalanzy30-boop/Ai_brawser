"""قطعُ الدندريات ومشابكُها: تنبت حين يخطئ التوقّع، وتُقلَّم حين لا تنفع.

كلُّ قطعةٍ (segment) لخليةٍ واحدة، ولها حتى `width` مشبكاً، لكلٍّ مصدرٌ (خليةٌ قبلها) ودوام (permanence) بين ٠ و١. والمشبكُ «موصول»
حين يبلغ دوامُه العتبة. فالقطعةُ كاشفُ نمطٍ: تشتعل حين يشتعل معاً قدرٌ كافٍ من مصادرها الموصولة.

والتعلّمُ **محلّيٌّ هيبيّ بلا انتشارٍ خلفي**:
 • **التقوية** (`adapt`): قطعةٌ صدقت — يقوى مشبكُ ما اشتعل قبلها، ويضعف مشبكُ ما سكت.
 • **النموّ** (`create`/`grow`): خطأٌ في التوقّع ينبت قطعةً أو مشابكَ إلى عيّنةٍ ممّا كان نشطاً.
 • **العقاب** (`punish`): قطعةٌ توقّعت ما لم يأتِ — يضعف ما أطلقها.
 • **التقليم** (`prune`): مشبكٌ بلغ دوامُه الصفر يُحذف، وقطعةٌ بلا مشبكٍ تُحذف؛ وخليةٌ بلغت سقفَ قطعها تُسقط أقدمَها استعمالاً.

والتخزينُ صفوفٌ في مصفوفات numpy تكبر بالمضاعفة، وصفُّ القطعة المحذوفة يُعاد استعمالُه — فالذاكرةُ بقدر ما نبت لا بقدر ما يمكن.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EMPTY = -1


@dataclass(slots=True)
class Growth:
    """عدّادٌ لما نبت وما قُلِّم — للأثر والقياس."""

    segments_created: int = 0
    synapses_grown: int = 0
    synapses_pruned: int = 0
    segments_pruned: int = 0
    segments_evicted: int = 0


class Segments:
    """قطعٌ لخلايا فضاءٍ واحد، ومصادرُ مشابكها من فضاءٍ آخر (أو الفضاء نفسه)."""

    def __init__(self, width: int, max_per_cell: int, capacity: int = 64) -> None:
        self.width = width
        self.max_per_cell = max_per_cell
        self.cell = np.full(capacity, EMPTY, dtype=np.int32)
        self.pre = np.full((capacity, width), EMPTY, dtype=np.int32)
        self.perm = np.zeros((capacity, width), dtype=np.float32)
        self.last_used = np.zeros(capacity, dtype=np.int64)
        self._free: list[int] = list(range(capacity - 1, -1, -1))
        self._per_cell: dict[int, list[int]] = {}
        self.growth = Growth()

    # ————— القراءة —————

    @property
    def rows(self) -> int:
        return len(self.cell)

    def count(self) -> int:
        return int((self.cell != EMPTY).sum())

    def synapse_count(self) -> int:
        return int((self.pre != EMPTY).sum())

    def of_cell(self, cell: int) -> list[int]:
        return self._per_cell.get(cell, [])

    def segments_of(self, cells: np.ndarray) -> np.ndarray:
        """كم قطعةً لكلٍّ من هذه الخلايا."""
        return np.array([len(self._per_cell.get(int(c), ())) for c in cells], dtype=np.int32)

    def overlaps(self, active: np.ndarray, connected: float) -> tuple[np.ndarray, np.ndarray]:
        """لكلّ صفّ: كم من مشابكه **الموصولة** مصدرُها نشط، وكم من مشابكه كلِّها. والصفُّ الفارغ صفرٌ فيهما."""
        if not len(self.cell):
            return np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.int32)
        valid = self.pre != EMPTY
        fired = active[np.where(valid, self.pre, 0)] & valid
        potential = fired.sum(axis=1, dtype=np.int32)
        live = (fired & (self.perm >= connected)).sum(axis=1, dtype=np.int32)
        return live, potential

    # ————— التعلّم —————

    def adapt(self, row: int, active: np.ndarray, increment: float, decrement: float, t: int) -> None:
        """هيب: ما اشتعل مصدرُه يقوى، وما سكت يضعف — على مشابك هذه القطعة وحدها."""
        pre = self.pre[row]
        valid = pre != EMPTY
        fired = active[np.where(valid, pre, 0)] & valid
        delta = np.where(fired, increment, -decrement).astype(np.float32)
        self.perm[row] = np.where(valid, np.clip(self.perm[row] + delta, 0.0, 1.0), 0.0)
        self.last_used[row] = t

    def punish(self, row: int, active: np.ndarray, decrement: float) -> None:
        """قطعةٌ أطلقت توقّعاً لم يصدق: يضعف كلُّ مشبكٍ مصدرُه كان نشطاً (هو ما أطلقها)."""
        pre = self.pre[row]
        valid = pre != EMPTY
        fired = active[np.where(valid, pre, 0)] & valid
        self.perm[row] = np.where(fired, np.maximum(self.perm[row] - decrement, 0.0), self.perm[row])

    def create(
        self, cell: int, sources: np.ndarray, permanence: float, t: int, rng: np.random.Generator, limit: int
    ) -> int:
        """قطعةٌ جديدة لخلية، بمشابك إلى عيّنةٍ من المصادر. وخليةٌ بلغت سقفَها تُسقط أقدمَ قطعها استعمالاً."""
        owned = self._per_cell.setdefault(cell, [])
        if len(owned) >= self.max_per_cell:
            oldest = min(owned, key=lambda r: int(self.last_used[r]))
            self._release(oldest)
            self.growth.segments_evicted += 1
        row = self._allocate()
        self.cell[row] = cell
        self.pre[row] = EMPTY
        self.perm[row] = 0.0
        self.last_used[row] = t
        self._per_cell.setdefault(cell, []).append(row)
        self.growth.segments_created += 1
        self.grow(row, sources, limit, permanence, rng)
        return row

    def grow(self, row: int, sources: np.ndarray, n: int, permanence: float, rng: np.random.Generator) -> int:
        """ينبت حتى `n` مشبكاً إلى مصادر ليست على القطعة بعد. وقطعةٌ ممتلئة تُسقط أضعفَ مشابكها لتتّسع."""
        if n <= 0 or not len(sources):
            return 0
        present = self.pre[row][self.pre[row] != EMPTY]
        fresh = np.setdiff1d(sources, present, assume_unique=False)
        if not len(fresh):
            return 0
        if len(fresh) > n:
            fresh = rng.choice(fresh, size=n, replace=False)
        free = np.flatnonzero(self.pre[row] == EMPTY)
        short = len(fresh) - len(free)
        if short > 0:
            used = np.flatnonzero(self.pre[row] != EMPTY)
            weakest = used[np.argsort(self.perm[row][used], kind="stable")[:short]]
            self.pre[row][weakest] = EMPTY
            self.perm[row][weakest] = 0.0
            self.growth.synapses_pruned += len(weakest)
            free = np.flatnonzero(self.pre[row] == EMPTY)
        slots = free[: len(fresh)]
        self.pre[row][slots] = np.sort(fresh)
        self.perm[row][slots] = permanence
        self.growth.synapses_grown += len(slots)
        return len(slots)

    def prune(self) -> tuple[int, int]:
        """التقليم: مشبكٌ بلغ دوامُه الصفر يُحذف، وقطعةٌ لم يبقَ لها مشبكٌ تُحذف."""
        dead = (self.pre != EMPTY) & (self.perm <= 1e-6)
        synapses = int(dead.sum())
        if synapses:
            self.pre[dead] = EMPTY
            self.perm[dead] = 0.0
        empty = np.flatnonzero((self.cell != EMPTY) & ((self.pre != EMPTY).sum(axis=1) == 0))
        for row in empty:
            self._release(int(row))
        self.growth.synapses_pruned += synapses
        self.growth.segments_pruned += len(empty)
        return synapses, len(empty)

    # ————— الصفوف —————

    def _allocate(self) -> int:
        if not self._free:
            old = len(self.cell)
            grow = max(old, 16)
            self.cell = np.concatenate([self.cell, np.full(grow, EMPTY, dtype=np.int32)])
            self.pre = np.concatenate([self.pre, np.full((grow, self.width), EMPTY, dtype=np.int32)])
            self.perm = np.concatenate([self.perm, np.zeros((grow, self.width), dtype=np.float32)])
            self.last_used = np.concatenate([self.last_used, np.zeros(grow, dtype=np.int64)])
            self._free = list(range(old + grow - 1, old - 1, -1))
        return self._free.pop()

    def _release(self, row: int) -> None:
        cell = int(self.cell[row])
        owned = self._per_cell.get(cell)
        if owned is not None and row in owned:
            owned.remove(row)
            if not owned:
                del self._per_cell[cell]
        self.cell[row] = EMPTY
        self.pre[row] = EMPTY
        self.perm[row] = 0.0
        self._free.append(row)

    # ————— الحفظ —————

    def state(self) -> dict[str, np.ndarray]:
        live = np.flatnonzero(self.cell != EMPTY)
        return {
            "cell": self.cell[live].copy(),
            "pre": self.pre[live].copy(),
            "perm": self.perm[live].copy(),
            "last_used": self.last_used[live].copy(),
        }

    def load(self, state: dict[str, np.ndarray]) -> None:
        cell = np.asarray(state["cell"], dtype=np.int32)
        pre = np.asarray(state["pre"], dtype=np.int32)
        if pre.ndim != 2 or pre.shape[1] != self.width or len(pre) != len(cell):
            raise ValueError("قطعٌ ببنيةٍ أخرى")
        n = len(cell)
        capacity = max(64, n)
        self.cell = np.full(capacity, EMPTY, dtype=np.int32)
        self.pre = np.full((capacity, self.width), EMPTY, dtype=np.int32)
        self.perm = np.zeros((capacity, self.width), dtype=np.float32)
        self.last_used = np.zeros(capacity, dtype=np.int64)
        self.cell[:n] = cell
        self.pre[:n] = pre
        self.perm[:n] = np.clip(np.nan_to_num(np.asarray(state["perm"], dtype=np.float32)), 0.0, 1.0)
        self.last_used[:n] = np.asarray(state["last_used"], dtype=np.int64)
        self._free = list(range(capacity - 1, n - 1, -1))
        self._per_cell = {}
        for row, owner in enumerate(cell):
            self._per_cell.setdefault(int(owner), []).append(row)
