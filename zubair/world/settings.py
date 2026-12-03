"""إعداداتُ العالم والجسد: تُقرأ من `settings.toml` بجانب هذا الملف (`tomllib` من المكتبة القياسية، فتعمل في Chaquopy).

ملفٌّ لا ثوابتُ في الشيفرة، بطلب البرومبت («والأوزان في ملف إعدادات»)، وتُنسَخ كلُّها إلى صفّ التشغيل في السجلّ فيُعرَف بأيّ إعداداتٍ جرى.
"""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SETTINGS_PATH = Path(__file__).with_name("settings.toml")
NEEDS: tuple[str, ...] = ("energy", "rest", "novelty", "contact")


@dataclass(frozen=True, slots=True)
class NeedSpec:
    setpoint: float
    span: float
    low: float
    high: float
    weight: float


@dataclass(frozen=True, slots=True)
class WorldSpec:
    size: int
    food_count: int
    food_regrow: int
    object_every: int
    day_night_period: int
    vision_day: int
    vision_night: int
    hearing: int
    signal_range: int
    screen_origin: tuple[int, int]
    screen_size: int


@dataclass(frozen=True, slots=True)
class CreatureSpec:
    wander: float
    approach: float
    approach_cycles: int


@dataclass(frozen=True, slots=True)
class BodySpec:
    energy_decay: float
    energy_move: float
    food_value: float
    rest_move: float
    rest_other: float
    rest_gain_day: float
    rest_gain_night: float
    novelty_rise: float
    novelty_relief: float
    visit_half_life: float
    contact_rise: float
    contact_relief: float
    contact_near: int
    contact_far: int
    severe: float
    comfort: float


@dataclass(frozen=True, slots=True)
class Settings:
    version: int
    world: WorldSpec
    creature: CreatureSpec
    needs: dict[str, NeedSpec]
    body: BodySpec

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_settings(path: Path | None = None) -> Settings:
    raw = tomllib.loads((path or SETTINGS_PATH).read_text(encoding="utf-8"))
    world = dict(raw["world"])
    world["screen_origin"] = tuple(world["screen_origin"])
    needs = {name: NeedSpec(**raw["needs"][name]) for name in NEEDS}
    return Settings(
        version=int(raw["version"]),
        world=WorldSpec(**world),
        creature=CreatureSpec(**raw["creature"]),
        needs=needs,
        body=BodySpec(**raw["body"]),
    )
