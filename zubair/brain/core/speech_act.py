"""————— نوعُ الكلام: سؤالٌ أم أمرٌ ينفّذه أم غيرُهما — شبكةٌ تتعلّم (2026-09-25) —————

طلبُ صاحب المشروع: «أضف نظام الأسئلة والجواب — لحاله يعرف سؤال عن تنفيذ عن غيره». كان الحوارُ يعرف ثلاثةَ أوامر
بأنماطٍ ثابتة في الواجهة (`SEARCH_COMMAND` و`SLEEP_COMMAND` و`REFLECT_COMMAND` في `web/app.py`)، وما سواها يُسمَع
سؤالاً إن كانت فيه أداةُ استفهامٍ أو علامتُه، ودرساً أو حديثاً إن لم تكن. فصار **قرارُ نوع الكلام** شبكةً من
`core/decision_net.py` تحت «تعلّمُ الآلة أوّلاً»، وخرجُها واحدٌ من:

 * **سؤال** — يُجاب. ومنه ما ليس في صورة السؤال: «احكيلي عن القطة»، «اشرح الجاذبية» (`طلب_معلومة`) — فيُسمَع
   «شو القطة؟» (`SpeechAct.heard_as`).
 * **أمرٌ يقدر عليه** — فينفّذه: ابحث، نم، فكّر (كلّم نفسك)، ادرس (تعلّم وحدك)، توقّف، قل.
 * **أمرٌ لا يقدر عليه** — «اكتب قصيدة»، «افتح الباب»: يقول بصدقٍ إنه لا يقدر، وما الذي يقدر عليه.
 * **غيره** — درسٌ أو حديثٌ أو تحيةٌ أو حكم: يُسمَع كما كان.

**تولد تحسب ما كانت تحسبه الأنماطُ حرفاً بحرف** — «الولد نام» و«نام الولد» و«تنام؟» ليست أمراً، و«نم يا زبير» و«يلا
كلّم نفسك» أمر (مُثبَتٌ على كل تركيبٍ للإشارات وعلى جمل اختبارات الأنماط القديمة في `tests/test_speech_act.py`) —
وتزيد عليها الطلبَ غيرَ المباشر («هل تقدر تبحث عن الشمس؟» أمرٌ لا سؤال)، وطلبَ المعلومة، والأمرَ الذي لا يقدر عليه.

**وتتعلّم من تصحيح محدِّثه**: «هذا سؤال»، «هذا أمر»، «قصدي ابحث عن…»، «مو أمر» — تقرؤها `correction_of` (قراءةُ
حكم المعلّم كقراءة المدح، لا قرار) فيتعلّم ممرُّ الصيغة، **ويُعاد الكلامُ السابق بنوعه الصحيح في الحال**. وتصحيحٌ
واحدٌ صريح يكفي للجملة بعينها (`CORRECT_LEX_RATE`)، وما تشترك فيه جملٌ (أوّلُ كلمةٍ وثنائياتُ الألفاظ) يعمّ
بتصحيحاتٍ متّفقة لا بواحد — كمن يتعلّم أن «صلّح» أمرٌ من ثلاثِ مرّاتٍ قيلت له بصيغٍ مختلفة.

والإشاراتُ حواسُّ لا قرار: ألفاظٌ في موضعها (أوّلُ الكلام بعد «يلا» و«يا زبير»، وما بعد الفعل). بايثون خالص فوق
numpy: يعمل على أندرويد كما هو.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any, Literal

from .decision_net import DecisionNet, DecisionNetState, Rule, hashed
from .text import QUESTION_WORDS, _detect_question, normalize_arabic, tokenize

# ————— المخارج —————

#: الأوامرُ التي يقدر عليها — بترتيبها في الشروط
ACTIONS: tuple[str, ...] = ("ابحث", "نم", "فكّر", "ادرس", "توقّف")
QUESTION = "سؤال"
SAY = "أمر:قل"
CANNOT = "أمر:لا_أقدر"
OTHER = "غيره"
OUTPUTS: tuple[str, ...] = (QUESTION, *(f"أمر:{a}" for a in ACTIONS), SAY, CANNOT, OTHER)

type Kind = Literal["سؤال", "أمر", "غيره"]

# ————— الإشارات: حواسُّ الشبكة —————

SIGNALS: tuple[str, ...] = (
    "علامة_استفهام",  # «؟» أو «?» في نصّه كما كتبه
    "استفهام",  # سؤالٌ بالعلامة أو بأداةٍ في موضعها (`text._detect_question`)
    "طلب_معلومة",  # «احكيلي عن…»، «اشرح…»، «قلي شو…»
    "طلب",  # «تقدر»، «ممكن»، «بدي» — طلبٌ غيرُ مباشر إن تلاه فعلٌ للمخاطَب
    "نفي",  # «لا تنام»، «ما بدي تبحث»
    "يعمل",  # شيءٌ يعمله الآن في الخلفية (يتعلّم وحده) — فـ«كفى» أمرٌ بالتوقّف لا حديث
    "كفاية",  # «كفى»، «خلاص» وحدها
    *(f"صريح:{a}" for a in ACTIONS),  # فعلُ الأمر أوّلَ الكلام، وما بعده ما يليق به
    *(f"ضمني:{a}" for a in ACTIONS),  # فعلُه للمخاطَب في الجملة: «تبحث»، «تنام»
    "صريح:قل",  # «قل ماما»
    "صريح:لا_أقدر",  # فعلُ أمرٍ معروفٌ لا يقدر عليه: «اكتب»، «افتح»
)

# ————— ما تولد به الشبكة: الأنماطُ القديمة شروطاً بترتيب الأسبقية —————
RULES: tuple[Rule, ...] = (
    # «ابحث عن الشمس؟» كانت بحثاً بالعلامة وبلاها — فتبقى
    (("صريح:ابحث",), (), "أمر:ابحث"),
    # و«نام؟» سؤالٌ لا أمر: علامةُ الاستفهام تنقض الأمرَ اللازم
    *(((f"صريح:{a}",), ("علامة_استفهام",), f"أمر:{a}") for a in ACTIONS[1:]),
    (("كفاية", "يعمل"), ("علامة_استفهام",), "أمر:توقّف"),
    # «هل تقدر تبحث عن الشمس؟» أمرٌ في صورة سؤال — و«ما بدي تنام» ليست أمراً
    *((("طلب", f"ضمني:{a}"), ("نفي",), f"أمر:{a}") for a in ACTIONS),
    (("طلب_معلومة",), (), QUESTION),
    (("صريح:قل",), ("علامة_استفهام",), SAY),
    (("صريح:لا_أقدر",), (), CANNOT),
    (("استفهام",), (), QUESTION),
    ((), (), OTHER),
)

# ————— الألفاظ (مطبَّعة: «أ» ألفٌ، و«ى» ياء، و«ة» هاء) —————

#: ما يسبق الأمرَ ولا يغيّره: «يلا نام»، «يا زبير ابحث عن…»، «لو سمحت كلّم نفسك»
_LEADS = frozenset({"يلا", "يالله", "يلله", "هيا", "روح", "اذهب", "بليز"})
_LEAD_PAIRS = frozenset({("يا", "زبير"), ("لو", "سمحت"), ("من", "فضلك"), ("الله", "يخليك")})
#: وما يلحق الأمرَ اللازم ولا يجعله جملةً أخرى: «نام يا زبير»، «روح نام الآن»
_FILLERS = frozenset({"الان", "هلق", "هلا", "هسه", "شوي", "حبيبي", "بليز", "زبير", "رجاء", "بسرعه"})
_FILLER_PAIRS = _LEAD_PAIRS | {("يا", "حبيبي"), ("يا", "بطل")}

_SEARCH = frozenset({"ابحث", "ابحثلي", "دور", "دورلي", "فتش", "فتشلي", "اقرا"})
_ABOUT = frozenset({"عن", "علي"})  # «على» مطبَّعةً
_SLEEP = frozenset({"نم", "نام", "ارقد"})
_TALK = frozenset({"كلم", "ناقش", "حاور", "حادث"})
_SELF = frozenset({"نفسك", "حالك"})
_ALOUD = frozenset({"عال", "عالي", "مسموع"})
_STUDY = frozenset({"ادرس", "تعلم", "ذاكر"})
_STUDY_REST = frozenset(
    {"وحدك", "لحالك", "بنفسك", "شي", "شيء", "شيئا", "اكثر", "جديد", "من", "ويكيبيديا", "الانترنت", "النت", "الموسوعه"}
)
_STOP = frozenset({"توقف", "وقف", "اوقف", "قف", "بطل"})
_ENOUGH = frozenset({"كفي", "كفايه", "يكفي", "خلاص", "خلص"})
_SAY_VERBS = frozenset({"قل", "قول", "ردد"})
#: «قلي»، «احكيلي»: طلبُ معلومةٍ إن تلاه «عن» أو أداةُ سؤال
_TELL = frozenset(
    {"قلي", "قللي", "قولي", "خبرني", "اخبرني", "احكيلي", "احكي", "حدثني", "كلمني", "علمني", "فهمني", "عرفني"}
)
_TELL_PAIRS = frozenset({("قل", "لي"), ("قول", "لي"), ("احكي", "لي"), ("اخبرني", "عن")})
#: «اشرح الجاذبية»: طلبُ معلومةٍ بمفعولٍ مباشر
_EXPLAIN = frozenset({"اشرح", "اشرحلي", "فسر", "فسرلي", "وضح", "وضحلي"})
#: أفعالُ أمرٍ لا يقدر عليها بعد — وأوّلَ الكلام وحده (فـ«القطة تلعب» ليست «العب»). ولا يُدرَج لفظٌ يكثر اسماً
#: أو ماضياً في أوّل خبر («كل»، «صور»، «سجل»، «قوم»، «رتب»): الخطأُ هنا يُسكت درساً
_CANNOT = frozenset(
    {
        "اكتب", "اكتبلي", "ارسم", "ارسملي", "احسب", "احسبلي", "اطبخ", "اطبخلي", "العب", "اتصل", "افتح", "سكر",
        "اغلق", "اقفل", "شغل", "شغللي", "طفي", "ترجم", "ترجملي", "غني", "غنيلي", "ارقص", "امش", "امشي", "تعال",
        "هات", "جيب", "جيبلي", "اعطني", "اعطيني", "عطني", "عطيني", "ساعدني", "ذكرني", "صحيني", "ارسل", "ابعت",
        "ابعث", "اشتري", "اشترلي", "نظف", "اشرب", "اقعد", "اجلس", "اركض", "انزل", "حط", "شيل", "امسح", "احذف",
        "صلح", "اصلح", "صلحلي",
    }
)  # fmt: skip
_ABLE = frozenset(
    {
        "تقدر", "بتقدر", "تستطيع", "ممكن", "يمكنك", "بامكانك", "باستطاعتك", "فيك", "اريدك", "بدي", "ابيك",
        "ابغاك", "ودي", "اتمني", "ياريت", "ارجو", "ارجوك", "سمحت",
    }
)  # fmt: skip
_NEGATION = frozenset({"لا", "ما", "مو", "مش", "ليس", "لست", "لم", "لن", "بلاش", "مابدي"})
#: فعلُ كلِّ أمرٍ للمخاطَب: «هل تقدر **تبحث**…»
_YOU_DO: dict[str, frozenset[str]] = {
    "ابحث": frozenset({"تبحث", "بتبحث", "تبحثلي", "تدور", "بتدور", "تدورلي", "تفتش", "بتفتش", "تقرا", "بتقرا"}),
    "نم": frozenset({"تنام", "بتنام", "ترقد", "تنم"}),
    "فكّر": frozenset(),  # فعلُه لا يكفي وحده: «تكلّم نفسك» — انظر `_you_reflect`
    "ادرس": frozenset({"تدرس", "بتدرس", "تتعلم", "بتتعلم", "تذاكر"}),
    "توقّف": frozenset({"توقف", "تتوقف", "بتوقف", "تبطل"}),
}
_YOU_TALK = frozenset({"تكلم", "بتكلم", "تناقش", "بتناقش", "تحاور", "بتحاور"})
_YOU_THINK = frozenset({"تفكر", "بتفكر"})

_EDGE_PUNCT = "؟?!.،,؛;:«»\"'()-—…"

#: خاناتُ ممرّ الصيغة
LEXICAL_DIM = 1024
#: خطوةُ الممرّ من تصحيحٍ صريح («هذا سؤال»): تُقسَم على خانات الجملة فتُنقص فرقَ `GAIN` نحو ١٢ — فتصحيحٌ واحدٌ
#: يكفي للجملة بعينها، وما تشترك فيه جملٌ (خانةٌ من عدّة) يعمّ بتصحيحاتٍ متّفقة لا بواحد
CORRECT_LEX_RATE = 6.0
#: ومعدّلُ طبقة الخرج — صغيرٌ بقصد: مثالٌ واحد لا يقلب قاعدةً عامّة
OUT_RATE = 0.02
#: التصحيحُ يخصّ آخرَ ما قيل في هذه المدّة — بعدها لا يُعرَف على أيّ كلامٍ يقع
CORRECTION_WINDOW_MS = 10 * 60 * 1000.0


# ————— قراءةُ الكلام —————


@dataclass(frozen=True, slots=True)
class _Word:
    norm: str
    surface: str


def _words(text: str) -> list[_Word]:
    out: list[_Word] = []
    for raw in text.split():
        surface = raw.strip(_EDGE_PUNCT)
        norm = normalize_arabic(surface).strip(_EDGE_PUNCT)
        if norm:
            out.append(_Word(norm, surface))
    return out


def _skip_leads(words: Sequence[_Word]) -> int:
    i = 0
    while i < len(words):
        if words[i].norm in _LEADS:
            i += 1
        elif i + 1 < len(words) and (words[i].norm, words[i + 1].norm) in _LEAD_PAIRS:
            i += 2
        else:
            break
    return i


def _only_fillers(words: Sequence[_Word], extra: frozenset[str] = frozenset()) -> bool:
    i = 0
    while i < len(words):
        if words[i].norm in _FILLERS or words[i].norm in extra:
            i += 1
        elif i + 1 < len(words) and (words[i].norm, words[i + 1].norm) in _FILLER_PAIRS:
            i += 2
        else:
            return False
    return True


def _after_about(words: Sequence[_Word]) -> str:
    """ما بعد «عن»/«على»: موضوعُ البحث أو السؤال، بصورته كما كُتبت."""
    for i, word in enumerate(words):
        if word.norm in _ABOUT and i + 1 < len(words):
            return " ".join(w.surface for w in words[i + 1 :])
    return ""


def _you_reflect(words: Sequence[_Word]) -> bool:
    return any(
        (a.norm in _YOU_TALK and b.norm in _SELF) or (a.norm in _YOU_THINK and b.norm == "بصوت")
        for a, b in pairwise(words)
    )


@dataclass(frozen=True, slots=True)
class _Reading:
    """ما رصدته الحواسّ في جملة: الإشاراتُ، وموضوعُها، وأيُّ أمرٍ يلوح فيها."""

    signals: dict[str, bool]
    #: ما يُبحث عنه أو يُسأل عنه أو يُقال — بصورته كما كُتب
    topic: str
    #: الأمرُ الذي يلوح فيها وإن لم تكتمل شروطُه («ابحث الشمس» بلا «عن»): به يُفهَم «نفّذ» بعدها
    hint: str | None
    #: الجملةُ سؤالاً لمن يجيب (`Zubair.hear`) إن كانت سؤالاً في غير صورته
    as_question: str
    #: أوّلُ كلمةٍ بعد «يلا» ونحوها — خانةٌ في ممرّ الصيغة تعمّ جملاً تبدأ بها
    first: str


def read(text: str, *, working: bool = False) -> _Reading:
    words = _words(text)
    tokens = tokenize(text)
    start = _skip_leads(words)
    body = words[start:]
    head = body[0].norm if body else ""
    rest = body[1:]
    rest_norms = [w.norm for w in rest]
    marked = "؟" in text or "?" in text
    asks = _detect_question(normalize_arabic(text), tokens)

    explicit = dict.fromkeys(ACTIONS, False)
    explicit["ابحث"] = head in _SEARCH and len(rest) >= 2 and rest[0].norm in _ABOUT
    explicit["نم"] = head in _SLEEP and _only_fillers(rest)
    explicit["فكّر"] = (head in _TALK and bool(rest) and rest[0].norm in _SELF and _only_fillers(rest[1:])) or (
        head == "فكر" and len(rest) >= 2 and rest[0].norm == "بصوت" and rest[1].norm in _ALOUD and _only_fillers(rest[2:])
    )
    explicit["ادرس"] = head in _STUDY and _only_fillers(rest, _STUDY_REST)
    explicit["توقّف"] = head in _STOP and _only_fillers(rest)
    enough = bool(body) and _only_fillers(body, _ENOUGH) and any(w.norm in _ENOUGH for w in body)

    tell_pair = len(body) >= 2 and (head, body[1].norm) in _TELL_PAIRS
    tell_rest = body[2:] if tell_pair else rest
    tells = (head in _TELL or tell_pair) and bool(tell_rest)
    asks_in_rest = next((i for i, w in enumerate(tell_rest) if w.norm in QUESTION_WORDS), -1)
    about = _after_about(tell_rest)
    info = (tells and (asks_in_rest >= 0 or bool(about))) or (head in _EXPLAIN and bool(rest))
    says = head in _SAY_VERBS and bool(rest) and not tell_pair and not any(n in QUESTION_WORDS for n in rest_norms)

    norms = [w.norm for w in words]
    implicit = {a: any(n in forms for n in norms) for a, forms in _YOU_DO.items()}
    implicit["فكّر"] = _you_reflect(words)

    signals = {
        "علامة_استفهام": marked,
        "استفهام": asks,
        "طلب_معلومة": info,
        "طلب": any(n in _ABLE for n in norms),
        "نفي": any(n in _NEGATION for n in norms),
        "يعمل": working,
        "كفاية": enough,
        **{f"صريح:{a}": explicit[a] for a in ACTIONS},
        **{f"ضمني:{a}": implicit[a] for a in ACTIONS},
        "صريح:قل": says,
        "صريح:لا_أقدر": head in _CANNOT,
    }

    hint = next((a for a in ACTIONS if explicit[a] or implicit[a]), None)
    if hint is None:
        hint = next(
            (a for a, forms in (("ابحث", _SEARCH), ("نم", _SLEEP), ("فكّر", _TALK), ("ادرس", _STUDY), ("توقّف", _STOP)) if head in forms),
            None,
        )
    if info:
        topic = (
            " ".join(w.surface for w in tell_rest[asks_in_rest + 1 :])
            if asks_in_rest >= 0
            else about or " ".join(w.surface for w in rest)
        )
    else:
        topic = _after_about(words[start:]) or " ".join(w.surface for w in rest)

    if info and asks_in_rest >= 0:
        as_question = " ".join(w.surface for w in tell_rest[asks_in_rest:]) + "؟"
    elif info and topic:
        as_question = f"شو {topic}؟"
    elif asks:
        as_question = text
    else:
        as_question = text.rstrip().rstrip(_EDGE_PUNCT) + "؟"
    return _Reading(signals, topic.strip(), hint, as_question, head)


def phrase_features(tokens: Sequence[str], first: str) -> tuple[int, ...]:
    """خاناتُ ممرّ الصيغة: الجملةُ كاملةً، وكلُّ لفظين متجاورين، وأوّلُ كلمةٍ بعد «يلا» ونحوها."""
    words = [t for t in tokens if t]
    if not words:
        return ()
    keys = ["ص:" + " ".join(words), *(f"ث:{a} {b}" for a, b in pairwise(words))]
    if first:
        keys.append("أ:" + first)
    return hashed(keys, LEXICAL_DIM)


# ————— القرار —————


@dataclass(frozen=True, slots=True)
class SpeechAct:
    """ما قرّره في جملة، ومعه ما يلزم لينفّذ ويتعلّم."""

    act: str
    confidence: float
    #: ما تقوله الشروطُ وحدها — إن خالفه `act` فهذا ما تعلّمه
    prior: str
    signals: tuple[float, ...]
    phrase: tuple[int, ...]
    said: str
    topic: str
    hint: str | None
    #: ما يُسمَع إن كان سؤالاً (`heard_as`)
    as_question: str
    at: float = 0.0

    @property
    def kind(self) -> Kind:
        if self.act == QUESTION:
            return "سؤال"
        return "أمر" if self.act.startswith("أمر:") else "غيره"

    @property
    def action(self) -> str | None:
        """الأمرُ بلا «أمر:» — «ابحث»، «نم»، …، «قل»، «لا_أقدر» — أو None لغير الأمر."""
        return self.act.removeprefix("أمر:") if self.kind == "أمر" else None

    @property
    def learned(self) -> bool:
        return self.act != self.prior

    @property
    def heard_as(self) -> str:
        """ما يُسمَع: السؤالُ في صورة السؤال (فـ«احكيلي عن القطة» تُسمَع «شو القطة؟»)، وغيرُه كما قيل."""
        return self.as_question if self.act == QUESTION else self.said

    @property
    def note(self) -> str:
        """سطرُ الأثر: ماذا فهم، وبأيّ ثقة، وأمن الشروط أم ممّا تعلّمه."""
        what = {"سؤال": "سؤال", "غيره": "كلامٌ لا سؤالَ فيه ولا أمر"}.get(
            self.kind, "أمرٌ لا أقدر عليه" if self.action == "لا_أقدر" else f"أمر: {self.action}"
        )
        how = "ممّا تعلّمتُه" if self.learned else "من شكل الكلام"
        return f"فهمتُه {what} ({round(self.confidence * 100)}٪، {how})"


@dataclass(frozen=True, slots=True)
class Correction:
    """تصحيحُ محدِّثه لنوع كلامه السابق، وما يُعاد به."""

    previous: SpeechAct
    target: str
    #: أتعلّم منه شيئاً (كان قد فهمه على غير ذلك)
    changed: bool
    #: الكلامُ السابق بنوعه الصحيح — يُنفَّذ أو يُجاب
    redo: SpeechAct


# ————— قراءةُ التصحيح: حكمُ المعلّم لا قرار —————

_CORRECT_QUESTION = frozenset(
    {
        "هذا سؤال", "هاد سؤال", "هادا سؤال", "كان سؤال", "هذا كان سؤال", "قصدي سؤال", "كان قصدي سؤال",
        "هذا استفسار", "انا اسال", "انا بسال", "انا اسالك", "انا بسالك", "بسالك", "عم اسالك", "انا عم اسالك",
        "كنت اسالك", "كنت بسالك", "سالتك", "انا سالتك", "هذا سؤال مو امر", "هذا سؤال مو درس", "سؤال مو امر",
        "سؤال مو درس", "هذا سؤال مش امر", "هذا سؤال وليس امرا",
    }
)  # fmt: skip
_CORRECT_COMMAND = frozenset(
    {
        "هذا امر", "هاد امر", "كان امر", "هذا كان امر", "هذا امر مو سؤال", "امر مو سؤال", "هذا امر مو درس",
        "نفذ", "نفذها", "نفذه", "نفذ الامر", "سويها", "سوها", "اعملها", "اعمله", "افعلها", "افعله", "هذا طلب",
        "طلبت منك", "انا طلبت منك", "امرتك", "انا امرتك", "قصدي نفذ", "هذا امر وليس سؤالا",
    }
)  # fmt: skip
_CORRECT_OTHER = frozenset(
    {
        "هذا مو امر", "مو امر", "مش امر", "هذا مش امر", "ما امرتك", "ما طلبت شي", "ما طلبت منك شي",
        "ما طلبت منك شيء", "ما طلبت شيء", "كنت احكي", "كنت بحكي", "هذا درس", "هاد درس", "هذا مو سؤال",
        "مو سؤال", "مش سؤال", "هذا مش سؤال", "ما سالتك", "ما سالتك شي", "كنت اعلمك", "هذا ليس امرا",
        "هذا ليس سؤالا",
    }
)  # fmt: skip
_MEANT = frozenset({"قصدي", "اقصد", "كان قصدي"})
_STRIP_HEAD = frozenset({"لا", "بابا", "زبير"})


def correction_of(text: str) -> tuple[str, str] | None:
    """أهذا الكلامُ تصحيحٌ لنوع ما قبله؟ يعيد (الخرجَ الصحيح أو «أمر» مجملاً، ونصَّ الأمر إن سمّاه) أو None.

    بألفاظٍ تامّةٍ قصيرة لا بكلمةٍ فيها: «هذا سؤال حلو» مدحٌ لسؤاله لا تصحيح.
    """
    words = [w.norm for w in _words(text)]
    while words and words[0] in _STRIP_HEAD:
        words = words[1:]
    if words[:2] == ["يا", "زبير"]:
        words = words[2:]
    if words[-2:] == ["يا", "زبير"]:
        words = words[:-2]
    phrase = " ".join(words)
    if phrase in _CORRECT_QUESTION:
        return QUESTION, ""
    if phrase in _CORRECT_OTHER:
        return OTHER, ""
    if phrase in _CORRECT_COMMAND:
        return "أمر", ""
    # «قصدي ابحث عن القمر»، «قصدي نام»: ما بعد «قصدي» أمرٌ تعرفه الشروط
    for lead in ("كان قصدي", "قصدي", "اقصد"):
        if phrase.startswith(lead + " "):
            meant = " ".join(text.split()[len(lead.split()) :])
            reading = read(meant)
            if reading.hint is not None or reading.signals["صريح:لا_أقدر"] or reading.signals["صريح:قل"]:
                return "أمر", meant
            return None
    return None


class SpeechActs:
    """شبكةُ نوع الكلام، وآخرُ ما قرّرته (ليُصحَّح)."""

    __slots__ = ("last", "net")

    def __init__(self) -> None:
        self.net = DecisionNet(SIGNALS, RULES, OUTPUTS, lexical_dim=LEXICAL_DIM)
        self.last: SpeechAct | None = None

    def decide(self, text: str, *, working: bool = False, at: float = 0.0) -> SpeechAct:
        reading = read(text, working=working)
        signals = tuple(1.0 if reading.signals[name] else 0.0 for name in SIGNALS)
        phrase = phrase_features(tokenize(text), reading.first)
        act, confidence, prior = self.net.decide(signals, phrase)
        return SpeechAct(
            act=act,
            confidence=confidence,
            prior=prior,
            signals=signals,
            phrase=phrase,
            said=text,
            topic=reading.topic,
            hint=reading.hint,
            as_question=reading.as_question,
            at=at,
        )

    def heard(self, text: str, *, working: bool = False, at: float) -> SpeechAct:
        """يقرّر ويتذكّر: هذا ما يقع عليه التصحيحُ التالي."""
        self.last = self.decide(text, working=working, at=at)
        return self.last

    def correct(self, text: str, *, at: float) -> Correction | None:
        """إن كان `text` تصحيحاً لنوع آخر ما قيل: يتعلّم منه ويعيد ما يُعاد به. وإلا None ولا يمسّ شيئاً."""
        previous = self.last
        parsed = correction_of(text)
        if parsed is None or previous is None or not math.isfinite(at) or at - previous.at > CORRECTION_WINDOW_MS:
            return None
        target, meant = parsed
        topic = previous.topic
        if target == "أمر":
            named = self.decide(meant) if meant else None
            if named is not None and named.kind == "أمر":
                target, topic = named.act, named.topic or previous.topic
            elif previous.kind == "أمر":
                target = previous.act
            else:
                target = f"أمر:{previous.hint}" if previous.hint is not None else CANNOT
        changed = target != previous.act
        if changed:
            self.net.learn(previous.signals, previous.phrase, target, lex_rate=CORRECT_LEX_RATE, out_rate=OUT_RATE)
        self.last = None  # تصحيحٌ واحدٌ لكلامٍ واحد: «هذا سؤال» ثانيةً لا تُعلّمه مرّتين
        redo = replace(previous, act=target, topic=topic)
        return Correction(previous=previous, target=target, changed=changed, redo=redo)

    @property
    def lessons(self) -> int:
        return self.net.lessons

    def learned_phrases(self) -> int:
        return self.net.learned_phrases()

    def save(self) -> DecisionNetState:
        return self.net.save()

    def load(self, state: Any) -> None:
        self.net.load(state)


#: توقيعُ البنية — للاختبار
SIGNATURE = SpeechActs().net.signature
