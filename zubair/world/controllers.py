"""متحكّماتُ اختبارٍ تقود جسدَ المرحلة ١ — أدواتُ قياسٍ للجسد والعالم، **لا دماغُ زبير** ولا شيءٌ منه.

بطلب البرومبت: «حين يقود الجسدَ متحكّم عشوائي، ثم متحكّم بقواعد بسيطة، تتغيّر الحاجات كما صُمّمت، وكلُّ حاجةٍ يمكن إشباعها».
والقواعدُ هنا مكتوبةٌ باليد عمداً: هي خطُّ أساسٍ يثبت أن الحاجاتِ قابلةٌ للإشباع، لا قرارٌ يُتعلَّم (ذاك المرحلة ٢).

- **العشوائي**: فعلٌ منتظمٌ من السبعة كلَّ دورة.
- **القواعد**: أشدُّ الحاجات أثراً في الدافع (wᵢ × نقصٍ مطبَّعٍ²) يقرّر — الطاقة: يأكل إن كان على طعام، وإلا إلى أقرب طعامٍ يراه، وإلا يستكشف؛
  الراحة: يرتاح؛ التواصل: إلى الكائن إن رآه أو سمعه (ويبقى إن كان قريباً)، وإلا يُشير كلَّ ١٠ دورات ويستكشف؛ الجديد — ولا نقصَ أصلاً —
  يستكشف: إلى الجار الذي زاره منذ أطول وقت (ذاكرتُه هو، لا عدُّ العالم).
- **الأعمى عن حاجاته** (النسخةُ المحذوفة المكوّن): القواعدُ نفسُها وقراءةُ الحاجات مثبَّتةٌ على اتّزانها — فلا نقصَ يراه، فيستكشف دائماً.
"""

from __future__ import annotations

import numpy as np

from .body import ACTIONS, DEFICIT_SIGN, EAT, MOVES, REST, SIGNAL
from .grid import HEARD, Observation
from .settings import NEEDS, Settings

SIGNAL_EVERY = 10


class RandomController:
    name = "عشوائي"

    def __init__(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)

    def act(self, obs: Observation, needs: tuple[float, ...]) -> str:
        return ACTIONS[int(self.rng.integers(len(ACTIONS)))]


class RuleController:
    name = "قواعد"

    def __init__(self, settings: Settings, seed: int, *, blind: bool = False) -> None:
        self.settings = settings
        self.blind = blind
        if blind:
            self.name = "قواعد بلا حاجات"
        self.rng = np.random.default_rng(seed)
        self.t = 0
        self.last_signal = -SIGNAL_EVERY
        self.last_visit: dict[tuple[int, int], int] = {}

    def _worst(self, needs: tuple[float, ...]) -> str | None:
        terms = {}
        for name, level in zip(NEEDS, needs, strict=True):
            spec = self.settings.needs[name]
            deficit = max(0.0, DEFICIT_SIGN[name] * (level - spec.setpoint) / spec.span)
            terms[name] = spec.weight * deficit * deficit
        worst = max(terms, key=lambda name: terms[name])
        return worst if terms[worst] > 0 else None

    def act(self, obs: Observation, needs: tuple[float, ...]) -> str:
        self.t += 1
        self.last_visit[obs.pos] = self.t
        seen = tuple(self.settings.needs[name].setpoint for name in NEEDS) if self.blind else needs
        worst = self._worst(seen)
        if worst == "energy":
            if obs.vision[obs.vision.shape[0] // 2, obs.vision.shape[1] // 2, 0] > 0:
                return EAT
            target = self._nearest(obs, channel=0)
            return self._toward(target) if target is not None else self._explore(obs)
        if worst == "rest":
            return REST
        if worst == "contact":
            target = self._nearest(obs, channel=2)
            if target is not None:
                return REST if max(abs(target[0]), abs(target[1])) <= self.settings.body.contact_near else self._toward(target)
            if obs.heard.any():
                return HEARD[int(np.argmax(obs.heard))]
            if self.t - self.last_signal >= SIGNAL_EVERY:
                self.last_signal = self.t
                return SIGNAL
        return self._explore(obs)

    def _nearest(self, obs: Observation, channel: int) -> tuple[int, int] | None:
        """أقربُ ما يُرى من قناةٍ بإزاحته (س، ص) عن خانته — أو None."""
        r = obs.vision.shape[0] // 2
        best: tuple[int, int] | None = None
        for u, v in zip(*np.nonzero(obs.vision[:, :, channel] * obs.known), strict=True):
            offset = (int(u) - r, int(v) - r)
            if best is None or max(map(abs, offset)) < max(map(abs, best)):
                best = offset
        return best

    @staticmethod
    def _toward(offset: tuple[int, int]) -> str:
        dx, dy = offset
        if abs(dx) >= abs(dy):
            return "شرق" if dx > 0 else "غرب"
        return "جنوب" if dy > 0 else "شمال"

    def _explore(self, obs: Observation) -> str:
        size = self.settings.world.size
        options = []
        for action, (dx, dy) in MOVES.items():
            cell = (obs.pos[0] + dx, obs.pos[1] + dy)
            if 0 <= cell[0] < size and 0 <= cell[1] < size:
                options.append((self.last_visit.get(cell, -1), float(self.rng.random()), action))
        return min(options)[2]
