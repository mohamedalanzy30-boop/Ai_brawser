"""المخطِّط: يبحث في تسلسلاتٍ متخيَّلة بطول ٨ ويُنفِّذ أوّلَ فعلٍ من أحسنها.

كلُّ تسلسلٍ يُقيَّم بمجموع مكافآته المتخيَّلة مخصومةً + γ^H × قيمة الحالة الأخيرة المتخيَّلة:
`Σₖ γᵏ (D(حاجات_k) − D(حاجات_k+1)) + γᴴ·V(حسّ_H، حاجات_H)`. والمكافأةُ المتخيَّلة هي الدالّةُ نفسُها التي يحسب بها الجسدُ مكافأتَه الحقيقية
(انخفاضُ الدافع) على حاجاتٍ **يتنبّأ بها نموذجُ العالم**. وكلُّ دفعةٍ من التسلسلات تُنشَر معاً بالنموذج والقيمة في كلّ خطوة.

**طريقتان للبحث** (`PlannerSpec.method`):
- **`shoot`** (الخطّةُ والنسخةُ ٢): ٣٢ تسلسلاً عشوائياً في دفعةٍ واحدة.
- **`cem`** (النسخة ٣، بقرار صاحب المشروع 2026-10-29): طريقةُ الإنتروبيا المتقاطعة على الأفق نفسِه. لكلّ خطوةٍ توزيعٌ فئويٌّ على الأفعال السبعة؛ في كلّ جولةٍ يُرمى `sequences` تسلسلاً منه،
  وتُختار النخبةُ (أعلى `elite` درجةً) ويُعاد تقديرُ التوزيع من تكرارها (`p ← smooth·p + (1 − smooth)·freq`، وحدٌّ أدنى `floor` لكلّ فعل)، ثم جولةٌ تالية — `rounds` جولاتٍ في الدورة.
  **ويُبذَر توزيعُ الدورة التالية من حلّ هذه** مزاحاً خطوةً (آخرُ صفٍّ منتظم) ومخلوطاً بالمنتظم بـ`floor`، ويدخل التسلسلُ الأفضلُ السابقُ مزاحاً في الجولة الأولى (فلا تضيع الخطّةُ القائمة).
  الفعلُ المنفَّذ أوّلُ فعلٍ من **أفضل تسلسلٍ قُيِّم في الجولات كلِّها**. ميزانيةُ الدورة `rounds × sequences` تسلسلاً متخيَّلاً (النسخة ٢: ٣٢).

**امتدادان اختياريان للرمي** (`warm`/`mix` في `PlannerSpec`؛ وكلٌّ منهما سببُه مقيسٌ في وثيقة التصميم): `warm` يبذر بعضَ التسلسلات من أفضل خطّةٍ سابقة،
و`mix` يخلط عوائدَ أقصر بعائد الأفق. وبصفرٍ فيهما (و`first = 0`) فالرميُ هو المكتوب حرفاً.

المخطِّطُ لا يعرف النموذجَ ولا القيمة إلا دالّتين (`step` و`leaf`)، فيُختبَر على عالمٍ لعبةٍ بنموذجٍ معروف.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .senses import I_PROSPECT
from .spec import DriveSpec, PlannerSpec

#: (حسّ، انحرافات، أفعال) ← (حسّ تالٍ، انحرافات تالية)
type StepFn = Callable[[np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]
#: (حسّ، انحرافات) ← قيمة
type LeafFn = Callable[[np.ndarray, np.ndarray], np.ndarray]

#: الحسُّ المتخيَّل يُقصّ إلى هذا المدى كي لا يتراكم خطأُ النموذج في ثمانِ خطوات. **لا يقلّ عن قصّ الملء** `MemorySpec.clip` (٢٫٥): كان ١٫٥ (للحسّ الحقيقيّ داخل [−١، ١] وإزاحاتِه المرئية ≤ ١) فقصّ إزاحةَ
#: طعامٍ متذكَّر أبعدَ من ٤٫٥ خلايا في التخيّل وحده فصارت مسطّحةً (قِيس: النقصُ الشديد ٠٫٣١٥ ← ٠٫٢٢٩ على ٨ بذور بعد الإصلاح؛ `tests/test_agent_memory.py`)
SENSE_CLIP = 2.5


class Planner:
    __slots__ = (
        "_hi", "_lo", "_probs", "drive", "evaluated", "gamma", "last_plan", "last_scores", "leaf", "meal", "n_actions", "reveal_factory", "rng", "spec", "step",
    )

    def __init__(
        self, spec: PlannerSpec, gamma: float, drive: DriveSpec, step: StepFn, leaf: LeafFn, n_actions: int, seed: int,
    ) -> None:
        self.spec, self.gamma, self.drive = spec, gamma, drive
        self.step, self.leaf, self.n_actions = step, leaf, n_actions
        self.rng = np.random.default_rng(seed)
        self._lo, self._hi = drive.dev_low, drive.dev_high
        self.last_scores: np.ndarray | None = None
        #: أفضلُ تسلسلٍ في الدورة السابقة — يُبذَر منه بعضُ تسلسلات هذه الدورة (`PlannerSpec.warm`)
        self.last_plan: np.ndarray | None = None
        #: CEM: توزيعُ الأفعال (الأفق × الأفعال) المقدَّر في الدورة السابقة — يُبذَر منه توزيعُ هذه الدورة (يُهمَل إن كان `last_plan` فارغاً)
        self._probs: np.ndarray | None = None
        #: عددُ التسلسلات المتخيَّلة التي قُيِّمت منذ البداية (لقياس الميزانية)
        self.evaluated = 0
        #: قيمةُ الكشف (النسخة ٤، `PlannerSpec.explore`): مصنعُ جلسة كشف (ن ← `memory.Reveal`) يضعه العاملُ قبل كلّ تخطيط، وما يرفعه الأكلُ من انحراف الطاقة (يتعلّمه النموذجُ)
        self.reveal_factory: Callable[[int], object] | None = None
        self.meal = 0.0

    def sample(self) -> np.ndarray:
        """ن تسلسلاً عشوائياً منتظماً؛ ومع `warm > 0` يُبذَر بعضُها من الخطّة السابقة مزاحةً خطوة (أوّلُها بلا تعديل والباقي يُعدَّل كلُّ فعلٍ باحتمال `mutate`)."""
        n, h = self.spec.sequences, self.spec.horizon
        seqs = self.rng.integers(0, self.n_actions, size=(n, h))
        if self.spec.warm > 0 and self.last_plan is not None and self.last_plan.size == h:
            seed = np.concatenate((self.last_plan[1:], self.rng.integers(0, self.n_actions, size=1)))
            warm = np.tile(seed, (min(self.spec.warm, n), 1))
            change = self.rng.random(warm.shape) < self.spec.mutate
            change[0] = False
            warm = np.where(change, self.rng.integers(0, self.n_actions, size=warm.shape), warm)
            seqs[: warm.shape[0]] = warm
        return seqs

    def _score(self, seqs: np.ndarray, sense: np.ndarray, dev: np.ndarray) -> np.ndarray:
        """درجةُ كلّ تسلسلٍ في `seqs` (ن × أفق): تُنشَر الدفعةُ كلُّها معاً بالنموذج والقيمة."""
        n, horizon = seqs.shape
        self.evaluated += n
        s = np.tile(sense, (n, 1)).astype(np.float32)
        d = np.tile(dev, (n, 1)).astype(np.float32)
        d_now = self.drive.drive(d)
        discounts = self.gamma ** np.arange(horizon + 1)
        mix = self.spec.mix
        # عائدُ n خطوة: Σ_{k<n} γᵏ r_k + γⁿ V(حالة n)؛ والخطّةُ كما كُتبت تأخذ n = الأفق وحده
        weights = np.array([mix ** (horizon - k - 1) if mix > 0 else float(k == horizon - 1) for k in range(horizon)])
        weights /= weights.sum()
        running = np.zeros(n, dtype=np.float64)
        total = np.zeros(n, dtype=np.float64)
        first_reward = np.zeros(n, dtype=np.float64)
        reveal = self.reveal_factory(n) if self.spec.explore > 0 and self.reveal_factory is not None and self.meal > 0 else None
        discovery = np.zeros(n, dtype=np.float64)
        meal_vec = np.zeros(d.shape[1], dtype=np.float32)
        meal_vec[0] = self.meal
        for k in range(horizon):
            s, d = self.step(s, d, seqs[:, k])
            np.clip(s, -SENSE_CLIP, SENSE_CLIP, out=s)
            np.clip(d, self._lo, self._hi, out=d)
            d_next = self.drive.drive(d)
            running += discounts[k] * (d_now - d_next)
            if k == 0:
                first_reward = d_now - d_next
            if reveal is not None:
                # الطعامُ المتوقَّع كشفُه عند هذا الموضع لأول مرّة × ما تساويه وجبةٌ بحاجات هذه الحالة، مخصوماً بالزمن
                value = np.maximum(0.0, d_next - self.drive.drive(np.minimum(d + meal_vec, self._hi)))
                discovery += discounts[k] * reveal.gain_norm(s[:, :2]) * value
            d_now = d_next
            if weights[k] > 0:
                total += weights[k] * (running + discounts[k + 1] * self.leaf(s, d))
        if self.spec.first:
            total += self.spec.first * np.maximum(first_reward, 0.0)
        if reveal is not None:
            # وجبةٌ معروفةٌ قريبة تُقلّل قيمةَ طعامٍ ثانٍ مجهول (الأولى تسدّ الجوعَ أولاً): الوزنُ 1 − (أفقُ الحالة الحاليّة)² = 1 − اعتقادٌ × γ^مسافة أحسنِ طعامٍ معروف
            known = float(sense[I_PROSPECT]) ** 2
            total += self.spec.explore * (1.0 - min(known, 1.0)) * self.gamma**reveal.radius * discovery
        return total

    def plan(self, sense: np.ndarray, dev: np.ndarray, sequences: np.ndarray | None = None) -> int:
        """أوّلُ فعلٍ من أحسن التسلسلات. `sequences` (ن × أفق) يُعطى في الاختبار؛ وإلا يُبحث عنها بـ`method` (رميٌ أو CEM)."""
        if sequences is None and self.spec.method == "cem":
            return self._cem(sense, dev)
        seqs = self.sample() if sequences is None else sequences
        total = self._score(seqs, sense, dev)
        self.last_scores = total
        best = np.flatnonzero(total >= total.max() - 1e-12)
        chosen = seqs[int(self.rng.choice(best))]
        self.last_plan = chosen.copy()
        return int(chosen[0])

    # ————— CEM —————

    def _initial_probs(self) -> np.ndarray:
        """توزيعُ بدء الدورة: منتظمٌ في أوّل دورةٍ أو بعد نسيان الخطّة؛ وإلا حلُّ الدورة السابقة مزاحاً خطوةً ومخلوطاً بالمنتظم."""
        h, a = self.spec.horizon, self.n_actions
        if self._probs is None or self.last_plan is None or self._probs.shape != (h, a):
            return np.full((h, a), 1.0 / a)
        shifted = np.concatenate((self._probs[1:], np.full((1, a), 1.0 / a)), axis=0)
        return (1.0 - self.spec.floor) * shifted + self.spec.floor / a

    def _draw(self, probs: np.ndarray, n: int) -> np.ndarray:
        """ن تسلسلاً من توزيعٍ فئويٍّ مستقلٍّ لكلّ خطوة."""
        cdf = np.cumsum(probs, axis=1)
        u = self.rng.random((n, probs.shape[0]))
        seqs = (u[:, :, None] > cdf[None, :, :-1]).sum(axis=2)
        return seqs.astype(np.int64)

    def _cem(self, sense: np.ndarray, dev: np.ndarray) -> int:
        spec = self.spec
        h, a, n = spec.horizon, self.n_actions, spec.sequences
        incumbent = None
        if self.last_plan is not None and self.last_plan.size == h:
            incumbent = np.concatenate((self.last_plan[1:], self.rng.integers(0, a, size=1)))
        probs = self._initial_probs()
        best_total, best_seq = -np.inf, None
        keep = max(2, round(n * spec.elite))
        for r in range(spec.rounds):
            seqs = self._draw(probs, n)
            if r == 0 and incumbent is not None:
                seqs[0] = incumbent
            total = self._score(seqs, sense, dev)
            top = int(np.argmax(total))
            if total[top] > best_total:
                best_total, best_seq = float(total[top]), seqs[top].copy()
                self.last_scores = total
            # ترتيبٌ مستقرّ: تسلسلاتٌ كثيرة تتعادل درجاتُها (أفعالٌ لا تغيّر شيئاً)، والترتيبُ الافتراضيّ غيرُ مستقرّ فيكسر التعادلَ بما تختاره numpy لمعالج الجهاز (تعليماتٌ متّجهة).
            # قِيس أن الحكمَ الكاملَ الأول للنسخة ٣ (جهازٌ سابق) لم يتطابق مع مسوح CEM نفسِها على numpy أخرى بينما تطابق الرميُ — والسببُ مُرجَّحٌ لا مثبَت — ثم تطابقا بعد نقل الحاويةِ إلى جهازٍ آخر.
            elite = seqs[np.argsort(total, kind="stable")[-keep:]]
            freq = np.stack([np.bincount(elite[:, k], minlength=a) for k in range(h)]).astype(np.float64) / keep
            probs = spec.smooth * probs + (1.0 - spec.smooth) * freq
            probs = (1.0 - spec.floor) * probs + spec.floor / a
        assert best_seq is not None
        self._probs = probs
        self.last_plan = best_seq
        return int(best_seq[0])
