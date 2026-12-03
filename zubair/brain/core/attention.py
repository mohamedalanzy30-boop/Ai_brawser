"""————— الانتباه الذاتي: أن تنظر كل كلمة إلى كل كلمة —————

كان انتباه زبير **إفرادياً**: المهاد يزن كل كلمة وحدها من متجهها وحالته
الداخلية، ولا تنظر كلمة إلى كلمة. وعطلُ ذلك ظاهر: في «شو القطة؟» لا تستطيع «شو»
أن ترفع وزن «القطة»، مع أن كل معنى السؤال في هذه العلاقة بالذات. وكذلك «ليست»
لا تقلب ما بعدها، و«كم» لا تُوجّه الانتباه إلى المعدود.

والانتباه الذاتي هو الجواب: لكل كلمة **استفهامٌ** (Q) تسأل به عمّا تحتاجه، ولكل
كلمة **مفتاحٌ** (K) تُعرّف به بنفسها، و**قيمةٌ** (V) هي ما تُعطيه. فتُضرب
استفهاماتُ كلٍّ بمفاتيح الكل، ويُسوّى الناتج بـ softmax، فتُجمَع القيم موزونةً
بذلك. والحاصل تمثيلٌ للكلمة **في سياقها** لا وحدها.

  scoreᵢⱼ = (qᵢ · kⱼ) / √d        ثم   αᵢ = softmax(scoreᵢ)
  ctxᵢ    = Σⱼ αᵢⱼ · vⱼ           ثم   outᵢ = xᵢ + ctxᵢ

والجمع الأخير (البواقي) مقصود: بلاه يُستبدل تمثيل الكلمة بسياقها فتضيع الكلمة
نفسها. والمطلوب أن تُضاف إليها لا أن تُمحى بها.

———— ولماذا رأسٌ واحد وبُعدٌ صغير ————

لأن هذا دماغ طفلٍ يعمل على جوال، وجملُ أبيه ثلاث كلمات لا ألف رمز. رؤوسٌ متعدّدة
على جملة من ثلاث كلمات لا تتعلّم أنماطاً مختلفة بل تحفظ الجملة نفسها أربع مرات.
والكِبَر هنا ليس فضيلة.

———— وكيف يتعلّم ————

بحكم الأب، عبر بوابة المهاد نفسها: يُصحَّح وزنُ الكلمة، فيسري تدرّجه إلى تمثيلها
المُسيَّق، فإلى القيم والمفاتيح والاستفهامات. فما يتعلّمه هذا الفص هو: **أي
كلمةٍ ينبغي أن تنظر إلى أيّ كلمة** كي يُرضي جوابُه أباه.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, TypedDict

import numpy as np

from .net import Dense, DenseState
from .tensor import Rng, Vec, vec

#: بُعد الاستفهام والمفتاح. أصغر من بُعد الكلمة بقصد: ضغطٌ يُجبر الشبكة على
#: التقاط ما يُميّز الكلمة في العلاقة لا كل تفاصيلها.
HEAD_DIM = 16

#: أطول جملة يُحسب لها انتباه. ما زاد يُقصّ: جملةٌ من أربعين كلمة ليست كلام أبٍ
#: لطفله، وحسابها تربيعيٌّ فيُثقل جوالاً بلا فائدة.
MAX_TOKENS = 24


class AttentionState(TypedDict):
    dim: int
    head: int
    q: DenseState
    k: DenseState
    v: DenseState


def _fit(source: Vec, dim: int) -> Vec:
    """نسخة بطول ثابت من متجه قد يكون أقصر أو أطول — وقيمة شاذّة تُصفَّر."""
    out = vec(dim)
    n = min(source.size, dim)
    if n > 0:
        window = np.asarray(source[:n], dtype=np.float32)
        out[:n] = np.where(np.isfinite(window), window, 0)
    return out


class SelfAttention:
    __slots__ = ("_alpha", "_dim", "_k", "_ks", "_q", "_qs", "_v", "_vs", "_xs")

    def __init__(self, dim: int, rng: Rng | None = None) -> None:
        self._dim = dim
        seed = rng if rng is not None else Rng(0x3F19)
        # بلا تنشيط: الإسقاط خطّيّ كما في كل انتباه، والتنشيط هنا يكسر حاصل الضرب
        self._q = Dense(dim, HEAD_DIM, "none", seed)
        self._k = Dense(dim, HEAD_DIM, "none", seed)
        self._v = Dense(dim, dim, "none", seed)
        # القيم تبدأ أصفاراً، فيبدأ الانتباه **بلا أثر**: outᵢ = xᵢ تماماً.
        #
        # وهذا احتراسٌ من عطلٍ حقيقي لا تجميل: إسقاطٌ عشوائي للقيم يُضيف إلى كل
        # كلمة سياقاً عشوائياً قبل أن يتعلّم شيئاً، فيُفسد ما بناه المهاد
        # والصدغي من قبل. والصواب أن يبدأ الفص محايداً ثم يتعلّم متى ينظر ومن
        # ينظر — كما صُفِّرت اللوزة لأن مَن لا تجربة له لا وسم عنده.
        self._v.w.fill(0)

        # ما حُفظ من آخر تمرير أمامي — يلزم كلُّه في الانتشار الخلفي، ولا يُستعاد
        # بإعادة الحساب لأن الحساب نفسه هو ما نريد اشتقاقه.
        self._xs: list[Vec] = []
        self._qs: list[Vec] = []
        self._ks: list[Vec] = []
        self._vs: list[Vec] = []
        self._alpha: list[np.ndarray] = []

    def forward(self, tokens: Sequence[Vec]) -> list[Vec]:
        """تمثيل كل كلمة في سياق جملتها.

        تُعاد متجهات جديدة لا مُعدَّلة في مكانها: مدخلاتها متجهات المعجم نفسها،
        والكتابة فيها تُفسد تمثيل الكلمة في كل جملة بعدها.
        """
        n = min(len(tokens), MAX_TOKENS)
        self._xs, self._qs, self._ks, self._vs, self._alpha = [], [], [], [], []
        if n == 0:
            return []

        for i in range(n):
            x = _fit(tokens[i], self._dim)
            self._xs.append(x)
            self._qs.append(self._q.forward(x).copy())
            self._ks.append(self._k.forward(x).copy())
            self._vs.append(self._v.forward(x).copy())

        keys = np.stack(self._ks)  # (n, HEAD_DIM)
        values = np.stack(self._vs)  # (n, dim)
        scale = 1 / math.sqrt(HEAD_DIM)

        out: list[Vec] = []
        for i in range(n):
            scores = (keys @ self._qs[i]).astype(np.float64) * scale
            # الطرح من الأقصى قبل الأُسّ: بلاه يفيض الأُسّ على قيم كبيرة فيصير
            # الوزن NaN
            e = np.exp(scores - scores.max())
            total = float(e.sum())
            row = e / total if total > 0 else np.full(n, 1 / n, dtype=np.float64)
            self._alpha.append(row)

            context = (values.astype(np.float64) * row[:, None]).sum(axis=0)
            # البواقي: الكلمة نفسها تبقى، والسياق يُضاف إليها
            out.append((context + self._xs[i].astype(np.float64)).astype(np.float32))
        return out

    def peek(self, tokens: Sequence[Vec]) -> list[Vec]:
        """كـ`forward` لكن بلا أثر: ذاكرتها المؤقتة (`_xs/_qs/_ks/_vs/_alpha`)
        تعود كما كانت قبل النداء بعده مباشرة.

        يُستعمل حين يُراد تمثيل جملةٍ في سياقها دون أن يُنسب إليها حكمٌ لاحق —
        كجملةٍ اصطناعية يبنيها زبير من قراءته وحده، لا كلامَ أبٍ ينتظر جوابَه
        حكماً لم يصل بعد. فلا يجوز أن يُزيح تمريرُها ذاكرةَ جملةٍ حقيقيةٍ لم
        يُحكَم عليها بعد — و`backward` يقرأ هذه الذاكرة مباشرة (`self._xs[i]`)
        لا يشتقّها من جديد، فحفظُها واستعادتُها هو الضمان الوحيد هنا.
        """
        saved = (self._xs, self._qs, self._ks, self._vs, self._alpha)
        try:
            return self.forward(tokens)
        finally:
            self._xs, self._qs, self._ks, self._vs, self._alpha = saved

    def backward(self, d_out: Sequence[Vec]) -> None:
        """الانتشار الخلفي عبر الانتباه.

        مشتقّ softmax هو الموضع الوحيد الذي يستحقّ الشرح: الوزن الواحد يعتمد على
        كل الدرجات في صفّه، فمشتقّه ليس محلياً:

          ∂L/∂scoreᵢⱼ = αᵢⱼ · ( ∂L/∂αᵢⱼ − Σₖ αᵢₖ · ∂L/∂αᵢₖ )

        والطرح هو المنافسة نفسها: رفعُ انتباه كلمةٍ خفضٌ لانتباه أخواتها حتماً،
        لأن المجموع واحد. وهذا ما يجعل الانتباه **اختياراً** لا ترجيحاً مستقلاً.
        """
        n = len(self._xs)
        if n == 0 or len(d_out) == 0:
            return

        d_v = [vec(self._dim) for _ in range(n)]
        d_q = [vec(HEAD_DIM) for _ in range(n)]
        d_k = [vec(HEAD_DIM) for _ in range(n)]

        values = np.stack(self._vs).astype(np.float64)  # (n, dim)
        queries = np.stack(self._qs).astype(np.float64)  # (n, HEAD_DIM)
        keys = np.stack(self._ks).astype(np.float64)
        scale = 1 / math.sqrt(HEAD_DIM)

        for i in range(n):
            if i >= len(d_out) or d_out[i] is None:
                continue
            d_ctx = np.asarray(d_out[i], dtype=np.float64)[: self._dim]
            width = d_ctx.size
            row = self._alpha[i]

            # ١. تدرّج القيم، وتدرّج أوزان الانتباه
            for j in range(n):
                d_v[j][:width] += (row[j] * d_ctx).astype(np.float32)
            d_alpha = values[:, :width] @ d_ctx

            # ٢. عبور softmax
            weighted = float((row * d_alpha).sum())
            d_score = row * (d_alpha - weighted) * scale
            d_q[i][:] += (d_score @ keys).astype(np.float32)
            for j in range(n):
                if d_score[j] != 0:
                    d_k[j][:] += (d_score[j] * queries[i]).astype(np.float32)

        # إعادة التمرير قبل كل خطوة خلفية: `Dense` يحتفظ بآخر مدخل واحد، ونحن
        # نمرّ على كلماتٍ عدّة. والتدرّجات تتراكم فيه حتى تُطلب الخطوة، فيصحّ أن
        # نمرّ كلمةً كلمة.
        for i in range(n):
            x = self._xs[i]
            self._q.forward(x)
            self._q.backward(d_q[i])
            self._k.forward(x)
            self._k.backward(d_k[i])
            self._v.forward(x)
            self._v.backward(d_v[i])

    def step(self, lr: float = 0.01) -> None:
        self._q.step(lr)
        self._k.step(lr)
        self._v.step(lr)

    @property
    def map(self) -> list[list[float]]:
        """أوزان انتباه آخر جملة: صفٌّ لكل كلمة. تُعرَض للأب ويُختبر بها التعلّم."""
        return [[float(x) for x in row] for row in self._alpha]

    def save(self) -> AttentionState:
        return {
            "dim": self._dim,
            "head": HEAD_DIM,
            "q": self._q.save(),
            "k": self._k.save(),
            "v": self._v.save(),
        }

    def load(self, state: AttentionState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            if state.get("dim") != self._dim or state.get("head") != HEAD_DIM:
                return
            self._q.load(state.get("q"))
            self._k.load(state.get("k"))
            self._v.load(state.get("v"))
        except Exception:
            # انتباه عطب يُترك: يعود محايداً فيصير كل كلمة وحدها كما كان
            return
