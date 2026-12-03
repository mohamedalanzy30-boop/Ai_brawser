"""————— الدوافع: الوطاء ومحور HPA والأوركسين —————

حاجاتٌ تنمو مع الزمن وتُشبَع بالفعل، وإلحاحٌ لا خطّي يُهمِل الصغيرة ويجعل الكبيرة
مُلحّة، ودافعٌ مهيمن يصير جزءاً من سياق التعلّم. انظر `docs/MOTIVATION_SPEC.md` §٢.

بايثون خالص (المكتبة القياسية وحدها): يعمل داخل Chaquopy على أندرويد بلا تبعيّة.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

HUNGER = "جوع"
THIRST = "عطش"
SLEEP = "نوم"
SOCIAL = "اجتماع"
CURIOSITY = "فضول"
STRESS = "توتر"

#: الدافعُ المهيمن لا يُسمّى إلا إن جاوز إلحاحُه هذا
DOMINANCE_THRESHOLD = 0.15

#: نصفُ عمر التوتر بالثواني: يتلاشى أسّياً ولا ينمو وحده
STRESS_TAU = 120.0

#: سرعةُ نموّ الملل بلا جِدّة (في الثانية)، وكم يضاعف الملل نموَّ الفضول
BOREDOM_RATE = 0.01
BOREDOM_BOOST = 2.0

#: اليقظة: أساسُها، وما يرفعها الجوعُ والتوتر، وما يخفضها النعاس
AROUSAL_BASE = 0.4
AROUSAL_FROM_HUNGER = 0.25
AROUSAL_FROM_STRESS = 0.45
AROUSAL_FROM_SLEEP = 0.5

#: حرارةُ الاختيار: أدناها عند أحسن أداء (يقظةٌ متوسّطة)، وأعلاها عند طرفيها
TEMPERATURE_MIN = 0.05
TEMPERATURE_MAX = 1.0


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
        return lo
    return lo if x < lo else hi if x > hi else float(x)


@dataclass(slots=True)
class Drive:
    """حاجةٌ واحدة: `need` في [0, 1]، تنمو بـ`growth` في الثانية، وإلحاحُها `weight × need^gain`."""

    name: str
    need: float = 0.0
    growth: float = 0.0
    weight: float = 1.0
    gain: float = 2.0

    def urgency(self) -> float:
        return self.weight * _clamp(self.need) ** self.gain

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "need": self.need, "growth": self.growth, "weight": self.weight, "gain": self.gain}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Drive:
        return Drive(
            name=str(data["name"]),
            need=_clamp(data.get("need", 0.0)),
            growth=_clamp(data.get("growth", 0.0), 0.0, 1.0),
            weight=_clamp(data.get("weight", 1.0), 0.0, 10.0),
            gain=_clamp(data.get("gain", 2.0), 0.1, 10.0),
        )


def default_drives() -> dict[str, Drive]:
    """الدوافع الستّة الأساسية. والتوترُ `growth=0`: لا ينمو ذاتياً، يرفعه التهديد وحده."""
    return {
        HUNGER: Drive(HUNGER, need=0.2, growth=0.002, weight=1.0, gain=2.0),
        THIRST: Drive(THIRST, need=0.2, growth=0.003, weight=1.1, gain=2.0),
        SLEEP: Drive(SLEEP, need=0.1, growth=0.001, weight=0.9, gain=2.0),
        SOCIAL: Drive(SOCIAL, need=0.2, growth=0.001, weight=0.7, gain=2.0),
        CURIOSITY: Drive(CURIOSITY, need=0.3, growth=0.002, weight=0.8, gain=1.5),
        STRESS: Drive(STRESS, need=0.0, growth=0.0, weight=1.2, gain=1.5),
    }


class Drives:
    """الحاجاتُ كلُّها، ومللٌ يُنمّي الفضول، وتوترٌ يتلاشى، ويقظةٌ تضبط العشوائية."""

    __slots__ = ("boredom", "drives")

    def __init__(self, drives: dict[str, Drive] | None = None) -> None:
        self.drives: dict[str, Drive] = drives if drives is not None else default_drives()
        #: الملل في [0, 1]: يرتفع بمرور الزمن بلا جِدّة، وتُطفئه الجِدّة
        self.boredom = 0.0

    def need(self, name: str) -> float:
        drive = self.drives.get(name)
        return drive.need if drive is not None else 0.0

    def urgency(self, name: str) -> float:
        drive = self.drives.get(name)
        return drive.urgency() if drive is not None else 0.0

    def tick(self, dt: float) -> None:
        """يتقدّم الزمن `dt` ثانية: تنمو الحاجات، ويزيد الملل، ويتلاشى التوتر أسّياً."""
        dt = max(0.0, float(dt)) if math.isfinite(dt) else 0.0
        if dt == 0:
            return
        self.boredom = _clamp(self.boredom + BOREDOM_RATE * dt)
        for drive in self.drives.values():
            if drive.name == STRESS:
                drive.need = _clamp(drive.need * math.exp(-dt * math.log(2) / STRESS_TAU))
                continue
            growth = drive.growth * (1 + BOREDOM_BOOST * self.boredom) if drive.name == CURIOSITY else drive.growth
            drive.need = _clamp(drive.need + growth * dt)

    def satisfy(self, amounts: dict[str, float]) -> float:
        """يُشبع الحاجات بالمقادير المعطاة، ويعيد **مكافأة خفض الدافع**: مجموعُ ما هبط من الإلحاح."""
        before = sum(d.urgency() for d in self.drives.values())
        for name, amount in amounts.items():
            drive = self.drives.get(name)
            if drive is None or name == STRESS:
                continue
            drive.need = _clamp(drive.need - _clamp(amount))
        after = sum(d.urgency() for d in self.drives.values())
        return max(0.0, before - after)

    def novelty(self, amount: float) -> float:
        """الجِدّة تُشبع الفضول وتُطفئ الملل. تعيد مكافأة خفض دافع الفضول."""
        amount = _clamp(amount)
        if amount == 0:
            return 0.0
        self.boredom = _clamp(self.boredom * (1 - amount))
        return self.satisfy({CURIOSITY: amount})

    def threat(self, amount: float) -> None:
        """التهديدُ أو العقاب يرفع التوتر (HPA) نحو الواحد ولا يتجاوزه."""
        stress = self.drives.get(STRESS)
        if stress is not None:
            stress.need = _clamp(stress.need + _clamp(amount) * (1 - stress.need))

    def dominant(self, threshold: float = DOMINANCE_THRESHOLD) -> str | None:
        """الأعلى إلحاحاً إن جاوز العتبة، وإلا لا شيء."""
        best = max(self.drives.values(), key=lambda d: d.urgency(), default=None)
        if best is None or best.urgency() < threshold:
            return None
        return best.name

    def arousal(self) -> float:
        """اليقظة: يرفعها الجوعُ والتوتر ويخفضها النعاس."""
        return _clamp(
            AROUSAL_BASE
            + AROUSAL_FROM_HUNGER * self.need(HUNGER)
            + AROUSAL_FROM_STRESS * self.need(STRESS)
            - AROUSAL_FROM_SLEEP * self.need(SLEEP)
        )

    def performance(self) -> float:
        """Yerkes-Dodson: U مقلوب — أحسنُ أداءٍ عند يقظةٍ متوسّطة (٠٫٥)، وصفرٌ عند طرفيها."""
        return _clamp(1 - ((self.arousal() - 0.5) / 0.5) ** 2)

    def temperature(self) -> float:
        """حرارةُ softmax من الأداء: مركّزٌ عند الأحسن، ومشتّتٌ عند الخمول والذعر."""
        return TEMPERATURE_MIN + (TEMPERATURE_MAX - TEMPERATURE_MIN) * (1 - self.performance())

    def context(self, state: str) -> str:
        """سياقُ التعلّم = الحالة + الدافعُ المهيمن: «حين أجوع أفعل كذا»."""
        return f"{state}|{self.dominant() or '-'}"

    def to_dict(self) -> dict[str, Any]:
        return {"boredom": self.boredom, "drives": [d.to_dict() for d in self.drives.values()]}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Drives:
        drives = {d.name: d for d in (Drive.from_dict(item) for item in data.get("drives", []))}
        out = Drives(drives or default_drives())
        out.boredom = _clamp(data.get("boredom", 0.0))
        return out
