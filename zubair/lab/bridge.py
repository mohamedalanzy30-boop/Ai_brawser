"""الجسرُ بين العالم والعامل: مشاهدةُ العالم ← `RawSense`، وإعداداتُ الحاجات ← `DriveSpec`. لا منطقَ فيه غير التحويل."""

from __future__ import annotations

import numpy as np

from zubair.brain.agent import senses
from zubair.brain.agent.senses import RawSense
from zubair.brain.agent.spec import DriveSpec
from zubair.world.grid import CHANNELS, Observation
from zubair.world.settings import NEEDS, Settings

# ترتيبُ القنوات الذي يفترضه العاملُ هو ترتيبُ العالم نفسُه
assert CHANNELS == ("طعام", "جديد", "كائن", "جدار", "شاشة")
assert (senses.CH_FOOD, senses.CH_NEW, senses.CH_CREATURE, senses.CH_WALL, senses.CH_SCREEN) == (0, 1, 2, 3, 4)


def raw_of(obs: Observation, size: int) -> RawSense:
    return RawSense(obs.vision, obs.known, obs.heard, obs.food_heard, obs.pos, size)


def drive_spec(settings: Settings) -> DriveSpec:
    specs = [settings.needs[name] for name in NEEDS]
    return DriveSpec(
        setpoint=np.array([s.setpoint for s in specs], dtype=np.float64),
        span=np.array([s.span for s in specs], dtype=np.float64),
        weight=np.array([s.weight for s in specs], dtype=np.float64),
        low=np.array([s.low for s in specs], dtype=np.float64),
        high=np.array([s.high for s in specs], dtype=np.float64),
        curious=NEEDS.index("novelty"),
    )
