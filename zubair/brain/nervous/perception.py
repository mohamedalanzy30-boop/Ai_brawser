"""————— الإدراك: الدماغ يبني ولا ينسخ —————

القشرةُ الأولية تلتقط عناصرَ خاماً (حوافّ، اتجاهات، تردّدات)، ثم تجمعها قشرةُ الترابط في معنى. والإدراكُ ليس
تسجيلاً سلبياً: **الدماغ يتنبّأ باستمرار بما يتوقّع أن يراه، ويستعمل الإشارة الحسية لتصحيح تنبّؤه**.

———— الترميزُ التنبّؤي (Rao وBallard 1999) ————

لكل منطقةٍ تمثيلٌ كامن r (ما تظنّه سببَ ما يصلها)، وأوزانٌ W تولّد منه تنبّؤاً بالمُدخل: x̂ = W·r. والفرقُ خطأُ
التنبّؤ e = x − x̂، يصعد ليصحّح r، والتوقّعُ النازل (من الذاكرة والانتباه) يشدّ r نحو ما يُنتظَر:

  dr ∝ Wᵀ·(π_x · e) − π_r·(r − r_متوقَّع)        π: الدقّة — كم يُوثَق بالحسّ وكم يُوثَق بالتوقّع
  dW ∝ π_x · e · rᵀ                             **التعلّم**: الأوزانُ تتعلّم من الخطأ نفسه

والمُدرَك هو x̂ — ما «يراه» الدماغ — لا x. ومنه تخرج الظواهر التي في النصّ:

- **البقعة العمياء**: حيث يخرج العصبُ البصري لا مستقبِلات، فلا خطأَ يُحسَب هناك (القناع صفر)، ويبقى التنبّؤُ
  وحده — فيُملأ الموضعُ بما يكمل الخطَّ حوله. ونقطةٌ تقع فيه تماماً **تختفي**.
- **الطرف الشبحي**: يُقطَع الطرفُ فينقطع مُدخلُه، ويبقى نموذجُ الجسم في القشرة يتنبّأ به مع ما يجاوره.
- **عمى الوجوه**: الإحساسُ سليم (القشرة البصرية الأولية نشطة بالقدر نفسه) والتعرّفُ معطوب.
- **التوقّعُ يصنع الخداع**: مُدخلٌ ضعيفٌ ملتبس مع توقّعٍ قويّ ← يُرى المتوقَّع.

———— مساران ————

البطنيّ (نحو الفص الصدغي) يجيب «ما هذا؟» ولا يبالي أين؛ والظهريّ (نحو الجداري) يجيب «أين هو؟» ولا يبالي ما هو.

———— اللون ————

في الخارج أطوالٌ موجية فقط. ثلاثةُ أنواعٍ من المخاريط تلتقط كلٌّ منها ما يقع تحت منحنى امتصاصه، ثم تُطرَح
إشاراتُها (أحمر−أخضر، أزرق−أصفر) — ومن هذه الأرقام الثلاثة **يبني** الدماغُ «الأحمر». فطيفان مختلفان تماماً
يُعطيان اللونَ نفسه إن أعطيا المخاريطَ نفسَها (التطابق اللوني)، والأرجوانيُّ لونٌ لا طولَ موجياً له.

**التعلّم هنا** (قاعدة «تعلّمُ الآلة أوّلاً»): أوزانُ التنبّؤ تتعلّم بالخطأ، ومنطقةُ الوجوه تتعلّم نماذجَ من رأتهم،
وأسماءُ الألوان نماذجُ تتعلّم من أمثلة. ولا قاعدةَ مكتوبة باليد تقرّر ما يُرى.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from .transduction import cone_catch

# ————— الترميز التنبّؤي —————


@dataclass(slots=True)
class Inference:
    """ما خرجت به المنطقةُ من مُدخلٍ واحد."""

    latent: np.ndarray
    #: ما «يُرى»: تنبّؤُ القشرة بالمُدخل، في كل موضع (ومنه ما لا حسَّ فيه)
    percept: np.ndarray
    #: خطأُ التنبّؤ في آخر خطوة (حيث وُجد حسّ)
    error: np.ndarray
    #: حجمُ الخطأ في كل دورةٍ قشرية — يهبط كلّما استقرّ الإدراك
    error_trace: list[float]


class PredictiveArea:
    """منطقةٌ قشرية تتنبّأ بمُدخلها وتتعلّم من خطأ تنبّؤها."""

    def __init__(self, name: str, n_input: int, n_latent: int, seed: int = 0) -> None:
        rng = np.random.default_rng(seed)
        self.name = name
        self.weights = rng.normal(0.0, 0.1, (n_input, n_latent))
        self.sensory_precision = 1.0
        self.prior_precision = 0.05
        self.lessons = 0

    def infer(
        self,
        x: np.ndarray,
        mask: np.ndarray | None = None,
        expected: np.ndarray | None = None,
        prior_precision: float | None = None,
        cycles: int = 80,
        rate: float = 0.15,
    ) -> Inference:
        """يستقرّ على تفسيرٍ للمُدخل: كلُّ دورةٍ تقابل نحو خمس ملّي ثوانٍ من ذهاب الإشارة وإيابها."""
        w = self.weights
        mask = np.ones_like(x) if mask is None else mask
        expected = np.zeros(w.shape[1]) if expected is None else expected
        pi_r = self.prior_precision if prior_precision is None else prior_precision
        r = expected.copy()
        trace: list[float] = []
        e = mask * (x - w @ r)
        for _ in range(cycles):
            e = mask * (x - w @ r)
            r = r + rate * (w.T @ (self.sensory_precision * e) - pi_r * (r - expected))
            trace.append(float(np.linalg.norm(e)))
        return Inference(r, w @ r, e, trace)

    def learn(self, x: np.ndarray, mask: np.ndarray | None = None, lr: float = 0.05) -> Inference:
        """يرى، ثم يعدّل أوزانَه بما أخطأ فيه — هبوطُ التدرّج على خطأ التنبّؤ."""
        result = self.infer(x, mask)
        mask = np.ones_like(x) if mask is None else mask
        error = mask * (x - self.weights @ result.latent)
        self.weights += lr * np.outer(error, result.latent)
        # تطبيعُ الأعمدة: بلا هذا يكبر W ويصغر r إلى ما لا نهاية دون أن يتغيّر التنبّؤ
        norms = np.linalg.norm(self.weights, axis=0, keepdims=True)
        self.weights /= np.maximum(norms, 1.0)
        self.lessons += 1
        return result


# ————— البقعة العمياء —————

FIELD: Final = 9  # رقعةٌ من المجال البصري ٩×٩
DISC: Final = (slice(3, 6), slice(3, 6))  # مخرجُ العصب البصري: لا عصيّاتٍ ولا مخاريط


def blind_spot_mask() -> np.ndarray:
    mask = np.ones((FIELD, FIELD))
    mask[DISC] = 0.0
    return mask.ravel()


def bar(angle_deg: float, offset: float = 0.0, width: float = 0.8) -> np.ndarray:
    """خطٌّ مستقيم يعبر الرقعة: هكذا يتكوّن أغلبُ ما في العالم من حوافّ."""
    y, x = np.mgrid[0:FIELD, 0:FIELD] - (FIELD - 1) / 2.0
    a = math.radians(angle_deg)
    distance = np.abs(-math.sin(a) * x + math.cos(a) * y - offset)
    return np.clip(1.0 - distance / width, 0.0, 1.0).ravel()


def dot(row: int, col: int) -> np.ndarray:
    image = np.zeros((FIELD, FIELD))
    image[row, col] = 1.0
    return image.ravel()


def natural_scene(rng: np.random.Generator) -> np.ndarray:
    """ما تمرّ به العينُ في يومها: خطوطٌ وحوافّ، وفراغ، وسطوحٌ متجانسة، وتقاطعات."""
    k = rng.random()
    if k < 0.55:
        return bar(rng.uniform(0, 180), rng.uniform(-3.5, 3.5))
    if k < 0.75:
        return np.zeros(FIELD * FIELD)
    if k < 0.9:
        return np.full(FIELD * FIELD, rng.uniform(0.1, 0.9))
    return np.clip(
        bar(rng.uniform(0, 180), rng.uniform(-3, 3)) + bar(rng.uniform(0, 180), rng.uniform(-3, 3)), 0.0, 1.0
    )


class FillIn:
    """ما تتوقّعه القشرةُ في موضع البقعة العمياء ممّا حولها — شبكةٌ تتعلّم بالانتشار الخلفي (`core/net.py`).

    تتعلّم من مشاهدَ كاملة (العينُ الأخرى وحركاتُ العين ترى ذلك الموضع) أن تتنبّأ بالوسط من الإطار، كما تتعلّم
    الوصلاتُ الأفقية في القشرة البصرية أيَّ النقاط تمضي معاً على حافّةٍ واحدة. **ولماذا شبكةٌ بطبقةٍ خفيّة لا
    الترميزُ التنبّؤي الخطّي** (`PredictiveArea`): قِيس أنه يملأ الثقبَ قدراً (٠٫٩) لا شكلاً — ارتباطُ شكل ما ملأه بالخطّ
    الحقيقي ٠٫٢، وأحسنُ تنبّؤٍ خطّيٍّ ممكن (المربّعات الصغرى) ٠٫٥٩؛ لأن إكمالَ خطٍّ عبر ثقبٍ ليس دالّةً خطّية في محيطه.
    وبطبقةٍ خفيّة من ٣٢ خلية: ارتباطُ الشكل ٠٫٨٨ والقدر ١٫٠٩، والنقطةُ داخل الثقب تختفي (٠٫٠١)، والفراغُ يبقى فراغاً.
    """

    HIDDEN: Final = 32
    LESSONS: Final = 6000

    def __init__(self, seed: int = 3) -> None:
        from ..core.net import Mlp, squared_loss_grad
        from ..core.tensor import Rng, vec

        self.visible = blind_spot_mask().astype(bool)
        self.hidden = ~self.visible
        self.net = Mlp(
            [int(self.visible.sum()), self.HIDDEN, int(self.hidden.sum())], ["tanh", "sigmoid"], Rng(seed)
        )
        rng = np.random.default_rng(seed + 4)
        grad = vec(int(self.hidden.sum()))
        for _ in range(self.LESSONS):
            x = natural_scene(rng)
            y = self.net.forward(x[self.visible].astype(np.float32))
            squared_loss_grad(y, x[self.hidden].astype(np.float32), grad)
            self.net.backward(grad)
            self.net.step(0.01)

    def see(self, image: np.ndarray) -> np.ndarray:
        """ما يُرى: الحسُّ حيث توجد مستقبِلات، والتنبّؤُ حيث لا توجد."""
        seen = image.astype(float).copy()
        seen[self.hidden] = np.asarray(self.net.forward(image[self.visible].astype(np.float32)), dtype=float)
        return seen


# ————— التوقّعُ يصنع ما يُرى —————


@dataclass(slots=True)
class ObjectArea:
    """منطقةٌ في المسار البطني تعرف أشياءَ بنماذجَ تعلّمتها، وتجمع الدليلَ الحسّيّ مع التوقّع (استدلالُ بايز).

    الدليلُ يتراكم مع الزمن (كلُّ ١٠ مث من النظر تُضيّق الشكّ)، فالتوقّعُ يحكم أولاً والحسُّ يحكم أخيراً — إن كان واضحاً.
    """

    prototypes: dict[str, np.ndarray] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    def learn(self, name: str, features: np.ndarray) -> None:
        n = self.counts.get(name, 0) + 1
        old = self.prototypes.get(name)
        self.prototypes[name] = features.copy() if old is None else old + (features - old) / n
        self.counts[name] = n

    def posterior(
        self, features: np.ndarray, clarity: float, viewed_ms: float, prior: dict[str, float]
    ) -> dict[str, float]:
        """احتمالُ كلّ شيءٍ بعد نظرٍ دام `viewed_ms` بوضوح `clarity` (٠ ظلام، ١ نهارٌ صافٍ)."""
        evidence = max(clarity, 1e-3) * viewed_ms / 10.0
        logs = {}
        for name, proto in self.prototypes.items():
            distance = float(np.sum((features - proto) ** 2)) / features.size
            logs[name] = math.log(prior.get(name, 1e-3)) - evidence * distance
        top = max(logs.values())
        weights = {k: math.exp(v - top) for k, v in logs.items()}
        total = sum(weights.values())
        return {k: v / total for k, v in weights.items()}


def object_features(name: str, seed: int = 0, noise: float = 0.3) -> np.ndarray:
    """ملامحُ شيءٍ كما تصل القشرة (شكلٌ وملمسٌ وحركة). الحبلُ والأفعى متشابهان في الشكل العامّ مختلفان في التفاصيل."""
    import zlib

    base = np.random.default_rng(zlib.crc32(b"elongated")).normal(0.0, 1.0, 24)
    detail = np.random.default_rng(zlib.crc32(("شيء:" + name).encode("utf-8"))).normal(0.0, 0.8, 24)
    rng = np.random.default_rng(seed)
    return base + detail + rng.normal(0.0, noise, 24)


# ————— الجسم في القشرة: الطرف الشبحي —————

BODY_PARTS: Final = ("وجه", "شفة", "كتف", "عضد", "ساعد", "كف", "أصابع", "جذع", "فخذ", "قدم")


def body_movement(rng: np.random.Generator) -> np.ndarray:
    """إحساسُ حركةٍ طبيعية: الذراعُ تتحرّك أجزاؤها معاً، والوجهُ والشفةُ معاً، والساقُ معاً."""
    x = np.zeros(len(BODY_PARTS))
    limb = rng.integers(0, 3)
    strength = rng.uniform(0.4, 1.0)
    if limb == 0:  # الذراع: كتفٌ وعضدٌ وساعدٌ وكفٌّ وأصابع
        x[2:7] = strength * np.array([0.5, 0.7, 0.9, 1.0, 1.0])
    elif limb == 1:
        x[0:2] = strength
    else:
        x[7:10] = strength * np.array([0.6, 0.9, 1.0])
    return x + rng.normal(0.0, 0.03, x.size)


def trained_body_map(seed: int = 0, lessons: int = 500) -> PredictiveArea:
    area = PredictiveArea("القشرة الحسية الجسدية", len(BODY_PARTS), 6, seed)
    rng = np.random.default_rng(seed + 11)
    for _ in range(lessons):
        area.learn(body_movement(rng))
    return area


# ————— الوجوه: مسارٌ بطنيّ («ما؟») ومسارٌ ظهريّ («أين؟») —————

FACE_FEATURES: Final = 32


def face_of(name: str) -> np.ndarray:
    """ملامحُ وجهٍ بعينه كما تصل القشرةَ البصرية (اتجاهاتُ حوافّ وتردّداتٌ مكانية) — ثابتةٌ لكل اسم."""
    import zlib

    rng = np.random.default_rng(zlib.crc32(("وجه:" + name).encode("utf-8")))
    return rng.normal(0.0, 1.0, FACE_FEATURES)


@dataclass(slots=True)
class Glimpse:
    """نظرةٌ واحدة: الملامحُ كما وصلت القشرةَ الأولية، وموضعُ الوجه في المجال البصري."""

    features: np.ndarray
    position: tuple[float, float]


def glimpse(name: str, position: tuple[float, float], seed: int = 0) -> Glimpse:
    rng = np.random.default_rng(seed)
    return Glimpse(face_of(name) + rng.normal(0.0, 0.35, FACE_FEATURES), position)


@dataclass(slots=True)
class FaceArea:
    """المنطقةُ المغزلية للوجوه (FFA) في المسار البطني: تتعلّم نموذجاً لكل وجهٍ رأته وسُمّي لها."""

    prototypes: dict[str, np.ndarray] = field(default_factory=dict)
    seen: dict[str, int] = field(default_factory=dict)
    lesioned: bool = False
    threshold: float = 0.6

    def learn(self, name: str, view: Glimpse) -> None:
        count = self.seen.get(name, 0) + 1
        old = self.prototypes.get(name)
        f = view.features / np.linalg.norm(view.features)
        self.prototypes[name] = f if old is None else old + (f - old) / count
        self.seen[name] = count

    def recognise(self, view: Glimpse) -> tuple[str | None, float]:
        if self.lesioned or not self.prototypes:
            return None, 0.0
        f = view.features / np.linalg.norm(view.features)
        best, score = None, -1.0
        for name, proto in self.prototypes.items():
            s = float(f @ proto / np.linalg.norm(proto))
            if s > score:
                best, score = name, s
        return (best, score) if score >= self.threshold else (None, score)


def primary_visual_activity(view: Glimpse) -> float:
    """كم تنشط القشرةُ البصرية الأولية بالوجه — طاقةُ الملامح، لا يتغيّر بعطب ما بعدها."""
    return float(np.linalg.norm(view.features) / math.sqrt(FACE_FEATURES))


def where_pathway(view: Glimpse) -> tuple[float, float]:
    """المسارُ الظهري: الموضعُ في المجال البصري (من خريطة V1 المكانية) — لا يحتاج أن يعرف من هو."""
    return view.position


# ————— اللون —————


def opponent(catch: dict[str, float]) -> tuple[float, float, float]:
    """قنواتُ التضادّ في الشبكية والمهاد: أحمر−أخضر، أزرق−أصفر، وسطوع."""
    long_, mid, short = catch["L"], catch["M"], catch["S"]
    luminance = long_ + mid
    if luminance + short <= 0:
        return 0.0, 0.0, 0.0
    rg = (long_ - mid) / (long_ + mid + 1e-9)
    by = (short - 0.5 * luminance) / (short + 0.5 * luminance + 1e-9)
    return rg, by, luminance


@dataclass(slots=True)
class ColorNames:
    """أسماءُ الألوان نماذجُ في فضاء التضادّ تتعلّم من أمثلةٍ مسمّاة (كما يتعلّمها الطفل) — لا حدودٌ مكتوبة."""

    prototypes: dict[str, np.ndarray] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    @staticmethod
    def point(catch: dict[str, float]) -> np.ndarray:
        rg, by, _ = opponent(catch)
        return np.array([rg, by])

    def learn(self, name: str, catch: dict[str, float]) -> None:
        p = self.point(catch)
        n = self.counts.get(name, 0) + 1
        old = self.prototypes.get(name)
        self.prototypes[name] = p if old is None else old + (p - old) / n
        self.counts[name] = n

    def name(self, catch: dict[str, float]) -> str:
        p = self.point(catch)
        return min(self.prototypes, key=lambda k: float(np.linalg.norm(self.prototypes[k] - p)))


#: أمثلةٌ موروثة: أضواءٌ أحاديةُ الطول الموجي بأسمائها كما يسمّيها الناس، ومزيجٌ للأرجواني الذي لا طولَ له
COLOR_EXAMPLES: Final = (
    ("بنفسجي", ((410.0, 1.0),)),
    ("بنفسجي", ((425.0, 1.0),)),
    ("أزرق", ((450.0, 1.0),)),
    ("أزرق", ((470.0, 1.0),)),
    ("سماوي", ((490.0, 1.0),)),
    ("أخضر", ((510.0, 1.0),)),
    ("أخضر", ((530.0, 1.0),)),
    ("أخضر", ((550.0, 1.0),)),
    ("أصفر", ((570.0, 1.0),)),
    ("أصفر", ((580.0, 1.0),)),
    ("برتقالي", ((600.0, 1.0),)),
    ("برتقالي", ((612.0, 1.0),)),
    ("أحمر", ((640.0, 1.0),)),
    ("أحمر", ((680.0, 1.0),)),
    ("أرجواني", ((440.0, 1.0), (650.0, 4.0))),
)


def taught_color_names() -> ColorNames:
    names = ColorNames()
    for name, spectrum in COLOR_EXAMPLES:
        names.learn(name, cone_catch(list(spectrum)))
    return names


def metamer_for(target_nm: float, red_nm: float = 650.0, green_nm: float = 545.0) -> tuple[float, float]:
    """كم من الأحمر وكم من الأخضر يُعطيان المخروطين L وM ما يعطيه ضوءٌ أحاديٌّ واحد — حلُّ معادلتين."""
    target = cone_catch([(target_nm, 1.0)])
    red = cone_catch([(red_nm, 1.0)])
    green = cone_catch([(green_nm, 1.0)])
    a = np.array([[red["L"], green["L"]], [red["M"], green["M"]]])
    weights = np.linalg.solve(a, [target["L"], target["M"]])
    return float(weights[0]), float(weights[1])
