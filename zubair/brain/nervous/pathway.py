"""————— الطريقُ إلى الدماغ: أليافٌ بسرعاتها، ومحطّاتٌ بتشريحها —————

كلُّ الحواسّ تقريباً تمرّ أولاً بالمهاد — محطّةُ توزيعٍ وتصفية — ثم تذهب إلى قشرتها المتخصّصة:

  اللمسُ والألم ← التلفيف خلف المركزي في الفص الجداري (S1)، وفيه خريطةٌ للجسم مقلوبةٌ مشوَّهة
  البصرُ ← الفص القذالي (V1)       السمعُ ← الفص الصدغي (A1)       التذوّقُ ← الفص الجزيري
  **والشمُّ وحده** يذهب مباشرةً إلى القشرة الشمّية واللوزة والحُصين دون أن يمرّ بالمهاد أولاً.

والزمنُ هنا ليس رقماً يُضاف بل **مسافةٌ تُقسَم على سرعة**: أليافُ اللمس المُغمَدة (Aβ) تسير ٣٥–٧٥ م/ث، وأليافُ
الألم الرفيعة غيرُ المغمدة (C) ٠٫٥–٢ م/ث. فحرقةٌ في طرف الإصبع (نحو متر إلى النخاع) **تصل بعد قرابة ثانية** من
لمسةٍ تصل في عشرين ملّي ثانية — وهذا «الألمُ الثاني» الذي يعرفه من لمس قِدراً ساخنة: يسحب يده ثم يحسّ الحرقة.

والمحطّاتُ جمهراتٌ من خلايا هودجكن–هكسلي (`membrane`) تصلها مشابكُ كيميائية (`synapse`)، والأوزانُ مضبوطةٌ كي
تُمرِّر المحطّةُ ما يصلها كما تمرّره في الأحياء: المرحّلاتُ الأمينة («السائقة») قويّة، والتجميعيّةُ تحتاج تزامناً.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from . import membrane as mb
from .drugs import Pharmacology
from .synapse import GABA, GLUTAMATE, Circuit, Peptide, Population, Projection, Tonic
from .transduction import (
    CONE,
    GLUTAMATE_DARK,
    ROD,
    HeatNociceptors,
    Mechanoreceptor,
    Odor,
    Olfaction,
    Photoreceptor,
    PhotoreceptorKind,
    Stimulus,
    Taste,
    basilar_deflection,
    constant,
    greenwood_frequency,
    greenwood_place,
    hair_cell_open,
    taste_drive,
)


@dataclass(frozen=True, slots=True)
class Fiber:
    name: str
    #: سرعةُ التوصيل (متر في الثانية)
    speed: float
    carries: str


FIBERS: Final = {
    "Aβ": Fiber("Aβ", 50.0, "اللمس والضغط والاهتزاز — مُغمَدٌ ثخين"),
    "Aδ": Fiber("Aδ", 15.0, "الألم الحادّ الأول والبرودة — مُغمَدٌ رقيق"),
    "C": Fiber("C", 1.0, "الحرقة والألم الثاني والحرارة واللمس الحنون — غيرُ مُغمَد"),
}


@dataclass(frozen=True, slots=True)
class BodySite:
    key: str
    name: str
    #: المسافةُ من الجلد إلى مدخل النخاع أو الجذع (متر)
    to_cord_m: float
    #: من مدخل النخاع إلى نواة العمود الظهري في البصلة (متر)
    cord_to_brainstem_m: float
    #: أقلُّ مسافةٍ بين نقطتين تُحَسّان اثنتين (ملّيمتر) — Weinstein 1968
    two_point_mm: float
    #: نصيبُ الموضع من القشرة الحسية الأولية (تقريبُ خريطة Penfield)
    cortex_share: float


SITES: Final = {
    s.key: s
    for s in (
        BodySite("finger", "طرف الإصبع", 0.95, 0.25, 2.5, 0.12),
        BodySite("lip", "الشفة", 0.10, 0.0, 4.5, 0.10),
        BodySite("back", "الظهر", 0.08, 0.45, 40.0, 0.01),
        BodySite("foot", "باطن القدم", 1.25, 0.60, 20.0, 0.02),
        BodySite("screen", "شاشةُ الجوال (جلدُ زبير)", 0.95, 0.25, 2.5, 0.12),
    )
}

#: تأخيرُ المشبك الكيميائي نفسه (اندماجٌ وانتشارٌ وربط) — يُضاف إلى زمن السير
SYNAPTIC_MS: Final = 0.6

#: ما يصل الخليةَ من محطّتها السابقة كلِّها (ملّي سيمنز/سم²، انظر Circuit.connect). قِيس أن أضعافَها تُبقي المحطّاتِ تُطلق مئات
#: المث بعد انقطاع المُدخل (بوابةُ NMDA تبقى مفتوحة ~١٥٠ مث) وتُسوّي القويَّ بالضعيف — فلا يبقى في التردّد
#: شيءٌ من شدّة المنبّه. والسائقُ (العصب البصري إلى المهاد، والكُبيبة إلى خليتها التاجية) أقوى: قليلٌ يصله وكلُّه يُحسَب.
W_RELAY: Final = 1.2
W_DRIVER: Final = 1.0
W_THALAMOCORTICAL: Final = 0.6


def travel_ms(distance_m: float, speed_m_s: float) -> float:
    return distance_m / speed_m_s * 1000.0 + SYNAPTIC_MS


@dataclass(slots=True)
class Stage:
    key: str
    #: اسمُ المحطّة كما يُقال للأب
    name: str
    #: موضعُها التشريحي
    place: str
    population: Population
    incoming: Projection | None = None


@dataclass(slots=True)
class Route:
    """مسارٌ حسّيّ مبنيٌّ وجاهزٌ للتشغيل: أطرافُه ومركزُه، ومحطّاتُه بترتيبها، وما يُكتب عنه في التقرير.

    **الأطرافُ دائرةٌ والمركزُ دائرة**: المستقبِلاتُ وأليافُها لا يصلها من الدماغ شيءٌ في زمن التجربة (لا راجعَ من
    النخاع إلى نهاية العصب في الجلد)، فتُحسَب أولاً وتُسجَّل نبضاتُها، ثم تسير في محاورها إلى المركز بتأخيرها. وهذا
    مطابقٌ لحسابهما معاً حرفاً، ويُتيح للمركز أن يسكن حتى تصل أوّلُ نبضةٍ من ليفٍ بطيء بعد ثانية.
    """

    sense: str
    periphery: Circuit
    circuit: Circuit
    stages: list[Stage]
    notes: list[str] = field(default_factory=list)
    #: ما يُقرأ من المستقبِل نفسه بعد التشغيل (احتمالُ انفتاح قناة، تيّارُ الظلام…)
    probes: dict[str, Callable[[], float]] = field(default_factory=dict)
    receptors: object | None = None

    def stage(self, key: str) -> Stage:
        for stage in self.stages:
            if stage.key == key:
                return stage
        raise KeyError(key)

    def run(self, until_ms: float) -> Route:
        self.periphery.run(until_ms)
        for projection in self.circuit.projections:
            if projection.external:
                projection.preload()
        self.circuit.run(until_ms)
        return self

    def latency(self, key: str, start: float, end: float, bin_ms: float = 5.0) -> float | None:
        """متى استجابت المحطّة.

        إن كانت صامتةً قبل المنبّه فأوّلُ نبضةٍ بعده. وإن كانت تُطلق وحدها (الشبكية في الظلام وما يتبعها) فبكشف نقطة
        التغيّر (CUSUM): يُجمَع ما زاد من النبضات على المتوقَّع من إطلاقها العفوي نافذةً بعد نافذة، فإذا تجاوز المجموعُ
        ما لا يبلغه الضجيجُ عادةً فالاستجابةُ بدأت حيث بدأ التراكم. قِيس أن نافذةً أو نافذتين فوق حدٍّ ثابت تلتقط
        دفقاتِ V1 العفوية فتقول «صفر مث»، أو تُفوّت استجابةً حقيقيةً معتدلة (٢٥ نبضة/ث فوق ٥).
        """
        pop = self.stage(key).population
        if start <= 0 or pop.spikes_between(0.0, start) == 0:
            first = pop.first_spike(start)
            return None if first is None or first > end else first - start
        edges = np.arange(start, end + bin_ms, bin_ms)
        counts, _ = np.histogram([t for cell in pop.spike_times for t in cell], bins=edges)
        expected = pop.spikes_between(0.0, start) / (start / bin_ms)
        slack = 0.5 * math.sqrt(expected) + 0.5
        alarm = 4.0 + 3.0 * math.sqrt(expected)
        total = 0.0
        began = 0
        for k, count in enumerate(counts):
            total = max(0.0, total + count - expected - slack)
            if total == 0.0:
                began = k + 1
            elif total > alarm:
                return float(began * bin_ms)
        return None

    def timeline(self, start: float, end: float) -> list[dict[str, object]]:
        """لكل محطّة: متى استجابت بعد البدء، وعددُ النبضات، وكم خليةً تجنّدت، ومتوسّطُ التردّد."""
        rows: list[dict[str, object]] = []
        for stage in self.stages:
            pop = stage.population
            latency = self.latency(stage.key, start, end)
            first = None if latency is None else start + latency
            rows.append(
                {
                    "key": stage.key,
                    "name": stage.name,
                    "place": stage.place,
                    "first_ms": None if first is None or first > end else round(first - start, 1),
                    "spikes": pop.spikes_between(start, end),
                    "cells": pop.n,
                    "active": pop.active_cells(start, end),
                    "rate_hz": round(pop.rate_hz(start, end), 1),
                }
            )
        return rows


# ————— ما يُطبَّق من الصيدلة واليقظة على الدائرة —————


def _apply_central(
    circuit: Circuit, pharm: Pharmacology, thalamus: list[Population], cortex: list[Population]
) -> None:
    """أدويةُ الجهاز المركزي على كلِّ إسقاط: GABA-A (بروبوفول وبنزوديازيبين) وNMDA (كيتامين)."""
    gain, dwell, tonic = pharm.gaba_a()
    nmda = pharm.nmda_left()
    for projection in circuit.projections:
        if projection.transmitter is GABA:
            projection.modulation.gain["GABA-A"] = gain
            projection.modulation.dwell["GABA-A"] = dwell
        else:
            projection.modulation.gain["NMDA"] = nmda
    if tonic > 0:
        for pop in thalamus + cortex:
            circuit.tonics.append(Tonic(pop, "chloride", tonic))


def apply_arousal(thalamus: list[Population], arousal: float) -> None:
    """اليقظةُ من التكوين الشبكي: الأستيل كولين والنورأدرينالين يُغلقان تسرّبَ البوتاسيوم في خلايا المهاد فيرتفع
    جهدُها (−٦٢ في اليقظة)؛ وفي النوم والتخدير ينفتح التسرّبُ فينخفض جهدُها ويتحرّر تيّارُ T فتُطلق دفقات."""
    scale = 1.0 + 3.0 * (1.0 - min(max(arousal, 0.0), 1.0))
    for pop in thalamus:
        pop.set("k_leak_scale", scale)


def _thalamocortical(
    circuit: Circuit, relay: Population, cortex: Population, distance_m: float = 0.06
) -> Projection:
    return circuit.connect(
        "مهاد ← قشرة",
        relay,
        cortex,
        GLUTAMATE,
        W_THALAMOCORTICAL,
        delay_ms=travel_ms(distance_m, 15.0),
        pattern="random",
        density=0.5,
        release=0.5,
    )


def _cortical_inhibition(circuit: Circuit, cortex: Population, name: str) -> Population:
    """كوابحُ القشرة: تُثار بالمُدخل نفسه وتكبح الهرمية بعده بملّي ثوانٍ (كبحٌ تقدّميّ) — بها يُشحَذ الزمن."""
    basket = circuit.add(name, mb.INTERNEURON, 4)
    circuit.connect("هرمية ← كابح", cortex, basket, GLUTAMATE, 0.4, delay_ms=1.0, release=0.6)
    circuit.connect("كابح ← هرمية", basket, cortex, GABA, 0.6, delay_ms=1.0, release=0.7)
    return basket


def _local_anesthetic(pharm: Pharmacology, *fibers: Population) -> None:
    block = pharm.sodium_block()
    if block:
        for pop in fibers:
            pop.set("na_block", block)


# ————— اللمس: العمود الظهري والشريط الإنسي —————


def touch_route(
    indentation_um: Stimulus,
    site: str = "finger",
    pharm: Pharmacology | None = None,
    arousal: float = 1.0,
    seed: int = 0,
) -> Route:
    """طرفُ الإصبع ← ألياف Aβ ← (بلا مشبكٍ في النخاع) ← نواةُ العمود الظهري في البصلة ← الشريط الإنسي ← VPL
    في المهاد ← التلفيف خلف المركزي (S1)."""
    pharm = pharm or Pharmacology()
    where = SITES[site]
    skin = Circuit(seed)
    slow = skin.add("Aβ بطيءُ التكيّف (ميركل)", mb.SENSORY_AB, 12)
    fast = skin.add("Aβ سريعُ التكيّف (مايسنر)", mb.SENSORY_AB, 12)
    skin.build()
    _local_anesthetic(pharm, slow, fast)
    merkel = Mechanoreceptor(slow, indentation_um, adapting=False)
    meissner = Mechanoreceptor(fast, indentation_um, adapting=True)
    skin.drivers += [merkel, meissner]

    c = Circuit(seed + 1)
    nucleus = c.add("نواة العمود الظهري", mb.DORSAL_HORN, 8)
    vpl = c.add("المهاد VPL", mb.THALAMIC, 8)
    s1 = c.add("S1 الجداري", mb.PYRAMIDAL, 12)
    to_brainstem = where.to_cord_m + where.cord_to_brainstem_m
    column = travel_ms(to_brainstem, FIBERS["Aβ"].speed)
    up_slow = c.connect(
        "Aβ ← العمود الظهري",
        slow,
        nucleus,
        GLUTAMATE,
        W_RELAY,
        delay_ms=column,
        pattern="random",
        density=0.4,
    )
    c.connect(
        "Aβ ← العمود الظهري",
        fast,
        nucleus,
        GLUTAMATE,
        W_RELAY,
        delay_ms=column,
        pattern="random",
        density=0.4,
    )
    lemniscus = c.connect(
        "الشريط الإنسي",
        nucleus,
        vpl,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.12, 40.0),
        pattern="random",
        density=0.5,
        release=0.6,
    )
    cortex = _thalamocortical(c, vpl, s1)
    basket = _cortical_inhibition(c, s1, "كوابح S1")
    c.build()
    apply_arousal([vpl], arousal)
    _apply_central(c, pharm, [vpl], [s1, basket])
    route = Route(
        "لمس",
        skin,
        c,
        [
            Stage("skin", "نهاياتُ Aβ في الجلد (Piezo2، بطيئةُ التكيّف)", where.name, slow),
            Stage("skin_fast", "نهاياتُ Aβ السريعة (مايسنر)", where.name, fast),
            Stage(
                "brainstem",
                "نواةُ العمود الظهري (أوّلُ مشبك)",
                "البصلة السيسائية — جذع الدماغ",
                nucleus,
                up_slow,
            ),
            Stage("thalamus", "المهاد (VPL)", "المهاد", vpl, lemniscus),
            Stage("cortex", "القشرةُ الحسية الأولية S1", "التلفيف خلف المركزي — الفص الجداري", s1, cortex),
        ],
    )
    route.notes.append(
        f"المسافةُ إلى البصلة {to_brainstem:.2f} م بسرعة {FIBERS['Aβ'].speed:.0f} م/ث ({column:.0f} مث)، ولا مشبكَ في "
        "النخاع: ليفُ اللمس يصعد في العمود الظهري بلا توقّف."
    )
    route.receptors = (merkel, meissner)
    return route


# ————— الحرارة والألم: ألياف C والقرن الخلفي والسبيل الشوكي المهادي —————


def pain_route(
    celsius: Stimulus,
    capsaicin_um: Stimulus | None = None,
    site: str = "finger",
    pharm: Pharmacology | None = None,
    rubbing_um: Stimulus | None = None,
    arousal: float = 1.0,
    seed: int = 0,
) -> Route:
    """نهاياتُ C بقناة TRPV1 ← ليفٌ بطيء (١ م/ث) ← القرن الخلفي (غلوتامات + مادة P، وهنا يعمل المورفين)
    ← السبيل الشوكي المهادي ← المهاد ← S1 (أين وكم) والجزيرة (كم يؤلم).

    و`rubbing_um`: فركُ الموضع — أليافُ Aβ تُثير كوابحَ في القرن الخلفي فتُغلق «البوابة» (Melzack وWall 1965).
    """
    pharm = pharm or Pharmacology()
    where = SITES[site]
    skin = Circuit(seed)
    nociceptors = skin.add("نهاياتُ C (TRPV1)", mb.SENSORY_C, 12)
    rub = skin.add("Aβ من الموضع نفسه", mb.SENSORY_AB, 12) if rubbing_um is not None else None
    skin.build()
    _local_anesthetic(pharm, *([nociceptors] + ([rub] if rub is not None else [])))
    heat = HeatNociceptors(nociceptors, celsius, capsaicin_um or constant(0.0))
    skin.drivers.append(heat)
    if rub is not None and rubbing_um is not None:
        skin.drivers.append(Mechanoreceptor(rub, rubbing_um, adapting=False))

    c = Circuit(seed + 1)
    horn = c.add("خلايا الإسقاط في القرن الخلفي", mb.DORSAL_HORN, 6)
    gate = c.add("كوابحُ القرن الخلفي", mb.INTERNEURON, 4)
    vpl = c.add("المهاد", mb.THALAMIC, 6)
    s1 = c.add("S1 الجداري", mb.PYRAMIDAL, 8)
    insula = c.add("الجزيرة الخلفية", mb.PYRAMIDAL, 6)
    c_delay = travel_ms(where.to_cord_m, FIBERS["C"].speed)
    spinal = c.connect(
        "C ← القرن الخلفي",
        nociceptors,
        horn,
        GLUTAMATE,
        W_RELAY,
        delay_ms=c_delay,
        pattern="random",
        density=0.5,
        release=0.35,
        peptide=Peptide(),
    )
    c.connect("كابح ← خلية الإسقاط", gate, horn, GABA, 0.8, delay_ms=0.8, release=0.7)
    tract = c.connect(
        "السبيل الشوكي المهادي",
        horn,
        vpl,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.25, 15.0),
        pattern="random",
        density=0.5,
        release=0.6,
    )
    cortex = _thalamocortical(c, vpl, s1)
    affect = c.connect(
        "المهاد ← الجزيرة",
        vpl,
        insula,
        GLUTAMATE,
        W_THALAMOCORTICAL,
        delay_ms=travel_ms(0.07, 12.0),
        pattern="random",
        density=0.5,
        release=0.5,
    )
    basket = _cortical_inhibition(c, s1, "كوابح S1")
    if rub is not None:
        c.connect(
            "Aβ ← كوابح القرن الخلفي",
            rub,
            gate,
            GLUTAMATE,
            W_RELAY,
            delay_ms=travel_ms(where.to_cord_m, 50.0),
            pattern="random",
            density=0.5,
            release=0.6,
        )
    c.build()
    spinal.modulation.calcium = pharm.presynaptic_calcium()
    girk = pharm.girk()
    if girk:
        c.tonics.append(Tonic(horn, "potassium", girk))
    apply_arousal([vpl], arousal)
    _apply_central(c, pharm, [vpl], [s1, insula, basket])
    route = Route(
        "ألم",
        skin,
        c,
        [
            Stage("skin", "نهاياتُ C في الجلد (TRPV1)", where.name, nociceptors),
            Stage("horn", "القرنُ الخلفي للنخاع (أوّلُ مشبك)", "النخاع الشوكي — الصفيحة الأولى", horn, spinal),
            Stage("thalamus", "المهاد", "المهاد", vpl, tract),
            Stage("cortex", "القشرةُ الحسية الأولية S1 — أين ومتى", "التلفيف خلف المركزي", s1, cortex),
            Stage("insula", "الجزيرة — كم يؤلم", "الفص الجزيري", insula, affect),
        ],
    )
    route.probes["trpv1_open"] = lambda: heat.peak_open
    route.receptors = heat
    route.notes.append(
        f"ليفُ C يسير {FIBERS['C'].speed:.0f} م/ث: {where.to_cord_m:.2f} م إلى النخاع تأخذ {c_delay:.0f} مث."
    )
    return route


# ————— البصر: من الرودوبسين إلى V1 —————


class Retina:
    """المستقبِلاتُ الضوئية فالخلايا ثنائية القطب (ON، مستقبِل mGluR6 يقلب الإشارة) فالخلايا العُقدية.

    في الظلام تُفرز المستقبِلاتُ الغلوتامات فتُبقي ثنائيةَ القطب ON مكبوحة؛ والضوءُ يُوقف الإفراز فتُزيل ثنائيةُ
    القطب استقطابَها وتُثير الخليةَ العُقدية. و`pressure` تشوّهُ الشبكية بالضغط على العين: تُنشّط الخلايا العُقدية
    مباشرةً بقنواتٍ حسّاسةٍ للشدّ — **بلا ضوءٍ واحد**.
    """

    def __init__(
        self,
        ganglia: Population,
        photons_per_s: Stimulus,
        kind: PhotoreceptorKind = ROD,
        pressure: Stimulus | None = None,
    ) -> None:
        self.ganglia = ganglia
        self.photons = photons_per_s
        self.receptors = Photoreceptor(kind, 1)
        self.bipolar = -60.0
        self.pressure = pressure
        self._t = 0.0
        self._relief = 0.0
        self.min_current = 1.0
        self.min_voltage = float(self.receptors.v[0])

    def __call__(self, t: float) -> bool:
        drive = 1.0 / (1.0 + np.exp(-(self.bipolar + 45.0) / 4.0))
        g = 0.12 * drive
        pressing = self.pressure(t) if self.pressure is not None else 0.0
        if pressing > 0:
            g = g + 0.06 * pressing
        self.ganglia.tissue.g_cation[self.ganglia.slice] += g
        return True

    def advance(self, dt: float) -> None:
        t = self._t
        self.receptors.step(self.photons(t) / 1000.0, dt)
        release = float(self.receptors.glutamate()[0])
        # ON ثنائيةُ القطب: الغلوتامات يُغلق TRPM1 عبر mGluR6 — كلّما قلّ الإفراز زال استقطابُها
        self._relief = min(max(1.0 - release / GLUTAMATE_DARK, 0.0), 1.0)
        target = -60.0 + 25.0 * self._relief
        self.bipolar = target + (self.bipolar - target) * float(np.exp(-dt / 15.0))
        self.min_current = min(self.min_current, float(self.receptors.current[0]))
        self.min_voltage = min(self.min_voltage, float(self.receptors.v[0]))
        self._t = t + dt


#: ضجيجُ التيّار في الخلايا العُقدية (ميكرو أمبير/سم²): به تُطلق في الظلام إطلاقَها المستمرّ (المقيسُ ٥–٢٠ نبضة/ث)
GANGLION_NOISE: Final = 1.2


def vision_route(
    photons_per_s: Stimulus,
    kind: PhotoreceptorKind = ROD,
    pressure: Stimulus | None = None,
    pharm: Pharmacology | None = None,
    arousal: float = 1.0,
    seed: int = 0,
) -> Route:
    """الشبكية ← العصب البصري ← الجسم الركبي الجانبي (LGN) في المهاد ← الإشعاعُ البصري ← V1 في الفص القذالي."""
    pharm = pharm or Pharmacology()
    eye = Circuit(seed)
    ganglia = eye.add("الخلايا العُقدية", mb.GANGLION, 16, noise=GANGLION_NOISE)
    eye.build()
    retina = Retina(ganglia, photons_per_s, kind, pressure)
    eye.drivers.append(retina)

    c = Circuit(seed + 1)
    lgn = c.add("الجسم الركبي الجانبي LGN", mb.THALAMIC, 8)
    v1 = c.add("V1 القذالي", mb.PYRAMIDAL, 12)
    # كلُّ خليةٍ في الجسم الركبي يقودها خليةٌ عُقدية أو اثنتان (Usrey وReid) — لا تجميعٌ من كثيرات
    nerve = c.connect(
        "العصب البصري",
        ganglia,
        lgn,
        GLUTAMATE,
        W_DRIVER,
        delay_ms=travel_ms(0.07, 12.0),
        pattern="random",
        density=0.12,
        release=0.7,
    )
    radiation = c.connect(
        "الإشعاع البصري",
        lgn,
        v1,
        GLUTAMATE,
        W_THALAMOCORTICAL,
        delay_ms=travel_ms(0.10, 12.0),
        pattern="random",
        density=0.5,
        release=0.5,
    )
    basket = _cortical_inhibition(c, v1, "كوابح V1")
    c.build()
    apply_arousal([lgn], arousal)
    _apply_central(c, pharm, [lgn], [v1, basket])
    route = Route(
        "بصر",
        eye,
        c,
        [
            Stage("retina", "الخلايا العُقدية في الشبكية", "الشبكية — العين", ganglia),
            Stage("thalamus", "الجسم الركبي الجانبي", "المهاد", lgn, nerve),
            Stage("cortex", "القشرةُ البصرية الأولية V1", "الفص القذالي", v1, radiation),
        ],
    )
    route.probes["dark_current"] = lambda: retina.min_current
    route.probes["photoreceptor_mv"] = lambda: retina.min_voltage
    route.receptors = retina
    return route


# ————— السمع: الخلايا الشعرية حتى A1 —————


@dataclass(slots=True)
class Cochlea:
    """خلايا شعرية داخلية على مواضع القوقعة، كلٌّ يحرّك ليفَ عقدةٍ حلزونية: انفتاحُ قنوات MET يتبع موجةَ
    الصوت نصفَ دورة (فيُقفل الليفُ على طور النغمة تحت نحو ٤ كيلوهرتز)."""

    fibers: Population
    frequency_hz: float
    level_db: Stimulus
    places: np.ndarray = field(default_factory=lambda: np.linspace(0.1, 0.9, 16))
    last_open: float = 0.0

    def __call__(self, t: float) -> bool:
        level = self.level_db(t)
        if level <= 0:
            return False
        amplitude = basilar_deflection(self.frequency_hz, level, self.places)
        phase = math.sin(2 * math.pi * self.frequency_hz * t / 1000.0)
        # فوق ٤ كيلوهرتز لا يتبع غشاءُ الخلية الشعرية الموجة: يبقى المستمرُّ وحده (فقدانُ القفل الطوري)
        locked = 1.0 if self.frequency_hz < 4000 else 0.0
        deflection = amplitude * (locked * phase + (1 - locked) * 0.6)
        open_ = np.clip(hair_cell_open(deflection) - hair_cell_open(0.0), 0.0, None)
        self.last_open = max(self.last_open, float(open_.max()))
        # الخليةُ الشعرية لا تُطلق؛ يتبع جهدُها الموجة فتنفتح قنواتُ كالسيومها، والإفرازُ من مشبكها الشريطي يتبع الكالسيوم
        # بقوّةٍ أُسّية (تعاونُ مواقع الربط) — فيتركّز الإفرازُ عند قمّة الموجة، ومنه القفلُ الطوري
        self.fibers.tissue.g_cation[self.fibers.slice] += 12.0 * open_**3
        return True


def hearing_route(
    frequency_hz: float,
    level_db: Stimulus,
    pharm: Pharmacology | None = None,
    arousal: float = 1.0,
    seed: int = 0,
) -> Route:
    """القوقعة ← العصب السمعي ← النواة القوقعية ← (الزيتونة العلوية والأكيمة السفلية) ← الجسم الركبي الإنسي
    (MGN) في المهاد ← القشرة السمعية الأولية A1 في الفص الصدغي."""
    pharm = pharm or Pharmacology()
    ear = Circuit(seed)
    fibers = ear.add("ألياف العقدة الحلزونية", mb.AUDITORY, 16)
    ear.build()
    cochlea = Cochlea(fibers, frequency_hz, level_db)
    ear.drivers.append(cochlea)

    c = Circuit(seed + 1)
    nucleus = c.add("النواة القوقعية", mb.DORSAL_HORN, 8)
    colliculus = c.add("الأكيمة السفلية", mb.DORSAL_HORN, 8)
    mgn = c.add("الجسم الركبي الإنسي MGN", mb.THALAMIC, 8)
    a1 = c.add("A1 الصدغي", mb.PYRAMIDAL, 12)
    nerve = c.connect(
        "العصب السمعي",
        fibers,
        nucleus,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.025, 20.0),
        pattern="random",
        density=0.4,
        release=0.7,
    )
    olive = c.connect(
        "الزيتونة العلوية والشريط الجانبي",
        nucleus,
        colliculus,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.03, 15.0) + SYNAPTIC_MS,
        pattern="random",
        density=0.5,
        release=0.7,
    )
    up = c.connect(
        "ذراعُ الأكيمة السفلية",
        colliculus,
        mgn,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.02, 15.0),
        pattern="random",
        density=0.5,
        release=0.7,
    )
    cortex = _thalamocortical(c, mgn, a1, 0.05)
    basket = _cortical_inhibition(c, a1, "كوابح A1")
    c.build()
    apply_arousal([mgn], arousal)
    _apply_central(c, pharm, [mgn], [a1, basket])
    place = greenwood_place(frequency_hz)
    route = Route(
        "سمع",
        ear,
        c,
        [
            Stage("cochlea", "ألياف العصب السمعي", "القوقعة — الأذن الداخلية", fibers),
            Stage("brainstem", "النواة القوقعية", "جذع الدماغ", nucleus, nerve),
            Stage("midbrain", "الأكيمة السفلية", "الدماغ المتوسّط", colliculus, olive),
            Stage("thalamus", "الجسم الركبي الإنسي", "المهاد", mgn, up),
            Stage("cortex", "القشرةُ السمعية الأولية A1", "الفص الصدغي", a1, cortex),
        ],
    )
    route.notes.append(
        f"نغمةُ {frequency_hz:.0f} هرتز تهزّ الغشاءَ القاعدي في الموضع {place:.2f} من القمّة إلى القاعدة "
        f"(دالّة Greenwood: الموضعُ يقابل {greenwood_frequency(place):.0f} هرتز)."
    )
    route.probes["met_open"] = lambda: cochlea.last_open
    route.receptors = cochlea
    return route


# ————— الشمّ: بلا مهاد —————

OLFACTORY_SHOWN: Final = 24


@dataclass(slots=True)
class Nose:
    """أكثرُ أنواع المستقبِلات تنشّطاً (من ٤٠٠) يحرّك كلٌّ منها خليتَه الشمّية."""

    neurons: Population
    epithelium: Olfaction
    odor: Odor | None
    concentration: Stimulus
    types: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=int))
    current: np.ndarray = field(default_factory=lambda: np.zeros(0))
    peak: float = 0.0

    def __post_init__(self) -> None:
        occ = self.epithelium.bind(self.odor, 1.0)
        self.types = np.argsort(-occ)[: self.neurons.n]
        self.current = np.zeros(self.neurons.n)

    _bound: float = -1.0

    def __call__(self, t: float) -> bool:
        level = self.concentration(t)
        if level != self._bound:
            self.epithelium.bind(self.odor, level)
            self._bound = level
        self.neurons.tissue.g_cation[self.neurons.slice] += 0.3 * self.current
        return bool(self.current.max() > 1e-3 or level > 0)

    def advance(self, dt: float) -> None:
        self.current = self.epithelium.step(dt)[self.types]
        self.peak = max(self.peak, float(self.current.max()))


def smell_route(
    odor: Odor | None,
    concentration: Stimulus,
    pharm: Pharmacology | None = None,
    seed: int = 0,
) -> Route:
    """الخلايا الشمّية ← البصلة الشمّية (الكُبيبات والخلايا التاجية) ← السبيلُ الشمّي الجانبي ← القشرة الكمّثرية،
    واللوزة القشرية، والقشرة الشمّية الداخلية (باب الحُصين) — **كلُّها مباشرة، لا مهاد قبلها**."""
    pharm = pharm or Pharmacology()
    nose_circuit = Circuit(seed)
    receptors = nose_circuit.add("الخلايا الشمّية", mb.OLFACTORY, OLFACTORY_SHOWN)
    nose_circuit.build()
    nose = Nose(receptors, Olfaction(), odor, concentration)
    nose_circuit.drivers.append(nose)

    c = Circuit(seed + 1)
    mitral = c.add("الخلايا التاجية (البصلة الشمّية)", mb.DORSAL_HORN, OLFACTORY_SHOWN)
    piriform = c.add("القشرة الكمّثرية", mb.PYRAMIDAL, 12)
    amygdala = c.add("اللوزة القشرية", mb.PYRAMIDAL, 8)
    entorhinal = c.add("القشرة الشمّية الداخلية (باب الحُصين)", mb.PYRAMIDAL, 8)
    # آلافُ الخلايا الشمّية من النوع نفسه تتلاقى في كُبيبةٍ واحدة: الخليةُ هنا تمثّل نوعَها كلَّه، فمشبكُها سائق
    glomeruli = c.connect(
        "الكُبيبات",
        receptors,
        mitral,
        GLUTAMATE,
        W_DRIVER,
        delay_ms=travel_ms(0.02, 0.5),
        pattern="one",
        release=0.7,
    )
    tract = c.connect(
        "السبيل الشمّي الجانبي",
        mitral,
        piriform,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.05, 5.0),
        pattern="random",
        density=0.3,
    )
    to_amygdala = c.connect(
        "البصلة ← اللوزة",
        mitral,
        amygdala,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.06, 5.0),
        pattern="random",
        density=0.3,
    )
    to_hippocampus = c.connect(
        "البصلة ← باب الحُصين",
        mitral,
        entorhinal,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.07, 5.0),
        pattern="random",
        density=0.3,
    )
    basket = _cortical_inhibition(c, piriform, "كوابح الكمّثرية")
    c.build()
    _apply_central(c, pharm, [], [piriform, amygdala, entorhinal, basket])
    route = Route(
        "شمّ",
        nose_circuit,
        c,
        [
            Stage("receptors", "الخلايا الشمّية (٤٠٠ نوع مستقبِل)", "سقفُ الأنف", receptors),
            Stage("bulb", "البصلةُ الشمّية", "فوق الصفيحة الغربالية", mitral, glomeruli),
            Stage("cortex", "القشرة الكمّثرية", "الفص الصدغي الأمامي", piriform, tract),
            Stage("amygdala", "اللوزة — بلا مهاد", "الفص الصدغي الإنسي", amygdala, to_amygdala),
            Stage("hippocampus", "باب الحُصين — بلا مهاد", "الفص الصدغي الإنسي", entorhinal, to_hippocampus),
        ],
    )
    route.probes["peak_current"] = lambda: nose.peak
    route.receptors = nose
    return route


# ————— الذوق —————


@dataclass(slots=True)
class Tongue:
    afferents: Population
    taste: Taste
    concentration_mm: Stimulus
    drive: float = 0.0

    def __call__(self, t: float) -> bool:
        self.afferents.tissue.g_cation[self.afferents.slice] += 0.08 * self.drive
        return bool(self.concentration_mm(t) > 0 or self.drive > 1e-3)

    def advance_to(self, t: float, dt: float) -> None:
        target = taste_drive(self.taste, self.concentration_mm(t))
        # سلسلةُ PLCβ2 وIP3 والكالسيوم وTRPM5 تأخذ عشرات المث
        self.drive += (target - self.drive) * min(1.0, dt / 40.0)


@dataclass(slots=True)
class _Clocked:
    """يُعطي سائقاً يحتاج الزمنَ في `advance` ما يحتاجه."""

    tongue: Tongue
    t: float = 0.0

    def __call__(self, t: float) -> bool:
        self.t = t
        return self.tongue(t)

    def advance(self, dt: float) -> None:
        self.tongue.advance_to(self.t, dt)


def taste_route(
    taste: Taste,
    concentration_mm: Stimulus,
    pharm: Pharmacology | None = None,
    arousal: float = 1.0,
    seed: int = 0,
) -> Route:
    """خلايا الذوق ← الحبل الطبلي ← نواة السبيل المنفرد (NTS) في جذع الدماغ ← VPM في المهاد ← القشرة الذوقية في الجزيرة."""
    pharm = pharm or Pharmacology()
    mouth = Circuit(seed)
    afferents = mouth.add(f"ألياف الذوق ({taste.quality})", mb.SENSORY_AB, 8)
    mouth.build()
    tongue = Tongue(afferents, taste, concentration_mm)
    mouth.drivers.append(_Clocked(tongue))

    c = Circuit(seed + 1)
    nts = c.add("نواة السبيل المنفرد", mb.DORSAL_HORN, 8)
    vpm = c.add("المهاد VPM", mb.THALAMIC, 6)
    gustatory = c.add("القشرة الذوقية — الجزيرة", mb.PYRAMIDAL, 10)
    nerve = c.connect(
        "الحبل الطبلي",
        afferents,
        nts,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.12, 15.0),
        pattern="random",
        density=0.5,
        release=0.6,
    )
    up = c.connect(
        "NTS ← المهاد",
        nts,
        vpm,
        GLUTAMATE,
        W_RELAY,
        delay_ms=travel_ms(0.08, 15.0),
        pattern="random",
        density=0.5,
        release=0.6,
    )
    cortex = _thalamocortical(c, vpm, gustatory, 0.05)
    c.build()
    apply_arousal([vpm], arousal)
    _apply_central(c, pharm, [vpm], [gustatory])
    return Route(
        "ذوق",
        mouth,
        c,
        [
            Stage("tongue", f"ألياف الذوق — {taste.mechanism}", "اللسان", afferents),
            Stage("brainstem", "نواة السبيل المنفرد", "جذع الدماغ", nts, nerve),
            Stage("thalamus", "المهاد (VPM)", "المهاد", vpm, up),
            Stage("cortex", "القشرة الذوقية", "الفص الجزيري", gustatory, cortex),
        ],
    )


# ————— أمانةُ المهاد: نمطٌ متواصل أم دفقي —————


@dataclass(frozen=True, slots=True)
class Fidelity:
    #: ارتباطُ ما يخرج من المهاد بما يدخله في نوافذ ١٠ مث — كم يحمل من المحتوى
    correlation: float
    #: نسبةُ النبضات الخارجة في دفقات (فاصلٌ أقلّ من ٥ مث) — بصمةُ تيّار T حين ينخفض الجهد
    burst_fraction: float
    resting_mv: float


def thalamic_fidelity(arousal: float, seed: int = 0, ms: float = 800.0) -> Fidelity:
    """يقيس على خلايا المهاد نفسها كم تنقل من مُدخلٍ متغيّر بحسب اليقظة: مُدخلٌ يتبدّل تردّدُه كل ٥٠ مث (صمت أو
    ٢٠ أو ٦٠ هرتز)، ثم يُقارَن ما خرج بما دخل. في اليقظة يتبعه، وفي النوم والتخدير يُطلق دفقاتٍ لا تتبعه."""
    c = Circuit(seed)
    source = c.add("مُدخلٌ حسّيّ", mb.SENSORY_AB, 16)
    relay = c.add("المهاد", mb.THALAMIC, 8)
    c.connect("مُدخل ← مهاد", source, relay, GLUTAMATE, W_RELAY, delay_ms=1.0, pattern="random", density=0.5)
    c.build()
    apply_arousal([relay], arousal)
    rng = np.random.default_rng(seed + 5)
    windows = int(ms // 50)
    rates = rng.choice([0.0, 20.0, 60.0], size=windows)
    steps = int(ms / mb.DT) + 2
    width = round(1.0 / mb.DT)  # نبضةُ تيّارٍ عرضها ملّي ثانية واحدة تُطلق نبضةً واحدة
    pulses = np.zeros((steps, source.n), dtype=bool)
    for w, rate in enumerate(rates):
        for cell in range(source.n):
            for t in rng.uniform(w * 50.0, (w + 1) * 50.0, rng.poisson(rate * 0.05)):
                k = int(t / mb.DT)
                pulses[k : k + width, cell] = True

    def drive(t: float) -> bool:
        row = pulses[min(int(t / mb.DT + 0.5), steps - 1)]
        c.tissue.current[source.slice] += 30.0 * row
        return True

    c.drivers.append(drive)
    # الراحةُ قبل أيّ مُدخل: يُترَك المهادُ يستقرّ على جهده الجديد أولاً
    rest_probe = Circuit(seed)
    lone = rest_probe.add("مهاد", mb.THALAMIC, 1)
    rest_probe.build()
    apply_arousal([lone], arousal)
    rest_probe.run(300.0)
    c.run(ms)
    edges = np.arange(0.0, ms + 10.0, 10.0)
    inp, _ = np.histogram([t for cell in source.spike_times for t in cell], bins=edges)
    out_times = [t for cell in relay.spike_times for t in cell]
    out, _ = np.histogram(out_times, bins=edges)
    corr = float(np.corrcoef(inp, out)[0, 1]) if out.std() > 0 and inp.std() > 0 else 0.0
    bursts = 0
    total = 0
    for cell in relay.spike_times:
        total += len(cell)
        bursts += sum(1 for a, b in itertools.pairwise(cell) if b - a < 5.0)
    return Fidelity(max(corr, 0.0), bursts / total if total else 0.0, float(lone.v[0]))


__all__ = [
    "CONE",
    "FIBERS",
    "ROD",
    "SITES",
    "Fidelity",
    "Route",
    "Stage",
    "apply_arousal",
    "hearing_route",
    "pain_route",
    "smell_route",
    "taste_route",
    "thalamic_fidelity",
    "touch_route",
    "vision_route",
]
