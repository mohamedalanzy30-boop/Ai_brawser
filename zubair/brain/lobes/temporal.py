"""————— الفص الصدغي (منطقة فيرنيكه) —————

هنا يصير كلام أبيه معنى. الفص يفعل شيئين: يُشفّر الجملة في متجه واحد («المعنى»)،
ويصنّف ما يريده أبوه منها («القصد»).

وأهم ما فيه ليس الشبكة بل المزج: الوليد لا يملك قشرة مدرَّبة، فلو اعتمد على
تصنيفه وحده لكان قصده عشوائياً محضاً. فيبدأ معتمداً على غريزة جذع الدماغ، ثم
ينتقل تدريجياً إلى ما تعلّمه من أبيه حتى يتجاوز غريزته. هذا هو أصل «الطفل يتجاوز
فطرته بالتعليم»، وهو مكتوب في صيغة واحدة أدناه.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypedDict

import numpy as np

from ..core.net import Dense, DenseState, Mlp, MlpState, softmax_cross_entropy_grad
from ..core.tensor import Rng, Vec, normalized_entropy, softmax, vec
from ..core.types import DIMS, INTENTS, Intent

if TYPE_CHECKING:
    from ..core.text import Percept
    from ..core.types import ComputePort


@dataclass(slots=True)
class Reflex:
    """غريزةُ الجذع: قصدٌ وقوّته."""

    intent: Intent
    strength: float


@dataclass(slots=True)
class Understanding:
    meaning: Vec
    intent: Intent
    intent_probs: Vec
    uncertainty: float


class TemporalState(TypedDict):
    encoder: MlpState
    head: DenseState
    lessons: int


#: بُعد دخل المُشفّر: حصيلة الانتباه + ملامح حروف المجهول + غريزة الجذع + بُعدٌ
#: واحد لعلامة الاستفهام.
#:
#: وهذا البُعد الأخير أُضيف بعد قياس، وغيابه كان عطلاً حقيقياً: التدريب يُحيّد
#: الغريزة بقصد (كي تتعلّم الشبكة من الكلمات لا تنسخ فطرتها)، فكانت علامة
#: الاستفهام — وهي أقوى دليل سطحي على السؤال — لا تصل المصنِّف في التدريب ولا في
#: الاستنتاج: تدخل الغريزة وحدها ثم يتضاءل وزنها بالخبرة حتى تختفي. فصار «شو
#: التفاحة؟» يُصنَّف تعليمَ حقيقة لأن بنيته كلمتان اسميّتان.
#:
#: وعلامة الاستفهام ليست غريزة بل **إدراك**: الحاسّة تراها في النصّ كما ترى
#: الحروف، فحقّها أن تصل القشرة مباشرة لا عبر الجذع.
IN_DIM = DIMS.word + DIMS.word + len(INTENTS) + 1

#: نصف عمر الغريزة بالدروس. عند صفر دروس تُسيطر الغريزة سيطرة تامة، وعند عشرين
#: درساً تتساوى مع ما تعلّمه، ثم تتضاءل. اخترت عشرين لأنها قريبة من عدد الدروس
#: التي يعطيها أب في جلسة واحدة: أي أن ابنه يبدأ بالاعتماد عليه من الجلسة
#: الثانية لا من الأولى.
INSTINCT_HALFLIFE = 20


def _clamp01(x: float) -> float:
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
        return 0.0
    return 0.0 if x < 0 else (1.0 if x > 1 else float(x))


class TemporalLobe:
    name = "temporal"
    ar = "الفص الصدغي"
    role = "يفهم معنى جملتك وماذا تريد منه: تعليم؟ سؤال؟ مدح؟ تصحيح؟"

    __slots__ = ("_encoder", "_grad_buffer", "_head", "_input", "_lessons")

    def __init__(self, rng: Rng | None = None) -> None:
        generator = rng if rng is not None else Rng(0x7E3A)
        # طبقة خفيّة واحدة تكفي: الدخل قليل والأمثلة أقلّ، وشبكة أعمق على عشرين
        # مثالاً تحفظ ولا تُعمّم
        self._encoder = Mlp([IN_DIM, DIMS.meaning], ["tanh"], generator)
        self._head = Dense(DIMS.meaning, len(INTENTS), "none", generator)
        self._lessons = 0
        #: مخزن دخل ثابت: النبضة تتكرّر آلاف المرات فلا نخصّص ذاكرة في كل مرة.
        self._input: Vec = vec(IN_DIM)
        self._grad_buffer: Vec = vec(len(INTENTS))

    def _fill_input(self, percept: Percept, bag: Vec, reflex: Reflex) -> None:
        self._input.fill(0)
        w = DIMS.word
        self._input[:w] = bag[:w]
        self._input[w : 2 * w] = percept.char_bag[:w]
        # الغريزة تدخل الشبكة أيضاً لا في المزج وحده: فتتعلّم القشرة متى تصدق
        # غريزتها ومتى تكذّبها، بدل أن تجهلها
        if reflex.intent in INTENTS:
            index = INTENTS.index(reflex.intent)
            self._input[2 * w + index] = _clamp01(reflex.strength)
        # علامة الاستفهام: إدراكٌ مباشر يصل في التدريب والاستنتاج معاً
        self._input[2 * w + len(INTENTS)] = 1 if percept.is_question else 0

    def understand(
        self,
        percept: Percept,
        bag: Vec,
        reflex: Reflex,
        compute: ComputePort | None = None,
    ) -> Understanding:
        self._fill_input(percept, bag, reflex)
        meaning = self._encoder.forward(self._input, compute).copy()
        logits = self._head.forward(meaning, compute)
        learned = softmax(logits)

        # المزج: وزن الغريزة يتبع أمرين لا أمراً واحداً.
        #
        # الأول خبرته: w = 1 / (1 + الدروس ÷ نصف العمر). فعند صفر دروس يصير
        # القصد غريزياً محضاً، وبعد التعليم يغلب المتعلَّم حتى لو خالف الغريزة.
        #
        # والثاني **يقين قشرته**، وهو إصلاح عطل حقيقي كشفه الميراث: بعد ٧٨٠ خطوة
        # تدريب صار وزن الخبرة ٠٫٠٢٥، فإذا قال الأب جملةً كلماتها كلها جديدة
        # («الطائرة مركبة») لم تعرفها قشرته ولم تنقذه فطرته — فضاع درس أبيه وهو
        # أثمن ما عنده. والقشرة في تلك الحال احتمالاتها موزّعة أي أنها **لا
        # تدري**، فحقّ الغريزة أن تعود.
        #
        # وهذا موافق للإنسان: من عجز عن فهم جملة رجع إلى قرائنها السطحية، مهما
        # بلغ علمه. والتربيع يمنع أن يعود الشكّ اليسير بالغريزة كلها.
        by_experience = 1 / (1 + self._lessons / INSTINCT_HALFLIFE)
        cortex_doubt = normalized_entropy(learned) ** 2

        # والثالث أهمّها، وهو ما كشفه القياس بعد الأول والثاني: القشرة قد تكون
        # **واثقةً وهي مخطئة**. تعلّمت من كلمات تعرفها، فإذا جاءت جملة كل كلماتها
        # جديدة أعطت جواباً واثقاً بلا أساس — لأن حصيلة الانتباه التي تدخلها
        # تكون فارغة من المعنى. قِسته على أب يعلّم أربع حقائق جديدة، فصُنّفت
        # واحدة تصحيحاً وأخرى كلاماً عادياً، وضاع درسان من أربعة.
        #
        # فحين لا يعرف زبير كلمات الجملة أصلاً، لا رأي لقشرته فيها مهما بدت
        # واثقة، والبنية السطحية (كلمتان اسميّتان بلا استفهام = تعليم) أصدق دليل
        # بقي. وهذا هو الحال الذي يجب أن يعمل فيه الدماغ أحسن ما يكون: أبٌ يعلّم
        # ابنه شيئاً جديداً — وهو كل غرض المشروع.
        known = len(percept.tokens) - len(percept.unknown)
        unknown_ratio = 1 - known / len(percept.tokens) if percept.tokens else 0.0

        w = max(by_experience, cortex_doubt, unknown_ratio)
        mixed = vec(len(INTENTS))
        mixed[:] = (1 - w) * learned
        if reflex.intent in INTENTS:
            mixed[INTENTS.index(reflex.intent)] += w * _clamp01(reflex.strength)
        total = float(mixed.sum())

        # غريزة بلا قوّة ومتعلَّم بلا وزن: نرجع إلى المتعلَّم بدل أن نقسم على صفر
        if total > 1e-6:
            mixed /= np.float32(total)
            probs = mixed
        else:
            probs = learned.copy()

        best = int(np.argmax(probs))

        return Understanding(
            meaning=meaning,
            intent=INTENTS[best] if 0 <= best < len(INTENTS) else "UNKNOWN",
            intent_probs=probs,
            uncertainty=normalized_entropy(probs),
        )

    def teach_intent(
        self, percept: Percept, bag: Vec, intent: Intent, lr: float = 0.02, *, counts: bool = True
    ) -> float:
        """تعلّم مُوجَّه: هذا القصد هو الصحيح لهذه الجملة. من هنا يتعلّم من أبيه.

        و`counts=False` للنوم: إعادةُ ذكرى **ليست درساً جديداً من الأب**، وعدُّها كذلك يُنزِل وزنَ الغريزة
        (`by_experience`) بلا أن يتعلّم أحدٌ شيئاً — قِيس أن نومةً واحدة كانت تُضيف ٧٢ «درساً» فتُسكت غريزةَ
        الجذع (وهي القارئة الأصدق للبنية) بعد بضع ليالٍ وتسلّم القرارَ لمصنِّفٍ رأى دروسَ التعليم وحدها.
        """
        if intent not in INTENTS:
            return 0.0
        target = INTENTS.index(intent)

        # غريزة محيَّدة في التدريب: لو مرّرنا الغريزة الصحيحة لصار أسهل على
        # الشبكة أن تنسخها من أن تفهم الجملة، فلا تتعلّم شيئاً يفيد حين تخطئ الغريزة
        self._fill_input(percept, bag, Reflex("UNKNOWN", 0))
        meaning = self._encoder.forward(self._input)
        logits = self._head.forward(meaning)
        probs = softmax(logits)

        loss = softmax_cross_entropy_grad(probs, target, self._grad_buffer)
        d_meaning = self._head.backward(self._grad_buffer)
        self._encoder.backward(d_meaning)
        self._head.step(lr)
        self._encoder.step(lr)

        if counts:
            self._lessons += 1
        return loss

    def settled(self, percept: Percept, bag: Vec, intent: Intent, threshold: float = 0.6) -> bool:
        """أتقرأ قشرتُه هذا القصدَ لهذه الجملة قراءةً راسخةً بنفسها (بلا غريزة)؟

        بها يعرف النومُ ما لا يحتاج إعادةً: **Adam يُعاير الخطوةَ بحجم التدرّج لا بقيمته** (انظر تعليق
        `SATURATED_LOW` في المهاد)، فإعادةُ درسٍ يعرفه المصنِّفُ أصلاً تُنتج خطوةً كاملةً لا ضئيلة. وذاكرةٌ كلُّ
        ما فيها دروسُ تعليم (نومةٌ بعد جلسة تعليم صِرفة) تُدرَّب بها القشرةُ على قصدٍ واحد فتنجرف إليه كلُّ
        جملة: قِيس على مسار الجوال أن ١١ جملةً من ٢٤ (مدحٌ وتحيةٌ وتصحيحٌ وسؤال) صارت TEACH_FACT بعد خمس نومات.
        فلا يُعاد إلا ما لم يستقرّ.
        """
        if intent not in INTENTS:
            return True
        self._fill_input(percept, bag, Reflex("UNKNOWN", 0))
        probs = softmax(self._head.forward(self._encoder.forward(self._input)))
        return float(probs[INTENTS.index(intent)]) >= threshold

    @property
    def lesson_count(self) -> int:
        return self._lessons

    def save(self) -> TemporalState:
        return {
            "encoder": self._encoder.save(),
            "head": self._head.save(),
            "lessons": self._lessons,
        }

    def load(self, state: TemporalState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            if state.get("encoder"):
                self._encoder.load(state["encoder"])
            if state.get("head"):
                self._head.load(state["head"])
            lessons = state.get("lessons")
            if isinstance(lessons, (int, float)) and not isinstance(lessons, bool):
                if math.isfinite(lessons):
                    self._lessons = max(0, int(lessons))
        except Exception:
            # حالة عطبة تُترك: قشرة نصف محمَّلة أسوأ من قشرة وليد
            return
