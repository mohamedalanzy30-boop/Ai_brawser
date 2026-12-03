"""————— حكمُك من كلامك التالي: بلا زرّ —————

كان الحكم على جوابه زرّين تحته («أحسنت» و«خطأ») وحقلاً لكتابة الصواب. وهذا
يطلب من الأب شيئين لا يفعلهما أبٌ مع طفله: أن يمدّ يده إلى الشاشة، وأن يقول
الشيء نفسه مرّتين. الأبُ يقول «لا، القطة حيوان» فيفهم الطفل أنه أخطأ **وأن
الصواب كذا** من جملةٍ واحدة.

وهذه الدالّة تقرأ الجملة التالية وتقول: هل هي حكمٌ على الجواب السابق؟ ومنه
أيّ حكم؟ وما الصواب إن ذُكر؟ — **وتسكت إن لم تكن واثقة**. وهذا هو الشرط كلُّه:

  • حكمٌ خاطئ يُدفَع به ‎±١٫٠ في اللوزة والعقد القاعدية والذاكرة — أقوى إشارةٍ
    في دماغه — فخطأُ القراءة هنا أغلى من تفويتها. تفويتُها يعني أن الجملة تمرّ
    درساً عادياً كما كانت تمرّ قبل هذا الملف.
  • «الحوت ليس سمكة» **تعليمٌ** لا حكم: فيها «ليس» ولا تبدأ بها. لذلك لا يُقرأ
    نفيٌ إلا في **أوّل** الجملة.
  • «لا» وحدها لا تكفي: «لا تقل هيك» أمر، و«لا أعرف» جهل. تُقبَل «لا» حين تقف
    وحدها بفاصلة («لا، القطة حيوان») أو تُنادي («لا يا زبير») أو يتلوها إعلانُ
    الصواب («لا الصحيح كذا»).
  • وأيُّ علامة استفهام تُسقط الحكم: «صح؟» و«لا؟» سؤالان.

ولا تعرف هذه الدالّة شيئاً عن الدماغ: نصٌّ يدخل وقراءةٌ تخرج. وما يفعله الدماغ
بها في `Zubair.judge_from_reply`.

————— والشكرُ صنفٌ ثالث لا مدح (2026-10-16، المرحلة ١، بقرار الأب) —————

كانت «شكرا» و«يسلمو» من ألفاظ المدح: بعد أيّ ردٍّ — حتى تحيّة الافتتاح — تصير حكماً ‎+١ يدرّب العقدَ والحزامَ والمتكأ
على **جودة الجواب**، ولا يُردّ عليها «العفو» (قِيس على مسار الجوال). والشكرُ لطفٌ لا تقييم: يُقرأ هنا شكراً (`thanks`)،
ولا يمرّ بالحكم، والجوابُ المعلَّق يبقى (`Zubair.thanked`). ومع لفظ مدحٍ في الجملة نفسها («شكرا أحسنت») فهي مدح.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from .text import DIACRITICS, TATWEEL, normalize_arabic, tokenize_surface

#: أطول رسالةٍ تُقرأ حكماً. ما فوقها كلامٌ فيه شيءٌ آخر مهما بدأ بـ«لا».
MAX_TOKENS = 10

#: وأطول تصحيحٍ يُؤخذ صواباً. ما فوقه يبقى حكماً بلا درس: لا نحفظ فقرةً كاملةً
#: حقيقةً واحدة.
MAX_CORRECTION_TOKENS = 8

#: ألفاظ المدح (مطبَّعة). «صح» منها لأن الأب يقولها مدحاً — و«صح؟» سؤالٌ فيسقط
#: بعلامته لا بلفظه.
PRAISE_WORDS: frozenset[str] = frozenset({
    "احسنت", "ممتاز", "برافو", "عفارم", "تمام", "صح", "صحيح", "مضبوط", "شاطر",
    "رائع", "عظيم", "حلو", "بطل", "كفو",  # «كفو» خليجية: أحسنت
})

#: ألفاظ الشكر (مطبَّعة) — صنفٌ ثالث لا مدح: لطفٌ لا تقييمٌ للجواب. «شكرا» و«يسلمو» كانتا في المدح.
THANKS_WORDS: frozenset[str] = frozenset({"شكرا", "يسلمو", "مشكور", "تسلم", "ممنون"})

#: ما يُقال مع الشكر ولا يغيّره: «شكرا لك»، «شكرا جزيلا»، «تسلم ايدك»، «يسلمو يا زبير».
THANKS_FILLERS: frozenset[str] = frozenset({"لك", "الك", "جزيلا", "ايدك", "يدك", "ايديك", "يا", "زبير", "كتير", "كثير", "والله"})

#: ما يُقال مع المدح ولا يغيّره. وليس فيها نفيٌ ولا فعلٌ آخر: «مو صح» و«صح بس»
#: خارجان.
PRAISE_FILLERS: frozenset[str] = frozenset({
    "يا", "زبير", "عليك", "جدا", "كتير", "كثير", "والله", "ايديك", "انت", "هيك",
    "هذا", "هاد", "هكذا",
})

#: ألفاظ تخطئةٍ صريحةٌ بذاتها.
WRONG_WORDS: frozenset[str] = frozenset({
    "غلط", "غلطت", "غلطان", "خطا", "اخطات", "خاطي", "خاطئ",
})

#: وعباراتٌ من كلمتين: النفيُ وحدَه لا يخطّئ («مو» في «مو قطة»)، ومعه لفظُ صواب
#: يخطّئ.
WRONG_PHRASES: frozenset[tuple[str, str]] = frozenset({
    ("مو", "صح"), ("مو", "صحيح"), ("مش", "صح"), ("مش", "صحيح"),
    ("مو", "هيك"), ("مش", "هيك"), ("ما", "هيك"),
    ("ليس", "صحيحا"), ("ليس", "هكذا"), ("غير", "صحيح"),
})

#: «لا» و«كلا»: لا تخطّئان إلا بشروط (انظر `_stands_alone`).
NO_WORDS: frozenset[str] = frozenset({"لا", "كلا"})

#: ما يسبق التخطئة من وصف المخطَّأ: «هذا غلط»، «جوابك غلط».
LEAD_FILLERS: frozenset[str] = frozenset({
    "هذا", "هاد", "هيدا", "هادا", "جوابك", "كلامك", "يا", "زبير",
})

#: ما يُنادى به بين التخطئة وصوابها ولا يدخل الصواب. **و«يا» تأخذ معها منادَاها** أيّاً كان (`_skip_calls`):
#: «غلط يا بابا» كانت تُحفَظ `قطه ← بابا` جنساً بلسان أبيه، و«غلط يا حبيبي» `ورده ← حبيبي` (قِيس 2026-09-23).
CALLS: frozenset[str] = frozenset({"يا", "زبير"})

#: توكيدُ التخطئة لا صوابٌ بعدها: «غلط بالمرة»، «غلط كتير»، «لا، أبداً». كانت تُحفَظ `قطه ← مره` و«كتير» صواباً.
INTENSIFIERS: frozenset[str] = frozenset({
    "بالمره", "ابدا", "ابد", "خالص", "نهائيا", "اطلاقا", "تماما", "كتير", "كثير", "جدا",
})

#: نفيٌ يسبق لفظَ التخطئة فيقلبه تأكيداً: «لا، مش غلط» و«لا، ما غلطت» — كانت تُقرأ تصحيحاً فتهدم حقيقةً صحيحة
#: وتعرض على الأب «الصواب عندك «مش غلط»».
DENIERS: frozenset[str] = frozenset({"مش", "مو", "ما", "مب", "ليس"})

#: ألفاظٌ تعلن أن ما بعدها هو الصواب: «لا، الصح تفاحة». تُحذف من الصواب.
ANSWER_HEADS: frozenset[str] = frozenset({
    "الصحيح", "الصح", "الصواب", "والصحيح", "والصح", "الجواب",
})

#: وما يُحذف من الصواب دون أن يعلن شيئاً: «بل تفاحة».
CONNECTORS: frozenset[str] = frozenset({"بل", "بس"})

#: ضمير الفصل بعد إعلان الصواب: «الصح هو تفاحة».
COPULAS: frozenset[str] = frozenset({"هو", "هي"})

_QUESTION_MARKS = ("؟", "?")

#: «لا» تقف وحدها: بفاصلة أو نهاية، أو نداء، أو إعلان صواب.
_NO_STANDS_ALONE = re.compile(
    r"^(?:لا|كلا)(?:\s*[،,.!؛:\-—]|\s*$|\s+يا\b|\s+(?:الصحيح|الصح|الصواب|بل)\b)"
)


@dataclass(frozen=True, slots=True)
class Reading:
    """ما فهمه من جملتك التالية."""

    #: و«thanks» ليس حكماً: شكرٌ لا يمرّ بـ`judge`
    verdict: Literal["praise", "correct", "thanks"]
    #: الصواب إن ذكرتَه — بإملائك أنت لا مطبَّعاً. `None` إن اكتفيتَ بالتخطئة.
    correction: str | None
    #: الكلماتُ التي قرأ منها الحكم، كما كتبتَها: تُعرَض ليُرى **لماذا** حكم.
    cue: str


def read_verdict(text: str) -> Reading | None:
    """هل جملتُك حكمٌ على جوابه الأخير؟ إن لم تكن واثقةً فلا."""
    raw = text.strip()
    if not raw or any(mark in raw for mark in _QUESTION_MARKS):
        return None

    # والتشكيلُ يُحذَف قبل التقطيع: `tokenize_surface` تقطع عند الشدّة فكانت «طيّارة» كلمتين («طي ارة»)
    # فيُهدَم القديمُ ولا يُتعلَّم الصواب.
    surface = tokenize_surface(DIACRITICS.sub("", TATWEEL.sub("", raw)))
    tokens = [normalize_arabic(word) for word in surface]
    if not tokens or len(tokens) > MAX_TOKENS:
        return None

    if _is_praise(tokens):
        return Reading("praise", None, raw)
    if _is_thanks(tokens):
        return Reading("thanks", None, raw)
    return _read_correction(normalize_arabic(raw), surface, tokens)


def _is_praise(tokens: list[str]) -> bool:
    """مدحٌ خالص: فيه لفظُ مدح، وكلُّ ما فيه مدحٌ أو حشوُ مدح — والشكرُ معه لا ينقضه («شكرا أحسنت»)."""
    return (
        len(tokens) <= 6
        and any(t in PRAISE_WORDS for t in tokens)
        and all(t in PRAISE_WORDS or t in PRAISE_FILLERS or t in THANKS_WORDS for t in tokens)
    )


def _is_thanks(tokens: list[str]) -> bool:
    """شكرٌ خالص: فيه لفظُ شكر، ولا لفظَ مدح، وكلُّ ما فيه شكرٌ أو حشوُه."""
    return (
        len(tokens) <= 6
        and any(t in THANKS_WORDS for t in tokens)
        and all(t in THANKS_WORDS or t in THANKS_FILLERS for t in tokens)
    )


def _skip_calls(tokens: list[str], i: int) -> int:
    """يتخطّى النداء: «يا» ومنادَاها معاً، و«زبير» وحدها."""
    while i < len(tokens):
        if tokens[i] == "يا":
            i += 2
        elif tokens[i] in CALLS:
            i += 1
        else:
            break
    return i


def _read_correction(normalized: str, surface: list[str], tokens: list[str]) -> Reading | None:
    size = len(tokens)
    if any(tokens[k] in DENIERS and tokens[k + 1] in WRONG_WORDS for k in range(size - 1)):
        return None
    i = 0
    while i < size and tokens[i] in LEAD_FILLERS:
        i += 1

    matched = False
    while i < size:
        if i + 1 < size and (tokens[i], tokens[i + 1]) in WRONG_PHRASES:
            i += 2
        elif tokens[i] in WRONG_WORDS:
            i += 1
        elif tokens[i] in NO_WORDS and i == 0 and (
            _NO_STANDS_ALONE.match(normalized) or _wrongness_follows(tokens, i + 1)
        ):
            # «لا» أوّلَ الجملة وتقف وحدها. و«لا لا» و«لا، لا تقل» لا تُقرآن: التكرار
            # يترك صواباً مشبوهاً («تقل هيك») يُحفَظ حقيقةً.
            i += 1
        else:
            break
        matched = True
        i = min(_skip_calls(tokens, i), size)

    if not matched:
        return None

    cue = " ".join(surface[:i])
    return Reading("correct", _correction_of(surface, tokens, i), cue)


def _wrongness_follows(tokens: list[str], at: int) -> bool:
    """أيتلو «لا» لفظُ تخطئةٍ صريح؟ «لا غلط» و«لا مو هيك» بلا فاصلة.

    «لا» وحدها لا تكفي (`_NO_STANDS_ALONE`)، لكنّها تُقرَن بلفظ تخطئةٍ فتصير واحدةً معه: التخطئةُ
    هي اللفظُ الثاني، و«لا» توكيدُها. وقِيس أنّ «لا غلط» و«لا مو هيك» كانتا تمرّان كلاماً عادياً
    فيُجيب زبيرُ «ما عندي معلومة عن هيك شي» على أبٍ يصحّح له.
    """
    if at >= len(tokens):
        return False
    if tokens[at] in WRONG_WORDS:
        return True
    return at + 1 < len(tokens) and (tokens[at], tokens[at + 1]) in WRONG_PHRASES


def _correction_of(surface: list[str], tokens: list[str], start: int) -> str | None:
    """الصواب بعد التخطئة، أو `None` إن لم يُذكر أو لم يَطمئنّ إليه."""
    kept: list[str] = []
    j = start
    while j < len(tokens):
        token = tokens[j]
        j += 1
        if token == "يا":
            j += 1  # ومنادَاها معها
            continue
        if token in CALLS or token in CONNECTORS or token in INTENSIFIERS:
            continue
        if token in ANSWER_HEADS:
            if j < len(tokens) and tokens[j] in COPULAS:
                j += 1
            continue
        kept.append(surface[j - 1])

    if not kept or len(kept) > MAX_CORRECTION_TOKENS:
        return None
    # «لا، لا تقل هيك» رفضٌ ثانٍ لا صواب: «تقل هيك» لا تُحفَظ حقيقةً
    if normalize_arabic(kept[0]) in NO_WORDS:
        return None
    # «لا، أحسنت في الأولى» تصحيحٌ فيه مدح، لا صوابٌ يُحفَظ
    if any(normalize_arabic(word) in PRAISE_WORDS for word in kept):
        return None
    return " ".join(kept)
