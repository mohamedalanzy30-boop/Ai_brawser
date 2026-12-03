"""————— جذع الدماغ: النبضة واليقظة والغريزة —————

أقدم ما في الدماغ وأبسطه، وهو أول من يستلم كلامك. لا يفهم شيئاً — لا يعرف معنى
«القطة» ولا يميّز حقيقةً من سؤال — لكنه يعرف شيئين لا تقوم القشرة بلا أحدهما:

١. الحياة: نبضة الساعة الداخلية، وكم غبتَ عنه، وكم بقي فيه من يقظة.
٢. الغريزة: تخمين سطحي لِما تريده منه، مبنيّ على شكل كلامك وحده.

والغريزة هنا ليست ذكاءً وليست شبكة عصبية بحال: هي جدول أنماط مكتوب بالحرف، كما
يولد الطفل عارفاً أن نبرة المدح مدح قبل أن يفهم كلمة واحدة. وظيفتها أن تُعطي
القشرة درساً تتعلّم منه في أسابيعها الأولى، ثم تتجاوزها القشرة بتعليم الأب —
والتجاوز هو الغاية لا العيب. لذلك يجب أن يبقى هذا الملف سطحياً: كل ذكاء يُدسّ
فيه يسرق من الفص الصدغي فرصةَ أن يتعلّم.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple, TypedDict

from ..core.tensor import clamp
from ..core.text import QUESTION_WORDS
from ..core.types import Intent

if TYPE_CHECKING:
    from ..core.text import Percept

# ————— جدول الغريزة —————
#
# هذا الجدول هو المكان الوحيد الذي يزيد فيه الأب نمطاً جديداً: كل شيء تحته يقرأ
# منه ولا يعرف كلمةً بنفسه. الكلمات تُكتب **بصورتها المطبَّعة** كما يُخرجها
# `tokenize` (الهمزات ألفاً، والتاء المربوطة هاءً، والألف المقصورة ياءً، بلا
# تشكيل): «أحسنت» تُكتب «احسنت» و«تُسمّى» تُكتب «تسمي»، وإلا لم تُطابق أبداً.


@dataclass(frozen=True, slots=True)
class ReflexRule:
    intent: Intent
    #: يكفي حضور واحدة من هذه الكلمات في أي موضع من الجملة
    words: tuple[str, ...]
    #: عبارات: رموز متتالية بهذا الترتيب — «مو هيك» ليست «مو» ولا «هيك»
    phrases: tuple[tuple[str, ...], ...]
    #: قوة النمط عند تطابق كلمة مفتاحية صريحة
    strength: float
    #: رابط بنيوي لا كلمة مفتاحية: يُطابَق فقط إن جاء **وسط** الجملة (قبله كلمة
    #: وبعده كلمة)، لأن «س هو ص» تعليمُ حقيقة أما «هو جميل» فكلام عادي.
    copulas: tuple[str, ...] = ()
    #: كلمات ترفع القوة قليلاً إن حضرت مع الكلمة المفتاحية (قرينة تؤكّد النمط)
    boosters: tuple[str, ...] = ()
    #: نمط السؤال وحده يقرأ إشارة المُدرِك `is_question` لا الكلمات فقط
    from_question_mark: bool = False


#: تطابق صريح لا لبس فيه: كلمة لا تُقال إلا في هذا المعنى.
EXPLICIT = 0.9
#: تسمية: صريحة لكنها تحتمل السؤال عنها («ما اسمك») فتُخفَض قليلاً.
NAMING = 0.85
#: سؤال بعلامة استفهام: العلامة قاطعة.
MARKED_QUESTION = 0.9
#: سؤال بأداة بلا علامة: مرجَّح لا قاطع، فـ«ما» تكون نفياً في الشامية.
TOOL_QUESTION = 0.72
#: استنتاج بنيوي من موضع الرابط لا من كلمة مفتاحية. قوة أوسط بقصد: البنية تخطئ
#: («هو» قد تكون توكيداً)، وهي مع ذلك فوق عتبة تمهيد القشرة كي يتعلّم زبير أن
#: «س هو ص» تعليمٌ قبل أن يُصحّحه أبوه.
STRUCTURAL = 0.6
#: ما تضيفه القرينة المؤكِّدة («هذه» مع «تسمّى»).
BOOST = 0.08
#: كلام عادي: قوة منخفضة بقصد كي لا تُدرَّب القشرة على «لا شيء».
CHITCHAT_STRENGTH = 0.2
#: جملة كل كلماتها مجهولة: جهل صريح أقوى من كلام عادي — منه يسأل.
UNKNOWN_STRENGTH = 0.35

#: قوّة الجملة الاسمية العارية: «القطة حيوان» بلا رابط ولا استفهام.
#: أدنى من الرابط الصريح لأنها قد تكون كلاماً عادياً، وأعلى من الجهل لأن بنيتها
#: بنية تعليم.
NOMINAL_STRENGTH = 0.55

#: الترتيب جزء من المعنى لا تفصيل تنفيذي، وهذه أمثلته التي تُوجب هذا الترتيب:
#:
#: • التصحيح قبل المدح: «لا، أحسنت في الأولى» تصحيحٌ فيه كلمة مدح، ولو قُدّم
#:   المدح لسمع زبير ثناءً حيث وُبِّخ فعزّز الخطأ الذي أخطأه.
#: • المدح قبل السؤال: «صح؟» يقرؤها مدحاً — والأب يستطيع تبديل السطرين إن أراد.
#: • السؤال قبل التسمية: «ما اسمك؟» سؤالٌ لا تعليمُ اسم، وهذا أخطر التباس في
#:   الجدول: لو قُدِّمت التسمية لصار زبير يسمّي نفسه بكلمة السؤال.
#: • التحية آخر الجدول: «مرحبا اسمك زبير» درسٌ فيه تحية، والدرس أغلى من التحية.
REFLEX_RULES: tuple[ReflexRule, ...] = (
    ReflexRule(
        intent="CORRECT",
        words=("لا", "كلا", "خطا", "الخطا", "غلط", "الصحيح", "الصح", "ليس", "خاطي"),
        phrases=(("مو", "هيك"), ("مش", "هيك"), ("مو", "صح"), ("مش", "صحيح"), ("ما", "هيك")),
        strength=EXPLICIT,
    ),
    ReflexRule(
        intent="PRAISE",
        words=(
            "احسنت", "صح", "تمام", "ممتاز", "برافو", "عفارم",
            "صحيح", "مضبوط", "شاطر", "عظيم", "رائع", "كفو",
        ),
        phrases=(("يسلمو", "ايديك"),),
        strength=EXPLICIT,
    ),
    ReflexRule(
        # الأدوات تُقرأ من `core/text.py` لا تُكتب هنا: قائمة واحدة يعرفها
        # المُدرِك وجذع الدماغ وبروكا، فلو زاد الأب أداةً زادت في الثلاثة معاً.
        intent="ASK",
        words=QUESTION_WORDS,
        phrases=(),
        strength=MARKED_QUESTION,
        from_question_mark=True,
    ),
    ReflexRule(
        intent="TEACH_NAME",
        words=("اسمك", "اسمي", "سميتك", "سميناك"),
        phrases=(("انا", "اسمي"), ("انت", "اسمك")),
        strength=NAMING,
    ),
    ReflexRule(
        intent="TEACH_WORD",
        words=("تسمي", "يسمي", "اسمها", "اسمه", "نسميها", "نسميه", "بنسميها", "منسميها"),
        phrases=(),
        strength=0.8,
        boosters=("هذه", "هذا", "هدا", "هاد", "هادا", "هادي", "هيدا", "هيده", "هاي"),
    ),
    ReflexRule(
        # لا كلمات: هذا النمط بنيةٌ لا معجم. «القطة هي حيوان» تعليم، و«هي حيوان»
        # جواب ناقص لا تعليم — والفرق كله في موضع الرابط.
        intent="TEACH_FACT",
        words=(),
        phrases=(),
        strength=STRUCTURAL,
        copulas=("هو", "هي", "هوي", "هيي", "يعني", "بيعني", "هما", "هم"),
    ),
    ReflexRule(
        intent="GREET",
        words=("مرحبا", "مرحبتين", "السلام", "سلام", "هلا", "اهلين", "اهلا", "صباح", "مساء",
               # تحيّةُ السؤال عن الحال بلهجاتٍ أخرى: قِيس أنّها كانت لا تُقرأ تحيةً في أيٍّ من الفصوص
               "ازيك", "شلونك", "شخبارك"),
        phrases=(("يا", "هلا"), ("كيفك", "يا")),
        strength=NAMING,
    ),
)


# ————— اليقظة —————
#
# اليقظة ليست رقماً تجميلياً: المهاد يُدخلها في قرار الانتباه، والوطاء يبني
# عليها التعب. لذلك حدودها مقيَّدة بحزم.

AROUSAL_MAX = 1.0
#: لا تهبط اليقظة تحت الخُمس أبداً. السبب وظيفي لا رفقٌ به: يقظة صفر تُصفّر
#: مدخلاً كاملاً في بوابة المهاد فتتجمّد أوزانها، فيصير طفلٌ أطلتَ الجلوس معه
#: عاجزاً عن التعلّم إلى الأبد. الطفل يَمَلّ ولا يُطفَأ.
AROUSAL_MIN = 0.2

#: ما تستهلكه النبضة الأولى من جلسة مرتاحة.
DRAIN_PER_TICK = 0.02
#: تسارع التعب: النبضة العشرون في الجلسة تُتعب أكثر من الأولى، كما يَمَلّ الطفل
#: في آخر الدرس لا في أوله. بهذا المعامل تبلغ اليقظة قاعها بعد نحو خمس وعشرين
#: نبضة متّصلة — طول درسٍ معقول لا طول محادثة عابرة.
SESSION_FATIGUE = 20

#: غياب أقصر من هذا ليس راحة بل صمت أثناء الكلام، فلا يُحسب استراحة.
REST_MIN_MS = 5 * 60_000
#: غياب بهذا الطول يعيد اليقظة إلى أقصاها؛ وما دونه يعيدها بنسبته.
REST_FULL_MS = 45 * 60_000


class BrainstemState(TypedDict):
    ticks: int
    arousal: float
    #: لحظة آخر لقاء بالميلي ثانية — منها يُحسب الغياب بعد إغلاق التطبيق
    last_at: float
    #: كم نبضة متّصلة في الجلسة الحالية
    session: int


class Pulse(NamedTuple):
    ticks: int
    arousal: float
    away_ms: float


@dataclass(slots=True)
class Reflex:
    intent: Intent
    strength: float


def _has_word(tokens: Sequence[str], words: Sequence[str]) -> bool:
    """هل في الجملة كلمة من هذه القائمة (تطابق كامل لا احتواء)."""
    return any(token in words for token in tokens)


def _has_phrase(tokens: Sequence[str], phrase: Sequence[str]) -> bool:
    """هل ترد هذه الرموز متتالية بهذا الترتيب."""
    if not phrase or len(phrase) > len(tokens):
        return False
    for start in range(len(tokens) - len(phrase) + 1):
        if all(tokens[start + i] == phrase[i] for i in range(len(phrase))):
            return True
    return False


def _has_middle_copula(tokens: Sequence[str], copulas: Sequence[str]) -> bool:
    """رابط وسط الجملة: قبله كلمة وبعده كلمة على الأقل."""
    return any(tokens[i] in copulas for i in range(1, max(1, len(tokens) - 1)))


class Brainstem:
    name = "brainstem"
    ar = "جذع الدماغ"
    role = "ينبض ويحسب يقظته وغيابك، ويخمّن غريزياً ما تريده منه قبل أن تتعلّم قشرته"

    __slots__ = ("_arousal", "_last_at", "_session", "_ticks")

    def __init__(self) -> None:
        self._ticks = 0
        self._arousal = AROUSAL_MAX
        self._last_at = 0.0
        self._session = 0

    def tick(self, at: float) -> Pulse:
        """نبضة واحدة: يُقدّم الساعة، ويقيس غيابك، ويحدّث اليقظة.

        `away_ms` صفر في أول نبضة من عمره: لا لقاء سابق يُقاس منه، ولو حسبناها
        من الصفر المطلق لصار وليداً بعمر خمسين سنة من الغياب.
        """
        # لحظة غير منتهية (ساعة جهاز عطبة) تُترك كآخر لحظة معروفة: أهون من أن يسري NaN
        now = float(at) if isinstance(at, (int, float)) and math.isfinite(at) else self._last_at
        away_ms = 0.0 if self._last_at == 0 else max(0.0, now - self._last_at)
        self._ticks += 1
        self._last_at = now

        if away_ms >= REST_MIN_MS:
            # الاستعادة نسبةٌ من الفارق الباقي لا مقدارٌ ثابت: تقترب من الأقصى
            # ولا تتجاوزه، فلا حاجة لقصٍّ بعدها
            restored = clamp(away_ms / REST_FULL_MS, 0, 1)
            self._arousal += restored * (AROUSAL_MAX - self._arousal)
            self._session = 0  # غياب طويل يفتح جلسةً جديدة فيبدأ التعب من أوله

        self._session += 1
        drain = DRAIN_PER_TICK * (1 + self._session / SESSION_FATIGUE)
        self._arousal = clamp(self._arousal - drain, AROUSAL_MIN, AROUSAL_MAX)

        return Pulse(self._ticks, self._arousal, away_ms)

    def reflex_intent(self, percept: Percept) -> Reflex:
        """الغريزة: أول تخمين لما تريده، من شكل كلامك لا من معناه.

        `strength` هو صدق النمط لا صحّة القصد: كلمة مفتاحية صريحة تُعطي قوة
        عالية، واستنتاج من بنية الجملة يُعطي قوة أوسط، والكلام العادي قوةً
        منخفضة. الفص الصدغي يضرب هذه القوة في الفطرة قبل خلطها بما تعلّمه، فقوة
        ضعيفة تعني «خمّنتُ ولا أثق»، ولا يُمهَّد بها التعلّم.
        """
        tokens = percept.tokens if isinstance(percept.tokens, list) else []
        # صمت: ضغطة مسافة ليست كلاماً، ولا يجوز أن تُدرَّب القشرة على أي قصد منها
        if not tokens:
            return Reflex("UNKNOWN", 0.0)

        for rule in REFLEX_RULES:
            if rule.from_question_mark:
                # علامة الاستفهام قاطعة، والأداة وحدها مرجَّحة. `is_question`
                # يجمعهما فنفرّق بينهما بالنظر إلى العلامة في نصّك كما كتبته
                if percept.is_question:
                    marked = "؟" in percept.raw or "?" in percept.raw
                    return Reflex(rule.intent, rule.strength if marked else TOOL_QUESTION)
                # لا استدراك على المُدرِك هنا، وهذا موضع أُصلح بعد قياس.
                #
                # كان الجذع يُعيد الحكم بأداة ملتبسة («ما» و«من» و«كم») في أي
                # موضع، فصار «خرجت من البيت» سؤالاً — وهو أخطر خطأ ممكن في هذا
                # الفص: يجيب زبير حيث يجب أن يتعلّم. والمُدرِك هو من يملك قاعدة
                # الموضع، فإن قال «ليست سؤالاً» فقد فحص الأدوات كلها والعلامة
                # معاً. حكمٌ بعد حكمه نقضٌ له لا تدقيقٌ فيه.
                continue

            matched = _has_word(tokens, rule.words)
            if not matched:
                matched = any(_has_phrase(tokens, phrase) for phrase in rule.phrases)
            if matched:
                confirmed = bool(rule.boosters) and _has_word(tokens, rule.boosters)
                strength = clamp(rule.strength + BOOST if confirmed else rule.strength, 0, 1)
                return Reflex(rule.intent, strength)

            if rule.copulas and _has_middle_copula(tokens, rule.copulas):
                return Reflex(rule.intent, rule.strength)

        # لا نمط. والفرق بين «كلام لم أفهم منه شيئاً» و«كلام عادي» هو أن الأول
        # كله كلمات لم يسمعها قط: ذاك جهل يُسأل عنه، وهذا حديث يُجاب عنه.
        #
        # والجملة الاسمية العارية تُفحَص قبل الحكم بالجهل، وهذا موضع دقيق: أول
        # درس يعطيه أب لابنه («القطة حيوان») كلتا كلمتيه مجهولتان بالضرورة — لم
        # يسمعهما قط. فلو حُكم عليها بالجهل لأنها مجهولة لاستحال أن يتعلّم من
        # الدرس الأول أبداً، ولبقي ينتظر درساً يعرف كلماته مسبقاً. والطفل يتعلّم
        # الكلمتين والعلاقة بينهما في اللحظة نفسها: البنية تُعرَف ولو جُهل المعنى.
        if len(tokens) == 2 and not percept.is_question:
            return Reflex("TEACH_FACT", NOMINAL_STRENGTH)

        unknown = len(percept.unknown) if isinstance(percept.unknown, list) else len(tokens)
        if unknown >= len(tokens):
            return Reflex("UNKNOWN", UNKNOWN_STRENGTH)
        return Reflex("CHITCHAT", CHITCHAT_STRENGTH)

    def on_sleep(self) -> None:
        """النوم يعيد اليقظة كاملة ويُغلق الجلسة — وهذا كل ما يفعله الجذع في النوم."""
        self._arousal = AROUSAL_MAX
        self._session = 0

    @property
    def arousal(self) -> float:
        return self._arousal

    @property
    def ticks(self) -> int:
        return self._ticks

    def save(self) -> BrainstemState:
        return {
            "ticks": self._ticks,
            "arousal": self._arousal,
            "last_at": self._last_at,
            "session": self._session,
        }

    def load(self, state: BrainstemState | Any) -> None:
        """استعادة الحياة.

        لا استثناء يُرمى هنا بحال: هذه الحالة تُقرأ من ملف على جهاز الأب وقد
        يكون أي شيء، ورميُ استثناء يعني أن زبير لا يُقلَع أصلاً.
        """
        from ..core.compat import pick

        if not isinstance(state, dict):
            return

        def number(value: Any) -> float | None:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if math.isfinite(value):
                    return float(value)
            return None

        ticks = number(state.get("ticks"))
        if ticks is not None and ticks >= 0:
            self._ticks = int(ticks)

        # القصّ لا الرفض: يقظة محفوظة بنسخة أقدم قد تكون بحدود أخرى، وقيمة
        # معقولة أفضل من إعادة الولادة نشيطاً كل مرة
        arousal = number(state.get("arousal"))
        if arousal is not None:
            self._arousal = clamp(arousal, AROUSAL_MIN, AROUSAL_MAX)

        last_at = number(pick(state, "last_at"))
        if last_at is not None and last_at >= 0:
            self._last_at = last_at

        session = number(state.get("session"))
        if session is not None and session >= 0:
            self._session = int(session)
