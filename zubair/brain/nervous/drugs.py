"""————— الصيدلة: أين يتدخّل الدواءُ في المسار —————

كلُّ دواءٍ هنا جزيءٌ يرتبط بهدفٍ واحدٍ معروف بتركيزٍ معروف، وأثرُه **نسبةُ الإشغال** بمعادلة هِل:

    f = C^h / (C^h + EC50^h)

ثم يقع الأثرُ على ما يقع عليه في الجسم، لا على «الألم» أو «الوعي» مباشرة:

- **ليدوكائين** يسدّ قنوات الصوديوم المبوّبة بالجهد حيث حُقن ← لا جهدَ فعلٍ يتولّد في الليف ← لا يصل الإحساسُ أصلاً.
- **مورفين** (والإندورفين، أفيونُ الجسم) على مستقبِلات μ في القرن الخلفي: قبل المشبك يُنقص دخولَ الكالسيوم إلى نهاية
  ليف الألم (بروتين Gβγ يُثبّط قنوات N) فيقلّ إفرازُ الغلوتامات والمادة P بقانون القوّة الرابعة؛ وبعده يفتح قنوات
  GIRK فتبتعد الخليةُ عن العتبة. **يُخنَق الإحساسُ قبل أن يصعد** — الليفُ في الجلد ما زال يُطلق.
- **بروبوفول** يعزّز GABA-A (يُطيل بقاءَ القناة مفتوحة ويزيد موصّليتها، ويفتح ما خارج المشبك تركيزُه العالي).
- **كيتامين** يحجب قناة NMDA من داخلها (حاجبُ قناةٍ مفتوحة).
- **بنزوديازيبين** يعزّز GABA-A **بشرط وجود GABA** — فله سقف، ولهذا هو أسلمُ من البروبوفول.
- **مثبّطُ استرداد السيروتونين الانتقائي** (SSRI) يسدّ الناقل SERT فيبقى السيروتونين في المشبك.
- **نالوكسون** يزاحم على μ ولا يُنشّطها: يُعيد الألمَ الذي أخمده المورفين أو الإندورفين.

التراكيزُ «تركيزُ موضع الأثر» الحرّ بالميكرو مول، وهي رتبُ ما يُقاس عند البشر بالجرعات المعتادة — لا وصفةٌ ولا نصيحة.
**وهذا ليس دليلاً طبياً**: لا يُستعمَل لتقدير جرعة.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final


@dataclass(frozen=True, slots=True)
class Drug:
    key: str
    name: str
    target: str
    #: تركيزُ نصف الأثر على هدفه (ميكرو مول)
    ec50_um: float
    hill: float
    #: تركيزُ موضع الأثر في التجربة (ميكرو مول) — رتبةُ ما يُقاس بالجرعة المعتادة
    dose_um: float
    how: str


DRUGS: Final = {
    d.key: d
    for d in (
        Drug(
            "lidocaine",
            "ليدوكائين",
            "قنوات الصوديوم المبوّبة بالجهد (Nav)",
            200.0,
            1.0,
            5000.0,
            "حقنةٌ موضعية: تسدّ قنوات الصوديوم في ألياف الجلد المحقون، فلا يتولّد جهدُ فعل.",
        ),
        Drug(
            "morphine",
            "مورفين",
            "مستقبِلات μ الأفيونية",
            0.08,
            1.0,
            0.15,
            "في القرن الخلفي: يُنقص دخولَ الكالسيوم إلى نهاية ليف الألم ويفتح قنوات GIRK بعد المشبك.",
        ),
        Drug(
            "propofol",
            "بروبوفول",
            "مستقبِلات GABA-A",
            2.0,
            1.5,
            4.0,
            "يُطيل فتحَ قناة الكلور ويزيد موصّليتها، ويفتح بتركيزه العالي ما خارج المشابك.",
        ),
        Drug(
            "ketamine",
            "كيتامين",
            "مستقبِلات NMDA للغلوتامات",
            0.8,
            1.0,
            12.0,
            "يدخل قناةَ NMDA المفتوحة فيسدّها من داخلها.",
        ),
        Drug(
            "diazepam",
            "ديازيبام (بنزوديازيبين)",
            "مستقبِلات GABA-A (موضعُ البنزوديازيبين)",
            0.05,
            1.0,
            0.1,
            "يزيد ألفةَ المستقبِل لـGABA — فلا أثرَ له بلا GABA، ولأثره سقف.",
        ),
        Drug(
            "ssri",
            "مثبّطُ استرداد السيروتونين (سيرترالين)",
            "ناقلُ السيروتونين SERT",
            0.003,
            1.0,
            0.02,
            "يسدّ عودةَ السيروتونين إلى النهاية العصبية فيبقى في المشبك أطول.",
        ),
        Drug(
            "naloxone",
            "نالوكسون",
            "مستقبِلات μ (مُضادّ)",
            0.002,
            1.0,
            0.05,
            "يزاحم على μ ولا يُنشّطها: يُعيد ما أخمده المورفين أو الإندورفين.",
        ),
    )
}

#: أقصى ما يُنقصه تنشيطُ μ من تيّار الكالسيوم قبل المشبك (قياساتٌ على قنوات N في نهايات ألياف C)
MU_CALCIUM_MAX: Final = 0.6
#: موصّليةُ GIRK القصوى التي يفتحها μ على خلية الإسقاط (ملّي سيمنز/سم²)
MU_GIRK_MAX: Final = 0.06
#: الإندورفينُ على μ (ميكرو مول لنصف الأثر)
ENDORPHIN_EC50: Final = 0.03


def occupancy(concentration: float, ec50: float, hill: float = 1.0) -> float:
    if concentration <= 0:
        return 0.0
    c = concentration**hill
    return c / (c + ec50**hill)


@dataclass(slots=True)
class Pharmacology:
    """ما في الجسم الآن: تراكيزُ الأدوية (ميكرو مول)، وما يفرزه الجسمُ نفسُه من إندورفين."""

    levels: dict[str, float] = field(default_factory=dict)
    endorphin_um: float = 0.0

    @classmethod
    def given(cls, *keys: str, endorphin_um: float = 0.0) -> Pharmacology:
        return cls({k: DRUGS[k].dose_um for k in keys}, endorphin_um)

    def level(self, key: str) -> float:
        return self.levels.get(key, 0.0)

    def effect(self, key: str) -> float:
        drug = DRUGS[key]
        return occupancy(self.level(key), drug.ec50_um, drug.hill)

    # ————— الأثرُ على أهدافه —————

    def sodium_block(self) -> float:
        """نسبةُ قنوات الصوديوم المسدودة في موضع الحقن."""
        return self.effect("lidocaine")

    def mu_activation(self) -> float:
        """تنشيطُ مستقبِلات μ: ناهضان يتنافسان (مورفين وإندورفين) ومُضادٌّ يزاحمهما (نالوكسون)."""
        agonists = self.level("morphine") / DRUGS["morphine"].ec50_um + self.endorphin_um / ENDORPHIN_EC50
        antagonist = self.level("naloxone") / DRUGS["naloxone"].ec50_um
        return agonists / (1.0 + agonists + antagonist)

    def presynaptic_calcium(self) -> float:
        """نسبةُ ما يبقى من تيّار الكالسيوم في نهاية ليف الألم."""
        return 1.0 - MU_CALCIUM_MAX * self.mu_activation()

    def girk(self) -> float:
        return MU_GIRK_MAX * self.mu_activation()

    def gaba_a(self) -> tuple[float, float, float]:
        """(مُضاعِفُ الموصّلية، مُضاعِفُ زمن البقاء، موصّليةٌ ثابتة خارج المشابك) على GABA-A."""
        propofol = self.effect("propofol")
        benzo = self.effect("diazepam")
        gain = 1.0 + 1.5 * propofol + 1.0 * benzo
        dwell = 1.0 + 3.0 * propofol + 0.5 * benzo
        tonic = 0.25 * propofol  # البنزوديازيبين لا يفتح القناةَ بلا GABA: لا أثرَ ثابتاً له
        return gain, dwell, tonic

    def nmda_left(self) -> float:
        """نسبةُ قنوات NMDA غير المحجوبة."""
        return 1.0 - self.effect("ketamine")

    def serotonin_reuptake_left(self) -> float:
        return 1.0 - 0.9 * self.effect("ssri")

    def names(self) -> list[str]:
        return [DRUGS[k].name for k, v in self.levels.items() if v > 0]
