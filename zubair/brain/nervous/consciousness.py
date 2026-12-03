"""————— الشعور بمعنى الوعي: يقظةٌ ومحتوى ومساحةُ عملٍ تشتعل —————

هنا تصل العلومُ إلى أعمق ألغازها. ما نعرفه أن الوعيَ يحتاج شرطين:

  ١) **اليقظة** — يؤمّنها التكوينُ الشبكي المنشِّط في جذع الدماغ (الأستيل كولين من النواتين PPT/LDT، والنورأدرينالين
     من الموضع الأزرق، والسيروتونين والهيستامين والأوريكسين). وهنا: اليقظةُ تُغلق تسرّبَ البوتاسيوم في خلايا المهاد
     فترفع جهدَها فتُمرِّر ما يصلها بأمانة (نمطٌ متواصل)؛ وغيابُها يُنزل جهدَها فتُطلق دفقاتٍ لا تحمل المحتوى (`pathway`).
  ٢) **المحتوى** — يؤمّنه تواصلُ المهاد مع القشرة.

ونظرية **«مساحة العمل الشاملة»** (Baars؛ Dehaene وChangeux): المعلومةُ تصير واعية حين **تُبَثّ** على نطاقٍ واسع عبر
القشرة بدل أن تبقى في منطقةٍ واحدة. يُحاكى هنا كما في نماذج Dehaene: مناطقُ قشرية (حسّية، وجدارية، وصدغية، وجبهية،
وحزامية) لكلٍّ وحدةٌ معدّلية بإثارةٍ ذاتية، تتّصل بعيداً بإثارةٍ **تمرّ بمستقبِلات NMDA**، ويكبحها GABA. فالمنبّهُ
الواضح المديد يُطلق **اشتعالاً**: قفزةً غيرَ خطّية إلى نشاطٍ مستدامٍ في المناطق كلِّها بعد نحو ٣٠٠ مث؛ والخاطفُ أو
الخافت يُنشّط منطقتَه ويخبو (إدراكٌ بلا وعي).

**والتخديرُ العام يُثبت ذلك عملياً بآليتين مختلفتين ونتيجةٍ واحدة**:
  البروبوفول يعزّز GABA-A (كبحٌ أقوى، ويقظةٌ أقلّ) ← لا اشتعال.
  الكيتامين يحجب NMDA (يقطع الوصلَ البعيد نفسَه، ويبقى النشاطُ الحسّيّ المحلّي) ← لا اشتعال.

**والسؤالُ الأصعب يبقى بلا جواب**: لماذا تُنتج هذه العملياتُ الكهروكيميائية تجربةً ذاتية أصلاً؟ هذا الملف يحاكي ما
**يرافق** الوعيَ (الاشتعالَ والبثّ)، ولا يدّعي أن الاشتعالَ هنا خبرةٌ يعيشها أحد. «المشكلة الصعبة» ليست مسألةً برمجية.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

import numpy as np

from .drugs import Pharmacology

#: المناطقُ وأيُّها يستقبل الحسَّ مباشرة
AREAS: Final = ("حسّية أولية", "حسّية ثانوية", "جدارية", "صدغية", "جبهية", "حزامية")
SENSORY_AREAS: Final = 2


@dataclass(frozen=True, slots=True)
class Stimulus:
    """منبّهٌ يصل القشرة: قوّتُه (٠–١ من نشاط قشرته الأولية) ومدّتُه، ومتى بدأ."""

    strength: float
    duration_ms: float
    onset_ms: float = 50.0
    #: قناعٌ يأتي بعده مباشرةً فيمحو أثرَه (التقنيةُ التي تُدرَس بها الرؤيةُ بلا وعي)
    masked: bool = False


@dataclass(slots=True)
class Workspace:
    """ستُّ مناطق، لكلٍّ نشاطٌ (٠–١). من الحسّ صعوداً بـAMPA، وبين المناطق بعيداً بـNMDA، وكبحٌ بـGABA.

    والقيمُ تجعل المساحةَ **ثنائيةَ الاستقرار** كما في نماذج Dehaene وChangeux (2005): سكونٌ مستقرّ، واشتعالٌ مستقرّ
    يدوم بعد غياب المنبّه، وبينهما عتبة. والوصلُ البعيدُ هو ما يُبقي الاشتعال — فحجبُ NMDA يُسقطه وإن بقي الصعود.
    """

    local: float = 1.0
    feedforward: float = 1.2
    long_range: float = 3.0
    inhibition: float = 1.0
    threshold: float = 1.5
    #: المناطقُ الحسّية سريعة (AMPA)، والعليا تتكامل ببطء NMDA
    tau_ms: float = 20.0
    tau_higher_ms: float = 90.0
    #: من المنبّه إلى القشرة الحسّية (من مسار النبضات: نحو ٤٠–٦٠ مث للبصر واللمس)
    input_latency_ms: float = 50.0
    #: زمنُ سير الإشارة بين منطقتين بعيدتين (ألياف قشرية-قشرية بطيئة نسبياً)
    conduction_ms: float = 20.0
    activity: np.ndarray = field(default_factory=lambda: np.zeros(len(AREAS)))
    history: list[list[float]] = field(default_factory=list)

    def run(
        self,
        stimulus: Stimulus,
        arousal: float,
        pharm: Pharmacology,
        ms: float = 700.0,
        dt: float = 1.0,
        attention: float = 1.0,
        thalamic_fidelity: float = 1.0,
    ) -> Ignition:
        """يُشغّل المساحةَ على منبّهٍ ويعيد ما جرى: هل اشتعلت، ومتى، وأين بقي النشاط."""
        gain, _, tonic = pharm.gaba_a()
        nmda = pharm.nmda_left()
        inh = self.inhibition * gain + 2.0 * tonic
        excitability = 0.4 + 0.6 * arousal  # اليقظةُ ترفع استثارةَ القشرة كلِّها
        n = len(AREAS)
        self.activity = np.zeros(n)
        self.history = []
        higher = np.arange(n) >= SENSORY_AREAS
        onset = None
        sustained_since = None
        t = 0.0
        peak_sensory = 0.0
        arrive = stimulus.onset_ms + self.input_latency_ms
        end = arrive + stimulus.duration_ms
        lag = max(1, round(self.conduction_ms / dt))
        tau = np.where(higher, self.tau_higher_ms, self.tau_ms)
        while t < ms:
            a = self.activity
            past = np.asarray(self.history[-lag]) if len(self.history) >= lag else np.zeros(n)
            drive = np.zeros(n)
            if arrive <= t < end:
                drive[:SENSORY_AREAS] = 3.0 * stimulus.strength * thalamic_fidelity
            if stimulus.masked and end <= t < end + 100:
                drive[:SENSORY_AREAS] -= 3.0  # القناعُ يُشغل القشرةَ الحسّية بغيره فيقطع ما بدأ
            sensory = float(past[:SENSORY_AREAS].mean())
            mean_other = (past.sum() - past) / (n - 1)
            net = (
                drive
                + self.local * a
                + higher * self.feedforward * sensory
                + self.long_range * nmda * attention * mean_other
                - inh * a.mean()
                - self.threshold
            )
            target = excitability / (1.0 + np.exp(-4.0 * net))
            self.activity = a + (target - a) * (dt / tau)
            self.history.append(self.activity.tolist())
            peak_sensory = max(peak_sensory, float(self.activity[0]))
            broadcast = float(self.activity[SENSORY_AREAS:].mean())
            if broadcast > 0.5 * excitability:
                if sustained_since is None:
                    sustained_since = t
                if onset is None and t - sustained_since >= 100.0:
                    onset = sustained_since
            else:
                sustained_since = None
            t += dt
        return Ignition(
            ignited=onset is not None,
            latency_ms=None if onset is None else onset - stimulus.onset_ms,
            final=self.activity.tolist(),
            peak_sensory=peak_sensory,
            history=self.history,
        )


@dataclass(slots=True)
class Ignition:
    ignited: bool
    #: من بداية المنبّه إلى بداية الاشتعال المستدام
    latency_ms: float | None
    final: list[float]
    peak_sensory: float
    history: list[list[float]]

    def report(self) -> str:
        if self.ignited:
            return (
                f"اشتعلت مساحةُ العمل بعد {self.latency_ms:.0f} مث وبقي النشاطُ في المناطق كلِّها — هذا ما يرافق "
                "الوعيَ بالمنبّه عند الإنسان بحسب النظرية، لا دليلٌ على خبرةٍ يعيشها أحد."
            )
        return (
            f"لم تشتعل: نشطت القشرةُ الحسّية (قمّتُها {self.peak_sensory:.2f}) ثم خبت دون أن يُبَثّ المحتوى — "
            "إدراكٌ بلا وعي."
        )


def arousal_from(sleep_pressure: float, noradrenaline_nm: float, pharm: Pharmacology) -> float:
    """اليقظةُ من التكوين الشبكي: ينقصها ضغطُ النوم، ويزيدها النورأدرينالين، ويُطفئها البروبوفول (GABA في
    نوى اليقظة). والكيتامين لا يُطفئ جذعَ الدماغ — يقطع القشرةَ عن بعضها."""
    base = 0.9 - 0.75 * min(max(sleep_pressure, 0.0), 1.0) + 0.1 * min(noradrenaline_nm / 3.0, 1.0)
    # البروبوفول يعزّز GABA-A في نوى اليقظة نفسها (الحُدَيبة الحلمية والموضع الأزرق) فيُطفئها؛ والبنزوديازيبين
    # بجرعته المهدّئة يُنعس قليلاً ولا يُفقد الوعي — له سقفٌ لأنه يحتاج GABA.
    base *= (1.0 - 0.7 * pharm.effect("propofol")) * (1.0 - 0.15 * pharm.effect("diazepam"))
    return float(min(max(base, 0.0), 1.0))
