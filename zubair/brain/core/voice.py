"""————— لسانُه: نموذجٌ لغويٌّ على الجوال يصوغ ما قرّره دماغُه، ولا يقرّر شيئاً —————

طلبُ الأب (2026-09-30): «كيف يتكلّم: قواعد نحو مكتوبة باليد — نموذج لغوي كامل. طيب سوِّ مثله»، ثم اختار
**نموذجاً محلياً داخل الجوال** بدورٍ واحد: **لسانُه فقط**.

فالتقسيمُ صارم:

- **دماغُه يقرّر ماذا يقول** — الحقيقةُ ومصدرُها ورتبتُها و«ما بعرف» والسؤال — بفصوصه كما كان (`Broca`
  و`Syntax` وجدول الملكية). ولا يرى النموذجُ ذاكرتَه ولا معرفتَه أصلاً.
- **والنموذجُ يصوغ ذلك كلاماً طبيعياً** بلهجة أبيه: يرتّب ويصل ويصحّح النحو، ولا يزيد معلومةً ولا ينقصها.
- **وكلُّ صياغةٍ تُفحَص قبل أن تُقال** (`check`): كلمةٌ ذاتُ معنى لم تكن في مسودّته ولا في كلام أبيه، أو رقمٌ
  تغيّر، أو نفيٌ سقط أو زِيد، أو سؤالٌ صار خبراً، أو يقينٌ لم يكن، أو كلمةُ شعورٍ لا تقولها المسودّةُ (ولو قالها الأبُ في
  كلامه) — كلُّ ذلك يُسقِط الصياغة **وتُقال المسودّةُ
  كما كتبها بروكا**. فلا يرتفع الاختلاقُ بلسانه حرفاً: ما لا يُثبت الفحصُ أنه المعنى نفسُه لا يُقال.

——— ثلاثةُ حدودٍ مقصودة ———

١) **للعرض وحده** كعادة الإملاء (`core/orthography.py`): يُصاغ الدورُ في `web/app.py` بعد `hear`، فلا يمسّ
   `hear` ولا الامتحانَ ولا الجبهة (تستدعيان `hear` مباشرة). وما يُحفَظ في ذاكرته ما قاله بروكا لا ما صاغه لسانُه.
٢) **لا مسارَ ثانٍ** كـ`embed.py` و`npu.py`: على الجوال جسرُ Kotlin (`com.zubair.voice.LocalSpeaker`، محرّك
   LiteRT-LM) إن وُضع ملفُّ النموذج، وإلا فلا لسان — وتُقال المسودّة. وعلى الحاسوب لا لسانَ إلا إن ضُبط
   `ZUBAIR_VOICE_MODEL` على ملفّ `.litertlm` ونُصِّبت `litert-lm` (أداةُ قياسٍ لا منصّة).
٣) **لا شيء يُحفَظ في لقطة الدماغ.** اللسانُ بلا ذاكرة: كلُّ صياغةٍ من مسودّتها وكلام أبيه وحدهما.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from .emotion_words import EMOTION_ADJECTIVES, EMOTION_NOUNS, FEELING_VERBS
from .text import WORD_RUN, normalize_arabic

#: الصنف الذي يحمل جسر اللسان في تطبيق أندرويد
BRIDGE_CLASS = "com.zubair.voice.LocalSpeaker"

#: ملفُّ النموذج على الحاسوب (أداةُ قياسٍ فقط)
DESKTOP_MODEL_ENV = "ZUBAIR_VOICE_MODEL"

#: أقصى ما يولّده اللسان — جوابُ طفلٍ لا مقالة
MAX_TOKENS = 64

#: أقصى انتظارٍ للصياغة قبل أن تُقال المسودّة كما هي. الأبُ ينتظر جوابه، واللسانُ تحسينٌ لا شرط.
TIMEOUT_S = 8.0

#: كم ينتظر جوابٌ لسانَه وهو يستيقظ قبل أن يقول ما كتبه بروكا — **من `TIMEOUT_S` نفسِها لا فوقها**. لسانُه ينام حين
#: تغيب الشاشة ويستيقظ حين تعود (`LocalSpeaker.shown`/`hidden`، 2026-10-18)، فأوّلُ جوابٍ بعد كلّ عودةٍ يجده يستيقظ:
#: ٣٫٩ ثانيةً قِيس الإيقاظُ عند الإقلاع، و٠٫٥–١٫٤ الصياغة. ولو لم ينتظره لقال بروكا أوّلَ جوابٍ بعد كلّ عودة —
#: وكان الأبُ قد قال إنه «لا يعمل» حين لم يرَه يصوغ.
WAKE_WAIT_S = 5.0
WAKE_POLL_S = 0.1

#: كم ضعفاً من طول المسودّة يُحتمَل (والحدُّ الأدنى بالأحرف) — طولٌ فوقه حشوٌ أو اختلاق
LENGTH_FACTOR = 2.2
LENGTH_SLACK = 40


class Speaker(Protocol):
    """ما يولّد نصّاً من تعليمات ومثالٍ ورسالة. جسرُ الجوال ومحرّكُ الحاسوب كلاهما هكذا."""

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str: ...

    def details(self) -> str: ...


@dataclass(frozen=True, slots=True)
class Draft:
    """ما قرّره دماغُه أن يقوله — المعنى كلُّه هنا، واللسانُ يصوغه فقط."""

    #: كلامُ أبيه الذي يجيب عنه
    heard: str
    #: ما كتبه بروكا
    text: str
    #: جوابٌ أم سؤالٌ أم إقرارٌ بجهل…
    kind: str
    #: أيتكلّم بالعامية الشامية أم بالفصحى
    colloquial: bool = True


@dataclass(frozen=True, slots=True)
class Verdict:
    ok: bool
    #: لماذا رُدّت الصياغة — يُعرَض في أثر الدور بلا تجميل
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Spoken:
    """ما قاله فعلاً، ومن صاغه."""

    text: str
    by: Literal["لسانه", "بروكا"]
    #: سببُ الرجوع إلى بروكا إن رجع، أو ما صاغه اللسانُ فرُدّ
    note: str = ""
    ms: float = 0.0
    #: أين حُسبت الصياغة فعلاً — كما يقولها المحرّك لا كما نتمنّى («gpu» أو «cpu»)
    where: Literal["gpu", "cpu", "none"] = "none"


# ————— الفحص: الصياغةُ تُقال فقط إن لم تُغيّر المعنى —————

#: كلماتٌ لا تحمل معلومةً عن العالم: ضمائر وحروفٌ وأدواتُ ربطٍ وإشارةٌ ونداءٌ وحشوُ كلامٍ بالعامية والفصحى.
#: **قائمةٌ مغلقة بقصد**: ما ليس فيها ولم يكن في المسودّة ولا في كلام الأب كلمةٌ جديدةٌ ذاتُ معنى، فتُرَدّ الصياغة.
#: ولا فيها ألفاظُ يقينٍ ولا شعور ولا تقييم («أكيد»، «جميل»، «أحبّ»)، **ولا «تمام» ولا «طيب»**: قِيس أن النموذج
#: يكتب «على خير، أنا تمام» فيصير الحشوُ خبراً عن حاله لم يقله دماغُه.
FUNCTION_WORDS_RAW = [
    # ضمائر
    "انا", "أنا", "انت", "أنت", "إنت", "انتي", "هو", "هي", "هم", "هن", "نحن", "احنا", "إحنا",
    # حروفُ جرٍّ وظروف
    "في", "فى", "من", "على", "عن", "الى", "إلى", "مع", "عند", "عندي", "عندك", "بين", "بعد", "قبل", "حول", "تحت",
    "فوق", "متل", "مثل", "زي", "حسب",
    # أدواتُ ربط
    "و", "او", "أو", "ثم", "بس", "لكن", "بل", "حتى", "إذا", "اذا", "لو", "إن", "ان", "أن", "لأن", "لان", "يعني",
    "يعنى", "أي", "اي", "ولا", "وما", "ولكن",
    # نداءٌ وإشارةٌ بلهجاته
    "يا", "بابا", "يابا", "ها", "هاد", "هاذ", "هادا", "هيدا", "هيدي", "هاي", "هذا", "هذه", "هذي", "ذلك", "تلك",
    "هناك", "هون", "هنا", "هنيك", "ده", "دي", "دا", "دول", "هذول", "هدول",
    # حشوُ كلامٍ عاميٍّ وفصيح
    "هيك", "كده", "كذا", "كمان", "برضو", "برضه", "أيضا", "ايضا", "كذلك", "لسا", "لسه", "هلق", "هلأ", "الحين",
    "الآن", "الان", "هسا", "يلا",
    # أدواتُ استفهام، و«معنى» في «ما معنى…؟» (إطارُ السؤال لا موضوعُه)
    "شو", "ايش", "إيش", "وش", "ما", "ماذا", "مين", "كيف", "وين", "أين", "ليش", "لماذا", "ليه", "امتى", "متى", "كم",
    "قديش", "هل", "شي", "شيء", "معنى",
    # أفعالٌ ناقصةٌ وموصولات
    "قد", "لقد", "كان", "كانت", "يكون", "تكون", "صار", "صارت", "اللي", "الذي", "التي", "الذين", "يلي",
]  # fmt: skip

#: ألفاظُ النفي: وجودُها في الصياغة يجب أن يطابق وجودَها في المسودّة
NEGATIONS_RAW = ["ما", "لا", "لم", "لن", "ليس", "ليست", "مو", "مش", "مب", "مافي", "ماني", "مابعرف", "ماعرف"]

#: «ما» ليست نفياً في ثلاثة مواضع قِيس أولُها: استفهاماً قبل هذه («ما معنى المريخ؟» ← «شو يعني المريخ؟» كان يُرَدّ
#: بـ«النفي تغيّر»، و«ما هو الكلب؟»)، وموصولةً بعد هذه («مثل ما قلت»)، واستفهاماً أوّلَ السؤال قبل معرَّف («ما الفرق؟»).
_WHAT_AFTER = frozenset(normalize_arabic(w) for w in ["مثل", "متل", "زي", "كل", "بعد", "قبل", "حسب", "اللي", "عند", "مع"])
_WHAT_BEFORE = frozenset(normalize_arabic(w) for w in ["معنى", "هو", "هي", "هذا", "هاد", "اسم", "اسمك", "رأيك", "رايك"])

#: ألفاظُ اليقين: لا تدخل صياغةً لم تكن في مسودّتها
CERTAINTY_RAW = ["أكيد", "اكيد", "بالتأكيد", "بالتاكيد", "طبعا", "متأكد", "متاكد", "قطعا", "حتما", "دائما", "دايما"]

#: ألفاظُ الظنّ: إن كانت في المسودّة وجب أن تبقى في الصياغة
HEDGES_RAW = ["أتوقع", "اتوقع", "بتوقع", "بظني", "أظن", "اظن", "يمكن", "ربما", "ممكن"]

#: صيغُ اللفظ الواحد بين الفصحى والشامية: كلمةٌ واحدة في المقارنة. قِيس على جوال الأب (2026-10-18): مسودّةُ بروكا
#: «أتوقّع …» (يكتبها عامّياً وفصيحاً) صاغها اللسانُ «بتوقّع …» بلهجة أبيه، فرُدّت «كلمةٌ جديدة: بتوقع» — لأن «ب»
#: المضارعة الشامية تُنزَع و«أ» المضارعة لا. ولا يُنزَع «أ» عامّةً: يصير «أكبر» و«كبر» مفتاحاً واحداً.
SAME_WORD_RAW = {"أتوقع": ["بتوقع"]}

#: أدواتُ التخيير في كلام الأب («الفيل ولا القطة؟»): ما بجانبها بديلان، ولا يجوز أن يدخل الصياغةَ بديلٌ لم يختره دماغُه
_CHOICE = frozenset(normalize_arabic(w) for w in ["ولا", "او", "أو", "ام", "أم", "والا"])

#: سوابقُ تلتصق بالكلمة (عطفٌ وجرّ وتعريفٌ ومضارعةٌ عامية) — تُنزَع للمقارنة وحدها
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")
#: ولواحقُ الضمائر وعلامةُ الجمع — تُنزَع للمقارنة وحدها
_SUFFIXES = ("هما", "كما", "هم", "هن", "كم", "كن", "نا", "ني", "ها", "ات", "ين", "ون", "وا", "ه", "ك", "ي")

_DIGITS = re.compile(r"\d+")
_LATIN = re.compile(r"[A-Za-z]")
#: ما يُسمح به من غير العربية: الأرقام والترقيم والمسافات وعلامةُ النسبة — واللاتينيُّ يحكمه `_LATIN` وحده
#: (مسموحٌ إن كان في المسودّة: «فيسبوك» قد تُكتب Facebook)
_FOREIGN = re.compile(r"[^\u0600-\u06FFA-Za-z\s\d.,،؛؟!:%\-—«»()\"'٪]")


def _words(text: str) -> list[str]:
    return WORD_RUN.findall(normalize_arabic(text))


#: أقصرُ ما يبقى من الكلمة بعد نزع سابقتها أو لاحقتها. **ثلاثةٌ لا اثنان** — قِيس: باثنين صارت «أليف» (← «يف»)
#: تطابق «كيف» (← «يف») فمرّت صفةٌ جديدة في «القطة حيوان أليف». والجذرُ العربيُّ ثلاثيٌّ في غالبه.
MIN_STEM = 3


def keys_of(word: str) -> set[str]:
    """صورُ الكلمة للمقارنة: كما هي، وبلا سوابقها، وبلا لواحقها — «وبالبيت» و«البيت» و«بيتي» مفتاحٌ واحد."""
    forms = {word}
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= MIN_STEM:
            forms.add(word[len(prefix) :])
    for form in list(forms):
        for suffix in _SUFFIXES:
            if form.endswith(suffix) and len(form) - len(suffix) >= MIN_STEM:
                forms.add(form[: -len(suffix)])
    forms |= {_SAME_WORD[form] for form in forms if form in _SAME_WORD}
    return forms


def _key_set(words: list[str]) -> set[str]:
    out: set[str] = set()
    for word in words:
        out |= keys_of(word)
    return out


def _norm_set(raw: list[str]) -> frozenset[str]:
    return frozenset(normalize_arabic(word) for word in raw)


#: صيغةٌ ← صورتُها الفصيحة (مطبَّعتين)
_SAME_WORD = {normalize_arabic(v): normalize_arabic(k) for k, vs in SAME_WORD_RAW.items() for v in vs}
FUNCTION_WORDS = _norm_set(FUNCTION_WORDS_RAW)
NEGATIONS = _norm_set(NEGATIONS_RAW)
CERTAINTY = _norm_set(CERTAINTY_RAW)
HEDGES = _norm_set(HEDGES_RAW)
_FUNCTION_KEYS = _key_set(sorted(FUNCTION_WORDS))

#: كلماتُ الشعور وأفعالُ الإحساس — من معجم التعرّف على كلام الأب نفسِه (`core/emotion_words.py`) لا قائمةً ثانية.
#: تمنع ثغرةً جُرّبت 2026-10-21: كلامُ الأب مسموحٌ في الصياغة بلا قيد، فمن قال «أنا حزين» مرّت «سمعتك وأنا حزين» —
#: ادّعاءُ حالٍ لم يقرّره دماغُه. فكلمةُ شعورٍ لا تُقال إلا إن قالتها **مسودّتُه** هو.
FEELING_KEYS = _key_set(sorted({*EMOTION_ADJECTIVES, *EMOTION_NOUNS, *FEELING_VERBS}))


def _has_any(words: list[str], vocabulary: frozenset[str]) -> bool:
    return any(word in vocabulary or keys_of(word) & vocabulary for word in words)


def _is_question(text: str, words: list[str]) -> bool:
    return "؟" in text or "?" in text or (bool(words) and words[0] in {"هل", "شو", "ليش", "وين", "مين", "كيف"})


def negated(text: str) -> bool:
    """أفي الجملة نفيٌ؟ و«ما» الاستفهامية والموصولة ليستا نفياً."""
    words = _words(text)
    question = _is_question(text, words)
    for i, word in enumerate(words):
        if word == "ما":
            before = words[i - 1] if i > 0 else ""
            after = words[i + 1] if i + 1 < len(words) else ""
            # أوّلَ السؤال استفهامٌ قبل اسمٍ معرَّف («ما الفرق؟») — أمّا قبل فعلٍ فنفيٌ ولو في سؤال («ما بعرف…؟»)
            if before in _WHAT_AFTER or after in _WHAT_BEFORE or (i == 0 and question and after.startswith("ال")):
                continue
            return True
        if word in NEGATIONS or keys_of(word) & NEGATIONS - {"ما"}:
            return True
    return False


def _alternatives(heard: list[str]) -> set[str]:
    """البدائلُ في سؤال التخيير: الكلمتان على جانبَي «ولا/أو/أم»."""
    out: set[str] = set()
    for i, word in enumerate(heard):
        if word in _CHOICE:
            for j in (i - 1, i + 1):
                if 0 <= j < len(heard) and heard[j] not in FUNCTION_WORDS:
                    out |= keys_of(heard[j])
    return out


def check(draft: Draft, candidate: str) -> Verdict:
    """أتقول الصياغةُ ما قالته المسودّةُ بعينه؟ لا يُقبَل إلا ما ثبت أنه لم يُغيّر المعنى."""
    said = candidate.strip()
    if not said:
        return Verdict(False, "فارغة")
    if "\n" in said:
        return Verdict(False, "أكثر من سطر")
    if len(said) > max(len(draft.text) * LENGTH_FACTOR, len(draft.text) + LENGTH_SLACK):
        return Verdict(False, "أطول ممّا يلزم")
    if _LATIN.search(said) and not _LATIN.search(draft.text):
        return Verdict(False, "حروفٌ لاتينية")
    if _FOREIGN.search(said):
        return Verdict(False, "رموزٌ غريبة")

    mine = _words(draft.text)
    theirs = _words(said)
    heard = _words(draft.heard)

    if sorted(_DIGITS.findall(normalize_arabic(said))) != sorted(_DIGITS.findall(normalize_arabic(draft.text))):
        return Verdict(False, "رقمٌ تغيّر")
    if negated(said) != negated(draft.text):
        return Verdict(False, "النفي تغيّر")
    if _is_question(said, theirs) != _is_question(draft.text, mine):
        return Verdict(False, "السؤال صار خبراً أو العكس")
    if _has_any(theirs, CERTAINTY) and not _has_any(mine, CERTAINTY):
        return Verdict(False, "يقينٌ لم يكن")
    if _has_any(mine, HEDGES) and not _has_any(theirs, HEDGES):
        return Verdict(False, "الظنُّ سقط")

    own = _key_set(mine)
    # من كلام الأب: ما يعيد السؤالَ إلى جوابه («الفيل أكبر»)، لا بديلٌ لم يختره («الفيل ولا القطة» ← «القطة»)
    offered = _key_set(heard) - (_alternatives(heard) - own)
    allowed = own | offered | _FUNCTION_KEYS
    for word in theirs:
        if word.isdigit():
            continue
        if not keys_of(word) & allowed:
            return Verdict(False, f"كلمةٌ جديدة: {word}")
    # وكلمةُ شعورٍ لم تقلها المسودّةُ لا تُقال ولو قالها الأبُ: «أنا حزين» منه ≠ «وأنا حزين» من زبير
    for word in theirs:
        if keys_of(word) & FEELING_KEYS and not keys_of(word) & own:
            return Verdict(False, f"ادّعاءُ حال: {word}")

    # ولا يسقط ما قاله: كلُّ كلمةٍ ذاتِ معنى في المسودّة باقيةٌ في الصياغة
    kept = _key_set(theirs)
    for word in mine:
        if word.isdigit() or word in FUNCTION_WORDS or word in NEGATIONS:
            continue
        if not keys_of(word) & kept:
            return Verdict(False, f"سقطت: {word}")
    return Verdict(True)


# ————— التعليمات —————

SYSTEM = (
    "You get the father's message and DRAFT: exactly what Zubair's brain decided to reply. "
    "Rewrite DRAFT so it reads naturally in {dialect}.\n"
    "Rules:\n"
    "- Same meaning exactly. Never add a fact, name, number, feeling, opinion, greeting or form of address. "
    "Never drop any information.\n"
    "- Keep every content word of DRAFT (you may change its form, e.g. add a pronoun or the article).\n"
    "- If DRAFT says he does not know or is unsure, say exactly that. If DRAFT is a question, reply with a question.\n"
    "- Keep numbers as digits, exactly as in DRAFT.\n"
    "- You may reorder, fix grammar, and add small linking words.\n"
    "- One short line. Output only the rewritten line, nothing else."
)

#: أمثلةٌ قليلة (مسودّةٌ ← صياغة) بالعامية وبالفصحى — كلُّها تمرّ بـ`check` نفسِه (يحرسه اختبار). ولا شعورَ فيها ولا دفءَ
#: مُلقَّناً (كانت «مبسوط إني تذكّرت» و«سعيدٌ أنّي تذكّرت» حتى 2026-10-18، مبدأ «لا تمثيل»): اللسانُ يصوغ ما قرّره دماغُه لا يُمثّل.
EXAMPLES_COLLOQUIAL: list[tuple[str, str, str]] = [
    ("شو الموز؟", "الموز فاكهة", "الموز فاكهة"),
    ("الشمس ساخنة", "الشمس دايماً ساخنة؟", "يعني الشمس دايماً ساخنة؟"),
    ("وين يعيش الحوت؟", "ما بعرف وين", "ما بعرف وين بيعيش الحوت"),
    ("مين أكبر الفيل ولا القطة؟", "الفيل", "الفيل أكبر"),
]
EXAMPLES_FUSHA: list[tuple[str, str, str]] = [
    ("ما الموز؟", "الموز فاكهة", "الموز فاكهة"),
    ("الشمس ساخنة", "هل الشمس ساخنة دائماً؟", "هل الشمس ساخنة دائماً؟"),
    ("أين يعيش الحوت؟", "لا أعرف أين", "لا أعرف أين يعيش الحوت"),
]


def _message(heard: str, text: str) -> str:
    return f"FATHER: {heard}\nDRAFT: {text}"


def instructions(draft: Draft) -> tuple[str, list[tuple[str, str]], str]:
    """التعليماتُ والأمثلةُ (رسالة ← جواب) والرسالةُ الحالية."""
    dialect = "Levantine (Shami) colloquial Arabic" if draft.colloquial else "Modern Standard Arabic (fusha)"
    examples = (EXAMPLES_COLLOQUIAL if draft.colloquial else EXAMPLES_FUSHA) + learned_examples(draft.colloquial)
    shots = [(_message(heard, text), out) for heard, text, out in examples]
    return SYSTEM.format(dialect=dialect), shots, _message(draft.heard, draft.text)


def clean(raw: str) -> str:
    """ما يُضيفه النموذجُ حول الجواب: وسمُ «DRAFT:» أو علاماتُ اقتباس أو سطرُ تفكيرٍ فارغ."""
    out = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    out = re.sub(r"^(?:DRAFT|OUTPUT|ZUBAIR|زبير)\s*[:：]\s*", "", out, flags=re.IGNORECASE).strip()
    return out.strip("\"'«» ").strip()


# ————— اللسان —————

#: النداءُ الذي يضيفه النموذجُ من عنده («يا بابا») — قِيس أنه يُلحقه بنحو ربع الأجوبة (١٥ من ٦٤). وكان يُبقى مرّةً كلَّ ثلاث صياغات
#: ليبدو كلامُه حيّاً — تنويعٌ مسرحيّ (مبدأ «لا تمثيل»، 2026-10-18)؛ فصار يُنزَع كلَّما لم يكن في المسودّة.
_ADDED_VOCATIVE = re.compile(r"[،,]?\s*(?:يا\s*)?بابا(?=\s*[؟?!.]?\s*$)|^\s*(?:يا\s*)?بابا\s*[،,]\s*")

#: ما يُقاس به ولا يُجاب عنه: أجوبةُ الأرقام عن نفسه («بعرف 559 شي…») تُقال كما هي — دقّتُها في نصّها
_SKIP_KINDS = frozenset({"initiative"})


def speak(draft: Draft, speaker: Speaker | None, *, timeout: float = TIMEOUT_S) -> Spoken:
    """يصوغ المسودّة بلسانه إن كان له لسانٌ ونجحت الصياغةُ في الفحص، وإلا يقولها كما كتبها بروكا."""
    if speaker is None:
        return Spoken(draft.text, "بروكا", "لا لسان")
    if draft.kind in _SKIP_KINDS or not _words(draft.text):
        return Spoken(draft.text, "بروكا", "لا يُصاغ")
    system, shots, prompt = instructions(draft)
    started = time.monotonic()
    result: list[str] = []
    failure: list[BaseException] = []

    def work() -> None:
        try:
            result.append(speaker.generate(system, shots, prompt, MAX_TOKENS))
        except BaseException as error:
            failure.append(error)

    thread = threading.Thread(target=work, name="zubair-voice", daemon=True)
    thread.start()
    thread.join(timeout)
    ms = (time.monotonic() - started) * 1000
    if thread.is_alive():
        return Spoken(draft.text, "بروكا", "تأخّر لسانه", ms)
    if failure or not result:
        return Spoken(draft.text, "بروكا", f"تعثّر لسانه: {failure[0]!r}" if failure else "لم يقل شيئاً", ms)
    candidate = clean(result[0])
    verdict = check(draft, candidate)
    if not verdict.ok:
        return Spoken(draft.text, "بروكا", f"رُدّت «{candidate}»: {verdict.reason}", ms)
    candidate = _strip_vocative(draft, candidate)
    return Spoken(candidate, "لسانه", "", ms, _where(speaker))


def speak_awake(draft: Draft, *, budget: float = WAKE_WAIT_S) -> Spoken:
    """كـ`speak`، وإن كان لسانُه يستيقظ (عادت الشاشة لتوّها) ينتظره حتى `budget` ثانية من مهلة الصياغة نفسها."""
    wake = speaker_awake(budget)
    waited = wake.waited_ms / 1000
    if wake.speaker is None:
        if wake.stopped:
            return Spoken(draft.text, "بروكا", f"تعذّر أن يستيقظ لسانُه (انتظره {waited:.1f} ثانية)", wake.waited_ms)
        if wake.waking:
            return Spoken(draft.text, "بروكا", f"لسانُه يستيقظ ولم يبلغ في {waited:.1f} ثانية", wake.waited_ms)
        return Spoken(draft.text, "بروكا", "لا لسان")
    spoken = speak(draft, wake.speaker, timeout=max(TIMEOUT_S - waited, TIMEOUT_S - budget))
    if not wake.waking:
        return spoken
    woke = f"انتظر أن يستيقظ لسانُه {waited:.1f} ثانية"
    note = f"{spoken.note} — {woke}" if spoken.note else woke
    return Spoken(spoken.text, spoken.by, note, spoken.ms + wake.waited_ms, spoken.where)


@dataclass(frozen=True, slots=True)
class Wake:
    """لسانُه بعد أن انتُظر إن كان يستيقظ."""

    speaker: Speaker | None
    #: كم انتُظر بالمللي ثانية — صفرٌ إن كان مستيقظاً أو بلا لسان
    waited_ms: float = 0.0
    #: كان يستيقظ حين سُئل: فإن بقي `speaker` فارغاً فلأنه لم يبلغ في المهلة، لا لأنه بلا لسان
    waking: bool = False
    #: كفّ عن الاستيقاظ ولم يصِر جاهزاً — تعذّرت تهيئتُه (أو غابت الشاشةُ ثانيةً) لا أنه أبطأ من المهلة
    stopped: bool = False


def speaker_awake(budget: float = WAKE_WAIT_S, *, poll: float = WAKE_POLL_S) -> Wake:
    """لسانُه الآن، أو بعد أن يستيقظ إن كان يستيقظ (`LocalSpeaker.waking`) — وينتظر `budget` ثانيةً على الأكثر."""
    found = speaker()
    if found is not None:
        return Wake(found)
    bridge = _android_bridge()
    if bridge is None or not _waking(bridge):
        return Wake(None)
    started = time.monotonic()
    still = True
    while time.monotonic() - started < budget:
        time.sleep(poll)
        # «أيستيقظ؟» قبل «أمستيقظ؟»: المحرّكُ يُنشَر قبل أن تنزل علامةُ الإيقاظ، فإن نزلت وُجد المحرّك بعدها
        still = _waking(bridge)
        found = speaker()
        if found is not None or not still:
            break
    return Wake(found, (time.monotonic() - started) * 1000, True, found is None and not still)


def _waking(bridge: Any) -> bool:
    try:
        return bool(bridge.waking())
    except Exception:
        return False


def _where(speaker: Speaker) -> Literal["gpu", "cpu"]:
    try:
        return "gpu" if "GPU" in speaker.details() else "cpu"
    except Exception:
        return "cpu"


def _strip_vocative(draft: Draft, candidate: str) -> str:
    """«يا بابا» أضافها اللسانُ ولم تكن في المسودّة: تُنزَع. وإن أفسد نزعُها الفحصَ (صارت الجملةُ بلا علامة سؤالها) قيلت
    المسودّةُ كما كتبها بروكا — لا يبقى نداءٌ لم يقرّره دماغُه."""
    if "بابا" not in candidate or "بابا" in draft.text:
        return candidate
    trimmed = _ADDED_VOCATIVE.sub("", candidate).strip()
    return trimmed if trimmed and "بابا" not in trimmed and check(draft, trimmed).ok else draft.text


# ————— ما يتعلّمه لسانُه من أبيه: أمثلةٌ لا أوزان —————
#
# سؤالُ الأب: «هل يمكنه تطويره من خلال التدريب؟». وتدريبُ أوزان نموذجٍ بمليارَي معاملٍ على الجوال لا يُعقَل
# (ذاكرةٌ وحرارةٌ وبطارية)، فالتعلّمُ هنا **بالأمثلة**: صياغةٌ قالها لسانُه فمدحها الأبُ («أحسنت») تصير مثالاً
# يُعطى للنموذج مع أمثلته الثابتة، فيقلّد ما أعجب أباه. لا وزنَ يتغيّر، والأثرُ فوريّ، ويُمحى بلا أثر.
# وكلُّ مثالٍ متعلَّم مرّ بـ`check` حين قيل، ولا يُعطى النموذجَ إلا من لهجته.

#: كم مثالاً متعلَّماً يُحفَظ — كلُّ مثالٍ رموزٌ إضافية في كل صياغة، والتعلّمُ بالأمثلة يتشبّع سريعاً
LEARNED_MAX = 6


@dataclass(frozen=True, slots=True)
class Learned:
    heard: str
    draft: str
    said: str
    colloquial: bool


_learned: list[Learned] = []
_learned_lock = threading.Lock()


def learn(draft: Draft, said: str) -> bool:
    """صياغةٌ مدحها الأب: تُحفَظ مثالاً إن مرّت بالفحص ولم تكن المسودّةَ بعينها. ويعيد: أحُفظت؟"""
    if said.strip() == draft.text.strip() or not check(draft, said).ok:
        return False
    with _learned_lock:
        _learned[:] = [x for x in _learned if x.draft != draft.text]
        _learned.append(Learned(draft.heard, draft.text, said, draft.colloquial))
        del _learned[:-LEARNED_MAX]
    return True


def learned_examples(colloquial: bool) -> list[tuple[str, str, str]]:
    with _learned_lock:
        return [(x.heard, x.draft, x.said) for x in _learned if x.colloquial == colloquial]


def dump_learned() -> list[dict[str, Any]]:
    with _learned_lock:
        return [{"heard": x.heard, "draft": x.draft, "said": x.said, "colloquial": x.colloquial} for x in _learned]


def load_learned(rows: Any) -> None:
    """يقرأ ما حُفظ — وما فسد منه يُهمَل بلا ضجيج (أمثلةٌ لا معرفة: ضياعُها لا يمسّ دماغه)."""
    out: list[Learned] = []
    for row in rows if isinstance(rows, list) else []:
        try:
            item = Learned(str(row["heard"]), str(row["draft"]), str(row["said"]), bool(row["colloquial"]))
        except (KeyError, TypeError):
            continue
        if check(Draft(item.heard, item.draft, "answer", item.colloquial), item.said).ok:
            out.append(item)
    with _learned_lock:
        _learned[:] = out[-LEARNED_MAX:]


def forget_learned() -> None:
    with _learned_lock:
        _learned.clear()


# ————— من أين يجيء اللسان —————


class _AndroidSpeaker:
    """جسرُ Kotlin: `LocalSpeaker.generate(system, examplesJson, prompt, maxTokens)`."""

    def __init__(self, bridge: Any) -> None:
        self._bridge = bridge

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str:
        shots = json.dumps([[q, a] for q, a in examples], ensure_ascii=False)
        return str(self._bridge.generate(system, shots, prompt, int(max_tokens)))

    def details(self) -> str:
        return str(self._bridge.details())


class DesktopSpeaker:
    """محرّكُ LiteRT-LM نفسُه على الحاسوب، لقياس اللسان بالنموذج الذي يُشحَن بعينه — لا منصّة ثانية."""

    def __init__(self, model_path: str, threads: int | None = None) -> None:
        import litert_lm  # type: ignore[import-not-found]

        self._lm = litert_lm
        self._path = model_path
        backend = litert_lm.interfaces.CPU(thread_count=threads) if threads else litert_lm.interfaces.CPU()
        self._engine = litert_lm.Engine(model_path, backend=backend, max_num_tokens=1024)
        self._lock = threading.Lock()

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str:
        lm = self._lm
        preface: list[dict[str, str]] = [{"role": "system", "content": system}]
        for question, answer in examples:
            preface.append({"role": "user", "content": question})
            preface.append({"role": "assistant", "content": answer})
        with self._lock:
            conversation = self._engine.create_conversation(
                messages=preface,
                thinking_config=lm.ThinkingConfig(enable_thinking=False),
                sampler_config=lm.SamplerConfig(top_k=1, temperature=0.0),
                max_output_tokens=max_tokens,
            )
            with conversation:
                reply = conversation.send_message(prompt)
        return "".join(part.get("text", "") for part in reply.get("content", []) if isinstance(part, dict))

    def details(self) -> str:
        return f"LiteRT-LM على الحاسوب: {os.path.basename(self._path)}"


_bridge: Any | None = None
_bridge_probed = False
_desktop: Speaker | None = None
_desktop_probed = False
_probe_lock = threading.Lock()


def _android_bridge() -> Any | None:
    """صنفُ الجسر إن كنّا داخل التطبيق — يُسأل عنه مرّة، أمّا جهوزيّتُه فتُسأل في كل دور (يستيقظ بعد الإقلاع)."""
    global _bridge, _bridge_probed
    with _probe_lock:
        if not _bridge_probed:
            _bridge_probed = True
            try:
                from java import jclass  # type: ignore[import-not-found]

                _bridge = jclass(BRIDGE_CLASS)
            except Exception:
                _bridge = None
        return _bridge


def speaker(factory: Callable[[str], Speaker] | None = None) -> Speaker | None:
    """لسانُه الآن إن كان جاهزاً: جسرُ الجوال (بعد أن يستيقظ)، أو نموذجُ الحاسوب إن ضُبط مساره."""
    global _desktop, _desktop_probed
    bridge = _android_bridge()
    if bridge is not None:
        try:
            return _AndroidSpeaker(bridge) if bool(bridge.available()) else None
        except Exception:
            return None
    with _probe_lock:
        if not _desktop_probed:
            _desktop_probed = True
            path = os.environ.get(DESKTOP_MODEL_ENV, "")
            if path and os.path.isfile(path):
                try:
                    _desktop = (factory or DesktopSpeaker)(path)
                except Exception:
                    _desktop = None
        return _desktop


def forget_speaker() -> None:
    """يُنسي ما عُرف عن اللسان — للاختبارات، وبعد حذف النموذج."""
    global _bridge, _bridge_probed, _desktop, _desktop_probed
    with _probe_lock:
        _bridge = None
        _bridge_probed = False
        _desktop = None
        _desktop_probed = False


@dataclass(frozen=True, slots=True)
class Status:
    """حالُ لسانه كما يُعرَض في «دماغه» — بلا تجميل."""

    #: لا جسر (الحاسوب بلا نموذج) / لا نموذج / يُنزَّل / يستيقظ / جاهز / نائمٌ والشاشةُ غائبة / تعذّر
    state: Literal["none", "absent", "downloading", "warming", "ready", "resting", "failed"]
    details: str = ""
    #: نسبةُ التنزيل من صفرٍ إلى واحد
    progress: float = 0.0
    size_gb: float = 0.0
    #: على الجوال؟ — زرُّ التنزيل لا معنى له خارجه
    android: bool = False
    #: تنزيلٌ بدأ على Wi-Fi وحده وهو واقفٌ ينتظره — يُعرَض معه زرٌّ يُكمله على باقة الجوال من حيث وقف
    waiting_wifi: bool = False
    #: إكمالٌ على الباقة وقف قبل أن يتمّ (انقطعت الشبكة، أو أُغلق التطبيق) — لماذا، ويُعرَض زرٌّ يكمله
    stalled: str = ""


def status() -> Status:
    bridge = _android_bridge()
    if bridge is None:
        desktop = speaker()
        if desktop is None:
            return Status("none", "لا لسان على الحاسوب — اضبط ZUBAIR_VOICE_MODEL على ملفّ .litertlm")
        return Status("ready", desktop.details())
    try:
        raw = json.loads(str(bridge.status()))
    except Exception as error:
        return Status("failed", f"تعذّرت قراءة حال الجسر: {error!r}", android=True)
    expected = float(raw.get("expected") or 1)
    size = expected / 1e9
    woke = float(raw.get("wakeMs") or 0) / 1000
    took = f"آخرُ إيقاظٍ أخذ {woke:.1f} ثانية" if woke else ""
    if raw.get("ready"):
        details = str(raw.get("details", ""))
        return Status("ready", f"{details} — {took}" if took else details, 1.0, size, True)
    if raw.get("download") in {"running", "pending", "paused"}:
        done = float(raw.get("downloaded") or 0)
        waiting = bool(raw.get("waitingWifi"))
        stalled = str(raw.get("stalled") or "")
        said = "ينتظر Wi-Fi" if waiting else stalled or str(raw.get("download"))
        if waiting and raw.get("lastError"):
            said += f" — تعذّر إكمالُه على الباقة: {raw['lastError']}"
        return Status("downloading", said, done / expected, size, True, waiting, stalled)
    if raw.get("present"):
        if raw.get("warming"):
            return Status("warming", str(raw.get("details", "")), 1.0, size, True)
        if raw.get("hidden"):
            # أُطفئ لأن الشاشةَ غابت (`LocalSpeaker.hidden`) — نومٌ لا عطب، ويستيقظ حين تعود
            said = "نائمٌ والتطبيقُ في الخلفية — يستيقظ حين تفتحه"
            return Status("resting", f"{said}، و{took}" if took else said, 1.0, size, True)
        return Status("failed", str(raw.get("details", "")), 1.0, size, True)
    if raw.get("download") == "failed":
        return Status("failed", "فشل التنزيل — جرّب ثانيةً", 0.0, size, True)
    return Status("absent", "", float(raw.get("bytes") or 0) / expected, size, True)


def download(allow_cellular: bool = True) -> str:
    """يبدأ تنزيلَ النموذج على الجوال. **على Wi-Fi أو باقة الجوال** افتراضاً (طلبُ الأب 2026-10-08: «خلّي التحميل
    على البيانات الجوال») — وكان Wi-Fi وحده إلا بضغطةٍ ثانية. و`allow_cellular=False` يُبقيه على Wi-Fi لمن أراد."""
    bridge = _android_bridge()
    if bridge is None:
        return "التنزيلُ على الجوال وحده"
    return str(bridge.download(bool(allow_cellular)))


def remove() -> bool:
    bridge = _android_bridge()
    return bool(bridge.remove()) if bridge is not None else False
