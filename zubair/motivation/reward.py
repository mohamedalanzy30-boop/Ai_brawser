"""————— المكافأة: المنطقة البطنية القناةية والنواة المتّكئة —————

ثلاثةُ أشياء منفصلة بقصد، لأن خلطها هو الخطأ الأوّل في المواصفة (§٨: الدوبامين ≠ اللذّة):

 * **الناقد** (TD-learning): `delta = r + γ·V(next) − V(state)` — خطأُ التنبّؤ، أي الدوبامين.
   وإشارتُه **المُبلَّغة** غير متماثلة: القفزةُ كاملة، والهبوطُ محدود (`reported_dopamine`)؛
   والتعلّمُ السلبي الكامل يجيء من الحُصين الجانبي (`aversion.py`).
 * **الرغبة** (wanting) = قيمةُ المؤشّر × (1 + حساسيةٌ تحفيزية) — دوبامينية.
 * **الاستمتاع** (liking) = العمليةُ المضادة (Solomon & Corbit): `a − b` — أفيونية، يُنقصها
   التحمّلُ وفقدانُ المتعة، ويخفض خطَّ أساسها نظامُ مضادّ المكافأة (Koob).

والإدمان (Redish): المؤثّر القوي يضيف دوبامين دوائياً `D` لا يعوّضه التنبّؤ:
`delta = max(delta_td + D, D)` — فالقيمةُ لا تستقرّ (ولها سقفٌ للأمان)، والرغبةُ تسبق الاستمتاع.

بايثون خالص (المكتبة القياسية وحدها). انظر `docs/MOTIVATION_SPEC.md` §٣.
"""

from __future__ import annotations

import math
from typing import Any

#: سقفُ القيمة: بلا سقفٍ يُفجِّر الإدمانُ الأرقام (§٨ «قيمٌ بلا سقف»)
V_MAX = 5.0

ALPHA = 0.1
GAMMA = 0.9

#: أعمقُ ما يهبط إليه الدوبامين **المُبلَّغ**: معدّلُ الإطلاق القاعدي منخفض فلا يهبط كثيراً
DIP_LIMIT = 0.3

#: الدوبامين الدوائي لكل وحدة قوّةٍ في المؤثّر
DRUG_DOPAMINE = 0.5

#: الحساسيةُ التحفيزية: زيادتُها لكل وحدة قوّة، وسقفُها
SENSITIZATION_RATE = 0.05
SENSITIZATION_MAX = 3.0

# ————— العملية المضادة —————

#: زوالُ a السريع، وصعودُ b ونزولُه البطيئان (ثوانٍ)، وتعافي قوّة b (ثوانٍ)
TAU_A = 2.0
TAU_B_RISE = 5.0
TAU_B_FALL = 30.0
TAU_RECOVER = 1800.0

#: قوّةُ b عند الوليد، وسقفُها
B_GAIN_BASE = 0.2
B_GAIN_MAX = 1.5

#: كم تكبر قوّةُ b مع كل وحدة لذّة: ببطءٍ مع الطبيعي، وبسرعةٍ مع المؤثّر القوي
NATURAL_TOLERANCE = 0.01
DRUG_TOLERANCE = 0.15

#: ما يستدعيه المؤثّرُ من b لحظةَ وقوعه، نسبةً إلى قوّتها
B_ONSET = 0.5

#: خطُّ الأساس اللذّي يهبط بقدر ما ارتفعت قوّةُ b عن أصلها (Koob)
KOOB_SHIFT = 0.5


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


def _clamp(x: float, lo: float, hi: float) -> float:
    x = _finite(x, lo)
    return lo if x < lo else min(x, hi)


def addictive_delta(delta_td: float, potency: float) -> float:
    """Redish: `max(delta_td + D, D)` — إيجابيٌّ دائماً ما دام المؤثّر قوياً، فلا يُطفئه التنبّؤ."""
    drug = DRUG_DOPAMINE * max(0.0, _finite(potency))
    if drug <= 0:
        return delta_td
    return max(delta_td + drug, drug)


def reported_dopamine(delta: float) -> float:
    """الإشارةُ كما تُبلَّغ: القفزةُ كاملة، والهبوطُ لا يتجاوز `DIP_LIMIT`."""
    return delta if delta >= 0 else max(delta, -DIP_LIMIT)


class Critic:
    """قيمةُ كل حالةٍ (سياق) بـTD(0)، ولها سقفٌ في الاتجاهين."""

    __slots__ = ("alpha", "gamma", "values")

    def __init__(self, alpha: float = ALPHA, gamma: float = GAMMA) -> None:
        self.alpha = _clamp(alpha, 0.0, 1.0)
        self.gamma = _clamp(gamma, 0.0, 1.0)
        self.values: dict[str, float] = {}

    def value(self, state: str) -> float:
        return self.values.get(state, 0.0)

    def delta(self, state: str, reward: float, next_state: str, terminal: bool = False) -> float:
        future = 0.0 if terminal else self.gamma * self.value(next_state)
        return _finite(reward) + future - self.value(state)

    def update(self, state: str, delta: float) -> float:
        value = _clamp(self.value(state) + self.alpha * _finite(delta), -V_MAX, V_MAX)
        self.values[state] = value
        return value

    def to_dict(self) -> dict[str, Any]:
        return {"alpha": self.alpha, "gamma": self.gamma, "values": dict(self.values)}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Critic:
        out = Critic(_finite(data.get("alpha"), ALPHA), _finite(data.get("gamma"), GAMMA))
        out.values = {str(k): _clamp(v, -V_MAX, V_MAX) for k, v in dict(data.get("values", {})).items()}
        return out


class OpponentProcess:
    """Solomon & Corbit: a سريعةٌ تزول، وb معاكسةٌ أبطأ تكبر قوّتُها بالتكرار. والشعور `a − b`."""

    __slots__ = ("a", "b", "b_gain")

    def __init__(self) -> None:
        self.a = 0.0
        self.b = 0.0
        self.b_gain = B_GAIN_BASE

    def stimulate(self, intensity: float, potency: float = 0.0) -> None:
        """مؤثّرٌ لذيذ: تقفز a، ويُستدعى من b بقدر قوّتها، ثم تكبر قوّتُها — ببطءٍ أو بسرعة."""
        intensity = max(0.0, _finite(intensity))
        potency = max(0.0, _finite(potency))
        if intensity == 0:
            return
        self.a += intensity
        self.b += B_ONSET * self.b_gain * intensity
        rate = NATURAL_TOLERANCE + DRUG_TOLERANCE * potency
        self.b_gain = min(B_GAIN_MAX, self.b_gain + rate * intensity)

    def tick(self, dt: float) -> None:
        dt = max(0.0, _finite(dt))
        if dt == 0:
            return
        self.a *= math.exp(-dt / TAU_A)
        target = self.b_gain * self.a
        tau = TAU_B_RISE if target > self.b else TAU_B_FALL
        self.b += (target - self.b) * (1 - math.exp(-dt / tau))
        self.b_gain = B_GAIN_BASE + (self.b_gain - B_GAIN_BASE) * math.exp(-dt / TAU_RECOVER)

    def feeling(self) -> float:
        return self.a - self.b

    def baseline(self) -> float:
        """خطُّ الأساس اللذّي: ينخفض بقدر ما كبرت قوّةُ b فوق أصلها (Koob)."""
        return -KOOB_SHIFT * (self.b_gain - B_GAIN_BASE)

    def to_dict(self) -> dict[str, Any]:
        return {"a": self.a, "b": self.b, "b_gain": self.b_gain}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> OpponentProcess:
        out = OpponentProcess()
        out.a = max(0.0, _finite(data.get("a")))
        out.b = max(0.0, _finite(data.get("b")))
        out.b_gain = _clamp(data.get("b_gain", B_GAIN_BASE), 0.0, B_GAIN_MAX)
        return out


class Reward:
    """الناقد والعمليةُ المضادة والحساسيةُ التحفيزية معاً: الرغبةُ والاستمتاع كميّتان منفصلتان."""

    __slots__ = ("critic", "opponent", "sensitization")

    def __init__(self, alpha: float = ALPHA, gamma: float = GAMMA) -> None:
        self.critic = Critic(alpha, gamma)
        self.opponent = OpponentProcess()
        self.sensitization: dict[str, float] = {}

    def sensitize(self, cue: str, potency: float) -> None:
        potency = max(0.0, _finite(potency))
        if potency > 0:
            self.sensitization[cue] = min(SENSITIZATION_MAX, self.sensitization.get(cue, 0.0) + SENSITIZATION_RATE * potency)

    def wanting(self, cue: str, context: str) -> float:
        """الرغبة = قيمةُ المؤشّر في سياقه × (1 + حساسيته التحفيزية)."""
        return max(0.0, self.critic.value(context)) * (1 + self.sensitization.get(cue, 0.0))

    def liking(self, anhedonia: float = 0.0) -> float:
        """الاستمتاع الآن: a (يُنقصها فقدانُ المتعة) − b + خطُّ الأساس."""
        anhedonia = _clamp(anhedonia, 0.0, 1.0)
        return self.opponent.a * (1 - anhedonia) - self.opponent.b + self.opponent.baseline()

    def liking_probe(self, intensity: float, anhedonia: float = 0.0) -> float:
        """كم **سيستمتع** بمكافأةٍ بهذه الشدّة لو جاءت الآن — بلا أن يُغيّر شيئاً."""
        intensity = max(0.0, _finite(intensity))
        a = self.opponent.a + intensity
        b = self.opponent.b + B_ONSET * self.opponent.b_gain * intensity
        return a * (1 - _clamp(anhedonia, 0.0, 1.0)) - b + self.opponent.baseline()

    def craving(self, cue: str) -> float:
        """التوق: شعورٌ سالب (انسحاب) مضروبٌ في الحساسية التحفيزية للمؤشّر."""
        return max(0.0, -self.opponent.feeling()) * (1 + self.sensitization.get(cue, 0.0))

    def tick(self, dt: float) -> None:
        self.opponent.tick(dt)

    def to_dict(self) -> dict[str, Any]:
        return {
            "critic": self.critic.to_dict(),
            "opponent": self.opponent.to_dict(),
            "sensitization": dict(self.sensitization),
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Reward:
        out = Reward()
        out.critic = Critic.from_dict(dict(data.get("critic", {})))
        out.opponent = OpponentProcess.from_dict(dict(data.get("opponent", {})))
        out.sensitization = {
            str(k): _clamp(v, 0.0, SENSITIZATION_MAX) for k, v in dict(data.get("sensitization", {})).items()
        }
        return out
