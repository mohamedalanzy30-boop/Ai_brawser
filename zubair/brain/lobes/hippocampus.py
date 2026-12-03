"""————— الحُصين: الذاكرة العرضية —————

كل ما يقوله الأب يُحفظ هنا حرفياً في اللحظة، لأن درساً واحداً يجب أن يكفي ليعرف.
الفهم يأتي بعدها في النوم، حين يُعاد هذا الحفظ على بقية الفصوص فيتحوّل إلى بنية.

ثلاثة قرارات بنيوية هي التي تحدّد إن كان هذا الفص سريعاً أم عبئاً:

١) المفاتيح في كتلة `float32` واحدة متّصلة (سعة × بُعد المعنى) لا في مصفوفة
   مصفوفات. البحث يمرّ على آلاف الذكريات في كل نبضة، ومصفوفة مصفوفات تعني آلاف
   القفزات المتباعدة في الذاكرة؛ والمعالج العصبي لا يستلم إلا كتلة متّصلة أصلاً،
   فأي بنية أخرى تعني نسخاً كاملاً قبل كل بحث.

٢) المفتاح يُخزَّن مُسوّى الطول. فيصير التشابه الجيبي ضرباً داخلياً مباشراً بلا
   قسمة ولا جذر تربيعي في كل مقارنة. ونُسوّي متجه الاستفهام كذلك، فتتساوى النتيجة
   سواء نفّذ منفذ الحساب ضرباً داخلياً عارياً أم تشابهاً جيبياً كاملاً: سلوك
   الحُصين لا يتغيّر باختلاف المسرّع تحته، وهذا شرط أن يكون الدماغ نفسه على كل جهاز.

٣) فهرس الذكرى في المصفوفة هو نفسه رقم شقّها في كتلة المفاتيح. كل حذف ملزَم بحفظ
   هذا التقابل، وإلا استُدعيت ذكرى بمفتاح ذكرى أخرى — وهو عطب لا يظهر في الاختبار
   السطحي بل يظهر بعد أشهر على شكل جواب لا علاقة له بالسؤال.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NamedTuple, NotRequired, TypedDict

import numpy as np

from ..core.compat import pick
from ..core.tensor import Rng, Vec, checked_vec, clamp, pack_vec, vec
from ..core.text import tokenize
from ..core.types import DIMS, INTENTS, Episode

if TYPE_CHECKING:
    from ..core.types import Accelerator, ComputePort
    from .syntax import RelationKind

#: بُعد المعنى — يُثبَّت في ثابت محلّي لأنه يدخل كل حساب عنوان في كتلة المفاتيح.
D = DIMS.meaning

# ————— أوزان أولوية الإعادة في النوم —————
#
# الشرط الذي بُنيت عليه هذه الأرقام: وزن الخطأ وحده (٤) أكبر من مجموع أقصى ما
# تعطيه الحداثة والطرافة (١٫٥ + ١). أي أن ذكرى أخطأ فيها تسبق دائماً ذكرى أصاب
# فيها، مهما كانت الثانية أحدث وأقلّ إعادة. هذا مقصود: النوم عند الدماغ الحقيقي
# ليس مراجعة متساوية للماضي بل إعادة مكثّفة لما لم يُتقَن.
REPLAY_ERROR = 4
REPLAY_RECENCY = 1.5
REPLAY_NOVELTY = 1
#: ————— والوزنُ العاطفي و«غيرُ المحلول» (2026-10-18) —————
#: ما هزّه أكثر يُعاد أكثر (`Episode.intensity`)، وما لم يُحَلّ بعد يطفو في الليل (`open_memory` يمرّره الدماغ: نزاعٌ قائم أو
#: سؤالٌ لا يعرف جوابه). والشرطُ أعلاه باقٍ: ١٫٥ + ١ + ٠٫٥ + ٠٫٧٥ = ٣٫٧٥ < ٤ — الخطأُ وحده يغلب ما سواه مجتمعاً.
#: **والأرقامُ ثوابتُ لسببٍ مقيس** (البند الثاني من «تعلّم الآلة أوّلاً»): لا هدفَ مُراقَباً يقول «هذا الوزنُ أصحّ» —
#: كالانتورينالية التي بقيت عدّاً لأن جِدّةً متعلَّمة لا حكمَ يصدّقها.
REPLAY_EMOTION = 0.5
REPLAY_OPEN = 0.75


@dataclass(slots=True)
class Recall:
    episodes: list[Episode] = field(default_factory=list)
    scores: list[float] = field(default_factory=list)
    best: Episode | None = None
    best_score: float = 0.0


class HippocampusState(TypedDict):
    capacity: int
    #: بُعد المعنى وقت الحفظ — به يُرفض دماغ حُفظ بأبعاد أخرى بدل أن يُقرأ خطأً
    meaning_dim: int
    next_id: int
    episodes: list[dict[str, Any]]


class _Span(NamedTuple):
    min: float
    span: float


def _unpack_vector(packed: str, dim: int) -> list[float] | None:
    """ويُرجِع None لما لا يُفكّ: ذكرى بلا معنىً لا تُستدعى، فتركُها أصدق من حفظها."""
    checked = checked_vec(packed, dim)
    return [float(x) for x in checked] if checked is not None else None


def _write_unit(src: Sequence[float] | Vec, out: np.ndarray, offset: int, dim: int) -> None:
    """يكتب متجهاً مُسوّى الطول في `out` بدءاً من `offset` بطول `dim` بالضبط.

    هذه هي البوابة الوحيدة التي تدخل بها الأرقام كتلة المفاتيح، ولذلك كل الحراسات
    مجموعة فيها: طول مختلف، وقيمة غير منتهية، ومتجه صفري. متجه واحد فيه NaN لا
    يُفسد مقارنته وحدها بل يُفسد ترتيب الذكريات كلها.
    """
    block = np.asarray(src, dtype=np.float32)
    n = min(dim, block.size)
    window = np.where(np.isfinite(block[:n]), block[:n], 0).astype(np.float32)
    out[offset : offset + n] = window
    # معنى أقصر من البُعد يُكمَّل أصفاراً: الأصفار لا تُسهم في الضرب الداخلي فلا
    # تُحرّف التشابه
    out[offset + n : offset + dim] = 0
    square = float(np.dot(window.astype(np.float64), window.astype(np.float64)))
    if square == 0:
        return  # متجه صفري لا اتجاه له، وتسويته قسمة على صفر
    out[offset : offset + dim] *= np.float32(1 / math.sqrt(square))


def _sane_reward(reward: Any) -> float:
    """مكافأة غير منتهية تجعل قيمة البقاء NaN فيصير النسيان اعتباطياً — تُصفَّر بلا ضجيج."""
    if isinstance(reward, (int, float)) and not isinstance(reward, bool) and math.isfinite(reward):
        return clamp(float(reward), -1, 1)
    return 0.0


def _sane_number(value: Any, fallback: float) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return fallback


def _sane_unit(value: Any, fallback: float) -> float:
    """عددٌ في [0,1] أو البديل: جِدّةٌ من ملفٍّ محفوظ لا تُصدَّق قبل أن تُفحص."""
    return clamp(_sane_number(value, fallback), 0.0, 1.0)


def _as_text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


#: كم مرّةَ إعادةٍ في النوم تُرقّي الذكرى فوق النسيان.
CONSOLIDATED = 3


def protected_memory(episode: Episode) -> bool:
    """————— الطبقة التي لا تُنسى —————

    كان النسيان يُقيَّم بـ«المكافأة + الإعادات + الحداثة»، ويُنسى الأدنى. وذاك
    **بعينه** ما يحذف النادرَ المهمّ: درسٌ علّمه أبوه مرّةً واحدة، لم يُسأل عنه
    فلم يُحكَم عليه، ولم يُعَد في نومٍ لأنه لم يُذكر — فقيمتُه أدنى ما في
    الحُصين، وهو قد يكون اسم أمّه.

    والحمايةُ ليست بالقيمة بل بالنوع، وشرطاها ظاهران لا مُقدَّران:

     ١) **ما حكم عليه الأب**: كلُّ ذكرى لها مكافأة — مدحاً أو تصحيحاً — لا تُنسى.
        لأن حكمه هو الإشارة الوحيدة التي لا يملكها زبير من نفسه، وحذفُ ما حُكم
        عليه حذفٌ للتعليم نفسه.
     ٢) **وما رسخ بالتثبيت**: ما أُعيد في النوم مراراً صار معرفةً لا حادثة، وهذه
        هي «الترقية إلى طبقةٍ لا تُنسى» بالتكرار.
    """
    if episode.reward != 0:
        return True
    return episode.replays >= CONSOLIDATED


class Hippocampus:
    name = "hippocampus"
    ar = "الحُصين"
    role = "يحفظ كل درس كذكرى كاملة، ويستدعي أشبهها بما تقوله الآن، ويُعيدها في النوم"

    __slots__ = ("_capacity", "_episodes", "_keys", "_next_id", "_query")

    def __init__(self, capacity: int = DIMS.episodes) -> None:
        """السعة قابلة للحقن كي يُختبر النسيان بأربع ذكريات لا بأربعة آلاف،
        والافتراضي هو `DIMS.episodes` كما في العقد.
        """
        self._capacity = max(1, int(_sane_number(capacity, DIMS.episodes)))
        #: كتلة المفاتيح كاملة السعة، تُملأ تدريجياً — الحجز مرة واحدة يمنع نسخ
        #: الكتلة كلما كبرت
        self._keys = vec(self._capacity * D)
        #: متجه الاستفهام المُسوّى، مخزن ثابت كي لا تُخصَّص ذاكرة في كل نبضة
        self._query = vec(D)
        self._episodes: list[Episode] = []
        self._next_id = 1

    @property
    def count(self) -> int:
        return len(self._episodes)

    @property
    def all(self) -> tuple[Episode, ...]:
        return tuple(self._episodes)

    @property
    def capacity(self) -> int:
        return self._capacity

    def store(
        self,
        *,
        said: str,
        tokens: Sequence[str],
        meaning: Sequence[float] | Vec,
        intent: Any,
        subject: str | None,
        object: str | None,
        relation: RelationKind | None = None,
        replied: str | None = None,
        reward: float = 0.0,
        tick: float = 0,
        novelty: float = 1.0,
        feeling: str | None = None,
        intensity: float = 0.0,
        valence: float = 0.0,
        about: str | None = None,
        asked: str | None = None,
    ) -> Episode:
        if len(self._episodes) >= self._capacity:
            self._forget_weakest()

        slot = len(self._episodes)
        _write_unit(meaning, self._keys, slot * D, D)

        # تُنسَخ المصفوفتان لا تُشار إليهما: المُوصِل يمرّر عادةً مخزناً يُعاد
        # استخدامه في النبضة التالية، والإشارة إليه تعني ذكرى تتغيّر بعد أن حُفظت
        episode = Episode(
            id=self._next_id,
            said=said,
            tokens=tuple(tokens),
            meaning=[float(x) for x in meaning],
            intent=intent,
            subject=subject,
            object=object,
            relation=relation,
            replied=replied,
            reward=_sane_reward(reward),
            tick=int(_sane_number(tick, 0)),
            replays=0,
            novelty=_sane_unit(novelty, 1.0),
            feeling=feeling if isinstance(feeling, str) else None,
            intensity=_sane_unit(intensity, 0.0),
            valence=clamp(_sane_number(valence, 0.0), -1.0, 1.0),
            about=_as_text(about),
            asked=_as_text(asked),
        )
        self._next_id += 1
        self._episodes.append(episode)
        return episode

    def recall(self, meaning: Vec, k: int, compute: ComputePort) -> Recall:
        if not self._episodes:
            return Recall()
        _write_unit(meaning, self._query, 0, D)
        scores = compute.similarities(self._query, self._keys, len(self._episodes), D)
        return self._rank(scores, k)

    async def recall_fast(self, meaning: Vec, k: int, accel: Accelerator) -> Recall:
        """الطريق نفسه عبر المسرّع: مقارنة معنى واحد بكل الذكريات هي العملية
        الوحيدة التي تستحقّ المعالج العصبي فعلاً، ولذلك هي وحدها غير متزامنة.
        """
        if not self._episodes:
            return Recall()
        _write_unit(meaning, self._query, 0, D)
        scores = await accel.similarities(self._query, self._keys, len(self._episodes), D)
        return self._rank(scores, k)

    def annotate(self, tick: int, replied: str | None, reward: float) -> Episode | None:
        # البحث من الأحدث: حكم الأب يقع على نبضة قريبة، ولو تكرّرت النبضة
        # فالمقصودة هي الأخيرة لا الأولى
        for episode in reversed(self._episodes):
            if episode.tick == tick:
                episode.replied = replied
                episode.reward = _sane_reward(reward)
                return episode
        return None

    def feel(self, tick: int, feeling: str | None, intensity: float, valence: float) -> Episode | None:
        """ما شعر به من حكم أبيه يُلحَق بذكرى الجواب المحكوم عليه — إن كان أشدَّ ممّا حُفظت به. فالتصحيحُ يجعل ذكرى
        السؤال مشحونةً بعد أن حُفظت هادئة، ولا يُطفئ مدحٌ هادئٌ ذكرى هزّته."""
        strength = _sane_unit(intensity, 0.0)
        for episode in reversed(self._episodes):
            if episode.tick == tick:
                if strength > episode.intensity:
                    episode.feeling = feeling if isinstance(feeling, str) else None
                    episode.intensity = strength
                    episode.valence = clamp(_sane_number(valence, 0.0), -1.0, 1.0)
                return episode
        return None

    def replay_batch(
        self, count: int, rng: Rng, open_memory: Callable[[Episode], bool] | None = None
    ) -> list[Episode]:
        wanted = max(0, int(_sane_number(count, 0)))
        n = len(self._episodes)
        if wanted == 0 or n == 0:
            return []

        out: list[Episode] = []
        # «غيرُ المحلول» يُسأل عنه مرّةً للذكرى لا في كل سحبة: لا يتغيّر في الليلة
        unresolved = [bool(open_memory(e)) for e in self._episodes] if open_memory is not None else [False] * n
        for _ in range(wanted):
            # تُحسب الأوزان في كل سحبة لا مرة واحدة قبل الحلقة: كل إعادة تُنقص
            # أولوية ما أُعيد، فتتوزّع دورة النوم على ذكريات مختلفة بدل أن تُعيد
            # الأقوى مراراً. الكلفة (عدد الإعادات × عدد الذكريات) مقبولة لأن
            # النوم ليس مسار نبضة.
            span = self._tick_span()
            weights = [0.0] * n
            total = 0.0
            for i, episode in enumerate(self._episodes):
                recency = (episode.tick - span.min) / span.span
                # وجِدّةُ اللحظة (الانتورينالية) تُرجِّح: جملةٌ مكرّرة حرفياً تُعاد أقلَّ من درسٍ جديد. والحدُّ
                # الأعلى للحدّ كلِّه يبقى `REPLAY_NOVELTY` فلا ينكسر شرطُ أن يغلب الخطأُ مجموعَ الباقي.
                weight = (
                    1
                    + REPLAY_ERROR * max(0.0, -episode.reward)
                    + REPLAY_RECENCY * recency
                    + REPLAY_NOVELTY * (0.5 + 0.5 * episode.novelty) / (1 + episode.replays)
                    + REPLAY_EMOTION * episode.intensity
                    + (REPLAY_OPEN if unresolved[i] else 0.0)
                )
                weights[i] = weight
                total += weight

            # الاختيار المرجّح بالمرور على المجموع التراكمي؛ الافتراضي الأخير
            # يحمي من خطأ التقريب حين يقع الحدّ على المجموع بالضبط
            mark = rng.next() * total
            picked = n - 1
            for i in range(n):
                mark -= weights[i]
                if mark <= 0:
                    picked = i
                    break

            episode = self._episodes[picked]
            episode.replays += 1
            out.append(episode)

        return out

    def save(self) -> HippocampusState:
        return {
            "capacity": self._capacity,
            "meaning_dim": D,
            "next_id": self._next_id,
            # نسخ صريح: لقطة الحفظ لا يجوز أن تتغيّر لو تعلّم زبير شيئاً قبل أن تُكتب
            #
            # والذكرى تختلف عمّا في الذاكرة في حقلين، وهذا الفرق قِيسَ لا قُدِّر:
            # **المعنى** يُكتب حروفاً مضغوطة لا مصفوفةَ أرقام — ذكرى واحدة كانت
            # ٤٩٠٠ بايت على الجهاز. و**الرموز** لا تُكتب أصلاً: تُشتقّ من النصّ
            # المحفوظ بالتجزئة نفسها التي وُلدت منها. وما يُشتقّ لا يُخزَّن.
            "episodes": [
                {
                    "id": e.id,
                    "said": e.said,
                    "m": pack_vec(e.meaning),
                    "intent": e.intent,
                    "subject": e.subject,
                    "object": e.object,
                    "relation": e.relation,
                    "replied": e.replied,
                    "reward": e.reward,
                    "tick": e.tick,
                    "replays": e.replays,
                    "novelty": e.novelty,
                    # ووزنُها العاطفي وما سُئل عنه: يُكتبان حين يكونان — ذكرى هادئةٌ لا تحمل شيئاً زائداً على الجهاز
                    **({"feel": [e.feeling, e.intensity, e.valence]} if e.intensity > 0 else {}),
                    **({"about": e.about, "asked": e.asked} if e.about else {}),
                }
                for e in self._episodes
            ],
        }

    def load(self, state: HippocampusState | Any) -> None:
        restored: list[Episode] | None = None
        next_id = 1

        try:
            if not isinstance(state, dict):
                return
            # بُعد معنى مختلف يعني دماغاً بُنِيَ بأبعاد أخرى: مفاتيحه لا تُقارَن
            # بمفاتيحنا فتُتجاهل الحالة كلها ويُبقى على التهيئة
            if pick(state, "meaning_dim") != D:
                return
            saved = state.get("episodes")
            if not isinstance(saved, list):
                return

            kept: list[Episode] = []
            for raw in saved:
                if not isinstance(raw, dict):
                    continue
                # المضغوطة أوّلاً، ثم صورةُ الأدمغة المحفوظة قبل الضغط — لا
                # يُفقَد دماغٌ قديم لأن صيغة الحفظ تغيّرت.
                packed = raw.get("m")
                legacy = raw.get("meaning")
                if isinstance(packed, str):
                    meaning = _unpack_vector(packed, D)
                elif isinstance(legacy, list):
                    meaning = [float(_sane_number(v, 0)) for v in legacy]
                else:
                    meaning = None
                if meaning is None or len(meaning) != D:
                    continue  # ذكرى بأبعاد غريبة تُترك بصمت
                raw_id = int(_sane_number(raw.get("id"), 0))
                said = raw.get("said") if isinstance(raw.get("said"), str) else ""
                intent = raw.get("intent")
                # والوزنُ العاطفي: ذكرى محفوظةٌ قبله (أو بقيمٍ معطوبة) تُقرأ بلا شعورٍ معروف — لا يُخمَّن لها شعور
                felt = raw.get("feel")
                felt = felt if isinstance(felt, list) and len(felt) == 3 else [None, 0.0, 0.0]
                kept.append(
                    Episode(
                        id=raw_id if raw_id > 0 else len(kept) + 1,
                        said=said,
                        # الرموز تُشتقّ من النصّ بالتجزئة نفسها: ما يُشتقّ لا يُخزَّن
                        tokens=tuple(tokenize(said)),
                        meaning=meaning,
                        intent=intent if intent in INTENTS else "UNKNOWN",
                        subject=_as_text(raw.get("subject")),
                        object=_as_text(raw.get("object")),
                        # وذكرى محفوظةٌ قبل إضافة الحقل تُقرأ بلا علاقة: لا
                        # تُخمَّن لها علاقةٌ، فالتخمين هو ما أتلف الخزائن أوّلاً.
                        relation=raw.get("relation"),
                        replied=_as_text(raw.get("replied")),
                        reward=_sane_reward(raw.get("reward")),
                        tick=int(_sane_number(raw.get("tick"), 0)),
                        replays=max(0, int(_sane_number(raw.get("replays"), 0))),
                        # ودماغٌ محفوظ قبل الحقل: جِدّةٌ كاملة، فلا يُنسى بسببه شيءٌ لم يكن يُنسى
                        novelty=_sane_unit(raw.get("novelty"), 1.0),
                        feeling=_as_text(felt[0]),
                        intensity=_sane_unit(felt[1], 0.0),
                        valence=clamp(_sane_number(felt[2], 0.0), -1.0, 1.0),
                        about=_as_text(raw.get("about")),
                        asked=_as_text(raw.get("asked")),
                    )
                )

            # دماغ محفوظ بسعة أكبر من سعة هذه النسخة: نُبقي الأحدث لأن الأقدم هو
            # ما كان سيُنسى أولاً على أي حال
            restored = kept[-self._capacity :] if len(kept) > self._capacity else kept
            for episode in restored:
                next_id = max(next_id, episode.id + 1)
            next_id = max(next_id, int(_sane_number(pick(state, "next_id"), 1)))
        except Exception:
            # حالة معطوبة بأي شكل لم نتوقّعه: الاستثناء هنا يعني فقدان دماغ زبير
            # كله، فنُبقيه كما هو ونصمت
            restored = None

        if restored is None:
            return

        # الالتزام دفعة واحدة بعد نجاح القراءة كلها: حالة نصف محمّلة أسوأ من حالة
        # لم تُحمّل
        self._keys.fill(0)
        self._episodes = restored
        for i, episode in enumerate(restored):
            _write_unit(episode.meaning, self._keys, i * D, D)
        self._next_id = next_id

    def _rank(self, scores: Vec, k: int) -> Recall:
        """أعلى `k` تشابهاً مرتّبةً تنازلياً."""
        n = min(len(self._episodes), scores.size)
        want = min(n, max(0, int(_sane_number(k, 0))))
        if want == 0:
            return Recall()

        # NaN من مسرّع خارجي لا يجوز أن يتصدّر الترتيب، فيُدفَع إلى القاع
        window = np.asarray(scores[:n], dtype=np.float64)
        window = np.where(np.isfinite(window), window, -np.inf)
        # `argpartition` تأخذ أعلى `want` بكلفة خطّية ثم يُفرَز هؤلاء وحدهم —
        # أرخص بمراتب من فرز آلاف الذكريات في كل نبضة
        if want < n:
            top = np.argpartition(-window, want - 1)[:want]
        else:
            top = np.arange(n)
        top = top[np.argsort(-window[top], kind="stable")]

        episodes = [self._episodes[int(i)] for i in top]
        top_scores = [float(window[int(i)]) for i in top]
        return Recall(
            episodes=episodes,
            scores=top_scores,
            best=episodes[0] if episodes else None,
            best_score=top_scores[0] if top_scores else 0.0,
        )

    def _forget_weakest(self) -> None:
        """النسيان الانتقائي: قيمة البقاء = |المكافأة| + عدد الإعادات + الحداثة،
        ويُنسى الأدنى. المكافأة بقيمتها المطلقة لأن الخطأ الموسوم قيمة تعليمية
        كالمدح تماماً، والنسيان بالأقدمية وحدها خطأ فادح: أول ما علّمه أبوه قد
        يكون أهمّ ما علّمه.
        """
        n = len(self._episodes)
        if n == 0:
            return
        span = self._tick_span()
        worst = -1
        worst_value = math.inf
        for i, episode in enumerate(self._episodes):
            if protected_memory(episode):
                continue
            recency = (episode.tick - span.min) / span.span
            # + الجِدّة: بين ذكريين متساويتين في الباقي يُنسى المكرَّرُ حرفياً قبل الجديد
            # + الوزنُ العاطفي: وما هزّه يُنسى بعد ما مرّ عليه هادئاً (2026-10-18)
            value = abs(episode.reward) + episode.replays + recency + episode.novelty + episode.intensity
            if value < worst_value:
                worst_value = value
                worst = i
        # ————— وإن كانت كلُّها محميّة —————
        # فالأقدمُ من المحميّات يسقط. ولا يُمنَع الحفظ: دماغٌ يرفض أن يتعلّم لأن
        # ذاكرته امتلأت بالمحميّ أسوأ من دماغٍ ينسى أقدم ما حُمي.
        if worst < 0:
            worst = 0
        self._remove_at(worst)

    def drop_where(self, predicate: Callable[[Episode], bool]) -> int:
        """يُسقط كلَّ ذكرى يصدق عليها الشرط (الدبقيّات: معنىً غيرُ منتهٍ). يعيد كم أُسقط."""
        dropped = 0
        for index in range(len(self._episodes) - 1, -1, -1):
            if predicate(self._episodes[index]):
                self._remove_at(index)
                dropped += 1
        return dropped

    def latest_lessons(self) -> dict[tuple[str, str], int]:
        """آخرُ ذكرى تعليمٍ لكل (موضوع، علاقة): رقمُها.

        بها يعرف النومُ أيَّ الدروس **حلّ محلّه غيرُه**: من علّم «الكركدن حيوان» ثم «الكركدن نبات» فالدرسُ
        الأول سُبق، وإعادتُه في النوم تُحيي قولاً تركه الأب. والأحدثُ بالرقم لا بالنبضة (ذكريتان قد تشتركان في
        نبضة).
        """
        latest: dict[tuple[str, str], int] = {}
        for episode in self._episodes:
            if episode.subject and episode.object and episode.relation:
                latest[(episode.subject, episode.relation)] = episode.id
        return latest

    @property
    def protected_count(self) -> int:
        """كم ذكرى لا تُنسى الآن — يُعرَض للأب كي لا تكون الحماية دعوى."""
        return sum(1 for episode in self._episodes if protected_memory(episode))

    def _remove_at(self, index: int) -> None:
        n = len(self._episodes)
        # إزاحة ذيل الكتلة نقلَ كتلةٍ واحد لا بحلقة: تحفظ تقابل الفهرس بين
        # المصفوفة والمفاتيح، وتُبقي الترتيب الزمني كما هو فيقرأ الأب ذكرياته
        # بالترتيب الذي علّمه بها
        self._keys[index * D : (n - 1) * D] = self._keys[(index + 1) * D : n * D]
        self._keys[(n - 1) * D : n * D] = 0
        self._episodes.pop(index)

    def _tick_span(self) -> _Span:
        """مدى النبضات الحاضر، ليصير عمر الذكرى نسبةً في [0,1] لا رقماً مطلقاً
        يكبر بلا حدّ.
        """
        if not self._episodes:
            return _Span(0.0, 1.0)
        low = min(e.tick for e in self._episodes)
        high = max(e.tick for e in self._episodes)
        if not math.isfinite(low) or not math.isfinite(high):
            return _Span(0.0, 1.0)
        # ذكريات كلها في نبضة واحدة: المدى صفر، والقسمة عليه تُنتج NaN فيصير
        # الترتيب اعتباطياً
        return _Span(float(low), float(max(1, high - low)))


# ————— القشرة الانتورينالية (بوابة الحُصين) —————
#
# في الدماغ الحقيقي تقع هذه القشرة بين الفصّ الصدغي والحُصين، وهي البوابة الوحيدة
# تقريباً التي تربطهما. ما مرّ منها دخل الحُصين، وما حُجب لم يُختزَن.
#
# ووظيفتها هنا: لا تخزّن كلَّ ما يُقال — فالطفل الذي يختزن كلَّ كلمة يسمعها يملأ
# ذاكرته بالضجيج. تقيس الجِدّة، والجِدّةُ **خطأُ تنبّؤ** (المرحلة ٥، 2026-10-17): قبل أن تكتمل
# جملتُك يتوقّع قصدَك وكلَّ كلمةٍ بما قبلها، ومفاجأتُه بما قلتَ فعلاً هي جِدّتُها. وكانت عدّاً
# (نسبةَ ما لم يُرَ من الرموز) فقِيس على نسخة دماغ الأب: ألفاظٌ معروفة في تركيبٍ لم يُسمع
# جِدّتُها **صفر** كالجملة المكرّرة حرفاً. وبالتنبّؤ تفترقان: المكرّرُ متوقَّعٌ، والتركيبُ الجديد لا.
#
# وما تقرّره الجِدّة كما كان: ما يُعاد في النوم وما يُنسى آخراً (`replay_batch`، `_forget_weakest`).
# **ولم تُجعَل بوّابةً تمنع الحفظ** — قِيس قبلها: حكمُ الأب يُلحَق بالذكرى بنبضتها، فذكرى غائبةٌ تُسقط حكمَه.
#
# والتنبّؤُ تعلّمٌ إحصائيّ لا قاعدة (تحت «تعلّمُ الآلة أوّلاً»): عدُّ أزواج الكلمات المتتالية وانتقالات القصد من
# كلامك، بتنعيمٍ يرجع إلى عدّ الكلمة وحدها حيث لا زوج — والكلمةُ التي لم تُسمع قطّ مفاجأتُها كاملة.

#: بدايةُ الجملة رمزاً: ما يُتوقَّع أن تبدأ به
START = "\x02"
#: تنعيمُ عدّ الكلمة وحدها (لابلاس)، ووزنُ الرجوع إليه حيث يقلّ ما سُمع بعد الكلمة السابقة
UNIGRAM_ALPHA = 1.0
BIGRAM_BACKOFF = 2.0
#: تنعيمُ انتقالات القصد
INTENT_ALPHA = 1.0
#: سقفُ الأزواج المحفوظة: فوقه يُنسى ما سُمع مرّةً واحدة
PAIRS_CAP = 60_000


class EntorhinalState(TypedDict):
    seen: dict[str, int]
    #: أزواجُ الكلمات المتتالية «سابقة\tلاحقة» ← عددها، وانتقالاتُ القصد «سابق\tلاحق» — يغيبان في دماغٍ قبل المرحلة ٥
    pairs: NotRequired[dict[str, int]]
    intents: NotRequired[dict[str, int]]
    last_intent: NotRequired[str]


class Expectation(NamedTuple):
    """ما توقّعه قبل أن تتكلّم: أرجحُ قصدٍ وأرجحُ كلمةٍ تبدأ بها، باحتماليهما."""

    intent: str | None
    intent_p: float
    first_word: str | None
    first_word_p: float


class Entorhinal:
    name = "entorhinal"
    ar = "القشرة الانتورينالية"
    role = "بوابة الحُصين: يتوقّع قصدك وكلماتك قبل أن تكمل، ومفاجأتُه بما قلت هي جِدّة اللحظة"

    __slots__ = ("_follow", "_intent_from", "_intents", "_last_intent", "_n", "_pairs", "_seen", "_starts")

    def __init__(self) -> None:
        self._seen: dict[str, int] = {}
        self._n = 0
        self._pairs: dict[str, int] = {}
        #: كم مرّةً جاءت الكلمةُ سابقةً لغيرها (ومنها بدايةُ الجملة)
        self._follow: dict[str, int] = {}
        #: ما تبدأ به جملُك: الكلمة ← عددها — فهرسٌ صغير لـ`expectation` بدل المرور على الأزواج كلِّها (قِيس: ٧٫٧ مث عند السقف)
        self._starts: dict[str, int] = {}
        self._intents: dict[str, int] = {}
        self._intent_from: dict[str, int] = {}
        self._last_intent = START

    # ————— التنبّؤ —————

    def _p_word(self, prev: str, word: str) -> float:
        vocab = len(self._seen)
        unigram = (self._seen.get(word, 0) + UNIGRAM_ALPHA) / (self._n + UNIGRAM_ALPHA * (vocab + 1))
        after = self._follow.get(prev, 0)
        if not after:
            return unigram
        weight = after / (after + BIGRAM_BACKOFF)
        bigram = self._pairs.get(f"{prev}\t{word}", 0) / after
        return weight * bigram + (1 - weight) * unigram

    def _p_intent(self, intent: str) -> float:
        out = self._intent_from.get(self._last_intent, 0)
        seen = self._intents.get(f"{self._last_intent}\t{intent}", 0)
        return (seen + INTENT_ALPHA) / (out + INTENT_ALPHA * len(INTENTS))

    def novelty(self, tokens: Sequence[str], intent: str | None = None) -> float:
        """جِدّةُ الجملة: مفاجأتُه بكلّ كلمةٍ بعد ما قبلها (ومعها مفاجأتُه بالقصد إن أُعطي)، من صفرٍ إلى واحد.

        وحدةُ القياس مفاجأةُ كلمةٍ لم تُسمع قطّ: هي الواحد، فجملةٌ ألفاظُها كلُّها جديدة جِدّتُها واحدٌ كما كانت، والمتوقَّعةُ تمام
        التوقّع صفر. وجملةٌ بلا رموز جِدّتها متوسطة: الصمت غير مألوف من طفل.
        """
        if not tokens:
            return 0.5
        vocab = len(self._seen)
        unseen = UNIGRAM_ALPHA / (self._n + UNIGRAM_ALPHA * (vocab + 1))
        unit = -math.log2(unseen)
        parts: list[float] = []
        prev = START
        for token in tokens:
            if unit <= 0:
                parts.append(0.0 if token in self._seen else 1.0)
            else:
                surprise = -math.log2(max(self._p_word(prev, token), 1e-12))
                parts.append(min(1.0, surprise / unit))
            prev = token
        if intent in INTENTS:
            parts.append(min(1.0, -math.log2(self._p_intent(intent)) / math.log2(len(INTENTS))))
        return clamp(sum(parts) / len(parts), 0.0, 1.0)

    def expectation(self) -> Expectation:
        """ما يتوقّعه قبل كلامك التالي — يُعرَض في الأثر."""
        intent, intent_p = None, 0.0
        for candidate in INTENTS:
            p = self._p_intent(candidate)
            if p > intent_p:
                intent, intent_p = candidate, p
        word, word_p = None, 0.0
        after = self._follow.get(START, 0)
        if after and self._starts:
            word = max(self._starts, key=lambda w: (self._starts[w], w))
            word_p = self._starts[word] / after
        return Expectation(intent, intent_p, word, word_p)

    # ————— التعلّم —————

    def record(self, tokens: Sequence[str], intent: str | None = None) -> None:
        """سجّل ما قيل: كلماتُه وأزواجُها وقصدُه — يُستدعى بعد تخزين الذكرى لا قبلها."""
        for token in tokens:
            self._seen[token] = self._seen.get(token, 0) + 1
            self._n += 1
        self._learn_sequence(tokens, intent)

    def _learn_sequence(self, tokens: Sequence[str], intent: str | None) -> None:
        prev = START
        for token in tokens:
            key = f"{prev}\t{token}"
            self._pairs[key] = self._pairs.get(key, 0) + 1
            self._follow[prev] = self._follow.get(prev, 0) + 1
            if prev == START:
                self._starts[token] = self._starts.get(token, 0) + 1
            prev = token
        if intent in INTENTS:
            key = f"{self._last_intent}\t{intent}"
            self._intents[key] = self._intents.get(key, 0) + 1
            self._intent_from[self._last_intent] = self._intent_from.get(self._last_intent, 0) + 1
            self._last_intent = intent
        if len(self._pairs) > PAIRS_CAP:
            self._forget_rare_pairs()

    def _forget_rare_pairs(self) -> None:
        for key in [k for k, v in self._pairs.items() if v <= 1]:
            del self._pairs[key]
        self._recount_follow()

    def _recount_follow(self) -> None:
        self._follow, self._starts = {}, {}
        for key, count in self._pairs.items():
            prev, _, word = key.partition("\t")
            self._follow[prev] = self._follow.get(prev, 0) + count
            if prev == START:
                self._starts[word] = self._starts.get(word, 0) + count

    def seed(self, sequences: Sequence[tuple[Sequence[str], str | None]]) -> int:
        """دماغٌ حُفظ قبل المرحلة ٥: تُبنى أزواجُه وانتقالاتُ قصده من ذكرياته بترتيبها — والكلماتُ عُدّت من قبل فلا تُعدّ ثانيةً.

        يعيد كم جملةً تعلّم منها. ولا يُستدعى على دماغٍ له أزواج."""
        if self._pairs:
            return 0
        learned = 0
        for tokens, intent in sequences:
            if tokens:
                self._learn_sequence(tokens, intent)
                learned += 1
        return learned

    @property
    def has_sequences(self) -> bool:
        return bool(self._pairs)

    def save(self) -> EntorhinalState:
        return {
            "seen": dict(self._seen),
            "pairs": dict(self._pairs),
            "intents": dict(self._intents),
            "last_intent": self._last_intent,
        }

    def load(self, state: EntorhinalState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return

            def counts(raw: Any) -> dict[str, int]:
                if not isinstance(raw, dict):
                    return {}
                return {
                    k: int(v)
                    for k, v in raw.items()
                    if isinstance(k, str)
                    and isinstance(v, (int, float))
                    and not isinstance(v, bool)
                    and math.isfinite(v)
                    and v > 0
                }

            seen = state.get("seen")
            if isinstance(seen, dict):
                self._seen = counts(seen)
            # و«total» في دماغٍ قديم عدّادٌ لا يقرؤه أحد (حُذف 2026-10-13): يُتجاهَل
            self._n = sum(self._seen.values())
            self._pairs = {k: v for k, v in counts(state.get("pairs")).items() if "\t" in k}
            self._recount_follow()
            self._intents = {k: v for k, v in counts(state.get("intents")).items() if "\t" in k}
            self._intent_from = {}
            for key, count in self._intents.items():
                prev = key.split("\t", 1)[0]
                self._intent_from[prev] = self._intent_from.get(prev, 0) + count
            last = state.get("last_intent")
            self._last_intent = last if isinstance(last, str) and (last in INTENTS or last == START) else START
        except Exception:
            # بوابة عطبة: تبدأ من جديد ولا يُفقد شيء دائم
            return
