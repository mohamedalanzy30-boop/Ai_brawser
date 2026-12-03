"""ذاكرةُ المكان (النسخة ٢ من تصميم المرحلة ٢): خريطةُ اعتقادٍ ٢٠×٢٠ يبنيها العاملُ من مشاهداته وحدها.

**لماذا** (قِيس على التطوير، `docs/world/phase2-dev-notes-2026-10-25.md`): العاملُ بلا ذاكرة يرى الطعامَ في ٤٣٪ من النهار و١٧٪ من الليل ويسير شبهَ عشوائيٍّ حين لا يراه،
فيقف عند أرضية الطاقة ~٣٧٪ من الوقت. والطعامُ لا يزول إلا بأن يأكله هو (وما يتجدّد يظهر في خانةٍ حرّة) — فما رآه يبقى صالحاً.

**ما هي**: لكلّ قناةٍ (طعام، شيءٌ جديد) اعتقادٌ في [٠، ١] لكلّ خانة أنّ فيها الشيء:
- **ما في الرؤية الآن** يُكتب كما هو (١ أو ٠) — الرؤيةُ تغلب الذاكرة.
- **ما خرج من الرؤية** يميل نحو **المعدّل الأساسيّ للقناة** ρ بمعدّل k في الدورة: `b ← ρ + (b − ρ)(١ − k)`.
- **وما لم يُرَ قطّ** اعتقادُه ρ نفسُه.

**وكلُّ رقمٍ فيها يُقدَّر من البيانات** (قاعدةُ «تعلّم الآلة أوّلاً»، البند ١: تقديرٌ إحصائيّ يتحدّث من المشاهدة، لا جدولٌ مكتوب):
- ρ = (ما رُئي فيه الشيء + ρ₀·n₀) ÷ (خاناتٍ رُئيت + n₀) — كسرُ المشاهَدات التي وُجد فيها الشيء، بوزنٍ ابتدائيّ n₀ مشاهدة.
- k = r↑ + r↓: معدّلا التغيّر **بين مشاهدتين لخانةٍ واحدة**: r↑ (رُئيت فارغةً ثم رُئي فيها الشيء، أي «يتجدّد») = أحداثٌ ÷ دوراتُ التعريض؛ وr↓ (رُئي فيها ثم رُئيت فارغة، وكان
  بين المشاهدتين غيابٌ عن الرؤية — فأكلُه هو يُرى في الرؤية ولا يُعدّ) بالصيغة نفسها؛ وكلٌّ بوزنٍ ابتدائيّ `hazard_events` حدثٍ على `hazard_exposure` دورة.
فإن كان العالمُ ساكناً كما هو (الطعامُ يبقى) هبط k إلى ما يقوله العدّ وصار ما يُتذكَّر ثابتاً؛ وإن تقلّب ارتفع k وتلاشت الذاكرةُ نحو ρ أسرع. **لا تقرأ هذه الحزمةُ العالمَ ولا إعداداتِه**:
ما يصلها `RawSense` وحده (الرؤيةُ والموضع)، وقرارُ اختبارٍ بنيويّ يمنع استيراد `zubair.world`.

**ما يدخل الحسَّ (النسخة ٣: يملأ خانات الحسّ التي يعرفها العاملُ أصلاً)**: لكلّ قناةٍ «أحسنُ ما يُتذكَّر»: الخانةُ التي تعظّم `اعتقاد × reach^(مسافة مانهاتن)` (القيمةُ المتوقَّعة المخصومة
لبلوغها). وحين **لا يُرى** في الرؤية طعامٌ (أو شيءٌ جديد) تُملأ **خانتا إزاحته الجاهزتان في الحسّ** (`I_FOOD_OFF` و`I_NEW_OFF`: الإزاحةُ ÷ مدى الرؤية) بإزاحة أحسن ما يُتذكَّر مضروبةً في اعتقاده
ومقصوصةً إلى `±clip`؛ وحين يُرى فالرؤيةُ تغلب الذاكرة ولا يُمسّ شيء. فالعاملُ يستعمل ما تعلّمه من طعامٍ مرئيّ (اتجاهٌ وقربٌ وأكل) على طعامٍ متذكَّر **بلا مدخلٍ جديد**: الحسُّ بالشكل نفسه (٢٩) لا ثمانيةَ مداخلَ إضافية.
**السببُ مقيس** (وثيقةُ ملاحظات النسخة ٣ §٢): النسخةُ ٢ كانت تُضيف ٨ مداخلَ ذاكرةٍ إلى V، فهبط وصولُ عاملٍ مدرَّب ٤٠ ألف دورة إلى طعامٍ **مرئيّ** على بُعد ٥–٦ خلايا من ٠٫٧٩–٠٫٨٩ (بلا ذاكرة) إلى ٠٫١٣–٠٫٣٩،
وعاد إلى ٠٫٨١ بتصفير تلك المداخل وقتَ الاختبار. وتُحسَب الإزاحةُ لأيّ موضعٍ (صحيحٍ أو كسريٍّ متخيَّل) من **جدولٍ يُبنى مرّةً لكلّ خريطة** (أحسنُ هدفٍ لكلّ خليةٍ صحيحة) فتكلّف الحالةُ المتخيَّلة جدولاً لا مسحاً —
والهدفُ يُختار عند أقرب خليةٍ صحيحة إلى الموضع المتخيَّل، والإزاحةُ إليه تُحسَب من الموضع الكسريّ نفسه. والخريطةُ لقطةٌ لا تتغيّر أثناء التخيّل.

**ولا يدخل نموذجَ العالم** (`WorldModel` يشتقّ مدخلَه من الأوّلية وحدها): الذاكرةُ حالٌ مشتقّةٌ من خريطةٍ لا يتنبّأ بها النموذجُ، وقِيس أن جعلَها مدخلاً له يُضعف تنبّؤه
(النقصُ الشديد ٠٫٥٧٧/٠٫٤٩٧ ← ٠٫٣٨٠/٠٫٣٨٤ والوصول ٠٫٢٨/٠٫٦٦ ← ٠٫٧٩/٠٫٥٣ على البذرتين ١٠٠ و١٠١ — وثيقةُ ملاحظات النسخة ٢ §٢-ج).
"""

from __future__ import annotations

import numpy as np

from .senses import CH_FOOD, CH_NEW, I_FOOD, I_FOOD_OFF, I_NEW, I_NEW_OFF, I_PROSPECT, RawSense
from .spec import MemorySpec

#: القنواتُ التي تُذكَّر، بترتيبها
CHANNELS = (CH_FOOD, CH_NEW)
#: لكلّ قناةٍ: (علمُ «يُرى» في الحسّ، أوّلُ خانتَي الإزاحة) — ما تملؤه الذاكرةُ حين لا يُرى
SLOTS = ((I_FOOD, I_FOOD_OFF), (I_NEW, I_NEW_OFF))
_SEEN_SLOTS = [seen for seen, _ in SLOTS]
_OFFSET_SLOTS = [off for _, off in SLOTS]


class SpatialMemory:
    __slots__ = (
        "_discount", "_eff", "_ev_down", "_ev_up", "_exp_down", "_exp_up", "_flat_x", "_flat_y", "_present", "_seen_cells", "_table",
        "belief", "enabled", "gamma", "last_state", "last_t", "size", "spec", "t",
    )

    def __init__(self, spec: MemorySpec, size: int) -> None:
        self.spec = spec
        self.enabled = spec.enabled
        self.size = size
        self.gamma = spec.reach
        n = len(CHANNELS)
        #: اعتقادُ كلّ خانةٍ رُئيت (ما لم يُرَ قطّ لا يُقرأ: اعتقادُه ρ)
        self.belief = np.zeros((n, size, size), dtype=np.float64)
        #: آخرُ حالةٍ رُئيت (٠/١) ودورةُ آخر مشاهدة (−١ = لم تُرَ)
        self.last_state = np.zeros((n, size, size), dtype=np.int8)
        self.last_t = np.full((size, size), -1, dtype=np.int64)
        self.t = 0
        # عدّاداتُ التقدير (لا تُمحى بنسيان الخريطة: هي ما تعلّمه العاملُ عن عالمه)
        self._seen_cells = np.zeros(n, dtype=np.float64)
        self._present = np.zeros(n, dtype=np.float64)
        self._ev_up = np.zeros(n, dtype=np.float64)
        self._exp_up = np.zeros(n, dtype=np.float64)
        self._ev_down = np.zeros(n, dtype=np.float64)
        self._exp_down = np.zeros(n, dtype=np.float64)
        grid = np.indices((size, size))
        self._flat_x = grid[0].reshape(-1).astype(np.float32)
        self._flat_y = grid[1].reshape(-1).astype(np.float32)
        # خصمُ المسافة بين كلّ خليتين: reach^(مانهاتن) — ثابتٌ لا يتغيّر بالخريطة
        dist = np.abs(self._flat_x[:, None] - self._flat_x[None, :]) + np.abs(self._flat_y[:, None] - self._flat_y[None, :])
        self._discount = np.power(np.float32(self.gamma), dist).astype(np.float32)
        self._eff: np.ndarray | None = None
        #: جدولُ الخريطة الحاليّة (أحسنُ هدفٍ لكلّ خلية): (س، ص، اعتقاد) لكلّ قناة — يُبنى عند أوّل طلبٍ بعد كلّ مشاهدة
        self._table: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None

    # ————— ما تعلّمه عن عالمه —————

    def base_rate(self) -> np.ndarray:
        """ρ لكلّ قناة: كسرُ الخانات المرئيّة التي كان فيها الشيء، مع وزنٍ ابتدائي."""
        s = self.spec
        return (self._present + s.prior_present * s.prior_cells) / (self._seen_cells + s.prior_cells)

    def rates(self) -> tuple[np.ndarray, np.ndarray]:
        """(r↑، r↓) لكلّ قناة: معدّلُ أن تصير الخانةُ ذاتَ شيءٍ بعد أن رُئيت فارغة، ومعدّلُ العكس — أحداثٌ ÷ دوراتُ تعريض، بوزنٍ ابتدائي."""
        s = self.spec
        up = (self._ev_up + s.hazard_events) / (self._exp_up + s.hazard_exposure)
        down = (self._ev_down + s.hazard_events) / (self._exp_down + s.hazard_exposure)
        return up, down

    def relaxation(self) -> np.ndarray:
        """k لكلّ قناة: سرعةُ ميل الاعتقاد نحو ρ في الدورة (≤ ١)."""
        up, down = self.rates()
        return np.minimum(1.0, up + down)

    # ————— الدورة —————

    def forget_map(self) -> None:
        """عالمٌ جديد: تُنسى الخريطةُ ويبقى ما قُدِّر عن العالم (ρ وk)."""
        self.belief[:] = 0.0
        self.last_state[:] = 0
        self.last_t[:] = -1
        self.t = 0
        self._eff = None
        self._table = None

    def observe(self, raw: RawSense) -> None:
        """يُحدِّث الخريطةَ بمشاهدة الدورة: يميل ما غاب نحو ρ، ثم يُكتب ما في الرؤية، ويُحدَّث التقدير من الخانات المُعاد رؤيتها."""
        if not self.enabled:
            return
        self.t += 1
        self._eff = None
        self._table = None
        seen = self.last_t >= 0
        if self.spec.relax == "markov":
            up, down = self.rates()
            self.belief += (up[:, None, None] * (1.0 - self.belief) - down[:, None, None] * self.belief) * seen
        else:
            rho, k = self.base_rate(), self.relaxation()
            self.belief += (k[:, None, None] * (rho[:, None, None] - self.belief)) * seen

        side = raw.vision.shape[0]
        half = side // 2
        xs = raw.pos[0] + np.arange(side) - half
        ys = raw.pos[1] + np.arange(side) - half
        ok_x, ok_y = (xs >= 0) & (xs < self.size), (ys >= 0) & (ys < self.size)
        if not ok_x.any() or not ok_y.any():
            return
        window = np.ix_(ok_x, ok_y)
        known = (raw.known > 0)[window]
        ii, jj = np.ix_(xs[ok_x], ys[ok_y])
        now = np.stack([(raw.vision[:, :, ch] > 0)[window] for ch in CHANNELS]) & known

        before = self.last_t[ii, jj]
        revisit = known & (before >= 0)
        gap = (self.t - before).astype(np.float64)
        prev = self.last_state[:, ii, jj]
        was_empty = revisit & (prev == 0)
        # الغيابُ عن الرؤية وحدَه يُعدّ للانتقال «كان فيها ثم فرغت» — أكلُه هو (فراغٌ بعد حضورٍ وهو في الخانة) مشاهَدٌ لا مغيَّب
        was_there = revisit & (prev == 1) & (gap >= 2)
        self._exp_up += (was_empty * gap).sum(axis=(1, 2))
        self._ev_up += (was_empty & now).sum(axis=(1, 2))
        self._exp_down += (was_there * gap).sum(axis=(1, 2))
        self._ev_down += (was_there & ~now).sum(axis=(1, 2))
        self._seen_cells += known.sum()
        self._present += now.sum(axis=(1, 2))

        updated = np.broadcast_to(known, now.shape)
        self.belief[:, ii, jj] = np.where(updated, now.astype(np.float64), self.belief[:, ii, jj])
        self.last_state[:, ii, jj] = np.where(updated, now, prev).astype(np.int8)
        self.last_t[ii, jj] = np.where(known, self.t, before)

    # ————— ما يدخل الحسّ —————

    def effective(self) -> np.ndarray:
        """الاعتقادُ المقروء لكلّ خانة: المحفوظ لما رُئي، وρ لما لم يُرَ قطّ — (قناة × ٤٠٠)."""
        if self._eff is None:
            rho = self.base_rate()
            flat = np.where(self.last_t >= 0, self.belief, rho[:, None, None])
            self._eff = flat.reshape(len(CHANNELS), -1).astype(np.float32)
        return self._eff

    def table(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """لكلّ قناةٍ ولكلّ خليةٍ صحيحة (٤٠٠): الهدفُ الأحسن `argmax اعتقاد × reach^مسافة` (س، ص بوحدة الخلية) واعتقادُه — يُبنى مرّةً لكلّ خريطة."""
        if self._table is None:
            belief = self.effective()
            n = len(CHANNELS)
            tx = np.zeros((n, belief.shape[1]), dtype=np.float32)
            ty = np.zeros_like(tx)
            tb = np.zeros_like(tx)
            for c in range(n):
                best = np.argmax(belief[c][None, :] * self._discount, axis=1)
                tx[c], ty[c], tb[c] = self._flat_x[best], self._flat_y[best], belief[c][best]
            self._table = (tx, ty, tb)
        return self._table

    def fill(self, sense: np.ndarray, radius: float) -> np.ndarray:
        """يملأ في `sense` (ن × الحسّ، في موضعه) إزاحةَ أحسن ما يُتذكَّر حيث **لا يُرى** شيء: الإزاحةُ ÷ `radius` × اعتقادُه، مقصوصةً إلى `±clip`. بلا ذاكرة لا يمسّ شيئاً."""
        if not self.enabled or len(sense) == 0:
            return sense
        tx, ty, tb = self.table()
        # الموضعُ المتخيَّل كسريٌّ (يتنبّأ به النموذج): الهدفُ من أقرب خليةٍ صحيحة، والإزاحةُ من الموضع نفسِه
        cells = cells_of(sense[:, :2], self.size)
        hi = self.size - 1.0
        px, py = np.clip(cells[:, 0], 0.0, hi), np.clip(cells[:, 1], 0.0, hi)
        here = np.rint(px).astype(np.int64) * self.size + np.rint(py).astype(np.int64)
        clip = self.spec.clip
        if self.spec.prospect:
            # الأفقُ: أحسنُ طعامٍ على الخريطة كلِّها (مرئيٌّ اعتقادُه ١، أو متذكَّر، أو مُحتمَل) مخصوماً بالمسافة من الموضع نفسِه (الكسريّ) — يُحسَب لكلّ صفٍّ لا للغائب وحده
            dist = np.abs(tx[0][here] - px) + np.abs(ty[0][here] - py)
            sense[:, I_PROSPECT] = np.sqrt(tb[0][here] * np.power(np.float32(self.gamma), dist))
        absent = sense[:, _SEEN_SLOTS] < 0.5  # ن × قناتان
        if not absent.any():
            return sense
        weight = tb[:, here] / radius  # قناتان × ن
        ox = np.minimum(np.maximum((tx[:, here] - px) * weight, -clip), clip)
        oy = np.minimum(np.maximum((ty[:, here] - py) * weight, -clip), clip)
        for c, off_slot in enumerate(_OFFSET_SLOTS):
            sel = absent[:, c]
            if sel.any():
                sense[sel, off_slot] = ox[c][sel]
                sense[sel, off_slot + 1] = oy[c][sel]
        return sense

    def reveal(self, n: int, radius: int) -> Reveal:
        """جلسةُ كشفٍ جديدة لـ`n` تسلسلاً متخيَّلاً (انظر `Reveal`)."""
        return Reveal(self, n, radius)

    def summary(self) -> dict[str, list[float]]:
        """ما قُدِّر (للتقرير): ρ وr↑ وr↓ وk لكلّ قناة، وعددُ الخانات المرئيّة سابقاً."""
        up, down = self.rates()
        return {
            "rho": [float(x) for x in self.base_rate()],
            "r_up": [float(x) for x in up],
            "r_down": [float(x) for x in down],
            "k": [float(x) for x in self.relaxation()],
            "known_cells": [float((self.last_t >= 0).sum())],
        }


class Reveal:
    """جلسةُ كشفٍ لدفعة تسلسلات متخيَّلة: كم طعاماً يُتوقَّع أن يجده كلُّ تسلسلٍ في خانات لم تُرَ، **مرّةً واحدة لكلّ خانة** على طول التسلسل.

    كلُّ موضعٍ متخيَّل يكشف نافذةَ الرؤية حوله (`radius`)؛ وما كُشف في خطوةٍ سابقةٍ من التسلسل نفسِه أو يُرى الآن فعلاً لا يُعَدّ ثانيةً. والمجموعُ تباينُ اعتقاد الخريطة (قناة الطعام) في الخانات الجديدة
    b(1 − b) — أي ما يُجهَل ممّا قد يُكشَف (≈ العددُ المتوقَّع للأطعمة المجهولة المكشوفة). الخريطةُ لقطةٌ لا تتغيّر أثناء التخيّل.

    التنفيذ: الشبكةُ مبطَّنةٌ بهامشٍ `radius` من أصفار (خارجُ الشبكة لا يكشف شيئاً) فتصير النافذةُ إزاحاتٍ ثابتةً عن مركزها بلا فحص حدود.
    """

    __slots__ = ("_cells", "_mass", "_offsets", "_rows", "_seen", "pad", "radius", "size")

    def __init__(self, memory: SpatialMemory, n: int, radius: int) -> None:
        self.size, self.radius = memory.size, radius
        self.pad = memory.size + 2 * radius
        now = (memory.last_t.reshape(-1) == memory.t)
        #: ما يُجهَل من اعتقاد الطعام في كلّ خانةٍ لا تُرى الآن: b(1 − b) — تباينُ الاعتقاد؛ فطعامٌ متذكَّرٌ باعتقادٍ ≈ ١ لا يُكشَف (يعرفه العاملُ، وقيمتُه في الأفق والقيمة)
        #: وما يُرى الآن اعتقادُه معلوم فلا كشفَ فيه. (قِيس أنّ عدَّ المتذكَّر كشفاً يجعل العاملَ يحوم حول طعامٍ يعرفه ولا يأكله: يجمع المكافأةَ بالاقتراب.)
        belief = memory.effective()[0].astype(np.float64)
        mass = np.zeros((self.pad, self.pad), dtype=np.float64)
        mass[radius : radius + memory.size, radius : radius + memory.size] = np.where(now, 0.0, belief * (1.0 - belief)).reshape(memory.size, memory.size)
        self._mass = mass.reshape(-1)
        self._cells = self.pad * self.pad
        self._seen = np.zeros(n * self._cells, dtype=bool)
        self._rows = (np.arange(n) * self._cells)[:, None]
        offs = np.arange(-radius, radius + 1)
        self._offsets = (offs[:, None] * self.pad + offs[None, :]).reshape(-1)

    def gain_norm(self, xy: np.ndarray) -> np.ndarray:
        """`gain` لمواضع الحسّ المطبَّعة [−١، ١] (أول عمودين من الحسّ)."""
        return self.gain(cells_of(xy, self.size))

    def gain(self, positions: np.ndarray) -> np.ndarray:
        """الطعامُ المتوقَّع كشفُه لأول مرّة عند كلّ موضعٍ في `positions` (ن × ٢ بالخلايا، كسريّة تُقرَّب)."""
        hi = self.size - 1
        cx = np.minimum(np.maximum(np.rint(positions[:, 0]), 0), hi).astype(np.int64)
        cy = np.minimum(np.maximum(np.rint(positions[:, 1]), 0), hi).astype(np.int64)
        idx = ((cx + self.radius) * self.pad + cy + self.radius)[:, None] + self._offsets[None, :]
        flat = idx + self._rows
        found = (self._mass[idx] * ~self._seen[flat]).sum(axis=1)
        self._seen[flat] = True
        return found


def cells_of(pos: np.ndarray, size: int) -> np.ndarray:
    """الموضعُ المطبَّع [−١، ١] ← خلايا (ن × ٢): معكوسُ تطبيع `senses.featurize`."""
    return (np.asarray(pos, dtype=np.float64) + 1.0) * 0.5 * float(size - 1)
