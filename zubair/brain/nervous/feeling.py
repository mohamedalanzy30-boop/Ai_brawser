"""————— الشعور بمعنى العاطفة: دوائرُ تتعاون، ونواقلُ تعدّلها —————

العاطفةُ تنتج عن دوائر في الجهاز الحوفي تتعاون معاً، لا عن مادّةٍ واحدة:

- **اللوزة** تكشف التهديد بسرعة. لها **طريقٌ قصير** من المهاد مباشرةً (خشنٌ سريع) و**طريقٌ طويل** عبر القشرة (دقيقٌ
  بطيء). فتقفز من «حبل» قبل أن تدرك قشرتُك أنه ليس أفعى — ثم تكبحها القشرةُ الجبهية حين تعرف.
- **الوطاء** يحوّل العاطفةَ إلى جسد: الجهازُ الودّي (نبضٌ أسرع وتعرّق في ثانية)، ولبُّ الكظر يُفرز **الأدرينالين** (في
  ثوانٍ، ويبقى دقائق)، ومحورُ **CRH ← ACTH ← الكورتيزول** (في دقائق، ويعود الكورتيزول فيكبح ما أفرزه).
- **الجزيرة** تقرأ حالَ الجسم — النبضَ والعرق — فيُحَسّ الخفقانُ قلقاً أو حماساً بحسب ما يُقدَّر أنه سببُه.
- **القشرة الجبهية الأمامية** (البطنية الإنسية) تنظّم وتكبح عبر خلايا كابحة في اللوزة (ITC).

والنواقلُ المعدِّلة تُغيّر **كسبَ** هذه الدوائر، ولكلٍّ مصدرٌ يُطلق ونقّالٌ يستردّ:

  الدوبامين (VTA)        الرغبةُ وتوقّعُ المكافأة: يقفز لما هو أحسنُ من المتوقَّع، ويهبط لما خاب — خطأُ تنبّؤ يتعلّم.
  الإندورفين (PAG/الوطاء)  الاستمتاعُ وتخفيفُ الألم: على مستقبِلات μ نفسِها التي يعمل عليها المورفين.
  السيروتونين (النواة الرَّفية)  المزاج؛ وعليه تعمل مثبّطاتُ استرداده — ويتأخّر أثرُها أسابيع حتى تكلّ مستقبِلاتُ 5-HT1A الذاتية.
  النورأدرينالين (الموضع الأزرق)  اليقظة.
  الأوكسيتوسين (الوطاء)    التعلّقُ والثقة: يُفرَز باللمس الحنون ويُخفّض استجابةَ اللوزة.
  GABA                    التهدئة؛ وعليه تعمل البنزوديازيبينات.

**ولا مادّةَ واحدةٌ تساوي عاطفةً واحدة**: الحالُ تُبنى من الدوائر — كم يُحَسّ الجسدُ مستثاراً، وهل ما يجري حسنٌ أم سيّئ —
والنواقلُ تعدّل الكسب. (وكان هنا `Appraisal` يسمّي الحالَ باسم شعورٍ من أمثلةٍ مكتوبة باليد، بلا مُنادٍ؛ حُذف 2026-10-18 بمبدأ
«لا تمثيل»: جدولٌ يربط حالاً باسم شعور، ويصير تمثيلاً إن وُصل بكلامه.)

**ما يتعلّم** (قاعدة «تعلّمُ الآلة أوّلاً»): مشبكُ المهاد على اللوزة يتعلّم الخوفَ بقاعدةٍ هيبيّة تحتاج NMDA (فالكيتامين
يمنع التعلّم)، والدوبامينُ خطأُ تنبّؤ زمنيّ (TD) يتعلّم متى تأتي المكافأة.
والثوابتُ الزمنية (عمرُ الكورتيزول، وسرعةُ القلب) قياساتٌ على البشر لا قرارات.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from .drugs import Pharmacology


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


# ————— الجسد: الجهازُ الودّي ولبُّ الكظر ومحورُ الكورتيزول —————


@dataclass(slots=True)
class Body:
    """ما يقيسه الطبيبُ وما تقرؤه الجزيرة. الوحداتُ سريرية والأرقامُ القاعدية لبالغٍ مستريح صباحاً."""

    heart_bpm: float = 70.0
    #: موصليةُ الجلد (ميكروسيمنز): العرقُ يرفعها، وتُقاس بها «استجابةُ الجلد الكهربائية»
    skin_us: float = 2.0
    #: الأدرينالين في البلازما (بيكوغرام/مل)
    adrenaline_pg: float = 30.0
    #: CRH في الدوران البابي (وحدةٌ نسبية، ١ قاعدي)
    crh: float = 1.0
    #: ACTH في البلازما (بيكوغرام/مل)
    acth_pg: float = 20.0
    #: الكورتيزول في البلازما (ميكروغرام/دسل)
    cortisol_ug: float = 12.0
    #: النبرةُ الودّية (٠–١): ما يصل القلبَ والغددَ العرقية من الأعصاب الودّية الآن
    sympathetic: float = 0.0


#: ثوابتُ زمنية مقيسة على البشر (بالثواني)
SYMPATHETIC_TAU: Final = 0.6  # انسحابُ المبهم ونبضةُ الودّي: القلبُ يتسارع في أقلّ من ثانية
SKIN_LATENCY_TAU: Final = 2.0  # استجابةُ الجلد: كمونٌ ١–٣ ث
ADRENALINE_RISE_TAU: Final = 4.0
ADRENALINE_HALF_LIFE: Final = 150.0  # دقيقتان ونصف
ACTH_HALF_LIFE: Final = 600.0  # نحو ١٠ دقائق
CORTISOL_HALF_LIFE: Final = 4200.0  # نحو ٧٠ دقيقة
CRH_TAU: Final = 30.0  # عصبونات PVN تُطلق فوراً، وCRH يبلغ الدورانَ البابي في دقيقة


def _decay(half_life: float, dt: float) -> float:
    return math.exp(-dt * math.log(2.0) / half_life)


def _approach(value: float, target: float, rise_tau: float, half_life: float, dt: float) -> float:
    """هرمونٌ يصعد بإفرازه (ثابتُ زمنٍ قصير) وينزل بإزالته (نصفُ عمره) — والصعودُ والنزولُ عمليّتان مختلفتان."""
    if target > value:
        return target + (value - target) * math.exp(-dt / rise_tau)
    return target + (value - target) * _decay(half_life, dt)


def body_step(body: Body, drive: float, dt: float, hpa: float = 0.0) -> None:
    """الوطاءُ يحرّك الجسد بما تُخرجه اللوزة (`drive` ٠–١): أعصابٌ في ثانية، وأدرينالين في ثوانٍ، وكورتيزول في دقائق.

    و`hpa`: ما يدفع عصبوناتِ CRH في النواة جانب البطينية **بلا** إنذارٍ ودّي — الكربُ الاجتماعي (أن يُقيَّم المرءُ
    ويُخطَّأ بلا حيلةٍ له) يرفع الكورتيزول ولا يكاد يحرّك القلب (Dickerson وKemeny 2004).
    """
    body.sympathetic += (drive - body.sympathetic) * min(1.0, dt / SYMPATHETIC_TAU)
    body.adrenaline_pg = _approach(
        body.adrenaline_pg, 30.0 + 470.0 * body.sympathetic, ADRENALINE_RISE_TAU, ADRENALINE_HALF_LIFE, dt
    )
    adrenal = (body.adrenaline_pg - 30.0) / 470.0
    heart_target = 70.0 + 45.0 * body.sympathetic + 20.0 * adrenal
    body.heart_bpm += (heart_target - body.heart_bpm) * min(1.0, dt / 1.0)
    skin_target = 2.0 + 8.0 * body.sympathetic
    body.skin_us += (skin_target - body.skin_us) * min(1.0, dt / SKIN_LATENCY_TAU)
    # محور HPA بكبحٍ راجع من الكورتيزول على CRH وعلى ACTH (مستقبِلات الغلوكوكورتيكويد)
    feedback = 1.0 / (1.0 + max(body.cortisol_ug - 12.0, 0.0) / 8.0)
    crh_target = (1.0 + 5.0 * min(drive + hpa, 1.0)) * feedback
    body.crh += (crh_target - body.crh) * min(1.0, dt / CRH_TAU)
    body.acth_pg = _approach(body.acth_pg, 20.0 * body.crh * feedback, 90.0, ACTH_HALF_LIFE, dt)
    body.cortisol_ug = _approach(
        body.cortisol_ug, 12.0 * (body.acth_pg / 20.0) ** 0.7, 420.0, CORTISOL_HALF_LIFE, dt
    )


# ————— النواقلُ المعدِّلة —————


@dataclass(slots=True)
class Modulators:
    """تراكيزُ خارج الخلايا (نانو مول). كلٌّ يُفرَز بقدر ما تُطلق نواتُه ويُستردّ بنقّاله."""

    dopamine_nm: float = 20.0
    serotonin_nm: float = 5.0
    noradrenaline_nm: float = 1.0
    endorphin_nm: float = 1.0
    oxytocin_pm: float = 5.0
    #: حساسيةُ مستقبِلات 5-HT1A الذاتية في النواة الرَّفية (١ طبيعية) — تكلّ ببقاء السيروتونين مرتفعاً أسابيع
    autoreceptor: float = 1.0


def modulators_step(
    mod: Modulators,
    *,
    dopamine_burst: float,
    arousal: float,
    pain: float,
    stress: float,
    gentle_touch: float,
    pharm: Pharmacology,
    dt: float,
) -> None:
    """خطوةٌ بالثواني. القيمُ القاعدية والثوابتُ من قياساتٍ بالغسيل الدقيق (microdialysis) — رتبُ مقدار."""
    # الدوبامين: نبرةٌ ثابتة ودفقاتٌ مرحلية؛ يستردّه DAT في نحو ١٠٠ مث
    mod.dopamine_nm = 20.0 + (mod.dopamine_nm - 20.0) * math.exp(-dt / 0.1) + 200.0 * dopamine_burst
    # السيروتونين: النواةُ الرَّفية تُطلق بقدرٍ تكبحه مستقبِلاتُها الذاتية، وSERT يستردّه (والمثبّطُ يُبطئه)
    reuptake = pharm.serotonin_reuptake_left()
    raphe = 1.0 / (1.0 + 3.0 * mod.autoreceptor * max(mod.serotonin_nm - 5.0, 0.0) / 5.0)
    target_5ht = 5.0 * raphe / max(reuptake, 0.05)
    mod.serotonin_nm += (target_5ht - mod.serotonin_nm) * min(1.0, dt / 2.0)
    # النورأدرينالين: الموضعُ الأزرق يُطلق مع اليقظة والإنذار
    target_ne = 0.3 + 3.0 * arousal
    mod.noradrenaline_nm += (target_ne - mod.noradrenaline_nm) * min(1.0, dt / 1.0)
    # الإندورفين: يُفرَز مع الألم والكرب الشديد (تسكينٌ بالكرب) ويُهضَم في دقائق
    mod.endorphin_nm += dt * (8.0 * pain + 4.0 * stress) - (mod.endorphin_nm - 1.0) * (
        1.0 - _decay(300.0, dt)
    )
    # الأوكسيتوسين: اللمسُ الحنون (ألياف C اللمسية ← الجزيرة ← الوطاء)
    # نحو الضعف بعد دقائق من التدليك (المقيسُ في البلازما ١–١٠ بيكومول، ويرتفع ضعفين تقريباً) ونصفُ عمرٍ عشرون دقيقة
    mod.oxytocin_pm += dt * 0.08 * gentle_touch - (mod.oxytocin_pm - 5.0) * (1.0 - _decay(1200.0, dt))


# ————— اللوزة: طريقان، وتعلّمُ الخوف —————


@dataclass(slots=True)
class Amygdala:
    """النواةُ الجانبية (LA) تستقبل والمركزية (CeA) تُخرج، وبينهما خلايا ITC الكابحة تحرّكها القشرةُ الجبهية.

    `weights`: قوّةُ مشبك المهاد على LA لكل منبّهٍ يُعرَف شكلُه الخشن. بعضُها **فطريٌّ مُهيَّأ** (الأفعى والعنكبوت
    والوجه الغاضب يُخيف أسرعَ من غيره — Öhman) وبعضُها **يُتعلَّم** بالاقتران مع الألم.
    """

    weights: dict[str, float] = field(default_factory=lambda: {"شكل أفعى": 0.9, "وجه غاضب": 0.6})
    la: float = 0.0
    cea: float = 0.0
    itc: float = 0.0
    #: ما تعلّمه الكبحُ الجبهي (الإطفاء): تعلّمٌ جديد فوق الخوف لا محوٌ له
    extinction: dict[str, float] = field(default_factory=dict)

    def step(
        self,
        coarse: dict[str, float],
        cortical_threat: float,
        safety: float,
        pharm: Pharmacology,
        oxytocin_pm: float,
        dt: float,
    ) -> float:
        """خطوةٌ بالثواني. `coarse`: ما يصل من المهاد مباشرةً الآن، و`cortical_threat`: ما قرّرته القشرةُ أنه خطر."""
        low_road = sum(self.weights.get(k, 0.0) * v for k, v in coarse.items())
        extinguished = sum(self.extinction.get(k, 0.0) * v for k, v in coarse.items())
        la_target = low_road + 0.8 * cortical_threat
        self.la += (la_target - self.la) * min(1.0, dt / 0.02)
        self.itc += (safety + extinguished - self.itc) * min(1.0, dt / 0.1)
        gain, _, _ = pharm.gaba_a()
        calm = 1.0 / gain  # GABA-A المعزَّز يُخفّض استثارةَ CeA (البنزوديازيبين يهدّئ)
        bonding = 1.0 / (1.0 + max(oxytocin_pm - 5.0, 0.0) / 10.0)
        cea_target = _sigmoid(6.0 * (self.la * calm * bonding - 0.9 * self.itc) - 3.0)
        self.cea += (cea_target - self.cea) * min(1.0, dt / 0.1)
        return self.cea

    def condition(self, cue: str, pain: float, pharm: Pharmacology, rate: float = 0.25) -> float:
        """اقترانُ المنبّه بالألم يقوّي مشبكه على LA — تقويةٌ طويلة الأمد تحتاج NMDA (فالكيتامين يمنعها)."""
        w = self.weights.get(cue, 0.0)
        dw = rate * pain * pharm.nmda_left() * (1.2 - w)
        self.weights[cue] = w + dw
        return dw

    def extinguish(self, cue: str, rate: float = 0.15) -> None:
        """المنبّهُ بلا ألم مرّةً بعد مرّة: يتعلّم الكبحُ الجبهي أنه آمنٌ الآن — والخوفُ نفسُه لا يُمحى."""
        e = self.extinction.get(cue, 0.0)
        self.extinction[cue] = e + rate * (self.weights.get(cue, 0.0) - e)


# ————— الدوبامين: خطأُ التنبّؤ بالمكافأة —————


@dataclass(slots=True)
class RewardPrediction:
    """تعلّمٌ بالفرق الزمني (TD): قيمةٌ لكل لحظةٍ بعد الإشارة، والدوبامين = المكافأة + القيمةُ الآتية − القيمةُ الحاضرة.

    في أول التجارب يقفز الدوبامين عند المكافأة؛ وبعد التعلّم ينتقل إلى الإشارة التي تُنبئ بها، ويصمت عند المكافأة
    المتوقَّعة، **ويهبط** إن غابت (Schultz وDayan وMontague 1997).
    """

    steps: int = 10
    values: np.ndarray = field(default_factory=lambda: np.zeros(11))
    rate: float = 0.3

    def trial(self, reward_at: int | None, magnitude: float = 1.0, learn: bool = True) -> np.ndarray:
        """تجربةٌ: إشارةٌ في اللحظة ٠ ومكافأةٌ في `reward_at` (أو لا مكافأة). يعيد الدوبامينَ لحظةً بلحظة (−١ إلى ١)."""
        v = self.values
        delta = np.zeros(self.steps + 1)
        # قبل الإشارة لا يُتوقَّع شيء؛ ظهورُها انتقالٌ من صفرٍ إلى قيمتها الأولى
        delta[0] = v[0] - 0.0
        for t in range(self.steps):
            reward = magnitude if reward_at is not None and t + 1 == reward_at else 0.0
            delta[t + 1] = reward + v[t + 1] - v[t]
            if learn:
                v[t] += self.rate * delta[t + 1]
        return np.clip(delta, -1.0, 1.0)


# ————— الجزيرة: الجسدُ كما يُحَسّ —————


def felt_arousal(body: Body) -> float:
    """ما تقرؤه الجزيرة: النبضُ والعرقُ مطبَّعين إلى ٠–١ — الجسدُ كما يُحَسّ لا كما هو حرفاً."""
    heart = (body.heart_bpm - 70.0) / 50.0
    skin = (body.skin_us - 2.0) / 8.0
    return float(min(max(0.6 * heart + 0.4 * skin, 0.0), 1.0))
