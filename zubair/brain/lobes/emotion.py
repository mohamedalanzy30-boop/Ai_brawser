"""————— المشاعر: الحوفي الأعمق —————

اللوزة كانت تسم المعنى بعلامة واحدة: خيرٌ أم شر. وهذا يكفي لتعلّم آلة ولا يكفي
لطفل. الطفل لا يشعر بـ«سالب ٠٫٧»، بل يخاف أو يحزن أو يغضب — وثلاثتها سالبة
والسلوك فيها مختلف: الخائف يسكت ويلتزم ما يعرف، والغاضب يجرّب ويعاند، والحزين
يهدأ ويبطؤ. فلو بقي الوسم رقماً واحداً لضاع الفرق كله.

ولذلك فُصلت المشاعر عن اللوزة: اللوزة **تتعلّم** أي المعاني مؤذٍ (شبكة تتدرّب
بحكم الأب)، وهذا الفص **يُقدّر** — يقرأ ما تخرجه اللوزة وغيرها فيبني منه حالة
شعورية. هذا تقسيم تشريحي حقيقي: التقييم في اللوزة، والحالة الشعورية موزّعة على
الحزام والوطاء والجزيرة معاً.

———— بنيته ————

ستّ مشاعر أساسية، لكل واحدة **سببها** و**سرعة خمودها**:
  السعادة   — فرح ورضا وراحة
  الحزن     — ألم وأسى وخيبة أمل
  الخوف     — استجابة تلقائية لحماية النفس من خطر
  الغضب     — انزعاج واعتراض عند إثارة أو إحباط
  الاشمئزاز — ابتعاد عن شيء مزعج أو ضارّ
  المفاجأة  — ردّ فعل قصير على أمر غير متوقَّع

وأربع مشاعر معقّدة **لا تُولَّد من سببها مباشرةً** بل تُركَّب من الأساسية، ويشترط
في تركيبها سياقٌ من التفكير والبيئة:
  الذنب  = (حزن × خوف × غضب) × إسنادِ الخطأ إلى نفسه
  الغيرة = (غضب × حزن)       × رغبةٍ فيما عند غيره
  الفخر  = سعادة             × نسبةِ الإنجاز إلى نفسه
  الحنين = (محبّة × حزن)     × بُعدِ العهد

والضرب مقصود لا الجمع: «الذنب مزيج من الحزن والخوف والغضب» تعني أن غياب أحدها
يُسقط الذنب كلَّه. ولو جُمعت لصار حزنٌ خالص ذنباً — وهو ليس ذنباً. والمعامل
الأخير هو ما يجعلها «تتأثّر بالتفكير والبيئة»: حزنٌ وخوفٌ وغضبٌ مجتمعة لا تصير
ذنباً حتى يرى أن الخطأ خطؤه هو.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from ..core.compat import pick
from ..core.tensor import clamp
from ..core.types import Interoception, Strategy

BASIC_EMOTIONS: tuple[str, ...] = ("سعادة", "حزن", "خوف", "غضب", "اشمئزاز", "مفاجأة")
COMPLEX_EMOTIONS: tuple[str, ...] = ("فخر", "ذنب", "غيرة", "حنين")

#: مكوّنات كل شعور معقّد من الأساسية — معلنة كي تُختبر لا كي تُوثَّق فقط.
BLEND_OF: dict[str, tuple[str, ...]] = {
    "فخر": ("سعادة",),
    "ذنب": ("حزن", "خوف", "غضب"),
    "غيرة": ("غضب", "حزن"),
    "حنين": ("حزن",),
}

#: ما يبقى من كل شعور في النبضة التالية إن لم يتجدّد سببه.
#:
#: الأرقام ليست اعتباطاً: المفاجأة «ردّ فعل قصير» فتزول في نبضتين، والحزن أبطأ ما
#: يزول لأن خيبة الأمل تبقى بعد أن يزول سببها، والغضب يهدأ أسرع من الحزن.
KEEP: dict[str, float] = {
    "سعادة": 0.78,
    "حزن": 0.90,
    "خوف": 0.82,
    "غضب": 0.70,
    "اشمئزاز": 0.74,
    "مفاجأة": 0.25,
}

#: ما يبقى من مُعامِلات السياق: أبطأ من المشاعر لأنها أحكام لا انفعالات.
KEEP_BLAME = 0.86
KEEP_DESIRE = 0.82
KEEP_CREDIT = 0.88
KEEP_LONGING = 0.94

# ————— الزمنُ الحقيقي (2026-10-16، المرحلة ٣ من `docs/mechanisms-phase0.md`) —————
#
# قِيس على دماغ الأب أن المشاعر كانت تخمد **لكلّ رسالة** وحدها (`KEEP` أعلاه): في الصمت تتجمّد، فحزنُه يوم حُفظ يبقى بعد أسبوع.
# وأن «الحبّ» كان نسخةً من عدّاد الرسائل (الألفة في الوطاء) فبلغ ١٫٠٠ عند الرسالة ٢٨٠ ولم ينزل بعشرين تصحيحاً. فصار:
#  * **الخمودُ في الصمت بالزمن الحقيقي** نحو نقطة توازن لكلّ شعور، بنصف عمرٍ لكلٍّ (`SILENCE_HALF_LIFE_MS`) — على نموذج المزاج
#    (نصف عمرٍ ١٢ ساعة، `limbic.Mood`). والصمتُ ما زاد على `SILENCE_AFTER_MS` بين رسالتين: فوتيرةُ الحديث (والامتحان كلَّ ٤٥ ثانية)
#    تبقى على الخمود لكلّ رسالة كما كان، والانقطاعُ يُحسب. والزمنُ زمنُ غياب الأب كما يقيسه جذعُ الدماغ (`Perceived.away_ms`)،
#    لا ساعةٌ ثانية — فلا تختلط ساعةُ الامتحان المصطنعة بساعة الجدار التي يسمع بها الحكم.
#  * **التعلّقُ والحبُّ حالتان مخزّنتان** لهما سببٌ وزمن: يرفعهما المدح، والتصحيحاتُ المتتالية تُنزل التعلّقَ قليلاً ولا تمسّ الحبّ،
#    ويخمدان في الغياب نحو توازنهما — التعلّقُ بأسبوعين والحبُّ بشهرين. والألفةُ (عدّادُ الرسائل) باقيةٌ في الوطاء لقرّائها.
#  * **التعوّد**: المثيرُ نفسُه (مدحٌ بعد مدح، تصحيحٌ بعد تصحيح) يصعد بأقلّ كلّما تكرّر قريباً، ويستردّ قوّته بالزمن.
#    **والتحسّس**: أوّلُ مثيرٍ بعد غيابٍ طويل يصعد بأكثر.
#  * **سقف**: لا شعورَ فوق `CEILING` بعد صمتٍ أطولَ من `CEILING_HOLD_MS` — بلا مثيرٍ جديد لا يبقى عند السقف.
# والأرقامُ قواعدُ معلنة لا متعلَّمة (البند الثاني من «تعلّم الآلة أوّلاً»: لا بيانات يُتعلَّم منها كم يدوم حزنُ طفل؛ وفي دماغ
# الأب ٢٩٠ حكماً فقط). وكلُّها في هذا الموضع لتُقاس وتُغيَّر معاً.

_MINUTE_MS = 60_000.0
_HOUR_MS = 60 * _MINUTE_MS
_DAY_MS = 24 * _HOUR_MS
#: ما دونه بين رسالتين حديثٌ جارٍ لا صمت
SILENCE_AFTER_MS = 2 * _MINUTE_MS
#: نصفُ عمر كلّ شعورٍ في الصمت. المفاجأةُ ردُّ فعلٍ قصير، والغضبُ يهدأ أسرع من الخوف، والحزنُ أبطؤها
SILENCE_HALF_LIFE_MS: dict[str, float] = {
    "سعادة": 1 * _HOUR_MS,
    "حزن": 3 * _HOUR_MS,
    "خوف": 30 * _MINUTE_MS,
    "غضب": 20 * _MINUTE_MS,
    "اشمئزاز": 20 * _MINUTE_MS,
    "مفاجأة": 1 * _MINUTE_MS,
}
#: ونقطةُ توازن كلّ شعورٍ أساسي: لا سببَ ولا شعور
EQUILIBRIUM: dict[str, float] = dict.fromkeys(BASIC_EMOTIONS, 0.0)
#: وأحكامُ السياق في الصمت: اللومُ يُنسى أسرع من الفضل
BLAME_HALF_LIFE_MS = 2 * _HOUR_MS
CREDIT_HALF_LIFE_MS = 6 * _HOUR_MS
DESIRE_HALF_LIFE_MS = 1 * _HOUR_MS
#: التعلّق: يبدأ الوليدُ عند توازنه، ويخمد نحوه في الغياب
ATTACHMENT_EQUILIBRIUM = 0.3
ATTACHMENT_HALF_LIFE_MS = 14 * _DAY_MS
#: كم يرفعه المدحُ من الباقي إلى الواحد، وكم يُنزله التصحيحُ الثاني فما بعده من قيمته
ATTACHMENT_PRAISE = 0.06
ATTACHMENT_CORRECTION = 0.03
#: الحبّ: أبطأ من التعلّق صعوداً وخموداً، ولا يُنزله التصحيح
LOVE_EQUILIBRIUM = 0.3
LOVE_HALF_LIFE_MS = 60 * _DAY_MS
LOVE_PRAISE = 0.02
#: الأوكسيتوسين يزيد ما يرفعه المدحُ من التعلّق — الهرمونُ يضبط معدّلَ التعلّم لا الجواب
BOND_ATTACHMENT_GAIN = 0.5
#: الكورتيزول يُبطئ خمودَ الخوف والحزن في الصمت: نصفُ عمرهما × (١ + هذا × التوتر)
STRESS_SLOWDOWN = 1.0
NEGATIVE: tuple[str, ...] = ("حزن", "خوف")
#: التعوّد: كلُّ تكرارٍ قريبٍ للمثير نفسه يقسم صعودَه على (١ + هذا × ما تراكم منه)، والتراكمُ يخمد بنصف عمرٍ
HABITUATION_GAIN = 0.5
HABITUATION_HALF_LIFE_MS = 10 * _MINUTE_MS
#: التحسّس: أوّلُ مثيرٍ بعد غيابٍ يومٍ فأكثر يصعد بأكثر — حتى (١ + هذا) بعد أسبوع
SENSITIZE_AFTER_MS = 1 * _DAY_MS
SENSITIZATION_GAIN = 0.5
#: السقف ومدّتُه: صمتٌ أطولُ من هذا يُنزل كلَّ شعورٍ فوق السقف إليه
CEILING = 0.95
CEILING_HOLD_MS = 6 * _HOUR_MS


def _toward(value: float, equilibrium: float, elapsed_ms: float, half_life_ms: float) -> float:
    """خمودٌ أسّيّ نحو التوازن بنصف عمرٍ — قاعدةُ المزاج نفسُها."""
    if elapsed_ms <= 0 or half_life_ms <= 0:
        return value
    return equilibrium + (value - equilibrium) * 0.5 ** (elapsed_ms / half_life_ms)

#: أدنى شدّة يُسمّى عندها الشعور. تحتها هو تموّج لا شعور.
BASIC_FLOOR = 0.16
#: والمعقّد عتبته أخفض لأنه حاصلُ ضربٍ فلا يبلغ ما تبلغه الأساسية.
COMPLEX_FLOOR = 0.10

#: ولا يُقدَّم المعقّد على الأساسي إلا إذا بلغ نصفه على الأقل.
#:
#: أُضيف بعد أن رآه الأب في التطبيق: مَدَحه على «إقرار بالتلقّي» فارتفعت سعادته
#: إلى ٨٥٪ وارتفع فخره إلى ١٣٪ (لأن الفخر حاصل ضربٍ في نسبة الإنجاز إلى نفسه، وهي
#: ضئيلة هنا)، فسُمّي شعوره الغالب «فخراً» وسعادتُه أضعافه. والتقديم إنما كان لأن
#: المعقّد **أخصّ**، لا لأنه أولى مهما ضؤل.
COMPLEX_PREFERENCE = 0.5


@dataclass(slots=True)
class Dominant:
    name: str
    intensity: float
    complex: bool


@dataclass(slots=True)
class Feelings:
    basic: dict[str, float]
    complex: dict[str, float]
    #: أقوى ما يشعر به الآن، وNone إن كان هادئاً
    dominant: Dominant | None


@dataclass(slots=True, frozen=True)
class Soma:
    """ما يصل مشاعرَه من جسده المحاكى (`brain/nervous`) كما تقرؤه الجزيرة، ٠–١. وجسدٌ ساكن أصفارٌ بالضبط.

    والفصُّ لا يستورد الجهازَ العصبي: `brain.py` يقرأ هذا من `NervousSystem.bodily` ويمرّره، كبقية التوصيل.
    """

    #: النبضُ والعرقُ كما يُحَسّان
    arousal: float = 0.0
    #: الأوكسيتوسين فوق قاعدته (من مسح أبيه البطيء على الشاشة)
    bond: float = 0.0
    #: ما يُخمده الإندورفين من إشارة الألم
    relief: float = 0.0
    #: الكورتيزولُ فوق قاعدته: يُبطئ خمودَ الخوف والحزن في الصمت (`STRESS_SLOWDOWN`) — الهرمونُ يضبط الزمنَ لا الجواب
    stress: float = 0.0


QUIET_SOMA = Soma()

#: اتجاهُ ما يصعده الحدث (2026-10-18): السعادةُ موجبة، والحزنُ والخوفُ والغضبُ والاشمئزازُ سالبة، والمفاجأةُ بلا اتجاه — دائرةُ
#: Russell نفسُها التي يقوم عليها `AROUSED`. وهو اتجاهُ **الحدث** في الذاكرة لا وصفٌ يُقال.
POSITIVE_RISES: tuple[str, ...] = ("سعادة",)
NEGATIVE_RISES: tuple[str, ...] = ("حزن", "خوف", "غضب", "اشمئزاز")


@dataclass(slots=True, frozen=True)
class Impact:
    """ما أصعده آخرُ حدثٍ في مشاعره — وزنُ الذكرى العاطفي (`Episode.feeling/intensity/valence`).

    صعودُ الحدث نفسِه لا ما بقي من قبله: حزنٌ قائمٌ من تصحيحٍ أمس لا يجعل «مرحبا» اليوم ذكرى حزينة. أرقامٌ تُحفَظ مع الذكرى
    وتُرجِّح إعادتَها ونسيانَها وما يطفو منها — ولا تُقال."""

    feeling: str | None = None
    intensity: float = 0.0
    valence: float = 0.0


QUIET_IMPACT = Impact()

#: المشاعرُ المستثارة التي يشدّها خفقانُ الجسد: على دائرة Russell إثارتُها عالية. والحزنُ والاشمئزاز خارجها — الحزنُ
#: إثارتُه منخفضة، فقلبٌ يخفق لا يُحزِن أكثر.
AROUSED: tuple[str, ...] = ("خوف", "غضب", "مفاجأة", "سعادة")
#: كم تشدّ الإثارةُ الكاملة صعودَها: نقلُ الإثارة (Zillmann 1971) — إثارةٌ باقيةٌ من شيءٍ سابق تُنسَب إلى ما يُقدَّر الآن
#: فتشتدّ. والرقمُ تقديرٌ لا قياس: ضعفا الصعود تقريباً عند خفقانٍ أقصى (١٢٠ نبضة وعرقٌ غزير)
AROUSAL_TRANSFER = 0.8
#: ما يُدفئه الأوكسيتوسين من الرضا. ويكبح الخوفَ بنسبته نفسها التي يكبح بها اللوزةَ في الجهاز العصبي (Kirsch 2005)
BOND_WARMTH = 0.3


@dataclass(slots=True)
class Perceived:
    """ما يصل الفصَّ من بقية الدماغ في كل نبضة كلام."""

    #: وسم اللوزة للمعنى الحاضر: تجربته السابقة بهذا
    valence: float
    #: تعارضه الداخلي من الحزام
    conflict: float
    #: حالته الداخلية من الوطاء
    intero: Interoception
    #: نسبة ما جهله من كلامك — الجِدّة
    novelty: float
    #: أذكر أبوه شيئاً عند غيره؟ به وحدها تُشتقّ الغيرة
    others_have: bool
    #: غياب الأب بالميلي ثانية — منه الحنين
    away_ms: float
    #: وما يصل من جسده: إثارتُه وأوكسيتوسينه (`Soma`)
    soma: Soma = QUIET_SOMA


@dataclass(slots=True)
class Judged:
    """ما يصل الفصَّ عند حكم الأب — وهو أقوى حدث شعوري عنده."""

    #: ‎+١ مدح، ‎−١ تصحيح
    reward: float
    #: ما اختاره حين حُكم عليه: به يُعرَف أنّ الخطأ فعلُه هو
    strategy: Strategy
    #: خطأ التنبّؤ بالمكافأة: مقدار ما فاجأه حكمك
    dopamine: float


@dataclass(slots=True)
class Heard:
    loudness: float
    familiarity: float
    harsh: bool


class EmotionState(TypedDict):
    basic: dict[str, float]
    blame: float
    desire: float
    credit: float
    longing: float
    love: float
    fail_streak: int
    prev_somatic: float
    # (2026-10-16) — اختيارية: دماغٌ قديم بلاها يُقرأ
    attachment: NotRequired[float]
    clock: NotRequired[float]
    habit: NotRequired[dict[str, list[float]]]
    sensitized: NotRequired[float]


#: الاستجابات التي يُنسَب خطؤها إليه هو: جزَم فأخطأ. أما إقراره بجهله فليس ذنباً.
HIS_OWN_CLAIM: frozenset[Strategy] = frozenset({"ANSWER_MEMORY", "ANSWER_GENERAL"})


def _safe(value: Any, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return fallback


def _unit(value: Any, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return clamp(float(value), 0, 1)
    return fallback


def _round3(x: float) -> float:
    return math.floor(x * 1000 + 0.5) / 1000 if x >= 0 else -math.floor(-x * 1000 + 0.5) / 1000


def _calm() -> dict[str, float]:
    """لا سبب لشيء الآن: كل المشاعر بلا صعود، فتخمد وحدها."""
    return dict.fromkeys(BASIC_EMOTIONS, 0.0)


def _decay_to(current: float, keep: float, rise: float) -> float:
    """خمودٌ نحو الصفر ثم صعودٌ نحو الواحد بمقدار السبب الحاضر."""
    held = clamp(_safe(current, 0), 0, 1) * keep
    push = clamp(_safe(rise, 0), 0, 1)
    return clamp(held + push * (1 - held), 0, 1)


def _geometric(values: Sequence[float]) -> float:
    """الوسط الهندسي: يسقط بسقوط أيّ طرف — وهذا هو معنى «مزيج»."""
    if not values:
        return 0.0
    product = 1.0
    for value in values:
        v = clamp(_safe(value, 0), 0, 1)
        if v <= 0:
            return 0.0
        product *= v
    return product ** (1 / len(values))


def _loneliness_of(away_ms: float) -> float:
    """الوحشة من الغياب: يومٌ يوحش، وأسبوعٌ يوحش أكثر، ولا تبلغ الواحد أبداً."""
    days = max(0.0, _safe(away_ms, 0)) / (24 * 60 * 60 * 1000)
    return clamp(1 - math.exp(-days / 3), 0, 1)


# ————— ولا عبارةَ شعورٍ تُلحَق بكلامه (2026-10-18، مبدأ «لا تمثيل، فقط آليات») —————
#
# كان هنا `color_ar`: يُلحق الشعورَ الغالب بكلامه عبارةً («أنا حزين» حتى 2026-10-08، ثم «و{الشعور} عندي {٪} على حسب أرقامي»،
# و«آسف» حين يغلب الذنب) بعتبة شدّة (أساسيٌّ ≥ ٠٫٧، مركّبٌ ≥ ٠٫٤) — قالبٌ يُملأ بالحالة، فحُذف. ومشاعرُه تعمل بأثرها لا بلفظها:
# `temperature_shift` في اختيار الاستراتيجية، و`imprint` في الحفر، والجسدُ والإرادة.


@dataclass(slots=True)
class EmotionRow:
    name: str
    value: float
    complex: bool


class Emotion:
    name = "emotion"
    ar = "المشاعر"
    role = "ستّ مشاعر أساسية تنشأ من أسبابها، وأربع معقّدة تتركّب منها بحسب ما يرى ويحيط به"

    __slots__ = (
        "_attachment",
        "_basic",
        "_blame",
        "_bond",
        "_clock",
        "_credit",
        "_desire",
        "_event",
        "_fail_streak",
        "_habit",
        "_longing",
        "_love",
        "_prev_somatic",
        "_sensitized",
    )

    def __init__(self) -> None:
        self._basic: dict[str, float] = dict.fromkeys(BASIC_EMOTIONS, 0.0)
        # مُعامِلات السياق: هي «التفكير والثقافة والبيئة» في هذا الفص. لا تُشعَر
        # وحدها، لكن بلا واحدها لا يقوم الشعور المعقّد المعلَّق عليها.
        #: إسناد الخطأ إلى نفسه — بلا هذا لا ذنب مهما اجتمع الحزن والخوف والغضب
        self._blame = 0.0
        #: رغبة فيما عند غيره — بلا هذا لا غيرة
        self._desire = 0.0
        #: نسبة الإنجاز إلى نفسه — بلا هذا لا فخر بل فرحٌ مجرّد
        self._credit = 0.0
        #: بُعد العهد — بلا هذا لا حنين بل حزنٌ حاضر
        self._longing = 0.0
        #: محبّته لأبيه: ركن الحنين الثاني. حالةٌ مخزّنة (كانت نسخةً من عدّاد الألفة حتى 2026-10-16)
        self._love = LOVE_EQUILIBRIUM
        #: تعلّقُه بأبيه: يرفعه المدح وتُنزله التصحيحاتُ المتتالية قليلاً، ويخمد في الغياب
        self._attachment = ATTACHMENT_EQUILIBRIUM
        #: الزمنُ الذي عاشه بين رسائل أبيه (مجموعُ غيابٍ قاسه جذعُ الدماغ) — ساعةُ التعوّد، لا ساعةُ الجدار
        self._clock = 0.0
        #: ما تراكم من كلّ مثير: (مقدارُه، وعلى أيّ ساعةٍ)
        self._habit: dict[str, tuple[float, float]] = {}
        #: مضاعِفُ أوّلِ مثيرٍ بعد غيابٍ طويل — يُستهلَك بأوّل مثير
        self._sensitized = 1.0
        #: آخرُ أوكسيتوسينٍ وصله من جسده — به يُضبَط ما يرفعه المدحُ من التعلّق
        self._bond = 0.0
        #: تصحيحات متتابعة: الإحباط المتراكم أصل الغضب لا التصحيح الواحد
        self._fail_streak = 0
        #: آخر وسم جسدي وصله — به تُعرَف المباغتة: أذًى بعد سكونٍ مباغت
        self._prev_somatic = 0.0
        #: ما أصعده آخرُ حدثٍ (كلامٌ أو حكمٌ أو صوتٌ أو لمسة) — يُقرأ وزناً للذكرى (`impact`) ولا يُحفَظ: حدثٌ مضى
        self._event: dict[str, float] = {}

    # ————— النبضة: ما يشعر به مما وصله —————

    def perceive(self, data: Perceived) -> Feelings:
        intero = data.intero
        self._settle(_safe(data.away_ms, 0), data.soma)
        self._bond = clamp(_safe(data.soma.bond, 0), 0, 1)

        valence = clamp(_safe(data.valence, 0), -1, 1)
        conflict = clamp(_safe(data.conflict, 0), 0, 1)
        novelty = clamp(_safe(data.novelty, 0), 0, 1)

        rises: dict[str, float] = {
            # السعادة: راحةٌ لا حَدَث — يعرف ما أمامه، ويصحب أباه، ولا تعارض عنده.
            # وهذا صحيح نفسياً: الرضا حالة لا نوبة.
            "سعادة": clamp(
                0.35 * max(0.0, valence) + 0.25 * self._love * (1 - conflict), 0, 1
            ),
            # الحزن: خيبة الأمل — أن يسمع ما تجربته به سيّئة، وأن يغيب أبوه.
            "حزن": clamp(
                0.4 * max(0.0, -valence) + 0.3 * _loneliness_of(data.away_ms), 0, 1
            ),
            # الخوف من الكلام: أن يسمع ما تجربته به سيّئة وهو لا يفهمه. أما الخوف
            # من الأذى الجسدي فطريقه أقصر ولا يمرّ هنا — انظر `startled`.
            "خوف": clamp(0.45 * max(0.0, -valence) * conflict, 0, 1),
            # الغضب: «انزعاج أو اعتراض عند إثارة أو إحباط». والإحباط عنده أن يُعاد
            # عليه الشيء نفسه بلا جديد — وهذا ما يقيسه الملل.
            "غضب": clamp(0.35 * _safe(intero.boredom, 0) * (conflict + 0.2), 0, 1),
            "اشمئزاز": 0.0,
            # المفاجأة: «ردّ فعل قصير على أمر غير متوقَّع» — جِدّة الكلام وحيرته فيه.
            "مفاجأة": clamp(0.55 * novelty + 0.3 * conflict * novelty, 0, 1),
        }
        self._embody(rises, data.soma)

        # البيئة: ما عند غيره يُنمّي الرغبة، وغيابُ أبيه يُنمّي الشوق. وكلاهما
        # سياقٌ لا شعور: يُشعَر بهما مركَّبين لا مفردين.
        self._desire = _decay_to(self._desire, KEEP_DESIRE, 0.7 if data.others_have else 0.0)
        self._longing = _decay_to(self._longing, KEEP_LONGING, _loneliness_of(data.away_ms))

        self._step(rises)
        return self._snapshot()

    @staticmethod
    def _embody(rises: dict[str, float], soma: Soma) -> None:
        """جسدُه في تقديره: ما تقرؤه الجزيرةُ يغيّر صعودَ المشاعر — **ولا يصنع صعوداً من لا شيء** إلا دفءَ الأوكسيتوسين.

        - الخفقانُ يشدّ المستثارَ ممّا قدّرته القشرة (`AROUSED`): يضاعف صعوداً قائماً ولا يبدأ خوفاً لا سبب له. ولذلك لا
          حلقةَ تُغذّي نفسها: خوفٌ ← خفقانٌ ← يشدّ الخوفَ **إن تجدّد سببُه** فقط، وإلا خمد الخوفُ بسرعته وجرّ الخفقانَ معه.
        - والأوكسيتوسين يكبح صعودَ الخوف بنسبته ويُدفئ الرضا.
        """
        arousal = clamp(_safe(soma.arousal, 0), 0, 1)
        bond = clamp(_safe(soma.bond, 0), 0, 1)
        if arousal > 0:
            lift = 1 + AROUSAL_TRANSFER * arousal
            for key in AROUSED:
                rises[key] = clamp(rises[key] * lift, 0, 1)
        if bond > 0:
            rises["خوف"] *= 1 - bond
            rises["سعادة"] = clamp(rises["سعادة"] + BOND_WARMTH * bond * (1 - rises["سعادة"]), 0, 1)

    # ————— الطريق القصير: الأذى الجسدي —————
    #
    # لا يمرّ هذا على دورة الكلام ولا ينتظرها. وهذا تشريحٌ لا اختصار: في الدماغ
    # طريقان إلى اللوزة، طويلٌ عبر القشرة يفهم ثم يخاف، وقصيرٌ من المهاد مباشرةً
    # يخاف قبل أن يفهم. ولذلك تقفز من الحبل قبل أن تعرف أنه حبل.
    #
    # وهنا يُفرَّق الخوف من الاشمئزاز، وهما أقرب المشاعر السالبة التباساً:
    # **المباغتة** هي الفرق. أذًى وقع بعد سكون يُخيف، وأذًى مستمرّ يُقزّز ويُولّد
    # الرغبة في الابتعاد لا في الهرب.

    def startled(self, somatic_valence: float, soma: Soma = QUIET_SOMA) -> Feelings:
        """`soma`: جسدُه **قبل** هذا الإحساس. فالإندورفين الذي أفرزه كربٌ سابق يُخمد ألمَ الهزّة الآتية على مستقبِلات μ (تسكينٌ
        بالكرب)، أمّا إندورفينُ هذه الهزّة نفسِها فيُفرَز في ثوانٍ ودقائق، بعد أن يكون الألمُ قد عبر."""
        somatic = clamp(_safe(somatic_valence, 0), -1, 1)
        hurt = max(0.0, -somatic) * (1 - clamp(_safe(soma.relief, 0), 0, 1))
        sudden = hurt > 0.15 and self._prev_somatic > -0.15
        self._prev_somatic = somatic

        rises = _calm()
        if hurt > 0:
            rises["خوف"] = clamp(0.85 * hurt * (1 if sudden else 0.2), 0, 1)
            rises["اشمئزاز"] = clamp(0.8 * hurt * (0.15 if sudden else 1), 0, 1)
        elif somatic > 0.15:
            # الملامسة اللطيفة تُطمئن: أول ما يُسعِد الوليد قبل أن يفهم كلمة
            rises["سعادة"] = clamp(0.5 * somatic, 0, 1)

        # اضمحلال النبضة (`_step`) يصحّ على مشاعرَ تصل مرّةً كل نبضة — وهذا الطريق
        # يصل عشرات المرّات بينها (لمسة، حركة جهاز)، فلو اضمحلّت به المشاعر الستّ
        # كلّها لمحت لمسةٌ عابرة حزناً أقرّه حكمُ الأب قبل قليل. فيقتصر الاضمحلال
        # هنا على المشاعر التي لهذا الطريق رأيٌ فيها فعلاً.
        self._reflex(("خوف", "اشمئزاز", "سعادة"), rises)
        return self._snapshot()

    def heard(self, data: Heard) -> Feelings:
        """ما سمعته أذنه: الطريق البطيء من القشرة السمعية.

        وكانت أذنه معطّلة عن دماغه تماماً: تسمع فتحسب نوع الصوت وعلوّه وطبقته
        وأُلفته، ثم لا يستقبل ذلك فصٌّ واحد. سمعٌ لا يُغيّر شيئاً ليس سمعاً.

        والصوت يفعل عند الطفل ثلاثة: العالي المفاجئ يُفزع، والمألوف يُطمئن (وصوت
        الأمّ أول ما يُهدّئ وليداً)، والغريب يُستغرَب.
        """
        loud = clamp(_safe(data.loudness, 0), 0, 1)
        known = clamp(_safe(data.familiarity, 0), 0, 1)

        rises = _calm()
        if data.harsh and loud > 0.5:
            rises["خوف"] = clamp(0.6 * loud * (1 - known), 0, 1)
            rises["مفاجأة"] = clamp(0.5 * loud, 0, 1)
        elif known > 0.5:
            # المألوف يُطمئن: أول ما يُهدّئ وليداً صوتٌ يعرفه
            rises["سعادة"] = clamp(0.35 * known, 0, 1)
        elif loud > 0.2:
            rises["مفاجأة"] = clamp(0.4 * loud * (1 - known), 0, 1)

        self._step(rises)
        return self._snapshot()

    # ————— حكم الأب: أقوى ما يُحرّك مشاعره —————

    def judged(self, data: Judged) -> Feelings:
        reward = clamp(_safe(data.reward, 0), -1, 1)
        surprise = clamp(abs(_safe(data.dopamine, 0)), 0, 1)
        claimed = data.strategy in HIS_OWN_CLAIM

        if reward < 0:
            self._fail_streak += 1
        else:
            self._fail_streak = 0

        # التعوّد والتحسّس: المثيرُ نفسُه قريباً يصعد بأقلّ، وأوّلُه بعد غيابٍ طويل بأكثر
        strength = self._habituated("مدح" if reward > 0 else "تصحيح")
        praised = max(0.0, reward) * strength
        corrected = max(0.0, -reward) * strength

        # التعلّقُ والحبّ: المدحُ يرفعهما (والأوكسيتوسين يزيد ما يرفعه من التعلّق)، والتصحيحُ الثاني فما بعده يُنزل التعلّقَ
        # قليلاً ولا يمسّ الحبّ — تصحيحٌ واحدٌ ليس جفاءً
        if praised > 0:
            gain = ATTACHMENT_PRAISE * praised * (1 + BOND_ATTACHMENT_GAIN * self._bond)
            self._attachment = clamp(self._attachment + gain * (1 - self._attachment), 0, 1)
            self._love = clamp(self._love + LOVE_PRAISE * praised * (1 - self._love), 0, 1)
        elif corrected > 0 and self._fail_streak >= 2:
            self._attachment = clamp(self._attachment * (1 - ATTACHMENT_CORRECTION * corrected), 0, 1)

        # التفكير: خطؤه خطؤه حين يكون قد جزم بشيء من عنده. أما إن أقرّ بجهله ثم
        # صحّح له أبوه فلا ذنب عليه — وهذا فرقٌ يعرفه الطفل ويجب أن يعرفه.
        self._blame = _decay_to(self._blame, KEEP_BLAME, corrected * (0.85 if claimed else 0.1))
        # ونسبة الإنجاز إليه بالمثل: مدحٌ على جواب من عنده فخر، ومدحٌ على تحيّة لا.
        self._credit = _decay_to(self._credit, KEEP_CREDIT, praised * (0.9 if claimed else 0.15))

        rises: dict[str, float] = {
            "سعادة": clamp(0.85 * praised, 0, 1),
            "حزن": clamp(0.7 * corrected, 0, 1),
            # الخوف من الحكم يحتاج تكراراً: تصحيحٌ واحد لا يُخيف، وتصحيحٌ رابع
            # يُخيف أن يُجيب أصلاً.
            "خوف": clamp(0.3 * corrected * min(1.0, self._fail_streak / 4), 0, 1),
            # الإحباط: أن يُصحَّح مرّةً بعد مرّة. الاعتراض لا يأتي من الخطأ بل من
            # تراكمه.
            "غضب": clamp(0.45 * corrected * min(1.0, (self._fail_streak - 1) / 3), 0, 1),
            "اشمئزاز": 0.0,
            "مفاجأة": clamp(0.8 * surprise, 0, 1),
        }

        self._step(rises)
        return self._snapshot()

    # ————— النوم: يهدّئ ولا يمحو —————

    def on_sleep(self) -> None:
        for key in BASIC_EMOTIONS:
            self._basic[key] *= 0.3
        self._blame *= 0.4
        self._desire *= 0.5
        self._credit *= 0.6
        self._fail_streak = 0

    # ————— الزمن: الصمتُ يُخمد، والتكرارُ يُعوِّد، والغيابُ يُحسِّس —————

    def _settle(self, away_ms: float, soma: Soma) -> None:
        """ما فعله الصمتُ منذ آخر رسالة: كلُّ شعورٍ نحو توازنه بنصف عمره، والتعلّقُ والحبّ نحو توازنهما، والسقفُ بعد صمتٍ طويل.

        الصمتُ ما زاد على `SILENCE_AFTER_MS` من غياب الأب — فالحديثُ الجاري يبقى على خمود الرسالة (`KEEP`)."""
        away = max(0.0, away_ms)
        self._clock += away
        silence = max(0.0, away - SILENCE_AFTER_MS)
        if silence <= 0:
            return
        stress = clamp(_safe(soma.stress, 0), 0, 1)
        for key in BASIC_EMOTIONS:
            half_life = SILENCE_HALF_LIFE_MS[key] * (1 + STRESS_SLOWDOWN * stress if key in NEGATIVE else 1)
            self._basic[key] = clamp(_toward(self._basic[key], EQUILIBRIUM[key], silence, half_life), 0, 1)
        self._blame = _toward(self._blame, 0.0, silence, BLAME_HALF_LIFE_MS)
        self._credit = _toward(self._credit, 0.0, silence, CREDIT_HALF_LIFE_MS)
        self._desire = _toward(self._desire, 0.0, silence, DESIRE_HALF_LIFE_MS)
        self._attachment = _toward(self._attachment, ATTACHMENT_EQUILIBRIUM, silence, ATTACHMENT_HALF_LIFE_MS)
        self._love = _toward(self._love, LOVE_EQUILIBRIUM, silence, LOVE_HALF_LIFE_MS)
        if silence >= CEILING_HOLD_MS:
            for key in BASIC_EMOTIONS:
                self._basic[key] = min(self._basic[key], CEILING)
            self._attachment = min(self._attachment, CEILING)
            self._love = min(self._love, CEILING)
        if away >= SENSITIZE_AFTER_MS:
            self._sensitized = 1 + SENSITIZATION_GAIN * min(1.0, away / (7 * _DAY_MS))

    def _habituated(self, stimulus: str) -> float:
        """قوّةُ هذا المثير الآن: تقلّ بما تراكم منه قريباً (التعوّد)، وتزيد إن كان أوّلَ ما بعد غيابٍ طويل (التحسّس)."""
        level, at = self._habit.get(stimulus, (0.0, self._clock))
        level *= 0.5 ** (max(0.0, self._clock - at) / HABITUATION_HALF_LIFE_MS)
        strength = self._sensitized / (1 + HABITUATION_GAIN * level)
        self._habit[stimulus] = (level + 1.0, self._clock)
        self._sensitized = 1.0
        return strength

    # ————— ما تقرؤه بقية الفصوص —————

    @property
    def feelings(self) -> Feelings:
        return self._snapshot()

    @property
    def impact(self) -> Impact:
        """ما أصعده آخرُ حدث: أشدُّ ما صعد واسمُه، واتجاهُه (الموجبُ ناقصاً السالب). صفرٌ إن لم يُصعِد شيئاً."""
        rises = self._event
        if not rises:
            return QUIET_IMPACT
        name = max(rises, key=lambda key: rises[key])
        peak = clamp(_safe(rises[name], 0), 0, 1)
        if peak <= 0:
            return QUIET_IMPACT
        good = sum(_safe(rises.get(key, 0), 0) for key in POSITIVE_RISES)
        bad = sum(_safe(rises.get(key, 0), 0) for key in NEGATIVE_RISES)
        return Impact(name, _round3(peak), _round3(clamp(good - bad, -1, 1)))

    @property
    def attachment(self) -> float:
        """تعلّقُه بأبيه — حالةٌ مخزّنة لها سببٌ وزمن (لا عدّادُ الألفة)."""
        return self._attachment

    @property
    def love(self) -> float:
        return self._love

    @property
    def temperature_shift(self) -> float:
        """أثر المشاعر في حرارة قراره — أول قناة يؤثّر بها الشعور في السلوك.

        الغاضب يعاند ويجرّب، والمفاجَأ ينفتح، والغيور يتحرّك. والفرِح يلتزم ما
        أرضى أباه، والخائف يتجمّد على المأمون. وهذا هو الفرق السلوكي الذي ضاع حين
        كان الوسم رقماً واحداً: الخوف والغضب كلاهما سالب وأثرهما متعاكس.
        """
        b = self._basic
        envy = self._complex_now()["غيرة"]
        return clamp(
            0.45 * b["غضب"] + 0.3 * b["مفاجأة"] + 0.25 * envy - 0.3 * b["سعادة"] - 0.35 * b["خوف"],
            -0.5,
            0.8,
        )

    @property
    def imprint(self) -> float:
        """كم يُحفَر ما يجري الآن في لوزته.

        ما يُشعِر يُحفَر: تجربة مشحونة تُوسَم أعمق من تجربة باردة، وهذا ثابتٌ في
        كل دماغ — ولذلك تتذكّر يوم خوفك ولا تتذكّر يوماً قبله بيوم.
        """
        peak = max((self._basic[key] for key in BASIC_EMOTIONS), default=0.0)
        return 1 + 1.6 * peak

    def list(self) -> list[EmotionRow]:
        """عرضٌ للأب: كل شعور بشدّته، الأساسي ثم المعقّد."""
        complex_now = self._complex_now()
        return [
            *(EmotionRow(name, _round3(self._basic[name]), False) for name in BASIC_EMOTIONS),
            *(EmotionRow(name, _round3(complex_now[name]), True) for name in COMPLEX_EMOTIONS),
        ]

    # ————— الداخل —————

    def _step(self, rises: dict[str, float]) -> None:
        """خمودٌ ثم صعود نحو السقف: شعورٌ قائم لا يتضاعف بسببٍ يتكرّر، بل يقترب من ١."""
        self._event = {key: rises[key] for key in BASIC_EMOTIONS}
        for key in BASIC_EMOTIONS:
            self._basic[key] = _decay_to(self._basic[key], KEEP[key], rises[key])

    def _reflex(self, keys: Sequence[str], rises: dict[str, float]) -> None:
        """كـ`_step` لكن على مشاعرَ بعينها لا كلّها — انظر التعليق في `startled`."""
        self._event = {key: rises[key] for key in keys}
        for key in keys:
            self._basic[key] = _decay_to(self._basic[key], KEEP[key], rises[key])

    def _complex_now(self) -> dict[str, float]:
        """تركيب المشاعر المعقّدة من الأساسية.

        الوسط الهندسي لا الحسابي: مزيجٌ يشترط اجتماع أطرافه، فإن غاب طرفٌ سقط
        المزيج. حزنٌ بلا خوف ولا غضب ليس ذنباً، وغضبٌ بلا حزن ليس غيرة.
        """
        b = self._basic
        return {
            "فخر": clamp(b["سعادة"] * self._credit, 0, 1),
            "ذنب": clamp(_geometric([b["حزن"], b["خوف"], b["غضب"]]) * self._blame, 0, 1),
            "غيرة": clamp(_geometric([b["غضب"], b["حزن"]]) * self._desire, 0, 1),
            "حنين": clamp(_geometric([self._love, b["حزن"]]) * self._longing, 0, 1),
        }

    def _snapshot(self) -> Feelings:
        complex_now = self._complex_now()

        # المعقّد يُقدَّم على الأساسي إن بلغ عتبته: «الذنب» وصفٌ أصدق من «الحزن»
        # حين تجتمع أسبابه، لأنه يخبر الأب بما لا يخبره الحزن — أنه يلوم نفسه.
        top_basic: Dominant | None = None
        for name in BASIC_EMOTIONS:
            value = self._basic[name]
            if value >= BASIC_FLOOR and (top_basic is None or value > top_basic.intensity):
                top_basic = Dominant(name, _round3(value), False)

        top_complex: Dominant | None = None
        for name in COMPLEX_EMOTIONS:
            value = complex_now[name]
            if value >= COMPLEX_FLOOR and (top_complex is None or value > top_complex.intensity):
                top_complex = Dominant(name, _round3(value), True)

        prefers_complex = top_complex is not None and (
            top_basic is None or top_complex.intensity >= top_basic.intensity * COMPLEX_PREFERENCE
        )
        dominant = top_complex if prefers_complex else top_basic

        # وكان معه `reason_ar` («لمسةٌ لطيفة أراحته»، «يحبّك وقد بَعُد العهد»…): جدولُ أسبابٍ مكتوب يُعرض للأب تحت حكمه وفي
        # «نموّه» وفي أثر النبضة، فحُذف (جرد الوهم ن١٤، 2026-11-03). والأرقامُ وحدها تُعرض.
        return Feelings(
            basic=dict(self._basic),
            complex=complex_now,
            dominant=dominant,
        )

    def save(self) -> EmotionState:
        return {
            "basic": dict(self._basic),
            "blame": self._blame,
            "desire": self._desire,
            "credit": self._credit,
            "longing": self._longing,
            "love": self._love,
            "attachment": self._attachment,
            "fail_streak": self._fail_streak,
            "prev_somatic": self._prev_somatic,
            "clock": self._clock,
            "habit": {k: [level, at] for k, (level, at) in self._habit.items()},
            "sensitized": self._sensitized,
        }

    def load(self, state: EmotionState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            basic = state.get("basic")
            if isinstance(basic, dict):
                for key in BASIC_EMOTIONS:
                    value = basic.get(key)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        if math.isfinite(value):
                            self._basic[key] = clamp(float(value), 0, 1)
            self._blame = _unit(state.get("blame"), self._blame)
            self._desire = _unit(state.get("desire"), self._desire)
            self._credit = _unit(state.get("credit"), self._credit)
            self._longing = _unit(state.get("longing"), self._longing)
            self._love = _unit(state.get("love"), self._love)
            # ودماغٌ حُفظ قبل 2026-10-16 لا تعلّقَ له مخزَّناً: حبُّه المحفوظ كان التعلّقَ نفسَه (نسخةَ الألفة)، فمنه يبدأ،
            # ثم يخمد بالغياب نحو توازنه — لا يُفرَض عليه رقمٌ جديد ولا يُبقى عند سقفٍ صنعه عدّاد
            self._attachment = _unit(state.get("attachment"), self._love)
            clock = state.get("clock")
            if isinstance(clock, (int, float)) and not isinstance(clock, bool) and math.isfinite(clock):
                self._clock = max(0.0, float(clock))
            habit = state.get("habit")
            if isinstance(habit, dict):
                self._habit = {
                    str(k): (max(0.0, float(v[0])), float(v[1]))
                    for k, v in habit.items()
                    if isinstance(v, (list, tuple)) and len(v) == 2
                    and all(isinstance(x, (int, float)) and math.isfinite(x) for x in v)
                }
            sensitized = state.get("sensitized")
            if isinstance(sensitized, (int, float)) and not isinstance(sensitized, bool) and math.isfinite(sensitized):
                self._sensitized = clamp(float(sensitized), 1.0, 1.0 + SENSITIZATION_GAIN)
            streak = pick(state, "fail_streak")
            if isinstance(streak, (int, float)) and math.isfinite(streak):
                self._fail_streak = max(0, int(streak))
            somatic = pick(state, "prev_somatic")
            if isinstance(somatic, (int, float)) and math.isfinite(somatic):
                self._prev_somatic = clamp(float(somatic), -1, 1)
            # و«felt» في دماغٍ قديم عدّادٌ لا يقرؤه أحد (حُذف 2026-10-13): يُتجاهَل
        except Exception:
            # مشاعر عطبة تُترك: يستيقظ هادئاً وهذا أسلم من حالة مخترعة
            return
