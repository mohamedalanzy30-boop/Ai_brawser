"""————— التجارب: كلُّ جملةٍ في الشرح تُشغَّل وتُقاس —————

لكل ادّعاءٍ في نصّ «الإحساس والإدراك والشعور» تجربةٌ هنا تُشغّل المحاكاةَ وتقرأ نتيجتَها — لا جملةٌ مكتوبة. فإن قيل
«الفلفلُ يُرسل الإشارةَ نفسَها» فلأن ليفَ الألم أطلق بالكابسيسين على ٣٤ درجة قريباً ممّا أطلق بحرارة ٤٨، وإن قيل
«المورفين يخنق الألمَ قبل أن يصعد» فلأن الليفَ في الجلد أطلق كما هو وسقط ما مرّ من القرن الخلفي.

كلُّ تجربةٍ دالّةٌ تعيد `Report`، والأرقامُ في `numbers` يحرسها `tests/test_nervous.py`. والتجاربُ لا تمسّ حالَ زبير:
تبني دوائرها من جديد في كل مرّة (البذرةُ ثابتة فتُعيد النتيجةَ نفسها).
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from . import consciousness as cs
from . import feeling as fl
from . import membrane as mb
from . import perception as pc

# الطبقاتُ والأسماءُ في الفهرس الخفيف (`catalogue.py`) — تُعرَض البطاقةُ بلا تحميل هذا الملف
from .catalogue import AWARENESS, EMOTION, ENTRIES, PERCEPTION, SENSATION
from .drugs import DRUGS, Pharmacology
from .pathway import (
    FIBERS,
    SITES,
    Route,
    hearing_route,
    pain_route,
    smell_route,
    taste_route,
    thalamic_fidelity,
    touch_route,
    vision_route,
)
from .report import Chart, Grid, Report, Series, Step, sci
from .transduction import (
    CONE,
    ODORS,
    OLFACTORY_TYPES,
    ROD,
    TASTES,
    Olfaction,
    Photoreceptor,
    cone_catch,
    constant,
    ct_rate,
    greenwood_place,
    pulse,
    trpv1_open,
)


def _ms(x: float | None) -> str:
    return "لم يصل" if x is None else f"{x:.0f} مث"


def _route_steps(route: Route, start: float, end: float) -> list[Step]:
    steps = []
    for row in route.timeline(start, end):
        first = row["first_ms"]
        if first is None and row["spikes"]:
            text = f"{row['name']}: أطلقت {row['rate_hz']} نبضة/ث للخلية دون أن تتميّز استجابتُها عن إطلاقها العفوي"
        elif first is None:
            text = f"{row['name']}: لم يُطلق شيء"
        else:
            text = f"{row['name']}: أطلقت {row['active']} من {row['cells']} خلايا، بمتوسّط {row['rate_hz']} نبضة/ث للخلية"
        steps.append(Step(str(row["place"]), text, None if first is None else float(first)))  # type: ignore[arg-type]
    return steps


def _trace(route: Route, key: str, cell: int = 0, label: str | None = None) -> mb.Trace:
    stage = route.stage(key)
    return stage.population.tissue.watch(stage.population, cell, label or stage.name, every=0.1)


def _series(trace: mb.Trace, start: float = 0.0, label: str | None = None) -> Series:
    return Series(label or trace.label, [t - start for t in trace.times], list(trace.volts))


def _membrane_chart(title: str, series: list[Series]) -> Chart:
    return Chart(title, "مث", "ملّي فولت", series, marks=[(-70.0, "الراحة −٧٠"), (0.0, "صفر")])


def _first_spike_shape(trace: mb.Trace) -> tuple[float, float, float]:
    """(جهدُ الراحة قبل أوّل نبضة، العتبة، القمّة).

    والعتبةُ بداية الصعود: آخرُ نقطةٍ قبل القمّة كان الصعودُ فيها دون ١٠ ملّي فولت/مث — من هناك تغلب قنواتُ الصوديوم
    على كلّ ما سواها. وقِيس أن «أوّلَ» نقطةٍ يتجاوزه فيها تلتقط تيّارَ المستقبِل نفسه حين يكون قوياً (فتقول −٧٠)، وأن
    أقصى تسارعٍ للجهد (طريقة Sekerli) يتذبذب بين −٢٠ و−٣٥ بهذه الدقّة الزمنية.
    """
    v = np.asarray(trace.volts)
    t = np.asarray(trace.times)
    if v.size < 5 or v.max() < 0:
        return float(v[0]) if v.size else -70.0, math.nan, float(v.max()) if v.size else -70.0
    peak_i = int(np.argmax(v > 0))
    slope = np.diff(v[: peak_i + 1]) / np.diff(t[: peak_i + 1])
    calm = np.flatnonzero(slope < 10.0)
    threshold = float(v[calm[-1] + 1]) if calm.size else float(v[0])
    return float(v[0]), threshold, float(v[peak_i : peak_i + 40].max())


def threshold_of(kind: mb.NeuronKind) -> float:
    """العتبةُ كما تُقاس في المختبر: تيّارٌ يصعد ببطء (٠٫٠٥ ميكرو أمبير/سم² كلَّ مث) حتى أوّل نبضة، ثم بدايةُ صعودها."""
    tissue = mb.Tissue(jitter_mv=0.0)
    cell = tissue.add("خلية", kind, 1)
    tissue.build()
    trace = tissue.watch(cell, 0, every=mb.DT)
    stop = None
    while tissue.t < 800.0 and (stop is None or tissue.t < stop):
        tissue.clear_inputs()
        tissue.current[:] = 0.05 * tissue.t
        tissue.step()
        if stop is None and cell.spike_times[0]:
            stop = tissue.t + 2.0
    return _first_spike_shape(trace)[1]


# ————— ١. الإحساس —————


def touch(seed: int = 0) -> Report:
    """لمسةٌ خفيفة ولمسةٌ قوية على طرف الإصبع: ترميزُ الشدّة بالتردّد والتجنيد، والنبضةُ كلٌّ أو لا شيء."""
    light = touch_route(pulse(20.0, 220.0, 30.0, ramp=5.0), seed=seed)
    firm = touch_route(pulse(20.0, 220.0, 300.0, ramp=5.0), seed=seed)
    tl = _trace(light, "skin", 0, "خفيفة (٣٠ ميكرومتر)")
    tf = _trace(firm, "skin", 0, "قوية (٣٠٠ ميكرومتر)")
    ts1 = _trace(firm, "cortex", 0, "خليةٌ في S1")
    light.run(260.0)
    firm.run(260.0)
    skin_l, skin_f = light.stage("skin").population, firm.stage("skin").population
    rate_l, rate_f = skin_l.rate_hz(20, 220), skin_f.rate_hz(20, 220)
    act_l, act_f = skin_l.active_cells(20, 220), skin_f.active_cells(20, 220)
    rest, _, peak_f = _first_spike_shape(tf)
    _, _, peak_l = _first_spike_shape(tl)
    threshold = threshold_of(mb.SENSORY_AB)
    spikes = sum(len(c) for c in skin_f.spike_times)
    na_per_spike = skin_f.sodium_ions() * skin_f.n / max(spikes, 1)
    s1 = firm.stage("cortex").population.first_spike(20.0)
    where = SITES["finger"]
    report = Report(
        "touch",
        "لمسةٌ على طرف الإصبع",
        SENSATION,
        "كيف يتحوّل الضغطُ إلى كهرباء، وكيف يعرف الدماغُ اللمسةَ القويّة من الخفيفة والنبضةُ لا تكبر؟",
        steps=[
            Step(where.name, "الضغطُ يشدّ الغشاءَ فتنفتح قنوات Piezo2 ويدخل الصوديوم والكالسيوم", 0.0),
            *_route_steps(firm, 20.0, 260.0),
        ],
        findings=[
            f"الراحة {rest:.0f} ملّي فولت تحفظها المضخّة (تُخرج ٣ صوديوم وتُدخل ٢ بوتاسيوم بجزيء ATP)، والعتبة "
            f"{threshold:.0f}، والقمّة +{peak_f:.0f}.",
            f"كلٌّ أو لا شيء: قمّةُ النبضة في اللمسة الخفيفة +{peak_l:.0f} وفي القوية +{peak_f:.0f} — لا تكبر بكبر الضغط.",
            f"الشدّةُ بالتردّد: ليفُ ميركل أطلق {rate_l:.0f} نبضة/ث في الخفيفة و{rate_f:.0f} في القوية.",
            f"والشدّةُ بالتجنيد: تجنّد {act_l} من ١٢ ليفاً في الخفيفة و{act_f} في القوية.",
            f"كلُّ نبضةٍ أدخلت نحو {sci(na_per_spike)} أيون صوديوم إلى ملّيمترٍ من الليف، تُخرجها المضخّةُ بنحو {sci(na_per_spike / 3)} جزيء ATP.",
            f"وصلت القشرةَ بعد {_ms(None if s1 is None else s1 - 20.0)}: {where.to_cord_m + where.cord_to_brainstem_m:.2f} م "
            f"بسرعة {FIBERS['Aβ'].speed:.0f} م/ث ثم ثلاثة مشابك.",
        ],
        charts=[
            _membrane_chart("جهدُ ليف Aβ في الجلد", [_series(tl), _series(tf)]),
            _membrane_chart("خليةٌ في القشرة الحسية S1", [_series(ts1)]),
        ],
        limits="الإصبعُ هنا ٢٤ ليفاً و٨ خلايا في كلّ محطّة؛ في الإنسان آلافٌ. والأرقامُ رتبٌ لا قياسُ شخصٍ بعينه.",
        numbers={
            "rest_mv": rest,
            "threshold_mv": threshold,
            "peak_light": peak_l,
            "peak_firm": peak_f,
            "rate_light": rate_l,
            "rate_firm": rate_f,
            "active_light": act_l,
            "active_firm": act_f,
            "cortex_ms": -1.0 if s1 is None else s1 - 20.0,
            "sodium_per_spike": na_per_spike,
        },
    )
    return report


_HEAT: dict[int, Route] = {}


def _heat48(seed: int) -> Route:
    """حرارةُ ٤٨ درجة على الإصبع بلا شيء — مرجعٌ تقارن به تجاربُ الفلفل والمورفين والفرك (تُحسَب مرّةً لكل بذرة)."""
    if seed not in _HEAT:
        _HEAT[seed] = pain_route(pulse(20.0, 420.0, 48.0, base=33.0, ramp=30.0), seed=seed).run(1500.0)
    return _HEAT[seed]


def _pain_numbers(route: Route, start: float, end: float) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in route.timeline(start, end):
        out[f"{row['key']}_hz"] = float(row["rate_hz"])  # type: ignore[arg-type]
        out[f"{row['key']}_ms"] = -1.0 if row["first_ms"] is None else float(row["first_ms"])  # type: ignore[arg-type]
    return out


def heat(celsius: float = 48.0, seed: int = 0) -> Report:
    """حرارةٌ على الإصبع: TRPV1 فوق ٤٣، وليفُ C البطيء، والألمُ الثاني بعد نحو ثانية."""
    hot = pain_route(pulse(20.0, 420.0, celsius, base=33.0, ramp=30.0), seed=seed)
    tskin = _trace(hot, "skin", 0, f"ليف C عند {celsius:.0f} درجة")
    hot.run(1500.0)
    touch_ref = touch_route(pulse(20.0, 120.0, 300.0, ramp=5.0), seed=seed).run(120.0)
    touch_ms = touch_ref.stage("cortex").population.first_spike(20.0)
    numbers = _pain_numbers(hot, 20.0, 1500.0)
    curve = [(t, trpv1_open(t)) for t in (37.0, 41.0, 43.0, 45.0, 48.0, 52.0)]
    numbers["trpv1_43"] = trpv1_open(43.0)
    numbers["trpv1_37"] = trpv1_open(37.0)
    numbers["touch_cortex_ms"] = -1.0 if touch_ms is None else touch_ms - 20.0
    return Report(
        "heat",
        f"حرارةُ {celsius:.0f} درجة على طرف الإصبع",
        SENSATION,
        "لماذا يحسّ من لمس قِدراً ساخنة بالحرقة بعد أن يسحب يده؟",
        steps=[
            Step(
                "طرف الإصبع",
                f"TRPV1 ينفتح باحتمال {trpv1_open(celsius):.2f} عند {celsius:.0f} درجة (١٢٪ عند ٤٣، و٢٪ عند ٣٧)",
                0.0,
            ),
            *_route_steps(hot, 20.0, 1500.0),
        ],
        findings=[
            "احتمالُ انفتاح TRPV1 بالحرارة: "
            + "، ".join(f"{t:.0f}° ← {p:.2f}" for t, p in curve)
            + " — حادٌّ فوق ٤٣.",
            f"ليفُ C يسير {FIBERS['C'].speed:.0f} م/ث فوصل النخاعَ بعد {numbers['horn_ms']:.0f} مث، والقشرةَ بعد "
            f"{numbers['cortex_ms']:.0f} مث — واللمسةُ من الموضع نفسه وصلت القشرةَ بعد {numbers['touch_cortex_ms']:.0f} مث.",
            f"الجزيرةُ (كم يؤلم) أطلقت {numbers['insula_hz']:.0f} نبضة/ث، وS1 (أين ومتى) {numbers['cortex_hz']:.0f}.",
        ],
        charts=[_membrane_chart("جهدُ ليف C في الجلد", [_series(tskin)])],
        limits="ليفُ Aδ (الألمُ الأوّل الحادّ) غائبٌ هنا؛ وتحسّسُ TRPV1 بالحرارة المتكرّرة وتعطّلُه بالكابسيسين الطويل غيرُ محاكَيين.",
        numbers=numbers,
    )


def capsaicin(seed: int = 0) -> Report:
    """فلفلٌ حارّ على جلدٍ حرارتُه ٣٤: لا حرارةَ ترتفع، والإشارةُ هي إشارةُ الحرارة."""
    pepper = pain_route(constant(34.0), capsaicin_um=pulse(20.0, 420.0, 3.0), seed=seed).run(1500.0)
    hot = _heat48(seed)
    p_n = _pain_numbers(pepper, 20.0, 1500.0)
    h_n = _pain_numbers(hot, 20.0, 1500.0)
    numbers = {f"pepper_{k}": v for k, v in p_n.items()} | {f"heat_{k}": v for k, v in h_n.items()}
    numbers["trpv1_pepper"] = trpv1_open(34.0, 3.0)
    numbers["trpv1_heat"] = trpv1_open(48.0)
    return Report(
        "capsaicin",
        "فلفلٌ حارّ (كابسيسين ٣ ميكرو مول)",
        SENSATION,
        "لماذا يُحرق الفلفلُ ولا يرفع حرارةَ الفم؟",
        steps=[
            Step(
                "الجلد/الفم", "الكابسيسين يرتبط بموضعٍ في TRPV1 يثبّت حالَه المفتوحة — والحرارةُ ٣٤ لم تتغيّر", 0.0
            ),
            *_route_steps(pepper, 20.0, 1500.0),
        ],
        findings=[
            f"احتمالُ انفتاح TRPV1: بالكابسيسين على ٣٤ درجة {numbers['trpv1_pepper']:.2f}، وبحرارة ٤٨ بلا كابسيسين {numbers['trpv1_heat']:.2f}.",
            f"ليفُ C أطلق {p_n['skin_hz']:.1f} نبضة/ث بالفلفل و{h_n['skin_hz']:.1f} بالحرارة، والجزيرةُ "
            f"{p_n['insula_hz']:.0f} و{h_n['insula_hz']:.0f} — الدماغُ يتلقّى الإشارةَ نفسَها من الليف نفسه.",
            "والعصبُ لا يعرف إلا أن يقول «حرارة»: هذا هو «الخطّ الموسوم» — نوعُ الإحساس يُعرَف بالمكان الذي يصل إليه العصب.",
        ],
        limits="التركيزُ ٣ ميكرو مول عند النهايات تقديرٌ لفلفلٍ حارّ؛ والفمُ (العصب الثلاثي التوائم) هنا إصبعٌ في المسافة.",
        numbers=numbers,
    )


def lidocaine(seed: int = 0) -> Report:
    pharm = Pharmacology.given("lidocaine")
    numb = touch_route(pulse(20.0, 220.0, 300.0, ramp=5.0), pharm=pharm, seed=seed)
    trace = _trace(numb, "skin", 0, "الليفُ بعد الحقن")
    numb.run(260.0)
    normal = touch_route(pulse(20.0, 220.0, 300.0, ramp=5.0), seed=seed)
    tnorm = _trace(normal, "skin", 0, "الليفُ بلا حقن")
    normal.run(260.0)
    block = pharm.sodium_block()
    spikes = sum(
        numb.stage(k).population.spikes_between(0, 260)
        for k in ("skin", "skin_fast", "brainstem", "thalamus", "cortex")
    )
    return Report(
        "lidocaine",
        "حقنةُ ليدوكائين ثم ضغطٌ على الموضع",
        SENSATION,
        "كيف يمنع المخدِّرُ الموضعيُّ الإحساسَ قبل أن يبدأ؟",
        steps=[
            Step(
                "الجلد المحقون",
                f"ليدوكائين {DRUGS['lidocaine'].dose_um / 1000:.0f} ملّي مول يسدّ {block * 100:.0f}٪ من قنوات الصوديوم",
                None,
            ),
            Step(
                "نهاياتُ Aβ",
                "Piezo2 ما زال ينفتح والغشاءُ يرتفع قليلاً — لكن لا قنواتِ صوديومٍ تكفي لجهد فعل",
                0.0,
            ),
            *_route_steps(numb, 20.0, 260.0),
        ],
        findings=[
            f"سُدّت {block * 100:.1f}٪ من قنوات الصوديوم، فلم تتولّد نبضةٌ واحدة في المسار كلِّه ({spikes} نبضة).",
            "المستقبِلُ نفسُه يعمل (الضغطُ يزيل الاستقطاب قليلاً)؛ الذي غاب هو جهدُ الفعل — فلا شيءَ يُرسَل إلى الدماغ أصلاً.",
        ],
        charts=[_membrane_chart("جهدُ ليف اللمس", [_series(tnorm), _series(trace)])],
        limits="الليدوكائينُ هنا يسدّ القنوات ساكناً؛ وسدُّه المعتمدُ على الاستعمال (يسدّ أكثر ما ينفتح أكثر) غيرُ محاكى.",
        numbers={"sodium_block": block, "spikes": float(spikes)},
    )


def morphine(seed: int = 0) -> Report:
    pharm = Pharmacology.given("morphine")
    before = _heat48(seed)
    after = pain_route(pulse(20.0, 420.0, 48.0, base=33.0, ramp=30.0), pharm=pharm, seed=seed).run(1500.0)
    b, a = _pain_numbers(before, 20.0, 1500.0), _pain_numbers(after, 20.0, 1500.0)
    pb = before.stage("horn").incoming
    pa = after.stage("horn").incoming
    assert pb is not None and pa is not None
    numbers = {f"before_{k}": v for k, v in b.items()} | {f"after_{k}": v for k, v in a.items()}
    numbers["release_before"] = pb.mean_release_probability()
    numbers["release_after"] = pa.mean_release_probability()
    numbers["substance_p_before"] = pb.peptide.released if pb.peptide else 0.0
    numbers["substance_p_after"] = pa.peptide.released if pa.peptide else 0.0
    numbers["mu"] = pharm.mu_activation()
    drop = lambda k: 100.0 * (1.0 - a[k] / b[k]) if b[k] else 0.0  # noqa: E731
    return Report(
        "morphine",
        "مورفين ثم حرارةُ ٤٨ درجة",
        SENSATION,
        "أين يُخنَق الألم؟",
        steps=[
            Step(
                "القرن الخلفي للنخاع",
                f"المورفين يُنشّط {numbers['mu'] * 100:.0f}٪ من مستقبِلات μ: قبل المشبك يُنقص تيّارَ الكالسيوم، وبعده يفتح قنوات GIRK",
            ),
            *_route_steps(after, 20.0, 1500.0),
        ],
        findings=[
            f"الليفُ في الجلد لم يتغيّر: {b['skin_hz']:.1f} نبضة/ث قبل المورفين و{a['skin_hz']:.1f} بعده — الحرارةُ تُحَسّ عند المستقبِل كما هي.",
            f"احتمالُ إفراز الحويصلة من نهاية الليف هبط من {numbers['release_before']:.2f} إلى {numbers['release_after']:.2f} "
            "(قانونُ القوّة الرابعة: كالسيومٌ أقلّ قليلاً ← إفرازٌ أقلّ كثيراً).",
            f"المادة P: {numbers['substance_p_before']:.1f} حويصلةً كثيفة قبل و{numbers['substance_p_after']:.1f} بعد.",
            f"خلايا الإسقاط في القرن الخلفي هبطت {drop('horn_hz'):.0f}٪، والجزيرةُ (كم يؤلم) {drop('insula_hz'):.0f}٪ — يُخنَق قبل أن يصعد.",
        ],
        limits="جرعةُ موضع الأثر تقديرٌ لجرعةٍ مسكّنة؛ وأثرُ المورفين في جذع الدماغ (التنفّس) وفي الدماغ (النشوة) غيرُ محاكى.",
        numbers=numbers,
    )


def rubbing(seed: int = 0) -> Report:
    alone = _heat48(seed)
    rubbed = pain_route(
        pulse(20.0, 420.0, 48.0, base=33.0, ramp=30.0),
        rubbing_um=pulse(20.0, 1500.0, 200.0, ramp=5.0),
        seed=seed,
    ).run(1500.0)
    a, r = _pain_numbers(alone, 20.0, 1500.0), _pain_numbers(rubbed, 20.0, 1500.0)
    return Report(
        "rubbing",
        "فركُ موضع الألم",
        SENSATION,
        "لماذا يخفّف فركُ اليد المضروبة ألمَها؟",
        steps=[
            Step(
                "القرن الخلفي",
                "أليافُ اللمس Aβ تُثير خلايا كابحة (GABA) تكبح خليةَ الإسقاط نفسَها التي تحمل الألم — «البوابة»",
            ),
            *_route_steps(rubbed, 20.0, 1500.0),
        ],
        findings=[
            f"خلايا الإسقاط: {a['horn_hz']:.1f} نبضة/ث بلا فرك و{r['horn_hz']:.1f} مع الفرك.",
            f"الجزيرة: {a['insula_hz']:.1f} ← {r['insula_hz']:.1f}.",
            "ألياف اللمس أسرعُ من ألياف الألم بخمسين مرّة، فالبوابةُ تُغلَق قبل أن يصل الألم (Melzack وWall 1965).",
        ],
        numbers={f"alone_{k}": v for k, v in a.items()} | {f"rubbed_{k}": v for k, v in r.items()},
    )


def _photoreceptor_curve(
    kind, photons: float, ms: float = 600.0
) -> tuple[list[float], list[float], list[float]]:
    pr = Photoreceptor(kind)
    times, volts, current = [], [], []
    t = 0.0
    dt = 0.5
    while t < ms:
        flash = photons / 10.0 if 50.0 <= t < 60.0 else 0.0
        pr.step(flash, dt)
        t += dt
        times.append(t)
        volts.append(float(pr.v[0]))
        current.append(float(pr.current[0]))
    return times, volts, current


def light(seed: int = 0) -> Report:
    """ومضةٌ في العتمة: من الرودوبسين إلى V1."""
    flash = 30.0  # فوتوناً لكل عصيّة في ١٠ مث — ومضةٌ خافتة في غرفةٍ مظلمة
    route = vision_route(pulse(150.0, 160.0, flash * 100.0), kind=ROD, seed=seed)
    route.run(550.0)
    single = _photoreceptor_curve(ROD, 1.0)
    dim = _photoreceptor_curve(ROD, flash)
    cone = _photoreceptor_curve(CONE, 3000.0)
    drop_1 = 1.0 - min(single[2])
    t_peak_1 = single[0][int(np.argmin(single[2]))] - 50.0
    v_min = min(dim[1])
    numbers = _pain_numbers(route, 150.0, 550.0)
    numbers |= {
        "single_photon_drop": drop_1,
        "single_photon_peak_ms": t_peak_1,
        "rod_min_mv": v_min,
        "cone_peak_ms": cone[0][int(np.argmin(cone[2]))] - 50.0,
    }
    return Report(
        "light",
        "ومضةُ ضوءٍ خافتة في العتمة",
        SENSATION,
        "كيف يصير الفوتونُ إشارةً — ولماذا تُطفئ العينُ نفسَها لترى؟",
        steps=[
            Step("العصيّة", "فوتونٌ يغيّر شكلَ الريتينال من 11-cis إلى all-trans داخل الرودوبسين", 0.0),
            Step("العصيّة", "الرودوبسين المنشَّط يُنشّط الترانسدوسين، فالفوسفوديستراز، فيهبط cGMP"),
            Step(
                "العصيّة",
                f"قنواتُ CNG تنغلق فيهبط الجهدُ من −٤٠ إلى {v_min:.0f}: الضوءُ يُفرط الاستقطاب، والغلوتامات يقلّ",
            ),
            Step("ثنائية القطب ON", "قلّةُ الغلوتامات على mGluR6 تفتح TRPM1 فتزول شحنتُها"),
            *_route_steps(route, 150.0, 550.0),
        ],
        findings=[
            f"فوتونٌ واحد يُنقص تيّارَ الظلام في العصيّة {drop_1 * 100:.1f}٪ في قمّةٍ بعد {t_peak_1:.0f} مث "
            "(المقيسُ في عصيّات الرئيسيات نحو ٣–٥٪ بعد ١٥٠–٢٠٠ مث).",
            "في الظلام تُفرز المستقبِلاتُ الغلوتامات بلا توقّف؛ الضوءُ يُوقفها — العينُ الحاسّةُ الوحيدة التي يُطفئها منبّهُها.",
            f"والمخروطُ أسرعُ بأربع مرّات (قمّةٌ بعد {numbers['cone_peak_ms']:.0f} مث) وأقلُّ حساسيةً بمئات المرّات: للنهار والألوان.",
        ],
        charts=[
            Chart(
                "تيّارُ الظلام في العصيّة (نسبةً إلى الظلام)",
                "مث",
                "نسبة",
                [Series("فوتون واحد", single[0], single[2]), Series(f"{flash:.0f} فوتوناً", dim[0], dim[2])],
            ),
            Chart(
                "جهدُ العصيّة",
                "مث",
                "ملّي فولت",
                [Series(f"{flash:.0f} فوتوناً", dim[0], dim[1])],
                marks=[(-40.0, "الظلام −٤٠")],
            ),
        ],
        limits="الشبكيةُ هنا ١٦ خليةً عُقدية بلا مراكز ومحيطات (الخلايا الأفقية والأماكرينية غائبة)؛ فالتباينُ المكاني غيرُ محاكى.",
        numbers=numbers,
    )


def press_eye(seed: int = 0) -> Report:
    dark = vision_route(constant(0.0), pressure=pulse(150.0, 350.0, 1.0), seed=seed).run(500.0)
    still = vision_route(constant(0.0), seed=seed).run(500.0)
    v1_press = dark.stage("cortex").population.rate_hz(150.0, 400.0)
    v1_dark = still.stage("cortex").population.rate_hz(150.0, 400.0)
    ganglia = dark.stage("retina").population.rate_hz(150.0, 350.0)
    ganglia_dark = still.stage("retina").population.rate_hz(150.0, 350.0)
    return Report(
        "press_eye",
        "ضغطٌ على العين المغمضة",
        SENSATION,
        "لماذا ترى ومضاتِ ضوءٍ إن ضغطتَ عينَك وهي مغمضة؟",
        steps=[
            Step("الشبكية", "لا فوتون واحد — الضغطُ يشوّه الشبكية فتنفتح في خلاياها قنواتٌ حسّاسة للشدّ", 0.0),
            Step(
                "العصب البصري",
                f"الخلايا العُقدية: {ganglia_dark:.0f} نبضة/ث في العتمة ← {ganglia:.0f} مع الضغط",
            ),
            Step(
                "V1", f"القشرةُ البصرية: {v1_dark:.0f} ← {v1_press:.0f} نبضة/ث — وهي لا تعرف إلا أن تقول «ضوء»"
            ),
            *_route_steps(dark, 150.0, 500.0),
        ],
        findings=[
            "العصبُ البصري لا يحمل «ضوءاً»؛ يحمل نبضاتٍ كنبضات كلّ عصب. ونوعُ الإحساس يُعرَف بالمكان الذي يصل إليه (الخطّ الموسوم — مولر 1835).",
            f"فما يُطلقه الضغطُ في العصب البصري يصل V1 ({v1_press:.0f} نبضة/ث) فيُرى ضوءاً بلا ضوء.",
        ],
        numbers={
            "v1_press_hz": v1_press,
            "v1_dark_hz": v1_dark,
            "ganglia_press_hz": ganglia,
            "ganglia_dark_hz": ganglia_dark,
        },
    )


def _vector_strength(times: list[float], frequency: float) -> float:
    if not times:
        return 0.0
    phases = 2 * math.pi * frequency * np.asarray(times) / 1000.0
    return float(abs(np.mean(np.exp(1j * phases))))


def _best_fiber_lock(route: Route, frequency: float, start: float, end: float) -> tuple[float, float]:
    """(تردّدُ الليف الأنشط، قوّةُ قفله الطوري) — القفلُ يُقاس على الليف الذي يُطلق لنغمته أكثرَ ما يُطلق."""
    fibers = route.stage("cochlea").population
    counts = [sum(1 for t in cell if start <= t < end) for cell in fibers.spike_times]
    best = int(np.argmax(counts))
    times = [t for t in fibers.spike_times[best] if start <= t < end]
    return counts[best] / ((end - start) / 1000.0), _vector_strength(times, frequency)


def sound(seed: int = 0) -> Report:
    low = hearing_route(1000.0, pulse(20.0, 220.0, 60.0), seed=seed).run(260.0)
    high = hearing_route(6000.0, pulse(20.0, 220.0, 60.0), seed=seed).run(260.0)
    rate_low, vs_low = _best_fiber_lock(low, 1000.0, 30.0, 220.0)
    rate_high, vs_high = _best_fiber_lock(high, 6000.0, 30.0, 220.0)
    numbers = _pain_numbers(low, 20.0, 260.0) | {
        "vs_1000": vs_low,
        "vs_6000": vs_high,
        "fiber_rate_1000": rate_low,
        "place_1000": greenwood_place(1000.0),
        "place_6000": greenwood_place(6000.0),
    }
    return Report(
        "sound",
        "نغمةُ ١٠٠٠ هرتز بشدّة ٦٠ ديسيبل",
        SENSATION,
        "كيف تصير اهتزازاتُ الهواء نبضات، وكيف يبقى التردّدُ محفوظاً؟",
        steps=[
            Step(
                "القوقعة",
                f"النغمةُ تهزّ الغشاءَ القاعدي أقوى ما تهزّه في الموضع {numbers['place_1000']:.2f} من القمّة (و{numbers['place_6000']:.2f} لنغمة ٦٠٠٠)",
                0.0,
            ),
            Step(
                "الخلية الشعرية",
                "انحرافُ الأهداب يشدّ روابطَ القمم فتنفتح قنواتُ MET ويدخل البوتاسيوم من اللمف الداخلي",
            ),
            Step(
                "المشبك الشريطي",
                "جهدُ الخلية الشعرية يتبع الموجة، والإفرازُ يتبع الكالسيومَ بقوّةٍ أُسّية فيتركّز عند القمّة",
            ),
            *_route_steps(low, 20.0, 260.0),
        ],
        findings=[
            "المكانُ يرمّز التردّد: كلُّ موضعٍ على القوقعة يهتزّ لتردّده (Greenwood)، والمسارُ إلى A1 يحفظ هذا الترتيب.",
            f"والزمنُ يرمّزه أيضاً تحت ٤ كيلوهرتز: الليفُ الأنشط لنغمة ١٠٠٠ أطلق {rate_low:.0f} نبضة/ث على طورٍ ثابت من الموجة "
            f"(قوّةُ القفل الطوري {vs_low:.2f}؛ المقيسُ نحو ٠٫٧–٠٫٨)، ولنغمة ٦٠٠٠ أطلق {rate_high:.0f} بلا قفل ({vs_high:.2f}).",
        ],
        limits="خطوةُ الحساب ٠٫١ مث لا تكفي لقفلٍ طوريٍّ فوق كيلوهرتز تقريباً (خمسُ نقاطٍ في دورة ٢ كيلوهرتز)، والخلايا الشعرية "
        "الخارجية (المضخِّم الفعّال) مُختصَرةٌ في أُسّ ضغط.",
        numbers=numbers,
    )


def smell(seed: int = 0) -> Report:
    coffee = ODORS["قهوة"]
    route = smell_route(coffee, pulse(20.0, 420.0, 1.0), seed=seed).run(500.0)
    epithelium = Olfaction()
    occ_coffee = epithelium.bind(coffee).copy()
    occ_smoke = epithelium.bind(ODORS["دخان"]).copy()
    occ_rose = epithelium.bind(ODORS["ورد"]).copy()
    active = int((occ_coffee > 0.2).sum())

    def cosine(a: np.ndarray, b: np.ndarray) -> float:
        return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))

    numbers = _pain_numbers(route, 20.0, 500.0) | {
        "active_receptors": active,
        "coffee_smoke": cosine(occ_coffee, occ_smoke),
        "coffee_rose": cosine(occ_coffee, occ_rose),
    }
    return Report(
        "smell",
        "رائحةُ قهوة",
        SENSATION,
        "لماذا تستحضر رائحةٌ ذكرى أو عاطفةً بقوّةٍ لا تفعلها الحواسُّ الأخرى؟",
        steps=[
            Step(
                "سقف الأنف",
                f"الجزيئاتُ تُنشّط {active} من {OLFACTORY_TYPES} نوعَ مستقبِل — مزيجاً لا مستقبِلاً واحداً",
                0.0,
            ),
            Step(
                "الخلية الشمّية",
                "Golf يُنشّط الأدينيلات سيكلاز فيرتفع cAMP فتنفتح قنواتُ CNG، والكالسيومُ يفتح قنواتَ كلور تُضخّم التيّار",
            ),
            *_route_steps(route, 20.0, 800.0),
        ],
        findings=[
            f"الرائحةُ شفرةٌ توافقية: تشابهُ نمط القهوة والدخان {numbers['coffee_smoke']:.2f} (يشتركان في الغواياكول) والقهوة والورد {numbers['coffee_rose']:.2f}.",
            "ومن البصلة الشمّية إلى اللوزة وباب الحُصين مباشرةً — مشبكان من الأنف إلى مركز العاطفة والذاكرة، بلا مهادٍ يُصفّي قبلهما.",
            f"والشمُّ بطيءُ البدء: سلسلةُ إنزيماتٍ قبل التيّار، فأوّلُ نبضةٍ في القشرة بعد {_ms(numbers['cortex_ms'] if numbers['cortex_ms'] >= 0 else None)}.",
        ],
        limits="أُحاكي ٢٤ نوعاً هي الأكثرُ تنشّطاً من الـ٤٠٠، وألفاتُ المستقبِلات توزيعٌ ثابت لا مستقبِلاتٌ بشريةٌ بأسمائها.",
        numbers=numbers,
    )


def taste(seed: int = 0) -> Report:
    sugar = TASTES["سكر"]
    route = taste_route(sugar, pulse(20.0, 420.0, 100.0), seed=seed).run(600.0)
    numbers = _pain_numbers(route, 20.0, 600.0)
    return Report(
        "taste",
        "سكّرٌ على اللسان",
        SENSATION,
        "من اللسان إلى الفص الجزيري",
        steps=[Step("اللسان", f"{sugar.quality}: {sugar.mechanism}", 0.0), *_route_steps(route, 20.0, 600.0)],
        findings=[
            "التذوّقُ يمرّ بالمهاد (VPM) ثم إلى القشرة الذوقية في الفص الجزيري — خلافاً للشمّ.",
            "ولكلّ طعمٍ خليّتُه وخطّه: الحلوُ والأومامي والمرّ بمستقبِلاتٍ مقرونةٍ ببروتين G، والمالحُ بقناة ENaC، والحامضُ بقناة البروتون OTOP1.",
        ],
        numbers=numbers,
    )


# ————— ٢. الإدراك —————


_FILL: pc.FillIn | None = None


def _fill_in() -> pc.FillIn:
    global _FILL
    if _FILL is None:
        _FILL = pc.FillIn()
    return _FILL


def _grid(image: np.ndarray) -> list[list[float]]:
    return image.reshape(pc.FIELD, pc.FIELD).tolist()


def blind_spot(seed: int = 0) -> Report:
    fill = _fill_in()
    hole = [(r, c) for r in range(3, 6) for c in range(3, 6)]
    bar = pc.bar(30.0)
    seen = fill.see(bar)
    hidden = fill.hidden
    corr = float(np.corrcoef(seen[hidden], bar[hidden])[0, 1])
    amount = float(np.clip(seen[hidden], 0, 1).sum() / bar[hidden].sum())
    spot = pc.dot(4, 4)
    vanished = float(fill.see(spot)[hidden].max())
    gray = float(fill.see(np.full(pc.FIELD**2, 0.5))[hidden].mean())
    return Report(
        "blind_spot",
        "البقعة العمياء",
        PERCEPTION,
        "في كلّ عينٍ موضعٌ بلا مستقبِلات (مخرجُ العصب البصري) — فلماذا لا ترى فيه ثقباً؟",
        steps=[
            Step("الشبكية", "تسعُ خاناتٍ في وسط الرقعة لا حسَّ فيها: لا يصل منها شيء"),
            Step(
                "القشرة البصرية",
                "تتنبّأ بما في الثقب ممّا حوله — شبكةٌ تعلّمت من مشاهدَ رأتها العينُ الأخرى وحركاتُ العين",
            ),
        ],
        findings=[
            f"خطٌّ يعبر الثقب يُكمَل: ارتباطُ ما مُلئ بما كان فعلاً {corr:.2f}، وقدرُه {amount:.2f} من الحقيقي.",
            f"ونقطةٌ تقع في الثقب تماماً **تختفي**: أقصى ما يُرى مكانها {vanished:.2f}.",
            f"وسطحٌ رماديّ (٠٫٥) يُملأ رمادياً ({gray:.2f}) — لا ثقبَ ولا لونَ غريب.",
            "قِيس أن تنبّؤاً خطّياً (الترميز التنبّؤي البسيط) يملأ الثقبَ قدراً لا شكلاً (ارتباطٌ ٠٫٢)؛ إكمالُ الخطّ يحتاج طبقةً خفيّة.",
        ],
        charts=[
            Grid("ما وقع على الشبكية", _grid(bar * pc.blind_spot_mask()), hole),
            Grid("ما تراه القشرة", _grid(seen), hole),
            Grid("نقطةٌ في البقعة العمياء", _grid(fill.see(spot)), hole),
        ],
        numbers={"shape_corr": corr, "fill_amount": amount, "dot_seen": vanished, "gray_fill": gray},
    )


def phantom_limb(seed: int = 0) -> Report:
    body = pc.trained_body_map(seed)
    arm = np.zeros(len(pc.BODY_PARTS))
    arm[2:7] = 0.8 * np.array([0.5, 0.7, 0.9, 1.0, 1.0])
    intact = body.infer(arm)
    mask = np.ones(len(pc.BODY_PARTS))
    mask[5:7] = 0.0
    severed = arm.copy()
    severed[5:7] = 0.0
    phantom = body.infer(severed, mask)
    still = body.infer(np.zeros(len(pc.BODY_PARTS)), mask)
    names = list(pc.BODY_PARTS)
    return Report(
        "phantom",
        "الطرفُ الشبحي",
        PERCEPTION,
        "يُقطَع الكفُّ فيبقى صاحبُه يحسّه — من أين يأتي الإحساس؟",
        steps=[
            Step("القشرة الحسية الجسدية", "تعلّمت من آلاف الحركات أن الذراعَ تتحرّك أجزاؤها معاً"),
            Step("بعد القطع", "لا يصل من الكفّ والأصابع حسٌّ — لا قيمةٌ صفرية بل لا قناة"),
        ],
        findings=[
            f"تحريكُ الذراع وحدها: الكفُّ يُدرَك بقدر {phantom.percept[5]:.2f} والأصابع {phantom.percept[6]:.2f} "
            f"(والذراعُ السليمة ترى كفَّها {intact.percept[5]:.2f}).",
            f"وفي السكون لا شبح: الكف {still.percept[5]:.2f} — التنبّؤُ يحتاج ما يُطلقه من الذراع.",
            "الإدراكُ ليس تسجيلاً لما يصل: هو تنبّؤُ القشرة بما يجب أن يصل، والحسُّ يصحّحه حيث يوجد.",
        ],
        charts=[
            Chart(
                "ما يُدرَك لكلّ جزء (بعد القطع)",
                "جزء",
                "شدّة",
                [
                    Series("مع الذراع", list(range(len(names))), phantom.percept.tolist()),
                    Series("سليم", list(range(len(names))), intact.percept.tolist()),
                ],
            ),
        ],
        limits="خريطةُ الجسم هنا عشرةُ أجزاء؛ وإعادةُ التنظيم بعد القطع (الوجهُ يُحسّ في الكفّ — Ramachandran) غيرُ محاكاة.",
        numbers={
            "phantom_hand": float(phantom.percept[5]),
            "phantom_fingers": float(phantom.percept[6]),
            "rest_hand": float(still.percept[5]),
        },
    )


def prosopagnosia(seed: int = 0) -> Report:
    ffa = pc.FaceArea()
    for i in range(6):
        for who in ("أمّك", "أبوك", "أخوك"):
            ffa.learn(who, pc.glimpse(who, (0.0, 0.0), seed=i * 13 + len(who)))
    view = pc.glimpse("أمّك", (3.0, -1.0), seed=99)
    name, score = ffa.recognise(view)
    v1 = pc.primary_visual_activity(view)
    where = pc.where_pathway(view)
    ffa.lesioned = True
    lost, _ = ffa.recognise(view)
    v1_lesion = pc.primary_visual_activity(view)
    where_lesion = pc.where_pathway(view)
    return Report(
        "prosopagnosia",
        "عمى الوجوه",
        PERCEPTION,
        "يرى الوجهَ بوضوح ولا يعرف صاحبَه — كيف ينفصل الإحساسُ عن الإدراك؟",
        steps=[
            Step("V1", f"القشرةُ البصرية الأولية: نشاطُها {v1:.2f} قبل العطب و{v1_lesion:.2f} بعده"),
            Step("المسار الظهري (أين؟)", f"الوجهُ في الموضع {where} قبل العطب و{where_lesion} بعده"),
            Step(
                "المنطقة المغزلية للوجوه (ما؟)",
                f"قبل العطب: «{name}» بثقة {score:.2f}؛ بعده: {lost or 'لا أحد'}",
            ),
        ],
        findings=[
            "الإحساسُ سليم والإدراكُ معطوب: الملامحُ تصل كاملةً، والموضعُ معروف، والتعرّفُ غاب.",
            "مساران منفصلان: البطنيُّ يجيب «ما هذا؟» والظهريُّ «أين هو؟» — فعطبُ أحدهما لا يمسّ الآخر.",
        ],
        numbers={
            "score": score,
            "v1": v1,
            "v1_lesion": v1_lesion,
            "recognised": float(name == "أمّك"),
            "after": float(lost is not None),
        },
    )


def color(seed: int = 0) -> Report:
    names = pc.taught_color_names()
    yellow = cone_catch([(580.0, 1.0)])
    red_w, green_w = pc.metamer_for(580.0)
    mix = cone_catch([(650.0, red_w), (545.0, green_w)])
    magenta = cone_catch([(450.0, 1.0), (650.0, 3.0)])
    nm = list(range(420, 701, 20))
    labels = [names.name(cone_catch([(float(x), 1.0)])) for x in nm]
    return Report(
        "color",
        "الأحمرُ بناءٌ لا شيءٌ في الخارج",
        PERCEPTION,
        "في الخارج أطوالٌ موجية فقط — فمن أين يأتي اللون؟",
        steps=[
            Step(
                "المخاريط",
                "ثلاثةُ أصباغٍ قممُها ٤٢٠ و٥٣٠ و٥٦٠ نانومتراً؛ كلٌّ يلتقط ما يقع تحت منحناه ويضيع الطولُ نفسُه",
            ),
            Step("الشبكية والمهاد", "تُطرَح الإشارات: أحمر−أخضر، وأزرق−أصفر — ثلاثةُ أرقامٍ لا طيف"),
            Step("القشرة", "اسمُ اللون نموذجٌ تعلّمه من أمثلةٍ مسمّاة"),
        ],
        findings=[
            f"ضوءٌ أحاديٌّ ٥٨٠ نانومتراً يُرى «{names.name(yellow)}»، ومزيجُ أحمر ٦٥٠ (×{red_w:.2f}) وأخضر ٥٤٥ (×{green_w:.2f}) "
            f"لا أصفرَ فيه يُرى «{names.name(mix)}» — لأن المخاريطَ أخذت منهما الأرقامَ نفسَها "
            f"(L {yellow['L']:.3f} و{mix['L']:.3f}، M {yellow['M']:.3f} و{mix['M']:.3f}).",
            f"والأزرقُ مع الأحمر يُرى «{names.name(magenta)}» — لونٌ لا طولَ موجياً له في قوس قزح: يبنيه الدماغُ من التضادّ.",
            "الطيفُ كما يُسمّى: " + "، ".join(f"{x}←{n}" for x, n in zip(nm, labels, strict=True)),
        ],
        numbers={
            "metamer_same": float(names.name(yellow) == names.name(mix)),
            "magenta": float(names.name(magenta) == "أرجواني"),
        },
    )


# ————— ٣. الشعور بمعنى العاطفة —————


def rope_or_snake(seed: int = 0) -> Report:
    """حبلٌ على طريقٍ في الغسق والمرءُ في أرض أفاعٍ: الطريقُ القصير يُفزع، والطويلُ يُصحّح، والجسدُ يتأخّر عنهما."""
    area = pc.ObjectArea()
    for i in range(10):
        area.learn("حبل", pc.object_features("حبل", i))
        area.learn("أفعى", pc.object_features("أفعى", 100 + i))
    view = pc.object_features("حبل", 999)
    prior = {"حبل": 0.3, "أفعى": 0.7}
    amygdala = fl.Amygdala()
    body = fl.Body()
    pharm = Pharmacology()
    # زمنُ وصول الصورة إلى المهاد وإلى V1 من مسار البصر الحقيقي (مخاريط في الغسق)
    visual = vision_route(pulse(0.0, 400.0, 2.0e4), kind=CONE, seed=seed).run(250.0)
    thalamus_ms = visual.latency("thalamus", 0.0, 250.0) or 60.0
    cortex_ms = visual.latency("cortex", 0.0, 250.0) or 80.0
    low_road_ms = thalamus_ms + 12.0  # مشبكٌ واحد من المهاد إلى النواة الجانبية
    times, cea, belief = [], [], []
    body_t, heart, skin = [], [], []
    identified_at = None
    t = 0.0
    tick = 0
    while t < 20.0:
        dt = 0.001 if t < 2.0 else 0.01
        ms = t * 1000.0
        coarse = {"شكل أفعى": 1.0} if ms >= low_road_ms else {}
        post = (
            area.posterior(view, clarity=0.05, viewed_ms=ms - cortex_ms, prior=prior)
            if ms >= cortex_ms
            else prior
        )
        threat = post["أفعى"] if ms >= cortex_ms + 60.0 else 0.0
        if identified_at is None and ms >= cortex_ms and post["حبل"] > 0.8:
            identified_at = ms
        # القشرةُ الجبهية تبدأ تكبح بعد ١٠٠ مث من التعرّف وتبلغ تمامها في ٤٠٠
        safety = (
            0.0 if identified_at is None else 1.6 * min(max((ms - identified_at - 100.0) / 400.0, 0.0), 1.0)
        )
        amygdala.step(coarse, threat, safety, pharm, 5.0, dt)
        fl.body_step(body, amygdala.cea, dt)
        if ms <= 1500.0:
            times.append(ms)
            cea.append(amygdala.cea)
            belief.append(post["أفعى"])
        if tick % 10 == 0:
            body_t.append(t)
            heart.append(body.heart_bpm)
            skin.append(body.skin_us)
        tick += 1
        t += dt
    peak_i = int(np.argmax(cea))
    peak_ms = times[peak_i]
    heart_peak_i = int(np.argmax(heart))
    events = [
        Step("المهاد", "تصله صورةٌ خشنة: شيءٌ طويلٌ ملتوٍ", thalamus_ms),
        Step("اللوزة (الطريق القصير)", "مشبكٌ واحد من المهاد: شكلُ أفعى ← إنذار", low_road_ms),
        Step("القشرة البصرية", "تبدأ تحليلَ التفاصيل، والتوقّعُ (أرضُ أفاعٍ) يرجّح أفعى", cortex_ms),
        Step("اللوزة المركزية", f"أقصى الإنذار ({cea[peak_i]:.2f}) — الوطاءُ يشغّل الجهاز الودّي", peak_ms),
        Step(
            "القشرة (الطريق الطويل)", "التفاصيلُ تقول: حبل" if identified_at else "لم يتّضح بعد", identified_at
        ),
        Step(
            "القشرة الجبهية",
            "تكبح اللوزة عبر الخلايا الكابحة (ITC)",
            None if identified_at is None else identified_at + 100.0,
        ),
        Step("القلب", f"أعلى النبض {heart[heart_peak_i]:.0f} نبضة/دقيقة", body_t[heart_peak_i] * 1000.0),
    ]
    events.sort(key=lambda step: math.inf if step.at_ms is None else step.at_ms)
    return Report(
        "rope_snake",
        "حبلٌ أم أفعى؟",
        EMOTION,
        "لماذا تقفز قبل أن تعرف — ولماذا يبقى قلبُك يخفق بعد أن عرفت؟",
        steps=events,
        findings=[
            f"الإنذارُ بلغ اللوزةَ بعد {low_road_ms:.0f} مث من طريق المهاد، والقشرةُ عرفت أنه حبلٌ بعد {_ms(identified_at)} — "
            "والتوقّعُ (أرضُ أفاعٍ، وغسق) جعلها ترجّح أفعى أولاً.",
            f"قمّةُ الإنذار عند {peak_ms:.0f} مث ثم كبحته الجبهية؛ لكن الجسدَ أبطأ: النبضُ بلغ {heart[heart_peak_i]:.0f} نبضة/دقيقة "
            f"بعد {body_t[heart_peak_i]:.1f} ثانية — بعد أن عُرف الحبل — وموصليةُ الجلد (العرق) {max(skin):.1f} ميكروسيمنز (القاعدي ٢).",
            "الجزيرةُ تقرأ الخفقانَ بعد أن زال سببُه — ولهذا يبقى الفزعُ محسوساً ثوانيَ بعد أن عرفتَ أنه حبل.",
            "وفزعٌ خاطفٌ كهذا لا يكاد يحرّك الكورتيزول: محورُه يحتاج كرباً يدوم دقائق (انظر تجربة «الكرب والكورتيزول»).",
        ],
        charts=[
            Chart(
                "اللوزة المركزية والاعتقاد بأنها أفعى",
                "مث",
                "٠–١",
                [Series("اللوزة المركزية", times, cea), Series("احتمالُ أفعى في القشرة", times, belief)],
            ),
            Chart(
                "الجسد في العشرين ثانية التالية",
                "ثانية",
                "",
                [Series("النبض/دقيقة", body_t, heart), Series("الجلد ×١٠", body_t, [10 * x for x in skin])],
            ),
        ],
        limits="الأزمنةُ رتبٌ من دراسات القوارض والبشر (LeDoux؛ Öhman)؛ وعند الإنسان يتداخل الطريقان أكثر ممّا يوحي به رسمٌ واحد.",
        numbers={
            "low_road_ms": low_road_ms,
            "cortex_ms": cortex_ms,
            "identified_ms": -1.0 if identified_at is None else identified_at,
            "peak_ms": peak_ms,
            "peak_heart": heart[heart_peak_i],
            "heart_peak_s": body_t[heart_peak_i],
            "peak_skin": max(skin),
        },
    )


def fear_learning(seed: int = 0) -> Report:
    tone = "نغمة"
    results = {}
    for label, pharm in (("بلا دواء", Pharmacology()), ("مع كيتامين", Pharmacology.given("ketamine"))):
        amygdala = fl.Amygdala()
        before = _cea_to(amygdala, tone)
        for _ in range(6):
            amygdala.condition(tone, 1.0, pharm)
        results[label] = (before, _cea_to(amygdala, tone), amygdala)
    learned = results["بلا دواء"][2]
    for _ in range(8):
        learned.extinguish(tone)
    extinct = _cea_to(learned, tone)
    weight_after = learned.weights[tone]
    return Report(
        "fear_learning",
        "تعلّمُ الخوف: نغمةٌ يتبعها ألم",
        EMOTION,
        "كيف تتعلّم اللوزةُ أن تخاف من شيءٍ لم يكن مخيفاً؟",
        steps=[
            Step("المهاد ← النواة الجانبية", "النغمةُ تصل اللوزةَ بلا خوف"),
            Step("الاقتران", "النغمةُ ثم ألم، ست مرّات: يقوى المشبكُ بتقويةٍ طويلة الأمد تحتاج مستقبِلات NMDA"),
            Step("الإطفاء", "النغمةُ بلا ألم ثماني مرّات: تتعلّم القشرةُ الجبهيةُ الكبح"),
        ],
        findings=[
            f"استجابةُ اللوزة المركزية للنغمة: {results['بلا دواء'][0]:.2f} قبل التعلّم ← {results['بلا دواء'][1]:.2f} بعده.",
            f"ومع الكيتامين (يحجب NMDA): {results['مع كيتامين'][0]:.2f} ← {results['مع كيتامين'][1]:.2f} — لا تعلّم.",
            f"بعد الإطفاء صارت {extinct:.2f}، **ووزنُ المشبك باقٍ** ({weight_after:.2f}): الخوفُ لم يُمحَ بل كُبح، ولهذا يعود أحياناً.",
        ],
        numbers={
            "before": results["بلا دواء"][0],
            "after": results["بلا دواء"][1],
            "ketamine_after": results["مع كيتامين"][1],
            "extinct": extinct,
            "weight_kept": weight_after,
        },
    )


def _cea_to(amygdala: fl.Amygdala, cue: str, ms: float = 300.0) -> float:
    probe = fl.Amygdala(dict(amygdala.weights), extinction=dict(amygdala.extinction))
    t = 0.0
    while t < ms / 1000.0:
        probe.step({cue: 1.0}, 0.0, 0.0, Pharmacology(), 5.0, 0.001)
        t += 0.001
    return probe.cea


def dopamine(seed: int = 0) -> Report:
    td = fl.RewardPrediction()
    first = td.trial(reward_at=8)
    for _ in range(60):
        td.trial(reward_at=8)
    learned = td.trial(reward_at=8, learn=False)
    omitted = td.trial(reward_at=None, learn=False)
    xs = [k * 100.0 for k in range(td.steps + 1)]
    return Report(
        "dopamine",
        "الدوبامين: الرغبةُ والتوقّع لا المتعة",
        EMOTION,
        "متى يُفرَز الدوبامين — عند المكافأة أم عند توقّعها؟",
        steps=[
            Step("المنطقة السقيفية البطنية", "إشارةٌ ثم مكافأةٌ بعد ٨٠٠ مث، ستين مرّة"),
        ],
        findings=[
            f"في المرّة الأولى قفز الدوبامين عند المكافأة ({first[8]:+.2f}) لا عند الإشارة ({first[0]:+.2f}).",
            f"بعد التعلّم انتقل إلى الإشارة ({learned[0]:+.2f}) وسكت عند المكافأة المتوقَّعة ({learned[8]:+.2f}).",
            f"وإن غابت المكافأةُ المتوقَّعة **هبط** تحت قاعدته ({omitted[8]:+.2f}) — خيبة.",
            "فالدوبامين خطأُ تنبّؤٍ يدفع إلى الطلب (الرغبة)؛ والاستمتاعُ نفسُه أقربُ إلى الإندورفين.",
        ],
        charts=[
            Chart(
                "الدوبامين حول قاعدته",
                "مث بعد الإشارة",
                "",
                [
                    Series("المرّة الأولى", xs, first.tolist()),
                    Series("بعد التعلّم", xs, learned.tolist()),
                    Series("غابت المكافأة", xs, omitted.tolist()),
                ],
            )
        ],
        numbers={
            "first_reward": float(first[8]),
            "first_cue": float(first[0]),
            "learned_cue": float(learned[0]),
            "learned_reward": float(learned[8]),
            "omitted": float(omitted[8]),
        },
    )


def stress(seed: int = 0) -> Report:
    body = fl.Body()
    xs, adrenaline, acth, cortisol = [], [], [], []
    t = 0.0
    while t < 3 * 3600:
        drive = 0.5 if t < 900 else 0.0
        step = 1.0 if t < 1200 else 10.0
        fl.body_step(body, drive, step)
        t += step
        if int(t) % 60 == 0:
            xs.append(t / 60.0)
            adrenaline.append(body.adrenaline_pg)
            acth.append(body.acth_pg)
            cortisol.append(body.cortisol_ug)
    i = int(np.argmax(cortisol))
    return Report(
        "stress",
        "كربُ ربع ساعة (خطبةٌ أمام لجنة)",
        EMOTION,
        "محورُ CRH ← ACTH ← الكورتيزول: كيف يبقى الكربُ في الدم بعد أن ينتهي؟",
        steps=[
            Step("الوطاء (PVN)", "يُفرز CRH في الدوران البابي"),
            Step("النخامية", "تُفرز ACTH في الدم"),
            Step("قشرة الكظر", "تُفرز الكورتيزول، والكورتيزولُ يعود فيكبح الوطاءَ والنخامية"),
        ],
        findings=[
            f"الأدرينالين قمّتُه {max(adrenaline):.0f} بيكوغرام/مل في الدقائق الأولى (القاعدي ٣٠).",
            f"وACTH قمّتُه {max(acth):.0f} (القاعدي ٢٠)، والكورتيزولُ {cortisol[i]:.1f} ميكروغرام/دسل بعد {xs[i]:.0f} دقيقة — بعد انتهاء الكرب.",
            f"وبعد ثلاث ساعات {cortisol[-1]:.1f}: الكبحُ الراجع أعاده إلى قاعدته.",
        ],
        charts=[
            Chart(
                "الهرمونات",
                "دقيقة",
                "",
                [
                    Series("ACTH", xs, acth),
                    Series("الكورتيزول ×٢", xs, [2 * c for c in cortisol]),
                    Series("الأدرينالين ÷١٠", xs, [a / 10 for a in adrenaline]),
                ],
            )
        ],
        limits="الأزمنةُ والقممُ رتبُ اختبار Trier للكرب الاجتماعي؛ والتفاوتُ بين الناس واسع.",
        numbers={
            "cortisol_peak": cortisol[i],
            "cortisol_minutes": xs[i],
            "acth_peak": max(acth),
            "cortisol_end": cortisol[-1],
        },
    )


def ssri(seed: int = 0) -> Report:
    pharm = Pharmacology.given("ssri")
    plain = Pharmacology()
    base = fl.Modulators()
    for _ in range(600):
        fl.modulators_step(
            base, dopamine_burst=0, arousal=0.5, pain=0, stress=0, gentle_touch=0, pharm=plain, dt=1.0
        )
    treated = fl.Modulators()
    days = []
    levels = []
    for day in range(0, 36):
        for _ in range(60):
            fl.modulators_step(
                treated, dopamine_burst=0, arousal=0.5, pain=0, stress=0, gentle_touch=0, pharm=pharm, dt=1.0
            )
        days.append(day)
        levels.append(treated.serotonin_nm)
        # المستقبِلاتُ الذاتية تكلّ ببقاء السيروتونين مرتفعاً: ثابتُ زمنٍ نحو أسبوعين
        excess = max(treated.serotonin_nm - base.serotonin_nm, 0.0) / base.serotonin_nm
        treated.autoreceptor += (1.0 / (1.0 + 2.0 * excess) - treated.autoreceptor) * (1.0 / 14.0)
    return Report(
        "ssri",
        "مثبّطُ استرداد السيروتونين: يومٌ أول وأسابيع",
        EMOTION,
        "لماذا يأخذ مضادُّ الاكتئاب أسابيع ليعمل وهو يسدّ النقّالَ من أوّل جرعة؟",
        steps=[
            Step("المشبك", "SERT مسدودٌ بنحو ٩٠٪ من اليوم الأول"),
            Step(
                "النواة الرَّفية",
                "السيروتونين الزائد يُنشّط مستقبِلات 5-HT1A الذاتية فتُبطئ إطلاقَها — فيكاد يُلغي الأثر",
            ),
            Step("أسابيع", "المستقبِلاتُ الذاتية تكلّ، فتعود النواةُ تُطلق ويرتفع السيروتونين فعلاً"),
        ],
        findings=[
            f"السيروتونين القاعدي {base.serotonin_nm:.1f} نانو مول؛ في اليوم الأول {levels[0]:.1f}، وبعد ثلاثة أسابيع {levels[21]:.1f}.",
            "والمزاجُ ليس السيروتونين: التحسّنُ السريري يتبع التغيّرَ البطيء في المستقبِلات والدوائر لا تركيزَ الناقل وحده.",
        ],
        charts=[
            Chart(
                "السيروتونين خارج الخلايا",
                "يوم",
                "نانو مول",
                [Series("مع المثبّط", days, levels)],
                marks=[(base.serotonin_nm, "القاعدي")],
            )
        ],
        limits="نموذجٌ لفرضية «تكيّف المستقبِلات الذاتية» وحدها؛ وآلياتُ الأثر العلاجي ما زالت موضعَ بحث. **ليس هذا دليلاً طبياً.**",
        numbers={"base": base.serotonin_nm, "day1": levels[0], "day21": levels[21]},
    )


def calm_and_bond(seed: int = 0) -> Report:
    """البنزوديازيبين واللمسُ الحنون (الأوكسيتوسين): كلاهما يُخفض استجابةَ اللوزة بطريقٍ مختلف."""
    face = {"وجه غاضب": 1.0}

    def response(pharm: Pharmacology, oxytocin_pm: float) -> float:
        amygdala = fl.Amygdala()
        t = 0.0
        while t < 0.3:
            amygdala.step(face, 0.0, 0.0, pharm, oxytocin_pm, 0.001)
            t += 0.001
        return amygdala.cea

    plain = response(Pharmacology(), 5.0)
    benzo = response(Pharmacology.given("diazepam"), 5.0)
    mod = fl.Modulators()
    speed = 3.0
    touch_rate = ct_rate(speed)
    for _ in range(120):
        fl.modulators_step(
            mod,
            dopamine_burst=0,
            arousal=0.4,
            pain=0,
            stress=0,
            gentle_touch=touch_rate,
            pharm=Pharmacology(),
            dt=1.0,
        )
    bonded = response(Pharmacology(), mod.oxytocin_pm)
    return Report(
        "calm_bond",
        "التهدئة والتعلّق: بنزوديازيبين ولمسٌ حنون",
        EMOTION,
        "لا مادّةَ واحدةٌ تساوي عاطفةً واحدة — فكيف يُهدّئ دواءٌ ولمسةٌ الدائرةَ نفسها؟",
        steps=[
            Step("اللوزة", f"وجهٌ غاضب: استجابةُ اللوزة المركزية {plain:.2f}"),
            Step("GABA-A", f"ديازيبام يزيد ألفةَ المستقبِل لـGABA: {benzo:.2f}"),
            Step(
                "الجلد ← الجزيرة ← الوطاء",
                f"مسحٌ بسرعة {speed:.0f} سم/ث يُطلق ألياف C اللمسية بنسبة {touch_rate:.2f} من أقصاها، فيُفرَز الأوكسيتوسين ({mod.oxytocin_pm:.0f} بيكومول)",
            ),
            Step("اللوزة", f"مع الأوكسيتوسين: {bonded:.2f}"),
        ],
        findings=[
            f"الوجهُ الغاضب نفسُه: {plain:.2f} بلا شيء، {benzo:.2f} مع البنزوديازيبين، {bonded:.2f} بعد دقيقتين من لمسٍ حنون.",
            f"وألياف C اللمسية انتقائيةٌ للسرعة: {ct_rate(0.3):.2f} لمسحٍ بطيء جداً (٠٫٣ سم/ث)، و{ct_rate(3.0):.2f} عند ٣، و{ct_rate(30.0):.2f} عند ٣٠ — قمّتُها في سرعة المداعبة.",
        ],
        numbers={
            "plain": plain,
            "benzo": benzo,
            "bonded": bonded,
            "ct_3": ct_rate(3.0),
            "ct_30": ct_rate(30.0),
        },
    )


# ————— ٤. الشعور بمعنى الوعي —————


_FIDELITY: dict[float, float] = {}


def measured_fidelity(arousal: float) -> float:
    """أمانةُ المهاد نسبةً إلى اليقظة التامّة — من خلايا المهاد النبضية لا من منحنىً مفروض (مخبّأةٌ لكل ٠٫٠٥)."""
    key = round(arousal * 20) / 20
    if key not in _FIDELITY:
        if 1.0 not in _FIDELITY:
            _FIDELITY[1.0] = thalamic_fidelity(1.0).correlation
        _FIDELITY[key] = thalamic_fidelity(key).correlation
    return min(_FIDELITY[key] / max(_FIDELITY[1.0], 1e-6), 1.0)


def awareness(seed: int = 0) -> Report:
    pharm = Pharmacology()
    arousal = cs.arousal_from(0.0, 1.0, pharm)
    fidelity = measured_fidelity(arousal)
    cases = (
        ("واضح ٢٠٠ مث", cs.Stimulus(0.8, 200.0)),
        ("خافت", cs.Stimulus(0.2, 200.0)),
        ("خاطفٌ يتبعه قناع", cs.Stimulus(0.8, 30.0, masked=True)),
    )
    runs = {
        label: cs.Workspace().run(st, arousal, pharm, ms=800.0, thalamic_fidelity=fidelity)
        for label, st in cases
    }
    clear = runs["واضح ٢٠٠ مث"]
    xs = list(range(len(clear.history)))
    return Report(
        "awareness",
        "متى تصير المعلومةُ واعية؟",
        AWARENESS,
        "مساحةُ العمل الشاملة: البثُّ على نطاقٍ واسع",
        steps=[
            Step(
                "المهاد",
                f"يقظةٌ {arousal:.2f}: يُمرِّر {fidelity * 100:.0f}٪ ممّا يُمرِّره في اليقظة التامّة (مقيسٌ على خلاياه)",
            )
        ]
        + [
            Step(label, ig.report(), None if ig.latency_ms is None else ig.latency_ms)
            for label, ig in runs.items()
        ],
        findings=[
            f"المنبّهُ الواضح أشعل المساحةَ بعد {clear.latency_ms:.0f} مث: قفزةٌ غيرُ خطّية إلى نشاطٍ مستدام في المناطق الستّ."
            if clear.ignited
            else "المنبّهُ الواضح لم يُشعلها — خلافُ المتوقَّع.",
            f"والخافتُ نشّط قشرتَه الحسّية ({runs['خافت'].peak_sensory:.2f}) وخبا، والمُقنَّعُ بلغ {runs['خاطفٌ يتبعه قناع'].peak_sensory:.2f} وخبا — إدراكٌ بلا وعي.",
        ],
        charts=[
            Chart(
                "المنبّه الواضح",
                "مث",
                "نشاط",
                [Series(cs.AREAS[i], xs, [h[i] for h in clear.history]) for i in (0, 2, 4)],
            ),
            Chart(
                "الخاطف المُقنَّع",
                "مث",
                "نشاط",
                [Series(cs.AREAS[i], xs, [h[i] for h in runs["خاطفٌ يتبعه قناع"].history]) for i in (0, 2, 4)],
            ),
        ],
        limits="ما يُحاكى هنا ما **يرافق** الوعي (الاشتعال والبثّ). لماذا يكون لذلك «طعمٌ» داخلي — المشكلة الصعبة — لا جوابَ عليه هنا ولا في العلم.",
        numbers={
            "clear": float(clear.ignited),
            "latency": clear.latency_ms or -1.0,
            "faint": float(runs["خافت"].ignited),
            "masked": float(runs["خاطفٌ يتبعه قناع"].ignited),
        },
    )


def anesthesia(seed: int = 0) -> Report:
    rows = []
    numbers: dict[str, float] = {}
    for key, label in (("none", "صاحٍ"), ("propofol", "بروبوفول"), ("ketamine", "كيتامين")):
        pharm = Pharmacology() if key == "none" else Pharmacology.given(key)
        arousal = cs.arousal_from(0.0, 1.0, pharm)
        fid = thalamic_fidelity(arousal)
        fidelity = measured_fidelity(arousal)
        ig = cs.Workspace().run(cs.Stimulus(0.8, 200.0), arousal, pharm, ms=800.0, thalamic_fidelity=fidelity)
        rows.append((label, arousal, fid, ig))
        numbers[f"{key}_ignited"] = float(ig.ignited)
        numbers[f"{key}_arousal"] = arousal
        numbers[f"{key}_sensory"] = ig.peak_sensory
        numbers[f"{key}_bursts"] = fid.burst_fraction
    return Report(
        "anesthesia",
        "التخدير العام: آليتان ونتيجةٌ واحدة",
        AWARENESS,
        "البروبوفول يعزّز GABA-A والكيتامين يحجب NMDA — فلماذا يختفي الوعي بكليهما؟",
        steps=[
            Step(
                label,
                f"اليقظة {arousal:.2f}، جهدُ المهاد {fid.resting_mv:.0f} ملّي فولت، {fid.burst_fraction * 100:.0f}٪ من نبضاته دفقات؛ "
                f"القشرةُ الحسّية بلغت {ig.peak_sensory:.2f} — {'اشتعلت' if ig.ignited else 'لم تشتعل'}",
            )
            for label, arousal, fid, ig in rows
        ],
        findings=[
            "البروبوفول يُطفئ نوى اليقظة ويُنزل جهدَ المهاد فيُطلق دفقاتٍ لا تحمل المحتوى، ويقوّي الكبحَ في القشرة — لا اشتعال.",
            "الكيتامين لا يُطفئ جذعَ الدماغ ويبقى النشاطُ الحسّيُّ المحلّي عالياً — لكنه يقطع الوصلَ البعيد الذي يمرّ بـNMDA فلا يُبَثّ شيء.",
            "يقظةٌ ومحتوى وبثّ: الشروطُ التي يحتاجها الوعي — وغيابُ أيّها يكفي.",
        ],
        limits="التراكيزُ رتبُ ما يُفقد الوعيَ عند البشر؛ والكيتامينُ بجرعاتٍ أقلّ يُحدث انفصالاً لا فقداً — غيرُ محاكى.",
        numbers=numbers,
    )


@dataclass(frozen=True, slots=True)
class Experiment:
    key: str
    title: str
    layer: str
    run: Callable[[int], Report]


#: دالّةُ كلِّ تجربةٍ بمفتاحها في الفهرس — والأسماءُ والطبقاتُ هناك وحدها
RUNNERS: dict[str, Callable[..., Report]] = {
    "touch": touch,
    "heat": heat,
    "capsaicin": capsaicin,
    "lidocaine": lidocaine,
    "morphine": morphine,
    "rubbing": rubbing,
    "light": light,
    "press_eye": press_eye,
    "sound": sound,
    "smell": smell,
    "taste": taste,
    "blind_spot": blind_spot,
    "phantom": phantom_limb,
    "prosopagnosia": prosopagnosia,
    "color": color,
    "rope_snake": rope_or_snake,
    "fear_learning": fear_learning,
    "dopamine": dopamine,
    "stress": stress,
    "ssri": ssri,
    "calm_bond": calm_and_bond,
    "awareness": awareness,
    "anesthesia": anesthesia,
}

CATALOGUE: tuple[Experiment, ...] = tuple(Experiment(e.key, e.title, e.layer, RUNNERS[e.key]) for e in ENTRIES)

BY_KEY = {e.key: e for e in CATALOGUE}


def run(key: str, seed: int = 0) -> Report:
    experiment = BY_KEY[key]
    started = time.perf_counter()
    report = experiment.run(seed=seed)  # type: ignore[call-arg]
    report.elapsed_s = round(time.perf_counter() - started, 2)
    return report
