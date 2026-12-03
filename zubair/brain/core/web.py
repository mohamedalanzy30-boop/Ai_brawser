"""————— جلب المعرفة من الويب —————

ويكيبيديا العربية مصدرٌ بلا مفتاح: تعيد نصّاً عربياً نظيفاً من واجهتها REST.
ويُعامَل هذا النصّ كما يُعامَل الكتاب تماماً: يدخل `read()` ويخرج `ReadingReport`،
ولا يُحفَظ شيءٌ قبل أن يُجيزه الأب.

وفيه بعد ذلك أمران، كلاهما من قياسٍ على مقالاتٍ حقيقية لا من تقدير:

 ١) **العنوان الحرفيّ لا يكفي.** واجهةُ الملخّص تطلب عنوان المقالة بعينه، والأب
    يكتب ما يخطر له: «قطه»، «اكبر كوكب». فإن عادت ٤٠٤ سُئلت الموسوعةُ عن أقرب
    عنوانٍ عندها ثم أُعيد الطلب عليه — «قطه» ← «قط».

 ٢) **صدرُ المقالة تعريفٌ بالبناء، ونحوُه لا يبلغه.** جملةُ الافتتاح في ويكيبيديا
    تعريفٌ دائماً: «حلب هي مدينة في شمال سوريا وهي مركز محافظة حلب التي تعد…» —
    إحدى وثلاثون كلمة. وقارئُه يُهمل ما جاوز اثنتي عشرة، فتسقط **أنفعُ جملةٍ في
    المقالة كلِّها**، ويبقى ركامُ الوسط: «كتلته ← تصل»، «هذا ← إضافة».

    وقد قِيس على عشر مقالات فخرج صفرٌ من عشرة تعريفات، وأربعةَ عشرَ ركاماً.

    فيُستخرَج التعريف هنا: **الموضوع من عنوان المقالة** — والموسوعة تصرّح به فلا
    يُخمَّن — والمحمولُ أوّلُ اسمٍ بعد أداة الربط. وهذا ليس التفافاً على نحوه: هو
    ترجمةٌ من لغة الموسوعة إلى لغة الأب — «الأسد حيوان» — ثم يحكم نحوُه عليها
    كما يحكم على جملة أبيه، ويقف الأب بينها وبين الحفظ كما يقف دائماً.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from . import local_corpus
from .text import WEAK_LETTERS, normalize_arabic

#: سؤالُ النحو: أهذه الكلمة فعل؟ يُمرَّر من الدماغ، إذ لا نحوَ في طبقة النصّ.
#:
#: وهذا هو الحدُّ بين الطبقتين: هنا يُقرأ نصُّ الموسوعة ويُقصّ، وقسمُ الكلمة
#: يعرفه فصُّ النحو وحده. فيُسأل ولا تُكتب هنا قائمةُ أفعالٍ ثانية.
type Verbness = Callable[[str], bool]

#: مهلةٌ قصيرة: الأب ينتظر على جواله، وشبكةٌ بطيئة لا تُعلَّق الواجهةُ عليها
TIMEOUT_SECONDS = 12.0

# ————— تعريفُ العميل: لاتينيٌّ خالص، وهذا ليس ذوقاً —————
#
# كان مكتوباً «Zubair/2.0 (تطبيق تعليمي شخصي)». وترويسات HTTP تُرمَّز ascii في
# httpx، فكان بناءُ الطلب نفسه يرمي `UnicodeEncodeError` — قبل أن تُلمَس الشبكة.
# وهو ليس `httpx.HTTPError` فلا يُمسك أدناه، فيصعد إلى المسار فيسقط بالحال ٥٠٠.
# أي أن البحث في ويكيبيديا **لم يعمل مرّةً واحدة** على الجهاز. والعربية تبقى في
# كل ما يُعرَض للأب، وتخرج من الترويسة وحدها.
USER_AGENT = "Zubair/2.0 (personal educational app; +https://github.com/basil/zubair)"

_HEADERS = {"Accept": "application/json; charset=utf-8", "User-Agent": USER_AGENT}

#: ما دون هذا الطول ليس مقالةً تفيد
MIN_USEFUL_CHARS = 50

#: الجملةُ تُعرَض على الأب ليحكم على السياق، وصدرُ مقالة «سوريا» ثلاثُمئة حرف
MAX_SENTENCE_CHARS = 200


@dataclass(slots=True)
class Definition:
    """تعريفُ المقالة كما تكتبه الموسوعة: موضوعٌ من العنوان، ومحمولٌ من صدر الجملة.

    والكلمتان تخرجان بصورتهما كما وردتا — «الشمس»، «النجم» — ويتولّى المعجمُ
    تنميطَهما حين تصير حقيقة. فليس من شأن هذه الطبقة أن تعرف كيف يكتب زبير.
    """

    subject: str
    object: str
    #: الجملة كما وردت، ليحكم الأب على السياق لا على الطرفين
    sentence: str


@dataclass(slots=True)
class WebResult:
    #: نصٌّ نظيف جاهز لـ `read()` — فارغٌ إن فشل الجلب
    text: str
    #: تسمية المصدر تُعرَض في الواجهة: «ويكيبيديا: الشمس»
    source: str
    #: سببُ الفشل بالعربية إن فشل الجلب، أو None إن نجح
    warning: str | None
    #: عنوان المقالة كما سمّتها الموسوعة — قد يخالف ما كتبه الأب
    title: str = ""
    #: تعريفُ صدر المقالة، إن كان فيه تعريفٌ يقوم — مستخرَجاً بلا نحو.
    #:
    #: والدماغُ لا يأخذه: يُعيد استخراجه بنفسه ومعه نحوُه (`Zubair._defined`)،
    #: فيعرف الفعل من الاسم وهذه الطبقة لا تعرفه. وهذا هنا لمن نادى `fetch_topic`
    #: بلا دماغ — أداةَ قياسٍ أو سكربتاً.
    definition: Definition | None = None
    #: أسقَطت الشبكةُ الطلبَ؟ عندها وحدها تُسأل مكتبتُه عمّا سبق أن قرأ
    offline: bool = False
    #: رابطُ صورة المقالة إن كان لها صورة — وهي التي تراها عينُه.
    #:
    #: وكانت تصل في الرَّدّ نفسه وتُرمى: `summary` يحمل `thumbnail` إلى جانب
    #: `extract`، فالنصّ يُؤخَذ والصورةُ تُترَك. ولا طلبَ زائد في أخذها.
    #:
    #: وواحدةٌ لا أربع، وإن كانت قشرتُه تحفظ أربع زوايا لكلّ اسم: نداءُ
    #: `media-list` يُخرج لمقالة «قط» إحدى وأربعين صورة، فيها جمجمةُ قطّ ورسمٌ
    #: تشريحيّ وتمثالٌ برونزيّ من مصر القديمة — وهذه أشياءُ أخرى تحمل اسمه لا
    #: زوايا له، ولو حُفظت نماذجَ لـ«قط» لسمّى الجماجمَ قططاً. والتي في
    #: `thumbnail` هي التي اختارتها الموسوعةُ لتمثّل المقالة.
    image: str | None = None
    #: نوعُ المصدر: «موسوعة» أو «نموذج» (نموذجٌ لغويٌّ على الويب) — والشاهدُ على
    #: تعريفٍ يجب أن يكون من غير نوع ما قاله. انظر `core/sources.py`.
    kind: str = "موسوعة"


_PARENS = re.compile(r"\([^)]*\)")
_BRACKETS = re.compile(r"\[[^\]]*\]")
_TAGS = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s{2,}")


def clean(raw: str) -> str:
    """يُنظّف نصّ ويكيبيديا: أقواسٌ وأرقامُ مراجع وتنسيق لا يفيد النحو."""
    out = _PARENS.sub(" ", raw)  # (تنطق كذا) و(disambiguation)
    out = _BRACKETS.sub(" ", out)  # [1] [2] [تحرير]
    out = _TAGS.sub(" ", out)  # أي HTML متبقٍّ
    return _SPACES.sub(" ", out).strip()


# ————— استخراج التعريف من صدر المقالة —————

_STOP = re.compile(r"[.؟!؛\n\r]")
_EDGES = re.compile(r"^[\s«»\"'(),،؛:\-–—]+|[\s«»\"'(),،؛:\-–—]+$")

#: أدواتُ الربط بين العنوان ومحموله. و«تعد/يعتبر» منها: الموسوعة تكثر منها.
_COPULA = frozenset({"هو", "هي", "هما", "هم", "هن", "يعد", "تعد", "يعتبر", "تعتبر"})

#: مرادفاتُ العنوان تُعطَف عليه: «القطّ أو الهرّ أو البسّ هو حيوان أليف»
_ALIAS = frozenset({"او"})

#: صدرُ الكنية: مرادفٌ في كلمتين لا واحدة — «أبو دقيق»، «أم أربعة وأربعين».
_KUNYA = frozenset({"ابو", "ام", "ابن", "بنت"})

#: حروفٌ لا تصلح محمولاً، تُتخطّى إلى ما بعدها.
#:
#: وظروفُ المكان والزمان منها وإن كانت أسماءً في النحو: «أخطبوطيات الشكل هي
#: **فوق** رتبة من الرخويات» — «فوق» لا تقول ما هو، والقائمُ بعدها «الرخويات».
#: وقد قِيست على المقالة نفسها فخرج «فوق» محمولاً، وهو لا يعني شيئاً للأب.
_PARTICLES = frozenset(
    {
        "من", "في", "على", "عن", "الى", "مع", "بين", "ب", "ل", "و",
        "فوق", "تحت", "حول", "ضمن", "خلال", "عبر", "عند", "لدى", "دون",
        "قبل", "بعد", "منذ", "امام", "خلف", "داخل", "خارج",
    }
)

#: كم كلمةً تُلتمَس فيها أداةُ الربط بعد العنوان — بقدر مرادفاتٍ تُعطَف عليه
_COPULA_WINDOW = 6

#: ومحمولٌ **أجوف**: كمّيّةٌ أو تفضيلٌ أو تقسيمٌ يطلب طرفاً ثانياً. «الذرة أصغر»
#: ليست تعريفاً — أصغرُ ماذا؟ وهذه هي `RELATIONAL` في `reading.py` وقد زِيدت
#: ألفاظُ الموسوعة: «أحد أنواع»، «إحدى المدن»، «مجموعة من».
_HOLLOW = frozenset(
    {
        "احد", "احدى", "اول", "اخر", "اكبر", "اصغر", "اطول", "اقصر", "اكثر",
        "اقل", "افضل", "احسن", "اسوا", "اهم", "ابرز", "بعض", "كل", "نفس",
        "غير", "مثل", "عدد", "نوع", "انواع", "جزء", "اجزاء", "مجموعه", "اسم",
        "واحد", "واحده", "نحو", "حوالي", "اي", "ذلك", "هذا", "هذه", "التي",
        "الذي", "قسم", "فرع", "شكل", "حاله", "جنس", "فصيله", "رتبه", "صنف",
        "كما", "حيث", "قد", "لكن", "ايضا", "كذلك", "مؤنث", "مذكر", "مفرد",
        "جمع", "جمعها", "جمعه", "ما", "من", "لا", "ان", "انه", "بانه",
        # ظروفٌ وصفاتٌ ونسبٌ خرجت محمولاً في قياس منهج المدوّنة الحقيقي (2026-09-21، ٦٠ موضوعاً بارزاً): «ألمانيا ← رسميا»،
        # «السويد ← رسميا»، «إسطنبول ← معروفه»، «محمد ← بن» — كلُّها لا تقوم جنساً.
        "رسميا", "رسمي", "معروفه", "معروف", "بن", "ابن", "بنت", "عاده", "غالبا", "تاريخيا", "عالميا", "محليا",
    }
)

#: أبعدُ موضعٍ يُلتمَس فيه العنوان في صدر الجملة. ما جاوزه ليست جملةَ تعريف.
_TITLE_WINDOW = 8

#: كم كلمةً يُتخطّى فيها الأجوفُ التماساً لمحمولٍ قائم بعده
_HOLLOW_BUDGET = 4

#: صورةُ المحمول المقبول بعد التطبيع: حرفان عربيان فأكثر ولا شيء غيرهما — بلا حرفٍ لاتيني ولا رقمٍ ولا علامة
_ARABIC_PREDICATE = re.compile(r"[ء-ي]{2,}")

# ————— ضمائرُ الملكية لاحقةً: «جماعتُه»، «كتلتُه»، «أنثاها» — مضافٌ لا جنس —————
#
# و«ـه» وحدها لا تكفي علامةً: المعجم يُنمّط التاء المربوطة هاءً، فتصير «مادة»
# «ماده» و«مدينة» «مدينه». فحُذفت «شفافة» و«عديمة» و**«مدينة»** بوصفها مُضافاً
# إلى ضمير، وسقط أصحُّ تعريفٍ في القياس كلِّه: «حلب ← مدينة» صارت «حلب ← شمال».
#
# فالعلامةُ **التاء المفتوحة قبل الهاء**: «جماعة» + «ه» = «جماعته». وهي لا تقع
# في مؤنّثٍ سالم. وما عداها «ها/هم/هنّ» ضمائرُ لا تلتبس.
_SUFFIXED = re.compile(r"(?:ته|تها|تهم|تهن|ها|هم|هن|هما)$")

# واوُ العطف وفاؤه: «وهي» أداةُ ربطٍ كـ«هي». ولا تُقصّ إلا مع التماس الأصل
# معها لا بدلاً عنه — وإلّا صارت «فصيلة» «صيلة» و«فيل» «يل».
_CONJUNCTION = re.compile("^[وف]")


def _bare(word: str) -> str:
    """صورةُ الكلمة للعرض: بلا شكلٍ ولا علاماتٍ ملاصقة — «الشَّمْسُ» ← «الشمس»."""
    return _EDGES.sub("", normalize_arabic(word))


def _key(word: str) -> str:
    """مفتاحُ المقارنة: صورةٌ منمَّطة بلا «ال» — «القِطّ» و«قط» مفتاحُهما واحد."""
    out = _bare(word)
    return out[2:] if out.startswith("ال") and len(out) > 3 else out


def genus_key(word: str) -> str:
    """مفتاحُ المقارنة لمن خارج هذه الطبقة — انظر `_key`."""
    return _key(word)


def _first_sentence(text: str) -> str:
    for chunk in _STOP.split(text):
        trimmed = _EDGES.sub("", chunk)
        if len(trimmed.split()) >= 3:
            return trimmed
    return ""


def _title_keys(title: str) -> list[str]:
    """مفاتيحُ كلمات العنوان، بلا ما بين قوسين: «الدب الأكبر » ← [دب، اكبر]."""
    return [key for word in _PARENS.sub(" ", title).split() if (key := _key(word))]


def _same_word(word: str, key: str) -> bool:
    # `endswith` تحتمل ما لصق بالكلمة من حروفٍ لا يفصلها المسافة: «والقمر»
    current = _key(word)
    return bool(current) and (current == key or current.endswith(key))


def _after_subject(words: list[str], head: list[str]) -> int | None:
    """موضعُ ما بعد العنوان ومرادفاتِه المعطوفة عليه، أو None إن لم يفتتح الجملة.

    والعنوانُ قد يكون كلماتٍ — «محمد بن موسى الخوارزمي» — فتُطابَق كلُّها بترتيبها.
    """
    span = len(head)
    for i in range(min(len(words), _TITLE_WINDOW)):
        if i + span > len(words):
            break
        if not all(_same_word(words[i + n], head[n]) for n in range(span)):
            continue
        return i + span
    return None


#: أدنى هيكلٍ يُقبَل في المقارنة: حرفان أصليّان لا يكفيان للتفريق بين جذرين.
_MIN_SKELETON = 3


def _akin(word: str, other: str) -> bool:
    """أصورتان من جذرٍ واحد هما؟ — بهيكل الكلمة بلا حروف العلّة.

    و`WEAK_LETTERS` هي هي التي يُبنى بها شبهُ الكلمات في `text.py`: «براكين»
    و«بركان» هيكلُهما «بركن»، و«شمس» و«زقفوط» لا يلتقيان. ولا تُكتب القاعدة هنا
    ثانيةً — قائمةٌ تُكتب مرّتين تفترق.
    """
    one = WEAK_LETTERS.sub("", word)
    two = WEAK_LETTERS.sub("", other)
    if len(one) < _MIN_SKELETON or len(two) < _MIN_SKELETON:
        return False
    # واللاحقةُ تُحتمَل في الجمع: «حيوانات» ← «حنت» و«حيوان» ← «حن»
    return one.startswith(two) or two.startswith(one)


def _variant_start(words: list[str], head: list[str]) -> int | None:
    """موضعُ ما بعد لفظٍ يفتتح الجملة وهو صورةٌ من العنوان لا هو بعينه.

    فمقالة «بركان» صدرُها: «البَراكِين هي تشققاتٌ في قشرة الكواكب» — جمعٌ لا
    يطابق عنوانَها المفرد، فتسقط المطابقةُ ويسقط معها أنفعُ ما في المقالة كلِّها.
    وقد قِيس فخرج من «بركان» **لا شيء**، وهو يملك تعريفاً قائماً.

    والموسوعةُ لا تفتتح مقالةً بتعريف غير موضوعها، فيُقبَل الجمعُ وصورُ الاشتقاق
    — بشرطين معاً: أن يكون اللفظُ من هيكل العنوان نفسِه، وأن تليَه **أداةُ ربطٍ
    صريحة**. وبهما يبقى الحارسُ الأصلي قائماً: مقالةٌ عن الشمس جاءت جواباً عن
    «زقفوط» لا تعريفَ فيها، إذ لا يلتقي هيكلاهما في حرف.
    """
    if len(words) < 2:
        return None
    first = _key(words[0])
    if len(first) < 4 or not _is(_key(words[1]), _COPULA):
        return None
    if not any(_akin(first, key) for key in head):
        return None
    return 2


def _forms(key: str) -> tuple[str, ...]:
    """الكلمةُ كما هي، ومعها أصلُها بلا واو العطف — تُلتمَس في المجموعات كلتاهما."""
    if len(key) <= 2:
        return (key,)
    stripped = _CONJUNCTION.sub("", key, count=1)
    return (key,) if stripped == key else (key, stripped)


def _is(key: str, *sets: frozenset[str]) -> bool:
    return any(form in group for form in _forms(key) for group in sets)


def _hollow(key: str) -> bool:
    """أجوفُ لا يقوم محمولاً: أداةٌ، أو حرفُ جرّ، أو تفضيلٌ يطلب طرفاً ثانياً،
    أو مضافٌ إلى ضمير — «الفرس **جماعتُه** الخيل» جماعةُ ماذا؟ جماعةُ الموضوع
    نفسِه، فليست جنساً له.
    """
    if _is(key, _HOLLOW, _PARTICLES, _ALIAS):
        return True
    return len(key) > 4 and bool(_SUFFIXED.search(key))


def _verb(key: str, is_verb: Verbness | None) -> bool:
    """أفعلٌ هو؟ — والحكمُ للنحو لا لقائمةٍ هنا، فإن لم يُعطَ نحوٌ فلا حكم.

    وتُجرَّب صورتاه: «وتُجمع» بواو العطف لا يُعرَف فعلاً حتى تُنزع منه.
    """
    return is_verb is not None and any(is_verb(form) for form in _forms(key))


def _predicate_start(words: list[str], after: int, is_verb: Verbness | None = None) -> int:
    """موضعُ المحمول: بعد أداة الربط إن جاءت قبل أوّل فاصلة، وإلا فما يلي العنوانَ.

    وأداةُ الربط هي التي تحسم مرادفاتِ العنوان مهما طالت: «الدبّ الأكبر **أو
    بنات نعش الكبرى** هي كوكبة» — عدُّ المعطوفات يقف على «نعش»، والوقوف عند
    «هي» يبلغ «كوكبة».

    والوقوفُ عند الفاصلة يمنع الجملةَ الثانية أن تُقرأ محمولاً للأولى: «الماء
    مادةٌ شفافةٌ عديمة اللون والرائحة، **وهو** المكوّن الأساسي…» محمولُه «مادة»
    لا «المكوّن».

    **ولا يُوقَف عند فاصلةٍ على لا شيء**: إن كان ما يُرجَع إليه فعلاً أو أجوفَ
    فليس محمولاً أصلاً، فيُمضى في التماس أداة الربط. وقِيس على مقالة «طائر»:
    «الطَّائِرُ أو الطَّيْرُ، **وتُجمع على طيور أو أطيار**، هي مجموعةٌ من
    الفقاريَّات» — فكان يقف على «وتُجمع» فعلاً، والتعريف بعد الاعتراض.
    """
    index = after
    # «الحاسوب **أو الحاسِب أو الحاسِبَة** آلة»: معطوفٌ بـ«أو» مرادفٌ لا محمول.
    # والكنيةُ مرادفٌ في كلمتين: «الفراشة **أو أبو دقيق** حشرة» — وعدُّها كلمةً
    # واحدة يجعل «دقيق» محمولاً، وهو نصفُ كنية. قِيس على مقالة «فراشة».
    while index + 1 < len(words) and _key(words[index]) in _ALIAS:
        index += 3 if _key(words[index + 1]) in _KUNYA else 2

    fallback = index
    fallback_key = _key(words[fallback]) if fallback < len(words) else ""
    stands = bool(fallback_key) and not _hollow(fallback_key) and not _verb(fallback_key, is_verb)
    steps = 0
    while index < len(words) and steps < _COPULA_WINDOW:
        key = _key(words[index])
        if not key:  # علامةُ ترقيمٍ وحدها: «الطائرة ، هي مركبة»
            index += 1
            continue
        if _is(key, _COPULA):
            return index + 1
        # وقفٌ عند الفاصلة، إلا أن يكون ما يُرجَع إليه لا يقوم محمولاً
        if words[index].rstrip().endswith(("،", ",", "؛")) and not _hollow(key) and stands:
            return fallback
        index += 1
        steps += 1
    return fallback


#: كم كلمةً تُلتمَس فيها «من» بعد الأجوف قبل أن يُترك ويُمضى إلى ما يليه
_ANNEX_WINDOW = 2


def _past_hollow(words: list[str], index: int) -> int:
    """موضعُ ما بعد الأجوف: بعد «من» إن جاءت قريباً، وإلا فالكلمة التي تليه.

    فالأجوفُ مضافٌ يطلب مضافاً إليه، والعربيةُ تجيء به بعد «من»: «مجموعة
    **متنوعة** من **الحيوانات**». والمضيّ كلمةً كلمةً يقع على الصفة التي بينهما
    فيصير التعريف «الديناصور متنوّعة» — وهي صفةٌ لا جنس. قِيس على مقالة
    «ديناصور» فخرج «متنوّعة»، وبعد هذا «حيوانات».
    """
    for step in range(1, _ANNEX_WINDOW + 1):
        ahead = index + step
        if ahead >= len(words):
            break
        if _key(words[ahead]) == "من":
            return ahead + 1
    return index + 1


def lead_definition(title: str, text: str, *, is_verb: Verbness | None = None) -> Definition | None:
    """يستخرج تعريف صدر المقالة، أو None إن لم يكن صدرُها تعريفاً يقوم.

    و«لا شيء» جوابٌ صحيح يخرج كثيراً بقصد: «القمر هو القمر الطبيعي الوحيد
    للأرض» موضوعُها محمولُها، و«الذرة هي أصغر جزء» محمولُها أجوف. فيُترك النصّ
    لقارئه العاديّ، ولا يُخرَج للأب تعريفٌ لا يعني شيئاً.

    و`is_verb` سؤالٌ للنحو يُمرَّر من الدماغ: بلا نحوٍ يُقرأ الصدرُ حروفاً،
    فيصير الفعلُ محمولاً — «الطائر ← وتُجمع». ومن ناداها بلا نحوٍ يبقى على ما
    كان، ولا يُكتب هنا نحوٌ ثانٍ.
    """
    head = _title_keys(title)
    sentence = _first_sentence(text)
    if not head or not sentence:
        return None

    words = sentence.split()
    after = _after_subject(words, head)
    # ولفظُ الصدر قد يكون صورةً من العنوان لا هو: جمعاً أو مشتقّاً. وأداةُ الربط
    # مستهلَكةٌ في هذا الطريق، فلا تُلتمَس ثانيةً بعده.
    variant = after is None
    if variant:
        after = _variant_start(words, head)
    if after is None:
        return None

    # ثم يُتخطّى الأجوف التماساً لما يقوم بعده: «هي أصغر جزء **من العنصر**
    # الكيميائي» — «أصغر» تفضيلٌ و«جزء» تقسيمٌ، والقائمُ «عنصر».
    index = after if variant else _predicate_start(words, after, is_verb)
    obj = ""
    for _ in range(_HOLLOW_BUDGET):
        while index < len(words) and not _key(words[index]):
            index += 1
        if index >= len(words):
            return None
        obj = _bare(words[index])
        key = _key(obj)
        # والمحمولُ حروفٌ عربيةٌ خالصة، لا اسمٌ لاتينيٌّ ولا صيغةٌ ولا رقم: «الزبرجد هو Olivine معدن» كانت
        # تُحفَظ `زبرجد ← olivine` بوسم «المقروء» (ومثلُها «SiO2»)، والشرطُ كان يرفض ما **بدأ** برقمٍ وحده.
        # فيُتخطّى إلى ما بعده كما يُتخطّى الأجوف: «معدن» هنا.
        if (
            _ARABIC_PREDICATE.fullmatch(key)
            and key not in head
            and not _hollow(key)
            and not _verb(key, is_verb)
        ):
            break
        index = _past_hollow(words, index)
        obj = ""
    if not obj:
        return None

    shown = sentence
    if len(shown) > MAX_SENTENCE_CHARS:
        shown = shown[:MAX_SENTENCE_CHARS].rsplit(" ", 1)[0] + "…"
    # وموضوعُه العنوانُ بلا ما بين قوسين: «الدبّ الأكبر» لا «الدبّ الأكبر (كوكبة)»
    return Definition(subject=_bare(_PARENS.sub(" ", title)), object=obj, sentence=shown)


# ————— الجلب —————


async def _summary(client: httpx.AsyncClient, title: str) -> WebResult | None:
    """ملخّصُ مقالةٍ بعنوانها الحرفيّ، أو None إن لم تكن عند الموسوعة بهذا الاسم."""
    encoded = quote(title.strip(), safe="")
    url = f"https://ar.wikipedia.org/api/rest_v1/page/summary/{encoded}"
    source = f"ويكيبيديا: {title}"

    response = await client.get(url, headers=_HEADERS)
    if response.status_code == 404:
        return None
    if not response.is_success:
        return WebResult("", source, f"أعاد الخادم خطأً ({response.status_code}). جرّب لاحقاً.")

    try:
        data = response.json()
    except ValueError:
        return WebResult("", source, "لم أستطع قراءة ردّ الخادم.")

    raw = data.get("extract", "") if isinstance(data, dict) else ""
    found = data.get("title", title) if isinstance(data, dict) else title
    text = clean(raw if isinstance(raw, str) else "")
    titled = f"ويكيبيديا: {found}"

    if len(text) < MIN_USEFUL_CHARS:
        return WebResult("", titled, "المقالة قصيرةٌ جداً أو لا تحوي نصّاً مفيداً.", title=found)

    return WebResult(
        text,
        titled,
        None,
        title=found,
        definition=lead_definition(found, text),
        image=_thumbnail(data),
    )


def _thumbnail(data: object) -> str | None:
    """رابطُ صورة المقالة من الرَّدّ نفسه — لا طلبَ ثانٍ ولا تخمين.

    و`thumbnail` لا `originalimage`: الأولى مقصوصةٌ عند ثلاثمئة بكسل، والثانية
    قد تبلغ ألفين. وشبكيةُ زبير اثنتان وثلاثون خلية، فالكبيرةُ تُصغَّر إليها
    فتُرمى تسعةُ أعشارها — وقد كلّفت بياناتِ جوالٍ وذاكرةً لا تُردّان.
    """
    if not isinstance(data, dict):
        return None
    thumb = data.get("thumbnail")
    if not isinstance(thumb, dict):
        return None
    source = thumb.get("source")
    if not isinstance(source, str) or not source.startswith("https://"):
        return None
    return source


def _candidates(topic: str) -> list[str]:
    """العناوينُ التي تُجرَّب حرفيّاً قبل اللجوء إلى البحث.

    والأبُ يكتب بـ«ال» كما يُتكلَّم: «التفاحة». وعناوينُ ويكيبيديا نكرةٌ غالباً:
    «تفاحة». وبحثُها عن «التفاحة» يُخرج «التفاحة الممنوعة » — مسلسلاً. فتُجرَّب
    النكرةُ قبل أن يُسأل البحث، وهي أصدقُ من أقرب ما يجده.

    وعبارةٌ من كلمتين، الأبُ يعرّف كلتيهما: «الذكاء الاصطناعي». ونزعُ «ال» من
    أولى الكلمتين فقط يُبقي الثانية معرَّفةً («ذكاء الاصطناعي») فلا يطابق شيئاً؛
    فتُجرَّب صورةٌ ثالثة تُسوّي الكلمتين معاً، بعد الصورتين السابقتين لا بدلاً
    منهما.
    """
    out = [topic]
    bare = _EDGES.sub("", topic)
    if bare.startswith("ال") and len(bare) > 3:
        out.append(bare[2:])
    words = bare.split()
    if len(words) > 1:
        per_word = " ".join(w[2:] if w.startswith("ال") and len(w) > 3 else w for w in words)
        if per_word not in out:
            out.append(per_word)
    return out


def candidates(topic: str) -> list[str]:
    """العناوينُ التي تُجرَّب حرفيّاً — لكل موسوعةٍ بواجهة MediaWiki. انظر `_candidates`."""
    return _candidates(topic)


def fits_search(topic: str, found: str) -> bool:
    """أيصلح ما وجده البحثُ جواباً عمّا كتبه الأب؟

    والبحثُ يجيب دائماً: ليس عند الموسوعة مقالةٌ اسمها «وقت»، فأقربُ ما عندها
    **«معطيات الوقت الفعلي»** — وصدرُها «هي معلومات تُعرض فور جمعها». فخرج
    للأب: «الوقت ← معلومات». لا كذبَ في الاستخراج، والمقالةُ نفسُها ليست جواباً.

    والحدُّ يفرّق بين حالين:

     * **كلمةٌ واحدة اسمٌ**: لا يُقبَل إلا عنوانٌ **صدرُه** هو، أو صورةٌ منه —
       «قطه» ← «قط»، و«أخطبوط» ← «أخطبوطيات الشكل». و«معطيات الوقت الفعلي»
       صدرُه «معطيات» فلا يُقبَل، ويُقال «ما لقيت» — وهو الصدق.
     * **كلمتان فأكثر وصفٌ**: «أكبر كوكب» لا مقالةَ بهذا الاسم أصلاً، والبحثُ
       وحده يفكّه. فيُقبَل ما وجد، وهذا هو موضعُه الذي بُني له.
    """
    if len(topic.split()) > 1:
        return True
    head = _title_keys(found)
    asked = _key(topic)
    if not head or not asked:
        return False
    # والتاءُ المربوطة تُنمَّط هاءً، فـ«قطه» و«قط» اسمٌ واحد
    return head[0] == asked or head[0].rstrip("ه") == asked.rstrip("ه") or _akin(head[0], asked)


async def _closest_title(client: httpx.AsyncClient, query: str) -> str | None:
    """أقربُ عنوانٍ عند الموسوعة لما كتبه الأب — «قطه» ← «قط»، أو None إن لم تجد."""
    response = await client.get(
        "https://ar.wikipedia.org/w/api.php",
        headers=_HEADERS,
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": "1",
            "format": "json",
            "formatversion": "2",
        },
    )
    if not response.is_success:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    hits = (data.get("query") or {}).get("search") or [] if isinstance(data, dict) else []
    if not hits or not isinstance(hits[0], dict):
        return None
    found = hits[0].get("title")
    return found if isinstance(found, str) and found.strip() else None


def _local_fallback(topic: str) -> WebResult | None:
    """آخرُ محاولة: فهرسٌ محلّي مضغوط من مدوّنة ويكيبيديا (`local_corpus.py`) —
    اختياريٌّ بالكامل، ولا يُلمَس أصلاً ما لم يضبط `ZUBAIR_CORPUS_DB` قارئٌ يريده.

    وليس أوّل ما يُحاوَل بقصد: الشبكةُ الحيّة أحدثُ وأدقّ عنواناً (بحثٌ حقيقي
    عند التباس الاسم، صورةٌ، عنوانٌ مصحَّح) — فهذا فهرسٌ خامٌ من نسخةٍ واحدة
    مجمَّدة، يُلجأ إليه حين تعجز الشبكةُ أو تغيب، لا بدلاً منها.
    """
    path = local_corpus.db_path()
    if path is None:
        return None
    article = local_corpus.read_article(topic, path)
    if article is None or len(article.text) < MIN_USEFUL_CHARS:
        return None
    return WebResult(
        article.text,
        f"ويكيبيديا (نسخة محلية): {article.title}",
        None,
        title=article.title,
        definition=lead_definition(article.title, article.text),
    )


async def _other_sources(topic: str) -> WebResult | None:
    """ما بعد ويكيبيديا ونسختِها المحلية: موسوعاتٌ أخرى ثم نموذجٌ على الويب (`core/sources.py`).

    ولا يُسقط عطبُها البحثَ: ما لم تجده يُقال «ما لقيت» كما كان يُقال قبلها.
    """
    from . import sources

    try:
        return await sources.fallback(topic)
    except Exception:
        return None


async def fetch_topic(topic: str) -> WebResult:
    """يجلب ملخّص مقالة ويكيبيديا العربية للموضوع المُعطى.

    يُحاوِل العنوان الحرفيّ أوّلاً؛ فإن لم يكن عند الموسوعة مقالةٌ بهذا الاسم
    سألها عن أقرب ما عندها وأعاد الطلب عليه. وكلُّ استثناء شبكي يُمسَك فلا
    يُسقط الجلسة — ويُرفَع معه علَمُ `offline` ليُسأل عندها مخزونُ ما قرأ، وقبل
    ذلك الفهرسُ المحلي إن كان مضبوطاً (`_local_fallback`).
    """
    topic = topic.strip()
    source = f"ويكيبيديا: {topic}"
    missing = f"لم أجد «{topic}» في ويكيبيديا. جرّب اسماً آخر."

    # من ضبط الفهرسَ أوّلاً (`ZUBAIR_CORPUS_FIRST`) يُسأل قبل الشبكة، وما لم يجده
    # يمضي إلى الشبكة كما كان: الفهرسُ يطابق العنوانَ المفتاحيَّ فقط، والبحثُ
    # عن أقرب اسمٍ عند الالتباس عند الموسوعة الحيّة وحدها.
    if local_corpus.prefer_local():
        local = _local_fallback(topic)
        if local is not None:
            return local

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=True) as client:
            # المهلةُ لكلِّ طلب، والمحاولاتُ متتابعة. ولا تطول انتظارةُ الأب
            # بتتابعها: طلبٌ يعلَّق يرمي `HTTPError` فيخرج من الحلقة كلِّها،
            # وما لا يعلَّق يردّ سريعاً — و٤٠٤ أسرعُ ردٍّ عندهم.
            found: WebResult | None = None
            for attempt in _candidates(topic):
                got = await _summary(client, attempt)
                if got is not None and got.text:
                    found = got
                    break
                # أوّلُ ردٍّ يُبلَّغ للأب إن خابت المحاولات كلُّها — وخطأُ خادمٍ
                # أنفعُ له من «لم أجد»، إذ يقول له أن يُعيد لا أن يُبدّل الاسم
                found = found if found is not None else got
            if found is None or not found.text:
                # وما يجده البحثُ يُوزَن قبل أن يُقرأ: البحثُ يجيب دائماً، وليس
                # كلُّ جوابٍ جواباً عمّا سُئل. انظر `fits_search`.
                closest = await _closest_title(client, topic)
                fitting = closest if closest and fits_search(topic, closest) else None
                better = await _summary(client, fitting) if fitting else None
                if better is not None and better.text:
                    found = better
    except httpx.HTTPError:
        local = _local_fallback(topic)
        if local is not None:
            return local
        # ويكيبيديا لا تُبلَغ — وقد تُبلَغ غيرُها: حجبٌ أو حدُّ طلبات عندها لا انقطاعٌ عام
        other = await _other_sources(topic)
        if other is not None:
            return other
        return WebResult("", source, "تعذّر الوصول إلى الويكيبيديا. تحقّق من الاتصال.", offline=True)

    if found is None or not found.text:
        local = _local_fallback(topic)
        if local is not None:
            return local
        # ولا يقف عند موسوعةٍ واحدة: ما ليس فيها يُسأل عنه غيرُها، ثم النموذج
        other = await _other_sources(topic)
        if other is not None:
            return other

    return found if found is not None else WebResult("", source, missing)
