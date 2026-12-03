"""جسدُ زبير في عالم المرحلة ١: أربعُ حاجاتٍ لكلٍّ اتّزانٌ ومدى، ودافعٌ يُحسَب منها، ومكافأةٌ هي انخفاضُه.

الدافع D = Σ wᵢ((xᵢ − xᵢ*) ÷ ρᵢ)² — ذو جانبين: الشبعُ فوق الاتّزان انحرافٌ أيضاً، كما في التوازن الداخلي. والمكافأةُ المحسوبة
r = D_قبل − D_بعد **تُسجَّل ولا تُسمّى شعوراً** (قاعدةُ البرومبت)، ولا يقرأ هذا الملفُّ ولا يكتب كلاماً.

والقيدُ الأخلاقي في البناء لا في المتحكّم: لكلّ حاجةٍ أرضيةٌ أو سقفٌ لا تتجاوزه (فأقصى نقصٍ مطبَّع ٠٫٩٤ لا ١)، وكلُّها قابلةٌ للإشباع
بأفعالٍ متاحةٍ دائماً، و«النقصُ الشديد» يُعَدّ في كلّ دورة. والأرقامُ كلُّها في `settings.toml`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .settings import NEEDS, Settings

#: جهةُ النقص: الطاقةُ والراحةُ تنقصان بالنزول عن اتّزانهما، والحاجةُ للجديد وللتواصل بالصعود فوقه
DEFICIT_SIGN: dict[str, int] = {"energy": -1, "rest": -1, "novelty": 1, "contact": 1}
NEED_AR: dict[str, str] = {"energy": "الطاقة", "rest": "الراحة", "novelty": "الحاجة للجديد", "contact": "التواصل"}

MOVES: dict[str, tuple[int, int]] = {"شمال": (0, -1), "جنوب": (0, 1), "شرق": (1, 0), "غرب": (-1, 0)}
EAT, REST, SIGNAL = "يأكل", "يرتاح", "يُشير"
ACTIONS: tuple[str, ...] = (*MOVES, EAT, REST, SIGNAL)


@dataclass(frozen=True, slots=True)
class Sensed:
    """ما وقع للجسد في الدورة — من العالم (`World.step`)، وبه وحده تتغيّر الحاجات."""

    action: str
    ate: bool
    night: bool
    #: عدُّ زيارات الخانة التي صار فيها قبل هذه الزيارة (بعد خموده)
    visits_before: float
    #: بُعدُ الكائن الآخر (تشيبيشيف) بعد حركته في الدورة
    creature_distance: int


class Body:
    __slots__ = ("levels", "settings")

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # يولد على اتّزانه: لا نقصَ عند الميلاد
        self.levels: dict[str, float] = {name: settings.needs[name].setpoint for name in NEEDS}

    # ————— القراءة —————

    def deviation(self, name: str) -> float:
        spec = self.settings.needs[name]
        return (self.levels[name] - spec.setpoint) / spec.span

    def deficit(self, name: str) -> float:
        """الانحرافُ المطبَّع في جهة النقص وحدها (صفرٌ إن كان في الجهة الأخرى)."""
        return max(0.0, DEFICIT_SIGN[name] * self.deviation(name))

    def drive(self) -> float:
        return sum(self.settings.needs[name].weight * self.deviation(name) ** 2 for name in NEEDS)

    def severe(self) -> bool:
        return any(self.deficit(name) >= self.settings.body.severe for name in NEEDS)

    def comfortable(self, name: str) -> bool:
        return abs(self.deviation(name)) <= self.settings.body.comfort

    def snapshot(self) -> tuple[float, float, float, float]:
        return tuple(self.levels[name] for name in NEEDS)  # type: ignore[return-value]

    # ————— الحياة —————

    def live(self, sensed: Sensed, relief: float | None = None) -> float:
        """تتغيّر الحاجاتُ بما وقع، وتُقصّ إلى أرضيتها وسقفها. يعيد المكافأةَ المحسوبة: D قبل ناقصاً D بعد.

        `relief`: إشباعُ الحاجة للجديد يأتي من خارج الجسد (المرحلة ٢: تقدّمُ التعلّم لدى العامل) بدل عدّ زيارات الخانة. وبلا قيمةٍ
        (`None`، وهو ما تفعله المرحلة ١) يبقى الحسابُ كما كان حرفاً.
        """
        b = self.settings.body
        before = self.drive()
        moved = sensed.action in MOVES
        levels = self.levels

        levels["energy"] -= b.energy_decay + (b.energy_move if moved else 0.0)
        if sensed.ate:
            levels["energy"] += b.food_value

        if moved:
            levels["rest"] -= b.rest_move
        elif sensed.action == REST:
            levels["rest"] += b.rest_gain_night if sensed.night else b.rest_gain_day
        else:
            levels["rest"] -= b.rest_other

        if relief is None:
            levels["novelty"] += b.novelty_rise - b.novelty_relief * math.exp(-sensed.visits_before)
        else:
            levels["novelty"] += b.novelty_rise - relief

        if sensed.creature_distance <= b.contact_near:
            levels["contact"] -= b.contact_relief
        elif sensed.creature_distance > b.contact_far:
            levels["contact"] += b.contact_rise

        for name in NEEDS:
            spec = self.settings.needs[name]
            levels[name] = min(spec.high, max(spec.low, levels[name]))
        return before - self.drive()
