"""تقدّمُ التعلّم: هبوطُ خطأ التوقّع بين نافذتين متتاليتين من ٥٠ دورةً في السياق الحسّي نفسِه — ما تُشبَع به الحاجةُ للجديد في المرحلة ٢.

لكلّ سياقٍ حسّيّ (`senses.context_of`) نافذةٌ جارية تجمع أخطاءَ الدورات التي قضاها فيه؛ فإذا امتلأت (`window` دورة) قورنت بالنافذة التي قبلها:
`تقدّم = (متوسّط_قبل − متوسّط_بعد − z·الخطأ_المعياري للفرق) ÷ max(متوسّط_قبل، أرضية)` مقصوصاً إلى [٠، ١]. فالهبوطُ الذي لا يتجاوز ضجيجَ
التقدير لا يُعدّ تقدّماً — وبلا هذا الهامش كان الضجيجُ الخالص يعطي تقدّماً موجباً في نصف النوافذ (الجزءُ الموجب من فرقٍ عشوائيّ). وقيمةُ التقدّم
تبقى للسياق حتى تكتمل نافذتُه التالية.

والنسخةُ المحذوفة «المفاجأة الخام»: بدل الهبوط، متوسّطُ خطأ آخر نافذةٍ مكتملة نسبةً إلى `raw_ref` (مقصوصاً إلى ١) — فما لا يُتعلَّم أبداً (الشاشة)
يُشبِع الحاجةَ دائماً.
"""

from __future__ import annotations

import math

import numpy as np

from .spec import ProgressSpec


class ProgressTracker:
    __slots__ = (
        "_cur_n", "_cur_sq", "_cur_sum", "_level", "_prev_mean", "_prev_n", "_prev_var", "_progress", "_windows", "completed", "spec",
    )

    def __init__(self, spec: ProgressSpec, contexts: int) -> None:
        self.spec = spec
        self._cur_n = np.zeros(contexts, dtype=np.int64)
        self._cur_sum = np.zeros(contexts, dtype=np.float64)
        self._cur_sq = np.zeros(contexts, dtype=np.float64)
        self._prev_mean = np.full(contexts, math.nan)
        self._prev_var = np.zeros(contexts, dtype=np.float64)
        self._prev_n = np.zeros(contexts, dtype=np.int64)
        self._progress = np.zeros(contexts, dtype=np.float64)
        self._level = np.zeros(contexts, dtype=np.float64)
        #: كم نافذةً اكتملت في كلّ سياق (لتفاؤل المخطِّط بما قلّ اختبارُه)
        self._windows = np.zeros(contexts, dtype=np.int64)
        #: كم نافذةً اكتملت (للتقارير)
        self.completed = 0

    def update(self, ctx: int, error: float) -> None:
        self._cur_n[ctx] += 1
        self._cur_sum[ctx] += error
        self._cur_sq[ctx] += error * error
        if self._cur_n[ctx] < self.spec.window:
            return
        n = float(self._cur_n[ctx])
        mean = self._cur_sum[ctx] / n
        var = max(0.0, self._cur_sq[ctx] / n - mean * mean) * n / (n - 1.0)
        prev = self._prev_mean[ctx]
        if math.isfinite(prev):
            se = math.sqrt(var / n + self._prev_var[ctx] / self._prev_n[ctx])
            gain = prev - mean - self.spec.z * se
            self._progress[ctx] = min(1.0, max(0.0, gain / max(prev, self.spec.floor)))
        self._level[ctx] = mean
        self._prev_mean[ctx], self._prev_var[ctx], self._prev_n[ctx] = mean, var, self._cur_n[ctx]
        self._cur_n[ctx] = 0
        self._cur_sum[ctx] = 0.0
        self._cur_sq[ctx] = 0.0
        self._windows[ctx] += 1
        self.completed += 1

    def progress(self, ctx: int) -> float:
        """تقدّمُ التعلّم الحاليّ في السياق، في [٠، ١]."""
        return float(self._progress[ctx])

    def raw(self, ctx: int) -> float:
        """المفاجأةُ الخام لآخر نافذةٍ مكتملة نسبةً إلى `raw_ref`، في [٠، ١]."""
        return min(1.0, float(self._level[ctx]) / self.spec.raw_ref)

    def signal(self, ctx: int) -> float:
        """ما يُشبِع الحاجةَ للجديد في هذا السياق: التقدّمُ (نسختُنا) أو المفاجأةُ الخام (المحذوف)."""
        return self.raw(ctx) if self.spec.mode == "raw" else self.progress(ctx)

    def table(self) -> np.ndarray:
        """`signal` لكلّ السياقات (ص): ما يُشبَع به الجديدُ الآن في كلٍّ منها — لمن يسأل عن سياقاتٍ متخيَّلة."""
        if self.spec.mode == "raw":
            return np.minimum(1.0, self._level / self.spec.raw_ref)
        return self._progress.copy()

    def bonus_table(self) -> np.ndarray:
        """تفاؤلُ المخطِّط بما قلّ اختبارُه: `optimism / √(١ + نوافذ السياق)` لكلّ سياق (أصفارٌ بلا تفاؤل). للتخيّل وحده (انظر `ProgressSpec.optimism`)."""
        if self.spec.optimism <= 0:
            return np.zeros_like(self._progress)
        return self.spec.optimism / np.sqrt(1.0 + self._windows)

    def optimistic_table(self) -> np.ndarray:
        """`table` وفوقه التفاؤلُ كاملاً مقصوصاً إلى ١ (بلا تلاشيه بحاجات الجسد، فذاك في `Agent._relief_of`)."""
        return np.minimum(1.0, self.table() + self.bonus_table())
