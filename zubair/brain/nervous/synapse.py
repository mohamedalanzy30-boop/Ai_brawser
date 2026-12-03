"""————— المشبك: كيمياءُ العبور من خليةٍ إلى أخرى —————

عندما يصل جهدُ الفعل إلى نهاية العصب تنفتح قنواتُ الكالسيوم المبوّبة بالجهد. يدخل الكالسيوم فيدفع حويصلاتٍ
مليئةً بالنواقل العصبية لتندمج مع الغشاء (عبر بروتينات SNARE، ومُستشعِرُ الكالسيوم فيها السينابتوتاغمين)
وتُفرغ محتواها في الشقّ المشبكي. والناقلُ يرتبط بمستقبِلاتٍ على الخلية التالية فتنفتح قنواتُها.

———— ما يُحاكى هنا بأرقامه ————

- **قانونُ القوّة الرابعة** (Dodge وRahamimoff 1967): احتمالُ اندماج الحويصلة يتبع تركيزَ الكالسيوم مرفوعاً إلى
  الرابعة تقريباً (أربعةُ مواقع ربطٍ في السينابتوتاغمين). ولهذا ما يُنقص دخولَ الكالسيوم قليلاً يُنقص الإفراز
  كثيراً — وهذه بالضبط آليةُ المورفين في القرن الخلفي: يُنقص تيّارَ الكالسيوم نحو ٦٠٪ فيسقط الإفرازُ أضعافاً.
- **كالسيومٌ متبقٍّ** يضمحلّ في عشرات الملّي ثواني: نبضتان متقاربتان تُفرزان في الثانية أكثر (التيسير).
- **حويصلاتٌ تنفد** وتعود في نصف ثانية: نبضاتٌ كثيرة متتابعة تُضعف المشبك (الإنهاك).
- **الإفرازُ كمّيٌّ وعشوائي**: عددُ الحويصلات المندمجة ذو حدّين (binomial) — المشبكُ الواحد لا يُعيد نفسه.
- **الناقلُ يُزال** من الشقّ: الغلوتامات بناقلات EAAT في نحو ملّي ثانية، وGABA أبطأ قليلاً، و**المادة P**
  (ببتيدٌ من حويصلاتٍ كثيفة اللبّ) لا تُفرَز إلا بكالسيومٍ عالٍ أي إطلاقٍ سريع، وتنتشر وتبقى ثوانيَ.
- **المستقبِلات** بحركيّات Destexhe وMainen وSejnowski (1994): AMPA سريع، وNMDA بطيءٌ **يحجبه المغنيسيوم**
  عند الراحة فلا ينفتح إلا وقد زالت الشحنة (Jahr وStevens 1990) — فهو كاشفُ تزامن، وعليه يعمل الكيتامين.
  وGABA-A قناةُ كلور تشدّ نحو −٧٠ فتكبح، وعليها يعمل البروبوفول والبنزوديازيبينات. وNK1 للمادة P بطيءٌ يتراكم.

الوحدات: الزمن بالملّي ثانية، والناقلُ في الشقّ بالملّي مول، والموصّليةُ بالملّي سيمنز لكل سم² من الخلية التالية.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Final, Literal

import numpy as np

from .membrane import DT, QUIET_DT, NeuronKind, Population, Tissue

#: المغنيسيوم في السائل الدماغي الشوكي (ملّي مول)
MAGNESIUM: Final = 1.0


@dataclass(frozen=True, slots=True)
class ReceptorKind:
    """مستقبِلٌ مقرونٌ بقناة: يرتبط بالناقل بمعدّل `alpha` (لكل ملّي مول لكل مث) ويفكّ بمعدّل `beta`."""

    name: str
    alpha: float
    beta: float
    channel: Literal["cation", "chloride", "potassium"]
    mg_block: bool = False


AMPA: Final = ReceptorKind("AMPA", 1.1, 0.19, "cation")
NMDA: Final = ReceptorKind("NMDA", 0.072, 0.0066, "cation", mg_block=True)
GABA_A: Final = ReceptorKind("GABA-A", 5.0, 0.18, "chloride")
#: مستقبِلُ المادة P: بطيءٌ مقرونٌ ببروتين G؛ يُغلق قنوات بوتاسيوم فيُزيل الاستقطابَ ثوانيَ
NK1: Final = ReceptorKind("NK1", 2.0, 0.0005, "cation")


@dataclass(frozen=True, slots=True)
class Transmitter:
    name: str
    #: ثابتُ زمن إزالته من الشقّ بالملّي ثانية
    clearance_ms: float
    #: المستقبِلات بعد المشبك ووزنُ كلٍّ منها نسبةً إلى الوزن الأساسي
    receptors: tuple[tuple[ReceptorKind, float], ...]


GLUTAMATE: Final = Transmitter("غلوتامات", 1.0, ((AMPA, 1.0), (NMDA, 0.25)))
GABA: Final = Transmitter("GABA", 1.5, ((GABA_A, 1.0),))


def mg_unblock(v: np.ndarray, mg: float = MAGNESIUM) -> np.ndarray:
    """نسبةُ قنوات NMDA غير المحجوبة بالمغنيسيوم عند الجهد v (Jahr وStevens 1990)."""
    return 1.0 / (1.0 + np.exp(-0.062 * v) * (mg / 3.57))


@dataclass(slots=True)
class Peptide:
    """ببتيدٌ يُفرَز مع الناقل السريع من حويصلاتٍ كثيفة اللبّ (المادة P مع الغلوتامات في ألياف الألم).

    لا يُفرَز بنبضةٍ منفردة تقريباً: يحتاج كالسيوماً أعلى (`k_ca`) لا يبلغه إلا تتابعُ نبضاتٍ سريع، ثم ينتشر في
    النسيج (لا شقّ يحبسه) ويبقى ثوانيَ حتى تهضمه الببتيداز.
    """

    name: str = "المادة P"
    k_ca: float = 1.6
    #: ما تضيفه حويصلةٌ كثيفة واحدة إلى التركيز في النسيج (ميكرو مول)
    quantum: float = 0.05
    clearance_ms: float = 3000.0
    receptor: ReceptorKind = NK1
    #: موصّليةُ NK1 القصوى على كل خلية تالية
    g_max: float = 0.02
    level: float = 0.0
    gate: float = 0.0
    released: float = 0.0


@dataclass(slots=True)
class Modulation:
    """ما تُغيّره الأدويةُ والنواقلُ المعدِّلة في هذا المشبك."""

    #: نسبةُ ما يبقى من تيّار الكالسيوم قبل المشبك (المورفين والإندورفين على μ: أقلّ من ١)
    calcium: float = 1.0
    #: مُضاعِفُ الموصّلية لكل مستقبِل (الكيتامين يُنقص NMDA، والبروبوفول يزيد GABA-A)
    gain: dict[str, float] = field(default_factory=dict)
    #: مُضاعِفُ زمن البقاء مرتبطاً (البروبوفول يُبطئ انفكاك GABA فيطول التيّار)
    dwell: dict[str, float] = field(default_factory=dict)


class Projection:
    """إسقاطٌ من جمهرةٍ إلى أخرى: محاورُ بتأخيرها، ونهاياتٌ بكالسيومها وحويصلاتها، ومستقبِلاتٌ بعد المشبك.

    وحين لا يبقى في الشقّ ناقلٌ ولا بوابةٌ مفتوحة **يسكن** الإسقاط: لا يُحسَب في كل خطوة، ويُجمَع الزمنُ الساكن
    فيُطبَّق دفعةً واحدة (اضمحلالُ الكالسيوم المتبقّي وعودةُ الحويصلات أُسّيّان، فالدفعةُ تساوي الخطوات حرفاً).
    """

    def __init__(
        self,
        name: str,
        pre: Population,
        post: Population,
        transmitter: Transmitter,
        weights: np.ndarray,
        *,
        delay_ms: float,
        release: float = 0.3,
        sites: int = 10,
        recovery_ms: float = 100.0,
        peptide: Peptide | None = None,
        rng: np.random.Generator | None = None,
    ) -> None:
        if weights.shape != (pre.n, post.n):
            raise ValueError(f"أوزانُ {name} بشكل {weights.shape} لا {(pre.n, post.n)}")
        self.name = name
        self.pre = pre
        self.post = post
        self.transmitter = transmitter
        self.weights = weights
        self.delay_ms = delay_ms
        self.sites = sites
        self.recovery_ms = recovery_ms
        self.peptide = peptide
        self.rng = rng if rng is not None else np.random.default_rng(1)
        #: الكالسيومُ الداخل بنبضةٍ واحدة مُطبَّعٌ إلى ١؛ ومنه ثابتُ الإفراز حتى يكون احتمالُ النبضة المنفردة `release`
        self.k_release = ((1.0 - release) / release) ** 0.25
        self.residual = np.zeros(pre.n)
        self.available = np.ones(pre.n)
        self.cleft = np.zeros(pre.n)
        self.gates = {kind.name: np.zeros(pre.n) for kind, _ in transmitter.receptors}
        self.modulation = Modulation()
        #: ما قبل المشبك في نسيجٍ آخر (الأطراف): نبضاتُه تُعاد هنا من تسجيلها بدل أن تُلتقَط خطوةً بخطوة
        self.external = pre.tissue is not post.tissue
        self._pending: deque[tuple[float, np.ndarray]] = deque()
        self._idle = True
        self._idle_ms = 0.0
        self._cleft_live = False
        #: أكبرُ بوابةٍ مفتوحة لكل مستقبِل (حدٌّ أعلى يضمحلّ معها) — به يُعرَف أن المستقبِل انطفأ بلا مسحٍ في كل خطوة
        self._peak = {kind.name: 0.0 for kind, _ in transmitter.receptors}
        #: سجلُّ ما أُفرز — للتقرير
        self.vesicles_released = 0
        self.arrivals = 0
        self.release_probabilities: list[float] = []

    # ————— ما بين الخلايا —————

    def on_fired(self, t: float, fired_pre: np.ndarray) -> None:
        if fired_pre.any():
            self._pending.append((t + self.delay_ms, np.flatnonzero(fired_pre)))

    def preload(self) -> None:
        """نبضاتُ ما قبل المشبك وقد سُجّلت في نسيجه: تُرتَّب بأزمنة وصولها كأنها سارت في المحور."""
        events: dict[float, list[int]] = {}
        for cell, times in enumerate(self.pre.spike_times):
            for t in times:
                events.setdefault(round(t + self.delay_ms, 6), []).append(cell)
        self._pending = deque((t, np.array(cells)) for t, cells in sorted(events.items()))

    def next_arrival(self) -> float | None:
        return self._pending[0][0] if self._pending else None

    def _wake(self) -> None:
        idle = self._idle_ms
        if idle > 0:
            self.residual *= math.exp(-idle / 40.0)
            self.available = 1.0 - (1.0 - self.available) * math.exp(-idle / self.recovery_ms)
            self._idle_ms = 0.0
        self._idle = False

    def release(self, t: float) -> None:
        """كلُّ نبضةٍ بلغت النهايةَ الآن: يدخل الكالسيوم، وتندمج حويصلاتٌ، ويمتلئ الشقّ."""
        if not self._pending or self._pending[0][0] > t + 1e-9:
            return
        self._wake()
        while self._pending and self._pending[0][0] <= t + 1e-9:
            _, cells = self._pending.popleft()
            ca_in = self.modulation.calcium
            peak = self.residual[cells] + ca_in
            p = peak**4 / (peak**4 + self.k_release**4)
            ready = np.rint(self.sites * self.available[cells]).astype(int)
            fused = self.rng.binomial(ready, p)
            self.available[cells] -= fused / self.sites
            self.cleft[cells] += fused / self.sites  # إفرازُ كل المواقع معاً = ١ ملّي مول في الشقّ
            self._cleft_live = True
            self.residual[cells] += 0.15 * ca_in
            self.vesicles_released += int(fused.sum())
            self.arrivals += cells.size
            self.release_probabilities.extend(p.tolist())
            if self.peptide is not None:
                pep = self.peptide
                dense = peak**4 / (peak**4 + pep.k_ca**4)
                pep.level += float(dense.sum()) * pep.quantum
                pep.released += float(dense.sum())

    def conduct(self) -> None:
        """يضيف موصّلياتِ المستقبِلات المفتوحة إلى الخلايا التالية (ما انطفأ منها يُتخطّى)."""
        ins = self.post.tissue
        s = self.post.slice
        if not self._idle:
            for kind, share in self.transmitter.receptors:
                if self._peak[kind.name] < 1e-6:
                    continue
                g = (self.gates[kind.name] @ self.weights) * (
                    share * self.modulation.gain.get(kind.name, 1.0)
                )
                if kind.mg_block:
                    g = g * mg_unblock(self.post.v)
                if kind.channel == "cation":
                    ins.g_cation[s] += g
                elif kind.channel == "chloride":
                    ins.g_chloride[s] += g
                else:
                    ins.g_potassium[s] += g
        pep = self.peptide
        if pep is not None and pep.gate > 1e-6:
            ins.g_cation[s] += pep.g_max * pep.gate

    def advance(self, dt: float) -> None:
        """الزمنُ يمضي على المشبك: يُزال الناقل، ويضمحلّ الكالسيوم المتبقّي، وتعود الحويصلات، وتتحرّك البوابات.

        وما دام في الشقّ ناقلٌ تُحسَب البواباتُ بربطه وانفكاكه؛ فإذا أُزيل (في نحو ملّي ثانية) صار تحرّكُها اضمحلالاً
        أُسّياً محضاً — ضربةٌ واحدة لكل مستقبِل — حتى تنطفئ فيسكن الإسقاط.
        """
        pep = self.peptide
        if pep is not None and (pep.level > 1e-6 or pep.gate > 1e-6):
            bind = pep.receptor.alpha * pep.level
            rate = bind + pep.receptor.beta
            inf = bind / rate
            pep.gate = inf + (pep.gate - inf) * math.exp(-dt * rate)
            pep.level *= math.exp(-dt / pep.clearance_ms)
        if self._idle:
            self._idle_ms += dt
            return
        self.residual *= math.exp(-dt / 40.0)
        self.available = 1.0 - (1.0 - self.available) * math.exp(-dt / self.recovery_ms)
        peaks = self._peak
        if self._cleft_live:
            cleft = self.cleft
            for kind, _ in self.transmitter.receptors:
                beta = kind.beta / self.modulation.dwell.get(kind.name, 1.0)
                bind = kind.alpha * cleft
                rate = bind + beta
                inf = bind / rate
                gate = inf + (self.gates[kind.name] - inf) * np.exp(-dt * rate)
                self.gates[kind.name] = gate
                peaks[kind.name] = float(gate.max())
            self.cleft = cleft * math.exp(-dt / self.transmitter.clearance_ms)
            if float(self.cleft.max()) < 1e-6:
                self.cleft.fill(0.0)
                self._cleft_live = False
        else:
            for kind, _ in self.transmitter.receptors:
                name = kind.name
                if peaks[name] < 1e-6:
                    continue
                decay = math.exp(-dt * kind.beta / self.modulation.dwell.get(name, 1.0))
                self.gates[name] *= decay
                peaks[name] *= decay
        if not self._cleft_live and max(peaks.values()) < 1e-5:
            for name, gate in self.gates.items():
                gate.fill(0.0)
                peaks[name] = 0.0
            self._idle = True

    def busy(self) -> bool:
        """هل في المشبك ما يعمل الآن؟ (ناقلٌ في الشقّ أو بوابةٌ مفتوحة أو ببتيدٌ يتراكم)"""
        pep = self.peptide
        return not self._idle or (pep is not None and pep.gate > 1e-4)

    def mean_release_probability(self) -> float:
        probs = self.release_probabilities
        return sum(probs) / len(probs) if probs else 0.0


@dataclass(slots=True)
class Tonic:
    """موصّليةٌ ثابتة على جمهرة طوال التجربة: GIRK من مورفين، أو GABA خارج المشبك من بروبوفول."""

    population: Population
    channel: Literal["cation", "chloride", "potassium"]
    g: float


class Circuit:
    """نسيجٌ وإسقاطاته ومُدخلاته: يخطو بالزمن ويقرّر متى يجوز له أن يخطو بخطوةٍ خشنة."""

    def __init__(self, seed: int = 0) -> None:
        self.tissue = Tissue(seed=seed)
        self.rng = np.random.default_rng(seed + 1)
        self.projections: list[Projection] = []
        #: مُدخلاتٌ حسّية: كائنٌ يُنادى (t) فيكتب في مُدخلات النسيج ويعيد صدقاً إن كان يعمل الآن،
        #: وله `advance(dt)` اختياريةٌ لسلسلته الداخلية (الرودوبسين، cAMP…)
        self.drivers: list = []
        self.tonics: list[Tonic] = []
        self.steps = 0
        self.quiet_steps = 0

    def add(self, name: str, kind: NeuronKind, n: int, noise: float = 0.0) -> Population:
        return self.tissue.add(name, kind, n, noise)

    def connect(
        self,
        name: str,
        pre: Population,
        post: Population,
        transmitter: Transmitter,
        weight: float,
        *,
        delay_ms: float,
        pattern: Literal["all", "one", "random"] = "all",
        density: float = 0.5,
        **terminal: object,
    ) -> Projection:
        """يصل جمهرتين بنمطٍ تشريحي: كلٌّ بكلّ، أو واحدٌ بواحد (مَرحَلٌ أمين)، أو عشوائيٌّ بكثافة.

        والوزنُ **مجموعُ ما يصل الخليةَ التالية** لو أفرزت مداخلُها كلُّها معاً (ملّي سيمنز/سم²)، يُقسَم على عدد مداخلها
        المتوقَّع — فتغييرُ عدد الخلايا أو الكثافة لا يغيّر قوّةَ المحطّة. وفي «واحدٌ بواحد» هو وزنُ المشبك الوحيد.
        وقِيس لمحطّةٍ واحدة (`tests/test_nervous.py`) أن ١٫٢ بإفرازٍ ٠٫٣ وعودةٍ في ١٠٠ مث تمرّر التردّدَ بربحٍ قريبٍ من
        الواحد (١٠←١٥، ٣٠←٣٩، ٦٠←٦٦ هرتز) ثم تتشبّع برفق.
        """
        if pattern == "one":
            if pre.n != post.n:
                raise ValueError("واحدٌ بواحد يحتاج جمهرتين بالعدد نفسه")
            weights = np.eye(pre.n) * weight
        elif pattern == "random":
            mask = self.rng.random((pre.n, post.n)) < density
            weights = mask * (weight / max(density * pre.n, 1.0))
        else:
            weights = np.full((pre.n, post.n), weight / pre.n)
        projection = Projection(
            name, pre, post, transmitter, weights, delay_ms=delay_ms, rng=self.rng, **terminal
        )  # type: ignore[arg-type]
        self.projections.append(projection)
        return projection

    def build(self) -> None:
        self.tissue.build()

    @property
    def t(self) -> float:
        return self.tissue.t

    def run(self, until_ms: float) -> None:
        tissue = self.tissue
        projections = self.projections
        internal = [p for p in projections if not p.external]
        tonics = [(getattr(tissue, "g_" + t.channel), t.population.slice, t.g) for t in self.tonics]
        while tissue.t < until_ms - 1e-9:
            t = tissue.t
            tissue.clear_inputs()
            driving = False
            for driver in self.drivers:
                driving = bool(driver(t)) or driving
            for array, where, g in tonics:
                array[where] += g
            for projection in projections:
                projection.release(t)
                projection.conduct()
            dt = DT
            if not driving and tissue.quiet() and not any(p.busy() for p in projections):
                horizon = until_ms
                for p in projections:
                    arrival = p.next_arrival()
                    if arrival is not None and arrival < horizon:
                        horizon = arrival
                if horizon - t > 2 * QUIET_DT:
                    dt = QUIET_DT
            fired = tissue.step(dt)
            for driver in self.drivers:
                advance = getattr(driver, "advance", None)
                if advance is not None:
                    advance(dt)
            for projection in projections:
                projection.advance(dt)
            if fired.any():
                now = tissue.t
                for projection in internal:
                    projection.on_fired(now, fired[projection.pre.slice])
            self.steps += 1
            self.quiet_steps += dt == QUIET_DT
