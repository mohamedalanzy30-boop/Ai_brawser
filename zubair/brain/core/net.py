"""————— الشبكات العصبية: انتشار أمامي وخلفي مكتوبان بيدنا —————

هنا يقع التعلّم الحقيقي. لا مكتبة تحسب المشتقّات لنا: كل مشتق مُشتَقّ يدوياً
ومكتوب صريحاً. الطبقة الواحدة بسيطة (y = x·W + b ثم تنشيط)، لكن تركيبها في
الفصوص هو ما يجعل زبير يعمّم بدل أن يحفظ.

لماذا Adam لا الانحدار البسيط: زبير يتعلّم من درس واحد لا من مليون. المُحسِّن
البسيط بمعدل ثابت إما يتحرّك أقل من أن يتعلّم أو أكثر من أن يستقر. Adam يُعاير
خطوته لكل وزن على حدة، فيلتقط من الأمثلة القليلة ما لا يلتقطه غيره.

وكلُّ حسابٍ في المُحسِّن يجري بدقّةٍ مضاعفة ثم يُخزَّن مفرداً — كما كان في
المحرّك الأصلي حرفاً بحرف. والفرق ليس تجميلاً: عزمٌ يُقرَّب مرّتين في الخطوة
الواحدة يزيح الوزن إزاحةً تتراكم على آلاف الخطوات.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict

import numpy as np

from .compat import pick
from .tensor import (
    Activation,
    Rng,
    Vec,
    checked_vec,
    d_relu_from_output,
    d_sigmoid_from_output,
    d_tanh_from_output,
    matvec,
    matvec_transposed,
    pack_vec,
    read_vec,
    relu_into,
    sigmoid_into,
    tanh_into,
    unpack_vec,
    vec,
)

if TYPE_CHECKING:
    from .types import ComputePort


class DenseState(TypedDict):
    in_dim: int
    out_dim: int
    #: الأوزان بايتاتٍ مضغوطة — وتُقرأ مصفوفةَ أرقامٍ في الأدمغة المحفوظة قبل الضغط
    w: str | list[float]
    b: str | list[float]
    steps: int


class Dense:
    """طبقة موصولة بالكامل: العملة الأساسية في كل فصوص زبير."""

    __slots__ = (
        "_dx_buffer",
        "_g_b",
        "_g_w",
        "_last_x",
        "_last_y",
        "_m_b",
        "_m_w",
        "_outer",
        "_scratch_a",
        "_scratch_b",
        "_steps",
        "_v_b",
        "_v_w",
        "activation",
        "b",
        "in_dim",
        "out_dim",
        "w",
    )

    def __init__(
        self,
        in_dim: int,
        out_dim: int,
        activation: Activation = "tanh",
        rng: Rng | None = None,
        *,
        zero: bool = False,
    ) -> None:
        self.in_dim = in_dim
        self.out_dim = out_dim
        self.activation: Activation = activation
        #: الأوزان بترتيب الصفوف: w[i*out_dim + j] يصل المدخل i بالخرج j
        self.w = vec(in_dim * out_dim)
        self.b = vec(out_dim)
        # عزوم Adam: المتوسط والتباين المتحرّكان لكل وزن.
        #
        # وهي **float64 أصلاً** لا float32 يُحوَّل في كل خطوة. والحساب كما هو
        # بتّةً بتّة — إنما كانت الخطوة تُخصّص أربع مصفوفات float64 بحجم الأوزان
        # في كل مرّة. وعلى شبكة القصد بعد التوسيع (٦٨ ألف وزن) ذاك ميغابايتان
        # لكل مثال، وألفُ مثالٍ في التوريث وحده.
        #
        # ولا تُحفظ العزوم أصلاً (انظر أسفل الملف)، فنوعُها شأنٌ داخلي محض.
        self._m_w = np.zeros(in_dim * out_dim, dtype=np.float64)
        self._v_w = np.zeros(in_dim * out_dim, dtype=np.float64)
        self._m_b = np.zeros(out_dim, dtype=np.float64)
        self._v_b = np.zeros(out_dim, dtype=np.float64)
        self._steps = 0
        # التدرّجات المتراكمة قبل الخطوة
        self._g_w = vec(in_dim * out_dim)
        self._g_b = vec(out_dim)
        # ————— مخازنُ عملٍ ثابتة: الحسابُ بلا تخصيص —————
        #
        # خطوةُ Adam كانت تُخصّص ستّ مصفوفات بحجم الأوزان في كل مرّة. وعلى شبكة
        # القصد بعد التوسيع (٦٨ ألف وزن) ذاك ثلاثةُ ميغابايتات لكل مثال، وألفُ
        # مثالٍ في التوريث وحده — ثلاثةُ غيغابايتات تمرّ على مُجمِّع القمامة بلا
        # أن يتغيّر رقمٌ واحد في النتيجة.
        #
        # فتُخصَّص مرّةً عند البناء وتُعاد كتابتُها في مكانها. وهي داخليّة محضة:
        # لا تُحفظ ولا تُقرأ من خارج الطبقة.
        self._scratch_a = np.zeros(in_dim * out_dim, dtype=np.float64)
        self._scratch_b = np.zeros(in_dim * out_dim, dtype=np.float64)
        self._outer = np.zeros((in_dim, out_dim), dtype=np.float32)
        # آخر مدخل وخرج — نحتاجهما في الانتشار الخلفي
        self._last_x = vec(in_dim)
        self._last_y = vec(out_dim)
        self._dx_buffer = vec(in_dim)

        # وطبقةٌ تُبنى أوزانُها بيدٍ بعد إنشائها (`core/decision_net.py`: تولد تحسب قواعد) لا تُهيّأ عشوائياً ثم تُمحى:
        # التهيئةُ حلقةُ بايثون وزناً وزناً، وقِيس أن خمسين ألفاً منها لكل دماغٍ جديد زادت الامتحانَ ثلثاً
        if zero:
            return
        # تهيئة Xavier: التباين يتناسب عكسياً مع عدد المداخل، وإلا تشبّعت tanh
        # من أول تمرير فمات التدرّج ولم يتعلّم شيئاً أبداً
        generator = rng if rng is not None else Rng(0x2B17)
        limit = math.sqrt(6 / (in_dim + out_dim))
        for i in range(self.w.size):
            self.w[i] = generator.uniform(-limit, limit)

    @property
    def steps(self) -> int:
        return self._steps

    def forward(self, x: Vec, compute: ComputePort | None = None) -> Vec:
        """التمرير الأمامي. حين يُعطى منفذ حساب يُنفَّذ حيث يقرّر المُرسِل."""
        self._last_x[: self.in_dim] = x[: self.in_dim]
        if compute is not None:
            y = compute.dense(x, self.w, self.b, self.in_dim, self.out_dim, self.activation)
            self._last_y[: self.out_dim] = y[: self.out_dim]
            return self._last_y
        matvec(self._last_y, x, self.w, self.in_dim, self.out_dim)
        self._last_y += self.b
        self._apply_activation(self._last_y)
        return self._last_y

    def _apply_activation(self, y: Vec) -> None:
        match self.activation:
            case "tanh":
                tanh_into(y)
            case "sigmoid":
                sigmoid_into(y)
            case "relu":
                relu_into(y)
            case _:
                pass

    def backward(self, dy: Vec) -> Vec:
        """الانتشار الخلفي: يستلم مشتق الخسارة بالنسبة للخرج، ويعيد مشتقها
        بالنسبة للمدخل ليُمرَّر إلى الطبقة التي قبله. التدرّجات تتراكم حتى تُطلب
        الخطوة.

        تنبيه: `dy` يُعدَّل في مكانه (لتفادي تخصيص ذاكرة في كل نبضة)، فلا تُعِد
        استخدامه بعد النداء.
        """
        match self.activation:
            case "tanh":
                d_tanh_from_output(self._last_y, dy)
            case "sigmoid":
                d_sigmoid_from_output(self._last_y, dy)
            case "relu":
                d_relu_from_output(self._last_y, dy)
            case _:
                pass

        # الضربُ الخارجي x⊗dy هو تدرّج الأوزان. والمدخلات هنا متفرّقة جداً،
        # لكن numpy تحسب الكتلة كلَّها أسرع ممّا تتخطّى أصفارها واحداً واحداً.
        np.multiply(self._last_x[:, None], dy[: self.out_dim][None, :], out=self._outer)
        self._g_w += self._outer.reshape(-1)
        self._g_b += dy[: self.out_dim]

        return matvec_transposed(self._dx_buffer, dy, self.w, self.in_dim, self.out_dim)

    def step(self, lr: float = 0.02) -> None:
        """خطوة Adam: تُطبَّق التدرّجات المتراكمة ثم تُصفّر."""
        self._steps += 1
        beta1 = 0.9
        beta2 = 0.999
        eps = 1e-8
        # تصحيح الانحياز: العزوم تبدأ من صفر، فبلا التصحيح تكون الخطوات الأولى
        # أصغر بكثير مما يجب — وزبير كل خطواته أولى
        c1 = 1 - beta1**self._steps
        c2 = 1 - beta2**self._steps

        n_w = self.in_dim * self.out_dim
        for grad, moment, variance, param, size in (
            (self._g_w, self._m_w, self._v_w, self.w, n_w),
            (self._g_b, self._m_b, self._v_b, self.b, self.out_dim),
        ):
            g = self._scratch_a[:size]
            t = self._scratch_b[:size]
            np.copyto(g, grad)

            # m ← β₁m + (1−β₁)g
            moment *= beta1
            np.multiply(g, 1 - beta1, out=t)
            moment += t
            # v ← β₂v + (1−β₂)g²
            variance *= beta2
            np.multiply(g, g, out=t)
            t *= 1 - beta2
            variance += t

            # الخطوة: (lr·m/c₁) ÷ (√(v/c₂) + ε)
            np.divide(moment, c1, out=t)
            t *= lr
            np.divide(variance, c2, out=g)
            np.sqrt(g, out=g)
            g += eps
            np.divide(t, g, out=t)
            # والطرحُ يُحسب في float64 ثم يُقصَر إلى float32 مرّةً واحدة — وهو
            # عين ما كان يفعله `param[:] = param.astype(float64) - …`.
            param -= t
            grad.fill(0)

    def step_plain(self, lr: float = 0.03) -> None:
        """خطوة انحدار بسيطة: التغيير يتناسب مع حجم الخطأ فيهدأ عند الاقتراب.

        لماذا لا Adam هنا: Adam يُعاير خطوته بعزومه فتصير ثابتة الحجم تقريباً
        مهما صغر الخطأ — وهذا مطلوب في التعلّم المُوجَّه (لالتقاط الإشارة من
        أمثلة قليلة)، وكارثة في التعلّم المعزَّز: القيمة المتوقَّعة تعبر هدفها
        ثم تعبره راجعةً فلا تستقرّ أبداً، فيصير «الدوبامين» ضجيجاً لا مفاجأة.
        قِسته: بخطوة Adam تجاوزت القيمة ٢٫٤ لمكافأة أقصاها ١.
        """
        self.w[:] = self.w.astype(np.float64) - lr * self._g_w.astype(np.float64)
        self._g_w.fill(0)
        self.b[:] = self.b.astype(np.float64) - lr * self._g_b.astype(np.float64)
        self._g_b.fill(0)

    # ————— ولا تُحفظ عزوم Adam —————
    #
    # كانت تُحفظ، فكان كلُّ فصٍّ يُكتب **ثلاث مرات**: وزنُه ومعه عزماه. وهي
    # ليست معرفةً بل أثرُ مُحسِّنٍ يقيس اتّجاه الخطوات الأخيرة، وفقدانها يُكلّف
    # خطواتٍ معدودة من التكيّف لا حرفاً من علم.
    #
    # والفرق بين ما هو معرفةٌ وما هو سقالةٌ للتعلّم يجب أن يظهر في **ما يُكتب
    # على الجهاز**: الأول يُحفظ، والثاني يُعاد بناؤه.

    def save(self) -> DenseState:
        return {
            "in_dim": self.in_dim,
            "out_dim": self.out_dim,
            "w": pack_vec(self.w),
            "b": pack_vec(self.b),
            "steps": self._steps,
        }

    def load(self, state: DenseState | Any) -> None:
        # لا نثق بالحجم: دماغ محفوظ بنسخة أقدم قد تختلف أبعاده، والانفجار هنا
        # يعني فقدان دماغ زبير كله. نتجاهل الحالة غير المطابقة ونُبقي التهيئة.
        if not isinstance(state, dict):
            return
        if pick(state, "in_dim") != self.in_dim or pick(state, "out_dim") != self.out_dim:
            return
        # ————— ولا يُحمَّل نصفُ حالة —————
        #
        # كان يُقرأ بـ`read_vec` وهو لا يفحص طولاً ولا انتهاءً: كتلةٌ مبتورة
        # تُنتج شبكةً نصفُها أصفارٌ صامتة، وقيمةٌ NaN واحدة تُسمّم كلَّ وزنٍ في
        # الفصّ من أوّل خطوة. والحارس موجودٌ في المشروع (`checked_vec`) ويُستعمل
        # في المعجم والمهاد وحدهما — فيُعمَّم هنا.
        #
        # وإن سقط أحدُ المتّجهين تُترك التهيئة كما هي **كاملةً**: نصفُ حالةٍ
        # محمَّلة أسوأ من حالةٍ لم تُحمَّل، لأن الأولى تبدو سليمة.
        weights = checked_vec(state.get("w"), self.w.size)
        biases = checked_vec(state.get("b"), self.b.size)
        if weights is None or biases is None:
            return
        self.w[:] = weights
        self.b[:] = biases
        # والعزوم تبدأ صفراً — وهذا أرخص من أن يُكتب ضِعفا الملف في كل درس.
        self._m_w.fill(0)
        self._v_w.fill(0)
        self._m_b.fill(0)
        self._v_b.fill(0)
        # ————— ويبدأ عدّادُ الخطوات صفراً معها —————
        #
        # كان يُستعاد، والعزومُ مصفَّرة. وتصحيحُ انحياز Adam يقسم على
        # `1-β₁ᵗ` و`√(1-β₂ᵗ)`، وكلاهما ≈١ عند t كبير — فتُقسَم عزومٌ صفرية
        # على واحد بدل أن تُقسَم على تصحيحٍ يناسب حداثتها. قِيس على تدرّجٍ ثابت:
        # الخطوة الأولى بعد الاستعادة **٣٫١٥×** حجمها الطبيعي، والخامسة ٥٫٧٨×.
        #
        # والتعليق الذي كان هنا يعد بعكس ذلك: «خطواتٌ أوّليةٌ أحذر». فصار
        # العدّاد يبدأ من حيث بدأت العزوم — وذاك معنى «أحذر» فعلاً.
        self._steps = 0


# ————— النموّ العصبيّ: شبكةٌ تكبر بقدر ما تحتاج (2026-10-07، طلبُ الأب: «تكبير الشبكات بخلايا وطبقاتٍ أكثر حسب ما
# يحتاج الدماغ وتطوره») —————
#
# قِيس مرّةً أن تكبيرَ الأبعاد كلِّها دفعةً واحدة (١٢٨/٢٥٦) لم يُحسّن مقياساً وكسر سبعة حرّاس (`types.Dims`). فالنموُّ هنا
# غيرُ ذلك في ثلاثة: **(١)** لا يمسّ إلا الطبقاتِ الخفيّة — دخلُ الشبكة وخرجُها عقدٌ مع ما حولها لا يتغيّر؛ **(٢)** يولد
# الجديدُ **لا يغيّر شيئاً** — خليةٌ جديدة وزنُها إلى ما بعدها صفر، وطبقةٌ جديدة فرعٌ موازٍ (`Residual`) خرجُه صفر — فالشبكةُ
# بعد النموّ تحسب ما كانت تحسبه رياضياً (ولا يتغيّر إلا تقريبُ آخر خانةٍ على بعض المعالجات)، ثم يتعلّم الجديد؛ **(٣)** متى ينمو ومتى يُقصّ قرارٌ في `core/neurogenesis.py`
# بحاجةٍ مقيسة (خطأٌ لا يتحسّن) وطورٍ (دروسٌ تكفي)، وما لم ينفع في فترة اختبارٍ يُقصّ.

#: كم تحديثاً في النافذة الواحدة التي يُقارَن الخطأُ عند طرفيها
GROWTH_WINDOW = 100
#: تحسّنٌ نسبيٌّ أقلّ من هذا في نافذة = «لا يتحسّن»
GROWTH_IMPROVE_MIN = 0.02
#: معاملُ المتوسّط المتحرّك للخطأ: نحو نافذتين من الذاكرة
GROWTH_EMA = 2 / (GROWTH_WINDOW + 1)
#: أقصى ما تبلغه الطبقةُ الخفيّة نسبةً إلى ولادتها، وأقصى الطبقات المضافة — سقفُ ذاكرة الجوال
MAX_WIDTH_FACTOR = 4
MAX_RESIDUALS = 2


class GrowthStats:
    """ما تعرفه الشبكةُ عن حاجتها: خطؤها المتحرّك وهل كفّ عن التحسّن، وما نما منها وما قُصّ. يُحفَظ معها."""

    __slots__ = (
        "err",
        "events",
        "plateaus",
        "probation",
        "pruned",
        "since_event",
        "updates",
        "window_count",
        "window_start",
    )

    def __init__(self) -> None:
        self.updates = 0
        self.err = math.nan
        self.window_start = math.nan
        self.window_count = 0
        #: نوافذُ متتالية لم يتحسّن فيها الخطأ
        self.plateaus = 0
        #: تحديثاتٌ منذ آخر نموٍّ أو قصّ
        self.since_event = 0
        #: كم مرّةً نما فبقي نموُّه — به يُعرَف طورُه التالي
        self.events = 0
        #: كم نموّاً قُصّ لأنه لم ينفع — يُطيل الصبرَ قبل نموٍّ بعده
        self.pruned = 0
        #: نموٌّ في فترة اختبار: {"before": خطؤه قبل النموّ، "state": الشبكةُ قبله، "kind": "widen"|"deepen"}
        self.probation: dict[str, Any] | None = None

    def observe(self, error: float) -> None:
        if not math.isfinite(error):
            return
        self.updates += 1
        self.since_event += 1
        self.err = error if not math.isfinite(self.err) else self.err + GROWTH_EMA * (error - self.err)
        if not math.isfinite(self.window_start):
            self.window_start = self.err
        self.window_count += 1
        if self.window_count >= GROWTH_WINDOW:
            base = max(self.window_start, 1e-9)
            improved = (self.window_start - self.err) / base
            self.plateaus = self.plateaus + 1 if improved < GROWTH_IMPROVE_MIN else 0
            self.window_start = self.err
            self.window_count = 0

    def reset_after_event(self) -> None:
        self.since_event = 0
        self.plateaus = 0
        self.window_count = 0
        self.window_start = self.err

    def save(self) -> dict[str, Any]:
        return {
            "updates": self.updates,
            "err": self.err if math.isfinite(self.err) else None,
            "window_start": self.window_start if math.isfinite(self.window_start) else None,
            "window_count": self.window_count,
            "plateaus": self.plateaus,
            "since_event": self.since_event,
            "events": self.events,
            "pruned": self.pruned,
            "probation": self.probation,
        }

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return

        def count(key: str) -> int:
            value = state.get(key)
            return max(0, int(value)) if isinstance(value, (int, float)) and math.isfinite(value) else 0

        def real(key: str) -> float:
            value = state.get(key)
            return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else math.nan

        self.updates = count("updates")
        self.err = real("err")
        self.window_start = real("window_start")
        self.window_count = min(count("window_count"), GROWTH_WINDOW)
        self.plateaus = count("plateaus")
        self.since_event = count("since_event")
        self.events = count("events")
        self.pruned = count("pruned")
        probation = state.get("probation")
        self.probation = (
            probation
            if isinstance(probation, dict)
            and isinstance(probation.get("state"), dict)
            and isinstance(probation.get("before"), (int, float))
            else None
        )


class ResidualState(TypedDict):
    kind: str
    u: DenseState
    v: DenseState


class Residual:
    """طبقةٌ تُضاف وسطَ الشبكة **ولا تغيّر حسابها**: h + V·tanh(U·h)، و`V` يولد صفراً.

    فيوم تُضاف تمرّر ما يصلها كما هو حرفاً، ثم يتعلّم فرعُها ما عجزت عنه الطبقاتُ قبلها. وطبقتاها `Dense` عاديّتان،
    فيراهما الحارسُ (`core/glia.py:iter_nets`) ويفحص أوزانهما كغيرهما.
    """

    __slots__ = ("_dx", "_out", "u", "v")

    def __init__(self, dim: int, hidden: int, rng: Rng | None = None) -> None:
        self.u = Dense(dim, hidden, "tanh", rng)
        self.v = Dense(hidden, dim, "none", zero=True)
        self._out = vec(dim)
        self._dx = vec(dim)

    @property
    def in_dim(self) -> int:
        return self.u.in_dim

    @property
    def out_dim(self) -> int:
        return self.v.out_dim

    @property
    def activation(self) -> Activation:
        return "none"

    def forward(self, x: Vec, compute: ComputePort | None = None) -> Vec:
        branch = self.v.forward(self.u.forward(x, compute), compute)
        np.add(x[: self.in_dim], branch[: self.out_dim], out=self._out)
        return self._out

    def backward(self, dy: Vec) -> Vec:
        np.copyto(self._dx, dy[: self.out_dim])
        through = self.u.backward(self.v.backward(dy))
        self._dx += through[: self.in_dim]
        return self._dx

    def step(self, lr: float = 0.02) -> None:
        self.u.step(lr)
        self.v.step(lr)

    def step_plain(self, lr: float = 0.03) -> None:
        self.u.step_plain(lr)
        self.v.step_plain(lr)

    def save(self) -> ResidualState:
        return {"kind": "residual", "u": self.u.save(), "v": self.v.save()}


class MlpState(TypedDict):
    layers: list[DenseState | ResidualState]
    growth: NotRequired[dict[str, Any]]


class Mlp:
    """شبكة من طبقات متتالية، بانتشار خلفي كامل عبرها — وتنمو طبقتُها الخفيّة بقدر حاجتها (`widen`/`deepen`)."""

    __slots__ = ("_born", "growth", "layers")

    def __init__(
        self,
        dims: Sequence[int],
        activations: Sequence[Activation],
        rng: Rng | None = None,
    ) -> None:
        if len(dims) < 2:
            raise ValueError("الشبكة تحتاج بُعد دخل وبُعد خرج على الأقل")
        self.layers: list[Dense | Residual] = []
        acts: list[Activation] = []
        for i in range(len(dims) - 1):
            act: Activation = activations[i] if i < len(activations) else "tanh"
            acts.append(act)
            self.layers.append(Dense(dims[i], dims[i + 1], act, rng))
        #: كيف وُلدت: الأبعادُ والتنشيطات — بها يُعرَف سقفُ النموّ، ويُبنى ما حُفظ نامياً
        self._born: tuple[tuple[int, ...], tuple[Activation, ...]] = (
            tuple(int(d) for d in dims),
            tuple(acts),
        )
        self.growth = GrowthStats()

    # ————— ما يُقرأ عن النموّ —————

    @property
    def growable(self) -> bool:
        """تنمو الشبكاتُ ذواتُ طبقةٍ خفيّةٍ واحدةٍ وُلدت بها — دخلٌ ← خفيّة ← خرج."""
        return len(self._born[0]) == 3

    @property
    def born_hidden(self) -> int:
        return self._born[0][1] if self.growable else 0

    @property
    def hidden(self) -> int:
        first = self.layers[0]
        return first.out_dim if self.growable else 0

    @property
    def residuals(self) -> int:
        return sum(1 for layer in self.layers if isinstance(layer, Residual))

    def shape(self) -> str:
        """«٢٦ ← ٢٤ ← ٩»، و«+طبقة» لكل فرعٍ مضاف."""
        dims = [str(self.layers[0].in_dim)] + [
            str(layer.out_dim) for layer in self.layers if isinstance(layer, Dense)
        ]
        extra = "".join(" +طبقة" for _ in range(self.residuals))
        return " ← ".join(dims) + extra

    def parameters(self) -> int:
        total = 0
        for layer in self.layers:
            parts = (layer.u, layer.v) if isinstance(layer, Residual) else (layer,)
            total += sum(part.w.size + part.b.size for part in parts)
        return total

    def can_widen(self) -> bool:
        return self.growable and self.residuals == 0 and self.hidden < self.born_hidden * MAX_WIDTH_FACTOR

    def can_deepen(self) -> bool:
        return self.growable and self.residuals < MAX_RESIDUALS

    # ————— النموّ: يولد الجديد لا يغيّر شيئاً —————

    def widen(self, add: int, rng: Rng | None = None) -> int:
        """يضيف `add` خليةً إلى الطبقة الخفيّة (حتى السقف). مداخلُها عشوائيةٌ صغيرة، ومخارجُها أصفار — فالخرجُ هو هو.

        يعيد كم خليةً أُضيفت فعلاً.
        """
        if not self.can_widen() or add <= 0:
            return 0
        first, last = self.layers[0], self.layers[-1]
        assert isinstance(first, Dense) and isinstance(last, Dense)
        old = first.out_dim
        new = min(old + int(add), self.born_hidden * MAX_WIDTH_FACTOR)
        if new <= old:
            return 0
        generator = rng if rng is not None else Rng(0x6E0E + new)
        grown_in = Dense(first.in_dim, new, first.activation, zero=True)
        w_in = grown_in.w.reshape(first.in_dim, new)
        w_in[:, :old] = first.w.reshape(first.in_dim, old)
        limit = math.sqrt(6 / (first.in_dim + new))
        for i in range(first.in_dim):
            for j in range(old, new):
                w_in[i, j] = generator.uniform(-limit, limit)
        grown_in.b[:old] = first.b
        grown_out = Dense(new, last.out_dim, last.activation, zero=True)
        grown_out.w.reshape(new, last.out_dim)[:old, :] = last.w.reshape(old, last.out_dim)
        grown_out.b[:] = last.b
        self.layers[0], self.layers[-1] = grown_in, grown_out
        return new - old

    def deepen(self, rng: Rng | None = None) -> bool:
        """يضيف طبقةً خفيّةً (فرعاً موازياً خرجُه صفر) قبل طبقة الخرج. يعيد: أُضيفت؟"""
        if not self.can_deepen():
            return False
        width = self.hidden
        generator = rng if rng is not None else Rng(0xDEE9 + self.residuals)
        self.layers.insert(len(self.layers) - 1, Residual(width, width, generator))
        return True

    # ————— التعلّم —————

    def forward(self, x: Vec, compute: ComputePort | None = None) -> Vec:
        current = x
        for layer in self.layers:
            current = layer.forward(current, compute)
        return current

    def backward(self, dy: Vec) -> Vec:
        """يُمرِّر مشتق الخسارة من الخرج إلى الدخل، ويعيد مشتقها عند الدخل.

        وقبل ذلك يُسجَّل أكبرُ خطأٍ في الخرج (`GrowthStats.observe`): هو الإشارةُ التي يُعرَف بها أن الشبكة كفّت عن
        التحسّن — في التعلّم الموجَّه فرقُ التوقّع عن الهدف، وفي المعزَّز الدوبامين نفسُه.
        """
        out = self.layers[-1].out_dim
        if out > 0:
            self.growth.observe(float(np.max(np.abs(dy[:out]))))
        current = dy
        for layer in reversed(self.layers):
            current = layer.backward(current)
        return current

    def step(self, lr: float = 0.02) -> None:
        for layer in self.layers:
            layer.step(lr)

    def step_plain(self, lr: float = 0.03) -> None:
        """انحدار بسيط عبر كل الطبقات — للتعلّم المعزَّز. انظر `Dense.step_plain`."""
        for layer in self.layers:
            layer.step_plain(lr)

    # ————— الحفظ: والشبكةُ النامية تُقرأ بحجمها —————

    def save(self) -> MlpState:
        state: MlpState = {"layers": [layer.save() for layer in self.layers]}
        if self.growable:
            state["growth"] = self.growth.save()
        return state

    def load(self, state: MlpState | Any) -> None:
        if not isinstance(state, dict):
            return
        layers = state.get("layers")
        if not isinstance(layers, list):
            return
        if self._same_structure(layers):
            for layer, saved in zip(self.layers, layers, strict=True):
                if isinstance(layer, Residual):
                    layer.u.load(saved.get("u"))
                    layer.v.load(saved.get("v"))
                else:
                    layer.load(saved)
        elif self.growable:
            rebuilt = self._rebuild(layers)
            if rebuilt is None:
                return
            self.layers = rebuilt
        else:
            return
        if self.growable:
            self.growth = GrowthStats()
            self.growth.load(state.get("growth"))

    def restore_structure(self, state: MlpState | Any) -> bool:
        """يرجع إلى شبكةٍ محفوظة بحجمها ولو كان أصغر (قصُّ نموٍّ لم ينفع) — ويُبقي إحصاءَ النموّ كما هو."""
        if not isinstance(state, dict) or not isinstance(state.get("layers"), list):
            return False
        layers = state["layers"]
        if self._same_structure(layers):
            self.load({"layers": layers, "growth": self.growth.save()})
            return True
        rebuilt = self._rebuild(layers) if self.growable else None
        if rebuilt is None:
            return False
        self.layers = rebuilt
        return True

    def _same_structure(self, layers: list[Any]) -> bool:
        if len(layers) != len(self.layers):
            return False
        for layer, saved in zip(self.layers, layers, strict=True):
            if not isinstance(saved, dict):
                return False
            if isinstance(layer, Residual) != (saved.get("kind") == "residual"):
                return False
            dims = saved.get("u") if isinstance(layer, Residual) else saved
            if not isinstance(dims, dict) or pick(dims, "in_dim") != layer.in_dim:
                return False
            if not isinstance(layer, Residual) and pick(saved, "out_dim") != layer.out_dim:
                return False
        return True

    def _rebuild(self, layers: list[Any]) -> list[Dense | Residual] | None:
        """يبني الشبكةَ بالحجم الذي حُفظت به — دخلٌ ← خفيّة (حتى السقف) ← فروعٌ (حتى سقفها) ← خرج — أو `None` إن خالف
        ما حُفظ ما تقدر هذه الشبكةُ أن تنمو إليه. ولا يُبنى نصفُ شبكة: وزنٌ واحدٌ معطوب يُبقي الشبكةَ كما هي."""
        (dims, acts) = self._born
        if len(layers) < 2 or any(not isinstance(item, dict) for item in layers):
            return None
        first, last, middle = layers[0], layers[-1], layers[1:-1]
        if first.get("kind") == "residual" or last.get("kind") == "residual":
            return None
        if len(middle) > MAX_RESIDUALS or any(item.get("kind") != "residual" for item in middle):
            return None
        width = pick(first, "out_dim")
        if (
            pick(first, "in_dim") != dims[0]
            or pick(last, "out_dim") != dims[-1]
            or not isinstance(width, int)
            or not dims[1] <= width <= dims[1] * MAX_WIDTH_FACTOR
            or pick(last, "in_dim") != width
        ):
            return None
        built: list[Dense | Residual] = []
        head = Dense(dims[0], width, acts[0], zero=True)
        if not _loads(head, first):
            return None
        built.append(head)
        for item in middle:
            u, v = item.get("u"), item.get("v")
            if not isinstance(u, dict) or not isinstance(v, dict):
                return None
            hidden = pick(u, "out_dim")
            if (
                pick(u, "in_dim") != width
                or pick(v, "out_dim") != width
                or not isinstance(hidden, int)
                or not 1 <= hidden <= width
                or pick(v, "in_dim") != hidden
            ):
                return None
            block = Residual(width, hidden, Rng(1))
            if not _loads(block.u, u) or not _loads(block.v, v):
                return None
            built.append(block)
        tail = Dense(width, dims[-1], acts[-1], zero=True)
        if not _loads(tail, last):
            return None
        built.append(tail)
        return built


def _loads(layer: Dense, saved: Any) -> bool:
    """يحمّل طبقةً ويقول أحُمِّلت فعلاً (أبعادٌ مطابقة ووزنٌ سليم) — `Dense.load` يتجاهل بصمتٍ ما لا يصلح."""
    if not isinstance(saved, dict):
        return False
    if pick(saved, "in_dim") != layer.in_dim or pick(saved, "out_dim") != layer.out_dim:
        return False
    if checked_vec(saved.get("w"), layer.w.size) is None or checked_vec(saved.get("b"), layer.b.size) is None:
        return False
    layer.load(saved)
    return True


# ————— جدول التمثيلات: مفردات تنمو —————
#
# هذا هو الفرق بين دماغ زبير وشبكة عادية: الشبكة العادية تُبنى بمفردات ثابتة
# محدّدة سلفاً، وزبير يسمع منك كلمة لم تُخلق في دماغه بعد، فيجب أن **ينمو** له
# صفٌّ جديد في اللحظة. لذلك الجدول قابل للتوسّع لا مصفوفة ثابتة.


class EmbeddingState(TypedDict):
    dim: int
    #: عدد الصفوف، وكلُّها في كتلةٍ واحدة مضغوطة
    count: NotRequired[int]
    packed: NotRequired[str]
    #: صورةُ الأدمغة المحفوظة قبل الضغط
    rows: NotRequired[list[list[float]]]


class Embedding:
    __slots__ = ("_rng", "_rows", "dim")

    def __init__(self, dim: int, rng: Rng | None = None) -> None:
        self.dim = dim
        self._rows: list[Vec] = []
        self._rng = rng if rng is not None else Rng(0x7A11)

    @property
    def size(self) -> int:
        return len(self._rows)

    def grow(self) -> int:
        """يُنشئ صفاً جديداً لكلمة جديدة ويُعيد رقمها."""
        row = vec(self.dim)
        # قيم ابتدائية صغيرة عشوائية: صفوف متطابقة تعني كلمات لا يميّزها الدماغ
        scale = 1 / math.sqrt(self.dim)
        for i in range(self.dim):
            row[i] = self._rng.gauss() * scale
        self._rows.append(row)
        return len(self._rows) - 1

    def get(self, id_: int) -> Vec:
        if id_ < 0 or id_ >= len(self._rows):
            raise IndexError(f"لا يوجد تمثيل للرقم {id_}")
        return self._rows[id_]

    def has(self, id_: int) -> bool:
        return 0 <= id_ < len(self._rows)

    def associate(self, id_a: int, id_b: int, rate: float = 0.02) -> None:
        """تقريب هيبي: كلمتان تتجاوران في كلامك تتقاربان في ذهنه.

        «الخلايا التي تُثار معاً تترابط» — قاعدة هيب، وهي أرخص من الانتشار
        الخلفي وتكفي لبناء أول بنية معنى من أمثلتك القليلة.
        """
        if id_a == id_b or not self.has(id_a) or not self.has(id_b):
            return
        a = self._rows[id_a]
        b = self._rows[id_b]
        a64 = a.astype(np.float64)
        b64 = b.astype(np.float64)
        mid = (a64 + b64) * 0.5
        a[:] = a64 + rate * (mid - a64)
        b[:] = b64 + rate * (mid - b64)

    def save(self) -> EmbeddingState:
        """المعجم أثقلُ ما في الملف، وينمو **بكل كلمةٍ جديدة**.

        فيُكتب صفوفه كتلةً واحدة مضغوطة لا صفّاً صفّاً: ألفُ كلمةٍ كانت ألفَ
        مصفوفةٍ من ثمانيةٍ وأربعين عدداً عشرياً كامل الدقّة.
        """
        flat = vec(len(self._rows) * self.dim)
        for i, row in enumerate(self._rows):
            flat[i * self.dim : (i + 1) * self.dim] = row
        return {"dim": self.dim, "count": len(self._rows), "packed": pack_vec(flat)}

    def load(self, state: EmbeddingState | Any) -> None:
        if not isinstance(state, dict) or state.get("dim") != self.dim:
            return
        packed = state.get("packed")
        rows = state.get("rows")
        if isinstance(packed, str):
            raw_count = state.get("count") or 0
            count = max(0, int(raw_count)) if isinstance(raw_count, (int, float)) else 0
            flat = unpack_vec(packed, count * self.dim)
            self._rows = [
                np.array(flat[i * self.dim : (i + 1) * self.dim], dtype=np.float32) for i in range(count)
            ]
        elif isinstance(rows, list):
            # صورةُ الأدمغة المحفوظة قبل الضغط: تُقرأ فلا يُفقَد دماغٌ قديم
            self._rows = [read_vec(r, self.dim) for r in rows]


# ————— الخسائر —————


def softmax_cross_entropy_grad(probs: Vec, target_index: int, out: Vec) -> float:
    """خسارة الانتروبيا المتقاطعة مع softmax.

    مشتقها هو (الاحتمال − الهدف) مباشرة، وهذا التبسيط هو سبب استخدامها في كل
    مصنّف — لا حاجة لسلسلة مشتقّات.

    ————— والفهرسُ يُحرَس كلَّه لا نصفَه —————

    كانت الحراسة على قراءة `probs[target_index]` وحدها، وسطرُ الطرح بعدها
    عارياً. فـ`target_index = -1` كان يقرأ `1e-9` حارساً ثم **يطرح واحداً من
    الصنف الأخير** — تدرّجٌ خاطئ صامت يعلّم الشبكة عكسَ ما يُراد، وخسارةٌ
    مُعادة ٢٠٫٧٢ تبدو كأنها تعلّم. أي أن الحراسة حَرَست ما لا يضرّ وتركت ما
    يضرّ.
    """
    if not 0 <= target_index < probs.size:
        raise ValueError(f"هدفٌ خارج المدى: {target_index} وعدد الأصناف {probs.size}")
    out[: probs.size] = probs
    p = float(probs[target_index])
    out[target_index] -= 1
    return -math.log(max(p, 1e-9))


def squared_loss_grad(prediction: Vec, target: Vec, out: Vec) -> float:
    """خسارة تربيعية: للتنبؤ بقيم مستمرة كتمثيل معنى."""
    n = prediction.size
    d = prediction.astype(np.float64) - target[:n].astype(np.float64)
    out[:n] = d
    return float((d * d).sum()) / max(1, n)
