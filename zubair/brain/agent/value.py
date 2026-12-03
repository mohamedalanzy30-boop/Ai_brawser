"""دالّةُ القيمة: شبكةٌ تتعلّم بـTD(0) المكافأةَ المحسوبة (انخفاضَ الدافع) مخصومةً بـγ.

V(الآن) ← r + γ·V(التالي)، والهدفُ ثابتٌ في الخطوة (شبه تدرّج، وبنسخةٍ هدفٍ تُحدَّث كلَّ `target_sync` تحديث). وتُحدَّث على دفعةٍ من الذاكرة المعادة (الأخيرُ مع
عيّناتٍ قديمة). والتحسينُ بالانحدار البسيط أو Adam بمعدّلٍ صغير (`Dense.step_plain`: التعلّمُ المعزَّز يعبر فيه Adam هدفَه إن كبر معدّلُه).

**وتحديثٌ متخيَّل** (`imagine_update`، يُفعَّل بـ`ValueSpec.imagine > 0`): مكافآتُ الجسد نادرةٌ (وجبةٌ كلَّ بضع مئات الدورات) وفروقُ القيمة بين خانةٍ وجارتها
صغيرةٌ (≈ (١ − γ) من القيمة)، فلا يكفي TD على التجربة الحقيقية وحدها لتعلّم تدرّجٍ نحو الطعام في عشرات الآلاف من الدورات (قِيس: ٣٢٢ وجبةً في ٤٠ ألف
دورة، ٢٠ ألف تحديث TD ← قيمةٌ مسطّحة ≈ ٠٫٠٤ حول وجبةٍ تساوي ≈ ٠٫٤). فيُطبَّق التحديثُ نفسُه — هدفٌ مخصوم ثم خطوةٌ على الشبكة — على انتقالاتٍ **يتخيّلها نموذجُ
العالم** من حالاتٍ حقيقيةٍ محفوظة، والفعلُ فيها الأفضلُ بنظرة خطوةٍ واحدة (أعلى r̂ + γ·V التالي) — أي أن القيمة تُقيَّم تحت سياسة المخطِّط لا تحت العشوائية.
**هذا امتدادٌ لنصّ الخطّة («TD(0) على المكافأة المحسوبة»)** يُسجَّل في وثيقة التصميم، ويُعطَّل بـ`imagine = 0` فيبقى TD الحقيقيُّ وحده.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from ..core.net import Mlp
from ..core.tensor import Rng
from .nets import copy_weights, forward_batch
from .spec import DriveSpec, ValueSpec

type StepFn = Callable[[np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]


class ValueNet:
    __slots__ = ("gamma", "net", "spec", "target", "updates")

    def __init__(self, spec: ValueSpec, in_dim: int, seed: int) -> None:
        self.spec = spec
        self.gamma = spec.gamma
        acts = ["tanh"] * len(spec.hidden) + ["none"]
        self.net = Mlp([in_dim, *spec.hidden, 1], acts, Rng(seed))
        self.target: Mlp | None = Mlp([in_dim, *spec.hidden, 1], acts, Rng(seed)) if spec.target_sync > 0 else None
        if self.target is not None:
            copy_weights(self.net, self.target)
        self.updates = 0

    def value(self, x: np.ndarray) -> float:
        return float(self.net.forward(x)[0])

    def value_batch(self, x: np.ndarray) -> np.ndarray:
        return forward_batch(self.net, x)[:, 0]

    def _bootstrap(self, x: np.ndarray) -> np.ndarray:
        return forward_batch(self.target if self.target is not None else self.net, x)[:, 0]

    def _fit(self, s: np.ndarray, y: np.ndarray) -> float:
        """خطوةٌ واحدة نحو الأهداف `y` على الحالات `s`. يعيد متوسّطَ |الخطأ| قبلها."""
        k = len(s)
        total = 0.0
        for i in range(k):
            delta = float(self.net.forward(s[i])[0]) - float(y[i])
            total += abs(delta)
            self.net.backward(np.array([delta / k], dtype=np.float32))
        if self.spec.optimizer == "adam":
            self.net.step(self.spec.lr)
        else:
            self.net.step_plain(self.spec.lr)
        self.updates += 1
        if self.target is not None and self.updates % self.spec.target_sync == 0:
            copy_weights(self.net, self.target)
        return total / k

    def td_update(self, s: np.ndarray, r: np.ndarray, s2: np.ndarray) -> float:
        """تحديثُ TD(0) على دفعةٍ حقيقية. يعيد متوسّطَ |خطأ TD| قبل التحديث."""
        return self._fit(s, r + self.gamma * self._bootstrap(s2))

    def td_update_n(self, s: np.ndarray, returns: np.ndarray, s_boot: np.ndarray, discount: np.ndarray) -> float:
        """تحديثُ TD(n): الهدفُ `returns + discount·V_هدف(s_boot)` حيث returns مجموعُ n مكافأةً مخصومة وdiscount = γⁿ (أقصرُ قرب رأس الذاكرة)."""
        return self._fit(s, returns + discount * self._bootstrap(s_boot))

    def imagine_update(self, states: np.ndarray, sense_dim: int, step: StepFn, drive: DriveSpec, actions: int) -> float:
        """تحديثٌ على انتقالاتٍ متخيَّلة من `states` (حسّ + انحرافات): الهدفُ r̂ + γ·V(التالي) لأفضل الأفعال بنظرة خطوة."""
        count = len(states)
        sense, dev = states[:, :sense_dim], states[:, sense_dim:]
        rep_sense, rep_dev = np.repeat(sense, actions, axis=0), np.repeat(dev, actions, axis=0)
        next_sense, next_dev = step(rep_sense, rep_dev, np.tile(np.arange(actions), count))
        np.clip(next_dev, drive.dev_low, drive.dev_high, out=next_dev)
        reward = drive.drive(rep_dev) - drive.drive(next_dev)
        q = reward + self.gamma * self._bootstrap(np.concatenate((next_sense, next_dev), axis=1))
        return self._fit(states, q.reshape(count, actions).max(axis=1))
