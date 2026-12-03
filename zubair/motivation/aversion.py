"""————— النفور والعقاب: اللوزة، وBNST، والحُصين الجانبي، وPAG —————

 * **اللوزة** (Rescorla-Wagner): `fear += α·(us − Σfear)` لكل مؤشّرٍ حاضر، فيُكتسَب الخوف
   بالعقاب وينطفئ بغيابه. والمؤشّرُ الأنفع الزوجُ (حالة، فعل): «هذا الفعلُ هنا يؤلم».
 * **BNST**: قلقٌ مستمرّ — مُكامِلٌ بطيءٌ مسرِّب لمدخل التهديد — يرفع النفورَ من المخاطرة.
 * **الحُصين الجانبي**: ينشط بالعقاب وبغياب المكافأة المتوقّعة، ويطرح العقابَ من `delta`
   **مرّةً واحدة** (`effective_delta`)، ونشاطُه المتراكم يسبّب فقدانَ المتعة (يأساً متعلَّماً).
 * **PAG**: الدفاعُ بحسب قرب التهديد — يقظة، فتجمّد، فهروبٌ أو قتال.

بايثون خالص (المكتبة القياسية وحدها). انظر `docs/MOTIVATION_SPEC.md` §٤.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

FEAR_ALPHA = 0.3
#: الخوفُ المترابط في مداه: سالبُه كفٌّ مشروط، وموجبُه لا يتجاوز الضعف
FEAR_MIN = -1.0
FEAR_MAX = 2.0

#: القلق: ما يُضاف لكل وحدة تهديد، ونصفُ عمره بالثواني (بطيء)
ANXIETY_FEED = 0.3
ANXIETY_TAU = 300.0
#: النفورُ من المخاطرة: أصلُه، وما يزيده القلق
RISK_BASE = 0.2
RISK_FROM_ANXIETY = 1.5

#: الحُصين الجانبي: ما يُضاف لكل وحدة عقابٍ أو خيبة، وسقفُه، ونصفُ عمره (أبطأ من القلق)
LHB_GAIN = 0.15
LHB_MAX = 5.0
LHB_TAU = 900.0

#: حدودُ PAG على مسافة التهديد في [0, 1]: فوق البعيد يقظة، وفوق القريب تجمّد
FAR = 0.66
NEAR = 0.33

VIGILANCE = "يقظة"
FREEZE = "تجمّد"
FLIGHT = "هروب"
FIGHT = "قتال"


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


def _clamp(x: float, lo: float, hi: float) -> float:
    x = _finite(x, lo)
    return lo if x < lo else min(x, hi)


def _decay(value: float, dt: float, half_life: float) -> float:
    return value * math.exp(-max(0.0, _finite(dt)) * math.log(2) / half_life)


class Amygdala:
    """ترابطُ المؤشّر ← الخوف بـRescorla-Wagner."""

    __slots__ = ("alpha", "fear")

    def __init__(self, alpha: float = FEAR_ALPHA) -> None:
        self.alpha = _clamp(alpha, 0.0, 1.0)
        self.fear: dict[str, float] = {}

    def expectation(self, cues: Iterable[str]) -> float:
        return sum(self.fear.get(cue, 0.0) for cue in cues)

    def learn(self, cues: Iterable[str], us: float) -> float:
        """عقابٌ بشدّة `us` (صفرٌ لغيابه) مع هذه المؤشّرات. يعيد خطأ التنبّؤ بالخوف."""
        present = list(dict.fromkeys(cues))
        error = _clamp(us, 0.0, FEAR_MAX) - self.expectation(present)
        for cue in present:
            self.fear[cue] = _clamp(self.fear.get(cue, 0.0) + self.alpha * error, FEAR_MIN, FEAR_MAX)
        return error

    def fear_of(self, cue: str) -> float:
        return max(0.0, self.fear.get(cue, 0.0))


class Bnst:
    """قلقٌ مستمرّ: يُراكم التهديدَ ويسرّبه ببطء."""

    __slots__ = ("anxiety",)

    def __init__(self) -> None:
        self.anxiety = 0.0

    def feed(self, threat: float) -> None:
        threat = _clamp(threat, 0.0, 1.0)
        self.anxiety = _clamp(self.anxiety + ANXIETY_FEED * threat * (1 - self.anxiety), 0.0, 1.0)

    def tick(self, dt: float) -> None:
        self.anxiety = _decay(self.anxiety, dt, ANXIETY_TAU)

    def risk_aversion(self) -> float:
        return RISK_BASE + RISK_FROM_ANXIETY * self.anxiety


class LateralHabenula:
    """الحُصين الجانبي: عقابٌ وخيبةٌ يتراكمان فيُفقدان المتعة، ويتلاشيان ببطء."""

    __slots__ = ("activity",)

    def __init__(self) -> None:
        self.activity = 0.0

    @staticmethod
    def effective_delta(delta: float, punishment: float) -> float:
        """`delta − punishment`: العقابُ يُطرح **هنا وحده** — لا من المكافأة قبلها (§٨ «عدّ العقاب مرّتين»)."""
        return _finite(delta) - max(0.0, _finite(punishment))

    def feed(self, punishment: float, delta: float) -> None:
        """ينشط بالعقاب وبغياب المكافأة المتوقّعة (`delta` سالب قبل طرح العقاب)."""
        drive = max(0.0, _finite(punishment)) + max(0.0, -_finite(delta))
        self.activity = _clamp(self.activity + LHB_GAIN * drive, 0.0, LHB_MAX)

    def tick(self, dt: float) -> None:
        self.activity = _decay(self.activity, dt, LHB_TAU)

    def anhedonia(self) -> float:
        """فقدانُ المتعة في [0, 1): يكبر بالنشاط المتراكم ويتشبّع."""
        return 1 - math.exp(-self.activity)


def defense(distance: float | None, escapable: bool = True) -> str | None:
    """PAG: بعيد ← يقظة، متوسّط ← تجمّد، قريبٌ بمهرب ← هروب، قريبٌ بلا مهرب ← قتال. ولا تهديدَ ← لا شيء."""
    if distance is None:
        return None
    d = _clamp(distance, 0.0, 1.0)
    if d > FAR:
        return VIGILANCE
    if d > NEAR:
        return FREEZE
    return FLIGHT if escapable else FIGHT


class Aversion:
    __slots__ = ("amygdala", "bnst", "lhb")

    def __init__(self) -> None:
        self.amygdala = Amygdala()
        self.bnst = Bnst()
        self.lhb = LateralHabenula()

    def tick(self, dt: float) -> None:
        self.bnst.tick(dt)
        self.lhb.tick(dt)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fear_alpha": self.amygdala.alpha,
            "fear": dict(self.amygdala.fear),
            "anxiety": self.bnst.anxiety,
            "lhb": self.lhb.activity,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Aversion:
        out = Aversion()
        out.amygdala.alpha = _clamp(data.get("fear_alpha", FEAR_ALPHA), 0.0, 1.0)
        out.amygdala.fear = {str(k): _clamp(v, FEAR_MIN, FEAR_MAX) for k, v in dict(data.get("fear", {})).items()}
        out.bnst.anxiety = _clamp(data.get("anxiety", 0.0), 0.0, 1.0)
        out.lhb.activity = _clamp(data.get("lhb", 0.0), 0.0, LHB_MAX)
        return out
