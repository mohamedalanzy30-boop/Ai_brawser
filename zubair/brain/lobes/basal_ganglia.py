"""————— العُقد القاعدية —————

لا تفهم ولا تتكلّم: تختار. أمام زبير ست طرق للاستجابة (`STRATEGIES` في `core/types.py`)، وهذا الفص يقرّر أيّها
الآن — ويتعلّم من مدح أبيه وتصحيحه أيّها يُرضيه في كل موضع.

وأهم ما فيه أنه يتعلّم من **المفاجأة** لا من الرضا: الإشارة التي تُعدّل أوزانه هي
خطأ التنبّؤ بالمكافأة (المكافأة − ما توقّعه)، لا المكافأة نفسها. فمدح متوقَّع لا
يُعلّمه شيئاً، تماماً كما يعمل الدوبامين في دماغك. لو تعلّم من المكافأة المطلقة
لظلّ يقوّي ما تعلّمه أصلاً حتى يتحجّر عليه.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple, TypedDict

import numpy as np

from ..core.net import Mlp, MlpState
from ..core.tensor import Rng, Vec, argmax, clamp, sample_categorical, softmax, vec
from ..core.types import STRATEGIES, Strategy

if TYPE_CHECKING:
    from ..core.types import ComputePort, Interoception
    from .temporal import Understanding


@dataclass(slots=True)
class Decision:
    strategy: Strategy
    probs: Vec
    qs: Vec
    state: Vec


class BasalGangliaState(TypedDict):
    net: MlpState


#: ترتيب متجه الحالة — معلن وثابت، ولا يجوز تغييره بعد أن يتعلّم زبير لأن أوزانه
#: تتعلّم على هذا الترتيب بالذات:
#:
#:   [0..15]  ملخّص المعنى: أول ١٦ بُعداً من متجه المعنى
#:   [16]     عدم يقينه في فهم القصد
#:   [17]     قوّة استدعائه من الذاكرة
#:   [18]     يملك حقيقة صريحة؟
#:   [19]     يملك تعميماً؟
#:   [20]     الوسم العاطفي للمعنى
#:   [21]     تعارضه الداخلي
#:   [22..27] حالته الداخلية من الجزيرة
#:   [28]     كم يعرف من كلمات، مقيساً لوغاريتمياً
#:   [29]     عدد الكلمات المجهولة مُسوّى
#:
#: أخذتُ ١٦ بُعداً من المعنى لا ٦٤: الحالة تدخل شبكة تتعلّم من عشرات الأمثلة،
#: وحالة بستّة وستّين بُعداً على عشرين مثالاً تحفظ ولا تُعمّم. الأبعاد الأولى
#: تكفي لتمييز «نوع» الجملة، والتفصيل الدقيق ليس من شأن القرار بل من شأن الكلام.
#: ————— والشريحةُ نسبةٌ من المعنى لا رقمٌ مستقلّ عنه —————
#:
#: تُترك ١٦ ما دام المعنى ٦٤ — أي رُبعه. وهذا ليس تفصيلاً: حين جُرِّب رفع
#: المعنى إلى ٢٥٦ في الطور الثاني وبقيت الشريحة ١٦، **سقط بندان من الامتحان
#: المجمَّد** — «كيف الشفنترة؟» صار يمتحن قاعدةً بدل أن يُجيب، و«شو الزقفوط؟»
#: صار يُقرّ بالتلقّي. ولم يكن العطبُ في السعة بل في النسبة: القرارُ يقرأ من
#: المعنى نافذةً ثابتة، فكلّما اتّسع المعنى ضاقت حصّتُه منه.
#:
#: ورفعُها إلى ٣٢ أعاد الامتحان إلى ١٧٤/١٧٤ على السعة الأوسع. ثم رُدّت السعة
#: كلُّها لأسبابٍ أخرى (انظر `Dims.meaning`)، فعادت الشريحة معها.
#:
#: فمن رفع `DIMS.meaning` يوماً فليرفع هذه معه — الرقمان مقترنان، وانفكاكُهما
#: يُفسد القرار بصمتٍ لا يظهر إلا في الامتحان.
MEANING_SLICE = 16
STATE_DIM = MEANING_SLICE + 6 + 6 + 2

#: فرقٌ في القيمة يُعدّ حاسماً، فلا يُقترع عليه بل يُؤخذ الأعلى مباشرة.
#:
#: أُضيف بعد قياس: بلا هذا الحدّ ظلّت إصابة زبير تهتزّ حول ٦٥٪ في اثنتي عشرة
#: جولة تعليم بلا تقدّم — لا لأنه لم يتعلّم، بل لأن الاقتراع بحرارة موجبة يخالف
#: ما تعلّمه في نحو ثلث المرات. فكان يعرف أن «القطة حيوان» ويقول «ما بعرف».
#:
#: والاستكشاف بعد أن يتبيّن الفرق ليس استكشافاً بل نسياناً: الطفل يجرّب حين يشكّ،
#: فإذا أيقن التزم. ويبقى الشكّ محفوظاً: كل تصحيح من الأب يُنزل القيمة فيعود
#: الفرق غير حاسم فيعود التجريب.
DECISIVE_GAP = 0.35

#: خطوةُ التعلّم من حكم الأب الصريح — والحكمُ الضمنيّ يأخذ منها نسبة (`anticipation.IMPLICIT_RATE`)
GANGLIA_LR = 0.02


def _safe(value: Any) -> float:
    if isinstance(value, (int, float, np.floating, np.integer)) and not isinstance(value, bool):
        f = float(value)
        return f if math.isfinite(f) else 0.0
    return 0.0


@dataclass(slots=True)
class StateInput:
    understanding: Understanding
    recall_score: float
    has_fact: bool
    has_generalization: bool
    valence: float
    conflict: float
    insula: Vec
    unknown_count: int
    #: كم كلمة يعرف — حلّت محلّ «مرحلته» في متجه الحالة
    vocab: int
    intero: Interoception | None = None


class Dopamine(NamedTuple):
    dopamine: float


class BasalGanglia:
    name = "basalGanglia"
    ar = "العُقد القاعدية"
    role = "يختار كيف يستجيب، ويتعلّم من مدحك بخطأ التنبّؤ — أي بالمفاجأة لا بالرضا"

    __slots__ = ("_grad", "_net", "_state")

    def __init__(self, rng: Rng | None = None) -> None:
        # خرج بلا تنشيط: قيم Q لا احتمالات — التنشيط يسحقها في [-1,1] فيمنع
        # الشبكة من التعبير عن فرق كبير بين استجابة مُجدية وأخرى فاشلة
        self._net = Mlp(
            [STATE_DIM, 24, len(STRATEGIES)], ["tanh", "none"], rng if rng is not None else Rng(0x9C41)
        )
        self._state: Vec = vec(STATE_DIM)
        self._grad: Vec = vec(len(STRATEGIES))

    def encode_state(self, data: StateInput) -> Vec:
        s = self._state
        s.fill(0)
        meaning = data.understanding.meaning
        n = min(MEANING_SLICE, meaning.size)
        block = np.asarray(meaning[:n], dtype=np.float32)
        s[:n] = np.where(np.isfinite(block), block, 0)

        s[MEANING_SLICE] = clamp(_safe(data.understanding.uncertainty), 0, 1)
        s[MEANING_SLICE + 1] = clamp(_safe(data.recall_score), -1, 1)
        s[MEANING_SLICE + 2] = 1 if data.has_fact else 0
        s[MEANING_SLICE + 3] = 1 if data.has_generalization else 0
        s[MEANING_SLICE + 4] = clamp(_safe(data.valence), -1, 1)
        s[MEANING_SLICE + 5] = clamp(_safe(data.conflict), 0, 1)

        insula_base = MEANING_SLICE + 6
        for i in range(6):
            value = data.insula[i] if i < data.insula.size else 0
            s[insula_base + i] = clamp(_safe(value), 0, 1)

        # كانت هنا خانة «مرحلته»، وقد حُذفت مع سُلّم الأطوار. ولا تُترك فارغة
        # تجميلاً: خانةٌ ثابتة تُدخِل صفراً في كل قرار، فتشغل وزناً لا يتعلّم
        # شيئاً. وحلّ محلّها ما يفيد فعلاً — كم يعرف، مقيساً لوغاريتمياً كما
        # تُقاس الثقة.
        s[insula_base + 6] = clamp(math.log10(1 + max(0.0, _safe(data.vocab))) / 3, 0, 1)
        # تسوية لوغاريتمية: الفرق بين مجهول واحد واثنين يهمّ، وبين عشرين وثلاثين لا
        s[insula_base + 7] = clamp(math.log10(1 + max(0.0, _safe(data.unknown_count))) / 1.5, 0, 1)

        return s

    def select(
        self,
        state: Vec,
        allowed: Sequence[Strategy],
        temperature: float,
        rng: Rng,
        compute: ComputePort | None = None,
        bias: Callable[[Strategy], float] | None = None,
    ) -> Decision:
        raw = self._net.forward(state, compute)
        qs = raw.copy()

        # الممنوع يُطرح من المنافسة قبل softmax لا بعده: لو خُفّض احتماله فقط
        # لبقي قابلاً للاختيار في الاستكشاف بحرارة عالية، وكبح الجبهي يجب أن
        # يكون كبحاً حقيقياً لا اقتراحاً.
        masked = vec(qs.size)
        any_allowed = False
        for i, strategy in enumerate(STRATEGIES):
            if strategy in allowed:
                # الميل يُضاف إلى القيمة المتعلَّمة لا يحلّ محلّها: هدفه يُرجّح،
                # وتجربته مع أبيه تغلب الترجيح إن كذّبته.
                lean = bias(strategy) if bias is not None else 0.0
                masked[i] = float(qs[i]) + (lean if math.isfinite(lean) else 0.0)
                any_allowed = True
            else:
                masked[i] = -np.inf

        # الجبهي يضمن ألّا تكون القائمة فارغة، لكن لو حدث فالإقرار بالجهل أسلم
        # من الانهيار: دماغ بلا استجابة مسموحة دماغ مشلول
        if not any_allowed:
            fallback = STRATEGIES.index("ADMIT") if "ADMIT" in STRATEGIES else 0
            masked[fallback] = float(qs[fallback]) if fallback < qs.size else 0.0

        probs = softmax(masked, temperature)

        # الفرق الحاسم يُستغَلّ ولا يُقترع عليه — انظر DECISIVE_GAP أعلاه.
        best = -math.inf
        second = -math.inf
        for i in range(masked.size):
            q = float(masked[i])
            if q > best:
                second = best
                best = q
            elif q > second:
                second = q
        decisive = math.isfinite(best) and math.isfinite(second) and best - second >= DECISIVE_GAP

        chosen = argmax(masked) if decisive else sample_categorical(probs, rng)
        # احتراس من احتمالات غير صالحة (كلها أصفار أو NaN): نأخذ الأقوى المسموح
        p = float(probs[chosen]) if 0 <= chosen < probs.size else float("nan")
        if not math.isfinite(p) or p <= 0:
            chosen = argmax(masked)

        strategy = STRATEGIES[chosen] if 0 <= chosen < len(STRATEGIES) else "ADMIT"
        return Decision(strategy=strategy, probs=probs, qs=qs, state=state.copy())

    def learn(
        self, state: Vec, strategy: Strategy, reward: float, lr: float = GANGLIA_LR
    ) -> Dopamine:
        """الدوبامين: المكافأة ناقص ما توقّعه. صفرٌ يعني «كما توقّعت» فلا تعلّم."""
        if strategy not in STRATEGIES or not math.isfinite(reward):
            return Dopamine(0.0)
        index = STRATEGIES.index(strategy)

        qs = self._net.forward(state)
        predicted = _safe(qs[index])
        dopamine = clamp(reward, -1, 1) - predicted

        # تدرّج على المخرج المختار وحده والبقية أصفار: لم نُجرّب غيره فلا نعرف
        # عنه شيئاً، وتعديله بلا تجربة تخريف. هذا هو الفرق بين التعلّم المعزَّز
        # والتعلّم المُوجَّه: هناك نعرف الصواب لكل الخيارات، وهنا نعرف نتيجة خيار واحد.
        self._grad.fill(0)
        self._grad[index] = -dopamine
        self._net.backward(self._grad)
        # انحدار بسيط لا Adam: الخطوة تتناسب مع المفاجأة فتهدأ عند الاستقرار،
        # وهذا شرط أن يكون الدوبامين مفاجأةً تتضاءل لا ضجيجاً يتقلّب
        self._net.step_plain(lr)

        return Dopamine(dopamine)

    def save(self) -> BasalGangliaState:
        return {"net": self._net.save()}

    def load(self, state: BasalGangliaState | Any) -> None:
        try:
            if isinstance(state, dict) and state.get("net"):
                self._net.load(state["net"])
        except Exception:
            # أوزان عطبة تُترك: يعود يختار بعشوائية وليد
            return
