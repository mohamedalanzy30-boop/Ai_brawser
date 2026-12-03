"""————— الجهاز الحوفي: اللوزة والوطاء والجزيرة والحزام —————

أربعة أعضاء صغيرة لا تفهم كلاماً ولا تُنتجه، لكنها هي التي تجعل زبير طفلاً لا آلة
تُجيب: تسم تجاربه بالعاطفة، وتولّد فضوله وملله وتعلّقه بأبيه، وتُعلمه بحاله،
وتُخبره متى لا يعرف فيسكت أو يسأل بدل أن يخترع.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple, NotRequired, TypedDict

import numpy as np

from ...motivation.drives import CURIOSITY, Drives
from ..core.compat import pick
from ..core.net import Dense, DenseState, squared_loss_grad
from ..core.tensor import Rng, Vec, clamp, normalized_entropy, vec
from ..core.types import DIMS, STRATEGIES, Interoception
from ..core.will import sense_needs, zubair_drives

if TYPE_CHECKING:
    from ..core.types import ComputePort
    from .emotion import Feelings


def _safe(value: Any, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return fallback


def _approach(current: float, target: float, rate: float) -> float:
    """تقارب نسبي نحو هدف: أنعم من القفز، وأسرع من الجمع الثابت."""
    start = _safe(current, 0)
    return clamp(start + (_safe(target, 0) - start) * clamp(rate, 0, 1), 0, 1)


# ————— اللوزة —————


class AmygdalaState(TypedDict):
    net: DenseState
    #: مستواه المعتاد من الوسم (`appraise`) — اختياريٌّ: دماغٌ حُفظ قبله يبدأ من أوّل ما يرى
    baseline: NotRequired[float]


class Amygdala:
    name = "amygdala"
    ar = "اللوزة"
    role = "تسم المعاني بمدحك وتصحيحك: ما أخطأ فيه يبقى موسوماً فيتحفّظ عنده"

    #: هدف التدريب لا يبلغ الواحد أبداً، وهذا إصلاح عطل حقيقي لا احتراس نظري:
    #: تنشيط tanh يبلغ ±١ في الحدّ فقط، ومشتقه (١ − y²) يصير صفراً هناك. فلمّا
    #: كان الهدف ±١ تشبّع الخرج بعد نحو عشرين اشتراطاً فمات تدرّجه، وصار الوسم
    #: أبدياً: طفل خاف من شيء مرة لا يستطيع أبوه أن يُطمئنه عنه بعدها بحال.
    #: قِسته: بعد ٢٢٥ اشتراطاً سلبياً بقي عند ‎-1.0000‎ ولم يتحرّك مع أربعين مدحاً.
    TARGET_CEILING = 0.9

    #: سرعةُ تعوّد التقييم على مستواه المعتاد: نحو ثلاث نبضاتٍ لنصف المسافة. قِيس ٠٫٠٨ (نصفُها
    #: نحو ثماني نبضات) فبقي الحزنُ ٠٫٧٥ بعد ١٢ نبضةَ هدوءٍ إثرَ خمسة تصحيحات، وبـ٠٫٢ نزل إلى ٠٫٤٨
    #: (وكان ٠٫٨٦ بلا تعوّد). ولا يُسرَّع أكثر: أحكامُ الأب نفسُها لا تمرّ من هنا (تصلُ عبر `judged`)،
    #: فالتعوّدُ لا يُنسي تصحيحاً، بل يُنسي **ميلَ الوسم العامَّ** وحده.
    BASELINE_RATE = 0.2

    __slots__ = ("_baseline", "_grad", "_net", "_seeded", "_target")

    def __init__(self, rng: Rng | None = None) -> None:
        #: مستواه المعتاد من الوسم، وهل بدأ. انظر `appraise`.
        self._baseline = 0.0
        self._seeded = False
        # خرج واحد بـ tanh: القيمة في [-1,1] وهو مدى المكافأة نفسه، فلا حاجة لأي
        # تحويل بين ما يتعلّمه وما يستقبله
        self._net = Dense(DIMS.meaning, 1, "tanh", rng if rng is not None else Rng(0x1A3F))
        # وتُصفَّر أوزانها بعد التهيئة، خلافاً لكل فص آخر.
        #
        # تهيئة Xavier عشوائية، فلوزةٌ لم تُشترَط قط تُخرج وسماً عشوائياً في
        # ‎[-0.6, +0.6]‎: يولد زبير كارهاً لكلمة ومحبّاً لأخرى بلا أن يجرّب أياً
        # منهما. ولم يظهر هذا إلا بعد بناء المشاعر، إذ صار الوسم يُقرأ حزناً
        # وخوفاً فبدا الوليد حزيناً قبل أن يُكلَّم — والصواب أن مَن لا تجربة له
        # لا وسم عنده.
        #
        # والتصفير لا يمنع التعلّم هنا لأن الطبقة واحدة: تدرّج الوزن هو المدخل
        # مضروباً في الخطأ، ولا يصير صفراً إلا بمدخل صفر. (وهذا لا يصلح لشبكة
        # ذات طبقات، إذ تتماثل خلاياها فلا تتفرّق أبداً.)
        self._net.w.fill(0)
        self._grad: Vec = vec(1)
        self._target: Vec = vec(1)

    def valence(self, meaning: Vec, compute: ComputePort | None = None) -> float:
        out = self._net.forward(meaning, compute)
        value = float(out[0]) if out.size else 0.0
        return clamp(value, -1, 1) if math.isfinite(value) else 0.0

    def appraise(self, valence: float) -> float:
        """تقييمُه للمعنى **نسبةً إلى معتاده** لا قيمتَه الخام — تعوّدٌ (habituation).

        وهذا إصلاحُ عطبٍ قِيس على دماغ الجوال: اللوزةُ تُعطي **+٠٫٩٩٨ لكل جملةٍ عادية** (٣٠ من ٣٠، حتى
        «غلط» و«لا»)، لأن متجهات المعنى عنده متشابهةٌ جداً (جيب التمام ٠٫٦٩٥ مقابل ٠٫١٦٩ عند الوليد)
        فتتسرّب المركّبةُ المشتركة إلى كل مدخل. والمشاعرُ كانت تقرأ هذا الرقمَ الخام، فتبقى السعادةُ
        مرفوعةً بلا سبب. والعكس عند الوليد: بعد ١١ تصحيحاً صار الوسمُ سالباً على كل شيء فبقي الحزنُ
        ٠٫٨٦ بعد ١٢ نبضةً هدوء.

        وقاعدتُها: انحرافُ الوسم عن مستواه المعتاد يُشعَر به، والمستوى المقيم لا. وأوزانُ اللوزة لا
        تُمسّ (تعلّمَت من دروس الأب نمطاً لا يُهدَم برقم). وأوّلُ ما يراه يبدأ منه: فدماغٌ حُفظ قبل هذا
        لا يقفز شعورُه عند أوّل فتح.
        """
        v = clamp(valence, -1, 1) if math.isfinite(valence) else 0.0
        if not self._seeded:
            self._baseline = v
            self._seeded = True
            return 0.0
        relative = v - self._baseline
        self._baseline += Amygdala.BASELINE_RATE * relative
        return clamp(relative, -1, 1)

    def condition(self, meaning: Vec, reward: float, lr: float = 0.05) -> None:
        """اشتراط: هذا المعنى اقترن بهذه المكافأة. تكراره يُرسّخ الوسم."""
        if not math.isfinite(reward):
            return
        prediction = self._net.forward(meaning)
        self._target[0] = clamp(reward, -Amygdala.TARGET_CEILING, Amygdala.TARGET_CEILING)
        squared_loss_grad(prediction, self._target, self._grad)
        self._net.backward(self._grad)
        # انحدار بسيط لا Adam، وهو الشقّ الثاني من إصلاح التشبّع: خطوة Adam ثابتة
        # الحجم، فتدفع ما قبل التنشيط بعيداً حتى يتشبّع tanh مهما كان الهدف
        # معتدلاً. والانحدار البسيط خطوته تتناسب مع الخطأ فتهدأ عند الهدف وتبقى
        # قابلة للعكس: وسمٌ يُكتسب بالتجربة يجب أن يُنقض بتجربة.
        self._net.step_plain(lr)

    def save(self) -> AmygdalaState:
        state: AmygdalaState = {"net": self._net.save()}
        if self._seeded:
            state["baseline"] = self._baseline
        return state

    def load(self, state: AmygdalaState | Any) -> None:
        try:
            if isinstance(state, dict) and state.get("net"):
                self._net.load(state["net"])
            baseline = state.get("baseline") if isinstance(state, dict) else None
            if isinstance(baseline, (int, float)) and not isinstance(baseline, bool):
                if math.isfinite(baseline):
                    self._baseline = clamp(float(baseline), -1, 1)
                    self._seeded = True
        except Exception:
            # وسم عاطفي عطب يُترك: يبدأ محايداً
            return


# ————— الوطاء —————


class HypothalamusState(TypedDict):
    intero: dict[str, float]
    companion_ticks: int
    repeats: int


#: أرضية التعلّق: لا يهبط تحتها مهما طال غيابك. الطفل لا ينكر أباه.
ATTACHMENT_FLOOR = 0.25

#: ما يبقى من الملل في النبضة التالية إن لم يتكرّر عليه شيء — نصفُه في نحو ثلاث نبضات.
BOREDOM_KEEP = 0.75


#: أعلى ما يبلغه الفضولُ من الجوع وحده.
#:
#: ودونَ عتبة السؤال بقصد (`Prefrontal` يسأل فوق ٠٫٧): الجوعُ حالٌ مقيمة، ولو
#: بلغ بها الفضولُ عتبةَ السؤال لصار من عرف كثيراً يسأل عن كلّ شيء وإن لم يقف
#: عند شيء — وذاك ضجيجٌ لا فضول. فهو يرفع أرضيّته، ويبقى **الجهلُ الحاضر** هو
#: الذي يبلغ به العتبة: جائعٌ أمامه كلمةٌ لا يعرفها يسأل أسرع من شبعانَ مثله.
HUNGER_LIFT = 0.6


@dataclass(slots=True)
class DriveInput:
    unknown_count: int
    repeated_input: bool
    away_ms: float
    lessons_since_sleep: int
    known_vocab: int
    #: جوعه المعرفي من صفر إلى واحد — يُحسَب في `core/hunger.py` من فجواته.
    #: وصفرٌ افتراضاً كي لا يُكسَر مُنادٍ لا يعرفه.
    hunger: float = 0.0


class Hypothalamus:
    """الوطاء: **نافذةٌ على حاجات الإرادة** (`core/will.py`: `Drives`) لا نظامُ حاجاتٍ ثانٍ (2026-10-13).

    كان يحسب التعبَ والفضولَ بصيغه هو، والإرادةُ تحسبهما بصيغٍ أخرى من الحال نفسها (دروساً/٢٠ مقابل دروساً/٤٠). فصار
    التعبُ والفضولُ يُقاسان في `will.sense_needs` وحدها، ويقرؤهما الوطاء منها؛ وما ليس حاجةً للإرادة يبقى هنا بحاله: التعلّقُ
    (رابطةٌ بأبيه لا حاجة)، والمللُ من تكرار الكلام (غيرُ ملل الإرادة من مرور الزمن بلا جِدّة)، والثقةُ (مقياسُ ما يعرف)،
    واليقظةُ إسقاطٌ للتعب. والخاناتُ الستّ بأسمائها وترتيبها (`INSULA_ORDER`) كما كانت: أوزانُ المهاد والعقد القاعدية متعلَّمةٌ عليها.
    """

    name = "hypothalamus"
    ar = "الوطاء"
    role = "دوافعه: فضول وملل وتعب، وألفةٌ بك تهبط بغيابك ولا تنكرك أبداً"

    __slots__ = ("_companion_ticks", "_drives", "_intero", "_repeats")

    def __init__(self) -> None:
        self._intero = Interoception(
            arousal=1, fatigue=0, curiosity=0.5, familiarity=0.3, boredom=0, confidence=0.1
        )
        self._companion_ticks = 0
        self._repeats = 0
        #: حاجاتٌ بتعريف الإرادة لمن يُنادى بلا إرادة (وحدةً في اختبار) — والدماغُ يمرّر حاجاتِ إرادته نفسها
        self._drives: Drives | None = None

    @property
    def state(self) -> Interoception:
        return self._intero

    def update(self, data: DriveInput, drives: Drives | None = None) -> Interoception:
        unknown = _safe(data.unknown_count, 0)
        away = _safe(data.away_ms, 0)
        since_sleep = _safe(data.lessons_since_sleep, 0)
        vocab = _safe(data.known_vocab, 0)

        self._companion_ticks += 1

        # التعبُ والفضولُ من الجوع: من حاجات الإرادة بتعريفها الواحد (`sense_needs`) — لا صيغةٌ ثانية هنا
        if drives is None:
            if self._drives is None:
                self._drives = zubair_drives()
            drives = self._drives
        fatigue = sense_needs(drives, hunger=_safe(data.hunger, 0), lessons_since_sleep=since_sleep)

        # الفضول من الجهل الحاضر لا من العشوائية: كلمة مجهولة أمامه ترفعه، وجملة
        # كلّها معروفة تُهدئه. لو كان عشوائياً لصار سؤاله ضجيجاً لا تعلّماً.
        curiosity_target = 0.15 if unknown == 0 else clamp(0.35 + 0.2 * unknown, 0, 1)
        # وله أرضيّةٌ من جوعه — حاجةُ الفضول في الإرادة: **الجهلُ الغائب** يرفع فضوله كما يرفعه الحاضر.
        # فمن تعلّم مئةَ حقيقةٍ صارت عنده ألفاظٌ يقولها ولا يعرف ما هي، وذاك
        # جهلٌ مقيمٌ فيه لا في جملةِ أبيه — وهو الذي يجعله يجوع كلّما عرف أكثر.
        curiosity_target = max(curiosity_target, HUNGER_LIFT * drives.need(CURIOSITY))
        self._intero.curiosity = _approach(self._intero.curiosity, curiosity_target, 0.5)

        # الملل من تكرارك أنت: الطفل يملّ من إعادة الشيء نفسه، والملل يدفعه
        # للتجريب (يرفع حرارة قراره) فيخرج من العادة.
        if data.repeated_input:
            self._repeats += 1
        else:
            self._repeats = 0
        # يخمد تدريجياً ولا يُصفَّر بجملةٍ جديدة. قِيس: بعد ثماني مرّاتٍ كان أوّلُ سؤالٍ مختلف («كيفك؟»)
        # يُصفّره فوراً، فلا يستطيع أبداً أن يقول «زهقان» حين يُسأل عن حاله — وهو الموضعُ الوحيد
        # الذي يُقال فيه. والغضبُ الناشئ عنه كان أصلاً يبقى بعده، فانفصل أحدُهما عن الآخر.
        target = clamp(1 - 1 / (1 + self._repeats * 0.6), 0, 1)
        self._intero.boredom = clamp(max(target, self._intero.boredom * BOREDOM_KEEP), 0, 1)

        # التعب من التعلّم بلا تثبيت: حاجةُ النوم في الإرادة (أربعون درساً بلا نوم تعبٌ تامّ — `SLEEP_AFTER_LESSONS`).
        # ليس تعباً حقيقياً بل مؤشّر على ذكريات كثيرة لم تُثبَّت بعد.
        self._intero.fatigue = fatigue

        # الألفةُ ترتفع بطول الصحبة ويهبط بها الغياب — يوم غياب يخفضها بمقدار محسوس، لكنها لا تهبط تحت الأرضية أبداً.
        # وهي عدّادٌ بقصد لا شعور: تُحسب من جديد كلَّ رسالة (عددُ الرسائل وطولُ الغياب الحاضر)، والتعلّقُ والحبّ حالتان
        # لهما سببٌ وزمنٌ في فصّ المشاعر (2026-10-16، المرحلة ٣). وقرّاؤها كما كانوا بالأرقام نفسها: المهاد والعقد القاعدية
        # (تعلّمتا على هذا البُعد) والجبهي (طلبُ القرب حين تقلّ)
        days = away / (24 * 60 * 60 * 1000)
        grown = clamp(0.3 + self._companion_ticks / 400, 0, 1)
        decayed = grown * math.exp(-days / 30) if days > 0 else grown
        self._intero.familiarity = clamp(max(ATTACHMENT_FLOOR, decayed), 0, 1)

        # الثقة من حجم ما يعرف: وليد بلا مفردات لا يثق بكلامه، ومن عرف مئات
        # الكلمات يجيب بثقة. تشبّع لوغاريتمي فلا تصل واحداً أبداً.
        #
        # القصر على الصفر قبل اللوغاريتم لا بعده: `log10` لعدد سالب يعطي NaN،
        # ولو مرّ إلى الثقة لأفسد كل قرار بعده في الدماغ.
        self._intero.confidence = clamp(math.log10(1 + max(0.0, vocab)) / 3, 0, 0.95)

        # اليقظة يملكها جذع الدماغ، والوطاء يستهلكها قليلاً بالتعب
        self._intero.arousal = clamp(1 - 0.4 * self._intero.fatigue, 0.2, 1)

        return self._intero

    def on_sleep(self) -> None:
        self._intero.fatigue = 0
        self._intero.arousal = 1
        self._intero.boredom = 0
        self._repeats = 0

    def save(self) -> HypothalamusState:
        return {
            "intero": {
                "arousal": self._intero.arousal,
                "fatigue": self._intero.fatigue,
                "curiosity": self._intero.curiosity,
                "familiarity": self._intero.familiarity,
                "boredom": self._intero.boredom,
                "confidence": self._intero.confidence,
            },
            "companion_ticks": self._companion_ticks,
            "repeats": self._repeats,
        }

    def load(self, state: HypothalamusState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            intero = state.get("intero")
            if isinstance(intero, dict):
                for key in INSULA_ORDER:
                    # ودماغٌ حُفظ قبل 2026-10-16 سمّى الألفةَ «تعلّقاً»
                    value = intero.get(key, intero.get("attachment") if key == "familiarity" else None)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        if math.isfinite(value):
                            setattr(self._intero, key, clamp(float(value), 0, 1))
            ticks = pick(state, "companion_ticks")
            if isinstance(ticks, (int, float)) and math.isfinite(ticks):
                self._companion_ticks = max(0, int(ticks))
            repeats = state.get("repeats")
            if isinstance(repeats, (int, float)) and math.isfinite(repeats):
                self._repeats = max(0, int(repeats))
        except Exception:
            # دوافع عطبة تُترك على حالها الابتدائية
            return


# ————— الجزيرة —————


class MoodState(TypedDict):
    valence: float
    praised: float
    corrected: float
    at: float
    gap_ms: float
    gap_told: bool


class InsulaState(TypedDict, total=False):
    #: عدّادُ تناوب عبارات «كيفك؟» المحذوفة (2026-10-18) — يُقرأ من دماغٍ قديم ويُتجاهَل
    asked: int
    #: اختياري: دماغٌ محفوظ قبل المزاج لا يحمله فيُفتح على مزاجٍ محايد
    mood: MoodState


#: نصفُ عمر المزاج بالمللي ثانية: بعد هذه المدة بلا أحداثٍ يعود نصفُ ما تراكم إلى
#: الحياد. مزاجٌ لا يتلاشى يصير طبعاً لا حالاً، وطفلٌ لا يبقى منزعجاً منك أسبوعاً
#: على كلمة.
MOOD_HALF_LIFE_MS = 12 * 60 * 60 * 1000
#: ما تُحرّكه النبضةُ الواحدة من الفارق بين مزاجه وما يشعر به الآن. صغيرٌ بقصد:
#: المزاج يتراكم بعدّة نبضاتٍ متّسقة لا بنبضةٍ واحدة.
MOOD_STEP = 0.12
#: وحكمُ أبيه أثقلُ في سبب مزاجه من نبضة كلام.
VERDICT_STEP = 0.25
#: ما يبقى من السبب المعاكس حين يأتي حكمٌ في اتجاهٍ آخر
VERDICT_CARRY = 0.7
#: أدنى شدّةٍ يُسجَّل بها المزاجُ في أثر النبضة (سجلٌّ للمطوّر لا كلام)
MOOD_TELL = 0.25
#: غيابٌ أقلّ من هذا استكمالُ جلسةٍ لا غياب.
GAP_TELL_MS = 12 * 60 * 60 * 1000


class Mood:
    """مزاجه: ما تراكم من مشاعره وأحكامك، لا ما يشعر به الآن.

    والحالُ اللحظية (التعب والملل والفضول) تقيسها الدوافع في الوطاء وتُقال كما هي.
    أمّا هذا فبطيء: **متوسّطٌ متحرّك** لما شعر به، يتحرّك خطوةً صغيرة في كل نبضة
    ويتلاشى نحو الحياد بالوقت الحقيقي. فمن أثنى عليه مراراً يبقى مرتاحاً بعد أن
    يسكت، ومن صحّحه مراراً يبقى مضطرباً حتى يمرّ عليه وقت.

    وكل ما يقوله من مزاجه له رقمٌ يسنده هنا: القيمة العامة `valence`، وسبباها
    المسجَّلان `praised` و`corrected` (أحكامك بعينها لا تخمين)، وغيابُك الذي قاسه.
    وبلا رقمٍ فوق العتبة لا يُقال شيء — فراغٌ أفضل من ادّعاء.
    """

    __slots__ = ("corrected", "gap_ms", "gap_told", "last_at", "praised", "valence")

    def __init__(self) -> None:
        #: من ‎-1 (منزعج) إلى ‎+1 (مرتاح)، والصفر حياد. الوليد بلا مشاعر محايد.
        self.valence = 0.0
        #: رضاك عن جواباته وتصحيحُك إياه، متوسّطاتٌ متلاشية من صفر إلى واحد
        self.praised = 0.0
        self.corrected = 0.0
        self.last_at = 0.0
        #: آخر غيابٍ طويلٍ قاسه، وهل قاله لك فلا يكرّره
        self.gap_ms = 0.0
        self.gap_told = True

    def _fade(self, at: float) -> None:
        moment = _safe(at, 0)
        if self.last_at > 0 and moment > self.last_at:
            keep = 0.5 ** ((moment - self.last_at) / MOOD_HALF_LIFE_MS)
            self.valence *= keep
            self.praised *= keep
            self.corrected *= keep
        if moment > self.last_at:
            self.last_at = moment

    def observe(self, at: float, feelings: Feelings, away_ms: float = 0.0) -> None:
        """نبضةٌ شعر فيها بشيء: تحرّك المزاج خطوةً نحوه."""
        self._fade(at)
        basic, complex_ = feelings.basic, feelings.complex
        good = max(_safe(basic.get("سعادة"), 0), _safe(complex_.get("فخر"), 0))
        bad = max(
            _safe(basic.get("حزن"), 0),
            _safe(basic.get("خوف"), 0),
            _safe(basic.get("غضب"), 0),
            _safe(complex_.get("ذنب"), 0),
        )
        sample = clamp(good - bad, -1, 1)
        self.valence = clamp(self.valence + MOOD_STEP * (sample - self.valence), -1, 1)
        # `_safe` يردّ اللانهاية صفراً: وليدٌ لم يرَ أباه قطّ لا يشتاق إلى أحد
        away = _safe(away_ms, 0)
        if away >= GAP_TELL_MS:
            self.gap_ms = away
            self.gap_told = False

    def verdict(self, at: float, reward: float) -> None:
        """حكمُ أبيه: رضاً أو تصحيحاً، وهو **سببُ** المزاج المسجَّل."""
        self._fade(at)
        value = _safe(reward, 0)
        # وحكمٌ جديد يُضعف ما عارضه: من رضي الآن لا يُنسَب مزاجه إلى تصحيحٍ قديم،
        # ولا يقول زبير «لأنك رضيت» وآخر ما سمعه تصحيح.
        if value > 0:
            self.praised = clamp(self.praised + VERDICT_STEP * (1 - self.praised), 0, 1)
            self.corrected *= VERDICT_CARRY
        elif value < 0:
            self.corrected = clamp(self.corrected + VERDICT_STEP * (1 - self.corrected), 0, 1)
            self.praised *= VERDICT_CARRY

    def on_sleep(self) -> None:
        """النوم يهدّئ المزاج ولا يمحوه: يستيقظ أهدأ لا محايداً."""
        self.valence *= 0.5
        self.praised *= 0.5
        self.corrected *= 0.5

    def save(self) -> MoodState:
        return {
            "valence": self.valence,
            "praised": self.praised,
            "corrected": self.corrected,
            "at": self.last_at,
            "gap_ms": self.gap_ms,
            "gap_told": self.gap_told,
        }

    def load(self, state: MoodState | Any) -> None:
        if not isinstance(state, dict):
            return
        self.valence = clamp(_safe(state.get("valence"), 0), -1, 1)
        self.praised = clamp(_safe(state.get("praised"), 0), 0, 1)
        self.corrected = clamp(_safe(state.get("corrected"), 0), 0, 1)
        self.last_at = max(0.0, _safe(state.get("at"), 0))
        self.gap_ms = max(0.0, _safe(state.get("gap_ms"), 0))
        told = state.get("gap_told")
        self.gap_told = told if isinstance(told, bool) else True


# ————— ولا جوابَ مكتوباً عن حاله (2026-10-18، مبدأ «لا تمثيل، فقط آليات») —————
#
# كان هنا `Insula.how_am_i` وقوائمُ عباراته: «تعبان شوي»، «نعسان»، «زهقان شوي»، «قلبي عم يدقّ بسرعة»، «منيح، الحمدلله»، «مبسوط»،
# «مضايق شوي»، «لأنك صحّحتلي…»، «غبت عني {n} أيام» — تُختار بعتبات (`STATE_TELL` ٠٫٥، `MOOD_TELL` ٠٫٢٥، `CAUSE_TELL` ٠٫٣). قوائمُ
# عباراتٍ عاطفية وجسدية تُختار بالحالة، فحُذفت، ويقول مالكُ «حال» فراغَه. والحالُ نفسُها باقيةٌ أرقاماً بقوانينها: الدوافعُ في
# الوطاء، والمزاجُ (`Mood`) يتراكم ويتلاشى، والجسدُ في جهازه العصبي — تعمل في قراره وتُعرَض في الأثر وفي «دماغه».


#: ترتيب أبعاد متجه الحالة الداخلية. معلن وثابت لأن أوزان العُقد القاعدية تتعلّم
#: عليه: تغييره بعد أن يتعلّم زبير يُفسد كل ما تعلّمه.
INSULA_ORDER: tuple[str, ...] = (
    "arousal",
    "fatigue",
    "curiosity",
    "familiarity",
    "boredom",
    "confidence",
)


class Insula:
    name = "insula"
    ar = "الجزيرة"
    role = "يقرأ حاله من داخله: تعبَه ونعاسه وملله وفضوله ومزاجه المتراكم — أرقاماً تعمل في قراره"

    __slots__ = ("_buffer", "mood")

    def __init__(self) -> None:
        self._buffer: Vec = vec(len(INSULA_ORDER))
        self.mood = Mood()

    def encode(self, intero: Interoception) -> Vec:
        for i, key in enumerate(INSULA_ORDER):
            self._buffer[i] = clamp(_safe(getattr(intero, key, 0), 0), 0, 1)
        return self._buffer

    def on_sleep(self) -> None:
        self.mood.on_sleep()

    def save(self) -> InsulaState:
        return {"mood": self.mood.save()}

    def load(self, state: InsulaState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            # و«said» و«asked» في دماغٍ قديم سجلُّ شكوى `express` وعدّادُ عبارات «كيفك؟» المحذوفين: يُتجاهَلان
            # وغيابُ المفتاح (دماغٌ محفوظ قبل المزاج) يُبقي المزاج محايداً
            self.mood.load(state.get("mood"))
        except Exception:
            # لا شيء يُفقد إن ضاع سجل شكواه
            return


# ————— الحزام الحوفي —————


class CingulateState(TypedDict):
    #: شبكةُ تنبّؤه بخطئه، وعددُ أحكام أبيه التي تعلّمت منها. تغيبان في دماغٍ
    #: حُفظ قبلها فيبدأ من أوزان المصمّم — وهي نفسُ ما كان يحسبه.
    net: NotRequired[DenseState]
    lessons: NotRequired[int]


@dataclass(slots=True)
class ConflictInput:
    intent_probs: Vec | None
    recall_score: float
    fact_confidence: float
    valence: float


class Conflict(NamedTuple):
    level: float
    reason: str
    #: الإشارات الأربع التي قيس منها — تُحفَظ مع النبضة كي يتعلّم منها حين يحكم أبوه
    signals: Vec | None = None


#: أوزانُ المصمّم: نقطةُ بدء الشبكة لا قيمتُها الدائمة. ٠٫٤٠ إنتروبيا القصد،
#: ٠٫٣٠ ضعف الاستدعاء، ٠٫٢٠ ضعف ثقة الحقيقة، ٠٫١٠ سلبية الوسم. والوزن الأكبر
#: للفهم لأن من لم يفهم السؤال لا ينفعه أن يملك جواباً.
CONFLICT_PRIOR = (0.4, 0.3, 0.2, 0.1)

CONFLICT_REASONS = (
    "لم يفهم ماذا تريد منه",
    "لم يجد في ذكرياته شبيهاً",
    "لا يثق بما يعرفه عن هذا",
    "تجربته السابقة بهذا كانت خطأ",
)

#: معدّل تعلّم الحزام من حكم أبيه. انحدارٌ بسيط لا Adam، لعلّة اللوزة نفسها:
#: هدفه احتمالٌ يقترب منه ولا يعبره، وخطوة Adam ثابتة الحجم فتتأرجح حوله.
#: وصغيرٌ بقصد: حكمٌ واحد يزيح الوزن بنحو ٠٫٠١ لا أكثر، فلا يتعلّم من مدحٍ
#: عابر أن يثق بكل شيء.
CINGULATE_LR = 0.05


class Cingulate:
    """الحزام الحوفي: شبكةٌ تتنبّأ بخطئه قبل أن يقع.

    كان التعارض مجموعاً ثابتاً بأوزانٍ كتبها المصمّم، فلا يتعلّم زبير أبداً أيَّ
    شكوكه يصدق: قد يكون ضعفُ الاستدعاء عنده لا يعني شيئاً، والوسمُ السالب
    أصدقَ نذير — ولا يعرف. فصار التعارض طبقةً خطيّة (٤ ← ١) تبدأ من أوزان المصمّم
    بعينها، فالوليد يقيس تعارضه كما كان حرفاً بحرف، ثم **يتعلّم من حكم أبيه**:
    التصحيح يقول «كان هنا خطأ» فهدفه ١، والمدح يقول «لم يكن» فهدفه ٠. فيصير
    التعارض مع الأيام تقديراً مُتعلَّماً لاحتمال أن يُخطئ — وهو ما يقرؤه الخرج
    ثقةً (`1 − التعارض`) وتقرؤه المشاعر والعقد القاعدية.

    والأوزان لا تهبط تحت الصفر: لا شكَّ يُنقِص التعارض. فالتعلّم يعيد توزيع
    الثقة بين الإشارات الأربع ولا يقلب معنى إحداها.
    """

    name = "cingulate"
    ar = "الحزام الحوفي"
    role = "يقيس تعارضَ ما يعرفه بما سُئل عنه، ويتعلّم من حكمك أيَّ شكوكه يصدق، وبه يقول «لا أعرف» بدل أن يخترع"

    __slots__ = ("_grad", "_lessons", "_net", "_target")

    def __init__(self, rng: Rng | None = None) -> None:
        self._net = Dense(len(CONFLICT_PRIOR), 1, "none", rng if rng is not None else Rng(0xAC6C))
        self._reset_prior()
        self._lessons = 0
        self._grad: Vec = vec(1)
        self._target: Vec = vec(1)

    def _reset_prior(self) -> None:
        self._net.w[:] = CONFLICT_PRIOR
        self._net.b.fill(0)

    @staticmethod
    def signals(data: ConflictInput) -> Vec:
        """الإشارات الأربع، كلٌّ في [0, 1]: الأعلى شكٌّ أكبر."""
        probs = data.intent_probs
        x = vec(len(CONFLICT_PRIOR))
        x[0] = normalized_entropy(probs) if probs is not None and probs.size else 1.0
        x[1] = 1 - clamp(_safe(data.recall_score, 0), 0, 1)
        x[2] = 1 - clamp(_safe(data.fact_confidence, 0), 0, 1)
        x[3] = clamp(-_safe(data.valence, 0), 0, 1)
        return x

    def conflict(self, data: ConflictInput) -> Conflict:
        """التعارض: ما تتنبّأ به الشبكة من الإشارات الأربع، في [0, 1].

        وسببُه المعلَن أكبرُ الإشارات **بوزنها المتعلَّم** لا بوزن المصمّم: إن
        تعلّم أن ضعف الاستدعاء لا يُنذر بشيء، كفّ عن تسميته سبباً.
        """
        x = self.signals(data)
        out = self._net.forward(x)
        raw = float(out[0]) if out.size else 0.0
        level = clamp(raw, 0, 1) if math.isfinite(raw) else 1.0

        parts = self._net.w[: x.size] * x
        strongest = int(np.argmax(parts)) if float(parts.max()) > 0 else 0

        return Conflict(level, CONFLICT_REASONS[strongest], x)

    def learn(self, signals: Vec | None, reward: float, lr: float = CINGULATE_LR) -> float:
        """حكمُ أبيه على جوابٍ قاس تعارضَه من هذه الإشارات. يُعيد الخسارة.

        المدح (+١) هدفُه تعارضٌ صفر، والتصحيح (−١) هدفُه تعارضٌ تامّ، وما بينهما
        بالنسبة. وإشاراتٌ غائبة أو عطبة لا يُتعلَّم منها: لا يُحكَم على غير ما قيس.
        """
        if signals is None or signals.size != len(CONFLICT_PRIOR) or not math.isfinite(reward):
            return 0.0
        if not np.all(np.isfinite(signals)):
            return 0.0
        prediction = self._net.forward(signals)
        self._target[0] = clamp((1 - clamp(reward, -1, 1)) / 2, 0, 1)
        loss = squared_loss_grad(prediction, self._target, self._grad)
        self._net.backward(self._grad)
        self._net.step_plain(lr)
        # لا شكَّ يُنقِص التعارض: الوزن السالب يقلب معنى الإشارة
        np.maximum(self._net.w, 0, out=self._net.w)
        self._lessons += 1
        return loss

    @property
    def weights(self) -> tuple[float, ...]:
        """أوزانه الحاليّة بترتيب `CONFLICT_REASONS` — تُعرَض للأب ليرى ما تعلّمه."""
        return tuple(float(w) for w in self._net.w[: len(CONFLICT_PRIOR)])

    @property
    def lesson_count(self) -> int:
        return self._lessons

    def save(self) -> CingulateState:
        return {"net": self._net.save(), "lessons": self._lessons}

    def load(self, state: CingulateState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            # و«peak» في دماغٍ قديم ذروةٌ كانت تُكتب ولا يقرؤها أحد (حُذفت 2026-10-13): يُتجاهَل
            if state.get("net"):
                self._net.load(state["net"])
                # وزنٌ سالب لا يصل من حالة سليمة، فإن وصل فالحالة عطبة: يعود إلى المصمّم
                if np.any(self._net.w < 0):
                    self._reset_prior()
            lessons = state.get("lessons")
            if isinstance(lessons, (int, float)) and not isinstance(lessons, bool):
                if math.isfinite(lessons):
                    self._lessons = max(0, int(lessons))
        except Exception:
            return


# ————— نواة المتكأ —————
#
# في الدماغ الحقيقي تقع في قلب الجهاز الحوفي وهي المستقبِل الرئيسي للدوبامين من
# المنطقة البطنية القناةية (VTA). وهي التي تترجم «فوجئتُ بمدح» إلى إشارة تعلّم
# قوية، و«توقّعتُ مدحاً فجاء تصحيح» إلى إشارة مراجعة.
#
# ووظيفتها هنا ليست محاكاة الدوبامين الجزيئي، بل حساب خطأ التنبّؤ بالمكافأة:
# الفرق بين ما توقّعه وما نال من أبيه فعلاً. هذا الفرق هو ما يُعلَّم به — لا
# المدح نفسه ولا التصحيح نفسه.
#
# ————— و«ما توقّعه» صار شبكةً ناقدة لا وسمَ اللوزة وحده —————
#
# كان التوقّع وسمَ اللوزة للمعنى، والمعنى وحده لا يعرف **ماذا فعل** زبير به:
# جوابٌ من ذاكرته عن القطة وإقرارٌ بجهله عنها معنيان متقاربان وحكمان متباعدان.
# فصار التوقّع ناقداً (critic) بالمعنى المعروف في التعلّم المعزَّز: طبقةٌ خطيّة
# دخلُها وسمُ اللوزة وتعارضُ الحزام وهل فُرضت الاستراتيجية وأيُّها اختير،
# وخرجُها المكافأة المتوقَّعة. وتولد بوزنٍ واحد على الوسم وأصفارٍ في غيره —
# فتوقّعُ الوليد هو وسمُ اللوزة بعينه، كما كان — ثم تتعلّم من كل حكمٍ ما يُتوقَّع
# لكل فعلٍ في كل حال.


#: دخل الناقد: الوسم، والتعارض، والفرض، ثم واحدٌ لكل استراتيجية.
ACCUMBENS_IN = 3 + len(STRATEGIES)

#: انحدارٌ بسيط لا Adam، لعلّة اللوزة نفسها: التوقّع يقترب من المكافأة ولا يعبرها.
ACCUMBENS_LR = 0.05


class NucleusAccumbensState(TypedDict):
    #: الناقد وعددُ ما تعلّم منه — يغيبان في دماغٍ حُفظ قبله فيبدأ من وسم اللوزة
    critic: NotRequired[DenseState]
    lessons: NotRequired[int]


class NucleusAccumbens:
    name = "nucleusAccumbens"
    ar = "نواة المتكأ"
    role = "يتعلّم ما يتوقّعه من حكم أبيه لكل فعلٍ في كل حال، ويحسب مفاجأته — أصل إشارة الدوبامين"

    __slots__ = ("_critic", "_grad", "_lessons", "_target")

    def __init__(self, rng: Rng | None = None) -> None:
        self._critic = Dense(ACCUMBENS_IN, 1, "none", rng if rng is not None else Rng(0xACC0))
        self._reset_prior()
        self._lessons = 0
        self._grad: Vec = vec(1)
        self._target: Vec = vec(1)

    def _reset_prior(self) -> None:
        """الوليد يتوقّع ما توقّعته اللوزة ولا شيء غيره."""
        self._critic.w.fill(0)
        self._critic.w[0] = 1
        self._critic.b.fill(0)

    @staticmethod
    def context(valence: float, conflict: float, forced: bool, strategy: str) -> Vec:
        """حالُ الحكم كما يراه الناقد: ما وسمته اللوزة، وكم تعارض، وماذا فعل."""
        x = vec(ACCUMBENS_IN)
        x[0] = clamp(_safe(valence, 0), -1, 1)
        x[1] = clamp(_safe(conflict, 0), 0, 1)
        x[2] = 1 if forced else 0
        if strategy in STRATEGIES:
            x[3 + STRATEGIES.index(strategy)] = 1
        return x

    def predict(self, context: Vec) -> float:
        """المكافأة التي يتوقّعها في هذا الحال، في [−1, 1]."""
        if context.size != ACCUMBENS_IN or not np.all(np.isfinite(context)):
            return 0.0
        out = self._critic.forward(context)
        value = float(out[0]) if out.size else 0.0
        return clamp(value, -1, 1) if math.isfinite(value) else 0.0

    def rpe(self, actual: float, predicted: float) -> float:
        """خطأ التنبّؤ بالمكافأة (RPE).

        - كبير موجب: فاجأه أبوه بمدحٍ لم يتوقّعه → تعلّم قوي
        - كبير سالب: توقّع إيجاباً فجاء تصحيح → تراجع قوي
        - قريب من صفر: حكمٌ متوقَّع → إشارة ضعيفة

        وهذا هو الفرق بين العُقد القاعدية والنواة: القاعدية تتعلّم أيَّ الأفعال
        تختار، والنواة تتعلّم ما يُتوقَّع بعد أن اختير وتقيس مفاجأته.
        """
        a = _safe(actual, 0)
        p = clamp(_safe(predicted, 0), -1, 1)
        return clamp(a - p, -2, 2)

    def learn(self, context: Vec, actual: float, lr: float = ACCUMBENS_LR) -> float:
        """ما نال في هذا الحال: يقترب توقّعُه منه. يُعيد الخسارة."""
        if context.size != ACCUMBENS_IN or not np.all(np.isfinite(context)):
            return 0.0
        if not math.isfinite(actual):
            return 0.0
        prediction = self._critic.forward(context)
        self._target[0] = clamp(actual, -1, 1)
        loss = squared_loss_grad(prediction, self._target, self._grad)
        self._critic.backward(self._grad)
        self._critic.step_plain(lr)
        self._lessons += 1
        return loss

    @property
    def lesson_count(self) -> int:
        return self._lessons

    def save(self) -> NucleusAccumbensState:
        return {"critic": self._critic.save(), "lessons": self._lessons}

    def load(self, state: NucleusAccumbensState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            # و«baseline/count» في دماغٍ قديم متوسطٌ متدحرجٌ كان يُحدَّث ولا يقرؤه قرار — الناقدُ المتعلَّم
            # يتوقّع الحكمَ بحاله (حُذف 2026-10-13): يُتجاهَلان
            if state.get("critic"):
                self._critic.load(state["critic"])
            lessons = state.get("lessons")
            if isinstance(lessons, (int, float)) and not isinstance(lessons, bool):
                if math.isfinite(lessons):
                    self._lessons = max(0, int(lessons))
        except Exception:
            # بدايةٌ بلا توقّع: حال الوليد قبل أي حكم
            return


__all__ = [
    "ATTACHMENT_FLOOR",
    "INSULA_ORDER",
    "Amygdala",
    "Cingulate",
    "Conflict",
    "ConflictInput",
    "DriveInput",
    "Hypothalamus",
    "Insula",
    "NucleusAccumbens",
]
