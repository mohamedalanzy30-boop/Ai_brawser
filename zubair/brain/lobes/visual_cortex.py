"""————— القشرة البصرية (الفص القذالي) —————

الخطوة الرابعة من الإدراك في مسارها البصري: تترجم إشارة الشبكية إلى **أشكال
وألوان وأبعاد**.

وتُبنى هنا كما تُبنى في الدماغ، ثلاث مراحل متعاقبة لا واحدة:

١) الخلايا العقدية والمهاد البصري (تضادّ المركز والمحيط): كل خلية تستجيب للفرق
   بين مركز مجالها ومحيطه، فتُبرز الحدود وتُلغي الإضاءة المتساوية. لهذا ترى حدّ
   الطاولة ولا «ترى» ضوء الغرفة كشيء.

٢) الخلايا البسيطة في V1 (كشف الاتجاه): كل خلية تستجيب لحدٍّ بميل معيّن. وهذا
   أشهر اكتشاف في تشريح الإبصار: القشرة البصرية لا ترى بكسلات بل **خطوطاً
   بميول**.

٣) الخلايا المركّبة (التجميع): تجمع استجابات البسيطة على منطقة، فتُبقي «يوجد حدّ
   مائل هنا» وتُسقط «في أي بكسل بالضبط». وبهذا يُعرَف الشيء ولو تحرّك قليلاً أو
   تغيّر حجمه — وبلا هذه المرحلة يصير كل إزاحة شيئاً جديداً.

والقاعدة: هذا الفص لا يعرف أسماء الأشياء ولا معانيها. يُخرج وصفاً هندسياً فقط.
الاسمُ شأن التعرّف الذي يليه.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

import numpy as np

from ..core.senses import SENSE_DIMS, RetinaSignal
from ..core.tensor import Vec, clamp, normalized, vec

#: عدد الميول التي تُكشف: أفقي، ومائل يميناً، ورأسي، ومائل يساراً.
ORIENTATIONS = 4

#: شبكة التجميع: ثلاث مناطق في كل بُعد — يمين ووسط ويسار، وأعلى ووسط وأسفل.
POOL = 3

#: شبكة اللون أخشن: اللون خصيصة عامة للشيء لا تفصيلٌ موضعيّ.
COLOR_POOL = 2

#: طول الوصف البصري: ٦٤ بُعداً موزّعة بترتيب معلن ثابت.
#:
#:   [0..35]   طاقة الميول: ٤ ميول × ٩ مناطق
#:   [36..47]  اللون: ٣ قنوات × ٤ مناطق
#:   [48..59]  خصائص عامة: سطوع، تضادّ، لونان، كثافة حدود، امتلاء،
#:             مركز الثقل (س، ص)، الانتشار (س، ص)، النسبة، التناظر
#:   [60..63]  الحركة: طاقة اختلاف الإطار في ٤ مناطق
#:
#: الترتيب لا يجوز أن يتغيّر بعد أن يتعلّم زبير: ذاكرة الأشياء تُقارن عليه.
VISION_FEATURES = ORIENTATIONS * POOL * POOL + 3 * COLOR_POOL * COLOR_POOL + 12 + 4


@dataclass(slots=True)
class VisualPercept:
    #: الوصف الهندسي مُسوّى الطول — التسوية تُذهب أثر الإضاءة الكلية
    features: Vec
    #: مقدار الحركة بين هذا الإطار وسابقه
    motion: float
    #: بروز المنظر: كم فيه من حدود وتضادّ. المنظر الفارغ لا يستحقّ انتباهاً
    salience: float
    #: أهو مشهد مظلم لا يُرى فيه شيء؟
    dark: bool


class VisualCortexState(TypedDict):
    glances: int
    #: نوى الميول كما تشكّلت بما رآه — طولها ORIENTATIONS × 25
    kernels: NotRequired[list[list[float]]]


# ————— الفترة الحرجة: عينٌ تتشكّل بما تراه —————
#
# كانت نوى الميول ثابتةً من الميلاد، وهذا خطأ بيولوجي لا تبسيط: حقول V1
# الاستقبالية تُولَد مبدئيةً ثم **تتشكّل بالتجربة** في فترة حرجة. والقطّ الذي
# يُربّى بين خطوط أفقية وحدها لا يرى العمودي أبداً بعدها، لأن خلاياه لم تتشكّل
# على ما لم يره.
#
# والقاعدة هنا هيبية محلية خالصة — قاعدة أوجا:
#
#   Δw = η · y · (x − y · w)
#
# وهي «الخلايا التي تنشط معاً تترابط معاً» مع حدّ كبحٍ يمنع الانفجار: الشقّ
# الأول (y·x) هو هيب نفسه، والشقّ الثاني (−y²·w) تسوية ذاتية تُبقي طول المتجه
# عند واحد. ولولاها لنمت الأوزان بلا حدّ حتى تُشبع كل شيء.
#
# ولا تدرّج ولا خطأ ولا حكم من الأب في هذا كلّه: خليةٌ ترى وتتعدّل بما رأت وحدها.
# وهذا هو التعلّم غير المُوجَّه، وهو أكثر ما يجري في القشرة فعلاً.

#: معدّل التشكّل الابتدائي. صغير لأن الإطار الواحد لا يجوز أن يقلب عيناً.
OJA_RATE = 0.02

#: بعد هذا العدد من الأنظار يخفت التشكّل إلى النصف — وهذا هو انغلاق الفترة
#: الحرجة: يتشكّل بأول ما يراه، ثم يستقرّ فلا يمحوه ما بعده.
CRITICAL_PERIOD = 400

#: كم رقعةً تُؤخذ من كل إطار للتعلّم. أخذُ كل الرقع يُثقل جوالاً بلا فائدة:
#: الرقع المتجاورة متشابهة، وأخذ عيّنة متباعدة يُغطّي المشهد.
PATCH_STRIDE = 9

#: رقعةٌ بلا تباين لا تُعلّم شيئاً: خلفيةٌ ملساء تدفع النواة نحو الصفر.
PATCH_FLOOR = 0.02

KERNEL_SIZE = 5


class VisualCortex:
    name = "visualCortex"
    ar = "القشرة البصرية"
    role = "يترجم ما تلتقطه الكاميرا إلى أشكال وألوان وأبعاد وحركة"

    __slots__ = ("_gabor", "_glances", "_previous")

    def __init__(self) -> None:
        #: مرشّحات الميول: تُولَد غابور ثم تتشكّل بما يراه في فترته الحرجة
        self._gabor: list[np.ndarray] = [
            self._build_gabor(o * math.pi / ORIENTATIONS) for o in range(ORIENTATIONS)
        ]
        self._previous: np.ndarray | None = None
        self._glances = 0

    def _build_gabor(self, theta: float) -> np.ndarray:
        """مرشّح غابور: جيبٌ مضروب في غلاف غاوسي.

        هذا الشكل ليس اختياراً جمالياً: قياس استجابة الخلايا البسيطة في القشرة
        البصرية أظهر أنها تُوصَف بهذه الدالة بدقّة. ولذلك نستعملها بدل مرشّح
        حدود عام — نحاكي الخلية لا نُقارب وظيفتها.
        """
        size = KERNEL_SIZE
        half = (size - 1) / 2
        sigma = 1.6
        lam = 3.2
        grid = np.arange(size, dtype=np.float64) - half
        dx, dy = np.meshgrid(grid, grid)  # dx يتغيّر بالأعمدة كما في الأصل
        xr = dx * math.cos(theta) + dy * math.sin(theta)
        yr = -dx * math.sin(theta) + dy * math.cos(theta)
        kernel = np.exp(-(xr * xr + yr * yr) / (2 * sigma * sigma)) * np.cos(2 * math.pi * xr / lam)
        # تصفير المجموع: مرشّح مجموعه غير صفري يستجيب للسطوع الكلي لا للحدّ،
        # فيصير كشف الاتجاه تابعاً لإضاءة الغرفة
        kernel -= kernel.mean()
        return kernel.astype(np.float32)

    def _center_surround(self, plane: np.ndarray) -> np.ndarray:
        """تضادّ المركز والمحيط: فرق غاوسيّين — أوّل ما يفعله الجهاز البصري."""
        padded = np.pad(plane, 2, mode="constant", constant_values=0)
        mask = np.pad(np.ones_like(plane), 2, mode="constant", constant_values=0)
        windows = np.lib.stride_tricks.sliding_window_view(padded, (5, 5))
        counts = np.lib.stride_tricks.sliding_window_view(mask, (5, 5))
        total = windows.sum(axis=(-2, -1)) - plane
        valid = counts.sum(axis=(-2, -1)) - 1
        surround = np.divide(total, valid, out=np.zeros_like(total), where=valid > 0)
        return (plane - surround).astype(np.float32)

    def _convolve(self, plane: np.ndarray, kernel: np.ndarray) -> np.ndarray:
        """التفاف مرشّح واحد على الخريطة، بحدود مُثبَّتة على أقرب بكسل."""
        half = (KERNEL_SIZE - 1) // 2
        padded = np.pad(plane, half, mode="edge")
        windows = np.lib.stride_tricks.sliding_window_view(padded, (KERNEL_SIZE, KERNEL_SIZE))
        response = np.einsum("ijkl,kl->ij", windows, kernel)
        # التقويم: الخلية البسيطة لا تُطلق بإشارة سالبة، بل تُطلق بشدّة الاستجابة
        return np.abs(response).astype(np.float32)

    def _pool(
        self,
        plane: np.ndarray,
        grid: int,
        out: Vec,
        offset: int,
        rectify: bool = False,
    ) -> None:
        """تجميع الخلايا المركّبة.

        و`rectify` ليس خياراً تقنياً بل تشريح: الخلية المركّبة في V1 تُجمّع
        **طاقة** الخلايا البسيطة لا استجابتها بإشارتها، ولذلك تستجيب للحدّ في أي
        طورٍ كان — حافّةٌ فاتحةٌ على قاتم وحافّةٌ قاتمة على فاتح كلتاهما حدّ.

        وكان الجمع هنا بالإشارة، فكانت استجابة غابور المتذبذبة يُلغي موجبُها
        سالبَها في المنطقة الواحدة، فتخرج «طاقة الميل» أصفاراً تقريباً مهما كان
        المشهد. قِسته: مشهد خطوط أفقية صريحة أعطى ميلَيه الثالث والرابع صفراً
        تاماً، والفرق بين مشهد أفقي وآخر عمودي خمسة بالمئة. أي أن زبير كان **لا
        يفرّق الاتجاهات أصلاً** رغم أن مرشّحاته صحيحة.
        """
        size = plane.shape[0]
        cell = size / grid
        source = np.abs(plane) if rectify else plane
        for gy in range(grid):
            y0 = int(gy * cell)
            y1 = min(size, max(y0 + 1, int((gy + 1) * cell)))
            for gx in range(grid):
                x0 = int(gx * cell)
                x1 = min(size, max(x0 + 1, int((gx + 1) * cell)))
                block = source[y0:y1, x0:x1]
                out[offset + gy * grid + gx] = float(block.mean()) if block.size else 0.0

    def _shape(self, edges: np.ndarray) -> None:
        """تشكيل النوى بما رآه — قاعدة أوجا مع تنافس بين الميول.

        والتنافس ركنٌ ثانٍ لا زينة: الرقعة الواحدة تُعدّل **الميل الأقوى استجابةً
        لها وحده**، فتتفرّق النوى على اتجاهات المشهد بدل أن تتقارب كلُّها على
        أشيعها. وهذا هو المبدأ الذي تنشأ به أعمدة الاتجاه في القشرة.
        """
        rate = OJA_RATE / (1 + self._glances / CRITICAL_PERIOD)
        if rate < 1e-5:
            return

        size = edges.shape[0]
        k = KERNEL_SIZE
        half = (k - 1) // 2

        for cy in range(half, size - half, PATCH_STRIDE):
            for cx in range(half, size - half, PATCH_STRIDE):
                patch = edges[cy - half : cy + half + 1, cx - half : cx + half + 1]
                if math.sqrt(float((patch.astype(np.float64) ** 2).mean())) < PATCH_FLOOR:
                    continue

                # المنافسة: أي ميلٍ يستجيب لهذه الرقعة أكثر
                responses = [float((patch * kernel).sum()) for kernel in self._gabor]
                winner = int(np.argmax([abs(r) for r in responses]))

                # أوجا على الفائز وحده: Δw = η·y·(x − y·w)
                kernel = self._gabor[winner]
                y = responses[winner]
                if not math.isfinite(y):
                    continue
                update = rate * y * (patch - y * kernel)
                kernel += np.where(np.isfinite(update), update, 0).astype(np.float32)
                self._recenter(kernel)

    def _recenter(self, kernel: np.ndarray) -> None:
        """إعادة تصفير المجموع بعد كل تعديل: النواة كاشفةُ حدٍّ لا مقياسُ سطوع،
        وأي انحرافٍ في مجموعها يجعلها تستجيب لإضاءة الغرفة بدل شكل الشيء.
        """
        kernel -= kernel.mean()
        # وتُعاد إلى طول الوحدة: أوجا تفعلها بالتقارب، والتصريح بها يمنع الانجراف
        length = math.sqrt(float((kernel.astype(np.float64) ** 2).sum()))
        if length > 1e-6:
            kernel /= np.float32(length)

    def see(self, retina: RetinaSignal) -> VisualPercept:
        """النظر: من إشارة الشبكية إلى وصف هندسي."""
        self._glances += 1
        size = retina.size or SENSE_DIMS.retina
        features = vec(VISION_FEATURES)

        luminance = np.asarray(retina.luminance, dtype=np.float32).reshape(size, size)
        edges = self._center_surround(luminance)
        # التشكّل قبل القياس: ما يراه الآن يُعدّل عينه، ثم يُوصَف بها كما صارت
        self._shape(edges)

        # ١. طاقة الميول
        edge_energy = 0.0
        for o in range(ORIENTATIONS):
            response = self._convolve(edges, self._gabor[o])
            self._pool(response, POOL, features, o * POOL * POOL, rectify=True)
            edge_energy += float(response.sum())
        edge_energy /= ORIENTATIONS * size * size

        # ٢. اللون على شبكة أخشن
        color_base = ORIENTATIONS * POOL * POOL
        red_green = np.asarray(retina.red_green, dtype=np.float32).reshape(size, size)
        blue_yellow = np.asarray(retina.blue_yellow, dtype=np.float32).reshape(size, size)
        self._pool(luminance, COLOR_POOL, features, color_base)
        self._pool(red_green, COLOR_POOL, features, color_base + COLOR_POOL * COLOR_POOL)
        self._pool(blue_yellow, COLOR_POOL, features, color_base + 2 * COLOR_POOL * COLOR_POOL)

        # ٣. خصائص عامة: أبعاد الشيء وموضعه — «الأبعاد» في وصف الإدراك
        global_base = color_base + 3 * COLOR_POOL * COLOR_POOL
        stats = self._describe_shape(luminance, red_green, blue_yellow, edges)
        for i in range(min(len(stats), 12)):
            features[global_base + i] = stats[i]

        # ٤. الحركة: فرق هذا الإطار عن سابقه — وهذا مسار مستقلّ في الدماغ (الظهري)
        motion_base = global_base + 12
        motion = 0.0
        if self._previous is not None and self._previous.size == luminance.size:
            diff = np.abs(luminance - self._previous)
            motion = float(diff.mean())
            self._pool(diff, COLOR_POOL, features, motion_base)
        self._previous = luminance.copy()

        # التسوية بعد كل شيء: تُذهب أثر الإضاءة الكلية فيبقى **الشكل**. بلا هذه
        # الخطوة يصير الشيء نفسه في غرفة مظلمة شيئاً آخر عند زبير.
        description = normalized(features)

        mean_luminance = stats[0] if stats else 0.0
        return VisualPercept(
            features=description,
            motion=clamp(motion * 4, 0, 1),
            salience=clamp(edge_energy * 6 + (stats[1] if len(stats) > 1 else 0.0), 0, 1),
            dark=mean_luminance < 0.06,
        )

    def _describe_shape(
        self,
        luminance: np.ndarray,
        red_green: np.ndarray,
        blue_yellow: np.ndarray,
        edges: np.ndarray,
    ) -> list[float]:
        """أبعاد الشيء: امتلاؤه وموضعه وانتشاره ونسبته وتناظره."""
        size = luminance.shape[0]
        count = size * size
        lum = luminance.astype(np.float64)
        strength = np.abs(edges.astype(np.float64))

        mean = float(lum.mean())
        variance = max(0.0, float((lum * lum).mean()) - mean * mean)
        contrast = math.sqrt(variance)

        mass = float(strength.sum())
        xs, ys = np.meshgrid(np.arange(size, dtype=np.float64), np.arange(size, dtype=np.float64))
        # مركز ثقل الحدود: أين الشيء في المنظر — يسار أم يمين، أعلى أم أسفل
        centroid_x = float((strength * xs).sum()) / mass / (size - 1) if mass > 1e-6 else 0.5
        centroid_y = float((strength * ys).sum()) / mass / (size - 1) if mass > 1e-6 else 0.5

        nx = xs / (size - 1)
        ny = ys / (size - 1)
        spread_x = float((strength * (nx - centroid_x) ** 2).sum())
        spread_y = float((strength * (ny - centroid_y) ** 2).sum())
        spread_x = math.sqrt(spread_x / mass) if mass > 1e-6 else 0.0
        spread_y = math.sqrt(spread_y / mass) if mass > 1e-6 else 0.0

        left_mass = float(strength[nx < 0.5].sum())
        right_mass = float(strength[nx >= 0.5].sum())

        # نسبة الشيء: أعرض أم أطول. والتناظر: هل شقّاه متشابهان
        aspect = clamp(spread_x / spread_y, 0, 3) / 3 if spread_y > 1e-6 else 0.5
        total = left_mass + right_mass
        symmetry = 1 - abs(left_mass - right_mass) / total if total > 1e-6 else 1.0

        return [
            mean,
            contrast,
            float(red_green.astype(np.float64).mean()),
            float(blue_yellow.astype(np.float64).mean()),
            clamp(mass / count * 4, 0, 1),
            clamp(mean * 1.2, 0, 1),
            centroid_x,
            centroid_y,
            spread_x,
            spread_y,
            aspect,
            symmetry,
        ]

    # هذا الفص مُوَلَّد لا متعلَّم في أصله: مرشّحاته مبنيّة من دالة غابور لا
    # مُدرَّبة على بيانات. ثم صارت تتشكّل بما يرى في فترته الحرجة، فتُحفَظ نواه.

    def save(self) -> VisualCortexState:
        return {
            "glances": self._glances,
            "kernels": [[float(x) for x in k.reshape(-1)] for k in self._gabor],
        }

    def load(self, state: VisualCortexState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            glances = state.get("glances")
            if isinstance(glances, (int, float)) and not isinstance(glances, bool):
                if math.isfinite(glances):
                    self._glances = max(0, int(glances))
            # النوى تُستعاد إن كانت سليمة الطول والقيم. نواةٌ عطبة تعني عيناً
            # عمياء في اتجاه كامل، ولذلك تُفحَص قبل أن تُقبل ويُترك المولود منها
            # بديلاً.
            saved = state.get("kernels")
            if isinstance(saved, list) and len(saved) == ORIENTATIONS:
                width = KERNEL_SIZE * KERNEL_SIZE
                for o in range(ORIENTATIONS):
                    row = saved[o]
                    if not isinstance(row, list) or len(row) != width:
                        continue
                    if not all(
                        isinstance(v, (int, float))
                        and not isinstance(v, bool)
                        and math.isfinite(v)
                        for v in row
                    ):
                        continue
                    self._gabor[o][:, :] = np.asarray(row, dtype=np.float32).reshape(
                        KERNEL_SIZE, KERNEL_SIZE
                    )
        except Exception:
            # لا أثر: الفص لا يحمل معرفةً عن العالم تُفقَد
            return
