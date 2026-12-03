"""————— سجل النمو —————

لا يجوز أن يُقال «زبير يتعلّم» بلا رقم يسنده. هذه الدوال تحوّل حالة دماغه إلى
أرقام يقرؤها أبوه، وشرطها الصدق: إن هبطت نسبة إصابته فلتقل ذلك.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from .types import GrowthMetrics

#: نافذة القياس: عشرون جواباً. أقلّ منها ضجيج، وأكثر منها يُخفي التغيّر الحديث.
WINDOW = 20


class Accuracy(NamedTuple):
    recent: float
    previous: float


def accuracy_of(verdicts: Sequence[float]) -> Accuracy:
    """نسبة إصابته في آخر عشرين حكماً، والعشرين التي قبلها.

    الرقمان معاً لا رقم واحد: النسبة المطلقة لا تقول شيئاً عن التعلّم، والتقدّم
    فرقٌ لا قيمة. حكم +1 صحيح و‎-1 خطأ.
    """
    if not verdicts:
        return Accuracy(0.0, 0.0)
    recent_slice = verdicts[-WINDOW:]
    previous_slice = verdicts[max(0, len(verdicts) - 2 * WINDOW) : max(0, len(verdicts) - WINDOW)]
    return Accuracy(_ratio(recent_slice), _ratio(previous_slice))


#: أقصى ما تضاعف به ثقتُه بنفسه مكافأةَ حكمه الذاتي: ضعفٌ لا أكثر.
SELF_TRUST_GAIN = 1.0

#: وسقفٌ مطلق لحجم مكافأته الذاتية بعد التضاعف — نصفُ مكافأة الأب (١٫٠) لا
#: أكثر. يكبر اعتمادُه على نفسه ولا يصير هو الأب.
SELF_REWARD_CEILING = 0.5


def self_trust(verdicts: Sequence[float]) -> float:
    """كم يثق بحكمه على نفسه، من ٠ إلى ١ — مشتقٌّ من سجلّ أحكام أبيه لا مخزَّن.

    كالطفل: لا يثق بنفسه قبل أن يجرّب، ثم تكبر ثقته بقدر ما أصاب حين حكم عليه
    أبوه. فدون نافذةٍ كاملة من الأحكام (`WINDOW`) لا ثقةَ أصلاً — عشرون حكماً
    أقلُّ ما يُقال معه «جرّب». وبعدها هي نسبةُ إصابته في آخر عشرين، فإن هبطت
    إصابتُه هبطت ثقته بنفسه معها ورجع يعتمد على أبيه.
    """
    if len(verdicts) < WINDOW:
        return 0.0
    return accuracy_of(verdicts).recent


def scaled_self_reward(reward: float, verdicts: Sequence[float]) -> float:
    """مكافأةُ حكمه الذاتي بعد وزنها بثقته بنفسه، ودون `SELF_REWARD_CEILING`.

    دماغٌ بلا سجلّ أحكامٍ (وُلد للتوّ، أو دماغُ الامتحان) يعود بالمكافأة كما هي
    بلا تغيير: فهذا لا يمسّ حارسَ الامتحان ولا قياسَ الرعي.
    """
    scaled = reward * (1.0 + SELF_TRUST_GAIN * self_trust(verdicts))
    return max(-SELF_REWARD_CEILING, min(SELF_REWARD_CEILING, scaled))


def _ratio(slice_: Sequence[float]) -> float:
    if not slice_:
        return 0.0
    right = sum(1 for verdict in slice_ if verdict > 0)
    return right / len(slice_)


def _percent(x: float) -> int:
    """تقريبٌ إلى أقرب صحيح، والنصفُ يصعد.

    وتقريبُ بايثون الافتراضي يُنزِل النصف إلى الزوجي — فـ١٢٫٥٪ تصير ١٢ وهي ١٣
    في كل مكان يقرؤه الأب. والفرق يظهر فعلاً: ثمانية أجوبةٍ أصاب منها واحداً.
    """
    return int(x * 100 + 0.5) if x >= 0 else -int(-x * 100 + 0.5)


def summarize(m: GrowthMetrics) -> str:
    """جملة عربية واحدة تصف حال زبير لأبيه. تقول الهبوط كما تقول الارتفاع."""
    # لا اسمَ طورٍ هنا: كان يُقال «زبير في مرحلة طفل» فيُوصَف بسنّه لا بما يعرف.
    # والذي يهمّ الأب أن يعرف **ما عنده** لا في أيّ درجةٍ من سُلَّم.
    parts = [f"زبير يعرف {m.vocab} كلمة"]
    if m.facts > 0:
        parts.append(f"و{m.facts} حقيقة")

    if m.lessons == 0:
        return "، ".join(parts) + " — ولم تُعلّمه شيئاً بعد."

    recent = _percent(m.recent_accuracy)
    previous = _percent(m.previous_accuracy)
    if m.previous_accuracy == 0 and m.recent_accuracy == 0:
        verdict = "ولم يُصب في أي جواب بعد"
    elif previous == 0:
        verdict = f"وأصاب في {recent}٪ من آخر {WINDOW} جواباً"
    elif recent > previous:
        verdict = f"وأصاب في {recent}٪ من آخر {WINDOW} جواباً — أعلى من {previous}٪ قبلها"
    elif recent < previous:
        # الصدق هنا أهم من التشجيع: أب لا يعرف أن ابنه تراجع لا يستطيع إصلاح تعليمه
        verdict = f"لكن إصابته هبطت إلى {recent}٪ بعد أن كانت {previous}٪"
    else:
        verdict = f"وإصابته ثابتة على {recent}٪ بلا تقدّم"

    parts.append(verdict)
    return "، ".join(parts) + "."
