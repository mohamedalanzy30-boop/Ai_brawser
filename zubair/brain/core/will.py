"""————— إرادتُه: هو من يتكلّم ويفكّر ويتصرّف (2026-09-24) —————

طلبُ صاحب المشروع: «هو من يتكلّم ويفكّر ويتصرّف، مو بس أرسل له يرسل لي جواب — خلّيه نفس الإنسان».
ومعه قاعدةُ الالتزام: «إن قدرتَ تستعمل تعلّم الآلة فاستعمله بلا بديل».

فماذا يفعل الآن — يبادر بكلام، أو يفكّر، أو يتعلّم من الويب، أو ينام، أو يستريح — **لا يقرّره جدولٌ ولا مؤقّت**:
يختاره نظامُ الدوافع (`zubair/motivation`) بتعلّمٍ معزَّز. ناقدُ TD يتعلّم قيمةَ كلِّ حال، ومسارا Go/NoGo يتعلّمان
قيمةَ كلِّ فعلٍ فيها، وعاداتٌ تتكوّن بالتكرار، وsoftmax بحرارةٍ من يقظته. والحالُ هنا: أين محدِّثُه (يحادثه، معه
صامتاً، غائب)، وأعنده ما يشاركه، وأعنده ما يسأل عنه — ومعها دافعُه المهيمن.

وحاجاتُه أربع لا ستّ: **فضول** (تُغذّيه فجواتُه — جوعُه المعرفي)، و**اجتماع** (ينمو بالوحدة ويُشبعه الحديث)، و**نوم**
(دروسٌ لم تُثبَّت بعد)، و**توتر** (يرفعه صدٌّ أو عقاب). لا جوعَ ولا عطش: ليس له جسدٌ يأكل. ومنذ 2026-10-18 يرفع الفضولَ أو
التوتّرَ أيضاً **ما تكرّر من الخارج ولم يُحَلّ** (`core/introspection.py`)، ويُتاح له فعلٌ ثامن: أن **يتذكّر** ما طفا منه في فراغه.

والمكافأةُ من العالم لا من قاعدة:
 * **بادر فأجابه محدِّثُه**: اجتماعٌ أُشبع، ومعه **وسمُ اللوزة المتعلَّم** لردّه (`Amygdala.valence`) — ردٌّ وسمُه
   سالب («ليس الآن» بعد أن تعلّمت اللوزة معناه) عقابٌ يحفظه الخوفُ المترابط؛
 * **بادر فتُجوهل**: خيبةٌ صغيرة (`IGNORED_REWARD`) — فيتعلّم ألّا يُلحّ على من لا يجيب؛
 * **تعلّم فحفظ**: جِدّةٌ أشبعت فضوله بقدر ما حفظ، **ولم يحفظ**: جهدٌ بلا ثمرة؛
 * **فكّر فخرج بسؤال**: جِدّةٌ صغيرة؛ و**نام**: نعاسٌ أُشبع.

وحدودٌ لا يتعلّمها لأنها أدبٌ لا تفضيل — وتُكتب هنا لا تُخبَّأ: لا يبادر ومحدِّثُه يكتب (`LULL_S`)، ولا يبادر ثانيةً
قبل أن يُجاب أو يُتجاهَل ما قبلها، ولا يتعلّم من الشبكة أكثر من مرّةٍ كلَّ `STUDY_GAP_S` (بطاريةُ الجوال — وعلى
الشاحن تُقصّرها سياسةُ الجهاز إلى دقيقتين: `core/environment.py`)، ولا ينام ومحدِّثُه معه ولا والبطاريةُ تنفد.
وما سواها يتعلّمه.

بايثون خالص فوق `zubair/motivation` (المكتبة القياسية وحدها): يعمل على أندرويد كما هو، ويُحفَظ في لقطة الدماغ.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from ...motivation import MotivationEngine, Outcome, Report
from ...motivation.drives import CURIOSITY, SLEEP, SOCIAL, STRESS, Drive, Drives
from .environment import STUDY_GAP_S

# ————— الأفعال —————

SHARE = "يشارك"
ASK = "يسأل"
THINK = "يفكّر"
STUDY = "يتعلّم"
SLEEP_ACT = "ينام"
REST = "يستريح"
#: الفعلُ السابع (2026-10-01): يوقف حياتَه ليفحص دماغه وينظّفه (`core/glia.py`) — متى يختاره يتعلّمه، ومكافأتُه ما وجد وأصلح
REVIEW = "يراجع"
#: الفعلُ الثامن (2026-10-18): يرجع إلى ذكرى لم تُحَلّ طفت في فراغه (`core/introspection.py`) فيعيد النظر فيها — هل انحلّت؟
#: ويُتاح حين تطفو ذكرى وحدها لا قبل ذلك، ومتى يختاره يتعلّمه: مكافأتُه انحلالُها، ورجوعٌ بلا جديد يكلّفه قليلاً
RECALL = "يتذكّر"

ACTIONS: tuple[str, ...] = (SHARE, ASK, THINK, STUDY, SLEEP_ACT, REST, REVIEW, RECALL)
#: ما يُقال للمحدِّث فينتظر ردَّه — مكافأتُه مؤجَّلة حتى يُجاب أو يُتجاهَل
SPEAKING: frozenset[str] = frozenset({SHARE, ASK})

# ————— أين محدِّثُه —————

TALKING = "يحادثه"
NEAR = "معه"
ALONE = "وحده"

#: لا يبادر ومحدِّثُه يكتب: ثوانٍ بعد آخر رسالة
LULL_S = 45.0
#: بعد كم يُعدّ ما بادر به متجاهَلاً
IGNORED_AFTER_S = 15 * 60.0
#: خيبةُ المتجاهَل: أصغرُ من مكافأة الردّ بكثير، وأكبرُ من صفر الاستراحة
IGNORED_REWARD = -0.3
#: كلفةُ المبادرة نفسِها: قطعُ ما محدِّثُه فيه. فلا يبادر إلا إن كان ما ينال أكبرَ منها — قِيس بلاها أن من يُجاب
#: كلَّ مرّةٍ يسأل كلَّ دقيقة (٨٥ سؤالاً في ساعتين)، لأن الردَّ كان يُكافأ بقدرٍ ثابتٍ مهما شبع من الحديث
SPEAK_COST = 0.2
#: دفءُ الردّ: وسمُ اللوزة الموجب لردّه يزيد مكافأته بهذا القدر
REPLY_WARMTH = 0.5
#: ما سأله لا يعيده: كم سؤالاً يتذكّر أنه سأله
ASKED_KEPT = 60
#: (وأقلُّ ما بين تعلّمين من الشبكة — `STUDY_GAP_S` — من سياسة الجهاز في `environment.py`، لا نسخةً ثانية)
#: كم درساً بلا نوم يُعدّ نعاساً تامّاً
SLEEP_AFTER_LESSONS = 40
#: أدنى نعاسٍ يُتاح معه النوم
SLEEP_MIN_NEED = 0.3
#: أطولُ ما يُحسَب من الزمن بين نبضتي حياة: جوالٌ أُغلق يوماً لا تنمو حاجاتُه يوماً دفعةً واحدة
MAX_TICK_S = 30 * 60.0
#: مكافأةُ كلِّ حقيقةٍ حفظها من الويب، وجهدُ الطلب نفسه (يُطرح ولو لم يحفظ شيئاً)
STUDY_KEPT_REWARD = 0.3
STUDY_EFFORT = 0.05
#: مكافأةُ كلِّ عطبٍ أصلحه في مراجعته، وجهدُ المراجعة نفسِها
REVIEW_FIXED_REWARD = 0.2
REVIEW_EFFORT = 0.05
#: رجع إلى ذكرى فوجدها انحلّت: مكافأة (ومعها ارتياحُ الحاجة التي رفعتها)؛ ورجوعٌ بلا جديد جهدٌ يُطرح — فلا يُدمن الاجترار
RECALL_RESOLVED_REWARD = 0.3
RECALL_EFFORT = 0.05
#: كم فكرةً وفعلاً يتذكّر ليُعرَض
THOUGHTS_KEPT = 12
NEWS_KEPT = 10
QUESTIONS_KEPT = 10

STATE_VERSION = 1


def zubair_drives() -> Drives:
    """حاجاتُه الأربع. والفضولُ والنومُ يُضبطان من حاله الحقيقية في كل نبضة (`Will.sense`)."""
    return Drives(
        {
            # الفضولُ **هو** جوعُه المعرفي (فجواتُه) لا مؤقّتٌ ينمو وحده: قِيس أن فضولاً ينمو بالزمن يبلغ الواحدَ فيغلب
            # كلَّ سياق، فيتفرّق ما تعلّمه على سياقاتٍ لا يعود إليها (أُجيب ستّين مرّةً فبقيت المبادرةُ ٣٥٪)
            CURIOSITY: Drive(CURIOSITY, need=0.0, growth=0.0, weight=0.9, gain=1.5),
            SOCIAL: Drive(SOCIAL, need=0.2, growth=0.0008, weight=1.0, gain=2.0),
            SLEEP: Drive(SLEEP, need=0.0, growth=0.0, weight=0.8, gain=2.0),
            STRESS: Drive(STRESS, need=0.0, growth=0.0, weight=1.2, gain=1.5),
        }
    )


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


def _clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


#: الكورتيزول الذي يُحَسّ توتّراً: ما فوق قاعدته (١٢ ميكروغرام/دسل، `nervous/feeling.body_step`) مقسوماً على هذا — كربٌ ربعَ ساعة
#: يبلغ نحو ١٨ (+٥٠٪) فنصفَ توتّرٍ تامّ
CORTISOL_BASE = 12.0
CORTISOL_SPAN = 12.0


def cortisol_stress(cortisol_ug: float) -> float:
    """ما يصل الإرادةَ توتّراً من كورتيزول جسده (`nervous`) — ٠ عند القاعدة، ١ عند ضعفها."""
    return _clamp01((_finite(cortisol_ug, CORTISOL_BASE) - CORTISOL_BASE) / CORTISOL_SPAN)


def sense_needs(
    drives: Drives,
    *,
    hunger: float,
    lessons_since_sleep: float,
    cortisol_ug: float | None = None,
    puzzled: float = 0.0,
    worried: float = 0.0,
) -> float:
    """حاجاتُه التي تُقاس من حاله لا تنمو بالزمن — **تعريفٌ واحد** يقرؤه الوطاء (`lobes/limbic.py`) والإرادة معاً. يعيد النعاس.

    كانا نظامَي حاجاتٍ بصيغتين (2026-10-13، توحيدٌ بقرار صاحب المشروع): الوطاء يحسب التعبَ دروساً/٢٠ والإرادةُ دروساً/٤٠،
    ولكلٍّ فضولُه من الجوع بصيغته. فصار الفضولُ جوعَه المعرفي والنعاسُ ما لم يُثبَّت **هنا وحدها**، في حاجات الإرادة (`Drives`)
    التي تتعلّم بالتعزيز، والوطاءُ نافذةٌ عليها. والكورتيزولُ إن مُرِّر يرفع توتّرَها (لا يُنزله: التوترُ يخمد بنصف عمره هو) —
    فيلتقي نظاما التوتّر: كربُ جسده (`nervous`) وعقابُ الإرادة.

    ودافعُ الفهم (2026-10-18، `core/introspection.py`): ما تكرّر من الخارج ولم يُحَلّ يرفع **الفضولَ** (`puzzled`) أو **التوتّرَ**
    (`worried`، إن كانت ذكراه سالبة)، ويهبط وحده حين تنحلّ الذكرى. والفضولُ يجتمع من سببين مستقلّين: ١ − (١ − الجوع)(١ − الحيرة).
    **قِيس بالأكبر فمات**: وليدٌ بميراثه جوعُه ٠٫٧٥، وسؤالٌ عاد خمساً بلا جواب حيرتُه ٠٫٦ — فبقي الفضولُ ٠٫٧٥ كما كان (أرضيةُ
    الجوع تبتلع ما تحتها، كما ابتلعت ربطَ المزاج بالفضول قبلها). والتوتّرُ بالأكبر: حاجتُه مخزّنةٌ تخمد بنصف عمرها، فجمعُه في
    كلّ نبضةٍ يتراكم فوق سببه (٠٫٣ ← ٠٫٦ بالحساب). والوطاءُ لا يمرّرهما: هما للإرادة وحدها، فلا يتغيّر بهما شيءٌ في `hear`.
    """
    table = drives.drives
    if CURIOSITY in table:
        table[CURIOSITY].need = 1.0 - (1.0 - _clamp01(_finite(hunger))) * (1.0 - _clamp01(_finite(puzzled)))
    fatigue = _clamp01(max(0.0, _finite(lessons_since_sleep)) / SLEEP_AFTER_LESSONS)
    if SLEEP in table:
        table[SLEEP].need = fatigue
    if cortisol_ug is not None and STRESS in table:
        table[STRESS].need = max(table[STRESS].need, cortisol_stress(cortisol_ug))
    if STRESS in table:
        table[STRESS].need = max(table[STRESS].need, _clamp01(_finite(worried)))
    return fatigue


@dataclass(frozen=True, slots=True)
class Situation:
    """ما يحسّه قبل أن يختار."""

    where: str
    has_news: bool
    has_question: bool
    can_study: bool
    fatigue: float
    #: أتُجيز بيئتُه النومَ الآن (بطاريةٌ وحرارة — `core/environment.py`)؟ الأصلُ نعم خارج الجوال
    can_sleep: bool = True
    #: أتُتاح المراجعةُ الآن؟ (البيئةُ تجيز، والحارسُ يراها مستحقّة: `GliaState.due`) الأصلُ لا
    can_review: bool = False
    #: أطفت ذكرى لم تُحَلّ وما زالت حاضرة (`Monitor.present`)؟ الأصلُ لا
    has_open: bool = False

    @property
    def state(self) -> str:
        # والحاضرُ ممّا لم يُحَلّ جزءٌ من الحال **حين يكون وحده**: فما تعلّمه في غيره من الأحوال يبقى على مفتاحه كما كان
        base = f"{self.where}|{'جديد' if self.has_news else '-'}|{'سؤال' if self.has_question else '-'}"
        return f"{base}|مفتوح" if self.has_open else base


@dataclass(frozen=True, slots=True)
class Choice:
    state: str
    action: str
    #: ما كان متاحاً له حين اختار — ليُرى أنه اختار لا أنه أُجبر
    options: tuple[str, ...]
    #: دافعُه المهيمن حين اختار، بالعربية
    drive: str | None


@dataclass(slots=True)
class Awaiting:
    """ما بادر به وينتظر ردَّه: مكافأتُه تُحسَب حين يُجاب أو يُتجاهَل."""

    state: str
    action: str
    at_ms: float
    said: str


@dataclass(frozen=True, slots=True)
class LifeEvent:
    """ما فعله في نبضة حياةٍ واحدة."""

    action: str
    #: ما قاله لمحدِّثه بمبادرته — `None` إن لم يقل شيئاً
    said: str | None
    #: ما دار في رأسه: يُعرَض في «دماغه» ولا يُقال
    thought: str | None
    #: دافعُه المهيمن حين اختار
    drive: str | None
    #: ما كان متاحاً له
    options: tuple[str, ...]


def studied_outcome(kept: int) -> Outcome:
    """تعلّم من الويب فحفظ `kept`: جِدّةٌ تُشبع فضوله بقدرها، وجهدٌ يُطرح ولو لم يحفظ."""
    gained = min(1.0, 0.3 * max(0, kept))
    return Outcome(
        reward=STUDY_KEPT_REWARD * max(0, kept) - STUDY_EFFORT,
        novelty=gained,
        satisfies={CURIOSITY: gained},
    )


def thought_outcome(new_questions: int) -> Outcome:
    """فكّر: فإن خرج بسؤالٍ جديد فهي جِدّةٌ صغيرة، وإلا فشيءٌ يسير."""
    return Outcome(novelty=0.3 if new_questions else 0.05)


def slept_outcome(fatigue: float) -> Outcome:
    return Outcome(satisfies={SLEEP: _clamp01(_finite(fatigue))})


def recalled_outcome(resolved: bool, relief: float = 0.0, worried: bool = False) -> Outcome:
    """رجع إلى ذكرى طفت: فإن وجدها انحلّت فمكافأةٌ وارتياحُ الحاجة التي كانت ترفعها (قلقاً إن كانت سالبةً وإلا فضولاً)،
    وإلا فجهدٌ يسير — فيتعلّم أن يرجع إليها حين لرجوعه ثمر، لا كلَّ دقيقة."""
    if resolved:
        return Outcome(
            reward=RECALL_RESOLVED_REWARD,
            novelty=0.3,
            satisfies={(STRESS if worried else CURIOSITY): _clamp01(_finite(relief))},
        )
    return Outcome(reward=-RECALL_EFFORT, novelty=0.05)


def reviewed_outcome(found: int, fixed: int) -> Outcome:
    """راجع نفسه: كلُّ عطبٍ أصلحه مكافأة، والجهدُ يُطرح ولو لم يجد — فيتعلّم أن يراجع حين للمراجعة ثمر."""
    return Outcome(
        reward=REVIEW_FIXED_REWARD * max(0, fixed) - REVIEW_EFFORT,
        novelty=0.3 if found else 0.05,
    )


@dataclass(frozen=True, slots=True)
class Deed:
    """فعلٌ فعله أو فكرةٌ دارت — تُعرَض ليُرى ما يدور في رأسه."""

    at_ms: float
    action: str
    text: str
    drive: str | None


class Will:
    """إرادتُه: الحاجاتُ ومحرّكُ الدوافع، وما ينتظر ردَّه، وما يريد أن يقوله."""

    __slots__ = (
        "_last_ms",
        "_reviewed_ms",
        "_studied_ms",
        "asked",
        "awaiting",
        "deeds",
        "engine",
        "last_talk_ms",
        "news",
        "questions",
    )

    def __init__(self, *, seed: int = 0) -> None:
        self.engine = MotivationEngine(seed=seed)
        self.engine.drives = zubair_drives()
        self.awaiting: Awaiting | None = None
        #: ما عرفه وحده ولم يُخبر به أحداً بعد: جملٌ جاهزةٌ للقول
        self.news: deque[str] = deque(maxlen=NEWS_KEPT)
        #: ما يريد أن يسأل عنه: من تأمّله ومن فجواته
        self.questions: deque[str] = deque(maxlen=QUESTIONS_KEPT)
        self.deeds: deque[Deed] = deque(maxlen=THOUGHTS_KEPT)
        #: ما سأله من قبل — فلا يُعاد
        self.asked: deque[str] = deque(maxlen=ASKED_KEPT)
        self.last_talk_ms = 0.0
        self._last_ms = 0.0
        self._studied_ms = -math.inf
        self._reviewed_ms = -math.inf

    # ————— الحسّ —————

    def sense(
        self,
        now_ms: float,
        *,
        where: str,
        hunger: float,
        lessons_since_sleep: int,
        can_study: bool,
        study_gap_s: float = STUDY_GAP_S,
        can_sleep: bool = True,
        can_review: bool = False,
        cortisol_ug: float | None = None,
        puzzled: float = 0.0,
        worried: float = 0.0,
        has_open: bool = False,
    ) -> Situation:
        """يمضي الزمنُ على حاجاته، ثم تُضبط من حاله (`sense_needs`): الفضولُ جوعُه المعرفي، والنومُ قدرُ ما لم يُثبَّت،
        والتوترُ لا يقلّ عمّا يحسّه من كورتيزول جسده.

        و`study_gap_s` فترةُ ما بين تعلّمَين من الشبكة: عشرُ دقائق على البطارية (الأصل)، ودقيقتان على الشاحن —
        تُمرّرها سياسةُ الجهاز (`core/environment.py`) لا هو، فهي قاعدةُ بطاريةٍ لا تفضيل. و`can_sleep` كذلك.
        """
        if self._last_ms > 0:
            self.engine.tick(min(MAX_TICK_S, max(0.0, (now_ms - self._last_ms) / 1000)))
        self._last_ms = now_ms
        fatigue = sense_needs(
            self.engine.drives,
            hunger=hunger,
            lessons_since_sleep=lessons_since_sleep,
            cortisol_ug=cortisol_ug,
            puzzled=puzzled,
            worried=worried,
        )
        studied_long_ago = (now_ms - self._studied_ms) / 1000 >= max(0.0, _finite(study_gap_s, STUDY_GAP_S))
        return Situation(
            where=where,
            has_news=bool(self.news),
            has_question=bool(self.questions),
            can_study=can_study and studied_long_ago and where != TALKING,
            fatigue=fatigue,
            can_sleep=bool(can_sleep),
            can_review=bool(can_review) and where != TALKING,
            # والرجوعُ إلى ما طفا في **الفراغ**: لا والحديثُ جارٍ
            has_open=bool(has_open) and where != TALKING,
        )

    def options(self, situation: Situation) -> tuple[str, ...]:
        """ما يُتاح له الآن — الأدبُ وحده يحدّه، والباقي يختاره هو."""
        out = [THINK, REST]
        may_speak = self.awaiting is None and situation.where != TALKING
        if may_speak and situation.has_news:
            out.append(SHARE)
        if may_speak and situation.has_question:
            out.append(ASK)
        if situation.can_study:
            out.append(STUDY)
        if situation.fatigue >= SLEEP_MIN_NEED and situation.where == ALONE and situation.can_sleep:
            out.append(SLEEP_ACT)
        if situation.can_review:
            out.append(REVIEW)
        if situation.has_open:
            out.append(RECALL)
        return tuple(a for a in ACTIONS if a in out)

    # ————— الاختيار —————

    def choose(self, situation: Situation) -> Choice:
        options = self.options(situation)
        action = self.engine.choose(situation.state, options)
        return Choice(situation.state, action, options, self.engine.drives.dominant())

    def scores(self, situation: Situation) -> dict[str, float]:
        """درجةُ كلِّ فعلٍ متاحٍ الآن كما يراها — لمن أراد أن يرى لماذا اختار ما اختار."""
        return self.engine.scores(situation.state, self.options(situation))

    # ————— التعلّم —————

    def learn(self, choice: Choice, outcome: Outcome, next_situation_state: str | None = None) -> Report:
        return self.engine.learn(choice.state, choice.action, next_situation_state or choice.state, outcome)

    def spoke(self, choice: Choice, said: str, now_ms: float) -> None:
        """بادر بكلام: لا يُتعلَّم منه حتى يُجاب أو يُتجاهَل."""
        self.awaiting = Awaiting(choice.state, choice.action, now_ms, said)

    def heard(self, now_ms: float, valence: float) -> Report | None:
        """كلَّمه محدِّثُه: الحديثُ يُشبع اجتماعَه، وإن كان ما بادر به ينتظر ردّاً فهذا ردُّه — يُتعلَّم منه."""
        self.last_talk_ms = now_ms
        waiting, self.awaiting = self.awaiting, None
        if waiting is None:
            self.engine.drives.satisfy({SOCIAL: 0.3})
            return None
        # والمكافأةُ **خفضُ حاجته إلى الحديث** (يحسبها المحرّك من `satisfies`) — كبيرةٌ إن كان وحيداً، صغيرةٌ إن شبع —
        # ودفءُ الردّ بوسم اللوزة، ناقصاً كلفةَ المبادرة. فيبادر حين يستوحش لا كلَّ دقيقة.
        v = max(-1.0, min(1.0, _finite(valence)))
        outcome = Outcome(
            reward=REPLY_WARMTH * max(0.0, v) - SPEAK_COST,
            punishment=max(0.0, -v),
            satisfies={SOCIAL: 0.6},
        )
        return self.engine.learn(waiting.state, waiting.action, waiting.state, outcome)

    def expire(self, now_ms: float) -> Report | None:
        """ما بادر به ولم يُجَب بعد `IGNORED_AFTER_S`: تُجوهل — خيبةٌ صغيرة يتعلّم منها."""
        waiting = self.awaiting
        if waiting is None or (now_ms - waiting.at_ms) / 1000 < IGNORED_AFTER_S:
            return None
        self.awaiting = None
        return self.engine.learn(waiting.state, waiting.action, waiting.state, Outcome(reward=IGNORED_REWARD))

    def studied(self, now_ms: float) -> None:
        self._studied_ms = now_ms

    def slept(self) -> None:
        self.engine.drives.drives[SLEEP].need = 0.0

    def reviewed(self, now_ms: float) -> None:
        self._reviewed_ms = now_ms

    def remember(self, deed: Deed) -> None:
        self.deeds.append(deed)

    def note_news(self, said: str) -> None:
        if said and said not in self.news:
            self.news.append(said)

    def note_question(self, question: str) -> None:
        if question and question not in self.questions and question not in self.asked:
            self.questions.append(question)

    def next_question(self) -> str | None:
        """أقدمُ ما يريد أن يسأل عنه — ويُذكَر أنه سُئل فلا يُعاد."""
        if not self.questions:
            return None
        question = self.questions.popleft()
        self.asked.append(question)
        return question

    def needs(self) -> dict[str, float]:
        return {name: drive.need for name, drive in self.engine.drives.drives.items()}

    # ————— الحفظ —————

    def save(self) -> dict[str, Any]:
        return {
            "version": STATE_VERSION,
            "engine": self.engine.export_state(),
            "awaiting": asdict(self.awaiting) if self.awaiting is not None else None,
            "news": list(self.news),
            "questions": list(self.questions),
            "asked": list(self.asked),
            "deeds": [asdict(d) for d in self.deeds],
            "last_talk_ms": self.last_talk_ms,
            "last_ms": self._last_ms,
            "studied_ms": self._studied_ms if math.isfinite(self._studied_ms) else None,
            "reviewed_ms": self._reviewed_ms if math.isfinite(self._reviewed_ms) else None,
        }

    def load(self, state: Any) -> None:
        """يستعيد إرادةً محفوظة. والتالفُ يُترَك فتبقى الإرادةُ وليدة — لا يسقط الدماغ لأجلها."""
        if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
            return
        engine = state.get("engine")
        if isinstance(engine, dict):
            try:
                self.engine.load_state(engine)
            except (ValueError, TypeError, KeyError):
                self.engine = MotivationEngine()
                self.engine.drives = zubair_drives()
        # ودماغٌ حُفظ بحاجاتٍ غير حاجاته (ستٌّ افتراضية) يُعاد إلى الأربع
        if set(self.engine.drives.drives) != {CURIOSITY, SOCIAL, SLEEP, STRESS}:
            self.engine.drives = zubair_drives()
        waiting = state.get("awaiting")
        if isinstance(waiting, dict):
            try:
                self.awaiting = Awaiting(
                    str(waiting["state"]), str(waiting["action"]), _finite(waiting["at_ms"]), str(waiting["said"])
                )
            except KeyError:
                self.awaiting = None
        self.news = deque(_strings(state.get("news")), maxlen=NEWS_KEPT)
        self.questions = deque(_strings(state.get("questions")), maxlen=QUESTIONS_KEPT)
        self.asked = deque(_strings(state.get("asked")), maxlen=ASKED_KEPT)
        deeds = state.get("deeds")
        self.deeds = deque(maxlen=THOUGHTS_KEPT)
        if isinstance(deeds, list):
            for item in deeds:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    drive = item.get("drive")
                    self.deeds.append(
                        Deed(
                            _finite(item.get("at_ms")),
                            str(item.get("action", "")),
                            item["text"],
                            drive if isinstance(drive, str) else None,
                        )
                    )
        self.last_talk_ms = _finite(state.get("last_talk_ms"))
        self._last_ms = _finite(state.get("last_ms"))
        studied = state.get("studied_ms")
        self._studied_ms = _finite(studied, -math.inf) if studied is not None else -math.inf
        reviewed = state.get("reviewed_ms")
        self._reviewed_ms = _finite(reviewed, -math.inf) if reviewed is not None else -math.inf


def _strings(value: Any) -> Sequence[str]:
    return [v for v in value if isinstance(v, str) and v] if isinstance(value, list) else []
