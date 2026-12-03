"""من مشاهدةٍ خامٍّ إلى متّجه حسٍّ مدمج: مقدّمةُ العامل الحسّية، ثابتةٌ لا تتعلّم.

**لماذا مدمجٌ لا الرؤيةُ كلُّها** (قاعدةُ «تعلّمُ الآلة أوّلاً»، البند ٢ — السببُ مكتوب): رؤيةُ النهار ٧×٧×٥ = ٢٤٥ رقماً مع قناعها، ونموذجُ العالم
ينبغي أن يتنبّأ بها خطوةً خطوة؛ وسقفُ كلّ شبكةٍ جديدة ٥٠ ألف معامل، والتعلّمُ في عشرات الآلاف من الدورات لا ملايينها. فالمتّجه هنا ٢٢ رقماً
**أوّلياً**: موضعُه في الشبكة، وأقربُ طعامٍ وشيءٍ جديد وكائنٍ (هل يُرى، وإحداثيّاتُه في الشبكة)، وقيمُ الشاشة المرئية، واتجاهُ الصوت، وظهورُ طعامٍ
قريب، وهل هو ليل. **لا يُحكم لفظٌ ولا قاعدةٌ هنا**: هو ضغطٌ لما تراه العينُ والأذن، وما يُفعل به تقرّره الشبكات.

**إحداثيّاتٌ مطلقة لا إزاحاتٌ نسبية** (قِيس على بيانات تجارب العامل): إزاحةُ أقرب طعامٍ عن موضعه تتغيّر مع كلّ خطوة ويقفز «الأقرب» بين طعامين، فلا تكاد
الشبكةُ تتعلّم إزاحتَها (R² ≈ ٠٫١–٠٫٣). أمّا إحداثيُّه المطلق فثابتٌ ما دام يُرى، وموضعُ العامل يتغيّر بثابتٍ لكلّ فعل — وهذا تتعلّمه الشبكةُ بسهولة.
وتُشتقّ من الأوّلية **سبعةُ أرقامٍ مشتقّة بدالّةٍ ثابتة** (`derive`): إزاحاتُ الأقرب الثلاثة عن موضعه (مقسومةً على مدى الرؤية)، وهل هو واقفٌ على طعام (مؤشّرٌ
ليّن). فيتنبّأ النموذجُ بالأوّلية، وتُحسَب المشتقّةُ منها في كلّ حالةٍ متخيَّلة، وتدخل المشتقّةُ مدخلاً للنموذج والقيمة.

والشاشةُ تدخل بقيمها الخام (أربعةٌ كحدٍّ أقصى بترتيب الصفوف في نافذة الرؤية) — فخطأُ التنبّؤ بها لا يهبط أبداً، وهذا مقصود: هي مصدرُ
الضجيج الذي يختبر المرحلة ٢ (٢–٣).

لا تستورد هذه الحزمةُ `zubair.world`: تصلها المشاهدةُ مصفوفاتٍ في `RawSense` يملؤها `zubair/lab/bridge.py`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: ترتيبُ قنوات الرؤية كما يبنيها العالمُ (`zubair.world.grid.CHANNELS`) — يتحقّق منه `zubair/lab/bridge.py`
CH_FOOD, CH_NEW, CH_CREATURE, CH_WALL, CH_SCREEN = range(5)
CHANNELS = 5

# فهارسُ الأوّلية
I_POS = 0  # س، ص مطبَّعتان إلى [−١، ١]
I_FOOD, I_NEW, I_CREATURE = 2, 5, 8  # كلٌّ: (يُرى، س مطلقة، ص مطلقة)
I_SCREEN = 11  # أربع قيم
I_SCREEN_COUNT = 15
I_HEARD = 16  # أربعة اتجاهات
I_FOOD_EVENT = 20
I_NIGHT = 21
PRIMARY_DIM = 22
SCREEN_SLOTS = 4

# فهارسُ المشتقّة (بعد الأوّلية)
I_FOOD_OFF = 22  # إزاحةُ الطعام (س، ص)
I_NEW_OFF = 24
I_CREATURE_OFF = 26
I_ON_FOOD = 28
BASE_DIM = 29

# ذاكرةُ المكان (النسخة ٣) **لا تضيف مداخل**: حين لا يُرى طعامٌ (أو شيءٌ جديد) تملأ `memory.SpatialMemory.fill` خانتَي إزاحته أعلاه بإزاحة أحسن ما يُتذكَّر.
# كانت النسخةُ ٢ تُلحق ثمانيةَ مداخلَ بالقيمة فهدمت وصولَها إلى طعامٍ مرئيّ (انظر `memory.py`).
# **النسخة ٤ تُضيف مدخلاً واحداً للقيمة وحدها** (لا للنموذج): «الأفقُ» — √(أحسنُ اعتقادٍ × γ^المسافة) على خريطة الذاكرة كلِّها (طعامٌ مرئيٌّ أو متذكَّرٌ أو مُحتمَل في ما لم يُرَ منذ زمن) — عددٌ واحدٌ
# موحَّدٌ يعطي القيمةَ ميلاً نحو الطعام يمتدّ أبعدَ من إزاحةٍ مقصوصةٍ بـ٢٫٥ (٧٫٥ خلايا)؛ وبصفرٍ (`MemorySpec.prospect = false`) يبقى الحسُّ كالنسخة ٣.
I_PROSPECT = BASE_DIM
SENSE_DIM = BASE_DIM + 1


@dataclass(frozen=True, slots=True)
class RawSense:
    """ما يصل العاملَ من العالم: رؤيةٌ ومعرفةٌ بما يُرى الآن، وسمعٌ، وموضع."""

    #: (side, side, 5)
    vision: np.ndarray
    #: (side, side): ١ لما يُرى الآن
    known: np.ndarray
    #: اتجاهُ الكائن إن كان ضمن السمع (٤ أحاديّة الوضع أو أصفار)
    heard: np.ndarray
    food_event: bool
    pos: tuple[int, int]
    #: ضلعُ الشبكة (لتطبيع الموضع)
    size: int


@dataclass(frozen=True, slots=True)
class Geometry:
    """ما يلزم لاشتقاق الإزاحات: ضلعُ الشبكة ومدى رؤية النهار."""

    size: int
    radius: int

    @property
    def cells_per_unit(self) -> float:
        """خلايا الشبكة في وحدة الإحداثي المطبَّع (الإحداثيُّ في [−١، ١] على `size − ١` خطوة)."""
        return (self.size - 1) / 2.0


def derive(prim: np.ndarray, geo: Geometry) -> np.ndarray:
    """المتّجهُ الكامل (٢٩) من أوّليته (٢٢) — لصفٍّ واحد (ن) أو دفعة (ب × ن). دالّةٌ ثابتة لا تتعلّم."""
    scale = geo.cells_per_unit / geo.radius
    pos = prim[..., I_POS : I_POS + 2]
    parts = [prim]
    offsets = []
    for slot in (I_FOOD, I_NEW, I_CREATURE):
        seen = prim[..., slot : slot + 1]
        off = seen * (prim[..., slot + 1 : slot + 3] - pos) * scale
        offsets.append(off)
        parts.append(off)
    # مؤشّرٌ ليّن: ١ حين يقف على الطعام ويهبط إلى ٠ على بُعد خليةٍ واحدة (مانهاتن)
    cells = np.abs(offsets[0]).sum(axis=-1, keepdims=True) * geo.radius
    parts.append(np.maximum(0.0, 1.0 - cells) * prim[..., I_FOOD : I_FOOD + 1])
    return np.concatenate(parts, axis=-1).astype(np.float32)


def with_memory_slots(x: np.ndarray) -> np.ndarray:
    """يمدّ المتّجه المشتقّ (٢٩) إلى حسّ العامل الكامل (`SENSE_DIM`) بأصفار الخانات التي تملؤها الذاكرةُ وحدها."""
    pad = np.zeros((*x.shape[:-1], SENSE_DIM - x.shape[-1]), dtype=x.dtype)
    return np.concatenate((x, pad), axis=-1)


def _nearest(mask: np.ndarray, center: int, grid: tuple[int, int], size: int) -> tuple[float, float, float]:
    """(يُرى، س، ص) لأقرب خانةٍ في القناع بمسافة مانهاتن — الإحداثيُّ مطلقٌ في [−١، ١]."""
    found = np.argwhere(mask)
    if found.size == 0:
        return 0.0, 0.0, 0.0
    offsets = found - center
    best = offsets[int(np.argmin(np.abs(offsets).sum(axis=1)))]
    span = max(1, size - 1)
    return 1.0, 2.0 * (grid[0] + float(best[0])) / span - 1.0, 2.0 * (grid[1] + float(best[1])) / span - 1.0


def featurize(raw: RawSense, geo: Geometry) -> np.ndarray:
    """متّجهُ الحسّ الكامل (`SENSE_DIM` رقماً، float32): الأوّلية ثم المشتقّة ثم خانةُ الذاكرة (صفرٌ هنا؛ تملؤها `SpatialMemory.fill`)."""
    side = raw.vision.shape[0]
    center = side // 2
    seen = raw.known > 0
    out = np.zeros(PRIMARY_DIM, dtype=np.float32)
    span = max(1, raw.size - 1)
    out[I_POS] = 2.0 * raw.pos[0] / span - 1.0
    out[I_POS + 1] = 2.0 * raw.pos[1] / span - 1.0
    for slot, channel in ((I_FOOD, CH_FOOD), (I_NEW, CH_NEW), (I_CREATURE, CH_CREATURE)):
        out[slot : slot + 3] = _nearest((raw.vision[:, :, channel] > 0) & seen, center, raw.pos, raw.size)
    screen = raw.vision[:, :, CH_SCREEN] * seen
    values = screen[screen > 0][:SCREEN_SLOTS]
    out[I_SCREEN : I_SCREEN + values.size] = values
    out[I_SCREEN_COUNT] = values.size / SCREEN_SLOTS
    out[I_HEARD : I_HEARD + 4] = raw.heard[:4]
    out[I_FOOD_EVENT] = 1.0 if raw.food_event else 0.0
    out[I_NIGHT] = 1.0 if raw.known.sum() < raw.known.size else 0.0
    return with_memory_slots(derive(out, geo))


#: عددُ السياقات الحسّية: ستّةُ أعلامٍ ثنائية
CONTEXTS = 64


def context_of(features: np.ndarray) -> int:
    """السياقُ الحسّيّ: تجزئةٌ خشنة لما يراه — ليل، يُرى طعام، يُرى شيءٌ جديد، يُرى كائن، تُرى الشاشة، يسمع شيئاً.

    ٦٤ سياقاً: النافذةُ في تقدّم التعلّم (٥٠ دورة) تُحسَب لكلّ سياق، فلا يصلح سياقٌ أدقّ من هذا (لا تمتلئ نوافذُه).
    """
    bits = (
        features[I_NIGHT] > 0.5,
        features[I_FOOD] > 0.5,
        features[I_NEW] > 0.5,
        features[I_CREATURE] > 0.5,
        features[I_SCREEN_COUNT] > 0,
        features[I_HEARD : I_HEARD + 4].any() or features[I_FOOD_EVENT] > 0.5,
    )
    code = 0
    for bit in bits:
        code = (code << 1) | int(bool(bit))
    return code


_CONTEXT_COLS = [I_NIGHT, I_FOOD, I_NEW, I_CREATURE]
_CONTEXT_WEIGHTS = np.array([32, 16, 8, 4], dtype=np.int64)


def contexts_of(features: np.ndarray) -> np.ndarray:
    """`context_of` لدفعة (ن × الحسّ): رقمُ السياق الحسّيّ لكلّ صفّ — لحالاتٍ متخيَّلة يُسأل عن إشباعها (البتّاتُ بترتيب `context_of`: ليل، طعام، جديد، كائن، شاشة، سمع)."""
    flags = (features[:, _CONTEXT_COLS] > 0.5).astype(np.int64) @ _CONTEXT_WEIGHTS
    screen = features[:, I_SCREEN_COUNT] > 0
    heard = (features[:, I_HEARD : I_HEARD + 4] != 0).any(axis=1) | (features[:, I_FOOD_EVENT] > 0.5)
    return flags + 2 * screen + heard
