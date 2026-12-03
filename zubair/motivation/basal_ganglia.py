"""————— اختيارُ الفعل: المسارُ المباشر وغيرُ المباشر، والمخطّطُ الظهري —————

لكل (سياق، فعل) وزنان: Go (D1) يقول «افعلها ثانية»، وNoGo (D2) يقول «تجنّبها». ويتعلّمان من خطأ
تنبّؤٍ **خاصٍّ بالفعل** (`q`: ما يُتوقَّع من هذا الفعل في هذا السياق) لا من قيمة الحالة وحدها: قيمةُ
الحالة تهبط إلى الصفر في الانطفاء فيسكت خطؤها، ويبقى الفعلُ المنطفئ مرجَّحاً إلى الأبد — قِيس
ذلك في أوّل بناءٍ فلم ينطفئ فعلٌ واحد في ٥٠٠ محاولة. والدرجة:

    Go − NoGo·(1 + نفورٌ من المخاطرة) + وزنُ العادة·العادة + علاوةُ الفضول − عقوبةُ الخوف

والعادة (المخطّط الظهري) تتعلّم ببطءٍ **بمجرّد التكرار** مهما كانت النتيجة، فيبقى الفعلُ بعد
زوال مكافأته (القهرية). وعدمُ اليقين في النتيجة (تعزيزٌ متقطّع) يُبطئ تعلّمَ ما يُتوقَّع من الفعل،
فتبقى قيمتُه مرتفعةً أطول وينطفئ أبطأ ممّا عُزِّز دائماً. والاختيارُ softmax بحرارةٍ تأتي من اليقظة.

بايثون خالص (المكتبة القياسية وحدها). انظر `docs/MOTIVATION_SPEC.md` §٥.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from typing import Any

#: توقّعُ الفعل في سياقه: سرعةُ تعلّمه وسقفُه
Q_ALPHA = 0.1
Q_MAX = 5.0

GO_ALPHA = 0.2
NOGO_ALPHA = 0.2
#: ما ينقص من الوزن المقابل: «قليلاً»
CROSS_ALPHA = 0.05
W_MAX = 5.0
#: ما يرتخي من **المشترَك** بين Go وNoGo مع كل تحديث. في النتائج المتقلّبة يكبر الوزنان معاً بلا حدّ
#: (كلُّ مكافأةٍ تزيد Go وكلُّ خيبةٍ تزيد NoGo) حتى السقف، فيتجمّد الفعلُ لا يُرجَّح ولا ينطفئ — قِيس: لم
#: ينطفئ ما عُزِّز نصفَ المرّات في ٤٠٠ محاولة. والارتخاءُ يمسّ الجزءَ المشترك وحده (min(Go, NoGo)) فلا
#: يُنقص **الفرقَ** بينهما وهو ما تعلّمه؛ وفي نتيجةٍ ثابتة NoGo صفرٌ فلا يرتخي شيء. (وجُرِّب قبله اضمحلالُ
#: الوزنين كليهما فمحا تفضيلَ ما يُكافأ دائماً حين سكت خطأُ تنبّئه — فرُدّ.)
COMMON_RELAX = 0.1

#: العادة: سرعةُ تعلّمها بالتكرار (بطيئة)، ووزنُها في الدرجة
HABIT_RATE = 0.02
HABIT_GAIN = 1.0

#: علاوةُ الفضول لفعلٍ لم يُجرَّب، تتناقص بجذر عدد مرّات تجربته
CURIOSITY_SCALE = 0.5

#: تتبّعُ تقلّب النتيجة (متوسّطٌ متحرّك لتباينها) — بطيءٌ بقصد: التقلّبُ «المتوقَّع» يُبنى من تاريخٍ طويل،
#: فلا يصير تغيّرٌ مفاجئ (انطفاءٌ بعد تعزيزٍ دائم) متوقَّعاً بعد خمس محاولات — وكم يُبطئ التقلّبُ تعلّمَ التوقّع
UNCERTAINTY_RATE = 0.02
UNCERTAINTY_SHIELD = 8.0

#: حرارةٌ لا تنزل تحتها: القسمةُ على صفر ليست قراراً
MIN_TEMPERATURE = 1e-3


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


def _clamp(x: float, lo: float, hi: float) -> float:
    x = _finite(x, lo)
    return lo if x < lo else min(x, hi)


def key(context: str, action: str) -> str:
    return f"{context}|{action}"


class BasalGanglia:
    __slots__ = ("go", "habit", "mean", "nogo", "q", "variance", "visits")

    def __init__(self) -> None:
        self.q: dict[str, float] = {}
        self.go: dict[str, float] = {}
        self.nogo: dict[str, float] = {}
        self.habit: dict[str, float] = {}
        self.visits: dict[str, int] = {}
        self.mean: dict[str, float] = {}
        self.variance: dict[str, float] = {}

    def value(self, context: str, action: str) -> float:
        """ما يُتوقَّع من هذا الفعل في هذا السياق — أساسُ خطأ التنبّؤ الخاصّ به."""
        return self.q.get(key(context, action), 0.0)

    def uncertainty(self, context: str, action: str) -> float:
        return self.variance.get(key(context, action), 0.0)

    def update(self, context: str, action: str, delta: float, outcome: float) -> None:
        """يتعلّم من خطأ التنبّؤ الخاصّ بالفعل `delta` (= نتيجةٌ + γ·V(التالي) − `value`، بعد طرح العقاب)،
        ويتتبّع تقلّبَ `outcome`، ويبني العادة."""
        k = key(context, action)
        delta = _finite(delta)
        outcome = _finite(outcome)
        # ————— التقلّبُ المتوقَّع يُبطئ تعلّمَ التوقّع (كمكسب كالمان يصغر بضجيجٍ معروف) —————
        #
        # فما عُزِّز أحياناً تبقى قيمتُه المتوقّعة مرتفعةً أطولَ بعد أن تنقطع مكافأتُه — وهو تفسيرُ المواصفة
        # للتعزيز المتقطّع. والتقلّبُ **المتوقَّع** ما قيس قبل هذه النتيجة: لو قيس بعدها لصار الانطفاءُ نفسُه
        # — وهو أكبرُ تقلّبٍ يراه — درعاً يحميه من الانطفاء (قِيس فوقع).
        #
        # ويُبطئ Go وNoGo **في الاتجاهين بالقدر نفسه**: قِيس أوّلاً درعٌ على الخيبة وحدها فصار ما عُزِّز نصفَ
        # المرّات **أحبَّ** إليه ممّا عُزِّز دائماً (٥٫٧٩ مقابل ٢٫٩٨) — خيبةٌ مخفَّفة ومكافأةٌ كاملة تجرّان Go إلى
        # سقفه. وبالتماثل لا ينجرف فرقُهما ما دام متوسّطُ الخطأ صفراً (قِيس: ٢٫٠ للدائم و١٫١٣ للمتقطّع).
        expected_variance = self.variance.get(k, 0.0)
        gain = 1 / (1 + UNCERTAINTY_SHIELD * expected_variance)
        self.q[k] = _clamp(self.q.get(k, 0.0) + Q_ALPHA * gain * delta, -Q_MAX, Q_MAX)
        mean = self.mean.get(k, outcome)
        diff = outcome - mean
        self.mean[k] = mean + UNCERTAINTY_RATE * diff
        self.variance[k] = (1 - UNCERTAINTY_RATE) * expected_variance + UNCERTAINTY_RATE * diff * diff

        go = self.go.get(k, 0.0)
        nogo = self.nogo.get(k, 0.0)
        if delta >= 0:
            go += GO_ALPHA * gain * delta
            nogo -= CROSS_ALPHA * gain * delta
        else:
            nogo += NOGO_ALPHA * gain * -delta
            go -= CROSS_ALPHA * gain * -delta
        go, nogo = _clamp(go, 0.0, W_MAX), _clamp(nogo, 0.0, W_MAX)
        common = COMMON_RELAX * min(go, nogo)
        self.go[k] = go - common
        self.nogo[k] = nogo - common

        habit = self.habit.get(k, 0.0)
        self.habit[k] = _clamp(habit + HABIT_RATE * (1 - habit), 0.0, 1.0)
        self.visits[k] = self.visits.get(k, 0) + 1

    def score(
        self,
        context: str,
        action: str,
        *,
        risk_aversion: float = 0.0,
        curiosity: float = 0.0,
        fear_penalty: float = 0.0,
        habit_gain: float = HABIT_GAIN,
    ) -> float:
        k = key(context, action)
        bonus = CURIOSITY_SCALE * max(0.0, _finite(curiosity)) / math.sqrt(1 + self.visits.get(k, 0))
        return (
            self.go.get(k, 0.0)
            - self.nogo.get(k, 0.0) * (1 + max(0.0, _finite(risk_aversion)))
            + max(0.0, _finite(habit_gain)) * self.habit.get(k, 0.0)
            + bonus
            - max(0.0, _finite(fear_penalty))
        )

    @staticmethod
    def softmax_choice(scores: dict[str, float], temperature: float, rng: random.Random) -> str:
        """يختار فعلاً بـsoftmax: الحرارةُ الصغيرة تركّز على الأعلى، والكبيرةُ تستكشف."""
        if not scores:
            raise ValueError("لا أفعال يُختار منها")
        t = max(MIN_TEMPERATURE, _finite(temperature, 1.0))
        top = max(scores.values())
        weights = [math.exp((value - top) / t) for value in scores.values()]
        mark = rng.random() * sum(weights)
        for action, weight in zip(scores, weights, strict=True):
            mark -= weight
            if mark <= 0:
                return action
        return next(reversed(scores))

    def to_dict(self) -> dict[str, Any]:
        return {
            "q": dict(self.q),
            "go": dict(self.go),
            "nogo": dict(self.nogo),
            "habit": dict(self.habit),
            "visits": dict(self.visits),
            "mean": dict(self.mean),
            "variance": dict(self.variance),
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> BasalGanglia:
        out = BasalGanglia()
        out.q = {str(k): _clamp(v, -Q_MAX, Q_MAX) for k, v in dict(data.get("q", {})).items()}
        out.go = {str(k): _clamp(v, 0.0, W_MAX) for k, v in dict(data.get("go", {})).items()}
        out.nogo = {str(k): _clamp(v, 0.0, W_MAX) for k, v in dict(data.get("nogo", {})).items()}
        out.habit = {str(k): _clamp(v, 0.0, 1.0) for k, v in dict(data.get("habit", {})).items()}
        out.visits = {str(k): max(0, int(_finite(v))) for k, v in dict(data.get("visits", {})).items()}
        out.mean = {str(k): _finite(v) for k, v in dict(data.get("mean", {})).items()}
        out.variance = {str(k): max(0.0, _finite(v)) for k, v in dict(data.get("variance", {})).items()}
        return out


def choices(actions: Sequence[str]) -> list[str]:
    """الأفعال بلا تكرار وبترتيبها — الترتيبُ يحفظ حتميّةَ الاختيار بالبذرة نفسها."""
    return list(dict.fromkeys(str(a) for a in actions))
