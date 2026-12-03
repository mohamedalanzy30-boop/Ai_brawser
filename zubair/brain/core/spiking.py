"""————— جهد الفعل: خلية نبضية تتكامل وتتسرّب وتُطلق —————

كل ما في دماغ زبير قبل هذا الملف كان **معدّلاً**: العقدة تُخرج رقماً متّصلاً
يمثّل «كم تنشط»، وهو تجريدٌ لمتوسّط تردّد إطلاقها. والخلية الحقيقية لا تُخرج
رقماً: تُخرج نبضةً أو لا تُخرج شيئاً. تتراكم فيها الشحنة، وتتسرّب مع الزمن، فإذا
بلغ جهدها الحدّ انفجرت دفعةً واحدة ثم عادت إلى راحتها وامتنعت عن الإطلاق حيناً
مهما بلغ الدخل.

وهذا الفرق ليس تفصيلاً رياضياً: بالتجريد المعدّلي **يضيع الزمن**. المؤثّر الخافت
الذي يُلحّ والمؤثّر الخافت الذي يمرّ مرّة يُعطيان الرقم نفسه، وهما عند الخلية
النبضية ضدّان: الأول يتراكم حتى يعبر، والثاني يتسرّب فلا يعبر أبداً. ولذلك لا
يوقظك ضوءٌ خافت خاطف، ويوقظك ضوءٌ خافت يُلحّ.

———— النموذج ————

Leaky Integrate-and-Fire، مكتوب بحدثٍ لا بخطوة ثابتة:

  V ← V · exp(−Δt / τ)        تسريبٌ أُسّي بمقدار ما مرّ من زمن حقيقي
  V ← V + I                   شحنة الحدث الواصل
  إن V ≥ θ:  نبضة، ثم V ← 0، ثم جموحٌ لا يُطلق فيه

والحدثيّة مقصودة: حواسّ زبير لا تصل بمعدّل ثابت — العين ثلاثون إطاراً في
الثانية، وكلام أبيه مرّة في دقيقة. فلو خطونا بخطوة ثابتة لخطونا آلاف الخطوات
الفارغة بين كلمتين، ولو خطونا بخطوة الكلام لضاع الزمن الذي بُني هذا كلُّه لأجله.
والتسريب بالزمن الحقيقي يُعطي الأمرين معاً بحساب واحد.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, TypedDict


@dataclass(frozen=True, slots=True)
class LifParams:
    #: ثابت التسريب بالميلي ثانية: بعد τ يبقى نحو ٣٧٪ من الجهد
    tau_ms: float
    #: عتبة الإطلاق. رفعها إغلاقٌ للخلية، وخفضها فتحٌ لها
    threshold: float
    #: جهد الراحة بعد الإطلاق
    reset: float
    #: الجموح بالميلي ثانية: لا تُطلق فيه مهما بلغ الدخل — به يصير للتردّد سقف
    refractory_ms: float


LIF_DEFAULTS = LifParams(
    # ٩٠٠ مث: مؤثّرٌ يتكرّر مرّتين في الثانية يتراكم، ومؤثّرٌ يتكرّر مرّة في ثوانٍ
    # يتسرّب بينهما فلا يتراكم. وهذا هو المدى الذي يعمل عليه انتباه الإنسان.
    tau_ms=900,
    threshold=0.08,
    reset=0,
    # ١٢٠ مث: أطول من جموح الخلية الحقيقية بكثير (٢ مث)، لأن «النبضة» هنا ليست
    # جهد فعلٍ واحد بل عبور مجرى حاسّة إلى قشرتها، وهو حدثٌ أبطأ بمراتب.
    refractory_ms=120,
)

#: أطول سجلّ إطلاقات يُحفظ — منه يُحسب التردّد، وأكثر منه لا يُقرأ أبداً.
HISTORY = 16


class LifState(TypedDict):
    v: float
    threshold: float
    last_charge_at: float
    last_spike_at: float
    spikes: int
    recent: list[float]


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class LifNeuron:
    __slots__ = ("_last_charge_at", "_last_spike_at", "_params", "_recent", "_spikes", "_threshold", "_v")

    def __init__(self, params: LifParams = LIF_DEFAULTS) -> None:
        self._params = params
        self._v = float(params.reset)
        self._threshold = float(params.threshold)
        #: ‎−١ يعني «لم يصلها شيء بعد»: صفرٌ لحظةٌ صالحة في الاختبارات فلا يصلح علامة
        self._last_charge_at = -1.0
        self._last_spike_at = -1.0
        self._spikes = 0
        self._recent: list[float] = []

    def _forget_future(self, now: float) -> None:
        """الساعةُ رجعت إلى الوراء: ما خُتم بعد `now` لا يُعرَف متى وقع فعلاً.

        تُضبَط ساعةُ الجهاز للخلف (يدوياً أو بمزامنة الشبكة؛ والمنطقةُ الزمنية لا تمسّ `time.time`)،
        أو يُفتَح دماغٌ حُفظ على جهازٍ ساعتُه متقدّمة — فتصير طوابعُ الشحن والإطلاق في «المستقبل». وكان ذلك يُجمِّد
        الخلية طوال المدّة المستعادة: جموحٌ لا ينتهي (`now − last_spike` سالب)، و`fired_within`
        صادقٌ دائماً، و`rate_hz` يعدّ نبضاتٍ لم تقع بعد (أُعيد إنتاجُه بتدقيق 2026-09-23).

        فالشحنُ يُعاد تثبيتُه على `now` بلا تسريب (الزمنُ الحقيقيّ المنقضي مجهول)، والنبضاتُ
        المختومةُ بعده **تُنسى** لا تُثبَّت على `now`: تثبيتُها كان يُري القشرةَ «أطلق للتوّ»
        نافذةً كاملة (٥ ثوانٍ في المهاد) بلا مؤثّرٍ واحد. وثمنُ النسيان جموحٌ واحدٌ قد يُفوَّت
        عند رجوعٍ بأجزاء الثانية — أهونُ من إطلاقٍ مختلَق.
        """
        if self._last_charge_at > now:
            self._last_charge_at = now
        if self._last_spike_at > now:
            self._recent = [stamp for stamp in self._recent if stamp <= now]
            self._last_spike_at = self._recent[-1] if self._recent else -1.0

    def charge(self, current: float, at: float) -> bool:
        """تصل الخلية شحنةٌ في لحظة. تعيد: أأطلقت الآن؟

        والدخل السالب يُقصَر إلى الصفر: هذه خلية مثيرة لا كابحة، والكبح في دماغ
        زبير يقع برفع العتبة من فوق (انتباهه) لا بشحنةٍ سالبة من تحت.
        """
        if _finite(at):
            now = float(at)
            self._forget_future(now)
        else:
            now = 0.0 if self._last_charge_at < 0 else self._last_charge_at

        if self._last_charge_at >= 0:
            dt = max(0.0, now - self._last_charge_at)
            # تسريب أُسّي: أطول ما مضى أكثر ما تسرّب، وبعد عشرة أضعاف τ لا يبقى شيء
            if dt > 0:
                self._v *= math.exp(-dt / max(1.0, self._params.tau_ms))
        else:
            self._v = float(self._params.reset)
        self._last_charge_at = now

        current_in = max(0.0, float(current)) if _finite(current) else 0.0

        # الجموح: الشحنة تصل ولا تُخزَّن. هذا ما يمنع مؤثّراً ثابتاً من إغراق القشرة
        if self._last_spike_at >= 0 and now - self._last_spike_at < self._params.refractory_ms:
            self._v = float(self._params.reset)
            return False

        self._v += current_in
        if self._v < self._threshold:
            return False

        self._v = float(self._params.reset)
        self._last_spike_at = now
        self._spikes += 1
        self._recent.append(now)
        if len(self._recent) > HISTORY:
            self._recent = self._recent[-HISTORY:]
        return True

    def fired_within(self, at: float, window_ms: float) -> bool:
        """أأطلقت في النافذة الأخيرة؟ هذا ما تقرؤه القشرة، لا الجهد نفسه."""
        if self._last_spike_at < 0:
            return False
        if not _finite(at):
            return True
        # القراءةُ تنسى المستقبلَ أيضاً: المهادُ يسأل خليةَ العين دون أن يشحنها، فلو بقيت
        # نبضتُها المختومة بعد `at` لقال «مرّ المنظر» طوال المدّة المستعادة كلِّها
        self._forget_future(float(at))
        if self._last_spike_at < 0:
            return False
        return at - self._last_spike_at <= max(0.0, window_ms)

    def rate_hz(self, at: float, window_ms: float) -> float:
        """تردّد الإطلاق بالهرتز في نافذة — وهو **قوّة** الإشارة في ترميز التردّد."""
        window = max(1.0, window_ms)
        if not _finite(at):
            return 0.0
        self._forget_future(float(at))
        count = sum(1 for stamp in self._recent if at - stamp <= window)
        return count / (window / 1000)

    def set_threshold(self, value: float) -> None:
        """رفع العتبة إغلاقٌ من فوق: هكذا يُغلق المهاد حاسّةً في النوم."""
        if _finite(value):
            self._threshold = max(1e-4, float(value))

    @property
    def potential(self) -> float:
        return self._v

    @property
    def spike_count(self) -> int:
        return self._spikes

    def save(self) -> LifState:
        return {
            "v": self._v,
            "threshold": self._threshold,
            "last_charge_at": self._last_charge_at,
            "last_spike_at": self._last_spike_at,
            "spikes": self._spikes,
            "recent": list(self._recent),
        }

    def load(self, state: LifState | Any) -> None:
        from .compat import pick

        if not isinstance(state, dict):
            return
        if _finite(state.get("v")):
            self._v = max(0.0, float(state["v"]))
        if _finite(state.get("threshold")):
            self._threshold = max(1e-4, float(state["threshold"]))
        last_charge = pick(state, "last_charge_at")
        if _finite(last_charge):
            self._last_charge_at = float(last_charge)
        last_spike = pick(state, "last_spike_at")
        if _finite(last_spike):
            self._last_spike_at = float(last_spike)
        if _finite(state.get("spikes")):
            self._spikes = max(0, int(state["spikes"]))
        recent = state.get("recent")
        if isinstance(recent, list):
            self._recent = [float(x) for x in recent if _finite(x)][-HISTORY:]


class LifLayer:
    """طبقة نبضية: خلايا مستقلّة تُشحن كلٌّ بمجراها وتُقرأ معاً.

    وخرجها متجهٌ من صفر وواحد لا من كسور — وهذا هو الفرق كلُّه. القشرة التي
    تستقبله لا تسأل «كم قوّة هذا المجرى» بل «أوصل أم لم يصل».
    """

    __slots__ = ("_cells",)

    def __init__(self, size: int, params: LifParams = LIF_DEFAULTS) -> None:
        self._cells = [LifNeuron(params) for _ in range(max(0, size))]

    def cell(self, index: int) -> LifNeuron | None:
        if 0 <= index < len(self._cells):
            return self._cells[index]
        return None

    @property
    def size(self) -> int:
        return len(self._cells)

    def charge(self, index: int, current: float, at: float) -> bool:
        """يشحن خلية واحدة، ويعيد نبضتها."""
        cell = self.cell(index)
        return cell.charge(current, at) if cell else False

    def spikes(self, at: float, window_ms: float) -> list[int]:
        """خرج الطبقة الآن: صفرٌ أو واحد لكل خلية في النافذة المعطاة."""
        return [1 if cell.fired_within(at, window_ms) else 0 for cell in self._cells]

    def set_thresholds(self, values: Sequence[float]) -> None:
        for i, cell in enumerate(self._cells):
            if i < len(values):
                cell.set_threshold(values[i])

    def save(self) -> list[LifState]:
        return [cell.save() for cell in self._cells]

    def load(self, state: Sequence[LifState] | Any) -> None:
        if not isinstance(state, (list, tuple)):
            return
        for i, cell in enumerate(self._cells):
            if i < len(state) and state[i]:
                cell.load(state[i])
