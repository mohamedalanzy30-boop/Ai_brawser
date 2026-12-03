"""————— المهاد: بوابة الانتباه —————

المهاد في الدماغ الحقيقي ليس مفكّراً بل حاجب: كل ما يصل القشرة يمرّ عليه أولاً،
وهو يقرّر ما يُرفع وما يُخفَض. هذا الفص يفعل الشيء نفسه على مستوى الكلمة: يُخرج
وزناً لكل كلمة في جملتك، ثم يُجمِّع تمثيلاتها متوسطاً موزوناً بتلك الأوزان.
فالكلمة التي أُغلقت عليها البوابة تصل الفص الصدغي باهتةً، والتي فُتحت تصل ثقيلة.

البوابة تنظر إلى أمرين معاً: تمثيل الكلمة نفسها، وحالة زبير الداخلية في تلك
اللحظة. هذا هو معنى أن يكون الانتباه حالةً لا خاصيةً ثابتة: الكلمة الواحدة تستحقّ
انتباهاً مختلفاً حين يكون فَضولاً عنها وحين يكون متعباً منها.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, NotRequired, TypedDict

import numpy as np

from ..core.attention import AttentionState, SelfAttention
from ..core.compat import pick
from ..core.net import Dense, DenseState
from ..core.spiking import LifLayer, LifState
from ..core.tensor import Rng, Vec, checked_vec, clamp, vec
from ..core.types import DIMS

if TYPE_CHECKING:
    from ..core.text import Percept
    from ..core.types import ComputePort, Interoception

#: أبعاد الحالة الداخلية الداخلة في قرار البوابة: يقظة، تعب، فضول، تعلّق، ملل، ثقة.
INTERO_DIMS = 6
GATE_IN = DIMS.word + INTERO_DIMS

#: انحياز موجب في `b` عند الميلاد. السبب ليس تجميلاً: لو بدأت البوابة عند نصف أو
#: أقل لكانت أوزان أول الكلمات ضئيلة، فوصل الفص الصدغي معنىً باهتاً، فلم يتعلّم
#: منه شيئاً، فلم تصل مكافأة تفتح البوابة — حلقة مغلقة. وليدٌ يُغلق انتباهه لا
#: يتعلّم شيئاً أبداً، فنبدأ مفتوحين ونترك حكم الأب يُضيّق لا يُوسّع.
#: sigmoid(1) ≈ ٠٫٧٣ قبل أي درس.
OPEN_AT_BIRTH = 1.0

#: دون هذا المجموع تُعتبر البوابة مغلقة تماماً، فالقسمة عليه لا معنى لها.
GATE_EPS = 1e-8

# ————— طرفا البوابة —————
#
# كلمة بلغت طرفها في اتجاه المكافأة لا يبقى فيها ما يُتعلَّم: sigmoid لا يعبر
# الصفر ولا الواحد. والدفع بعد ذلك ليس عبثاً محتملاً بل ضرر مؤكَّد، لسببين
# مجتمعين: Adam يُعاير خطوته بحجم التدرّج لا بقيمته، فتدرّج متلاشٍ عند التشبّع
# يُنتج خطوة كاملة لا خطوة ضئيلة؛ والانحياز `b` مشترك بين الكلمات كلها، فخطوة
# تُدفَع من كلمة مُشبَعة تهدم انتباه كلمات أخرى معها. ولذلك تُستثنى الكلمة
# المُشبَعة من التعزيز — كما أن المشبك العصبي لا يُثبَّط تحت الصفر.
SATURATED_LOW = 0.02
SATURATED_HIGH = 0.98

# ————— برج التوزيع: ترشيح مجاري الحواسّ —————
#
# المهاد تشريحياً ليس بوابةَ كلماتٍ بل **محطّة كل الحواسّ**: كل ما يصل من العين
# والأذن والجلد يمرّ به أولاً، فيفرز المهمّ ويوجّه كل نوع إلى قشرته المختصّة.
# (والشمّ وحده يستثنى فيصل القشرة مباشرة — ولا شمّ في جوال أصلاً.)
#
# وهو يفرز بالبروز لا بالمحتوى: لا يعرف ما في الصورة ولا ما في الصوت، بل يعرف
# «هذا المجرى فيه شيء يستحقّ» فيمرّره. ولذلك يأخذ هنا أرقام بروز مجرّدة لا
# إدراكات — فيبقى مستقلاً عن القشور التي تُغذّيه، كما هو في الدماغ.

#: المجريان اللذان يُبوَّبان هنا: ما يراه وما يسمعه — وكلاهما يبلغ قراراً (تعرّفُ العين وتعليمُها، ووقعُ الصوت على مشاعره).
#: وكانت هنا خليّتان أُخريان حتى 2026-10-13: للكلام (تمرّ دائماً بامتيازها ولا يقرأ مرورَها أحد) وللجسد (يصل الجسدُ
#: مشاعرَه من `feel` مباشرةً، وكانت خليّتُه سطرَ أثرٍ لا غير) — حُذفتا، ومعهما أوزانٌ وتردّداتٌ وبؤرةٌ لا يقرؤها قرار.
type Modality = Literal["vision", "hearing"]

#: ترتيب الخلايا النبضية في الطبقة. معلن وثابت لأن حالتها تُحفظ بهذا الترتيب — والأوّلان كما كانا، فدماغٌ حُفظ
#: بأربع خلايا يُقرأ منه هذان بموضعهما.
MODALITIES: tuple[Modality, ...] = ("vision", "hearing")


@dataclass(slots=True)
class StreamSalience:
    """بروز كل مجرى في هذه اللحظة. None تعني أن الحاسّة غائبة لا ساكنة."""

    vision: float | None = None
    hearing: float | None = None


@dataclass(slots=True)
class RelayDecision:
    #: أي مجرى مرّ إلى القشرة وأي مجرى أُغلق — وهو خرج الخلايا النبضية نفسه
    passed: dict[Modality, bool]
    #: سبب عربي يُعرض للأب في أثر النبضة
    reason_ar: str


#: نافذة قراءة النبض: نبضةٌ خلال خمس ثوانٍ تعني «هذا المجرى واصلٌ الآن».
#:
#: وهي نافذة طزاجة الإدراك نفسها في `brain.py` بقصد: ما تجاوزها ليس «ما يراه
#: الآن» فلا يُبنى عليه جواب. ولولا التوحيد لصار المهاد يقول «مرّ» عن منظرٍ
#: أسقطته القشرة لقِدَمه.
SPIKE_WINDOW_MS = 5000

#: دون هذا البروز لا يُمرَّر المجرى: معالجة منظر فارغ على جوال إهدارٌ محض.
RELAY_FLOOR = 0.08


class ThalamusState(TypedDict):
    #: بُعد دخل البوابة وقت الحفظ — به تُرفض أوزان بُنيت على أبعاد أخرى
    in_dim: int
    gate: DenseState
    #: جهود الخلايا النبضية وسجلّ إطلاقها، بترتيب MODALITIES
    cells: NotRequired[list[LifState]]
    #: إسقاطات الانتباه الذاتي: مَن ينظر إلى مَن في الجملة
    attention: NotRequired[AttentionState]


class GateResult(NamedTuple):
    weights: list[float]
    bag: Vec


def _unit_value(x: Any) -> float:
    """قيمة حالة داخلية خارج [0,1] أو غير منتهية تُفسد البوابة كلها فتُقصَر بصمت."""
    if isinstance(x, (int, float, np.floating, np.integer)) and not isinstance(x, bool):
        f = float(x)
        return clamp(f, 0, 1) if math.isfinite(f) else 0.0
    return 0.0


def _finite_array(value: Any, length: int) -> bool:
    """أطوال مصفوفات الحالة المحفوظة تُتحقَّق قبل تمريرها لـ `Dense.load`."""
    return checked_vec(value, length) is not None


_WHERE_AR: dict[str, str] = {
    "vision": "ما يراه",
    "hearing": "ما يسمعه",
}


class Thalamus:
    name = "thalamus"
    ar = "المهاد"
    role = "برج التوزيع: يفرز ما يصل من العين والأذن والجلد وكلامك، ويوجّه كل نوع إلى قشرته"

    #: راية اختبار ablation — تعطّل الانتباه الذاتي لمعرفة أثره الفعلي
    disable_attention = False

    __slots__ = (
        "_attention",
        "_input",
        "_interoceptive",
        "_last_context",
        "_last_inputs",
        "_last_weights",
        "_net",
        "_relay_cells",
    )

    def __init__(self, rng: Rng | None = None) -> None:
        """البذرة تُحقَن كي تكون تهيئة البوابة قابلة للإعادة، فيُثبَت التعلّم برقم."""
        self._net = Dense(GATE_IN, 1, "sigmoid", rng if rng is not None else Rng(0x7A1A))
        self._net.b[0] = OPEN_AT_BIRTH
        #: مخزن مدخل البوابة، يُعاد استخدامه لكل كلمة كي لا تُخصَّص ذاكرة في كل نبضة
        self._input: Vec = vec(GATE_IN)
        self._interoceptive: Vec = vec(INTERO_DIMS)
        #: نسخ مدخلات آخر بوابة وأوزانها — عليها وحدها يقع التعزيز حين يحكم الأب
        self._last_inputs: list[Vec] = []
        self._last_weights: list[float] = []

        # الخلايا النبضية: واحدة لكل مجرى حاسّة.
        #
        # وهي الموضع الوحيد في الدماغ الذي يجري فيه الزمن فعلاً. بقية الفصوص
        # تعمل بالنبضة المنطقية (كلمةٌ من الأب = خطوة)، وهذه تعمل بالميلي ثانية
        # الحقيقية، لأن الفرق بين مؤثّرٍ خافت يُلحّ ومؤثّرٍ خافت يمرّ مرّة لا
        # يُقاس إلا بالزمن.
        self._relay_cells = LifLayer(len(MODALITIES))

        # الانتباه الذاتي: يسبق البوابة فيُعطيها كلماتٍ في سياقها لا كلماتٍ
        # مفردة. وموضعه المهاد لأن المهاد مقسمُ الانتباه في هذا الدماغ، ولأن حكم
        # الأب يصل البوابة فيسري منها إليه — فيتعلّمان معاً بإشارة واحدة.
        self._attention = SelfAttention(DIMS.word, Rng(0x2D5C))
        #: تدرّج البوابة عند كل كلمة، ليُمرَّر إلى الانتباه عند التعزيز
        self._last_context: list[Vec] = []

    def excite(self, modality: Modality, salience: float, at: float) -> bool:
        """وصولُ حاسّةٍ في لحظتها: تُشحن بها خليتها النبضية، وتُعاد نبضتُها إن أطلقت.

        تُستدعى بمعدّل الحاسّة نفسها لا بمعدّل الكلام — العين ثلاثون مرة في
        الثانية. وهنا يقع التكامل الزمني كلُّه: البروز الواصل شحنةٌ تُضاف إلى ما
        بقي من سابقتها بعد تسريبه. فمنظرٌ خافت يدوم يتراكم حتى يعبر، ومنظرٌ خافت
        يومض مرّة يتسرّب فلا يعبر. وهذا فرقٌ لم يكن الدماغ يملكه قبل هذه الخلايا:
        كان يقارن البروز بعتبةٍ لحظةً بلحظة، فيستوي عنده المُلحّ والعابر.
        """
        if modality not in MODALITIES:
            return False
        index = MODALITIES.index(modality)
        return self._relay_cells.charge(index, _unit_value(salience), at)

    def relay(
        self,
        streams: StreamSalience,
        intero: Interoception,
        arousal: float,
        at: float = 0,
    ) -> RelayDecision:
        """الترشيح والتوزيع: أي حاسّة تصل قشرتها الآن وأيّها تُغلق.

        اليقظة تحدّد السعة الكلية لا كل مجرى على حدة: طفلٌ نصف نائم يصله الأبرز
        وحده. وهذا ما يفعله المهاد في النوم فعلاً — يُغلق الحواسّ عن القشرة،
        ولذلك لا يوقظك ضوءٌ خفيف ويوقظك اسمك.
        """
        alertness = _unit_value(arousal) * 0.7 + _unit_value(intero.arousal) * 0.3
        # النعاس يرفع العتبة: عند يقظة تامة تمرّ المجاري الضعيفة، وعند نصفها لا
        floor = RELAY_FLOOR + (1 - alertness) * 0.35

        # العتبة تُضبَط من فوق قبل القراءة، وهذا هو الكبح في هذا الدماغ: لا شحنة
        # سالبة من تحت بل عتبةٌ أعلى من فوق — وهو ما يفعله المهاد في النوم
        # حرفياً. وضبطُها هنا يسري على ما يأتي من شحنات حتى النبضة التالية، لأن
        # الانتباه حالةٌ تدوم لا حكمٌ يُتّخذ لكل إطار.
        self._relay_cells.set_thresholds([floor for _ in MODALITIES])

        passed: dict[Modality, bool] = {m: False for m in MODALITIES}
        for modality, salience in (("vision", streams.vision), ("hearing", streams.hearing)):
            if salience is None:
                continue  # حاسّة غائبة لا مغلقة: فرقٌ يجب ألّا يُطمس
            cell = self._relay_cells.cell(MODALITIES.index(modality))
            if cell is not None:
                passed[modality] = cell.fired_within(at, SPIKE_WINDOW_MS)

        return RelayDecision(passed=passed, reason_ar=self._explain(passed, floor, alertness))

    def _explain(self, passed: dict[Modality, bool], floor: float, alertness: float) -> str:
        through = [_WHERE_AR[m] for m in MODALITIES if passed[m]]
        if not through:
            if alertness < 0.5:
                return f"أغلق حواسّه: يقظته {int(alertness * 100 + 0.5)}٪ ولا شيء يبلغ عتبته"
            return "لا شيء بارز في حواسّه الآن"
        return f"وصل إلى قشرته {' و'.join(through)} (عتبته {floor:.2f})"

    def gate(
        self, percept: Percept, intero: Interoception, compute: ComputePort | None = None
    ) -> GateResult:
        bag = vec(DIMS.word)
        vecs = percept.token_vecs
        # نأخذ الأقل من الطولين: تمثيلات أقل من الرموز تعني إدراكاً ناقصاً،
        # وقراءة ما بعد النهاية تُنتج NaN يسري في الدماغ كله
        n = min(len(percept.tokens), len(vecs))

        self._last_inputs = []
        self._last_weights = []

        if n == 0:
            # جملة فارغة ليست خطأً بل صمت: ضغطة مسافة واحدة لا يجوز أن تُسقط الدماغ
            return GateResult([], bag)

        self._encode_intero(intero)

        # السياق أولاً: كل كلمة تُعاد صياغتها بما نظرت إليه من أخواتها، ثم
        # تُوزَن. والترتيب لا يجوز عكسه — وزنُ كلمةٍ لا يُعرف قبل أن يُعرف موقعها
        # من الجملة: «القطة» في «شو القطة؟» غيرُها في «القطة حيوان».
        raw0 = list(vecs[:n])
        context = raw0 if Thalamus.disable_attention else self._attention.forward(raw0)
        self._last_context = [] if Thalamus.disable_attention else context

        weights: list[float] = []
        total = 0.0
        for i in range(n):
            word_vec = context[i] if i < len(context) else vecs[i]
            self._fill_input(word_vec)
            y = self._net.forward(self._input, compute)
            raw = float(y[0])
            # نصف المفتوح احتياطٌ حين يعود المسرّع بقيمة غير منتهية: بوابة مجهولة
            # تُترك على الحياد لا تُغلق
            weight = clamp(raw, 0, 1) if math.isfinite(raw) else 0.5
            weights.append(weight)
            total += weight
            # نسخة لأن `_input` يُعاد استخدامه للكلمة التالية، والتعزيز يأتي بعد النبضة
            self._last_inputs.append(self._input.copy())
        self._last_weights = list(weights)

        # المتوسط الموزون. ومجموع أوزان صفري (بوابة مغلقة تماماً) نسقط فيه إلى
        # المتوسط غير الموزون بدل تصفير الحصيلة: جملة تُمحى بالكامل تعني درساً
        # فُقد، وذلك أسوأ ضرراً من درس وصل بأوزان متساوية
        is_open = total > GATE_EPS
        denominator = total if is_open else n
        for i in range(n):
            word_vec = context[i] if i < len(context) else vecs[i]
            share = (weights[i] if is_open else 1) / denominator
            copy_len = min(DIMS.word, word_vec.size)
            block = np.asarray(word_vec[:copy_len], dtype=np.float32)
            bag[:copy_len] += share * np.where(np.isfinite(block), block, 0)

        return GateResult(weights, bag)

    def peek(
        self, percept: Percept, intero: Interoception, compute: ComputePort | None = None
    ) -> GateResult:
        """كـ`gate` لكن بلا أثر: لا تُحدَّث `_last_inputs`/`_last_weights`/
        `_last_context`، ولا ذاكرة الانتباه الذاتي (عبر `SelfAttention.peek`).

        فاستدعاؤها لا يخاطر بإفساد حكم أبٍ معلَّق لم يصل بعد — `reinforce`
        يقرأ الحالة الثلاث تلك حصراً، وهذه الدالّة لا تكتب فيها حرفاً. تُستعمل
        حين يُشكِّل زبير بنفسه معنى جملةٍ لم يقلها أحد (قرأها هو وحده)، لا حين
        يسمع كلام أبيه فعلاً — تلك تمرّ من `gate` كما كانت دائماً.

        مكرَّرةٌ عمداً من جسد `gate` لا مُشتقّةٌ منه بعلَمٍ يُفرِّق بينهما: هذا
        أخطر مسارٍ في الملف، وفرعٌ شرطيٌّ داخل دالّةٍ واحدة أسهل أن يُخطئ فيه
        تعديلٌ لاحقٌ من دالّتين منفصلتين وواضحتي الاسم.
        """
        bag = vec(DIMS.word)
        vecs = percept.token_vecs
        n = min(len(percept.tokens), len(vecs))
        if n == 0:
            return GateResult([], bag)

        intero_vec = vec(INTERO_DIMS)
        intero_vec[0] = _unit_value(intero.arousal)
        intero_vec[1] = _unit_value(intero.fatigue)
        intero_vec[2] = _unit_value(intero.curiosity)
        intero_vec[3] = _unit_value(intero.familiarity)
        intero_vec[4] = _unit_value(intero.boredom)
        intero_vec[5] = _unit_value(intero.confidence)

        raw0 = list(vecs[:n])
        context = raw0 if Thalamus.disable_attention else self._attention.peek(raw0)

        local_input = vec(GATE_IN)

        def fill(word_vec: Vec) -> None:
            copy_len = min(DIMS.word, word_vec.size)
            block = np.asarray(word_vec[:copy_len], dtype=np.float32)
            local_input[:copy_len] = np.where(np.isfinite(block), block, 0)
            local_input[copy_len:DIMS.word] = 0
            local_input[DIMS.word : DIMS.word + INTERO_DIMS] = intero_vec

        weights: list[float] = []
        total = 0.0
        for i in range(n):
            word_vec = context[i] if i < len(context) else vecs[i]
            fill(word_vec)
            y = self._net.forward(local_input, compute)
            raw = float(y[0])
            weight = clamp(raw, 0, 1) if math.isfinite(raw) else 0.5
            weights.append(weight)
            total += weight

        is_open = total > GATE_EPS
        denominator = total if is_open else n
        for i in range(n):
            word_vec = context[i] if i < len(context) else vecs[i]
            share = (weights[i] if is_open else 1) / denominator
            copy_len = min(DIMS.word, word_vec.size)
            block = np.asarray(word_vec[:copy_len], dtype=np.float32)
            bag[:copy_len] += share * np.where(np.isfinite(block), block, 0)

        return GateResult(weights, bag)

    def reinforce(self, reward: float, lr: float = 0.05) -> None:
        """تعزيز مباشر لا انتشار خلفي من خسارة حقيقية.

        الفرق جوهري ويجب أن يُقال صريحاً: لا هدف معلوم لهذه البوابة. لا أحد يعرف
        ما كان «الوزن الصحيح» لكلمة «القطة» في تلك الجملة، فلا خسارة تُشتقّ. الذي
        نعرفه أن جواب زبير أرضى أباه أو لم يُرضه، وأن هذه الكلمات هي التي مرّت.
        فندفع خرج البوابة في اتجاه المكافأة: `dy = −reward` هو تدرّج صناعي معناه
        «ارفع الخرج إن كان المدح، واخفضه إن كان الخطأ»، ثم يتولّى انتشار `Dense`
        الخلفي توزيعه على الأوزان بحسب مشاركة كل مدخل، وAdam يعاير الخطوة.

        ولماذا يكفي هذا هنا: خرج البوابة بُعد واحد بلا طبقة مخفية، فاتجاه التدرّج
        الصناعي هو اتجاه التدرّج الحقيقي لو وُجدت خسارة — الخطأ الممكن في المقدار
        لا في الاتجاه، وAdam أصلاً يُهمل المقدار. أما لو صارت البوابة شبكة عميقة
        فهذا التبسيط لا يكفي ويجب أن يُستبدل بخطأ تنبؤ حقيقي كما في العُقد القاعدية.
        """
        if not self._last_inputs:
            return  # لم تُفتح بوابة بعد: لا شيء يُنسب إليه الحكم
        r = clamp(reward, -1, 1) if math.isfinite(reward) else 0.0
        if r == 0:
            # حكم محايد لا يُعلّم شيئاً، وخطوة Adam بتدرّج صفري تُحرّك العزوم بلا داعٍ
            return

        total = sum(self._last_weights)
        count = len(self._last_inputs)

        dy = vec(1)
        # تدرّج لكل كلمة بحجم تمثيلها: يُملأ من البوابة ثم يُسلَّم إلى الانتباه
        d_gate: list[Vec] = [vec(DIMS.word) for _ in range(count)]
        contributing = 0
        for i in range(count):
            x = self._last_inputs[i]
            # إعادة التمرير لازمة لا زائدة: `Dense.backward` يقرأ آخر مدخل وخرج
            # من الطبقة. وخرجه هذا هو وزن البوابة الآن لا وزنها وقت النبضة،
            # وعليه وحده يصحّ فحص التشبّع: لو فُحِص على الوزن المحفوظ لجاز أن
            # يُدفَع وزنٌ بلغ طرفه فعلاً حين تُعزَّز النبضة نفسها أكثر من مرة
            now = float(self._net.forward(x)[0])
            if not math.isfinite(now):
                continue
            if r > 0 and now >= SATURATED_HIGH:
                continue
            if r < 0 and now <= SATURATED_LOW:
                continue
            # أما النصيب فمن وقت البوابة لا من الآن: الحكم يُنسب إلى ما شارك في
            # الجواب فعلاً. الكلمة التي مرّت كاملة تتحمّل منه أكثر من التي كادت
            # تُحجَب، والقسمة على المجموع تمنع جملةً طويلة من إحداث قفزة أكبر
            # لمجرّد طولها
            share = (self._last_weights[i] / total) if total > GATE_EPS else (1 / count)
            dy[0] = -r * share
            dx = self._net.backward(dy)
            # الجزء الأول من تدرّج المدخل هو تدرّج تمثيل الكلمة المُسيَّق، وهو
            # مدخل الانتباه إلى الحكم: به يتعلّم زبير أي كلمةٍ كان ينبغي أن تنظر
            # إلى أيّها. والنسخ لازم لأن `Dense` يعيد مخزنه هو، وسيُدهَس في
            # الكلمة التالية.
            if i < len(d_gate):
                d_gate[i][:] = dx[: DIMS.word]
            contributing += 1

        # خطوة واحدة للجملة كلها بعد تراكم تدرّجات كلماتها. ولا تُطلب الخطوة إن
        # لم يُسهم أحد: خطوة Adam بتدرّج صفري تُحرّك الأوزان بعزمها السابق
        # وتُقدّم عدّاد تصحيح الانحياز، فتُغيّر البوابة بلا سبب تعليمي
        if contributing > 0:
            self._net.step(lr)
            # والانتباه يخطو بمعدّل أبطأ بكثير: هو بنية الجملة لا وزن الكلمة،
            # وبنية الجملة لا تنقلب بحكمٍ واحد. ولو ساوى معدّلُه معدّلَ البوابة
            # لتأرجح «مَن ينظر إلى مَن» مع كل مدح وتصحيح، فلم يستقرّ على نحوٍ أبداً.
            if self._last_context:
                self._attention.backward(d_gate[: len(self._last_context)])
                self._attention.step(lr * 0.2)

    @property
    def attention_map(self) -> list[list[float]]:
        """خريطة انتباه آخر جملة: مَن نظر إلى مَن. تُعرَض للأب وتُختبر."""
        return self._attention.map

    def save(self) -> ThalamusState:
        return {
            "in_dim": GATE_IN,
            "gate": self._net.save(),
            "cells": self._relay_cells.save(),
            "attention": self._attention.save(),
        }

    def load(self, state: ThalamusState | Any) -> None:
        try:
            if not isinstance(state, dict) or pick(state, "in_dim") != GATE_IN:
                return
            gate = state.get("gate")
            if not isinstance(gate, dict):
                return
            if pick(gate, "in_dim") != GATE_IN or pick(gate, "out_dim") != 1:
                return
            # كل مصفوفة تُفحَص طولاً وقيماً: وزن واحد NaN يُغلق البوابة على كل
            # كلمة إلى الأبد
            if not _finite_array(gate.get("w"), GATE_IN):
                return
            if not _finite_array(gate.get("b"), 1):
                return
            # والعزوم لم تعد تُحفظ: سقالةُ تعلّمٍ لا معرفة. وفحصُها كان يردّ كلَّ
            # حالةٍ سليمة بعد أن كفّت عن الكتابة.
            steps = gate.get("steps")
            if not (isinstance(steps, (int, float)) and math.isfinite(steps)):
                return
            self._net.load(gate)
            # الخلايا تُستعاد بعد البوابة وباستقلال عنها: جهدٌ محفوظ عطب لا يُسقط
            # الانتباه المتعلَّم، وأسوأ ما فيه أن تبدأ الخلايا من راحتها
            if state.get("cells"):
                self._relay_cells.load(state["cells"])
            if state.get("attention"):
                self._attention.load(state["attention"])
        except Exception:
            # حالة معطوبة بشكل لم نتوقّعه: تُترك البوابة كما وُلدت، ولا يُرمى استثناء
            return

    def _encode_intero(self, intero: Interoception) -> None:
        """الترتيب ثابت لأن الأوزان تُحفظ وتُستعاد: تبديل حقلين يعني وزناً تعلّمه
        على «التعب» يُقرأ بعد الاستعادة على «الفضول».
        """
        out = self._interoceptive
        out[0] = _unit_value(intero.arousal)
        out[1] = _unit_value(intero.fatigue)
        out[2] = _unit_value(intero.curiosity)
        out[3] = _unit_value(intero.familiarity)
        out[4] = _unit_value(intero.boredom)
        out[5] = _unit_value(intero.confidence)

    def _fill_input(self, word_vec: Vec) -> None:
        x = self._input
        copy_len = min(DIMS.word, word_vec.size)
        block = np.asarray(word_vec[:copy_len], dtype=np.float32)
        x[:copy_len] = np.where(np.isfinite(block), block, 0)
        # تمثيل أقصر من البُعد يُكمَّل أصفاراً لا يُترك على بقايا الكلمة السابقة
        x[copy_len : DIMS.word] = 0
        x[DIMS.word : DIMS.word + INTERO_DIMS] = self._interoceptive
