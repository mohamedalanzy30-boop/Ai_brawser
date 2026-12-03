"""نموذجُ العالم: شبكةٌ تتنبّأ بما سيحسّه وبحاجاته بعد الفعل، ومفاجأتُه خطؤها.

`Mlp` المشروع (انتشارٌ خلفيٌّ يدويّ وAdam) مدخلُه حالةٌ كاملة (الحسّ كلُّه والانحرافات) + الفعل أحاديَّ الوضع + **حاصلُ ضربهما** (كلُّ رقمٍ في الحالة
مضروباً بكلّ فعل: ٧ × ٣٣) وخرجُه **تغيّرُ** الحسّ الأوّلي (٢٢) والحاجات (`next − now`): الشبكةُ تولد تتنبّأ بـ«لا شيءَ يتغيّر» فتتعلّم ما يُغيّره الفعل.

**ما قِيس فجاء بهذا الشكل** (٤٠ ألف انتقالٍ من العالم، مئة وستّون ألف خطوةٍ بدفعة ١٦ — `docs/world/phase2-design`): (١) *حاصلُ الضرب*: أثرُ الفعل على الحالة تفاعلٌ
بين الاثنين — الأكلُ يرفع الطاقة **إن كان واقفاً على طعام**، والراحةُ تزيد ضعفين **ليلاً** — وهذا ضربٌ لا جمع، فبحاصل الضرب في المدخل يصير الأثرُ خطّياً في مدخل.
(٢) *الإحداثيّاتُ بوحدة الخلية*: تغيّرُ الموضع ٠٫١٠٥ في الإحداثيّ المطبَّع و١ خلية، فبالمطبَّع يبقى خطؤه ٣٠٪ من التغيّر وبالخلية ٤٪ (٠٫٠٤ خلية).
(٣) *الإحداثيّاتُ المحجوبة*: إحداثيُّ أقرب طعامٍ لا يتغيّر ما دام يُرى، لكنّ «الأقرب» يقفز بين طعامين مرئيَّين (عُشر الانتقالات) وإحداثيُّ ما لم يُرَ صفر؛ فلا يُدرَّب
إحداثيُّ الشيء إلا حين يُرى قبل وبعد (قناع)، ويُقصّ تدرّجُ الخطأ عند الخلية الواحدة (Huber) فلا تُزيح قفزاتُ «الأقرب» المتوسّط. الخطأُ المتبقّي على أمثلة «الطعام
مستمرّ» كلُّه قفزاتٌ لا يُتنبَّأ بها (٩٪ من الانتقالات).

**المفاجأةُ = متوسّطُ مربّع الخطأ على كلّ مكوّنات الخرج** (بوحدات الخرج: خلايا وأعلامٌ وقيمٌ وحاجاتٌ مضروبة)، وعلى الإحداثيّات المقنَّعة (الشيءُ يُرى قبل وبعد) وحدها —
فظهورُ طعامٍ في المدى مفاجأةٌ في علم «يُرى» لا في مكانٍ لا يُعرَف قبل أن يظهر. تُقاس بأوزان ما قبل التحديث على الانتقال الجديد نفسِه، **بلا قصّ Huber** (القصُّ للتدرّج لا للقياس).
"""

from __future__ import annotations

import numpy as np

from ..core.net import Mlp
from ..core.tensor import Rng
from .needs_head import NeedsHead
from .nets import forward_batch
from .senses import (
    BASE_DIM,
    I_CREATURE,
    I_FOOD,
    I_NEW,
    I_POS,
    PRIMARY_DIM,
    Geometry,
    derive,
    with_memory_slots,
)
from .spec import ModelSpec

#: أعلامُ «يُرى» في الأوّلية — تُقرأ في التخيّل بعتبة ٠٫٥ (علمٌ لا احتمال)
SEEN_FLAGS = (I_FOOD, I_NEW, I_CREATURE)
#: وحدةُ إشباع الجديد في مدخل النموذج: `relief / RELIEF_UNIT` (الإشباعُ في الدورة ٠–٠٫٥ وأكثرُه ≈ ٠٫٠١–٠٫١)
RELIEF_UNIT = 0.1
#: أعمدةُ الإحداثيّات المطلقة (الموضع وإحداثيّات الأقرب الثلاثة): وحدةُ خرجها الخلية
COORDS = (I_POS, I_POS + 1, *(slot + k for slot in SEEN_FLAGS for k in (1, 2)))


class WorldModel:
    __slots__ = ("_eye", "actions", "geo", "head", "in_dim", "needs_dim", "net", "out_dim", "out_scale", "spec")

    def __init__(self, spec: ModelSpec, geo: Geometry, needs_dim: int, actions: int, seed: int) -> None:
        self.spec = spec
        self.geo = geo
        self.needs_dim, self.actions = needs_dim, actions
        # بلا ميزات الذاكرة: هي حالٌ مشتقّة من الخريطة لا ديناميكا العالم (قِيس: مدخلاً للنموذج تُضعف تنبّؤه). ومع `relief_input` يزيد عددٌ واحد: إشباعُ الجديد الجاري
        state = BASE_DIM + needs_dim + int(spec.relief_input)
        self.in_dim = state + actions + actions * state
        self.out_dim = PRIMARY_DIM + needs_dim
        scale = np.ones(self.out_dim, dtype=np.float32)
        scale[list(COORDS)] = geo.cells_per_unit
        scale[PRIMARY_DIM:] = spec.needs_scale
        self.out_scale = scale
        acts = ["tanh"] * len(spec.hidden) + ["none"]
        self.net = Mlp([self.in_dim, *spec.hidden, self.out_dim], acts, Rng(seed))
        self._eye = np.eye(actions, dtype=np.float32)
        #: النسخة ٤: تغيّرُ الحاجات من رأسٍ خطّيٍّ يتعلّم من كلّ انتقال؛ وخرجُ الشبكة لتلك الأعمدة يُهمَل ولا يُدرَّب (يبقى الشكلُ ٢٦ خرجاً كما كان)
        self.head: NeedsHead | None = (
            NeedsHead(
                self.in_dim, needs_dim, forget=spec.head_forget, alpha=spec.head_alpha, every=spec.head_every, fast=spec.head_fast, detect=spec.head_detect,
            ) if spec.needs_head == "ridge" else None
        )

    # ————— الترميز —————

    def inputs_batch(
        self, sense: np.ndarray, dev: np.ndarray, actions: np.ndarray, relief: np.ndarray | None = None, base: np.ndarray | None = None,
    ) -> np.ndarray:
        # المشتقّةُ تُعاد من الأوّلية: فخاناتُ الإزاحة التي ملأتها الذاكرةُ (إن كانت) لا تدخل النموذجَ — هو يتنبّأ بالعالم لا بالخريطة.
        # و`base` (اختياري) هي هذه المشتقّةُ نفسُها محسوبةً سلفاً (قبل الملء) — يمرّرها المخطِّطُ من الخطوة السابقة ليوفّر اشتقاقها ثانيةً بالقيم نفسِها حرفاً
        parts = [derive(sense[:, :PRIMARY_DIM], self.geo) if base is None else base, dev]
        if self.spec.relief_input:
            # إشباعُ الجديد الجاري بوحدة `RELIEF_UNIT` (≈ ١ لتقدّمٍ متوسّط): داخليٌّ يعرفه العاملُ قبل الفعل، فيُتنبَّأ به تغيّرُ الحاجة للجديد تماماً
            parts.append(np.zeros((len(sense), 1)) if relief is None else (np.asarray(relief, dtype=np.float64) / RELIEF_UNIT)[:, None])
        state = np.concatenate(parts, axis=1).astype(np.float32)
        onehot = self._eye[actions]
        outer = (onehot[:, :, None] * state[:, None, :]).reshape(len(state), -1)
        return np.concatenate((state, onehot, outer), axis=1)

    def inputs(self, sense: np.ndarray, dev: np.ndarray, action: int, relief: float = 0.0) -> np.ndarray:
        return self.inputs_batch(sense[None, :], dev[None, :], np.array([action]), np.array([relief]))[0]

    def target(self, sense: np.ndarray, dev: np.ndarray, sense2: np.ndarray, dev2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(الهدف في وحدات الخرج، القناع): القناعُ صفرٌ لإحداثيّ شيءٍ لم يُرَ قبل الانتقال أو بعده."""
        y = np.concatenate((sense2[:PRIMARY_DIM] - sense[:PRIMARY_DIM], dev2 - dev)).astype(np.float32) * self.out_scale
        mask = np.ones(self.out_dim, dtype=np.float32)
        for slot in SEEN_FLAGS:
            if not (sense[slot] > 0.5 and sense2[slot] > 0.5):
                mask[slot + 1 : slot + 3] = 0.0
        return y, mask

    # ————— التنبّؤ —————

    def predict(self, x: np.ndarray) -> np.ndarray:
        """تغيّرُ الحسّ الأوّلي والحاجات المتوقَّع لمدخلٍ واحد، في وحدات الخرج."""
        out = self.net.forward(x).copy()
        if self.head is not None:
            out[PRIMARY_DIM:] = self.head.predict(x)
        return out

    def _forward_batch(self, x: np.ndarray) -> np.ndarray:
        """خرجُ النموذج لدفعة: الشبكةُ كلُّها، وأعمدةُ الحاجات من الرأس الخطّيّ إن وُجد."""
        out = forward_batch(self.net, x)
        if self.head is not None:
            out[:, PRIMARY_DIM:] = self.head.predict(x)
        return out

    def step_batch(
        self, sense: np.ndarray, dev: np.ndarray, actions: np.ndarray, relief: np.ndarray | None = None, base: np.ndarray | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """الحالةُ التالية المتخيَّلة لدفعةٍ: (الأوّلي + Δ، وأعلامُ «يُرى» بعتبة، ثم تُشتقّ المشتقّة؛ الانحرافات + Δ)."""
        out = self._forward_batch(self.inputs_batch(sense, dev, actions, relief, base)) / self.out_scale
        prim = sense[:, :PRIMARY_DIM] + out[:, :PRIMARY_DIM]
        for slot in SEEN_FLAGS:
            prim[:, slot] = prim[:, slot] > 0.5
        np.clip(prim, -1.0, 1.0, out=prim)
        return with_memory_slots(derive(prim, self.geo)), dev + out[:, PRIMARY_DIM:]

    def need_change(self, sense: np.ndarray, dev: np.ndarray, actions: np.ndarray, relief: np.ndarray | None = None) -> np.ndarray:
        """التغيّرُ المتنبَّأ به في انحرافات الحاجات (ن × الحاجات، بوحدة الانحراف المطبَّع) لدفعةٍ من (حالة، فعل) — ما يتوقّعه النموذجُ من فعلٍ في حالةٍ قبل أن يقع.

        يُقرأ منه ما تعلّمه النموذجُ عن أثر فعلٍ بعينه: الفرقُ بين أثر «يأكل» وأثر «يرتاح» في الحالة نفسها هو ما يتوقّعه من الأكل (٢–٢، التعريف الثاني). لا يتعلّم ولا يمسّ شيئاً.
        """
        out = self._forward_batch(self.inputs_batch(sense, dev, np.asarray(actions), relief)) / self.out_scale
        return out[:, PRIMARY_DIM:]

    def decode_needs(self, dev: np.ndarray, out: np.ndarray) -> np.ndarray:
        """الانحرافاتُ التالية المتوقَّعة من خرج الشبكة (في وحدات الخرج)."""
        return dev + out[PRIMARY_DIM:] / self.out_scale[PRIMARY_DIM:]

    # ————— التعلّم —————

    def error(self, out: np.ndarray, y: np.ndarray, mask: np.ndarray) -> float:
        """المفاجأةُ: متوسّطُ مربّع الخطأ على المكوّنات غير المقنَّعة (مقسوماً على كلّ المكوّنات)."""
        diff = (out - y) * mask
        return float(np.mean(diff * diff))

    def train(
        self, xs: np.ndarray, ys: np.ndarray, masks: np.ndarray, *, fresh: bool = True, censored: np.ndarray | None = None,
    ) -> np.ndarray:
        """خطوةُ Adam واحدةٌ على دفعة (تدرّجاتُ الصفوف تتراكم ثم تُطبَّق معاً)، بتدرّجٍ مقنَّعٍ ومقصوصٍ للإحداثيّات. يعيد مفاجأةَ كلّ صفّ قبل الخطوة.

        مع الرأس الخطّيّ: أعمدةُ الحاجات لا تُدرَّب في الشبكة، والرأسُ يتعلّم من **الصفّ الأول** (الانتقالُ الأحدث، مرّةً واحدة) حين `fresh`.
        و`censored` (لكلّ حاجة): حاجةٌ بلغت في هذه الدورة أرضيتَها أو سقفَها فقُصَّ تغيّرُها — ملاحظةٌ مبتورة لا تدلّ على الأثر الحقيقيّ، فتُهمَل في خرج تلك الحاجة وحده
        بدل أن تُعلّم الرأسَ أن الإشباعَ لا يُنقِص حاجةً هي في أرضيتها.
        """
        coords = list(COORDS)
        head = self.head
        losses = np.empty(len(xs), dtype=np.float64)
        for i in range(len(xs)):
            out = self.net.forward(xs[i]).copy()
            if head is not None:
                out[PRIMARY_DIM:] = head.predict(xs[i])
            diff = (out - ys[i]) * masks[i]
            losses[i] = float(np.mean(diff * diff))
            if head is not None:
                diff[PRIMARY_DIM:] = 0.0
            diff[coords] = np.clip(diff[coords], -self.spec.huber, self.spec.huber)
            self.net.backward(diff.astype(np.float32, copy=False))
        self.net.step(self.spec.lr)
        if head is not None and fresh and len(xs):
            head.update(xs[0], ys[0][PRIMARY_DIM:], censored)
        return losses
