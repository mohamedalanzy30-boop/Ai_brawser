"""————— التحويلُ الحسي: كيف يتحوّل العالمُ إلى كهرباء —————

الدماغ لا يرى الضوء ولا يسمع الصوت مباشرة؛ كلُّ ما يصله نبضاتٌ كهربائية. والخطوة الأولى (Transduction): لكل
نوعٍ من المستقبِلات بروتينٌ متخصّص يتحسّس نوعاً واحداً من الطاقة ويحوّله إلى تغيّرٍ في شحنة الخلية.

ولكل مستقبِلٍ هنا سلسلتُه الحقيقية لا رقمٌ يقوم مقامها:

- **العين** (`Photoreceptor`): فوتونٌ يغيّر شكلَ الريتينال (11-cis ← all-trans) داخل الرودوبسين، فيُنشّط
  الترانسدوسين، فإنزيمَ الفوسفوديستراز، فيهبط cGMP، فتنغلق قنواتُ الصوديوم المبوّبة بـcGMP (بأُسٍّ ثالث)،
  فتنخفض شحنةُ الخلية — **في العين يُفرط الضوءُ الاستقطاب** خلافاً لكل حاسّةٍ أخرى، والظلامُ هو الحالُ النشطة
  التي تُفرز فيها الغلوتامات بلا توقّف. وفيها راجعُ الكالسيوم (GCAPs) الذي يكيّف العين.
- **اللون** (`cone_catch`): ثلاثةُ أنواع مخاريط بقمم امتصاص ٤٢٠ و٥٣٠ و٥٦٠ نانومتراً بقالب Govardovskii
  (2000) — وما بعدها في `perception`.
- **الجلد — الحرارة** (`trpv1_open`): قناةٌ تنفتح فوق ٤٣ درجة تقريباً بحساسيّةٍ حرارية عالية (ΔH ≈ ١٠٠
  كيلو كالوري/مول)، **ويفتحها الكابسيسين** بربطه الموضعَ نفسَه الذي يثبّت حالَها المفتوحة — فالفلفلُ يُرسل
  الإشارةَ نفسَها بلا حرارة.
- **الجلد — اللمس** (`Mechanoreceptor`): Piezo2 في نهايات Aβ. البطيئةُ التكيّف (ميركل) تحمل مقدارَ الضغط،
  والسريعةُ (مايسنر) تحمل تغيّرَه فتُطلق عند البدء وعند الرفع. والعتباتُ موزّعة: الضغطُ الأقوى **يجنّد** أليافاً أكثر.
- **الجلد — اللمس الحنون** (`ct_rate`): أليافُ C اللمسية تُطلق أكثرَ ما تُطلق لمسحٍ بسرعة ١–١٠ سم/ث (Löken 2009).
- **الأنف** (`Olfaction`): نحو ٤٠٠ نوعٍ من المستقبِلات، كلُّها مقرونةٌ ببروتين G (Golf) يرفع cAMP فتنفتح
  قنواتُ CNG، ويُضخِّم الكالسيومُ الداخلُ بقناة كلورٍ (ANO2). والرائحةُ **شفرةٌ توافقية**: كلُّ جزيءٍ يُنشّط مزيجاً.
- **الأذن** (`hair_cell_open`، `greenwood_place`): ترددٌ له موضعٌ على الغشاء القاعدي (Greenwood)، وانحرافُ
  الأهداب يشدّ روابطَ القمم فتنفتح قنواتُ MET ويدخل البوتاسيوم من اللمف الداخلي.
- **اللسان** (`taste_drive`): الحلو والمرّ والأومامي بمستقبِلاتٍ مقرونةٍ ببروتين G ← PLCβ2 ← IP3 ← كالسيوم ←
  TRPM5 ← ATP عبر CALHM1؛ والمالح بقناة ENaC مباشرة؛ والحامض بقناة البروتون OTOP1.

**لماذا لا يتعلّم شيءٌ هنا** (قاعدة «تعلّمُ الآلة أوّلاً»): المستقبِلُ لا يتعلّم في الأحياء أيضاً — يتكيّف
(راجعُ الكالسيوم في العين، والتعطيلُ في Piezo2)، والتكيّفُ هنا محسوبٌ بمعادلاته. والتعلّمُ في القشرة.

**وحدودٌ تُقال**: الجوال لا يملك مستقبِلاً كيميائياً ولا حرارياً، فالحرارةُ والكابسيسين والروائح والطعوم
**منبّهاتٌ افتراضية** تُعطى في التجارب لا تُحَسّ من العالم. أمّا الضوءُ واللمسُ والصوت فتصل من حسّاسات الجوال.
"""

from __future__ import annotations

import functools
import math
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import numpy as np

if TYPE_CHECKING:
    # للأنواع وحدها: الجهازُ الحيّ يستعمل من هذا الملف `ct_rate` وحدها، فلا يُحمَّل غشاءُ الخلايا معه عند الإقلاع
    from .membrane import Population

#: منبّهٌ دالّةٌ في الزمن (مث) تعيد مقدارَه الفيزيائي بوحدته (درجة، ميكرو مول، ميكرومتر، فوتون/ث…)
Stimulus = Callable[[float], float]


def pulse(start: float, end: float, value: float, base: float = 0.0, ramp: float = 0.0) -> Stimulus:
    """منبّهٌ يرتفع من `base` إلى `value` بين `start` و`end` (بانحدارٍ اختياري بالمث)."""

    def at(t: float) -> float:
        if t < start or t >= end + ramp:
            return base
        if ramp > 0 and t < start + ramp:
            return base + (value - base) * (t - start) / ramp
        if ramp > 0 and t >= end:
            return value - (value - base) * (t - end) / ramp
        return value

    return at


def constant(value: float) -> Stimulus:
    return lambda t: value


def _seeded(name: str) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(name.encode("utf-8")))


# ————— العين: سلسلةُ الرودوبسين —————


@dataclass(frozen=True, slots=True)
class PhotoreceptorKind:
    name: str
    #: ثابتُ زمن إطفاء الرودوبسين المنشَّط (الكيناز والأريستين)
    tau_r: float
    #: ثابتُ زمن إطفاء الفوسفوديستراز (حلمهة GTP في الترانسدوسين بـRGS9)
    tau_e: float
    #: كم وحدةَ فوسفوديستراز يُنشّطها رودوبسينٌ منشَّط في المث
    gain: float
    #: ما تهضمه وحدةُ فوسفوديستراز من cGMP (لكل مث)
    hydrolysis: float
    tau_ca: float
    tau_v: float = 20.0


ROD: Final = PhotoreceptorKind("عصيّة", tau_r=40.0, tau_e=200.0, gain=0.1, hydrolysis=4e-5, tau_ca=100.0)
CONE: Final = PhotoreceptorKind(
    "مخروط", tau_r=10.0, tau_e=30.0, gain=0.25, hydrolysis=5e-6, tau_ca=25.0, tau_v=8.0
)

CG_DARK: Final = 4.0  # ميكرو مول cGMP في الظلام
CA_DARK: Final = 0.4  # ميكرو مول كالسيوم في الظلام
BETA_DARK: Final = 0.001  # نشاطُ الفوسفوديستراز في الظلام (لكل مث)
K_GC: Final = 0.1  # الكالسيومُ الذي يُنصّف نشاطَ الغوانيلات سيكلاز (عبر GCAPs)
GC_HILL: Final = 2.5
ALPHA_MAX: Final = BETA_DARK * CG_DARK * (1.0 + (CA_DARK / K_GC) ** GC_HILL)
V_DARK: Final = -40.0  # جهدُ المستقبِل في الظلام: تيّارُ الظلام يُبقيه مرتفعاً
V_SATURATED: Final = -70.0


class Photoreceptor:
    """عصيّاتٌ أو مخاريط: من الفوتون إلى جهد الغشاء المتدرّج (لا نبضات — المستقبِلُ الضوئي لا يُطلق).

    والمعاملاتُ مضبوطةٌ على ما قيس في عصيّات الرئيسيات ومخاريطها (Baylor وNunn وSchnapf)، وقِيست هنا:
    العصيّةُ يُنقص فوتونٌ واحدٌ تيّارَها ٣٫٤٪ في قمّةٍ بعد ٢٠٦ مث (المقيس نحو ٣–٥٪ بعد ١٥٠–٢٠٠ مث)، ونصفُ
    إشباعها بومضةٍ من نحو ٢٥ فوتوناً، وتُشبَع في ضوء النهار فتصمت. والمخروطُ يُنقصه الفوتونُ ٠٫٠٨٪ (المقيس
    نحو ٠٫١٪)، وثلاثةُ آلاف فوتون تُنقصه ٨٤٪ في قمّةٍ بعد ٤٥ مث — أسرعُ من العصيّة بأربع مرّات.
    """

    def __init__(self, kind: PhotoreceptorKind, n: int = 1) -> None:
        self.kind = kind
        self.r = np.zeros(n)  # رودوبسينٌ منشَّط (جزيئات)
        self.e = np.zeros(n)  # فوسفوديستراز منشَّط (وحدات)
        self.cg = np.full(n, CG_DARK)
        self.ca = np.full(n, CA_DARK)
        self.v = np.full(n, V_DARK)

    @property
    def current(self) -> np.ndarray:
        """تيّارُ الظلام نسبةً إلى ما كان في الظلام: يتبع cGMP بأُسٍّ ثالث (ثلاثةُ جزيئات تفتح القناة)."""
        return (self.cg / CG_DARK) ** 3

    def step(self, photons_per_ms: float | np.ndarray, dt: float) -> None:
        k = self.kind
        self.r += np.asarray(photons_per_ms) * dt
        self.r *= math.exp(-dt / k.tau_r)
        self.e += k.gain * self.r * dt
        self.e *= math.exp(-dt / k.tau_e)
        alpha = ALPHA_MAX / (1.0 + (self.ca / K_GC) ** GC_HILL)
        beta = BETA_DARK + k.hydrolysis * self.e
        cg_inf = alpha / beta
        self.cg = cg_inf + (self.cg - cg_inf) * np.exp(-dt * beta)
        ca_inf = CA_DARK * self.current
        self.ca = ca_inf + (self.ca - ca_inf) * math.exp(-dt / k.tau_ca)
        v_target = V_DARK + (V_SATURATED - V_DARK) * (1.0 - self.current)
        self.v = v_target + (self.v - v_target) * math.exp(-dt / k.tau_v)

    def glutamate(self) -> np.ndarray:
        """الإفرازُ من مشبكه الشريطي (قنوات Cav1.4): عالٍ في الظلام ويهبط بالضوء."""
        return 1.0 / (1.0 + np.exp(-(self.v + 45.0) / 4.0))


GLUTAMATE_DARK: Final = float(1.0 / (1.0 + math.exp(-(V_DARK + 45.0) / 4.0)))


# ————— اللون: ثلاثةُ مخاريط —————

CONE_PEAKS: Final = {"S": 420.0, "M": 530.0, "L": 560.0}


def govardovskii(wavelength_nm: np.ndarray, peak_nm: float) -> np.ndarray:
    """امتصاصُ صبغةٍ قمّتُها `peak_nm` (قالب Govardovskii وآخرين 2000، الحزمة ألفا)."""
    x = peak_nm / np.asarray(wavelength_nm, dtype=float)
    a = 0.8795 + 0.0459 * math.exp(-((peak_nm - 300.0) ** 2) / 11940.0)
    alpha = 1.0 / (np.exp(69.7 * (a - x)) + np.exp(28.0 * (0.922 - x)) + np.exp(-14.9 * (1.104 - x)) + 0.674)
    # الحزمة بيتا: امتصاصٌ ثانٍ صغير في الأطوال القصيرة
    lb = 189.0 + 0.315 * peak_nm
    beta = 0.26 * np.exp(-(((wavelength_nm - lb) / (-40.5 + 0.195 * peak_nm)) ** 2))
    return alpha + beta


WAVELENGTHS: Final = np.arange(380.0, 721.0, 1.0)


def cone_catch(spectrum: Sequence[tuple[float, float]] | np.ndarray) -> dict[str, float]:
    """ما تلتقطه المخاريطُ الثلاثة من طيفٍ: أزواجُ (طولٍ موجي، شدّة) أو شدّةٌ على `WAVELENGTHS`."""
    if isinstance(spectrum, np.ndarray):
        power = spectrum
    else:
        power = np.zeros_like(WAVELENGTHS)
        for nm, amount in spectrum:
            power[round(float(nm) - float(WAVELENGTHS[0]))] += amount
    return {name: float(np.sum(power * govardovskii(WAVELENGTHS, peak))) for name, peak in CONE_PEAKS.items()}


# ————— الجلد: الحرارة والكابسيسين —————

#: إنثالبي انفتاح TRPV1 (نحو ٦٠ كيلو كالوري/مول): منه حدّةُ استجابته للحرارة — Q10 نحو ٢٠ فوق ٤٢ درجة، وهو
#: المقيسُ للتيّار الكلّي (Liu وHui وQin 2003). وقِيس هنا أن ١٠٠ كيلو كالوري (حدّةُ القناة المفردة) تجعل ليفَ
#: الألم يقفز من الصمت إلى ٢٠٠ نبضة/ث بين ٤٣ و٤٨ درجة، والمقيسُ في الألياف نحو ١٠–٢٠ نبضة/ث عند ٤٨.
TRPV1_ENTHALPY: Final = 250_000.0
#: الحرارةُ التي تنفتح عندها نصفُ القنوات بلا كابسيسين (كلفن) — منها احتمالُ ١٢٪ عند ٤٣ درجة
TRPV1_HALF_K: Final = 322.95  # نحو ٥٠ درجة
#: تركيزُ الكابسيسين الذي يبدأ عنده تثبيتُ الحال المفتوحة (ميكرو مول)
CAPSAICIN_K: Final = 0.5


def trpv1_open(celsius: float, capsaicin_um: float = 0.0) -> float:
    """احتمالُ انفتاح TRPV1: توازنٌ بين حالين، تُرجّحه الحرارةُ (فانت هوف) ويُرجّحه الكابسيسين (ربطٌ تفارغي)."""
    kelvin = celsius + 273.15
    heat = math.exp(-TRPV1_ENTHALPY / 8.314462 * (1.0 / kelvin - 1.0 / TRPV1_HALF_K))
    ligand = (1.0 + capsaicin_um / CAPSAICIN_K) ** 2
    k = heat * ligand
    return k / (1.0 + k)


#: موصّليةُ TRPV1 القصوى في نهاية ليف C (ملّي سيمنز/سم²)
TRPV1_G_MAX: Final = 0.4


@dataclass(slots=True)
class HeatNociceptors:
    """نهاياتُ ألياف C في الجلد: TRPV1 يُدخل كاتيونات فيزول الاستقطاب، والليفُ يُطلق إن بلغ العتبة."""

    population: Population
    celsius: Stimulus
    capsaicin: Stimulus = field(default_factory=lambda: constant(0.0))
    #: موصّليةُ TRPV1 القصوى (ملّي سيمنز/سم²) — تتفاوت بين الألياف فيتجنّد بعضُها قبل بعض
    g_max: np.ndarray | None = None
    last_open: float = 0.0
    peak_open: float = 0.0

    def __post_init__(self) -> None:
        if self.g_max is None:
            rng = _seeded("TRPV1")
            self.g_max = TRPV1_G_MAX * np.exp(rng.normal(0.0, 0.25, self.population.n))

    def __call__(self, t: float) -> bool:
        p = trpv1_open(self.celsius(t), self.capsaicin(t))
        changing = abs(p - self.last_open) > 1e-5
        self.last_open = p
        self.peak_open = max(self.peak_open, p)
        g = self.g_max * p
        self.population.tissue.g_cation[self.population.slice] += g
        # موصّليةٌ ثابتةٌ صغيرة (الجلدُ في حرارته العادية) لا تمنع الخطوةَ الخشنة؛ يمنعها التغيّرُ وما يقارب العتبة
        return changing or p > 0.05


# ————— الجلد: اللمس —————


@dataclass(slots=True)
class Mechanoreceptor:
    """نهاياتُ Aβ بقنوات Piezo2. `adapting` = مايسنر (يحمل التغيّر)، وإلا = ميركل (يحمل المقدار).

    والعتباتُ موزّعةٌ لوغاريتمياً بين الألياف (٣٠ إلى ٦٠٠ ميكرومتر): ضغطةٌ أقوى تفتح أليافاً أكثر — «التجنيد».
    """

    population: Population
    indentation_um: Stimulus
    adapting: bool = False
    g_max: float = 0.35
    thresholds: np.ndarray | None = None
    _last: float = 0.0
    _last_t: float = -1.0
    _velocity: float = 0.0

    def __post_init__(self) -> None:
        if self.thresholds is None:
            low, high = (8.0, 120.0) if self.adapting else (30.0, 600.0)
            self.thresholds = np.geomspace(low, high, self.population.n)

    def __call__(self, t: float) -> bool:
        d = self.indentation_um(t)
        span = t - self._last_t if self._last_t >= 0 else 0.0
        if self.adapting:
            # الجُسيمُ الصفائحي ينقل التغيّرَ ويُرشِّح الثابت: السرعةُ (ميكرومتر/مث) مُنعَّمةً ٢ مث
            raw = abs(d - self._last) / span if span > 0 else 0.0
            self._velocity += (raw - self._velocity) * min(1.0, span / 2.0)
            drive = self._velocity * 10.0  # يقابل مقدارَ انخسافٍ يُحدث الشدّ نفسَه
        else:
            drive = d
        self._last = d
        self._last_t = t
        open_ = 1.0 / (1.0 + np.exp(-(drive - self.thresholds) / (0.25 * self.thresholds)))
        open_ = np.where(drive > 0, open_, 0.0)
        self.population.tissue.g_cation[self.population.slice] += self.g_max * open_
        return bool(drive > 0.5 or self._velocity > 0.01)


def ct_rate(speed_cm_s: float) -> float:
    """نسبةُ إطلاق ألياف C اللمسية لمسحٍ بسرعة `speed_cm_s`: قمّتُها نحو ٣ سم/ث (منحنى U مقلوب، Löken 2009)."""
    if speed_cm_s <= 0:
        return 0.0
    return math.exp(-((math.log10(speed_cm_s / 3.0)) ** 2) / (2 * 0.45**2))


# ————— الأنف: ٤٠٠ مستقبِل —————

OLFACTORY_TYPES: Final = 400


@dataclass(frozen=True, slots=True)
class Odor:
    name: str
    #: مكوّناتُ الرائحة: (جزيء، ميكرو مول في المخاط)
    components: tuple[tuple[str, float], ...]


ODORS: Final = {
    "قهوة": Odor("قهوة", (("2-فورفوريل ثيول", 8.0), ("غواياكول", 20.0), ("بيرازين", 30.0))),
    "ورد": Odor("ورد", (("جيرانيول", 40.0), ("فينيل إيثانول", 60.0), ("سيترونيلول", 20.0))),
    "ليمون": Odor("ليمون", (("ليمونين", 80.0), ("سيترال", 30.0))),
    "دخان": Odor("دخان", (("غواياكول", 60.0), ("فينول", 50.0), ("كريزول", 30.0))),
    "نعناع": Odor("نعناع", (("منثول", 70.0), ("منثون", 30.0))),
    "خبز": Odor("خبز", (("2-أسيتيل بيرولين", 10.0), ("بيرازين", 20.0), ("فورانون", 25.0))),
}


@functools.lru_cache(maxsize=64)
def receptor_affinities(molecule: str) -> np.ndarray:
    """تركيزُ نصف الإشغال (ميكرو مول) لهذا الجزيء على كلٍّ من الـ٤٠٠ مستقبِل.

    أغلبُ المستقبِلات لا تكاد ترتبط به (مئاتُ الميكرو مول وأكثر) وقليلٌ منها يرتبط بقوّة — توزيعٌ لوغاريتميٌّ
    طبيعيٌّ ثابتٌ لكل جزيء (بذرتُه اسمُه). الأرقامُ ليست مستقبِلاتٍ بشريةً بعينها؛ الشكلُ التوافقيّ هو الحقيقي.
    """
    rng = _seeded("OR:" + molecule)
    log_ec50 = rng.normal(3.8, 0.6, OLFACTORY_TYPES)
    strong = rng.choice(OLFACTORY_TYPES, size=8, replace=False)
    log_ec50[strong] = rng.normal(1.0, 0.4, 8)
    return 10.0**log_ec50


class Olfaction:
    """الخلايا الشمّية لكل نوع مستقبِل: Golf ← AC3 ← cAMP ← CNG ← كالسيوم ← ANO2 ← تيّارٌ يزيل الاستقطاب."""

    #: ثابتُ زمن cAMP: الاستجابةُ الشمّية بطيئة (مئاتُ المث) لأن بينها وبين الجزيء سلسلةَ إنزيمات
    TAU_CAMP: Final = 120.0
    K_CNG: Final = 0.5
    TAU_CA: Final = 60.0
    K_ANO2: Final = 0.5

    def __init__(self) -> None:
        self.camp = np.zeros(OLFACTORY_TYPES)
        self.ca = np.zeros(OLFACTORY_TYPES)
        self.occupancy = np.zeros(OLFACTORY_TYPES)

    def bind(self, odor: Odor | None, scale: float = 1.0) -> np.ndarray:
        occ = np.zeros(OLFACTORY_TYPES)
        if odor is not None:
            for molecule, um in odor.components:
                c = um * scale
                occ += c / (c + receptor_affinities(molecule))
        self.occupancy = np.minimum(occ, 1.0)
        return self.occupancy

    def step(self, dt: float) -> np.ndarray:
        """يتقدّم بالسلسلة ويعيد التيّارَ النسبي لكل نوع (صفرٌ إلى نحو ١)."""
        self.camp += (self.occupancy * 1.0 - self.camp) * (dt / self.TAU_CAMP)
        cng = self.camp**2 / (self.camp**2 + self.K_CNG**2)
        self.ca += (cng - self.ca) * (dt / self.TAU_CA)
        ano2 = self.ca**2 / (self.ca**2 + self.K_ANO2**2)
        return 0.4 * cng + 0.6 * ano2  # أغلبُ التيّار من الكلور الخارج: تضخيمٌ لا يوجد في حاسّةٍ أخرى


# ————— الأذن: الخلايا الشعرية —————


def greenwood_place(frequency_hz: float) -> float:
    """موضعُ التردّد على القوقعة (٠ عند القمّة، ١ عند القاعدة) — دالّة Greenwood (1990) للإنسان."""
    return math.log10(max(frequency_hz, 20.0) / 165.4 + 0.88) / 2.1


def greenwood_frequency(place: float) -> float:
    return 165.4 * (10 ** (2.1 * place) - 0.88)


def hair_cell_open(deflection_nm: np.ndarray | float) -> np.ndarray:
    """احتمالُ انفتاح قنوات MET (بولتزمان من حالين): نحو ١٠٪ في السكون، فيُسمَع الانحرافُ في الاتجاهين."""
    return 1.0 / (1.0 + np.exp(-(np.asarray(deflection_nm, dtype=float) - 20.0) / 9.0))


def basilar_deflection(frequency_hz: float, level_db: float, places: np.ndarray) -> np.ndarray:
    """انحرافُ الأهداب (نانومتر) في كل موضع لنغمةٍ: ضبطٌ بعرض ERB، وضغطٌ بالمضخّم الخارجي (أُسّ ٠٫٣)."""
    centre = np.array([greenwood_frequency(p) for p in places])
    erb = 24.7 * (4.37 * centre / 1000.0 + 1.0)
    tuning = np.exp(-0.5 * ((frequency_hz - centre) / (1.2 * erb)) ** 2)
    pressure = 10 ** (level_db / 20.0)  # نسبةً إلى ٢٠ ميكرو باسكال
    # ٦٠ ديسيبل عند التردّد المميّز ← نحو ٣٠ نانومتراً (مدى عمل قنوات MET نحو ±١٠٠)، و٣٠ ديسيبل ← نحو ١٠
    return 4.0 * tuning * pressure**0.3


# ————— اللسان —————


@dataclass(frozen=True, slots=True)
class Taste:
    name: str
    quality: str
    #: المستقبِل والآلية
    mechanism: str
    #: تركيزُ نصف الاستجابة (ملّي مول)
    ec50_mm: float
    #: القيمةُ الفطرية: الحلوُ والأومامي مرغوبان، والمرُّ والحامضُ منفِّران (دوائرُ فطريّة في جذع الدماغ واللوزة)
    innate: float


TASTES: Final = {
    "سكر": Taste("سكر", "حلو", "T1R2/T1R3 ← PLCβ2 ← IP3 ← كالسيوم ← TRPM5 ← ATP عبر CALHM1", 30.0, 0.8),
    "ملح": Taste("ملح", "مالح", "قناة ENaC: الصوديوم يدخل مباشرة", 80.0, 0.3),
    "ليمون": Taste("ليمون", "حامض", "قناة البروتون OTOP1", 2.0, -0.4),
    "قهوة مرّة": Taste("قهوة مرّة", "مرّ", "مستقبِلات T2R ← PLCβ2 ← IP3 ← كالسيوم ← TRPM5 ← ATP", 0.5, -0.8),
    "مرق": Taste("مرق", "أومامي", "T1R1/T1R3 للغلوتامات ← PLCβ2 ← TRPM5 ← ATP", 5.0, 0.6),
}


def taste_drive(taste: Taste, concentration_mm: float) -> float:
    """نسبةُ تنشيط خلايا الذوق المختصّة (هِل بأُسّ ١٫٢)."""
    c = max(concentration_mm, 0.0) ** 1.2
    return c / (c + taste.ec50_mm**1.2)
