"""توقُّعُه لردّ محدِّثه، وقراءةُ الردّ حين يأتي (المرحلة ٥، 2026-10-17).

طلبُ صاحب المشروع: «قبل كل ردّ يتنبّأ بنوع ردّ المستخدم (مدح/تصحيح/سؤال/تجاهل) وبقيمة المكافأة؛ بعده يحسب الفرق ويستخدمه
إشارة مكافأة لنواة المتكأ والعقد القاعدية». ومعه قرارُه للمرحلة نفسها (2026-10-16): «حكم ضمني من سلوك الأب: إعادة السؤال
بصيغة أخرى = تصحيح ضعيف، البناء على الجواب والمتابعة = مدح ضعيف، تصحيح معلومة في الكلام = درس. معدل تعلّم أقل من الحكم الصريح».

**قِيس قبلها على نسخة دماغ الأب** (`docs/mechanisms/scripts/prediction.py`): من ٤٨ جواباً في حوارٍ طبيعي وصلت نواةَ المتكأ
إشارةٌ من ١٢ (الحكمُ الصريح وحده) والعقدَ القاعدية من **صفر** — وكلُّ ردٍّ غيرُ صريح يُمحى معه الجوابُ المعلَّق بلا أثر.

قسمان، وتحت «تعلّمُ الآلة أوّلاً»:

- **المتنبّئ** (`ReplyForecaster`) **شبكةٌ تتعلّم**: انحدارٌ لوغاريتميٌّ متعدّدُ الأصناف (softmax) على حال الجواب — الاستراتيجيةُ
  ونوعُ ما قاله ورتبةُ يقينه وهل فُرض وهل سُئل — يولد بأوزانٍ صفرية (كلُّ الأنواع سواء) ويتعلّم من كلّ ردٍّ يُقرأ. وقيمةُ
  المكافأة المتوقَّعة لا تُحسَب هنا: يتوقّعها ناقدُ نواة المتكأ (`NucleusAccumbens.predict`) كما كان — فلا متنبّئان للشيء الواحد.
- **قراءةُ الردّ** (`read_reply`) **قواعدُ ظاهرة** كقراءة الحكم (`core/verdict.py`): هي إدراكُ سلوك الأب كما وصفه هو، لا قرارٌ
  يُتعلَّم. وما يتعلّم منها: المتنبّئ، ونواةُ المتكأ، والعقدُ القاعدية.

وأنواعُ الردّ ثمانية لا أربعة، لأن قرار الأب فصّل اثنين منها: المدحُ صريحٌ («أحسنت») أو ضمنيّ (**متابعة**: بنى على الجواب)،
والتصحيحُ صريحٌ («لا غلط») أو ضمنيّ (**إعادة** السؤال عن الموضوع نفسه، أو **تصويب** في كلامه: قال عن الموضوع غيرَ ما قاله زبير).
و**الشكر** صنفٌ وحده بقرار الأب (المرحلة ١): ليس حكماً على الجودة.

**وصار التوقّعُ يدخل الاختيار (2026-10-24، البند ١ من المرحلة ٣ بإذن صاحب المشروع)**: كان المتنبّئ يتوقّع ردَّك على ما قاله **بعد** أن
اختاره، فيُعرَض توقّعُه في الأثر ولا يمسّ قراراً. فصار يتخيّل ردَّك على كلّ استجابةٍ مسموحة **قبل** الاختيار (`advantages`): مكافأتُها
المتوقَّعة (`expected_reward`) ناقصاً متوسّطَها على المسموحات — ميزةٌ مركَّزة لا تُرجّح شيئاً حين تتساوى. وتُضاف الميزةُ إلى قيمة العقد
القاعدية بكسبٍ **متعلَّم يولد صفراً** (`gain`): يتعلّم من حكمك كم تصدق ميزةُ المتنبّئ فيما لم تحسبه قيمةُ العقد نفسُها (`learn_gain`،
انحدارٌ على خطأ العقد). فالوليدُ يختار كما كان بالبايت، ولا يميل حتى يثبت حكمُك أن توقّعَه يسبق قيمتَها.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple

import numpy as np

from ..core.net import Dense, softmax_cross_entropy_grad
from ..core.review import Rank
from ..core.tensor import Vec, softmax, vec
from ..core.types import STRATEGIES, OutputKind

type ReplyKind = Literal["مدح", "تصحيح", "متابعة", "إعادة", "تصويب", "سؤال", "تجاهل", "شكر"]

REPLY_KINDS: tuple[ReplyKind, ...] = ("مدح", "تصحيح", "متابعة", "إعادة", "تصويب", "سؤال", "تجاهل", "شكر")

#: مكافأةُ كلّ نوع: اتّجاهُها وحده — والضمنيُّ يُعلَّم بمعدّلٍ أقلّ (`IMPLICIT_RATE`) لا بقيمةٍ أصغر، كما قال الأب: «معدل تعلّم أقل».
#: والسؤالُ الجديد والتجاهلُ والشكرُ بلا مكافأة: لا يقولون شيئاً عن جودة الجواب — فلا تتعلّم منها نواةُ المتكأ ولا العقد.
REPLY_REWARD: dict[ReplyKind, float] = {
    "مدح": 1.0, "تصحيح": -1.0, "متابعة": 1.0, "إعادة": -1.0, "تصويب": -1.0, "سؤال": 0.0, "تجاهل": 0.0, "شكر": 0.0,
}
EXPLICIT: frozenset[ReplyKind] = frozenset({"مدح", "تصحيح"})
#: كم من معدّل الحكم الصريح يأخذ الضمنيّ — في نواة المتكأ والعقد القاعدية معاً
IMPLICIT_RATE = 0.3
#: سكوتٌ أطول من هذا بعد الجواب تجاهلٌ — ربعُ ساعة، كما يُعدّ تجاهلُ ما بادر به (`will.IGNORED_AFTER_S`)
IGNORE_AFTER_MS = 15 * 60_000.0

_KINDS: tuple[OutputKind, ...] = ("answer", "question", "admission", "acknowledge", "greeting", "initiative")
_RANKS: tuple[Rank, ...] = ("يقين", "راجح", "ضعيف")
#: الاستراتيجية، ونوعُ ما قاله، ورتبتُه، ثم «فُرض» و«سُئل»، ثم **ما فعلتَه أنت قبله** (نوعُ ردّك على جوابه السابق).
#: والأخيرُ قِيس لزومُه: بلاه لا يُفرَّق «سؤالٌ أوّل» عن «سؤالٍ أعدتَ صياغتَه» فيتساويان، وبعد الإعادة تنتقل غالباً إلى غيره.
FEATURES = len(STRATEGIES) + len(_KINDS) + len(_RANKS) + 2 + len(REPLY_KINDS)
#: خطوةُ الانحدار: عشرةُ ردودٍ متّسقة تكفي ليغلب نوعٌ واحد، ولا يقلبه ردٌّ واحدٌ شاذّ
FORECAST_LR = 0.25

#: ما تقوله كلُّ استراتيجيةٍ في الغالب (`Speech.kind`) — به يتخيّل ردَّك على ما لم يقله بعد. تقريبٌ معلَن: المراجعةُ قد تُسقط جواباً إلى
#: إقرار، وبروكا قد يستوضح بدل أن يجيب؛ والمتنبّئُ يتعلّم دائماً من الجواب الفعلي بنوعه الفعلي، والكسبُ لا يتعلّم ممّا غيّرته المراجعة.
KIND_OF: dict[str, OutputKind] = {
    "ANSWER_MEMORY": "answer",
    "ANSWER_GENERAL": "answer",
    "ASK_QUESTION": "question",
    "ADMIT": "admission",
    "ACKNOWLEDGE": "acknowledge",
    "GREET_BACK": "greeting",
}
#: قواعدُ أمانٍ معلَنة لا متعلَّمة (البند الثاني من «تعلّم الآلة أوّلاً»: لا هدفَ مُراقَباً لخطوة الكسب ولا لسقفه):
#: الكسبُ واحدٌ أقصى — «صدّق ميزةَ المتنبّئ كلَّها» — وما فوقه يضخّمها على ما تعلّمته العقد. وخطوتُه تُضرَب في الميزة نفسها (فرقُ
#: مكافآتٍ متوقَّعة، أقلُّ من واحدٍ في الغالب) وفي خطأ العقد: حكمٌ واحد يحرّكه قليلاً في الغالب، فلا يقلب ميلاً.
LEAN_CAP = 1.0
LEAN_LR = 0.1


def features(
    strategy: str, kind: str, rank: str | None, forced: bool, asked: bool, previous: str | None = None
) -> Vec:
    """حالُ الجواب كما يراه المتنبّئ — و`previous` نوعُ ردّك الذي جاء به هذا السؤال (None: لم يُقرأ)."""
    x = vec(FEATURES)
    if strategy in STRATEGIES:
        x[STRATEGIES.index(strategy)] = 1  # type: ignore[arg-type]
    base = len(STRATEGIES)
    if kind in _KINDS:
        x[base + _KINDS.index(kind)] = 1  # type: ignore[arg-type]
    base += len(_KINDS)
    if rank in _RANKS:
        x[base + _RANKS.index(rank)] = 1  # type: ignore[arg-type]
    base += len(_RANKS)
    x[base] = 1 if forced else 0
    x[base + 1] = 1 if asked else 0
    base += 2
    if previous in REPLY_KINDS:
        x[base + REPLY_KINDS.index(previous)] = 1  # type: ignore[arg-type]
    return x


@dataclass(slots=True, frozen=True)
class Forecast:
    """ما توقّعه قبل أن تردّ: احتمالُ كلّ نوع، وأرجحُها."""

    probs: tuple[float, ...]

    @property
    def kind(self) -> ReplyKind:
        return REPLY_KINDS[int(np.argmax(self.probs))]

    def of(self, kind: ReplyKind) -> float:
        return self.probs[REPLY_KINDS.index(kind)]

    def ar(self, top: int = 2) -> str:
        ranked = sorted(range(len(REPLY_KINDS)), key=lambda i: -self.probs[i])[:top]
        return "، ".join(f"{REPLY_KINDS[i]} {round(100 * self.probs[i])}٪" for i in ranked)


def expected_reward(forecast: Forecast) -> float:
    """ما يتوقّعه من مكافأةٍ لو قال هذا: احتمالُ كلّ نوعٍ في مكافأته (`REPLY_REWARD`)."""
    return float(sum(p * REPLY_REWARD[kind] for kind, p in zip(REPLY_KINDS, forecast.probs, strict=True)))


class ReplyForecaster:
    name = "anticipation"
    ar = "توقُّعُ الردّ"
    role = "قبل أن تردّ يتوقّع نوعَ ردّك، ويتعلّم من ردّك الفعلي كم أخطأ"

    __slots__ = ("_gain", "_grad", "_lessons", "_net")

    def __init__(self) -> None:
        # أوزانٌ صفرية: الوليدُ يرى الأنواعَ الثمانية سواءً، ولا يدّعي توقّعاً لم يتعلّمه
        self._net = Dense(FEATURES, len(REPLY_KINDS), "none", zero=True)
        self._grad: Vec = vec(len(REPLY_KINDS))
        self._lessons = 0
        # وكسبُ ميله في الاختيار يولد صفراً: لا يُرجّح بتوقّعه شيئاً حتى يصدّقه حكمُك
        self._gain = 0.0

    def forecast(self, x: Vec) -> Forecast:
        if x.size != FEATURES or not np.all(np.isfinite(x)):
            return Forecast(tuple(1 / len(REPLY_KINDS) for _ in REPLY_KINDS))
        probs = softmax(self._net.forward(x))
        if not np.all(np.isfinite(probs)) or probs.size != len(REPLY_KINDS):
            return Forecast(tuple(1 / len(REPLY_KINDS) for _ in REPLY_KINDS))
        return Forecast(tuple(float(p) for p in probs))

    def learn(self, x: Vec, kind: ReplyKind) -> float:
        """يتعلّم ما جاء فعلاً. يعيد مفاجأتَه قبل التعلّم بالبت: −log₂ احتمالِ ما جاء."""
        if x.size != FEATURES or kind not in REPLY_KINDS or not np.all(np.isfinite(x)):
            return 0.0
        probs = softmax(self._net.forward(x))
        surprise = -math.log2(max(float(probs[REPLY_KINDS.index(kind)]), 1e-9))
        softmax_cross_entropy_grad(probs, REPLY_KINDS.index(kind), self._grad)
        self._net.backward(self._grad)
        self._net.step_plain(FORECAST_LR)
        self._lessons += 1
        return surprise

    @property
    def lesson_count(self) -> int:
        return self._lessons

    # ————— التوقّعُ في الاختيار (البند ١ من المرحلة ٣) —————

    def advantages(self, xs: dict[str, Vec]) -> dict[str, float]:
        """ميزةُ كلّ استجابةٍ مسموحة: مكافأتُها المتوقَّعة ناقصاً متوسّطَها على المسموحات — قراءةٌ محضة.

        فارغٌ حين لا يُفاضَل (مسموحٌ واحد) أو لم يتعلّم المتنبّئ شيئاً بعد: أوزانٌ صفرية تتوقّع الأنواعَ سواءً فلا ميزةَ لأحد،
        ولا يُحسَب ما يُعرَف أنه صفر.
        """
        if len(xs) < 2 or self._lessons == 0:
            return {}
        values = {strategy: expected_reward(self.forecast(x)) for strategy, x in xs.items()}
        mean = sum(values.values()) / len(values)
        return {strategy: value - mean for strategy, value in values.items()}

    @property
    def gain(self) -> float:
        return self._gain

    def lean(self, advantage: float) -> float:
        """ما يُضاف إلى قيمة الاستجابة في العقد القاعدية: الكسبُ المتعلَّم في ميزتها."""
        lean = self._gain * advantage
        return lean if math.isfinite(lean) else 0.0

    def learn_gain(self, advantage: float | None, dopamine: float, lr: float = LEAN_LR) -> float:
        """حُكم على ما اختاره: يتعلّم الكسبُ كم تتنبّأ ميزةُ المتنبّئ بما فات قيمةَ العقد (دوبامينها). يعيد الكسبَ بعده.

        انحدارٌ على مربّع الخطأ (`دوبامين − كسب × ميزة`): إن صدقت الميزةُ فيما لم تحسبه العقد كبر الكسب، وإن كذبت أو لم تُفِد شيئاً
        صغر حتى الصفر. ولا ينزل تحته: ميزةٌ تكذب دائماً لا تُقلَب سلاحاً عكسياً، بل تُترك.
        """
        if advantage is None or not math.isfinite(advantage) or not math.isfinite(dopamine) or not math.isfinite(lr):
            return self._gain
        error = dopamine - self._gain * advantage
        self._gain = min(LEAN_CAP, max(0.0, self._gain + lr * error * advantage))
        return self._gain

    def save(self) -> dict[str, Any]:
        return {"net": self._net.save(), "lessons": self._lessons, "gain": self._gain}

    def load(self, state: Any) -> None:
        """دماغٌ حُفظ قبل المرحلة ٥ لا مفتاحَ له: يبقى المتنبّئ على ميلاده (الأنواعُ سواء)."""
        try:
            if not isinstance(state, dict):
                return
            if state.get("net"):
                self._net.load(state["net"])
            lessons = state.get("lessons")
            if isinstance(lessons, int) and not isinstance(lessons, bool) and lessons >= 0:
                self._lessons = lessons
            # ودماغٌ حُفظ قبل الكسب لا مفتاحَ له: يبقى صفراً كما وُلد
            gain = state.get("gain")
            if isinstance(gain, (int, float)) and not isinstance(gain, bool) and math.isfinite(gain):
                self._gain = min(LEAN_CAP, max(0.0, float(gain)))
        except Exception:
            return


class ReplyContext(NamedTuple):
    """ما يُقرأ به الردّ: الجوابُ المعلَّق كما كان، والكلامُ التالي كما فُهم."""

    #: موضوعُ الجواب المعلَّق ومحمولُه الذي جزم به، وطلبُه، وخزانتُه، واستراتيجيتُه — بمفاتيح الجُداري
    topic: str | None
    asserted: str | None
    request: str
    relation: str | None
    strategy: str
    #: الكلامُ التالي: أسؤالٌ هو، وموضوعُه وطلبُه، وما عُلِّم منه (موضوع، خزانة، محمول)، ومفاتيحُ ألفاظه
    asked: bool
    next_topic: str | None
    next_request: str
    taught: tuple[str, str, str] | None
    tokens: frozenset[str]
    #: كم مضى بين الجواب والردّ
    gap_ms: float


class ReadReply(NamedTuple):
    kind: ReplyKind
    why: str


def read_reply(c: ReplyContext) -> ReadReply | None:
    """نوعُ الردّ من سلوك الأب كما وصفه — أو None حين لا يُقرأ حكمٌ (كان آخرُ ما قاله زبير سؤالاً: ما بعده جوابٌ لا حكم)."""
    if c.strategy == "ASK_QUESTION" or c.request == "مُلتبس":
        return None
    if c.gap_ms > IGNORE_AFTER_MS:
        return ReadReply("تجاهل", f"سكتَّ {round(c.gap_ms / 60_000)} دقيقةً بعد جوابه")
    if c.asked:
        if c.topic and c.next_topic == c.topic and c.next_request == c.request:
            return ReadReply("إعادة", f"سألتَ عن «{c.topic}» نفسِه ثانيةً بصيغةٍ أخرى")
        if c.asserted and (c.next_topic == c.asserted or c.asserted in c.tokens):
            return ReadReply("متابعة", f"بنيتَ على جوابه فسألتَ عن «{c.asserted}»")
        if c.topic and c.next_topic == c.topic:
            return ReadReply("متابعة", f"تابعتَ عن «{c.topic}» بسؤالٍ آخر")
        return ReadReply("سؤال", "سألتَ عن شيءٍ آخر")
    if c.taught is not None and c.topic and c.taught[0] == c.topic:
        if c.asserted and c.taught[2] == c.asserted:
            return ReadReply("متابعة", f"قلتَ مثلَ ما قاله عن «{c.topic}»")
        if c.relation is None or c.taught[1] == c.relation:
            return ReadReply("تصويب", f"قلتَ عن «{c.topic}» غيرَ ما قاله — درسٌ وتصحيحٌ ضعيف")
    if (c.asserted and c.asserted in c.tokens) or (c.topic and c.topic in c.tokens):
        return ReadReply("متابعة", "بنيتَ على جوابه في كلامك")
    return ReadReply("تجاهل", "انتقلتَ إلى غيره بلا تعليق")


@dataclass(slots=True)
class ObservedReply:
    """ما جاء بعد الجواب، وكم أخطأ توقُّعُه فيه — يُعرَض للأب ويقرؤه القياس."""

    kind: ReplyKind
    why: str
    #: ما توقّعه من هذا النوع، ومفاجأتُه به بالبت
    expected: float
    surprise: float
    #: المكافأةُ ناقصَ ما توقّعه ناقدُ نواة المتكأ — None حين لا مكافأة (سؤال، تجاهل، شكر)
    reward_error: float | None
    #: أوصلت الإشارةُ نواةَ المتكأ والعقدَ القاعدية؟
    reached_accumbens: bool
    reached_ganglia: bool

    def ar(self) -> str:
        line = f"توقّع ردّك «{self.kind}» بـ{round(100 * self.expected)}٪ ({self.why}) — مفاجأتُه {self.surprise:.1f} بت"
        if self.reward_error is not None:
            line += f"، وخطأُ توقّع المكافأة {self.reward_error:+.2f}"
            if self.kind not in EXPLICIT:
                line += " (حكمٌ ضمنيّ: تعلّم بمعدّلٍ أقلّ من حكمك الصريح)"
        return line
