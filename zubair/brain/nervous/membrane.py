"""————— الغشاء: من أين تأتي كهرباءُ العصب —————

الخلية العصبية في الراحة شحنتُها نحو −٧٠ ملّي فولت. والسببُ ليس رقماً يُكتب بل **تراكيز**:
الصوديوم خارجها أكثر بعشر مرّات، والبوتاسيوم داخلها أكثر بخمسٍ وثلاثين — فلكلّ أيونٍ جهدُ توازن
(نِرنست) يدفعه نحوه، والغشاءُ في الراحة أنفذُ للبوتاسيوم فيقف قريباً من جهده. وما يحفظ التراكيزَ من
أن تتساوى مع الزمن **مضخّةُ الصوديوم-البوتاسيوم** (Na⁺/K⁺-ATPase): تُخرج ٣ صوديوم وتُدخل ٢
بوتاسيوم بجزيء ATP واحد. فهي لا «تصنع» الجهد مباشرةً إلا قليلاً (تُخرج شحنةً موجبة صافية في كلّ دورة)،
بل تُبقي الفرقَ الذي يصنعه.

فإذا رفع منبّهٌ الشحنة إلى العتبة (نحو −٥٥) انفتحت قنواتُ الصوديوم المبوّبة بالجهد فاندفع الصوديوم إلى
الداخل وارتفعت الشحنةُ فوق الصفر — **جهدُ الفعل** — ثم انغلقت بوابةُ التعطيل (h) وانفتحت قنواتُ البوتاسيوم
(n) فعادت سالبة. «الكلّ أو لا شيء»: النبضةُ لا تكبر بكبر المنبّه، يكبر **عددُها في الثانية**.

———— النموذج ————

هودجكن–هكسلي بالصيغة التي يستعملها Traub وPospischil (2008) لخلايا القشرة والمهاد:

  C dV/dt = I_خارجي − Σ g·(V − E)
  I_Na = g_Na m³h (V − E_Na)      I_K = g_K n⁴ (V − E_K)
  I_M  = g_M p (V − E_K)          تكيّفٌ بطيء: لماذا يبطؤ إطلاقُ عصبٍ أمام منبّهٍ ثابت
  I_T  = g_T s∞² u (V − E_Ca)     كالسيوم المهاد: نمطُه الدَّفقي حين ينخفض جهدُه (النوم والتخدير)
  تسرّبُ صوديومٍ وتسرّبُ بوتاسيومٍ منفصلان، ومضخّةٌ تعادلهما فيثبت التركيز.

والتراكيزُ تتغيّر بما يعبر الغشاء فعلاً (الصوديوم الداخل في كل نبضة، وما تُخرجه المضخّة)، فتتغيّر بها
E_Na وE_K. ولهذا تُحسَب كلفةُ النبضة بجزيئات ATP من الأيونات التي عبرت لا من رقمٍ مفروض.

**وكثافةُ قنوات الصوديوم في الجسم أدنى ممّا في نماذج Traub الأصلية** (٢٠–٢٥ لا ٥٦ ملّي سيمنز/سم²)، وهذا
مقيسٌ لا تجميل: أغلبُ قنوات الصوديوم في الخلية الحقيقية في **القطعة الأولى من المحور** لا في جسمها. قِيس أن
كثافة ٥٦ مع E_Na = +٦٧ (من التراكيز) ترفع القمّة إلى +٦٤ — قريباً من جهد توازن الصوديوم، ولا يُسجَّل مثلُه من
خلايا القشرة — وبـ٢٠ تنزل إلى نحو +٤٠ ويبقى الإطلاقُ عند ضعفي العتبة بين ٣٠ و٥٠ هرتز. وجُرِّب قبلها تغصّنٌ
سلبيٌّ موصولٌ بالجسم فلم يُنزل القمّة (+٥٨) ورفع الإطلاقَ إلى ٢٩٠ هرتز بقاعٍ لا يبلغ −٥٧ — فأُسقط.

**لماذا لا يتعلّم شيءٌ في هذا الملف** (قاعدة «تعلّمُ الآلة أوّلاً»): ما هنا ثوابتُ طبيعةٍ مقيسة — حركيّاتُ
قنواتٍ قاسها هودجكن وهكسلي على محور الحبّار (1952) ومن بعدهما على خلايا الثدييات، وتراكيزُ أيوناتٍ في
السائل الدماغي. لو تعلّمت لابتعدت عن الأحياء التي تحاكيها، وليس فيها قرارٌ يُفضَّل. التعلّمُ في هذه الحزمة
حيث يتعلّم الدماغُ الحقيقي: في المشابك (`limbic`، تكييفُ الخوف) وفي التنبّؤ (`perception`).

———— الحساب على الجوال ————

بأويلر الأُسّي (Rush–Larsen): لكل بوابةٍ وللجهد نفسه حلٌّ أُسّيٌّ على الخطوة، فيبقى مستقرّاً بأيّ خطوة. ومعدّلاتُ
البوابات **جداولُ** محسوبةٌ مرّةً لكل خطوة (كما يفعل NEURON) لا أُسّياتٌ في كل خطوة. والخلايا كلُّها في
**نسيجٍ واحد** (`Tissue`) يُحسَب متّجهاً، والجمهرةُ شريحةٌ منه. وحين يسكن النسيجُ كلُّه (لا مُدخلَ ولا ضجيجَ
ولا جهدَ قرب العتبة) يخطو بخطوةٍ خشنة بالمعادلات نفسها — فانتظارُ نبضةٍ تسير ثانيةً في ليف ألمٍ بطيء لا يكلّف
أربعين ألف خطوة.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final, Literal

import numpy as np

# ————— ثوابتُ الفيزياء —————

FARADAY: Final = 96485.332  # كولوم لكل مول
GAS: Final = 8.314462  # جول لكل مول لكل كلفن
BODY_KELVIN: Final = 310.15  # ٣٧ درجة مئوية
#: RT/F بالملّي فولت عند حرارة الجسم: ٢٦٫٧ — به تُحسَب جهودُ التوازن كلُّها
RT_F: Final = GAS * BODY_KELVIN / FARADAY * 1000.0
ELEMENTARY: Final = 1.602176634e-19  # شحنةُ الإلكترون بالكولوم

#: الخطوة بالملّي ثانية. قِيس أن ٠٫٠٥ تُعطي ما تُعطيه ٠٫٠٢٥ حرفاً، وأن ٠٫١ تُعطي ما تُعطيه ٠٫٠٥ في أربعة أنواعٍ من
#: الخلايا وثلاثة تيّارات: عددُ النبضات نفسُه أو بفرق نبضةٍ في ٥٠٠ مث، وأوّلُها بفرق ٠٫١ مث، والقمّةُ بفرق ١٫٥ ملّي
#: فولت — فأويلرُ الأُسّي يحلّ البوابات بدقّة، والخطوةُ الأقصر تُضاعف الكلفة على الجوال بلا فرقٍ يُرى.
DT: Final = 0.1
#: الخطوةُ حين يسكن النسيج كلُّه — والمعادلاتُ نفسُها، فلا شيء يُقفَز إلا الزمن.
QUIET_DT: Final = 0.5
#: تُعاد جهودُ التوازن من التراكيز كلَّ هذا العدد من الخطوات (مث واحدة): التراكيزُ تتغيّر في ثوانٍ لا في جزءٍ من المث
IONS_EVERY: Final = 10

#: عبورُ هذا الجهد صعوداً نبضة. تحت القمّة بكثير وفوق كلّ ما تبلغه الراحة.
SPIKE_MV: Final = -20.0


@dataclass(frozen=True, slots=True)
class Ions:
    """تراكيزُ الأيونات بالملّي مول في خلية عصبية لثديي (السائل الدماغي الشوكي خارجها)."""

    na_out: float = 145.0
    na_in: float = 12.0
    k_out: float = 4.0
    k_in: float = 140.0
    cl_out: float = 110.0
    cl_in: float = 8.0
    ca_out: float = 2.0
    ca_in: float = 1e-4  # ١٠٠ نانو مول


ION_DEFAULTS: Final = Ions()


def nernst(valence: int, outside: float | np.ndarray, inside: float | np.ndarray) -> np.ndarray:
    """جهدُ التوازن بالملّي فولت: الجهدُ الذي يوازن فيه دفعُ الكهرباء دفعَ التركيز."""
    return RT_F / valence * np.log(np.asarray(outside, dtype=float) / np.asarray(inside, dtype=float))


#: جهدُ توازن الكلور (−٧٠): إليه يشدّ GABA-A الغشاء — فهو كابحٌ لأنه عند الراحة أو تحتها
E_CL: Final = float(nernst(-1, ION_DEFAULTS.cl_out, ION_DEFAULTS.cl_in))
#: جهدُ الكالسيوم بنِرنست (+١٣٣) عالٍ؛ والفعّالُ في نماذج المهاد أدنى لأن القناة تُنفذ غيره قليلاً
E_CA: Final = 120.0
#: القنواتُ غيرُ الانتقائية للكاتيونات (AMPA وNMDA وTRPV1 وPiezo2) تنعكس قرب الصفر
E_CATION: Final = 0.0
#: ثابتُ زمن تيّار M الأقصى (Pospischil 2008)
TAU_M_MAX: Final = 608.0


@dataclass(frozen=True, slots=True)
class NeuronKind:
    """نوعُ خلية: موصِّلياتُها بالملّي سيمنز لكل سم² من جسمها، وهندستُها."""

    name: str
    g_na: float = 56.0
    g_k: float = 6.0
    g_m: float = 0.075
    g_t: float = 0.0
    #: إزاحةُ العتبة في معادلات Traub: أدنى = خليةٌ أسهلُ إطلاقاً
    v_t: float = -63.0
    #: مجموعُ موصّلية التسرّب (صوديوم + بوتاسيوم)
    g_leak: float = 0.1
    #: جهدُ الراحة الذي تُوازَن عليه المضخّةُ والتسرّب
    v_rest: float = -70.0
    #: قطرُ الجسم أو المحور بالميكرومتر: منه حجمُ الخلية لكل سم² من غشائها، فيه تتراكم الأيونات
    diameter_um: float = 20.0
    shape: Literal["soma", "axon"] = "soma"


# أنواعٌ تُستعمَل في الحزمة. والفرقُ بينها موصّلياتٌ وهندسة — لا معادلةٌ أخرى.
PYRAMIDAL: Final = NeuronKind("هرمية قشرية", g_na=20.0, g_k=15.0)
#: نهايةُ عصبٍ حسّيّ يحمل اللمس (Aβ): محورٌ مُغمَدٌ لا يكاد يتكيّف
SENSORY_AB: Final = NeuronKind("عصب لمس Aβ", g_na=25.0, g_k=20.0, g_m=0.02, diameter_um=10.0, shape="axon")
#: ليفُ ألمٍ غيرُ مُغمَد (C): رفيعٌ جداً (ميكرومتر)، فيتراكم فيه الصوديوم سريعاً
#: والتكيّفُ فيه قويّ (g_M = ٠٫٦): قِيس أن ٠٫٠٥ تجعله يقفز إلى ١٥٠ نبضة/ث عند ٤٨ درجة، والمقيسُ في أليافٍ بشرية
#: نحو ١٠–٢٠ — وبـ٠٫٦ يُطلق نحو ٢٢ عند ٤٨ و٨٦ عند ٥٢ ويصمت تحت ٤٥.
SENSORY_C: Final = NeuronKind(
    "ليف ألم C", g_na=22.0, g_k=15.0, g_m=0.6, v_t=-60.0, diameter_um=1.0, shape="axon"
)
#: خليةُ مَرحَلٍ مهادية: لها تيّار T فتُطلق دفقاتٍ حين ينخفض جهدُها. قِيس: عند −٦٢ (يقظة) نبضةٌ مُدخلةٌ واحدة ←
#: نبضةٌ واحدة (مرحّلٌ أمين)، وعند −٨٦ (نومٌ عميق أو تخدير) ← دفقةٌ من ٧ نبضات بنحو ٥٠٠ هرتز. وبـg_K = ٢٠ كان
#: قاعُ ما بعد النبضة (−٨٠) يحرّر تيّارَ T فتعود الخليةُ تُطلق وحدها كلَّ ٣٠ مث حتى في اليقظة — فنزل إلى ١٠.
THALAMIC: Final = NeuronKind(
    "مرحّل مهادي", g_na=25.0, g_k=10.0, g_m=0.0, g_t=2.0, v_t=-55.0, g_leak=0.05, v_rest=-62.0
)
#: خليةُ إسقاطٍ في القرن الخلفي للنخاع (الصفيحة الأولى): هنا يُخنَق الألم أو يُمرَّر
DORSAL_HORN: Final = NeuronKind("قرن خلفي", g_na=20.0, g_k=15.0, g_m=0.05, diameter_um=15.0)
#: عصبونٌ كابح (GABA): سريعُ الإطلاق بلا تكيّف
INTERNEURON: Final = NeuronKind(
    "كابح GABA", g_na=25.0, g_k=25.0, g_m=0.0, v_t=-62.0, g_leak=0.15, diameter_um=12.0
)
#: الخليةُ الشمّية: عصبونٌ ثنائيُّ القطب صغيرٌ سريعُ الإثارة في سقف الأنف (يتجدّد كلَّ بضعة أسابيع)
OLFACTORY: Final = NeuronKind("خلية شمّية", g_na=22.0, g_k=15.0, g_m=0.05, diameter_um=5.0)
#: ليفُ العقدة الحلزونية (العصب السمعي): غشاءٌ سريعٌ جداً (ثابتُ زمنه نحو ملّي ثانية) — به يتبع طورَ موجة الصوت
AUDITORY: Final = NeuronKind(
    "ليف سمعي", g_na=30.0, g_k=25.0, g_m=0.02, g_leak=0.8, diameter_um=3.0, shape="axon"
)
#: خليةٌ عُقدية في الشبكية: محاورُها هي العصبُ البصري
GANGLION: Final = NeuronKind("عقدية شبكية", g_na=22.0, g_k=18.0, g_m=0.03, diameter_um=15.0)


@dataclass(slots=True)
class Balance:
    """ما يُوازن الراحة: موصّليتا التسرّب وتيّارُ المضخّة الذي يعادلهما (ميكرو أمبير لكل سم²)."""

    g_na_leak: float
    g_k_leak: float
    pump: float
    pump_max: float


# ————— معادلاتُ البوابات (تُستعمَل لبناء الجداول وللتحقّق) —————


def _trap(x: np.ndarray, y: float) -> np.ndarray:
    """x/(exp(x/y)−1) بلا قسمةٍ على صفر عند x=0 (حدُّها y)."""
    x = np.where(np.abs(x) < 1e-7, 1e-7, x)
    return x / np.expm1(x / y)


def sodium_rates(u: np.ndarray) -> tuple[np.ndarray, ...]:
    """معدّلاتُ m وh بدلالة u = V − V_T (لكل مث)."""
    am = 0.32 * _trap(-(u - 13.0), 4.0)
    bm = 0.28 * _trap(u - 40.0, 5.0)
    ah = 0.128 * np.exp(-(u - 17.0) / 18.0)
    bh = 4.0 / (1.0 + np.exp(-(u - 40.0) / 5.0))
    return am, bm, ah, bh


def potassium_rates(u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    an = 0.032 * _trap(-(u - 15.0), 5.0)
    bn = 0.5 * np.exp(-(u - 10.0) / 40.0)
    return an, bn


def m_current(v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p_inf = 1.0 / (1.0 + np.exp(-(v + 35.0) / 10.0))
    tau = TAU_M_MAX / (3.3 * np.exp((v + 35.0) / 20.0) + np.exp(-(v + 35.0) / 20.0))
    return p_inf, tau


def t_current(v: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = v + 2.0
    s_inf = 1.0 / (1.0 + np.exp(-(w + 57.0) / 6.2))
    u_inf = 1.0 / (1.0 + np.exp((w + 81.0) / 4.0))
    tau_u = (30.8 + (211.4 + np.exp((w + 113.2) / 5.0)) / (1.0 + np.exp((w + 84.0) / 3.2))) / 3.7
    return s_inf, u_inf, tau_u


class _Table:
    """جداولُ البوابات لخطوةٍ بعينها: قيمةُ الاستقرار ومعاملُ الاضمحلال exp(−dt/τ) لكل ٠٫٠٥ ملّي فولت."""

    LOW = -200.0
    HIGH = 200.0
    STEP = 0.05

    def __init__(self, dt: float) -> None:
        grid = np.arange(self.LOW, self.HIGH + self.STEP / 2, self.STEP)
        self.size = grid.size
        am, bm, ah, bh = sodium_rates(grid)
        an, bn = potassium_rates(grid)
        p_inf, tau_p = m_current(grid)
        s_inf, u_inf, tau_u = t_current(grid)
        # x ← x·a + b حيث a = exp(−dt/τ) وb = x∞·(1−a): جدولان لكل بوابة، فالتحديثُ ضربٌ وجمع
        self.m_a, self.m_b = _pair(am / (am + bm), np.exp(-dt * (am + bm)))
        self.h_a, self.h_b = _pair(ah / (ah + bh), np.exp(-dt * (ah + bh)))
        self.n_a, self.n_b = _pair(an / (an + bn), np.exp(-dt * (an + bn)))
        self.p_a, self.p_b = _pair(p_inf, np.exp(-dt / tau_p))
        self.u_a, self.u_b = _pair(u_inf, np.exp(-dt / tau_u))
        self.s2 = s_inf**2

    def index(self, v: np.ndarray) -> np.ndarray:
        """موضعُ الجهد في الجدول. والقصُّ عند الطرفين تتولّاه `take(mode="clip")` نفسُها."""
        return ((v - self.LOW) * (1.0 / self.STEP) + 0.5).astype(np.intp)


def _pair(inf: np.ndarray, decay: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return decay, inf * (1.0 - decay)


_TABLES: dict[float, _Table] = {}


def _table(dt: float) -> _Table:
    table = _TABLES.get(dt)
    if table is None:
        table = _TABLES[dt] = _Table(dt)
    return table


# ————— المضخّة —————

#: ثابتا الإشباع: المضخّةُ تربط ٣ صوديوم من الداخل و٢ بوتاسيوم من الخارج
PUMP_K_NA: Final = 10.0
PUMP_K_K: Final = 1.5


def pump_saturation(na_in: np.ndarray | float, k_out: float) -> np.ndarray:
    na3 = np.asarray(na_in, dtype=float) ** 3
    return na3 / (na3 + PUMP_K_NA**3) * (k_out**2 / (k_out**2 + PUMP_K_K**2))


def balance_for(kind: NeuronKind, ions: Ions = ION_DEFAULTS) -> Balance:
    """يحلّ ما يجعل الراحة ثابتةً عند `v_rest`: تيّارٌ كلّيٌّ صفر، وصوديومٌ يدخل بقدر ما يُخرَج.

    ثلاث معادلات خطّية في ثلاثة مجاهيل (تسرّبُ الصوديوم، وتسرّبُ البوتاسيوم، والمضخّة):
      g_NaL·(V−E_Na) + I_Na + 3J = 0                      ما يدخل من الصوديوم تُخرجه المضخّة (٣ لكل دورة)
      g_NaL·(V−E_Na) + g_KL·(V−E_K) + I_نشطة + J = 0      لا تيّار صافياً في الراحة
      g_NaL + g_KL = g_leak
    """
    v = np.array([kind.v_rest])
    u = v - kind.v_t
    e_na = float(nernst(1, ions.na_out, ions.na_in)[()])
    e_k = float(nernst(1, ions.k_out, ions.k_in)[()])
    am, bm, ah, bh = sodium_rates(u)
    an, bn = potassium_rates(u)
    m, h, n = am / (am + bm), ah / (ah + bh), an / (an + bn)
    p, _ = m_current(v)
    s_inf, u_inf, _ = t_current(v)
    i_na = float((kind.g_na * m**3 * h * (v - e_na))[0])
    i_k = float((kind.g_k * n**4 * (v - e_k) + kind.g_m * p * (v - e_k))[0])
    i_ca = float((kind.g_t * s_inf**2 * u_inf * (v - E_CA))[0])
    d_na = kind.v_rest - e_na
    d_k = kind.v_rest - e_k
    a = np.array([[d_na, 0.0, 3.0], [d_na, d_k, 1.0], [1.0, 1.0, 0.0]])
    b = np.array([-i_na, -(i_na + i_k + i_ca), kind.g_leak])
    g_nal, g_kl, pump = np.linalg.solve(a, b)
    if g_nal < 0 or g_kl < 0 or pump < 0:
        raise ValueError(f"لا توازنَ ممكن لـ{kind.name} عند {kind.v_rest} ملّي فولت")
    return Balance(
        float(g_nal), float(g_kl), float(pump), float(pump / pump_saturation(ions.na_in, ions.k_out))
    )


@dataclass(slots=True)
class Inputs:
    """ما يصل الغشاءَ في خطوةٍ واحدة من خارجه: موصّلياتُ المشابك والمستقبِلات وتيّاراتها."""

    #: موصّليةٌ تنعكس قرب الصفر: AMPA وNMDA (بعد حجب المغنيسيوم) وTRPV1 وPiezo2
    g_cation: np.ndarray
    #: موصّليةُ الكلور: GABA-A
    g_chloride: np.ndarray
    #: موصّليةُ بوتاسيومٍ زائدة: GIRK (مورفين وإندورفين بعد المشبك)
    g_potassium: np.ndarray
    #: تيّارٌ مباشر بالميكرو أمبير لكل سم² (موجبٌ يُزيل الاستقطاب)
    current: np.ndarray


class Population:
    """شريحةٌ مسمّاة من النسيج: خلايا نوعٍ واحد في موضعٍ واحد من التشريح."""

    def __init__(self, tissue: Tissue, name: str, kind: NeuronKind, start: int, n: int) -> None:
        self.tissue = tissue
        self.name = name
        self.kind = kind
        self.n = n
        self.slice = slice(start, start + n)
        self.balance = balance_for(kind, tissue.ions)
        d_cm = kind.diameter_um * 1e-4
        #: مساحةُ الغشاء بالسم² — لعدّ الأيونات وجزيئات ATP في الخلية الواحدة
        self.area_cm2 = math.pi * d_cm**2 if kind.shape == "soma" else math.pi * d_cm * 0.1  # محورٌ طولُه ١ مم

    # ————— ما يُقرأ —————

    @property
    def v(self) -> np.ndarray:
        return self.tissue.v[self.slice]

    @property
    def inputs(self) -> Inputs:
        t = self.tissue
        s = self.slice
        return Inputs(t.g_cation[s], t.g_chloride[s], t.g_potassium[s], t.current[s])

    @property
    def na_in(self) -> np.ndarray:
        return self.tissue.na_in[self.slice]

    @property
    def spike_times(self) -> list[list[float]]:
        return self.tissue.spike_times[self.slice]

    def set(self, field_name: str, value: float | np.ndarray) -> None:
        """يضبط معدِّلاً على هذه الجمهرة: `na_block` أو `k_leak_scale` أو `pump_scale` أو `noise`."""
        getattr(self.tissue, field_name)[self.slice] = value

    def spikes_between(self, start: float, end: float) -> int:
        return sum(1 for times in self.spike_times for t in times if start <= t < end)

    def rate_hz(self, start: float, end: float) -> float:
        """متوسّطُ تردّد الإطلاق للخلية الواحدة في النافذة."""
        span = (end - start) / 1000.0
        return self.spikes_between(start, end) / (self.n * span) if span > 0 else 0.0

    def active_cells(self, start: float, end: float) -> int:
        """كم خليةً أطلقت مرّةً على الأقلّ في النافذة — «التجنيد»."""
        return sum(1 for times in self.spike_times if any(start <= t < end for t in times))

    def first_spike(self, after: float = 0.0) -> float | None:
        times = [t for cell in self.spike_times for t in cell if t >= after]
        return min(times) if times else None

    def pump_current(self) -> np.ndarray:
        t = self.tissue
        return (
            t.pump_max[self.slice]
            * t.pump_scale[self.slice]
            * pump_saturation(t.na_in[self.slice], t.ions.k_out)
        )

    def atp_per_second(self) -> float:
        """جزيئاتُ ATP التي تستهلكها المضخّةُ في الثانية لخليةٍ واحدة الآن (دورةٌ = جزيء)."""
        return float(np.mean(self.pump_current())) * 1e-6 * self.area_cm2 / ELEMENTARY

    def sodium_ions(self) -> float:
        """أيوناتُ الصوديوم التي دخلت الخليةَ الواحدة عبر القنوات المبوّبة منذ البدء (متوسّطاً)."""
        return float(np.mean(self.tissue.na_charge[self.slice])) * 1e-6 * self.area_cm2 / ELEMENTARY


@dataclass(slots=True)
class Trace:
    """تسجيلُ جهد خليةٍ واحدة: نقطةٌ كلَّ `every` مث (للعرض لا للحساب)."""

    label: str
    cell: int
    every: float
    times: list[float] = field(default_factory=list)
    volts: list[float] = field(default_factory=list)


class Tissue:
    """النسيجُ كلُّه: كلُّ الخلايا في مصفوفاتٍ واحدة، فتُحسَب خطوةُ الجميع بعمليّاتٍ متّجهة قليلة."""

    def __init__(self, ions: Ions = ION_DEFAULTS, seed: int = 0, jitter_mv: float = 1.0) -> None:
        self.ions = ions
        self.rng = np.random.default_rng(seed)
        #: تفاوتُ العتبة بين الخلايا (ملّي فولت): لا خليتان متطابقتان في الأحياء، وقِيس أن جمهرةً متطابقة
        #: تُطلق كلُّها في اللحظة نفسها كأنها خليةٌ واحدة
        self.jitter_mv = jitter_mv
        self.populations: list[Population] = []
        self._kinds: list[tuple[NeuronKind, int, float]] = []
        self.n = 0
        self.t = 0.0
        self.traces: list[Trace] = []
        self._built = False

    def add(self, name: str, kind: NeuronKind, n: int, noise: float = 0.0) -> Population:
        if self._built:
            raise RuntimeError("النسيجُ بُني — لا تُضاف خلايا بعده")
        population = Population(self, name, kind, self.n, n)
        self.populations.append(population)
        self._kinds.append((kind, n, noise))
        self.n += n
        return population

    def build(self) -> None:
        n = self.n
        per = lambda attr: np.concatenate([np.full(k, getattr(kind, attr)) for kind, k, _ in self._kinds])  # noqa: E731
        self.g_na = per("g_na")
        self.g_k = per("g_k")
        self.g_m = per("g_m")
        self.g_t = per("g_t")
        self.v_t = per("v_t") + self.rng.normal(0.0, self.jitter_mv, n) if self.jitter_mv > 0 else per("v_t")
        self.v_rest = per("v_rest")
        self.noise = np.concatenate([np.full(k, noise) for _, k, noise in self._kinds])
        self.g_na_leak = np.concatenate([np.full(p.n, p.balance.g_na_leak) for p in self.populations])
        self.g_k_leak = np.concatenate([np.full(p.n, p.balance.g_k_leak) for p in self.populations])
        self.pump_max = np.concatenate([np.full(p.n, p.balance.pump_max) for p in self.populations])
        volume = []
        for kind, k, _ in self._kinds:
            d_cm = kind.diameter_um * 1e-4
            volume.append(np.full(k, d_cm / (6.0 if kind.shape == "soma" else 4.0)))
        self._to_mm = 1e-3 / (FARADAY * np.concatenate(volume))
        self._has_t = bool(np.any(self.g_t > 0))
        self._has_m = bool(np.any(self.g_m > 0))

        self.v = self.v_rest.copy()
        u = self.v - self.v_t
        am, bm, ah, bh = sodium_rates(u)
        an, bn = potassium_rates(u)
        self.m = am / (am + bm)
        self.h = ah / (ah + bh)
        self.nk = an / (an + bn)
        self.p = m_current(self.v)[0]
        self.u = t_current(self.v)[1]
        self.na_in = np.full(n, self.ions.na_in)
        self.k_in = np.full(n, self.ions.k_in)
        self.e_na = nernst(1, self.ions.na_out, self.na_in)
        self.e_k = nernst(1, self.ions.k_out, self.k_in)
        self._pump = self.pump_max * pump_saturation(self.na_in, self.ions.k_out)

        self.na_block = np.zeros(n)
        self.k_leak_scale = np.ones(n)
        self.pump_scale = np.ones(n)

        self.g_cation = np.zeros(n)
        self.g_chloride = np.zeros(n)
        self.g_potassium = np.zeros(n)
        self.current = np.zeros(n)
        self._noise_state = np.zeros(n)

        self.spike_times: list[list[float]] = [[] for _ in range(n)]
        self.na_charge = np.zeros(n)
        self.pump_charge = np.zeros(n)
        self._count = 0
        self._drift = 0.0
        self._built = True

    # ————— الضبط —————

    def watch(
        self, population: Population, cell: int = 0, label: str | None = None, every: float = 0.1
    ) -> Trace:
        trace = Trace(label or population.name, population.slice.start + cell, every)
        self.traces.append(trace)
        return trace

    def clear_inputs(self) -> None:
        self.g_cation.fill(0.0)
        self.g_chloride.fill(0.0)
        self.g_potassium.fill(0.0)
        self.current.fill(0.0)

    def quiet(self) -> bool:
        """هل يسكن النسيجُ كلُّه؟ لا ضجيجَ، ولا جهدَ يقترب من العتبة، ولا جهدَ يتحرّك.

        والموصّلياتُ الثابتة (دواءٌ يفتح قنوات بوتاسيوم طوال التجربة) لا تمنع السكون: خطوةُ أويلر الأُسّي تحلّها
        بدقّةٍ بأيّ طولٍ ما دامت ثابتة. الذي يمنعه مُدخلٌ يتغيّر — وذاك تقرّره الدائرةُ لا النسيج.
        """
        if self.noise.any():
            return False
        return bool(self._drift < 0.01 and np.all(self.v < self.v_t + 2.0))

    # ————— الخطوة —————

    def step(self, dt: float = DT) -> np.ndarray:
        """يتقدّم خطوةً واحدة بالمدخلات المضبوطة ويعيد قناعاً بمن أطلق فيها."""
        table = _table(dt)
        v = self.v
        if self._count % IONS_EVERY == 0 or dt > DT:
            # التراكيزُ تتغيّر في ثوانٍ: جهودُ التوازن والمضخّةُ تُحسَب كلَّ مث لا كلَّ خطوة
            self.e_na = nernst(1, self.ions.na_out, self.na_in)
            self.e_k = nernst(1, self.ions.k_out, self.k_in)
            self._pump = self.pump_max * self.pump_scale * pump_saturation(self.na_in, self.ions.k_out)
        e_na, e_k = self.e_na, self.e_k

        iu = table.index(v - self.v_t)
        self.m = self.m * table.m_a.take(iu, mode="clip") + table.m_b.take(iu, mode="clip")
        self.h = self.h * table.h_a.take(iu, mode="clip") + table.h_b.take(iu, mode="clip")
        self.nk = self.nk * table.n_a.take(iu, mode="clip") + table.n_b.take(iu, mode="clip")
        if self._has_m or self._has_t:
            iv = table.index(v)
        if self._has_m:
            self.p = self.p * table.p_a.take(iv, mode="clip") + table.p_b.take(iv, mode="clip")
        if self._has_t:
            self.u = self.u * table.u_a.take(iv, mode="clip") + table.u_b.take(iv, mode="clip")
            g_t = self.g_t * table.s2.take(iv, mode="clip") * self.u
        else:
            g_t = 0.0

        m3 = self.m * self.m * self.m
        g_na = self.g_na * (1.0 - self.na_block) * m3 * self.h
        n2 = self.nk * self.nk
        g_k = self.g_k * n2 * n2 + self.g_m * self.p
        g_kl = self.g_k_leak * self.k_leak_scale
        pump = self._pump

        current = self.current
        if self.noise.any():
            # ضجيجُ أورنشتاين–أولنبك: تيّارٌ عشوائيٌّ ذاكرتُه ٥ مث، كما تتراكب انفتاحاتُ القنوات العشوائية
            decay = math.exp(-dt / 5.0)
            self._noise_state = self._noise_state * decay + self.noise * math.sqrt(
                1 - decay * decay
            ) * self.rng.standard_normal(self.n)
            current = current + self._noise_state

        g_out = g_k + g_kl + self.g_potassium
        g_total = g_na + self.g_na_leak + g_out + g_t + self.g_cation + self.g_chloride
        driven = (
            (g_na + self.g_na_leak) * e_na
            + g_out * e_k
            + g_t * E_CA
            + self.g_chloride * E_CL
            + current
            - pump  # المضخّةُ تُخرج شحنةً موجبةً صافية في كل دورة
        )  # E_CATION = 0 فحدُّه صفر
        v_inf = driven / g_total
        v_new = v_inf + (v - v_inf) * np.exp(-dt * g_total)  # C = ١ ميكروفاراد/سم²

        # التراكيز: ما عبر في هذه الخطوة (بمتوسّط الجهدين)
        v_mid = 0.5 * (v + v_new)
        i_na_gated = g_na * (v_mid - e_na)
        i_na = i_na_gated + self.g_na_leak * (v_mid - e_na) + 3.0 * pump
        i_k = g_out * (v_mid - e_k) - 2.0 * pump
        to_mm = dt * self._to_mm
        self.na_in = np.maximum(self.na_in - i_na * to_mm, 0.1)
        self.k_in = np.maximum(self.k_in - i_k * to_mm, 1.0)
        self.na_charge -= np.minimum(i_na_gated, 0.0) * (dt * 1e-3)
        self.pump_charge += pump * (dt * 1e-3)

        fired = (v < SPIKE_MV) & (v_new >= SPIKE_MV)
        #: أسرعُ تغيّرٍ في الجهد في هذه الخطوة (ملّي فولت لكل مث) — به يُعرَف السكون
        self._drift = float(np.abs(v_new - v).max()) / dt
        self.v = v_new
        t_new = self.t + dt
        if fired.any():
            for i in np.flatnonzero(fired):
                self.spike_times[i].append(t_new)
        for trace in self.traces:
            if not trace.times or t_new - trace.times[-1] >= trace.every - 1e-9:
                trace.times.append(t_new)
                trace.volts.append(float(v_new[trace.cell]))
        self.t = t_new
        self._count += 1
        return fired
