"""————— تصنيفُ الكلمة شبكاتٌ تتعلّم: اسمٌ أم فعل، ومذكّرٌ أم مؤنّث، ومفردٌ أم جمع (2026-09-24) —————

الجزءُ الثاني من تحويل النحو تحت «تعلّمُ الآلة أوّلاً». كانت `Syntax.classify` ثلاثَ سلاسل شروطٍ مرتّبة
(`_part_of_speech` و`_gender_of` و`_number_of`)؛ وصارت ثلاثَ شبكاتٍ من `core/decision_net.py` — **تولد تحسب
السلاسلَ حرفاً بحرف** (مُثبَتٌ على كلِّ تركيبٍ للإشارات في `tests/test_word_net.py`) ثم تتعلّم ممّا يسمع، كما
يتعلّم الطفلُ أقسامَ الكلام من الكلام لا من كتاب:

 * **الجنسُ من المطابقة**: علّمه «الشمس ساخنة» — صفةٌ تتأنّث — فالشمسُ مؤنّثة؛ و«القمر ساخن» فالقمرُ مذكّر
   (`Zubair._learn_word_classes`). وهذا يسدّ ما لا تراه العلامة: «شمس» و«أرض» و«نار» مؤنّثاتٌ بلا تاء.
 * **العددُ من العدّ**: «عندي ثلاث قطط» — المعدودُ بعد الثلاثة إلى العشرة جمع؛ وبعد الحادي عشر فما فوق مفرد
   («عشرون قطة»).
 * **القسمُ من الدرس**: موضوعُ الدرس اسم («الفسطاق حيوان»)، ومحمولُ خزانة الفعل فعل («الحصان يأكل»).

ولا تنقلب كلمةٌ من شاهدٍ واحد: خطوةُ ممرّ الكلمة (`WORD_LEX_RATE`) تُنقص الفرقَ نحو أربعٍ في المرّة، فشاهدان لا
يكفيان وثلاثةٌ متّفقة تكفي — والأبُ قد يلحن («القطة كبير»)، فلحنٌ عابرٌ لا يُعلّم خطأً. وممرُّ الكلمة **الكلمةُ
وجذعُها وحدهما** لا مقاطعُها: ما يُتعلَّم عن «شمس» لا يمسّ «شمعة».
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, TypedDict

from .decision_net import DecisionNet, DecisionNetState, Rule, hashed

# ————— القسم —————

POS_SIGNALS: tuple[str, ...] = (
    "تعريف",  # بأداة تعريف: أقطعُ علامة، الفعلُ لا يقبلها
    "اسم_معروف",  # في قائمة الأسماء
    "فعل_معروف",  # في قائمة الأفعال
    "صفة_معروفة",  # في قائمة الصفات
    "لفظ_عدد",  # ثلاثة، عشرة…
    "تاء_مربوطة",  # تنتهي بها (هاءً بعد التطبيع) وطولُها أربعة فأكثر
    "جمع_سالم",  # «ـات/ـون/ـين/ـان» وطولُها خمسة فأكثر
    "ميم_تاء",  # «مـ/تـ» في أوّلها وبعدها حرفٌ خارج «ا-ي»، بذيل اسم («ـه/ـات/ـين»)
    "مضارع",  # حرفُ مضارعة في أوّل ثلاثيٍّ أو رباعيّ بلا تاء مربوطة
    "مضارع_شامي",  # «بيروح»: الباء قبل المضارع بلا ذيل اسم
    "ماض",  # تاءُ الفاعل أو واو الجماعة أو «نا»، أربعةٌ فأكثر بلا تاء مربوطة
)
POS_RULES: tuple[Rule, ...] = (
    (("تعريف",), (), "اسم"),
    (("اسم_معروف",), (), "اسم"),
    (("فعل_معروف",), (), "فعل"),
    (("صفة_معروفة",), (), "اسم"),
    (("لفظ_عدد",), (), "اسم"),
    (("تاء_مربوطة",), (), "اسم"),
    (("جمع_سالم",), (), "اسم"),
    (("ميم_تاء",), (), "اسم"),
    (("مضارع",), (), "فعل"),
    (("مضارع_شامي",), (), "فعل"),
    (("ماض",), (), "فعل"),
    ((), (), "مجهول"),
)
POS_OUTPUTS: tuple[str, ...] = ("اسم", "فعل", "حرف", "مجهول")

# ————— الجنس —————

GENDER_SIGNALS: tuple[str, ...] = (
    "مؤنث_بالاستعمال",  # في قائمة المؤنّث بلا علامة (شمس، أرض…)
    "هاء_تأنيث",  # تاءٌ مربوطة (هاءٌ بعد التطبيع) وطولُه ثلاثة فأكثر
    "لاحقة_تأنيث",  # «ـاء» أو «ـي» في آخره، أربعةٌ فأكثر
    "تاء_جمع",  # «ـات»
)
GENDER_RULES: tuple[Rule, ...] = (
    (("مؤنث_بالاستعمال",), (), "مؤنث"),
    (("هاء_تأنيث",), (), "مؤنث"),
    (("لاحقة_تأنيث",), (), "مؤنث"),
    (("تاء_جمع",), (), "مؤنث"),
    ((), (), "مذكر"),
)
GENDER_OUTPUTS: tuple[str, ...] = ("مذكر", "مؤنث", "مجهول")

# ————— العدد —————

NUMBER_SIGNALS: tuple[str, ...] = (
    "جمع_تكسير",  # في قائمة جموع التكسير
    "مفرد_شبيه",  # مفردٌ بلاحقة جمعٍ أو تثنية صدفةً («ليمون»، «بستان»)
    "مثنى",  # «ـتان/ـتين»: مثنّى المؤنّث، خمسةٌ فأكثر
    "جمع",  # «ـون/ـات»، أربعةٌ فأكثر
    "ضمير_جمع",  # «هم»، «نحن»…
    "ين_ملتبسة",  # «ـين» وحدها: جمعٌ أم مثنّى أم مفرد — لا دليل
)
NUMBER_RULES: tuple[Rule, ...] = (
    (("جمع_تكسير",), (), "جمع"),
    (("مفرد_شبيه",), (), "مفرد"),
    (("مثنى",), (), "مثنى"),
    (("جمع",), (), "جمع"),
    (("ضمير_جمع",), (), "جمع"),
    (("ين_ملتبسة",), (), "مجهول"),
    ((), (), "مفرد"),
)
NUMBER_OUTPUTS: tuple[str, ...] = ("مفرد", "مثنى", "جمع", "مجهول")

#: خاناتُ ممرّ الكلمة لكل شبكة
WORD_LEXICAL_DIM = 2048
#: خطوةُ ممرّ الكلمة من شاهدٍ واحد (مقسومةً على خاناته): شاهدان لا يقلبان الكلمة، وثلاثةٌ متّفقة تقلبها
WORD_LEX_RATE = 2.0
#: ومعدّلُ طبقة الخرج: قاعدةٌ عامّة لا تتغيّر إلا بمئات الشواهد
WORD_OUT_RATE = 0.005


def word_features(word: str, stem: str) -> tuple[int, ...]:
    """خاناتُ ممرّ الكلمة: الكلمةُ كما قيلت وجذعُها بلا أداة تعريف — «القطة» و«قطة» جذعٌ واحد."""
    return hashed(["ك:" + word, "ج:" + stem], WORD_LEXICAL_DIM)


def stem_features(stem: str) -> tuple[int, ...]:
    """والجنسُ والعددُ من الجذع وحده — كما كانت شروطُهما."""
    return hashed(["ج:" + stem], WORD_LEXICAL_DIM)


class WordNetsState(TypedDict):
    pos: DecisionNetState
    gender: DecisionNetState
    number: DecisionNetState


class WordNets:
    """شبكاتُ تصنيف الكلمة الثلاث."""

    __slots__ = ("gender", "number", "pos")

    def __init__(self) -> None:
        self.pos = DecisionNet(POS_SIGNALS, POS_RULES, POS_OUTPUTS, lexical_dim=WORD_LEXICAL_DIM)
        self.gender = DecisionNet(GENDER_SIGNALS, GENDER_RULES, GENDER_OUTPUTS, lexical_dim=WORD_LEXICAL_DIM)
        self.number = DecisionNet(NUMBER_SIGNALS, NUMBER_RULES, NUMBER_OUTPUTS, lexical_dim=WORD_LEXICAL_DIM)

    def learn(self, net: DecisionNet, signals: Sequence[float], features: Sequence[int], target: str) -> float:
        return net.learn(signals, features, target, lex_rate=WORD_LEX_RATE, out_rate=WORD_OUT_RATE)

    @property
    def lessons(self) -> int:
        return self.pos.lessons + self.gender.lessons + self.number.lessons

    def save(self) -> WordNetsState:
        return {"pos": self.pos.save(), "gender": self.gender.save(), "number": self.number.save()}

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return
        self.pos.load(state.get("pos"))
        self.gender.load(state.get("gender"))
        self.number.load(state.get("number"))
