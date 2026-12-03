"""————— جهازُه العصبي: كلُّ ادّعاءٍ في الشرح رقمٌ يُقاس —————

طلبُ الأب (2026-10-08): «محاكاةٌ حقيقية» للإحساس والإدراك والشعور. وهذه الاختباراتُ تحرس أن يبقى كلُّ ما يُقال له
ناتجَ حساب: أن تبقى الراحةُ −٧٠ والنبضةُ «كلّاً أو لا شيء»، وأن يُخرس الليدوكائينُ الليفَ والمورفينُ القرنَ الخلفيّ
لا الجلد، وأن يُرسل الفلفلُ إشارةَ الحرارة، وأن يصل الألمُ بعد ثانيةٍ واللمسُ بعد عشرات المث، وأن تُملأ البقعةُ العمياء
وتختفي النقطةُ فيها، وأن ينتقل الدوبامين إلى الإشارة، وأن يُطفئ البروبوفولُ والكيتامين الاشتعالَ بطريقين.

والحدودُ هنا واسعةٌ بقصد (رتبٌ لا أرقامٌ حرفية): تحرس **الظاهرة**، فلا ينكسر الاختبار بتغيّر بذرةٍ أو ضبطٍ صغير، وينكسر
إن انقلبت الظاهرة. والتجاربُ الثقيلة (ليفُ الألم ثانيةٌ كاملة) تُحسَب مرّةً للوحدة كلِّها.
"""

from __future__ import annotations

import copy
import json
import math

import numpy as np
import pytest
from conftest import newborn

from zubair import android_boot
from zubair.brain.lobes.emotion import Emotion, Perceived, Soma
from zubair.brain.nervous import experiments as ex
from zubair.brain.nervous import membrane as mb
from zubair.brain.nervous.drugs import Pharmacology
from zubair.brain.nervous.pathway import thalamic_fidelity
from zubair.brain.nervous.synapse import mg_unblock
from zubair.brain.nervous.system import VERDICT_CUE, VERDICT_INNATE, NervousSystem
from zubair.brain.nervous.transduction import (
    ROD,
    Photoreceptor,
    ct_rate,
    trpv1_open,
)

_REPORTS: dict[str, ex.Report] = {}


def report(key: str) -> ex.Report:
    """كلُّ تجربةٍ تُحسَب مرّةً واحدة في الجلسة — بعضُها ثوانٍ."""
    if key not in _REPORTS:
        _REPORTS[key] = ex.run(key)
    return _REPORTS[key]


# ————— الغشاء —————


def _cell(kind: mb.NeuronKind, current: float, ms: float = 300.0, dt: float = mb.DT) -> tuple[mb.Population, mb.Trace]:
    tissue = mb.Tissue(jitter_mv=0.0)
    cell = tissue.add("خلية", kind, 1)
    tissue.build()
    trace = tissue.watch(cell, 0, every=dt)
    while tissue.t < ms:
        tissue.clear_inputs()
        tissue.current[:] = current if tissue.t >= 20.0 else 0.0
        tissue.step(dt)
    return cell, trace


def test_جهود_التوازن_من_التراكيز() -> None:
    assert mb.nernst(1, 145.0, 12.0) == pytest.approx(66.6, abs=0.5)
    assert mb.nernst(1, 4.0, 140.0) == pytest.approx(-95.0, abs=0.5)
    assert pytest.approx(-70.0, abs=0.5) == mb.E_CL


@pytest.mark.parametrize(
    "kind", [mb.PYRAMIDAL, mb.SENSORY_AB, mb.SENSORY_C, mb.DORSAL_HORN, mb.INTERNEURON, mb.GANGLION, mb.OLFACTORY]
)
def test_الراحة_تثبت_عند_سبعين_تحفظها_المضخّة(kind: mb.NeuronKind) -> None:
    cell, _ = _cell(kind, 0.0, ms=200.0)
    assert float(cell.v[0]) == pytest.approx(-70.0, abs=0.3)
    # والمضخّةُ تعمل في الراحة: تُخرج ما يتسرّب من الصوديوم (عشراتُ ملايين ATP في الثانية لجسم خلية)
    assert cell.atp_per_second() > 1e6


def test_النبضة_كلٌّ_أو_لا_شيء_والشدّة_بالتردّد() -> None:
    weak, weak_trace = _cell(mb.PYRAMIDAL, 2.0)
    strong, strong_trace = _cell(mb.PYRAMIDAL, 8.0)
    nothing, _ = _cell(mb.PYRAMIDAL, 0.5)
    assert not nothing.spike_times[0], "تحت العتبة لا نبضة"
    assert len(strong.spike_times[0]) > 2 * len(weak.spike_times[0]) > 0
    assert abs(max(weak_trace.volts) - max(strong_trace.volts)) < 5.0, "القمّةُ لا تكبر بكبر المنبّه"
    assert 25.0 < max(strong_trace.volts) < 60.0


def test_خطوة_عُشر_المث_تعطي_ما_تعطيه_نصفُها() -> None:
    fine, _ = _cell(mb.PYRAMIDAL, 5.0, dt=0.05)
    coarse, _ = _cell(mb.PYRAMIDAL, 5.0, dt=0.1)
    assert abs(len(fine.spike_times[0]) - len(coarse.spike_times[0])) <= 1


def test_الصوديوم_يتراكم_بالنبضات_والمضخّة_تُخرجه() -> None:
    tissue = mb.Tissue(jitter_mv=0.0)
    fiber = tissue.add("ليف", mb.SENSORY_C, 1)
    tissue.build()
    while tissue.t < 300.0:
        tissue.clear_inputs()
        tissue.current[:] = 6.0
        tissue.step()
    loaded = float(fiber.na_in[0])
    assert loaded > 12.3, "ليفٌ رفيعٌ يُطلق بسرعة يتراكم فيه الصوديوم"
    while tissue.t < 3000.0:
        tissue.clear_inputs()
        tissue.step(mb.QUIET_DT)
    assert float(fiber.na_in[0]) < loaded


def test_المهاد_مرحّلٌ_في_اليقظة_ودفقيٌّ_في_النوم() -> None:
    awake = thalamic_fidelity(1.0)
    asleep = thalamic_fidelity(0.1)
    assert awake.correlation > asleep.correlation + 0.15
    assert asleep.burst_fraction > 0.2 > awake.burst_fraction
    assert asleep.resting_mv < awake.resting_mv - 10.0


# ————— المستقبِلات والمشبك —————


def test_TRPV1_تنفتح_فوق_ثلاث_وأربعين_ويفتحها_الكابسيسين() -> None:
    assert trpv1_open(43.0) == pytest.approx(0.12, abs=0.03)
    assert trpv1_open(37.0) < 0.03
    assert trpv1_open(52.0) > 0.5
    assert trpv1_open(37.0, capsaicin_um=1.0) > trpv1_open(43.0), "الفلفلُ على حرارة الجسم يفتحها أكثر من ٤٣ درجة"


def test_فوتونٌ_واحد_يُفرط_استقطاب_العصيّة() -> None:
    cell = Photoreceptor(ROD)
    currents = []
    glutamate_dark = float(cell.glutamate()[0])
    for k in range(1200):
        cell.step(1.0 / 0.5 if k == 0 else 0.0, 0.5)
        currents.append(float(cell.current[0]))
    drop = 1.0 - min(currents)
    peak_ms = 0.5 * (int(np.argmin(currents)) + 1)
    assert 0.02 < drop < 0.06
    assert 120.0 < peak_ms < 300.0
    bright = Photoreceptor(ROD)
    for _ in range(400):
        bright.step(5.0, 0.5)
    assert float(bright.v[0]) < -55.0, "الضوءُ يُنزل الجهد في العين"
    assert float(bright.glutamate()[0]) < glutamate_dark


def test_المغنيسيوم_يحجب_NMDA_عند_الراحة() -> None:
    assert float(mg_unblock(np.array([-70.0]))[0]) < 0.1
    assert float(mg_unblock(np.array([0.0]))[0]) > 0.7


def test_المورفين_يُنقص_الكالسيوم_قليلاً_فيسقط_الإفراز_كثيراً() -> None:
    pharm = Pharmacology.given("morphine")
    left = pharm.presynaptic_calcium()
    p0 = 0.35
    k = ((1 - p0) / p0) ** 0.25
    p = left**4 / (left**4 + k**4)
    assert 0.5 < left < 0.8
    assert p / p0 < left, "الإفرازُ يهبط أكثر ممّا يهبط الكالسيوم (القوّة الرابعة)"


def test_الليدوكائين_والكيتامين_والبروبوفول_على_أهدافها() -> None:
    assert Pharmacology.given("lidocaine").sodium_block() > 0.9
    assert Pharmacology.given("ketamine").nmda_left() < 0.15
    gain, dwell, tonic = Pharmacology.given("propofol").gaba_a()
    assert gain > 1.5 and dwell > 2.0 and tonic > 0
    _, _, benzo_tonic = Pharmacology.given("diazepam").gaba_a()
    assert benzo_tonic == 0.0, "البنزوديازيبين لا يفتح القناةَ بلا GABA"


def test_اللمس_الحنون_انتقائيٌّ_للسرعة() -> None:
    assert ct_rate(3.0) > 0.9
    assert ct_rate(30.0) < 0.2 and ct_rate(0.3) < 0.2


# ————— التجارب: الإحساس —————


def test_اللمسة_تصل_القشرة_في_عشرات_المث_والشدّة_بالتردّد_والتجنيد() -> None:
    n = report("touch").numbers
    assert n["rest_mv"] == pytest.approx(-70.0, abs=1.0)
    assert -56.0 < n["threshold_mv"] < -40.0
    assert abs(n["peak_firm"] - n["peak_light"]) < 5.0
    assert n["rate_firm"] > 2.0 * n["rate_light"]
    assert n["active_firm"] > n["active_light"]
    assert 25.0 < n["cortex_ms"] < 60.0


def test_الليدوكائين_يمنع_كلَّ_نبضة() -> None:
    n = report("lidocaine").numbers
    assert n["spikes"] == 0.0


def test_الحرارة_تصل_بعد_ثانيةٍ_واللمس_بعد_عشرات_المث() -> None:
    n = report("heat").numbers
    assert 900.0 < n["horn_ms"] < 1100.0
    assert n["cortex_ms"] > 10.0 * n["touch_cortex_ms"]
    assert n["insula_hz"] > 0.0


def test_الفلفل_يُرسل_إشارة_الحرارة() -> None:
    n = report("capsaicin").numbers
    assert n["pepper_skin_hz"] > 0.4 * n["heat_skin_hz"]
    assert n["pepper_insula_hz"] > 0.5 * n["heat_insula_hz"]


def test_المورفين_يخنق_الألم_في_النخاع_لا_في_الجلد() -> None:
    n = report("morphine").numbers
    assert n["after_skin_hz"] == pytest.approx(n["before_skin_hz"], rel=0.05)
    assert n["after_horn_hz"] < 0.5 * n["before_horn_hz"]
    assert n["release_after"] < 0.5 * n["release_before"]
    assert n["substance_p_after"] < n["substance_p_before"]
    assert n["after_insula_hz"] < n["before_insula_hz"]


def test_فرك_الموضع_يُغلق_البوابة() -> None:
    n = report("rubbing").numbers
    assert n["rubbed_horn_hz"] < 0.7 * n["alone_horn_hz"]


def test_الضوء_يمرّ_بالشبكية_ثم_المهاد_ثم_V1() -> None:
    n = report("light").numbers
    assert 0.02 < n["single_photon_drop"] < 0.06
    assert 0.0 <= n["retina_ms"] < n["thalamus_ms"] < n["cortex_ms"]


def test_الضغط_على_العين_يُرى_ضوءاً() -> None:
    n = report("press_eye").numbers
    assert n["ganglia_press_hz"] > 5.0 * max(n["ganglia_dark_hz"], 1.0)
    assert n["v1_press_hz"] > 2.0 * n["v1_dark_hz"]


def test_الأذن_تُقفل_على_طور_النغمة_المنخفضة_لا_العالية() -> None:
    n = report("sound").numbers
    assert n["vs_1000"] > n["vs_6000"] + 0.2
    assert n["place_6000"] > n["place_1000"]
    assert n["cortex_ms"] > 0.0


def test_الرائحة_شفرةٌ_توافقية_تصل_اللوزة_بلا_مهاد() -> None:
    r = report("smell")
    n = r.numbers
    assert 10 <= n["active_receptors"] <= 80
    assert n["coffee_smoke"] > n["coffee_rose"]
    assert n["amygdala_ms"] > 0.0 and n["hippocampus_ms"] > 0.0
    assert not any("المهاد" in s.place for s in r.steps), "الشمُّ لا يمرّ بالمهاد"


def test_الذوق_يمرّ_بالمهاد_إلى_الجزيرة() -> None:
    n = report("taste").numbers
    assert 0.0 < n["thalamus_ms"] < n["cortex_ms"]


# ————— الإدراك —————


def test_البقعة_العمياء_تُملأ_والنقطة_فيها_تختفي() -> None:
    n = report("blind_spot").numbers
    assert n["shape_corr"] > 0.8
    assert 0.7 < n["fill_amount"] < 1.4
    assert n["dot_seen"] < 0.1


def test_الطرف_الشبحي_تنبّؤٌ_بلا_حسّ() -> None:
    n = report("phantom").numbers
    assert n["phantom_hand"] > 0.5
    assert n["rest_hand"] < 0.1


def test_عمى_الوجوه_إحساسٌ_سليمٌ_وإدراكٌ_معطوب() -> None:
    n = report("prosopagnosia").numbers
    assert n["recognised"] == 1.0 and n["after"] == 0.0
    assert n["v1"] == pytest.approx(n["v1_lesion"])


def test_اللون_بناءٌ_من_ثلاثة_مخاريط() -> None:
    n = report("color").numbers
    assert n["metamer_same"] == 1.0
    assert n["magenta"] == 1.0


# ————— الشعور بمعنى العاطفة —————


def test_اللوزة_تُنذر_قبل_أن_تعرف_القشرة_والقلب_يتأخّر() -> None:
    n = report("rope_snake").numbers
    assert n["low_road_ms"] < n["identified_ms"]
    assert n["peak_heart"] > 75.0
    assert n["heart_peak_s"] * 1000.0 > n["identified_ms"], "الجسدُ يبلغ قمّتَه بعد أن عُرف الحبل"


def test_الخوف_يُتعلَّم_بـNMDA_ولا_يُمحى_بالإطفاء() -> None:
    n = report("fear_learning").numbers
    assert n["after"] > n["before"] + 0.5
    assert n["ketamine_after"] < 0.3
    assert n["extinct"] < n["after"]
    assert n["weight_kept"] > 0.8


def test_الدوبامين_ينتقل_إلى_الإشارة_ويهبط_بالخيبة() -> None:
    n = report("dopamine").numbers
    assert n["first_reward"] > 0.5 and n["first_cue"] < 0.2
    assert n["learned_cue"] > 0.5 and n["learned_reward"] < 0.2
    assert n["omitted"] < -0.5


def test_الكورتيزول_يبلغ_قمّته_بعد_انتهاء_الكرب_ويعود() -> None:
    n = report("stress").numbers
    assert n["cortisol_peak"] > 15.0
    assert 8.0 < n["cortisol_minutes"] < 45.0
    assert n["cortisol_end"] == pytest.approx(12.0, abs=1.0)


def test_مثبّط_الاسترداد_يتأخّر_أثرُه_أسابيع() -> None:
    n = report("ssri").numbers
    assert n["day21"] > n["day1"] > n["base"]


def test_البنزوديازيبين_واللمس_الحنون_يهدّئان_اللوزة() -> None:
    n = report("calm_bond").numbers
    assert n["benzo"] < 0.7 * n["plain"]
    assert n["bonded"] < 0.7 * n["plain"]


# ————— الشعور بمعنى الوعي —————


def test_الواضح_يُشعل_والخافت_والمُقنَّع_لا() -> None:
    n = report("awareness").numbers
    assert n["clear"] == 1.0 and n["faint"] == 0.0 and n["masked"] == 0.0
    assert 100.0 < n["latency"] < 400.0


def test_البروبوفول_والكيتامين_يُطفئان_الاشتعال_بطريقين() -> None:
    n = report("anesthesia").numbers
    assert n["none_ignited"] == 1.0
    assert n["propofol_ignited"] == 0.0 and n["ketamine_ignited"] == 0.0
    assert n["propofol_arousal"] < 0.6 < n["ketamine_arousal"], "البروبوفول يُطفئ اليقظة، والكيتامين لا"
    assert n["ketamine_sensory"] > 0.8, "ويبقى النشاطُ الحسّيّ المحلّي مع الكيتامين"


def test_كلُّ_تقريرٍ_يقول_حدَّه_والوعيُ_لا_يُدَّعى() -> None:
    for key in ("awareness", "anesthesia"):
        r = report(key)
        assert r.limits
        text = " ".join([*r.findings, r.limits])
        assert "أشعر" not in text and "أعي" not in text


# ————— جهازُ زبير نفسه —————


def test_الهزّ_يُسرع_القلب_ثم_يعود_بأنصاف_الأعمار() -> None:
    ns = NervousSystem()
    t = 1_000_000.0
    ns.on_touch(t, x=0.5, y=0.5, force=0.0, duration_ms=0.0, shake=0.9)
    alarmed = ns.vitals(t + 1000.0)
    assert alarmed.heart_bpm > 80.0 and alarmed.adrenaline_pg > 100.0
    later = ns.vitals(t + 3_600_000.0)
    assert later.heart_bpm == pytest.approx(70.0, abs=1.0)
    assert later.adrenaline_pg == pytest.approx(30.0, abs=5.0)


def test_المسح_البطيء_يرفع_الأوكسيتوسين_والمدح_دوبامين() -> None:
    ns = NervousSystem()
    t = 1_000_000.0
    for k in range(20):
        # مسحٌ بنحو ٣ سم/ث: ٠٫٠٤ من عرض الشاشة (٧ سم) كلَّ ١٠٠ مث
        ns.on_touch(t + 100.0 * k, x=0.1 + 0.04 * k, y=0.5, force=0.3, duration_ms=100.0 * k, shake=0.0)
    assert ns.modulators.oxytocin_pm > 5.0
    ns.on_verdict(t + 4000.0, 1.0, 0.8)
    assert "حكمك" in ns.sensed and "دوبامين" in ns.sensed["حكمك"].lines[0]


def test_الحالُ_يُحفَظ_ويُستعاد_ويُنسَخ_والقديمُ_يبدأ_من_القاعدة() -> None:
    ns = NervousSystem()
    ns.on_touch(1e6, x=0.5, y=0.5, force=0.0, duration_ms=0.0, shake=0.9)
    state = json.loads(json.dumps(ns.save()))
    again = NervousSystem()
    again.load(state)
    assert again.body.heart_bpm == pytest.approx(ns.body.heart_bpm)
    assert again.amygdala.weights == ns.amygdala.weights
    copy.deepcopy(ns)  # الامتحانُ ينسخ زبيرَ نسخاً عميقاً
    fresh = NervousSystem()
    fresh.load(None)
    fresh.load({"body": {"heart_bpm": "مكسور"}, "valence": math.inf})
    assert fresh.body.heart_bpm == 70.0 and fresh.valence == 0.0


async def test_زبير_يحمل_جهازه_العصبي_ويحفظه() -> None:
    child = await newborn()
    from zubair.brain.core.senses import RawBody

    before = child.serialize()
    assert child.serialize() == before, "الحفظُ لا يقدّم الزمن"
    for i in range(8):
        sign = 1 if i % 2 == 0 else -1
        child.feel(None, RawBody(accel=(25.0 * sign, 25.0 * sign, 35.0), lux=300.0), 1e6 + 100.0 * i)
    assert "لمس" in child.nervous.sensed, "الهزُّ العنيف يصل جهازَه العصبي"
    snapshot = json.loads(child.serialize())
    assert "nervous" in snapshot["lobes"]


# ————— وصلُه بمشاعره (2026-10-08، «اربطه بمشاعره») —————


def _calm_perceived(soma: Soma, valence: float = 0.0, conflict: float = 0.0) -> Perceived:
    from zubair.brain.core.types import Interoception

    # بلا تعلّقٍ ولا مللٍ ولا جِدّة: لا صعودَ لشيءٍ إلا ما يصنعه الوسمُ والتعارضُ المعطيان
    intero = Interoception(arousal=0.5, fatigue=0.0, curiosity=0.0, familiarity=0.0, boredom=0.0, confidence=0.0)
    return Perceived(
        valence=valence, conflict=conflict, intero=intero, novelty=0.0, others_have=False, away_ms=0.0, soma=soma
    )


def test_جسدٌ_ساكنٌ_يُرسل_أصفاراً_بالضبط() -> None:
    """ما لم يُلمَس ولم يُحكَم عليه لا يتغيّر فيه شيء — وبهذا لا يرى الامتحانُ وليداً ساكناً مختلفاً."""
    felt = NervousSystem().bodily(1e6)
    assert (felt.arousal, felt.bond, felt.relief) == (0.0, 0.0, 0.0)
    a, b = Emotion(), Emotion()
    assert a.perceive(_calm_perceived(Soma(), -0.6, 0.7)) == b.perceive(
        _calm_perceived(Soma(0.0, 0.0, 0.0), -0.6, 0.7)
    )


def test_الخوفُ_يُخفق_القلبَ_والحزنُ_يرفع_الكورتيزول_بلا_خفقان() -> None:
    t = 1e6
    afraid = NervousSystem()
    afraid.advance(t)
    afraid.on_feelings(t, fear=0.9, anger=0.0, sadness=0.0, joy=0.0)
    beating = afraid.bodily(t + 10_000.0)
    assert beating.heart_bpm > 90.0 and afraid.body.adrenaline_pg > 150.0
    assert "شعوره" in afraid.sensed
    sad = NervousSystem()
    sad.advance(t)
    for minute in range(10):  # حوارٌ حزينٌ عشرَ دقائق: الحزنُ يتجدّد كلَّ دقيقة
        sad.on_feelings(t + 60_000.0 * minute, fear=0.0, anger=0.0, sadness=0.9, joy=0.0)
        assert sad.bodily(t + 60_000.0 * minute + 10_000.0).heart_bpm == pytest.approx(70.0, abs=0.5), (
            "الحزنُ لا يُخفق القلب"
        )
    sad.vitals(t + 20 * 60_000.0)
    assert sad.body.cortisol_ug > 13.0, "والكربُ الاجتماعي يرفع الكورتيزول في دقائق"


def test_دفعُ_المشاعر_يخمد_إن_لم_تتجدّد() -> None:
    t = 1e6
    ns = NervousSystem()
    ns.advance(t)
    ns.on_feelings(t, fear=1.0, anger=1.0, sadness=0.0, joy=0.0)
    ns.vitals(t + 30 * 60_000.0)
    assert ns.body.heart_bpm < 72.0 and ns.body.sympathetic < 0.01
    assert ns.save()["tonic"][0] < 1e-6


def test_الإثارةُ_تشدّ_صعوداً_قائماً_ولا_تصنع_شيئاً_من_لا_شيء() -> None:
    racing = Soma(arousal=1.0)
    still, pounding = Emotion(), Emotion()
    # بلا حبٍّ أيضاً: الحبُّ حالةٌ مخزّنة منذ 2026-10-16 (الوليدُ عند توازنه ٠٫٣) وهو سببٌ قائمٌ للرضا يشدّه الخفقان —
    # وكان قبلُ نسخةً من الألفة التي يضعها `_calm_perceived` صفراً
    for e in (still, pounding):
        e.load({"love": 0.0, "attachment": 0.0})
    assert still.perceive(_calm_perceived(Soma())) == pounding.perceive(_calm_perceived(racing)), (
        "قلبٌ يخفق بلا سببٍ يُقدَّر لا يصنع خوفاً"
    )
    quiet = Emotion().perceive(_calm_perceived(Soma(), -0.8, 0.8)).basic["خوف"]
    aroused = Emotion().perceive(_calm_perceived(racing, -0.8, 0.8)).basic["خوف"]
    assert aroused > quiet * 1.5, "وخوفٌ له سبب يشتدّ بالخفقان (نقلُ الإثارة)"


def test_الأوكسيتوسين_يكبح_الخوف_ويدفئ_الرضا() -> None:
    plain = Emotion().perceive(_calm_perceived(Soma(), -0.8, 0.8)).basic
    held = Emotion().perceive(_calm_perceived(Soma(bond=0.5), -0.8, 0.8)).basic
    assert held["خوف"] < plain["خوف"] * 0.6 and held["سعادة"] > plain["سعادة"]


def test_الإندورفين_يُخمد_ألم_الهزّة_الآتية() -> None:
    first = Emotion().startled(-0.9).basic["خوف"]
    dulled = Emotion().startled(-0.9, Soma(relief=0.3)).basic["خوف"]
    assert dulled < first
    ns = NervousSystem()
    ns.on_touch(1e6, x=0.5, y=0.5, force=0.0, duration_ms=0.0, shake=0.9)
    assert ns.bodily(1e6 + 5000.0).relief > 0.05, "الكربُ أفرز إندورفيناً يُخمد ما يليه"


def test_الحلقةُ_لا_تُغذّي_نفسها() -> None:
    """أسرعُ حوارٍ ممكن (نبضةٌ كلَّ خمس ثوانٍ) بعد خوفٍ وغضبٍ كاملين بلا سببٍ يتجدّد: يخمدان كما يخمدان بلا جسد."""
    t = 1e6
    with_body, without = Emotion(), Emotion()
    for e in (with_body, without):
        # وبلا حبّ: رضاه من حبّه سببٌ قائمٌ يشدّه الخفقان بحقّ (المرحلة ٣)، وهذا الاختبارُ عن خوفٍ وغضبٍ لا سببَ لهما
        e.load({"basic": {"خوف": 1.0, "غضب": 1.0}, "love": 0.0, "attachment": 0.0})
    ns = NervousSystem()
    ns.advance(t)
    for _ in range(40):
        t += 5000.0
        felt = ns.bodily(t)
        feelings = with_body.perceive(_calm_perceived(Soma(felt.arousal, felt.bond, felt.relief)))
        b = feelings.basic
        ns.on_feelings(t, fear=b["خوف"], anger=b["غضب"], sadness=b["حزن"], joy=b["سعادة"])
        assert feelings.basic == without.perceive(_calm_perceived(Soma())).basic
    assert with_body.feelings.basic["خوف"] < 0.01 and with_body.feelings.basic["غضب"] < 0.01
    ns.vitals(t + 20 * 60_000.0)
    assert ns.body.heart_bpm < 72.0


def test_لوزتُه_تتعلّم_الخوفَ_من_التصحيح_ويُطفئه_المدح() -> None:
    def heart_after_correction(ns: NervousSystem, t: float) -> float:
        ns.on_verdict(t, -1.0, -0.5)
        return ns.body.heart_bpm

    t = 1e6
    naive = heart_after_correction(NervousSystem(), t)
    ns = NervousSystem()
    for k in range(6):  # تصحيحاتٌ متباعدة (عشرُ دقائق) فيعود الجسدُ قبل كلٍّ منها
        heart_after_correction(ns, t + 600_000.0 * k)
    learned = ns.amygdala.weights[VERDICT_CUE]
    conditioned = heart_after_correction(ns, t + 600_000.0 * 6)
    assert learned > VERDICT_INNATE + 0.2 and conditioned > naive + 3.0
    for k in range(10):
        ns.on_verdict(t + 600_000.0 * (7 + k), 1.0, 0.3)
    assert ns.amygdala.extinction[VERDICT_CUE] > 0.3
    calmed = heart_after_correction(ns, t + 600_000.0 * 18)
    assert calmed < conditioned, "والمدحُ يُطفئه — كبحٌ متعلَّم"
    assert ns.amygdala.weights[VERDICT_CUE] >= learned, "والخوفُ نفسُه لا يُمحى"


def test_الساعةُ_لا_ترجع_بما_دُمج_سلفاً_وتبدأ_من_أساس_زمنٍ_آخر() -> None:
    ns = NervousSystem()
    ns.on_touch(1e6, x=0.5, y=0.5, force=0.0, duration_ms=0.0, shake=0.9)
    ahead = ns.save()["clock_ms"]
    assert ahead == pytest.approx(1e6 + 3000.0)
    ns.advance(1e6 + 100.0)
    assert ns.save()["clock_ms"] == ahead, "ثوانٍ دُمجت سلفاً لا تُدمَج ثانيةً"
    ns.advance(1.0)
    assert ns.save()["clock_ms"] == 1.0, "وقفزةٌ بعيدة إلى الوراء ساعةٌ أخرى"
    again = NervousSystem()
    ns.on_feelings(2.0, fear=0.5, anger=0.0, sadness=0.5, joy=0.0)
    again.load(json.loads(json.dumps(ns.save())))
    assert again.save()["tonic"] == pytest.approx(ns.save()["tonic"])


async def test_زبير_بعد_هزّةٍ_يخفق_قلبه_ولا_يقوله_ويصحّحه_أبوه_فيخفق(monkeypatch: pytest.MonkeyPatch) -> None:
    """كان يقول «قلبي يخفق بسرعة» في «كيفك؟» — حُذف (مبدأ «لا تمثيل»، 2026-10-18). والخفقانُ نفسُه يُقاس: هنا النبضُ لا العبارة."""
    import zubair.brain.brain as brain_module
    from zubair.brain.core.senses import RawBody
    from zubair.brain.core.types import Feedback

    clock = [1_700_000_000_000.0]
    monkeypatch.setattr(brain_module, "_wall_ms", lambda: clock[0])
    calm = await newborn(heritage=True)
    clock[0] += 10_000.0
    assert "قلب" not in (await calm.hear("كيفك؟", clock[0])).text

    shaken = await newborn(heritage=True)
    clock[0] += 10_000.0
    await shaken.hear("مرحبا", clock[0])
    for _ in range(3):
        clock[0] += 100.0
        shaken.feel(None, RawBody(accel=(25.0, 25.0, 35.0), lux=None), clock[0])
    clock[0] += 2000.0
    assert shaken.nervous.body.heart_bpm > calm.nervous.body.heart_bpm + 10, "الهزّةُ أخفقت قلبَه"
    assert "قلب" not in (await shaken.hear("كيفك؟", clock[0])).text, "ولا يقوله بعبارة"

    corrected = await newborn(heritage=True)
    for _ in range(5):
        clock[0] += 12_000.0
        await corrected.hear("شو القطة؟", clock[0])
        clock[0] += 6_000.0
        await corrected.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    clock[0] += 3000.0
    await corrected.hear("شو القطة؟", clock[0])
    assert corrected.nervous.body.heart_bpm > 90.0, "خوفُه وغضبُه من التصحيح المتكرّر يُخفقان قلبَه"
    assert "شعوره" in corrected.nervous.sensed


# ————— الواجهة —————


def _post_fields(path: str, **fields: str) -> dict:
    body = (
        b"".join(
            f'--x\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
            for key, value in fields.items()
        )
        + b"--x--\r\n"
    )
    status, _headers, payload = android_boot.request(
        "POST", f"{android_boot.ORIGIN}{path}", "multipart/form-data; boundary=x", body
    )
    assert status == 200, payload.decode("utf-8", "replace")
    return json.loads(payload)


def test_بطاقة_الجهاز_العصبي_تُرسَم_وتجربتها_تُحسَب(awake: None) -> None:
    done = _post_fields("/api/nerves/run", key="color")
    assert not done["bad"], done["toast"]
    panel = done["panel"]
    assert "جهازُه العصبي" in panel and 'id="nerve-report"' in panel
    assert "أرجواني" in panel
    unknown = _post_fields("/api/nerves/run", key="لا-شيء")
    assert unknown["bad"]


def test_فهرسُ_التجارب_يطابق_دوالَّها() -> None:
    """الأسماءُ في الفهرس الخفيف (`catalogue.py`) والدوالُّ في `experiments.RUNNERS`: لا اسمَ بلا دالّة ولا دالّةَ بلا اسم."""
    from zubair.brain.nervous import catalogue

    assert [e.key for e in catalogue.ENTRIES] == list(ex.RUNNERS), "ترتيبُ الأزرار ترتيبُ الدوالّ"
    assert {e.key: (e.title, e.layer) for e in ex.CATALOGUE} == {e.key: (e.title, e.layer) for e in catalogue.ENTRIES}


def test_التجاربُ_لا_تُحمَّل_عند_الإقلاع() -> None:
    """البطاقةُ تُرسَم من الفهرس الخفيف، والتجاربُ (نحو أربعة آلاف سطر) تُحمَّل عند أوّل ضغطة — 2026-10-13."""
    import subprocess
    import sys

    probe = (
        "import sys, zubair.brain.brain, zubair.web.app; "
        "print(sorted(m for m in ('experiments', 'membrane', 'pathway', 'synapse', 'perception', 'consciousness') "
        "if f'zubair.brain.nervous.{m}' in sys.modules))"
    )
    loaded = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True).stdout.strip()
    assert loaded == "[]", f"حُمِّلت عند الإقلاع: {loaded}"
