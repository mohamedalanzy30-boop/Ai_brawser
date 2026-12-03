"""————— منطقة بروكا: الكلام —————

آخر فص في المسار وأول ما يراه الأب. غيره يفكّر، وهذا ينطق.

وكان فيه سُلّم أطوار: الوليد يُثغثغ، والطفل يقول كلمتين، واليافع يُركّب. وقد حُذف
بطلب الأب، ومعه الثغثغة كلُّها. والحذف صوابٌ لا تنازل: السُّلّم كان يقصّ جواباً
يعرفه لأن «مرحلته» لا تسمح، ويُنطقه ثغثغةً وهو يملك الكلمة. فبقي لسانٌ واحد: يقول
ما يعرف كما يعرفه، ويسكت عمّا لا يعرف.

ويتعلّم لهجة أبيه: القوالب المدمجة نقطة بدء لا سقفاً. بعد شواهد كافية من كلام
الأب يقدّم ما تعلّمه على ما وُلد به.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict

from ..core.ownership import ASKS_KNOWLEDGE, Request, void_answer
from ..core.phrasing import Phrasing
from ..core.tensor import Rng
from ..core.text import COMPOUND_JOINER, WORD_RUN, normalize_arabic
from ..core.types import MAX_SENTENCE_WORDS, Fact, Interoception, OutputKind, Strategy
from .syntax import FATHER_NAME_KEY, SELF_NAME_KEY, agree_with, is_adjective, subject_pronoun

#: مفتاحا الاسمين يُخزَّنان كما قالهما الأب، ويُقالان مقلوبَين: ما قاله «اسمي»
#: يقوله ابنه «اسمك». والقائمةُ هنا لأن القلب شأنُ اللسان لا شأنُ الخزانة.
SPEAKER_FLIP: dict[str, str] = {FATHER_NAME_KEY: SELF_NAME_KEY, SELF_NAME_KEY: FATHER_NAME_KEY}

if TYPE_CHECKING:
    from ..core.text import Lexicon, Percept
    from .hippocampus import Recall
    from .parietal import Ambiguity, Generalization
    from .syntax import Gender, PartOfSpeech
    from .temporal import Understanding

#: قسمُ الكلمة كما يلزم للسؤال. والصفة زائدة على أقسام الصرف الثلاثة لأنها اسمٌ في
#: الإعراب وتُسأل سؤالاً آخر: «شو صغيرة؟» لحن، و«شو قطة؟» صواب.
type AskForm = PartOfSpeech | str


@dataclass(slots=True)
class SpeechRequest:
    strategy: Strategy
    percept: Percept
    understanding: Understanding
    recall: Recall
    fact: Fact | None
    generalized: Generalization | None
    intero: Interoception
    unknown_words: Sequence[str]
    asked_before: Sequence[str]
    lexicon: Lexicon
    self_name: str
    rng: Rng
    #: كلمات المعنى في جملة الأب — بها يُسأل، فأدواتُ السؤال ليست أشياءً يُسأل عنها
    content_words: Sequence[str] | None = None
    #: قسمُ كل كلمة في جملة الأب: اسمٌ أم فعل أم صفة. بلاه يُصاغ سؤالٌ ملحون
    word_forms: Mapping[str, AskForm] | None = None
    #: موضوع الحوار الآن — عنه يسأل، لا عن كلمةٍ معلّقة في الفراغ
    topic: str | None = None
    #: جنس كل كلمة، وجنس الموضوع — بهما تُتجنَّب صيغةٌ لا تُطابق
    word_genders: Mapping[str, Gender] | None = None
    topic_gender: Gender | None = None
    #: أخٌ في الجنس لموضوع الحوار — به يسأل سؤال القاعدة: «والكلب كمان حيوان؟»
    akin: Fact | None = None
    #: تعادلٌ بين مرشَّحين للتعميم — به يسأل «تقصد الفيل ولا القطة؟» بدل أن
    #: يُخمِّن أحدَهما أو يسأل عن كلمةٍ أخرى لا صلة لها بما سأل عنه الأب
    ambiguity: Ambiguity | None = None
    # ————— جدول الملكية —————
    #: نوع الطلب كما استخرجه النحو: به يُقرّ بلسان الطلب، وبه يُعرَف المالك
    request: Request | None = None
    #: مفعولُ الفعل المحفوظ: «الكلب يحب» + «العظم» (طلب «فعل» وحده)
    complement: str | None = None
    #: وجوابُه عمّا يعرفه عن نفسه — مالكُ «ذات»، من أرقامه لا من خزانة
    self_report_ar: str | None = None
    #: أإقرارٌ بالجهل هذا الجواب لا معلومة؟ فيُقال إقراراً
    self_admits: bool = False
    #: أعاد المالكُ فارغاً؟ عندها يُقال الإقرار وحده ولا يُلحَق به شيء
    owner_void: bool = False
    #: خفّضت المراجعةُ الدعوى إلى ظنّ: تُقال بلهجة الظنّ لا بلهجة اليقين
    hedge: bool = False
    #: ردٌّ اجتماعيّ من مسار المحادثة (`core/conversation.py`) إن كانت الجملةُ فاتحةً يعرفها الناس
    social_reply: str | None = None


@dataclass(slots=True)
class Speech:
    text: str
    kind: OutputKind
    #: الكلمة التي سأل عنها — يُسجّلها الجبهي فلا يعيد السؤال نفسه
    about: str | None


class BrocaState(TypedDict):
    shami: int
    fusha: int
    gulf: int
    egypt: int
    #: سياسةُ اختيار الصيغة وما تعلّمته (`core/phrasing.py`) — ودماغٌ حُفظ قبلها يبدأ بها متساوية
    phrasing: NotRequired[dict[str, Any]]


# ————— شواهد اللهجة —————
SHAMI_MARKERS: tuple[str, ...] = (
    "شو", "هيك", "منيح", "كيفك", "ليش", "هلق", "كتير", "بدي", "مو", "شلون",
    "هاد", "هاي", "لك", "يلا",
)
FUSHA_MARKERS: tuple[str, ...] = (
    "ماذا", "هكذا", "جيد", "كيف", "لماذا", "الآن", "كثيرا", "اريد", "ليس",
    "هذا", "هذه", "نعم",
)

#: شواهدُ خليجية — للتعرّف لا للنطق: زبير لا يتكلّم إلا شامياً أو فصحى (انظر
#: `_is_shami`)، فهذه تُحصى وتُعرَض بلسانها الصحيح (`dialect_ar`) بدل أن تضيع
#: بلا عدّاد فتُقرأ «لم يتبيّن بعد» أبداً عن أبٍ يكتب خليجياً محضاً.
GULF_MARKERS: tuple[str, ...] = (
    "وش", "زين", "ابغى", "وايد", "الحين", "شخبارك", "خوش", "يبيلي",
)
#: شواهدُ مصرية — لنفس العلّة والحدّ بالضبط.
EGYPTIAN_MARKERS: tuple[str, ...] = (
    "ازيك", "عايز", "عايزة", "كده", "النهارده", "خالص", "بتاع", "علشان",
)

#: الشواهدُ الأربعُ مطبَّعةً كما تُطبَّع كلمةُ الأب في `learn_style` («ابغى» ← «ابغي»، «الآن» ← «الان») ← لهجتُها.
#: والأسبقُ في الترتيب يغلب إن تكرّرت كلمةٌ في قائمتين، كما كان ترتيبُ الفحص قبلها.
_MARKERS_NORMALIZED: dict[str, str] = {}
for _dialect, _markers in (
    ("shami", SHAMI_MARKERS), ("fusha", FUSHA_MARKERS), ("gulf", GULF_MARKERS), ("egypt", EGYPTIAN_MARKERS),
):
    for _marker in _markers:
        _MARKERS_NORMALIZED.setdefault(normalize_arabic(_marker), _dialect)
del _dialect, _markers, _marker

#: أدنى عدد شواهد قبل أن يُقدّم لهجة على أخرى. أقلّ من ذلك تخمين لا تعلّم.
DIALECT_MIN = 3

_WHITESPACE = re.compile(r"\s+")
_TRAILING_PUNCT = re.compile(r"[،؛:,\-–—]+$")
_EDGE_PUNCT = re.compile(r"^[،؛:,\-–—]+|[،؛:,\-–—]+$")

#: كلماتُ وصلٍ لا تصلح آخر جملةٍ مقصوصة
_DANGLING: frozenset[str] = frozenset(
    {"و", "ثم", "بدي", "اريد", "أريد", "أن", "ان", "مثل", "في", "من", "على"}
)


def _same_thing(a: str, b: str | None) -> bool:
    """أهما الشيء نفسه؟ تُنزع أداة التعريف من الطرفين ثم يُقارَن ما بقي."""
    if not b:
        return False

    def bare(word: str) -> str:
        return word[2:] if len(word) >= 5 and word.startswith("ال") else word

    return bare(a) == bare(b)


def _strip_edge_punctuation(word: str) -> str:
    return _EDGE_PUNCT.sub("", word)


def _limit_words(text: str, max_words: int) -> str:
    words = [w for w in _WHITESPACE.split(text.strip()) if w]
    if len(words) <= max_words:
        return " ".join(words)
    # القصّ يقطع الجملة في وسطها فتبقى فاصلة أو واو معلّقة («ما بعرف،» و«علّمني،
    # بدي»)، وهي أظهر ما يجعل كلامه يبدو معطوباً لا طفولياً. فتُحذف علامات الوصل
    # من آخر المقصوص، وتُحذف كلمة الوصل الأخيرة إن كانت حرفاً معلّقاً.
    kept = words[:max_words]
    while len(kept) > 1 and _strip_edge_punctuation(kept[-1]) in _DANGLING:
        kept = kept[:-1]
    cut = _TRAILING_PUNCT.sub("", " ".join(kept)).strip()
    if not cut:
        cut = " ".join(words[:max_words])
    # لو كانت جملة استفهام فالعلامة تُنقل: سؤال بلا علامة يصير خبراً
    if text.strip().endswith("؟") and not cut.endswith("؟"):
        return f"{cut}؟"
    return cut


def _int_or(value: Any, fallback: int) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, int(value))
    return fallback


class Broca:
    name = "broca"
    ar = "منطقة بروكا"
    role = "يصوغ جملته العربية، ويتعلّم أسلوبك ولهجتك فيصير كلامه كلامك"

    __slots__ = ("_context", "_egypt", "_fusha", "_gulf", "_shami", "phrasing")

    # بروكا لا تملك عشوائية خاصة بها بقصد: تستلمها في كل طلب من الدماغ (req.rng)
    # كي يبقى كلام زبير قابلاً للإعادة بنفس البذرة — وهو شرط إثبات تعلّمه في
    # الاختبارات. فصٌّ يخفي مولّده العشوائي داخله لا يمكن اختبار كلامه.

    def __init__(self) -> None:
        self._shami = 0
        self._fusha = 0
        self._gulf = 0
        self._egypt = 0
        #: أيَّ صيغةٍ يقول من أخوات الجواب الواحد: سياسةٌ تتعلّم من حكم محدِّثه (`core/phrasing.py`) — وكان اختياراً متساوياً
        self.phrasing = Phrasing()
        #: سياقُ الكلام الحاضر (الأسلوب|الطلب): لكلٍّ منه ما يتعلّمه من الصيغ
        self._context = ""

    @property
    def _is_shami(self) -> bool:
        """أيّهما لهجته الآن: الشامية أم الفصحى — بحسب ما سمع من أبيه.

        وزبير لا ينطق إلا بهاتين، فالخليجيةُ والمصريةُ هنا تُحسَبان مع الشامية
        لا وحدهما: كلاهما عاميّة كالشامية، وأقرب سجلّاً إليها من الفصحى — أبٌ
        يكتب خليجياً محضاً يستحقّ رداً عامياً لا فصيحاً بلا داع، ولو لم يكن
        عامياً زبير بلهجته هو. أما **أيّ** لهجةٍ قالها فتُعرَض بصدقٍ في
        `dialect_ar` وحدها، منفصلةً عن قرار النطق.
        """
        colloquial = self._shami + self._gulf + self._egypt
        if colloquial + self._fusha < DIALECT_MIN:
            # البدء بالفصحى: أساسُه فصيح (2026-09-24). وكان يبدأ بالشامية لأن «الأب سوري» — ثم يتبع
            # لسانَ محدّثه بعد أن يسمع منه ما يكفي، كما كان.
            return False
        return colloquial >= self._fusha

    def _pick(self, options: Sequence[str], rng: Rng) -> str:
        """صيغةٌ من أخواتها: تختارها سياسةُ الصيغة — بالمولّد نفسه متساويةً ما لم تتعلّم (`core/phrasing.py`)."""
        return self.phrasing.pick(self._context, options, rng)

    def speak(self, req: SpeechRequest) -> Speech:
        self._context = f"{req.strategy}|{req.request or '-'}"
        self.phrasing.last = None
        speech = self._compose(req)
        # حدُّ وضوحٍ لا حدُّ طور: ما تجاوزه يُقرأ ثرثرة. وما خرج فارغاً يُقال
        # إقراراً بالجهل لا ثغثغةً — من لا يملك ما يقوله يقول ذلك.
        trimmed = _limit_words(speech.text, MAX_SENTENCE_WORDS)
        body = trimmed or self._admit(req).text
        return Speech(
            text=self._hedged(body, req),
            kind=speech.kind,
            about=speech.about,
        )

    def _hedged(self, text: str, req: SpeechRequest) -> str:
        """لهجةُ الظنّ حين تُخفّض المراجعةُ الدعوى.

        وهذا ثمنُ ألّا تكون ثقةُ زبير احتمالاً معايَراً: من لا يملك رقماً يصحّ أن
        يُبنى عليه لا يجوز أن يتكلّم بلهجة اليقين إلا في أعلى الرتب. فالرتبة
        «راجح» تُقال «أتوقّع…» — والفرق بينها وبين الجزم يقرؤه الأب في اللفظ. (وكانت «بظنّي» حتى طلب صاحبُ
        المشروع 2026-09-24: «أتوقّع مو بظنّي».)
        """
        if not req.hedge or not text or req.request == "تصديق":
            # والتصديقُ صيغ ظنَّه في `_compose` نفسِها
            return text
        prefix = "أتوقّع" if self._is_shami else "أتوقّع أنّ"
        return f"{prefix} {text}"

    # ————— ولا لونَ شعورٍ يُلحَق بكلامه (2026-10-18، مبدأ «لا تمثيل، فقط آليات») —————
    #
    # كان هنا `_tint`: يُلحق بأكثر أجوبته «و{الشعور} عندي {٪} على حسب أرقامي» أو «آسف» حين يغلب شعورٌ عتبتَه —
    # قالبٌ يُملأ بالحالة، وهو ما يمنعه المبدأ. فحُذف، ويظهر أثرُ مشاعره سلوكاً لا كلاماً: حرارةُ اختيار الاستراتيجية
    # (`temperature_shift`)، وما يُحفَر في ذاكرته (`imprint`)، وما يبادر به.

    @property
    def speaks_shami(self) -> bool:
        """أشاميٌّ لسانه الآن؟ يقرؤه فص المشاعر ليختار عبارة شعوره بلهجة أبيه."""
        return self._is_shami

    def _compose(self, req: SpeechRequest) -> Speech:
        # المالك يتكلّم أولاً: سُئل عن نفسه — ما يعرف ومن علّمه وما يجهل — فالجزيرة تُجيب من أرقام معرفته لا الجُداري.
        # وهذا قبل الاستراتيجية لا بعدها — الاستراتيجية تختار **كيف** يتكلّم، والملكية تقرّر **من** يتكلّم. وسؤالُ حاله
        # («كيفك؟») وشعوره («هل انت حزين؟»)، وقولُ أبيه شعورَه، لا جوابَ مكتوباً لها: يقول مالكُها فراغَه (`ownership`).
        if req.request == "ذات" and req.self_report_ar:
            return Speech(req.self_report_ar, "admission" if req.self_admits else "answer", None)
        # وقولُ أبيه شعورَه تلقٍّ لا سؤال: يُقال فراغُ مالكه («سمعتك») — لا إقرارٌ بجهلٍ عامّ («هاد ما بعرفه، حكيلي عنه»)
        if req.request == "مشاعر":
            return Speech(void_answer("مشاعر", shami=self._is_shami), "acknowledge", None)
        # ————— واسمُه ليس معرفةً تُعلَّم —————
        #
        # به سُمّي، ويقوله في تحيّته، ويُنادى به. فمن سُئل «مين إنت؟» قبل أن
        # يُعلّمه أبوه اسمَه يجيب — ولا يُقرّ بجهلٍ باسم نفسه. وإن علّمه أبوه
        # اسماً فذاك أولى، وهو الذي يخرج من الذاكرة أعلاه.
        if req.topic == SELF_NAME_KEY and req.fact is None and req.self_name:
            return Speech(f"أنا {req.self_name}", "answer", SELF_NAME_KEY)
        # ومن سُئل عن اسم أبيه ولم يُعلَّمه يقرّ بجهل **الاسم** لا بجهلٍ عامّ («لا أعرف ما هذا»): حالٌ معرفية يسندها غيابُ الحقيقة
        if req.topic == FATHER_NAME_KEY and req.fact is None and req.request in ("جنس", "شخص"):
            return Speech("ما بعرف اسمك" if self._is_shami else "لا أعرف اسمك", "admission", None)
        # والملتبس جوابه سؤالٌ يستوضح. ولا يُرجَّح بين تأويلاته: هي قراءاتٌ لجملةٍ
        # واحدة، وأبوه وحده يعرف أيّها أراد — فسؤالُه أصدق من ترجيحٍ بينها.
        if req.request == "مُلتبس":
            return self._clarify(req)
        # ومسارُ المحادثة: فاتحةٌ اجتماعية لها ردٌّ يعرفه الناس — «صباح الخير» ← «صباح النور» — يُقال
        # هو لا قالبٌ عشوائي، ولا «فهمت» على «شكراً». والتحيةُ تبقى تحيةً والتلقّي تلقّياً في نوعها.
        if req.social_reply and req.strategy in ("GREET_BACK", "ACKNOWLEDGE"):
            kind: OutputKind = "greeting" if req.strategy == "GREET_BACK" else "acknowledge"
            return Speech(req.social_reply, kind, None)
        match req.strategy:
            case "ASK_QUESTION":
                return self._ask(req)
            case "ANSWER_MEMORY":
                return self._answer_from_memory(req)
            case "ANSWER_GENERAL":
                return self._answer_by_generalizing(req)
            case "ACKNOWLEDGE":
                return self._acknowledge(req)
            case "GREET_BACK":
                return self._greet(req)
            case _:
                return self._admit(req)

    # ————— السؤال —————
    #
    # كانت أسئلته تُبنى بقالبٍ واحد يُحشى فيه أيُّ لفظٍ كان، فخرجت ملحونةً وغريبة:
    # «علّمني أكثر عن بيطير»، و«علّمني أكثر عن ضخم» — و«عن» لا يدخل على فعلٍ ولا
    # على صفةٍ مفردة في العربية. ولا يُصلحه تحسينُ القالب: الخلل أن القالب لا
    # يعرف **قسم الكلمة** ولا **موضوع الحوار**.
    #
    # والسؤال هنا يُبنى على ثلاثة:
    #
    #   ١) قسمُ ما يجهله: الاسم يُسأل عنه بـ«شو»، والصفةُ بـ«شو يعني» و«مين
    #      كمان»، والفعلُ بـ«ليش» و«كيف». وسؤالُ صفةٍ بـ«شو» لحنٌ لا طفولة.
    #   ٢) موضوعُ الحوار: «ليش القطة صغيرة؟» لا «ليش صغيرة؟». الطفل يسأل عن الشيء
    #      الذي بين يديه لا عن لفظٍ معلّق.
    #   ٣) ما يعرفه أصلاً: «القطة حيوان… والكلب كمان حيوان؟» — وهذا أصدق ما
    #      يسأله طفل، لأنه امتحانُ قاعدةٍ بناها لا استفهامٌ عن لفظ.

    def _ask(self, req: SpeechRequest) -> Speech:
        rng = req.rng
        # تعادلٌ بين مرشَّحين للتعميم يُقدَّم على كل سؤالٍ آخر: هو أخصّ ما
        # يمكن أن يُسأل الآن — سؤالٌ عن الشيء الذي سأل عنه الأب بعينه، لا عن
        # كلمةٍ أخرى مجهولة اعترضت طريقه.
        if req.ambiguity is not None:
            return self._ask_ambiguity(req.ambiguity, req)
        target = self._question_target(req)
        # والموضوع يُقارَن بالمسؤول عنه بجذعيهما لا بصورتيهما: «الجمل» و«جمل»
        # شيءٌ واحد، فلولا نزع الأداة لخرج «الجمل متل جمل؟».
        topic = (
            self._spoken(req.topic, req)
            if req.topic and not _same_thing(req.topic, target)
            else None
        )

        if target:
            pos: AskForm = (req.word_forms or {}).get(target, "مجهول")
            word = req.lexicon.pretty(target)
            # الموضوع لا يُذكر مع الكلمة إلا إذا طابقها في التذكير والتأنيث:
            # «كلب دايماً صغيرة؟» لحنٌ لا يقوله عربيّ.
            word_gender = (req.word_genders or {}).get(target, "مجهول")
            agrees = topic is not None and (
                req.topic_gender is None
                or req.topic_gender == "مجهول"
                or word_gender == "مجهول"
                or req.topic_gender == word_gender
            )
            return Speech(
                text=self._pick(
                    self._about_word(
                        word, pos, topic if agrees else None, req.percept.is_question
                    ),
                    rng,
                ),
                kind="question",
                about=target,
            )

        # لا يجهل لفظاً: فيسأل عمّا يعرف — امتحانَ قاعدةٍ أو استزادة
        if topic:
            return Speech(
                text=self._pick(self._about_topic(topic, req), rng),
                kind="question",
                about=req.topic,
            )

        open_options = (
            ("شو صار؟",)
            if self._is_shami
            else ("ماذا حدث؟",)
        )
        return Speech(text=self._pick(open_options, rng), kind="question", about=None)

    def _ask_ambiguity(self, ambiguity: Ambiguity, req: SpeechRequest) -> Speech:
        """تعادلٌ حقيقي بين موضوعين لا يميَّز أحدُهما: لا يُخمَّن ولا يُسكَت
        عنه، بل يُسأل الأب صراحةً باسمَي المرشَّحين — «تقصد الفيل ولا القطة؟».
        """
        first = req.lexicon.as_said(ambiguity.first.subject) or ambiguity.first.subject
        second = req.lexicon.as_said(ambiguity.second.subject) or ambiguity.second.subject
        options = (
            (f"تقصد {first} ولا {second}؟", f"شو تقصد، {first} ولا {second}؟")
            if self._is_shami
            else (f"أتقصد {first} أم {second}؟", f"هل تقصد {first} أم {second}؟")
        )
        return Speech(text=self._pick(options, req.rng), kind="question", about=req.topic)

    def _about_word(
        self, word: str, pos: AskForm, topic: str | None, asked: bool = False
    ) -> Sequence[str]:
        """سؤالٌ عن لفظٍ يجهله، مصوغٌ على قسمه الصرفي.

        وكان لكل طور صيغه، فيسأل الوليد «صغيره؟» ويسأل اليافع «كل صغير هيك؟». وقد
        بقيت صيغةٌ واحدة: أدقّها. والذي يبقى من التمييز هو **قسم الكلمة** لا سنّ
        السائل — فالاسم يُسأل عنه بـ«شو»، والصفةُ بـ«شو يعني» و«مين كمان»،
        والفعلُ بـ«ليش» و«كيف». وسؤالُ صفةٍ بـ«شو» لحنٌ في أي سنّ.

        و`asked` تقول: أبوك **سألك** عن هذه الكلمة. وعندها تسقط كلُّ صيغةٍ
        تفترض معرفةً سابقة بها — الاستزادةُ والمقارنةُ والفرق. وقد قِيس بتشغيل
        الواجهة: سأل الأب «ماهو البركان؟» فردّ «**وشو كمان عن البركان؟**» — وهي
        تقول «أعرف عنه شيئاً فزدني»، وهو لا يعرف عنه حرفاً. ومن سُئل عمّا يجهل
        يسأل عن معناه، لا يستزيد ولا يقارن.
        """
        shami = self._is_shami

        if asked:
            return (
                (f"شو يعني {word}؟", f"{word} يعني شو؟")
                if shami
                else (f"ما معنى {word}؟", f"{word} تعني ماذا؟")
            )

        # بلا موضوعٍ مطابق لا يُستبدَل باسم إشارة: «هاد» مذكّر، فـ«هاد دايماً
        # صغيرة؟» لحنٌ كالذي فررنا منه.
        if topic is None and pos in ("صفة", "فعل"):
            return (
                (f"شو يعني {word}؟", f"مين كمان {word}؟", f"{word}؟ ليش؟")
                if shami
                else (f"ما معنى {word}؟", f"من أيضاً {word}؟", f"{word}؟ لماذا؟")
            )

        on = topic if topic is not None else ("هاد" if shami else "هذا")

        if pos == "فعل":
            # الفعل لا يُسأل عنه بـ«شو» ولا يدخل عليه «عن»: يُسأل عن فاعله وسببه.
            return (
                (
                    f"ليش {on} {word}؟",
                    f"مين كمان {word}؟",
                    f"{on} دايماً {word}؟",
                    f"شو يعني {word}؟",
                )
                if shami
                else (
                    f"لماذا {on} {word}؟",
                    f"من أيضاً {word}؟",
                    f"هل {on} دائماً {word}؟",
                    f"ما معنى {word}؟",
                )
            )

        if pos == "صفة":
            # والصفة كذلك، وأدقّ ما يُسأل به عنها امتحان مداها: «مين كمان صغير؟»
            return (
                (
                    f"شو يعني {word}؟",
                    f"مين كمان {word}؟",
                    f"{on} دايماً {word}؟",
                    f"ليش {on} {word}؟",
                )
                if shami
                else (
                    f"ما معنى {word}؟",
                    f"من أيضاً {word}؟",
                    f"هل {on} دائماً {word}؟",
                    f"لماذا {on} {word}؟",
                )
            )

        if pos == "مجهول":
            # ما لم تُبيّن العلامةُ قسمَه يُسأل عنه بما يصلح لكل قسم: «عن» و«كل»
            # و«شو» تفترض الاسمية، فلو حُشي فيها فعلٌ خفيّ خرج اللحن.
            return (
                (f"شو يعني {word}؟", f"{word} يعني شو؟", f"ليش قلت {word}؟")
                if shami
                else (f"ما معنى {word}؟", f"{word} تعني ماذا؟", f"لماذا قلت {word}؟")
            )

        # اسمٌ مؤكَّد: هذا وحده ما يصحّ فيه «شو» و«عن» و«كل»
        return (
            (
                f"شو يعني {word} بالزبط؟",
                f"{word} متل {on}؟",
                f"وشو كمان عن {word}؟",
                f"شو الفرق بين {word} و{on}؟",
            )
            if shami
            else (
                f"ما معنى {word} بالضبط؟",
                f"هل {word} مثل {on}؟",
                f"وماذا أيضاً عن {word}؟",
                f"ما الفرق بين {word} و{on}؟",
            )
        )

    def _about_topic(self, topic: str, req: SpeechRequest) -> Sequence[str]:
        """سؤالٌ عمّا يعرفه: امتحانُ قاعدةٍ بناها، أو طلبُ استزادة.

        وامتحان القاعدة أنفع ما يُسأل: «القطة حيوان… والكلب كمان حيوان؟» يمتحن به
        حدّ الصنف، فيتعلّم من جواب أبيه ما لا يتعلّمه من مئة درس مفرد.
        """
        shami = self._is_shami
        akin = req.akin

        # وسؤالُ أبيك عمّا لا تعرف عنه حرفاً لا يُردّ باستزادة: قِيس بتشغيل
        # الواجهة — سأل «شو الديناصور؟» فردّ «**ليش الديناصور؟**»، وهي تفترض
        # معرفةً سابقة به. وهذا هو عطبُ `_about_word` نفسه في موضعٍ ثانٍ: هناك
        # لفظٌ يجهله، وهنا لفظٌ يعرفه ولا يعرف عنه شيئاً.
        if req.percept.is_question and req.fact is None and req.generalized is None:
            return (
                (f"شو يعني {topic}؟", f"{topic}؟ كيف يعني؟")
                if shami
                else (f"ما معنى {topic}؟", f"{topic}؟ كيف؟")
            )

        if akin:
            other = req.lexicon.as_said(akin.subject)
            category = req.lexicon.pretty(akin.object)
            return (
                (
                    f"و{other} كمان {category}؟",
                    f"{topic} و{other} متل بعض؟",
                    f"كل شي {category} متل {topic}؟",
                )
                if shami
                else (
                    f"وهل {other} أيضاً {category}؟",
                    f"هل {topic} و{other} سواء؟",
                    f"هل كل {category} مثل {topic}؟",
                )
            )

        return (
            (f"و{topic} شو كمان؟", f"ليش {topic}؟", f"{topic}؟ كيف يعني؟")
            if shami
            else (f"و{topic} ماذا أيضاً؟", f"لماذا {topic}؟", f"{topic}؟ كيف؟")
        )

    def _question_target(self, req: SpeechRequest) -> str | None:
        """ما يسأل عنه: مجهول حاضر لم يسأل عنه قبلاً، أو أقلّ كلماته سماعاً."""
        for word in req.unknown_words:
            if word not in req.asked_before:
                return word
        # كل المجهول سُئل عنه: يسأل عن كلمة معروفة لكن قليلة السماع — يعرف لفظها
        # ولا يعرف معناها، وهذا حال الطفل مع أكثر ما يسمع.
        #
        # والبحث في كلمات المعنى وحدها: أدوات الاستفهام قليلة في كلام الأب فتفوز
        # بالنُّدرة، فيسأل «علّمني أكثر عن كيف» — سؤالٌ عن أداة سؤاله. رآه الأب.
        pool = req.content_words if req.content_words is not None else req.percept.tokens
        rarest: str | None = None
        fewest = math.inf
        for token in pool:
            if token in req.asked_before:
                continue
            count = req.lexicon.count_of(token)
            if 0 < count < fewest:
                fewest = count
                rarest = token
        return rarest

    # ————— الجواب من ذاكرة صريحة —————

    def _spoken(self, word: str, req: SpeechRequest) -> str:
        """صورةُ الموضوع على لسانه هو — والضميرُ ينقلب بانقلاب المتكلّم.

        فالأب يقول «اسمي باسل» فتُحفَظ بمفتاحها كما قيلت، ثم يسأل «شو اسمي؟»
        فيجيب زبير «**اسمي** باسل» — أي أن اسمَ زبير باسل. وكذلك «شو اسمك؟ ←
        اسمك زبير». وكلُّ جوابٍ عن اسمٍ كان مقلوبَ الشخص، وقد رآه الأب.

        والمفتاحُ لا يُبدَّل — به يجد الجواب — والذي يُبدَّل لسانُ القائل.
        """
        return req.lexicon.as_said(SPEAKER_FLIP.get(word, word))

    def _answer_from_memory(self, req: SpeechRequest) -> Speech:
        raw = req.fact
        if raw is None:
            return self._admit(req)
        said = self._spoken(raw.subject, req)
        # المحفوظُ كما قاله الأب، والكلامُ مطابقٌ: «الولد كبيرة» تُحفَظ ويقول «الولد كبير».
        # قِيس أنه كان يردّد لحنَ من علّمه («الفيل صغيرة»، «السيارة سريع»). انظر `agree_adjective`.
        # وبإملاء الأب للموصوف (`said`): لا تُؤنَّث صفةٌ إلا لما تيقّن تأنيثُه — «الهواء بارد» كانت «الهواء باردة»
        agreed = agree_with(raw.subject, raw.object, said) if raw.object else raw.object
        # الصيغةُ المطبَّعة تنتهي بهاءٍ («كبيره») والتاءُ المربوطة هي المكتوبة: تُردّ **لما اشتُقّ**
        # وحدَه — ما قاله الأب يبقى على رسمه (`pretty` تعرفه).
        if agreed != raw.object and agreed.endswith("ه"):
            agreed = agreed[:-1] + "ة"
        obj = req.lexicon.pretty(agreed)
        # وخبرُ المضاف عَلَمٌ يُقال بأداته كما سُمع: «عاصمة مصر القاهرة» لا «عاصمة مصر قاهرة»
        if raw.object and COMPOUND_JOINER in raw.subject and not is_adjective(raw.object):
            obj = req.lexicon.as_said(raw.object) or obj

        # ————— ولا يُذيَّل الجوابُ بمصدره —————
        #
        # كان يقول «القطة حيوان، **أنت علّمتني**» لما علّمه أبوه. والأب يعرف أنه
        # علّمه، فاللاحقةُ تُطيل الجواب ولا تزيده — وقد قالها الأب صراحةً.
        #
        # والمصدرُ لم يُفقَد بذهابها: هو مكتوبٌ في الحقيقة نفسها (`taught_by`)،
        # ويُعرَض في أثر النبضة وفي سجلّ نموّه — «حقيقة علّمتَه إياها» رقماً
        # مفصولاً عن الموروث. وذاك موضعُه، لا آخرُ كل جملة.

        # ————— وجوابُ السبب يُقال بلسان السبب —————
        #
        # «ليش الثلج بارد؟ ← الثلج جامد» جوابٌ صحيح المضمون ملحونُ الصياغة: لم
        # يقل إنه **سبب**. وأداةُ الجواب من أداة السؤال، كما يُقرّ بلسان الطلب.
        # وجوابُ المفاضلة اسمٌ مفرد: «الفيل». وذكرُ الصفة معه يُطيل بلا فائدة،
        # وقد سُئل عنها في السؤال نفسه.
        # وجوابُ العدد عددٌ لا «القطة 3»: «كم قطة عندي؟ ← عندك ٣»، والضميرُ ينقلب بقلب المتكلّم.
        if req.request == "عدد" and raw.object and raw.object.isdigit():
            heard = set(req.percept.tokens)
            if heard & {"عندي", "معي"}:
                lead = "عندك"
            elif heard & {"عندك", "معك"}:
                lead = "عندي"
            else:
                lead = said
            return Speech(text=f"{lead} {raw.object}", kind="answer", about=raw.subject)

        if req.request == "اختيار":
            picked = self._spoken(raw.subject, req)
            return Speech(text=picked, kind="answer", about=raw.subject)

        # ————— والتصديق: «اي» أو «لا»، ومعها سببُها إن لزم عن جنسه —————
        if req.request == "تصديق":
            yes = raw.object == "نعم"
            said_topic = self._spoken(raw.subject, req)
            head = ("اي" if yes else "لا") if self._is_shami else ("نعم" if yes else "لا")
            if req.hedge:
                # ظنٌّ لا جزم (انتشارٌ من إخوته — `Parietal.spread`): «أتوقّع أنّ نعم» لحنٌ، فيُصاغ هنا لا بالبادئة العامّة.
                # والحكمُ أوّلَ الجواب: «أتوقّع هيك» وحدها لا يُقرأ منها نعمٌ ولا لا — قِيس على نسخة دماغ الأب (يتكلّم
                # شامياً) أن مقياس التعميم عدّها جواباً بلا حكم، والأبُ يقرؤها كذلك.
                if self._is_shami:
                    options = (
                        ("اي، أتوقّع هيك", f"اي، أتوقّع {said_topic} هيك") if yes else ("لا، أتوقّع مو هيك", "لا على ما أتوقّع")
                    )
                else:
                    options = (
                        ("نعم، أتوقّع ذلك", f"نعم، أتوقّع أنّ {said_topic} كذلك")
                        if yes
                        else ("لا، أتوقّع أنه ليس كذلك", "لا على ما أتوقّع")
                    )
                return Speech(text=self._pick(options, req.rng), kind="answer", about=raw.subject)
            options = (head, f"{head}، {said_topic} هيك") if yes else (head, f"{head}، مو هيك")
            return Speech(text=self._pick(options, req.rng), kind="answer", about=raw.subject)

        # ————— والجلسة: يسرد ما عُلِّمه الآن، لا ما يعرفه كلَّه —————
        if req.request == "جلسة":
            listed = req.lexicon.pretty(raw.object) if raw.object else obj
            options = (
                (f"علّمتني عن {listed}", f"حكينا عن {listed}")
                if self._is_shami
                else (f"علّمتني عن {listed}", f"تحدّثنا عن {listed}")
            )
            return Speech(text=self._pick(options, req.rng), kind="answer", about=raw.subject)

        # ————— والرأي: ما يعرفه عنه —————
        #
        # وكان يُلحَق به ميلُه («عاجبني»/«مو عاجبني») حين يبلغ وسمُ اللوزة عتبة — عبارةٌ جاهزة تُختار بالحالة، فحُذفت
        # (مبدأ «لا تمثيل»). والوسمُ نفسُه باقٍ يعمل: في الحزام والعقد القاعدية والذاكرة.
        if req.request == "رأي":
            body = f"{said} {obj}"
            return Speech(text=self._pick((body,), req.rng), kind="answer", about=raw.subject)

        if req.request == "سبب":
            # والضمير يطابق موصوفه: «ليش القطة صغيرة؟ ← لأنها حيوان» لا «لأنه حيوان».
            it = f"لأن{subject_pronoun(raw.subject, said)}"
            causal = (f"{it} {obj}", f"{said} {obj}، عشان هيك") if self._is_shami else (
                f"{it} {obj}",
                f"لأن {said} {obj}",
            )
            return Speech(text=self._pick(causal, req.rng), kind="answer", about=raw.subject)

        tail = f" {req.lexicon.pretty(req.complement)}" if req.request == "فعل" and req.complement else ""
        return Speech(text=f"{said} {obj}{tail}", kind="answer", about=raw.subject)

    # ————— الجواب بالتعميم —————
    # لم يُعلَّم هذا، فاستنتجه من شبيه. ويجب أن يظهر في كلامه أنه يخمّن: طفل يقول
    # التخمين يقيناً يُضلّل أباه فلا يصحّح له.

    def _answer_by_generalizing(self, req: SpeechRequest) -> Speech:
        guess = req.generalized
        if guess is None:
            return self._admit(req)
        similarity = guess.similarity
        subject = req.lexicon.pretty(guess.fact.subject)
        obj = req.lexicon.pretty(guess.fact.object)

        # ————— وقاعدةٌ مستقرأة تُقال قاعدةً لا شبهاً —————
        #
        # «يمكن نبات، لأنه يشبه الزمهروش» تُخبر الأب بغير ما جرى: لم يقس على
        # واحد، بل رأى ثلاثةً متّفقة. وذكرُ ذلك يُمكّن الأب من تصحيح القاعدة لا
        # تصحيحَ لفظٍ واحد — وهو أنفع تصحيحٍ يمكن أن يُعطيه.
        if guess.source == "induced":
            # وبلا «أظن» هنا: المراجعةُ تُلبسها لباس الظنّ («بظنّي») حين تُخفضها،
            # فلو حملتها العبارةُ أيضاً خرجت «بظنّي أظن» — تحفّظٌ مضاعف يبدو لحناً.
            ruled = (
                (f"{obj} — كل اللي متلها هيك", f"{obj}، لأن اللي شبهها {obj}")
                if self._is_shami
                else (f"{obj} — كلُّ ما كان مثلها كذلك", f"{obj}، فأمثالُها {obj}")
            )
            return Speech(text=self._pick(ruled, req.rng), kind="answer", about=guess.fact.subject)


        options = (
            (
                f"أظن {obj}… مثل {subject}؟",
                f"يمكن {obj}، لأنه يشبه {subject}",
                f"مو متأكّد… أظن {obj}",
            )
            if self._is_shami
            else (
                f"أظن {obj}… مثل {subject}؟",
                f"ربما {obj}، لأنه يشبه {subject}",
                f"لست متأكّداً… أظن {obj}",
            )
        )

        # شبه ضعيف يستحقّ تحفّظاً أصرح: يقين مزعوم على شبه بعيد هو التخريف نفسه
        text = self._pick(options[2:], req.rng) if similarity < 0.7 else self._pick(options, req.rng)
        return Speech(text=text, kind="answer", about=subject)

    # ————— الإقرار بالجهل: يطلب التعليم لا يعتذر —————

    def _admit(self, req: SpeechRequest) -> Speech:
        # ————— الإقرار بلسان الطلب لا بلسانٍ عام —————
        #
        # «وين الكنكارو؟ ← ما عندي معلومة عن هيك شي» جوابٌ صحيح يبدو تهرّباً، لأنه
        # لا يقول **ماذا** لا يعرف. والصواب أن يُقرّ بما سُئل عنه بعينه: «ما بعرف
        # وين». وهذه العبارة تأتي من صفّ الطلب في جدول الملكية لا من هنا — فمن
        # غيّر الجدول غيّر لسانه معه.
        if req.request is not None and req.request in ASKS_KNOWLEDGE:
            return Speech(
                text=void_answer(req.request, shami=self._is_shami), kind="admission", about=None
            )
        # يُقرّ بحدّ معرفته ولا يستجدي: «ما بعرف، علّمني» عبارةُ طفل.
        options = (
            ("ما عندي معلومة عن هيك شي", "هاد ما بعرفه", "ما وصلني شي عن هيك")
            if self._is_shami
            else ("لا أملك معلومة عن هذا", "هذا لا أعرفه", "لم يصلني شيء عن ذلك")
        )
        return Speech(text=self._pick(options, req.rng), kind="admission", about=None)

    # ————— الإقرار بالتلقّي: وأحياناً يُعيد ما تعلّمه ليؤكّده —————

    def _acknowledge(self, req: SpeechRequest) -> Speech:
        # إقرارٌ لا استفهام: «صح؟» بعد كل درس تردّدُ طفل، وهي أظهر ما كان يجعل
        # كلامه صبيانياً.
        # وكانت معها «تمام، سجّلتها» و«أخذتها» (وفصيحاً «حفظتها» و«أخذت بها») تُقال ولو لم يُخزَّن شيء — بعد المدح والتصحيح
        # أيضاً — فحُذفت (جرد الوهم ب٣، 2026-11-03).
        options = ("فهمت", "واضح")
        return Speech(
            text=self._pick(options, req.rng),
            kind="acknowledge",
            about=req.fact.subject if req.fact else None,
        )

    # ————— الاستيضاح: جوابُ الملتبس —————
    #
    # وهو غير الإقرار بالجهل: «ما بعرف» تقول لا أملك الجواب، وهذه تقول لم يتبيّن
    # لي السؤال. والخلط بينهما يجعل زبير يبدو جاهلاً حيث هو **غيرُ فاهم**، وهما
    # حالان يختلف علاجهما: الأولى تُعالَج بتعليمٍ والثانية بإعادة صياغة.

    def _clarify(self, req: SpeechRequest) -> Speech:
        topic = self._spoken(req.topic, req) if req.topic else None
        if topic:
            options = (
                (f"شو بدّك تعرف عن {topic}؟", f"ما فهمت قصدك بـ{topic}")
                if self._is_shami
                else (f"ماذا تريد أن تعرف عن {topic}؟", f"لم أفهم قصدك بـ{topic}")
            )
        else:
            options = (
                ("ما فهمت عليك، شو قصدك؟", "شو بدّك تسأل؟")
                if self._is_shami
                else ("لم أفهم قصدك، ماذا تعني؟", "عمّ تسأل؟")
            )
        return Speech(text=self._pick(options, req.rng), kind="question", about=None)

    # ————— ردّ التحية —————

    def _greet(self, req: SpeechRequest) -> Speech:
        options = (
            ("أهلاً", "أهلاً فيك", f"أهلاً، أنا {req.self_name}")
            if self._is_shami
            else ("أهلاً", "أهلاً بك", f"مرحباً، أنا {req.self_name}")
        )
        return Speech(text=self._pick(options, req.rng), kind="greeting", about=None)

    # ————— تعلّم أسلوب الأب —————

    def learn_style(self, text: str) -> None:
        if not isinstance(text, str) or not text.strip():
            return
        # وتُعَدّ الشواهدُ بعد تطبيع الكلمة والقائمة معاً (`_MARKERS_NORMALIZED`)، لا على الكلمة الخام: كانت «كيفك؟»
        # و«ليش؟» (علامةٌ ملتصقة) و«الان» بلا همزة و«أبغى» و«الحين،» و«زين؟» لا تطابق قوائمها، فلا يُحصى من شواهد أبٍ
        # يكتب كما يكتب الناس إلا أقلُّها. ولا تمرّ بـ`tokenize` عمداً: هي تقلب «وش» و«ايه» إلى «شو» (أداةُ استفهامٍ
        # للفصوص)، فيُعَدّ شاهدٌ خليجيٌّ أو مصريٌّ شامياً.
        for word in WORD_RUN.findall(normalize_arabic(text)):
            dialect = _MARKERS_NORMALIZED.get(word)
            if dialect == "shami":
                self._shami += 1
            elif dialect == "fusha":
                self._fusha += 1
            elif dialect == "gulf":
                self._gulf += 1
            elif dialect == "egypt":
                self._egypt += 1

    @property
    def dialect_ar(self) -> str:
        """أيّ لهجةٍ يظنّ أن أباه يكتبها — تعرّفٌ صادق، لا قرار نطقه (`_is_shami`).

        فأربعتُها تُحصى وتُعرَض بأسمائها الحقيقية، ولو كانت الخليجية والمصرية
        لا تُنطَقان: أبٌ يكتب خليجياً محضاً يستحقّ أن يُقال له «خليجية» لا أن
        يبقى «لم يتبيّن بعد» أبداً لأن شواهده لم تكن تُحصى قبل اليوم.
        """
        counts = {
            "شامية": self._shami,
            "فصحى": self._fusha,
            "خليجية": self._gulf,
            "مصرية": self._egypt,
        }
        if sum(counts.values()) < DIALECT_MIN:
            return "لم يتبيّن بعد"
        return max(counts, key=lambda name: counts[name])

    def save(self) -> BrocaState:
        return {
            "shami": self._shami,
            "fusha": self._fusha,
            "gulf": self._gulf,
            "egypt": self._egypt,
            "phrasing": self.phrasing.save(),
        }

    def load(self, state: BrocaState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            self.phrasing.load(state.get("phrasing"))
            self._shami = _int_or(state.get("shami"), 0)
            self._fusha = _int_or(state.get("fusha"), 0)
            self._gulf = _int_or(state.get("gulf"), 0)
            self._egypt = _int_or(state.get("egypt"), 0)
            # و«total_words/sentences/openers» في دماغٍ قديم عدّاداتٌ كانت تُكتب ولا يقرؤها قرار (حُذفت 2026-10-13): تُتجاهَل
        except Exception:
            # أسلوب عطب يُترك: يعود يتكلّم بقوالبه المدمجة
            return
