"""————— الحاسّة ومنطقة شكل الكلمة —————

هذا أول ما يلمس كلامك في دماغ زبير. وظيفته أن يحوّل حرفاً كتبتَه على جوالك إلى
شيء يستطيع باقي الدماغ التفكير به: رموز مطبّعة، ورقم لكل كلمة يعرفها، ومتجه
ملامح لكل كلمة لم يسمعها في حياته.

القرار المركزي هنا أن الكلمة المجهولة لا تُرمى ولا تُعامَل رمزاً واحداً («UNK»
كما تفعل الشبكات الجاهزة)، بل تُمثَّل بشكل حروفها. لأن الطفل الذي يسمع «يكتب»
أول مرة وقد سمع «كاتب» قبلها لا يبدأ من الصفر: شكل الكلمة نفسه دليل على معناها
في لغة اشتقاقية كالعربية. هذا هو الفرق بين دماغ يخمّن ودماغ ينتظر أن تُعلّمه كل
صورة من صور الجذر على حدة.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, NotRequired, TypedDict

from .net import Embedding, EmbeddingState
from .tensor import Rng, Vec, checked_vec, norm, scale_into, vec
from .types import DIMS

# ————— التطبيع —————

#: محارف اتجاه وصفر-عرض تلتصق بالنصّ المنسوخ من تطبيقات المحادثة. لا تُرى بالعين
#: لكنها تجعل كلمتين متطابقتين ظاهرياً كلمتين مختلفتين في الخريطة.
#:
#: وتُكتب بأرقامها لا بأنفسها: محرفٌ لا يُرى في المصدر لا يُراجَع ولا يُنقَل
#: بأمان، وقد ضاع واحدٌ منها في نسخٍ قبل أن تُكتب هكذا.
INVISIBLE = re.compile("[\u200b-\u200f\u061c\ufeff]")

#: التشكيل والمدّ القرآني: صوت لا معنى، فلو لم نحذفه صار لكل حركة معجم منفصل.
#: 064B-0652 الحركات والسكون والشدّة، و0670 الألف الخنجرية، و06D6-06ED علامات
#: الوقف والتجويد.
DIACRITICS = re.compile("[ً-ْٰۖ-ۭ]")

#: التطويل («ســلام») زخرفة خطّية لا حرف.
TATWEEL = re.compile("ـ")

#: الألفات: آ أ إ ٱ ← ا. الأب يكتب على جوال بلا همزات نصف الوقت، ولو فرّقنا
#: بينها لصار «أسد» و«اسد» شيئين لا يجمعهما شيء. الهمزة المستقلّة (ء) والهمزة
#: على واو أو ياء تبقى: حذفها يغيّر المعنى لا الإملاء.
ALEFS = re.compile("[آأإٱ]")
#: الياء المقصورة: «علي» و«على» صورتان لحرف واحد في كتابة الجوال.
YA_MAQSURA = re.compile("ى")
#: التاء المربوطة ← هاء، للمقارنة وحدها. النصّ المعروض يبقى في `Percept.raw`.
TA_MARBUTA = re.compile("ة")

#: الأرقام العربية-الهندية (٠-٩) والفارسية (۰-۹).
ARABIC_INDIC_DIGITS = re.compile("[٠-٩۰-۹]")
WHITESPACE = re.compile(r"\s+")

#: أداةُ التعريف بصورها الثلاث — تُسقَط من مقدّمة الصورة المسموعة
DEFINITE_PREFIX = re.compile("^(ال|أل|ٱل)")


def _fold_digits(text: str) -> str:
    """يوحّد كل صور الأرقام إلى 0-9 كي يكون «٣» و«3» عدداً واحداً في المعجم."""

    def replace(match: re.Match[str]) -> str:
        code = ord(match.group(0))
        base = 0x06F0 if code >= 0x06F0 else 0x0660
        return chr(0x30 + (code - base))

    return ARABIC_INDIC_DIGITS.sub(replace, text)


def _collapse_repeats(text: str) -> str:
    """يقلّص تكرار الحرف الواحد إلى مرّتين: «سلاااام» ← «سلاام».

    المدّ في الكتابة العربية عاطفة لا معنى، فلو تركناه صار لكل درجة انفعال كلمة
    جديدة في المعجم. نُبقي حرفين لا حرفاً واحداً لأن التضعيف الحقيقي موجود في
    العربية («مدّ» و«مد») والخلط بينهما يُفقد معنى.

    الأرقام مستثناة: «333» عدد لا مدّ، وتقليصه يغيّر القيمة.
    """
    out: list[str] = []
    previous = ""
    run = 0
    for ch in text:
        if ch == previous:
            run += 1
        else:
            previous = ch
            run = 1
        if run <= 2 or ("0" <= ch <= "9"):
            out.append(ch)
    return "".join(out)


def normalize_arabic(text: str) -> str:
    """الصورة المعيارية للمقارنة.

    النصّ الأصلي يبقى محفوظاً في `Percept.raw` لأن لهجة الأب هي ما يتعلّم زبير
    أن يتكلّم به، والتطبيع يمحوها.
    """
    if not isinstance(text, str) or not text:
        return ""
    # نصٌّ منسوخٌ من قارئ PDF أو تطبيقٍ آخر قد يصل مفكَّكاً (NFD): حرفٌ وعلامةُ
    # تركيبٍ منفصلة بدل الحرف المدمج. فتُعاد الحروف الأصلية أولاً، وإلا انكسرت
    # الكلمة لاحقاً في WORD_RUN على العلامة التي تنجو من DIACRITICS.
    out = unicodedata.normalize("NFC", text)
    out = INVISIBLE.sub("", out)
    out = DIACRITICS.sub("", out)
    out = TATWEEL.sub("", out)
    out = ALEFS.sub("ا", out)
    out = YA_MAQSURA.sub("ي", out)
    out = TA_MARBUTA.sub("ه", out)
    out = _fold_digits(out)
    # بعد حذف التشكيل لا قبله: «سلاـاام» بحركات متناثرة يجب أن يُقلَّص كأنه متّصل
    out = _collapse_repeats(out)
    # العربية بلا حالة أحرف، والتصغير يخصّ ما يدخل من إنجليزية:
    # «Zubair» و«zubair» اسم واحد
    return WHITESPACE.sub(" ", out.lower()).strip()


# ————— التجزئة —————

#: كل ما ليس حرفاً ولا رقماً فاصلٌ. عقد التوصيل يسمّي الفواصل عدّاً (، ؛ ؟ ! . :
#: « » " ' ( ) - —) وكلها داخلة في هذا التعريف، ويكسب معها ما لم يُعدّ: الرموز
#: التعبيرية وعلامات الترقيم الغريبة. القائمة البيضاء أسلم من السوداء هنا لأن ما
#: نجهله من رموز لوحة المفاتيح أكثر ممّا نعرفه.
#:
#: و`[^\W_]` هي `[\p{L}\p{N}]` بلغة بايثون: كلُّ ما يُعَدّ حرفاً أو رقماً في
#: يونيكود، خلا الشرطة السفلية — وهي عندها حرفٌ وليست عندنا.
WORD_RUN = re.compile(r"[^\W_]+", re.UNICODE)

#: واصلُ المفتاح المركَّب (إضافة: «عاصمه_فرنسا»). الشرطةُ السفلية ليست من `WORD_RUN` فلا يحملها رمزٌ مفرد قط.
COMPOUND_JOINER = "_"


def tokenize(text: str) -> list[str]:
    """يفكّ الجملة إلى كلمات مطبّعة.

    لا يُحذف رمز لأنه «كلمة وظيفية»: أدوات الاستفهام وحروف الجرّ هي حاملة القصد
    عند زبير، وحذفها — كما تفعل قوائم الكلمات الموقوفة في معالجة النصوص — يمحو
    السؤال نفسه فيصير كلاماً عادياً.

    ويُفصَل ما لصق: «ماهو» كلمتان لا واحدة — انظر `_split_merged`.
    """
    normalized = normalize_arabic(text)
    if not normalized:
        return []
    out: list[str] = []
    for token in WORD_RUN.findall(normalized):
        out.extend(_split_merged(token))
    return _canonical_questions(out, _named_aya(text, len(out)))


def _named_aya(text: str, count: int) -> frozenset[int]:
    """مواضعُ «آية» (اسماً أو آيةً) في الجملة — لا تُقرأ «إيه» المصرية وإن تطابقتا بعد التطبيع.

    يُعرَف ذلك من إملاء الأب قبل أن يُطبَّع: «آ» في أوّلها أو «ة» في آخرها (`ايه` المصرية لا تُكتب بهما). كانت
    «اسمها آية» تصير «اسمها شو» فيُجاب «شو يعني اسمها؟» (2026-09-23). ولا تُعرَف المواضع إلا إن طابق عددُ الكلمات
    الخامُ عددَها المطبَّع (لا لصقَ فُصِل) — وإلا لم يُحمَ شيءٌ وبقي السلوكُ كما كان.
    """
    if "آ" not in text and "ة" not in text:
        return frozenset()
    rough = WORD_RUN.findall(TATWEEL.sub("", DIACRITICS.sub("", unicodedata.normalize("NFC", text))))
    if len(rough) != count:
        return frozenset()
    return frozenset(
        i for i, word in enumerate(rough) if ALEFS.sub("ا", word) in ("اية", "ايه") and ("آ" in word or "ة" in word)
    )


# ————— أدواتُ استفهامٍ بلهجات الأب: تُطبَّع إلى «شو» عند منطقة شكل الكلمة —————
#
# «ويش هذا» (خليجية) و«ايه ده» (مصرية) لم تكونا أداتي استفهام عند أيٍّ من الفصوص، فكانتا جملتين
# اسميّتين تُحفَظ منهما حقيقةٌ مختلَقة، وكان الأبُ الخليجي أو المصري يسأل فيسمع «واضح» (قِيس
# 2026-09-19 على مسار الجوال). والعلاجُ هنا **في التطبيع لا في جدول أداةٍ بعد جدول**: ما يصل
# الفصوصَ كلَّها بعد هذه الدالّة «شو» الذي تعرفه كلُّها — النحوُ والجذعُ وبروكا، **والمصنِّفُ
# المتعلَّم الذي رأى «شو» في تدريبه ولم يرَ «ويش»**. ولو أُضيفت الأداةُ إلى جدول النحو وحده لبقي
# المصنِّف يقرأ «ويش» كلمةً مجهولة، ثم يُدرَّب على ما لا يجوز أن يُدرَّب عليه.
#
# وصورةُ الأب لا تضيع: `tokenize_surface` تحفظها كما كُتبت، و`_remember_surfaces` لا تقرن
# صورةً لا تُطبَّع إلى مفتاحها.

#: «ما» بالخليجية. لا التباسَ فيها: لا معنى آخر لـ«ويش».
_GULF_WHAT = "ويش"
#: «وش» بالخليجية أيضاً، لكنّها بالمصرية «وجه» — فلا تُقرأ سؤالاً إلا أوّلَ جملةٍ فيها غيرُها
#: (`وش تبي`)، وكلمةٌ وحدها تبقى كما هي.
_GULF_WHAT_SHORT = "وش"
#: «إيه» المصرية بمعنى «ما»، وهي بالشامية «نعم» (`إيه، صح`) وبعد التطبيع تشبه «آية» — فلا تُقرأ
#: سؤالاً إلا بموضعٍ يُميّزها، انظر `_is_egyptian_what`.
_EGYPTIAN_WHAT = "ايه"
_EGYPTIAN_DEMONSTRATIVES: frozenset[str] = frozenset({"ده", "دي", "دا", "دول"})

#: وأدواتٌ لا تلتبس بغير الاستفهام في لهجةٍ من لهجاته، فتُطبَّع حيث وقعت. كانت في جدول النحو (`QUESTION_TOOLS`)
#: وغائبةً عن كاشف السؤال، فـ«ايش القطة» بلا علامةٍ تُقرأ خبراً وتُحفَظ `ايش ← قطه` بلسان أبيه، و«امتى العيد»
#: يُجاب عنها ثم تُحفَظ `امتي ← عيد` (قِيس 2026-09-23). و«كام» (المصرية) لا تُطبَّع «كم» لأن «كم» ملتبسةٌ بموضعها
#: («عندك كام قطة» كانت ستصير خبراً): تدخل الأدوات القاطعة بلفظها، ومعها «قديش» الشامية.
_DIALECT_TOOLS: dict[str, str] = {
    "ايش": "شو", "شنو": "شو", "شلون": "كيف", "فين": "وين", "امتي": "متي", "ليه": "ليش",
}


def _is_egyptian_what(tokens: Sequence[str], i: int) -> bool:
    """أ«ايه» هنا «ما» لا «نعم» ولا «آية»؟

    أربعةُ مواضع لا خامس لها، وكلُّها بنيةٌ لا تخمين: قبل إشارةٍ مصرية («ايه ده»)، أو آخرَ جملةٍ
    فيها غيرُها («اسمك ايه»، «بتعمل ايه»)، أو جملةٌ من كلمتين ثانيتهما معرَّفة («ايه الجاموسة»)، أو
    ثلاثٌ: «ايه» + معرَّفٌ + إشارة («ايه القطة دي»). وما عداها — «ايه، القطة حيوان» و«ايه صح» — تبقى
    «نعم» كما هي.
    """
    n = len(tokens)
    if i + 1 < n and tokens[i + 1] in _EGYPTIAN_DEMONSTRATIVES:
        return True
    if i == n - 1 and n >= 2:
        return True
    if i == 0 and n == 2 and tokens[1].startswith("ال"):
        return True
    # «ايه القطة دي؟»: ما + معرَّفٌ + إشارةٌ مصرية تختم الجملة (رابعُ المواضع — كانت تُقرأ «دي» موضوعاً
    # فيُقال «ما بعرف شو دي» وهو يعرف القطة؛ `lng-01` في ورقة الجبهة). ولا تُقبَل بلا الإشارة الأخيرة:
    # «ايه القطة حيوان» تبقى «نعم» + درساً.
    return i == 0 and n == 3 and tokens[1].startswith("ال") and tokens[2] in _EGYPTIAN_DEMONSTRATIVES


def _canonical_questions(tokens: list[str], named: frozenset[int] = frozenset()) -> list[str]:
    out = list(tokens)
    for i, token in enumerate(tokens):
        gulf = token == _GULF_WHAT or (token == _GULF_WHAT_SHORT and i == 0 and len(tokens) > 1)
        if gulf or (token == _EGYPTIAN_WHAT and i not in named and _is_egyptian_what(tokens, i)):
            out[i] = "شو"
        elif token in _DIALECT_TOOLS:
            out[i] = _DIALECT_TOOLS[token]
    return out


# ————— «ما أجملَ القمر!»: تعجّبٌ لا سؤال —————
#
# «ما» + صيغةُ «أفعل» + معرَّفٌ، بلا علامة استفهام. كانت تُقرأ سؤالاً عن الجنس فيُجاب «ما بعرف»،
# وتُقرأ نفياً («ما» أوّلَ الجملة)، وتُبنى منها حقيقةٌ `احلى ← القمر`. والشرطُ صيغةٌ لا معجم:
# وزنُ التفضيل (ألفٌ فحرفٌ غيرُ علّةٍ فحرفان أو ثلاثة) لا يبدأ بـ«اسم» (`ما اسمك`) ولا ينتهي بتاء
# فاعل (`ما احسنت الجواب` نفيٌ بفعلٍ ماضٍ لا تعجّب). وعلامةُ الاستفهام تُبطل الحكم كلَّه: «ما أكبرَ
# الحيوانات؟» سؤال.

_WONDER_FORM = re.compile("^ا[^اوي].{2,3}$")

#: أفعالُ المتكلم على وزن «أفعل» نفسه: «ما اعرف الجواب» و«ما احب الموز» نفيٌ لا تعجّب — كانت تُبتلَع تعجّباً فلا
#: يُقرأ فيها نفيٌ ولا سؤال (2026-09-23). قائمةٌ مغلقة: الوزنُ واحد والمعنى لا يُفرَّق إلا بالمعجم.
_SPEAKER_FORMS: frozenset[str] = frozenset({
    "اعرف", "احب", "افهم", "اشوف", "اقدر", "اريد", "اكل", "اشرب", "انام", "اروح", "اعمل", "احكي", "اسمع",
    "اكتب", "اقرا", "ابغي", "احس", "اصدق", "انسي", "اتذكر", "اشتغل", "العب", "ادرس", "افتح", "اسكر",
})


def is_wonder(tokens: Sequence[str], raw: str = "") -> bool:
    """أتعجّبٌ هي بـ«ما»؟ — فلا هي سؤالٌ ولا نفيٌ ولا درس."""
    if len(tokens) != 3 or tokens[0] != "ما" or "؟" in raw or "?" in raw:
        return False
    form, target = tokens[1], tokens[2]
    return (
        _WONDER_FORM.match(form) is not None
        and not form.startswith("اسم")
        and not form.endswith("ت")
        and form not in _SPEAKER_FORMS
        and target.startswith("ال")
    )


# ————— أداةُ استفهامٍ لصقت بضمير —————
#
# الأب يكتب على جوال: «ماهو الوقت»، «شوهي القطة». وهما كلمتان في العربية، ولصقُهما
# لا يُغيّر ذلك. وقد قِيس أثرُ تركهما ملتصقتين على جملة واحدة من كلام الأب فعلاً:
# «ماهو الوقت» لم تُقرأ سؤالاً أصلاً — إذ ليست «ماهو» أداةً في أي قائمة — فقُرئت
# **جملةً اسمية تعليمية**، فحفظ «ماهو ← وقت» وقال «أخذتها». سؤالٌ صار درساً
# مختلَقاً، وحقيقةٌ في رأسه لا معنى لها.
#
# والضمائرُ وحدها تُقصّ، والأدواتُ التي لا تلتبس وحدها تُقبَل رأساً: «من» ليست
# منها لأن «منهم» كلمةٌ عربية قائمة («خرج منهم») — وقصُّها يُفسد أكثر ممّا يُصلح.

#: ضمائرُ الغائب التي تلصق بأداة الاستفهام. وهي بعدها **ضميرُ فصل** لا ضميرَ
#: عائد: «ما هو الوقت» لا يعود «هو» فيها على شيء سبق. ولذلك تُقرأ في `brain.py`
#: كذلك — قائمةٌ واحدة لموضعين، فلا تفترقان.
#:
#: و«ذلك»/«تلك» منها لنفس العلّة: «ما ذلك؟» سؤالُ تعريفٍ لا إرجاعٌ لموضوعٍ
#: سابق، تماماً كـ«ما هو؟» — وقد قِيس هذا العطب بعينه لـ«هو»/«هي» فعلاً (انظر
#: `_separator_pronoun` في `brain.py`)، فلا يُترك بابه مفتوحاً لضميرٍ شقيقٍ لهما.
SEPARATOR_PRONOUNS: tuple[str, ...] = ("هو", "هي", "هما", "هم", "هن", "ذلك", "تلك")

#: و«ما» تُزاد على الأدوات القاطعة: «ماهو» و«ماهي» لا تلتبسان بكلمةٍ عربية،
#: بخلاف «منهم» و«كمهم». والقائمةُ تُبنى من `QUESTION_TOOLS_STRONG` فلا تُكتب
#: أداةٌ مرّتين — وهي مُعرَّفةٌ بعد هذا الموضع، فتُقرأ عند النداء لا عند التحميل.
_MERGED_HEADS: tuple[str, ...] = ("ما",)


def _split_merged(token: str) -> list[str]:
    """يفصل أداة الاستفهام عن ضميرٍ لصق بها: «ماهو» ← [«ما»، «هو»]."""
    for tail in SEPARATOR_PRONOUNS:
        if not token.endswith(tail) or len(token) <= len(tail):
            continue
        head = token[: -len(tail)]
        if head in QUESTION_TOOLS_STRONG or head in _MERGED_HEADS:
            return [head, tail]
    return [token]


def tokenize_surface(text: str) -> list[str]:
    """الكلمات كما كتبها الأب بلا تطبيع.

    التطبيع ضرورة للمقارنة («القطة» و«القطه» كلمة واحدة عنده)، لكنه ليس صورة
    الكلمة الصحيحة: لو تكلّم زبير بالمطبَّع لقال «فاكهه» و«مدينه»، فيبدو ابناً لا
    يعرف الإملاء وأبوه هو من كتبها صحيحة. فنحفظ الصورتين: المطبَّعة للفهم،
    والأصلية للكلام.
    """
    if not isinstance(text, str) or not text:
        return []
    out: list[str] = []
    for token in WORD_RUN.findall(text):
        out.extend(_split_surface(token))
    return out


def _split_surface(token: str) -> list[str]:
    """يفصل الصورةَ الأصلية كما يُفصَل المطبَّع، فيبقى العددان متساويين.

    ولولا هذا لانقطع قرنُ الصورة بمفتاحها في كل جملةٍ فيها «ماهي»: العددان
    يختلفان فيُترك القرن كلُّه (انظر `_remember_surfaces`)، فيتكلّم زبير
    بالمطبَّع — «الزرافه» — وأبوه كتبها «الزرافة». وقد رُئي على الشاشة.

    ولا يُقصّ إلا ما لا يُغيّر التطبيعُ طولَه: بحركةٍ أو تطويلٍ في اللفظ تنزاح
    المواضع، فيُترك على حاله ويعود الأمرُ إلى ما كان — قرنٌ يُترك، لا صورةٌ
    تُنسب لغير كلمتها.
    """
    normalized = normalize_arabic(token)
    if len(normalized) != len(token):
        return [token]
    parts = _split_merged(normalized)
    if len(parts) != 2:
        return [token]
    tail = len(parts[1])
    return [token[:-tail], token[-tail:]]


# ————— ملامح الحروف —————

_FNV_OFFSET = 0x811C9DC5
_FNV_PRIME = 0x01000193
_U32 = 0xFFFFFFFF


def _utf16_units(text: str):
    """وحدات UTF-16 كما يقرؤها المحرّك الأصلي — فيبقى الهاش هو الهاش."""
    for ch in text:
        cp = ord(ch)
        if cp > 0xFFFF:
            cp -= 0x10000
            yield 0xD800 + (cp >> 10)
            yield 0xDC00 + (cp & 0x3FF)
        else:
            yield cp


def fnv1a(text: str, salt: int) -> int:
    """FNV-1a بمِلح، مكتوبة بيدنا (لا مكتبة)، بخطوة خلط أخيرة.

    الخلط ضروري: البتات الدنيا في FNV الخام مرتبطة بآخر محرف ارتباطاً قوياً،
    ونحن نأخذ رقم البُعد من البتات الدنيا والإشارة من البتّ الأعلى. بلا خلط
    تجتمع كل الثلاثيات المنتهية بالحرف نفسه في بُعد واحد.
    """
    h = (_FNV_OFFSET ^ salt) & _U32
    for unit in _utf16_units(text):
        h = (h ^ unit) & _U32
        h = (h * _FNV_PRIME) & _U32
    h = (h ^ (h >> 15)) & _U32
    h = (h * 0x2545F491) & _U32
    return (h ^ (h >> 13)) & _U32


#: حروف العلّة والمدّ التي يحشرها الصرف العربي بين حروف الجذر. حذفها يُخرج
#: «هيكل» الكلمة: «كاتب» ← «كتب» و«يكتب» ← «كتب». هذه القناة الثانية هي ما يجعل
#: صورتي الجذر الواحد متقاربتين قبل أن يتعلّم زبير أيّاً منهما.
WEAK_LETTERS = re.compile("[اوي]")

#: وزن قناة الهيكل أقلّ من قناة الحروف الكاملة: الهيكل تخمين صرفي قد يخطئ،
#: فـ«يمين» هيكلها «من» وهي ليست من جذرها. رفع الوزن إلى ٠٫٩ يزيد شبه الجذر
#: الواحد قليلاً لكنه يرفع شبه «من»/«يمين» من صفر إلى ٠٫١٣ في القياس — والثمن
#: أغلى من الربح: تعميم على شبه زائف يصير تخريفاً حين يجيب زبير منه.
SKELETON_WEIGHT = 0.6

#: مِلح مختلف لكل قناة: القناتان فضاءان منفصلان في الجدول نفسه، وإلا زاحمت
#: ثلاثيات الهيكل ثلاثيات الحروف في البُعد ذاته بالمصادفة.
SALT_FULL = 0x0000
SALT_SKELETON = 0x9E37

#: كل ثلاثية توزَّع على أربعة أبعاد بأربعة هاشات مستقلّة، ووزن كل بصمة ‎1/√4‎ كي
#: يبقى طول المتجه كما هو.
#:
#: العدد مقيس لا مُختار: على خمسين كلمة عربية (منها خمسة عشر زوجاً من جذر واحد)
#: في ٤٨ بُعداً، بقي ضجيج الاصطدام كما هو تقريباً (rms ≈ ٠٫١٥) لكن أضعف زوج صرفي
#: ارتفع من ‎-0.24‎ ببصمة واحدة إلى ‎-0.08‎ بأربع. السبب أن البصمة الواحدة تجعل
#: اصطداماً واحداً كافياً لمحو ثلاثية مشتركة كاملة، وأربع بصمات توزّع الخطر فلا
#: يُفقد الشبه بمصادفة واحدة.
PROBES = 4
PROBE_SCALE = 1 / math.sqrt(PROBES)
#: فرق المِلح بين بصمة وأخرى: عدد أوّليّ كبير كي لا تتقارب حالات البدء فتتشابه
#: البصمات الأربع على السلاسل القصيرة.
PROBE_SALT_STEP = 0x1000193


def _scatter(out: Vec, gram: str, weight: float, salt: int) -> None:
    for p in range(PROBES):
        h = fnv1a(gram, (salt + p * PROBE_SALT_STEP) & _U32)
        index = h % out.size
        # الإشارة من البتّ الأعلى: نصف الملامح سالب، فتُلغي الاصطدامات بعضها في
        # المتوسط بدل أن تتراكم شبهاً زائفاً — هذه فائدة «الإشارة الموزّعة»
        sign = -1 if (h >> 31) & 1 else 1
        out[index] += sign * weight * PROBE_SCALE


def _scatter_trigrams(out: Vec, word: str, weight: float, salt: int) -> None:
    """يوزّع ثلاثيات «^كلمة$» على الأبعاد. الحدّان يميّزان البادئة واللاحقة عن الوسط."""
    chars = f"^{word}$"
    for i in range(len(chars) - 2):
        _scatter(out, chars[i : i + 3], weight, salt)


def hash_char_features(word: str, out: Vec) -> Vec:
    """شكل الكلمة كمتجه بطول `out.size`: ثلاثيات حروفها وثلاثيات هيكلها، موزّعة
    بهاش ثابت بإشارة، ثم مسوّاة الطول إلى واحد.

    التسوية لازمة لأن الكلمة الطويلة تُنتج ثلاثيات أكثر، فبلا تسوية يصير التشابه
    الجيبي بين كلمتين دالّة على طولهما لا على شبههما.
    """
    out.fill(0)
    if out.size == 0:
        return out
    normalized = normalize_arabic(word)
    if not normalized:
        return out

    _scatter_trigrams(out, normalized, 1, SALT_FULL)
    # الهيكل يُضاف حتى لو ساوى الكلمة (جذر مجرّد كـ«كتب») كي تبقى القناة الثانية
    # مأهولة في الطرفين، فيلتقي المجرّد بالمشتقّ في البُعد نفسه
    skeleton = WEAK_LETTERS.sub("", normalized)
    if skeleton:
        _scatter_trigrams(out, skeleton, SKELETON_WEIGHT, SALT_SKELETON)

    length = norm(out)
    if length > 0:
        scale_into(out, 1 / length)
    return out


# ————— الإدراك —————


@dataclass(slots=True)
class Percept:
    #: نصّك كما كتبته
    raw: str
    #: بعد التطبيع
    tokens: list[str]
    #: ‎-1 لكل كلمة لم يعرفها بعد
    ids: list[int]
    unknown: list[str]
    #: بُعد DIMS.word لكل كلمة (للمجهول: ملامح حروفه)
    token_vecs: list[Vec] = field(default_factory=list)
    #: بُعد DIMS.word — متوسط ملامح حروف المجهول
    char_bag: Vec = field(default_factory=lambda: vec(DIMS.word))
    #: من علامة الاستفهام أو أدواتها
    is_question: bool = False


class LexiconState(TypedDict):
    dim: int
    words: list[str]
    counts: list[int]
    embedding: EmbeddingState
    #: صور الكلمات كما كتبها الأب: [المطبَّع، [[الصورة، العدد]]].
    #: اختياري كي تبقى الأدمغة المحفوظة قبل هذه الإضافة صالحة للاستعادة.
    surfaces: NotRequired[list[tuple[str, list[tuple[str, int]]]]]
    #: كم مرّةً مرّت كلُّ كلمةٍ في جمل الميراث — منفصلاً عن `counts` (ما سُمع من الأب). اختياري: دماغٌ محفوظٌ قبله
    #: يُقرأ بأصفار، و`counts` فيه كما حُفظت لا يُنقَص منها شيء (انظر `Lexicon.perceive`)
    inherited: NotRequired[list[int]]


#: أدوات لا تكون إلا استفهاماً، فحضورها في أي موضع من الجملة سؤال.
QUESTION_TOOLS_STRONG: tuple[str, ...] = (
    "ماذا",
    "شو",
    "مين",
    "كيف",
    "ليش",
    "لماذا",
    "هل",
    "اين",
    "وين",
    "متي",
    "كام",
    "قديش",
)

#: أدوات مشتركة: «من» جرٌّ أيضاً («خرجت من البيت»)، و«ما» نفيٌ في الشامية
#: («ما بعرف»)، و«كم» خبريّة («أعطيتك كم قلم»). الاستفهام بها يتصدّر الجملة في
#: العربية، فلا تُقبل إلا رمزاً أوّل. جرّبنا رمزين فصار «خرجت من البيت» سؤالاً،
#: وهذا أسوأ خطأ ممكن هنا: يجيب زبير حيث كان يجب أن يتعلّم.
#:
#: ملاحظة: «أين» و«متى» مكتوبتان بعد التطبيع («اين» و«متي») لأن المقارنة تجري
#: على الرموز المطبّعة لا على ما كتبه الأب.
QUESTION_TOOLS_AMBIGUOUS: tuple[str, ...] = ("ما", "من", "كم")
AMBIGUOUS_WINDOW = 1

#: الأدوات كلها — يفيد منها جذع الدماغ وبروكا فلا تُكتب القائمة مرّتين.
QUESTION_WORDS: tuple[str, ...] = QUESTION_TOOLS_STRONG + QUESTION_TOOLS_AMBIGUOUS

#: وزن ملامح الحروف في التمثيل الابتدائي لكلمة جديدة. الباقي من التهيئة
#: العشوائية: صفر عشوائية يعني أن كلمتين اصطدمت ملامحهما تصيران كلمة واحدة لا
#: يفرّقها الدماغ أبداً، وكلّ عشوائية يعني بداية بلا أي تخمين صرفي.
MORPHOLOGY_PRIOR = 0.8


def _word_key(word: str) -> str:
    """مفتاح الكلمة في خريطة المعجم: أوّل رمز يُخرجه المجزِّئ.

    ليس التطبيع وحده: الفصوص الأخرى تنادي المعجم بكلمة قد تكون ملتصقة بترقيم
    («قطة!») أو محفوفة بمسافة، ومفاتيح الخريطة تأتي كلها من `tokenize`. لو اختلف
    طريق المفتاح عن طريق التخزين صارت كلمة يعرفها زبير لا يجدها.
    """
    tokens = tokenize(word)
    return tokens[0] if tokens else ""


def _detect_question(normalized: str, tokens: Sequence[str]) -> bool:
    """علامة الاستفهام أوّلاً، ثم الأدوات: العلامة قاطعة والأدوات مرجّحة."""
    if "؟" in normalized or "?" in normalized:
        return True
    if is_wonder(tokens, normalized):
        return False  # «ما أجملَ القمر» تعجّبٌ لا سؤال — انظر `is_wonder`
    for i, token in enumerate(tokens):
        if token in QUESTION_TOOLS_STRONG:
            return True
        if i < AMBIGUOUS_WINDOW and token in QUESTION_TOOLS_AMBIGUOUS:
            return True
    return False


class Lexicon:
    """المعجم: ما يعرفه زبير من كلمات، وتمثيل كل كلمة، وكم مرّة سمعها منك.

    ينمو بكلامك ولا يُبنى سلفاً: هذا الفص لا يملك قائمة مفردات عربية جاهزة، وكل
    كلمة فيه دخلت من فمك.
    """

    name = "lexicon"
    ar = "منطقة شكل الكلمة"
    role = "يطبّع كلامك ويجزّئه كلمات ويمنح كلاً منها تمثيلاً، ويخمّن الغريبة من شكل حروفها"

    __slots__ = ("_counts", "_index", "_inherited", "_surfaces", "_word_list", "embedding")

    def __init__(self, rng: Rng | None = None) -> None:
        # بذرة ثابتة لا عشوائية النظام: دماغ يبدأ من البذرة نفسها يمكن إثبات تعلّمه
        self.embedding = Embedding(DIMS.word, rng if rng is not None else Rng(0x2EC17))
        #: لكل كلمة مطبَّعة: صورها الأصلية كما كتبها الأب وعدد مرات كلٍّ منها
        self._surfaces: dict[str, dict[str, int]] = {}
        self._index: dict[str, int] = {}
        self._word_list: list[str] = []
        #: كم مرّةً سمعها من الأب — وعليه يُبنى «ما تكرّر على لسانك» (`hunger`) و«أكثرُ ما يقوله» (`top_words`)
        self._counts: list[int] = []
        #: وكم مرّةً مرّت في جمل الميراث — عدّادٌ منفصل كي لا يُحسَب الميراثُ كلاماً سمعه من أبيه
        self._inherited: list[int] = []

    @property
    def size(self) -> int:
        return len(self._word_list)

    def id_of(self, word: str) -> int:
        key = _word_key(word)
        if not key:
            return -1
        return self._index.get(key, -1)

    def learn(self, word: str) -> int:
        """يُنشئ تمثيلاً لكلمة جديدة ويعيد رقمها (أو رقمها القديم إن كان يعرفها).

        التمثيل الابتدائي ليس عشوائياً محضاً بل مزيج من ملامح حروف الكلمة: كلمة
        تُسمع أول مرة تبدأ قريبة ممّا يشبهها صرفياً، فيصير التعميم ممكناً من
        اللحظة الأولى بدل أن ينتظر دروساً تُقرّبها.
        """
        key = _word_key(word)
        # مدخل بلا حرف ولا رقم («؟» أو مسافة) ليس كلمة، ولا يجوز أن يشغل صفّاً
        if not key:
            return -1
        known = self._index.get(key)
        if known is not None:
            return known

        id_ = self.embedding.grow()
        # احتراس من حالة محفوظة عطبة تركت الجدولين غير متساويين: نردم الفرق بلا
        # استثناء، فرمي استثناء هنا يعني فقدان الدماغ كله
        while len(self._word_list) < id_:
            self._word_list.append("")
            self._counts.append(0)
        features = hash_char_features(key, vec(DIMS.word))
        row = self.embedding.get(id_)
        row[:] = MORPHOLOGY_PRIOR * features + (1 - MORPHOLOGY_PRIOR) * row
        self._word_list.append(key)
        self._counts.append(0)
        self._index[key] = id_
        return id_

    def _note_inherited(self, id_: int) -> None:
        """عدّادُ الميراث يُمدّ إلى طول المعجم عند الحاجة: دماغٌ محفوظٌ قبله يُقرأ بلا عدّادٍ له."""
        while len(self._inherited) <= id_:
            self._inherited.append(0)
        self._inherited[id_] += 1

    def inherited_count_of(self, word: str) -> int:
        """كم مرّةً مرّت الكلمةُ في جمل الميراث — لا يُحسَب منها شيءٌ في `count_of`."""
        id_ = self.id_of(word)
        return self._inherited[id_] if 0 <= id_ < len(self._inherited) else 0

    def word_of(self, id_: int) -> str | None:
        if 0 <= id_ < len(self._word_list):
            return self._word_list[id_]
        return None

    def words(self) -> Sequence[str]:
        """بلا نسخة: الجُداري يمرّ على كل الكلمات في كل تعميم، ونسخ مئات الكلمات
        في كل نبضة كلفة بلا مقابل.
        """
        return self._word_list

    def pretty(self, word: str) -> str:
        """صورة الكلمة كما يكتبها الأب — بها يتكلّم زبير فلا يبدو جاهلاً بالإملاء.

        تُجرَّب ثلاث محاولات بالترتيب: الكلمة نفسها، ثم معرَّفةً بـ«ال» (لأن الفص
        الجُداري يُسقط التعريف من مفاتيح الحقائق فيصير المفتاح «قطه» والأب كتب
        «القطة»)، ثم الكلمة كما هي إن لم يُسمع لها صورة قط.
        """
        if not isinstance(word, str) or not word:
            return ""
        if COMPOUND_JOINER in word:
            return " ".join(self.pretty(part) for part in word.split(COMPOUND_JOINER) if part)
        direct = self._best_surface(word)
        if direct:
            return direct
        definite = self._best_surface(f"ال{word}")
        # نُسقط «ال» من الصورة المسموعة كي يبقى ما يعيده الجُداري مطابقاً لما طلبه
        if definite and len(definite) > 2:
            return DEFINITE_PREFIX.sub("", definite)
        return word

    def as_said(self, word: str) -> str:
        """الصورة كما قيلت كاملةً، بأداة تعريفها إن سُمعت بها.

        و`pretty` تُسقط الأداة عمداً كي يبقى ما يعيده الجُداري مطابقاً لما طلبه،
        وهذا صواب في المطابقة وخطأ في الكلام: «بحر أزرق» كلامُ طفل، و«البحر أزرق»
        كلام شاب. فيُفصَل الاستعمالان.
        """
        if not isinstance(word, str) or not word:
            return ""
        if COMPOUND_JOINER in word:
            head, *rest = [part for part in word.split(COMPOUND_JOINER) if part]
            return " ".join([self.pretty(head), *(self.as_said(part) for part in rest)])
        definite = self._best_surface(f"ال{word}")
        if definite:
            return definite
        # والصور المطابقة لتطبيعها لا تُحفَظ (لا فائدة في حفظها)، فتُبنى بناءً:
        # إن كان يعرف «البحر» رمزاً فقد سمعها معرَّفة، فيقولها كما سمعها.
        if self.id_of(f"ال{word}") >= 0:
            return f"ال{word}"
        return self.pretty(word)

    def _best_surface(self, normalized: str) -> str | None:
        seen = self._surfaces.get(normalized)
        if not seen:
            return None
        best: str | None = None
        most = 0
        for surface, count in seen.items():
            if count > most:
                most = count
                best = surface
        return best

    def _remember_surfaces(self, raw: str, tokens: Sequence[str]) -> None:
        """يقرن كل رمز مطبَّع بصورته الأصلية.

        لا يُقرن إلا إن تطابق العددان: تفاوتهما يعني أن التطبيع دمج رمزين أو
        فصلهما، والقرن حينها يُنسب صورة لكلمة أخرى.
        """
        surface_tokens = tokenize_surface(raw)
        if len(surface_tokens) != len(tokens):
            return
        for key, surface in zip(tokens, surface_tokens, strict=True):
            # التطويلُ زخرفٌ لا إملاء: «الـــحـــصان» صورةُ الأب عن «الحصان»، ولو حُفظت كما كُتبت
            # لتكلّم بها زبير — وقِيس ذلك على مسار الجوال.
            surface = TATWEEL.sub("", surface)
            if surface == key:
                continue  # لا شيء يُحفظ: الصورة هي المطبَّع نفسه
            # وصورةٌ لا تُطبَّع إلى مفتاحها ليست صورته: تساوي العددين لا يكفي.
            # فحرفُ حركةٍ في «ماهُو» يقصّه المجزِّئ حيث لا يقصّه التطبيع، فتُقرَن
            # «ماه» بـ«ما» و«و» بـ«هو» — ثم يتكلّم بها.
            if normalize_arabic(surface) != key:
                continue
            seen = self._surfaces.setdefault(key, {})
            seen[surface] = seen.get(surface, 0) + 1
            # صورتان أو ثلاث تكفيان: الأب لا يكتب الكلمة بعشر صور، والحدّ يمنع
            # نمو ملف الدماغ بأخطاء مطبعية عابرة
            if len(seen) > 4:
                kept = sorted(seen.items(), key=lambda pair: pair[1], reverse=True)[:3]
                self._surfaces[key] = dict(kept)

    def count_of(self, word: str) -> int:
        id_ = self.id_of(word)
        if id_ < 0:
            return 0
        return self._counts[id_] if id_ < len(self._counts) else 0

    def top_words(self, n: int) -> list[tuple[str, int]]:
        """أكثر ما يقوله الأب.

        منه تتعلّم بروكا أسلوبه لاحقاً: بادئاته المتكرّرة وكلماته المحبوبة.
        الكلمات التي لم تُسمع في جملة (عدّادها صفر) تُستثنى لأنها ليست من كلامه
        بل من تعليم مباشر أو من استعادة معجم.
        """
        limit = max(0, int(n))
        if limit == 0:
            return []
        heard = [
            (self._word_list[i], self._counts[i])
            for i in range(len(self._word_list))
            if i < len(self._counts) and self._counts[i] > 0
        ]
        # ترتيب بايثون مستقرّ، فتساوي العدّادين يُفكّ بالأقدم تعلّماً — ترتيب
        # ثابت بلا عشوائية كي يكون الخرج قابلاً للاختبار
        heard.sort(key=lambda pair: pair[1], reverse=True)
        return heard[:limit]

    def perceive(self, text: str, learn_new: bool, *, inherited: bool = False) -> Percept:
        """الإدراك الكامل لجملة واحدة.

        `learn_new=False` لا يغيّر شيئاً في المعجم: لا كلمة تُنشأ ولا عدّاد
        يرتفع. هذا شرط قياس التعميم بلا تسريب — لو نما المعجم أثناء التقييم صار
        الاختبار يقيس الحفظ لا التعميم.

        و`inherited=True` لجمل الميراث (`Zubair.inherit`/`inherit_supplement`): تُنشأ كلماتُها وتُحفَظ صورُها كما
        تُكتب، لكنّ العدَّ يقع في عدّاد الميراث لا في «ما سمعه من الأب». كانت تمرّ هنا كما يمرّ كلامُه، فقِيس على وليدٍ لم
        يسمع من أبيه حرفاً: ٧٨٦ كلمةً كلُّها «سمعها من أبيه» (`مدينه` ٢٩ مرّة)، و`top_words` («أكثرُ ما يقوله الأب») ألفاظُ
        الميراث، و١٧ فجوةً من ٧٧ وُسمت «ما تكرّر على لسانك» وهو لم يقل شيئاً.
        """
        raw = text if isinstance(text, str) else ""
        tokens = tokenize(raw)
        if learn_new:
            self._remember_surfaces(raw, tokens)
        ids: list[int] = []
        unknown: list[str] = []
        token_vecs: list[Vec] = []
        char_bag = vec(DIMS.word)
        features = vec(DIMS.word)

        for token in tokens:
            # الرموز خارجة من tokenize مطبّعة أصلاً، فلا نطبّع مرّتين في كل نبضة
            id_ = self._index.get(token, -1)
            if id_ < 0:
                # «مجهول» يعني: لم يكن في معجمه قبل هذه الجملة. حتى لو أنشأناه
                # الآن فهو كلمة بلا معنى بعد، ومنه يرتفع فضوله ومنه يسأل
                unknown.append(token)
                hash_char_features(token, features)
                char_bag += features
                if learn_new:
                    id_ = self.learn(token)
            if learn_new and id_ >= 0:
                if inherited:
                    self._note_inherited(id_)
                else:
                    self._counts[id_] = self._counts[id_] + 1
            ids.append(id_)
            # نسخة لا الصفّ نفسه: فصٌّ يكتب في المتجه الذي استلمه لا يجوز أن
            # يُتلف ذاكرة كلمة في المعجم
            token_vecs.append(self.embedding.get(id_).copy() if id_ >= 0 else features.copy())

        # متوسط لا مجموع: مقدار الحصيلة يجب ألّا يكبر بعدد المجهولات، فالعدد
        # نفسه يسافر مستقلاً إلى الوطاء. القسمة على واحد لا تفعل شيئاً.
        if len(unknown) > 1:
            scale_into(char_bag, 1 / len(unknown))

        return Percept(
            raw=raw,
            tokens=tokens,
            ids=ids,
            unknown=unknown,
            token_vecs=token_vecs,
            char_bag=char_bag,
            is_question=_detect_question(normalize_arabic(raw), tokens),
        )

    def save(self) -> LexiconState:
        size = len(self._word_list)
        return {
            "dim": DIMS.word,
            "words": list(self._word_list),
            "counts": list(self._counts),
            "embedding": self.embedding.save(),
            "surfaces": [(key, list(seen.items())) for key, seen in self._surfaces.items()],
            "inherited": (self._inherited + [0] * size)[:size],
        }

    def load(self, state: LexiconState | Any) -> None:
        """استعادة المعجم.

        كل شيء هنا مبنيّ على ألّا يُرمى استثناء ولا تُقبل حالة نصف صحيحة: الحالة
        المطابقة تُحمَّل كاملة، وأي شكّ يُترك المعجم كما هُيّئ. معجم نصف محمَّل
        (كلمات بلا تمثيلات) أسوأ من معجم فارغ.
        """
        try:
            if not isinstance(state, dict):
                return
            if state.get("dim") != DIMS.word:
                return

            words = state.get("words")
            counts = state.get("counts")
            embedding = state.get("embedding")
            if not isinstance(words, list) or not isinstance(counts, list):
                return
            if not isinstance(embedding, dict) or embedding.get("dim") != DIMS.word:
                return
            if not all(isinstance(word, str) for word in words):
                return

            # التمثيلات: مضغوطةً كتلةً واحدة، أو صفوفاً في الأدمغة المحفوظة قبل
            # الضغط. والفحص **بعد** الفكّ لا قبله — وNaN واحد في تمثيل كلمة
            # يُفسد كل حساب يمرّ عليه بلا أثر ظاهر.
            vectors: Vec | None = None
            packed = embedding.get("packed")
            rows_saved = embedding.get("rows")
            if isinstance(packed, str):
                # وعددُ الصفوف يُفحَص صراحةً: الفكُّ يقتطع ما زاد بلا شكوى، فبلا
                # هذا الفحص يُقرأ معجمُ ثلاث كلماتٍ على أنه معجمُ كلمتين —
                # وتُنسَب تمثيلاتٌ إلى كلماتٍ ليست لها.
                if embedding.get("count") != len(words):
                    return
                vectors = checked_vec(packed, len(words) * DIMS.word)
            elif isinstance(rows_saved, list):
                # مفردات وتمثيلات غير متساوية: لا نعرف أي كلمة لأي صفّ، فالتجاهل أسلم
                if len(rows_saved) != len(words):
                    return
                flat = vec(len(words) * DIMS.word)
                for i, row in enumerate(rows_saved):
                    if not isinstance(row, list) or len(row) != DIMS.word:
                        return
                    # والصفُّ القديم يُنظَّف ولا يُردّ: عددٌ واحد NaN في ملفٍّ
                    # قديم لا يجوز أن يُفقد المعجم كلَّه، وتصفيرُ خانةٍ أهون من
                    # فقدان الكلمات. أما الكتلة المضغوطة فتُردّ كلُّها — لأن
                    # عطبها عطبُ ترميزٍ لا عطبُ قيمة، ولا يُوثَق بجزءٍ منها.
                    for j, v in enumerate(row):
                        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
                        flat[i * DIMS.word + j] = v if ok and math.isfinite(v) else 0
                vectors = flat
            if vectors is None:
                return

            rows = [
                [float(x) for x in vectors[i * DIMS.word : (i + 1) * DIMS.word]]
                for i in range(len(words))
            ]

            def safe(values: Any) -> list[int]:
                values = values if isinstance(values, list) else []
                out = []
                for i in range(len(rows)):
                    c = values[i] if i < len(values) else 0
                    ok = isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c)
                    out.append(int(c) if ok and c > 0 else 0)
                return out

            safe_counts = safe(counts)
            # وعدّادُ الميراث اختياري: دماغٌ محفوظٌ قبله يُقرأ بأصفار، و`counts` فيه تبقى كما حُفظت — لا يُطرَح منها ما
            # يُظنّ أنه ميراث: لا يُعرَف كم مرّةً ورث، ولا بأيّ نسخة، فالطرحُ تخمينٌ قد يمحو ما سمعه من أبيه فعلاً
            safe_inherited = safe(state.get("inherited"))

            # لا تبديل قبل أن يجتاز كل شيء الفحص: هنا فقط تُمسّ الحالة
            self.embedding.load({"dim": DIMS.word, "rows": rows})
            self._word_list = list(words)
            self._counts = safe_counts
            self._inherited = safe_inherited
            self._index = {word: id_ for id_, word in enumerate(self._word_list) if word}

            # الصور اختيارية: دماغ محفوظ قبل هذه الإضافة يبقى صالحاً، وأسوأ ما
            # يحدث أن يتكلّم بالصورة المطبَّعة حتى يسمع الكلمة من أبيه مرة أخرى
            self._surfaces = {}
            surfaces = state.get("surfaces")
            if isinstance(surfaces, list):
                for entry in surfaces:
                    if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                        continue
                    key, pairs = entry
                    if not isinstance(key, str) or not isinstance(pairs, list):
                        continue
                    seen: dict[str, int] = {}
                    for pair in pairs:
                        if not isinstance(pair, (list, tuple)) or not pair:
                            continue
                        surface = pair[0]
                        if not isinstance(surface, str):
                            continue
                        # ————— وحارسا الكتابة يحرسان القراءة —————
                        #
                        # كان الحفظ يشترط أن تُطبَّع الصورةُ إلى مفتاحها
                        # (`_remember_surfaces`)، والاستعادةُ لا تشترط شيئاً.
                        # فحالةٌ معطوبة أو محرَّرةٌ بيد تُقرن أيَّ صورةٍ بأيّ
                        # مفتاح — قِيس: بعد استعادةٍ مصنوعة صار `pretty("قطه")`
                        # يعيد **«زرافة»**، أي أن زبير ينطق كلمةً غير كلمته.
                        # وهو بعينه ما كُتب حارسُ الكتابة لمنعه.
                        if normalize_arabic(surface) != key:
                            continue
                        raw_count = pair[1] if len(pair) > 1 else 1
                        ok = isinstance(raw_count, (int, float)) and not isinstance(raw_count, bool)
                        seen[surface] = max(1, int(raw_count)) if ok and math.isfinite(raw_count) else 1
                    if seen:
                        # والحدُّ كذلك: الكتابة تقصّ إلى ثلاثٍ عند تجاوز الأربع،
                        # فلا تدخل الاستعادةُ إحدى وستّين صورةً لمفتاحٍ واحد.
                        if len(seen) > 4:
                            top = sorted(seen.items(), key=lambda pair: pair[1], reverse=True)[:3]
                            seen = dict(top)
                        self._surfaces[key] = seen
        except Exception:
            # حارس أخير: المدخل ملفٌّ على جهاز الأب وقد يكون أي شيء. فقدان درس
            # أهون من فقدان دماغ.
            return


__all__ = [
    "QUESTION_WORDS",
    "Lexicon",
    "LexiconState",
    "Percept",
    "hash_char_features",
    "normalize_arabic",
    "tokenize",
    "tokenize_surface",
]
