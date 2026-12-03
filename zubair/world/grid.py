"""عالمُ المرحلة ١: شبكةٌ ٢٠×٢٠ بجدرانٍ على حدودها — بيئةُ اختبارٍ لجسد زبير، لا جزءٌ من دماغه (لا يستورد `brain/`).

فيه طعامٌ يتجدّد، وأشياءُ جديدة تظهر مع الوقت، وليلٌ ونهار (الرؤيةُ تضيق ليلاً)، وشاشةُ تشويشٍ لا يمكن تعلّمُها (قيمٌ مستقلّةٌ تُسحَب
كلَّ دورة)، وكائنٌ آخر يتجوّل ببطء ويقترب حين يسمع إشارة زبير. والمسافاتُ كلُّها بُعدُ تشيبيشيف (خطواتُ الملك). وكلُّ عشوائية العالم من
مولّدٍ واحدٍ ببذرته، فالتشغيلُ نفسُه يُعاد بالبذرة نفسها.

ترتيبُ الدورة (`step`): (١) يُطبَّق فعلُه — حركةٌ أو أكلٌ أو إشارة؛ (٢) يتقدّم العالم — يمشي الكائن، ويعود ما حان من الطعام، ويظهر شيءٌ إن حان،
وتُسحَب الشاشة، ويخمد عدُّ الزيارات؛ (٣) تُعَدّ زيارةُ خانته. وما وقع للجسد يخرج `Sensed` فيتغيّر به (`body.Body.live`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .body import EAT, MOVES, SIGNAL, Sensed
from .settings import Settings

#: قنواتُ الرؤية في كلّ خانة
CHANNELS: tuple[str, ...] = ("طعام", "جديد", "كائن", "جدار", "شاشة")
#: اتجاهاتُ السمع التقريبية لمكان الكائن
HEARD: tuple[str, ...] = ("شمال", "جنوب", "شرق", "غرب")

type Cell = tuple[int, int]


def chebyshev(a: Cell, b: Cell) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


@dataclass(frozen=True, slots=True)
class Observation:
    """ما يحسّه: رؤيةُ مربّعٍ حوله بمدى النهار (وما خارج مداه الآن «مجهول»)، وسمعٌ لما قرب، وموضعُه."""

    #: (٢r+1)×(٢r+1)×قنوات، r مدى النهار؛ و`known` = ١ لما يُرى الآن
    vision: np.ndarray
    known: np.ndarray
    #: اتجاهُ الكائن إن كان ضمن السمع (أحاديُّ الوضع على `HEARD`، أو أصفار)، وظهورُ طعامٍ قريب في هذه الدورة
    heard: np.ndarray
    food_heard: bool
    pos: Cell


class World:
    __slots__ = (
        "_decay",
        "agent",
        "attract",
        "creature",
        "food",
        "food_event",
        "objects",
        "regrow",
        "rng",
        "screen",
        "screen_cells",
        "settings",
        "t",
        "visits",
    )

    def __init__(self, settings: Settings, seed: int) -> None:
        self.settings = settings
        w = settings.world
        self.rng = np.random.default_rng(seed)
        ox, oy = w.screen_origin
        self.screen_cells: frozenset[Cell] = frozenset(
            (ox + i, oy + j) for i in range(w.screen_size) for j in range(w.screen_size)
        )
        self.t = 0
        self.visits = np.zeros((w.size, w.size), dtype=np.float64)
        self._decay = 0.5 ** (1.0 / settings.body.visit_half_life)
        self.food: set[Cell] = set()
        self.regrow: list[int] = []
        self.objects: set[Cell] = set()
        self.attract = 0
        self.food_event = False
        self.screen = self.rng.random(w.screen_size * w.screen_size)
        self.agent: Cell = self._free_cell()
        self.creature: Cell = self._free_cell(avoid=(self.agent,))
        for _ in range(w.food_count):
            self.food.add(self._free_cell(avoid=(self.agent,)))
        self.visits[self.agent] = 1.0

    # ————— الزمن —————

    @property
    def night(self) -> bool:
        period = self.settings.world.day_night_period
        return (self.t % period) >= period // 2

    @property
    def vision_radius(self) -> int:
        w = self.settings.world
        return w.vision_night if self.night else w.vision_day

    # ————— الدورة —————

    def step(self, action: str) -> Sensed:
        w, c = self.settings.world, self.settings.creature
        night = self.night
        ate = False
        if action in MOVES:
            dx, dy = MOVES[action]
            self.agent = (min(w.size - 1, max(0, self.agent[0] + dx)), min(w.size - 1, max(0, self.agent[1] + dy)))
        elif action == EAT and self.agent in self.food:
            self.food.discard(self.agent)
            self.regrow.append(self.t + w.food_regrow)
            ate = True
        elif action == SIGNAL and chebyshev(self.agent, self.creature) <= w.signal_range:
            self.attract = c.approach_cycles

        self._move_creature()
        self.t += 1
        self.food_event = False
        due = [when for when in self.regrow if when <= self.t]
        self.regrow = [when for when in self.regrow if when > self.t]
        for _ in due:
            cell = self._free_cell(avoid=(self.agent,))
            self.food.add(cell)
            if chebyshev(cell, self.agent) <= w.hearing:
                self.food_event = True
        if self.t % w.object_every == 0:
            cell = self._free_cell(avoid=(self.agent,))
            self.objects.add(cell)
            self.visits[cell] = 0.0
        self.screen = self.rng.random(w.screen_size * w.screen_size)
        self.visits *= self._decay

        visits_before = float(self.visits[self.agent])
        self.visits[self.agent] += 1.0
        self.objects.discard(self.agent)
        return Sensed(action, ate, night, visits_before, chebyshev(self.agent, self.creature))

    def _move_creature(self) -> None:
        w, c = self.settings.world, self.settings.creature
        x, y = self.creature
        if self.attract > 0:
            self.attract -= 1
            if chebyshev(self.creature, self.agent) <= 1 or self.rng.random() >= c.approach:
                return
            dx, dy = self.agent[0] - x, self.agent[1] - y
            if abs(dx) >= abs(dy):
                x += 1 if dx > 0 else -1
            else:
                y += 1 if dy > 0 else -1
        elif self.rng.random() < c.wander:
            dx, dy = list(MOVES.values())[int(self.rng.integers(len(MOVES)))]
            x, y = x + dx, y + dy
        self.creature = (min(w.size - 1, max(0, x)), min(w.size - 1, max(0, y)))

    def _free_cell(self, avoid: tuple[Cell, ...] = ()) -> Cell:
        size = self.settings.world.size
        while True:
            cell = (int(self.rng.integers(size)), int(self.rng.integers(size)))
            if cell not in self.food and cell not in self.screen_cells and cell not in avoid:
                return cell

    # ————— الحسّ —————

    def observe(self) -> Observation:
        w = self.settings.world
        r_max, r = w.vision_day, self.vision_radius
        side = 2 * r_max + 1
        vision = np.zeros((side, side, len(CHANNELS)), dtype=np.float32)
        known = np.zeros((side, side), dtype=np.float32)
        ax, ay = self.agent
        screen = {cell: float(v) for cell, v in zip(sorted(self.screen_cells), self.screen, strict=True)}
        for i in range(-r, r + 1):
            for j in range(-r, r + 1):
                cell = (ax + i, ay + j)
                u, v = i + r_max, j + r_max
                known[u, v] = 1.0
                if not (0 <= cell[0] < w.size and 0 <= cell[1] < w.size):
                    vision[u, v, 3] = 1.0
                    continue
                if cell in self.food:
                    vision[u, v, 0] = 1.0
                if cell in self.objects:
                    vision[u, v, 1] = 1.0
                if cell == self.creature:
                    vision[u, v, 2] = 1.0
                if cell in screen:
                    vision[u, v, 4] = screen[cell]
        heard = np.zeros(len(HEARD), dtype=np.float32)
        if chebyshev(self.creature, self.agent) <= w.hearing and self.creature != self.agent:
            dx, dy = self.creature[0] - ax, self.creature[1] - ay
            if abs(dx) >= abs(dy):
                heard[HEARD.index("شرق" if dx > 0 else "غرب")] = 1.0
            else:
                heard[HEARD.index("جنوب" if dy > 0 else "شمال")] = 1.0
        return Observation(vision, known, heard, self.food_event, self.agent)
