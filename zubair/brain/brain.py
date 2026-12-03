"""————— زبير: تجميع الدماغ —————

هذا الملف لا يفكّر، بل يوصّل. كل الذكاء في الفصوص، وهنا يمرّ الكلام بينها
بالترتيب التشريحي نفسه الذي يسلكه الإدراك في دماغ حقيقي: من الجذع إلى الحاسّة
إلى المهاد إلى القشرة إلى الحوفي إلى الجبهي إلى الكلام.

قاعدة حاكمة: هذا الملف لا يحتوي قاعدة تعلّم واحدة ولا عتبة قرار. لو وجدت نفسك
تكتب هنا منطقاً معرفياً فذاك دليل أن فصاً ناقص. الفصل ليس ترتيباً جمالياً: به
يبقى كل فص قابلاً للاستبدال وحده، وبه يُعرف أي فص أخطأ.
"""

from __future__ import annotations

import contextlib
import json
import math
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, NamedTuple

import numpy as np

from ..motivation import Outcome
from .core.certainty_net import CertaintyDecision, CertaintyNet
from .core.conversation import Conversation, SocialMatch
from .core.crawl import Page
from .core.credibility import FATHER_WITNESS, GENERAL_DOMAIN, Credibility, SourceRow
from .core.embed import best_embedder
from .core.emotion_words import report_of
from .core.environment import STUDY_GAP_S, sleep_cycles
from .core.glia import FATHER_SAMPLE, MEMORY_PRESSURE, GliaReport, GliaState, Rehearsal, quick_weight_check
from .core.glia import rehearse as glia_rehearse
from .core.glia import review as glia_review
from .core.growth import accuracy_of, scaled_self_reward
from .core.heritage import (
    HERITAGE_EPOCHS,
    HERITAGE_FACTS,
    HERITAGE_INTENTS,
    HERITAGE_SOURCE,
    HERITAGE_SUPPLEMENT_ALL,
    HERITAGE_SUPPLEMENT_VERSION,
    HERITAGE_VERSION,
    INTERNET_CURRICULUM,
)
from .core.hunger import (
    AUTONOMY_MARK,
    INTERNET_TOPIC,
    UNRESOLVED_TOPIC,
    WANTS,
    Appetite,
    Gap,
    HungerReport,
    gaps_of,
    hunger_of,
    note_reading,
)
from .core.hunger import report as hunger_report
from .core.introspection import (
    DISPUTED,
    LOST,
    UNKNOWN,
    Monitor,
    OpenMemory,
    memory_key,
    split_key,
    understanding_need,
)
from .core.library import Article, Library, StagedFact, key_of
from .core.neurogenesis import NeuroState
from .core.neurogenesis import develop as neuro_develop
from .core.npu import CpuAccelerator, best_accelerator, cpu_compute
from .core.orthography import Orthography
from .core.ownership import ASKS_KNOWLEDGE, Request, instinct_may_speak, row_of, type_fits, void_is_final
from .core.pdf import PageImages, PdfText, page_images, read_pdf
from .core.persist import device_storage
from .core.phrasing import CORRECT_REWARD as PHRASE_CORRECT_REWARD
from .core.phrasing import PRAISE_REWARD as PHRASE_PRAISE_REWARD
from .core.phrasing import PhraseChoice
from .core.reading import READ_SOURCE, ReadDeps, ReadFact, ReadingReport, definition_fact
from .core.reading import read as read_text
from .core.reflection import MemoryFact, Reflection
from .core.reflection import reflect as reflect_on
from .core.request_net import CLARIFY_LEX_RATE, PRAISE_RATE, RequestDecision
from .core.review import Claim, Rank, ReviewInput, Verdict, review
from .core.scan import PageReading, default_net, read_page
from .core.selfmodel import (
    ORIGIN_ROWS,
    Origin,
    OriginRow,
    SelfReport,
    Source,
    answer_ar,
    is_admission,
    origin_notes,
    provenance_of_ar,
)
from .core.selfmodel import report_of as self_report_of
from .core.senses import (
    RawAudio,
    RawBody,
    RawFrame,
    RawTouch,
    transduce_audio,
    transduce_body,
    transduce_vision,
)
from .core.sources import (
    MODEL,
    GenusRelation,
    Testimony,
    corroborate,
    genus_forms,
    origin_of,
    relate_genera,
    same_genus,
    self_study,
)
from .core.speech_act import Correction, SpeechAct, SpeechActs
from .core.tensor import Rng, Vec, clamp, cosine, vec
from .core.text import COMPOUND_JOINER, SEPARATOR_PRONOUNS, Lexicon, Percept, normalize_arabic, tokenize
from .core.types import (
    BRAIN_STATE_VERSION,
    DIMS,
    STORAGE_KEY,
    STRATEGIES,
    Accelerator,
    ComputePort,
    ComputeUnit,
    Episode,
    Fact,
    Feedback,
    GrowthMetrics,
    Intent,
    OutputKind,
    StoragePort,
    Strategy,
    TickOutput,
    TraceStep,
)
from .core.verdict import read_verdict
from .core.web import Definition, WebResult, fetch_topic, lead_definition
from .core.will import (
    ALONE,
    ASK,
    RECALL,
    REST,
    REVIEW,
    SHARE,
    SLEEP_ACT,
    SPEAKING,
    STUDY,
    TALKING,
    THINK,
    Choice,
    Deed,
    LifeEvent,
    Will,
    recalled_outcome,
    reviewed_outcome,
    slept_outcome,
    studied_outcome,
    thought_outcome,
)
from .dynamics import Dynamics, vitals_of
from .lobes.anticipation import (
    EXPLICIT,
    IMPLICIT_RATE,
    KIND_OF,
    LEAN_LR,
    REPLY_KINDS,
    REPLY_REWARD,
    Forecast,
    ObservedReply,
    ReadReply,
    ReplyContext,
    ReplyForecaster,
    ReplyKind,
    read_reply,
)
from .lobes.anticipation import features as reply_features
from .lobes.auditory_cortex import AuditoryCortex, AuditoryPercept
from .lobes.basal_ganglia import GANGLIA_LR, BasalGanglia, StateInput
from .lobes.brainstem import Brainstem
from .lobes.broca import AskForm, Broca, SpeechRequest
from .lobes.emotion import (
    Emotion,
    Feelings,
    Heard,
    Judged,
    Perceived,
    Soma,
)
from .lobes.hippocampus import Entorhinal, Hippocampus
from .lobes.inferotemporal import Inferotemporal, Recognition
from .lobes.limbic import (
    ACCUMBENS_LR,
    MOOD_TELL,
    Amygdala,
    Cingulate,
    ConflictInput,
    DriveInput,
    Hypothalamus,
    Insula,
    NucleusAccumbens,
)
from .lobes.parietal import (
    CONTEXTUAL_RELATIONS,
    DEMONSTRATIVES,
    ORTHOGRAPHIC_VETO,
    RELATION_KINDS,
    SEMANTIC_UNRELIABLE_KEYS,
    Ambiguity,
    Binding,
    Generalization,
    Parietal,
    context_in,
    count_keys,
)
from .lobes.prefrontal import (
    GOAL_FITS,
    STRONG_LIKENESS,
    Cerebellum,
    Goal,
    InhibitContext,
    Orbitofrontal,
    Prefrontal,
    Turn,
)
from .lobes.somatosensory import SomaticPercept, Somatosensory
from .lobes.syntax import (
    FATHER_NAME_KEY,
    KINSHIP,
    NAME_INTRODUCERS,
    PRONOUN_NAME_KEYS,
    SECOND_PERSON_P,
    SELF_NAME_KEY,
    Gender,
    NumberForm,
    RelationKind,
    Syntax,
    is_speaker_pronoun,
)
from .lobes.temporal import TemporalLobe
from .lobes.thalamus import StreamSalience, Thalamus
from .lobes.visual_cortex import VisualCortex, VisualPercept
from .nervous.system import NervousSystem


@dataclass(slots=True)
class PendingJudgement:
    """ما بقي من النبضة الأخيرة لأن حكم الأب يأتي بعدها لا معها."""

    tick: int
    said: str
    replied: str
    meaning: Vec
    state: Vec
    strategy: Strategy
    intent: Intent
    subject: str | None
    object: str | None
    #: موضوع الكلام كما تبيّن — لا طرفَ الربط وحده.
    #:
    #: والفرق جوهريّ: الربط يشترط قصداً تعليمياً، فيعود فارغاً في **كل سؤال**.
    #: فكان تصحيح الأب لجوابٍ عن سؤال لا يمسّ الحقيقة التي بُني عليها الجواب:
    #: يقول له «خطأ» عشر مرات وثقته في الحقيقة الخاطئة لا تتحرّك.
    topic: str | None
    #: وصف ما كان يراه إن كان جوابه عن منظر — لازم لتصحيح تسميته البصرية
    saw_features: Vec | None
    #: الاسم الذي أعطاه لما رآه، إن سُئل عن منظر
    named_from_sight: str | None
    asserted_object: str | None
    #: الخزانة التي أُخرج منها الجواب — فيها يقع الهدم ويقع التصحيح
    relation: RelationKind | None
    #: ونوعُ الطلب: به يُعرَف أن الفراغ فراغُ خزانةٍ لا وجود لها، لا فراغَ جهل
    request: Request
    #: أفرضَ قانونٌ هذه الاستراتيجية فرضاً؟ عندها لا تُعاقَب ولا تُكافأ
    forced: bool
    #: الوسم العاطفي للمعنى وقت الاستجابة — تحتاجه نواة المتكأ لحساب خطأ التنبّؤ
    predicted_valence: float
    #: إشارات الشكّ الأربع التي قاس منها الحزامُ تعارضَه — بها يتعلّم من الحكم أيَّها صدق
    conflict_signals: Vec | None = None
    #: وتعارضُه كما قاسه — يدخل ناقدَ نواة المتكأ مع الوسم والفعل
    conflict_level: float = 0.0
    #: قرارُ شبكة الطلب لهذه الجملة (`core/request_net.py`) — يُثبَّت إن مُدح الجوابُ المبنيُّ عليه
    request_decision: RequestDecision | None = None
    #: أيَّ صيغةٍ اختار من أخواتها (`core/phrasing.py`) — ويتعلّم من الحكم عليها
    phrase_choice: PhraseChoice | None = None
    #: رتبةُ يقينه في الحقيقة التي جزم بها (`core/certainty_net.py`) — يتواضع فيها إن صُحِّح
    certainty: CertaintyDecision | None = None
    # ————— توقُّعُه لردّك (المرحلة ٥، `lobes/anticipation.py`) —————
    #: متى قاله — به يُعرَف السكوتُ تجاهلاً
    at_ms: float = 0.0
    #: حالُ الجواب كما يراه المتنبّئ، وما توقّعه منه
    forecast_x: Vec | None = None
    forecast: Forecast | None = None
    #: ميزةُ ما اختاره عند المتنبّئ ساعةَ الاختيار (البند ١ من المرحلة ٣) — بها يتعلّم كسبُ الميل من حكمك؛ None: لم يُفاضَل
    lean_adv: float | None = None
    #: أقُرئ ردُّك عليه؟ يُقرأ مرّةً: الشكرُ ثم «أحسنت» بعده لا يُعلّمان المتنبّئ مرّتين
    observed: bool = False


@dataclass(slots=True)
class JudgeResult:
    #: خطأ التنبؤ بالمكافأة: مقدار ما فاجأه حكمك
    dopamine: float
    #: ما تعلّمه من حكمك، بعبارات عربية تُعرض للأب
    learned: list[str]
    # ————— ما فعله الحكمُ بعينه — منه يُصاغ ردُّه القصير (`Zubair.verdict_reply`) فلا يقول إلا ما وقع —————
    #: الصوابُ الذي حُفظ من تصحيحك: (الموضوعُ، المحمول) كما قالهما أبوه
    restated: tuple[str, str] | None = None
    #: هُدمت ثقتُه في حقيقةٍ جزم بها
    doubted: bool = False
    #: سمع الصوابَ ولا خزانةَ له يحفظه فيها
    homeless: bool = False
    #: الاسمُ الذي صحّح به أبوه ما رآه بعينه
    seen_as: str | None = None


#: ردُّه على شكرٍ لا زوجَ له في `core/conversation.py` («يسلمو»، «مشكور»، «تسلم»، «ممنون»)
THANKS_REPLY = "العفو"


@dataclass(slots=True)
class SleepResult:
    replayed: int
    #: حقائقُ رفع النومُ ثقتَها. ولا يُنشئ حقيقةً قطّ — انظر `Parietal.consolidate`
    consolidated: int
    #: ما تغيّر فعلاً بالنوم — يُعرض للأب كي لا يكون النوم زراً بلا أثر
    vocab_before: int
    vocab_after: int
    accuracy_before: float
    #: ما نما من شبكاته أو قُصّ في هذه النومة (`core/neurogenesis.py`) — بالعربية، وفارغٌ في أكثر النومات
    grew: list[str] = field(default_factory=list)


@dataclass(slots=True)
class InheritResult:
    words: int
    facts: int
    intents: int
    ms: float
    #: ما سقط من أساسٍ قديم حين بُدِّل (`Zubair.renew_heritage`) — صفرٌ في الوليد
    dropped: int = 0


#: طلباتٌ واضحة: سؤالٌ بأحدها بعد استيضاحٍ يُعلّم شبكةَ الطلب معنى الجملة المستوضَحة (`_learn_from_clarification`)
CLARIFYING = frozenset(
    {"جنس", "صفة", "فعل", "عدد", "ملك", "مكان", "زمان", "شخص", "تصديق", "سبب", "اختيار", "رأي", "جلسة", "حال", "ذات"}
)
#: مهلةُ الاستيضاح: ما جاء بعدها كلامٌ آخر لا جوابٌ عنه
CLARIFY_WINDOW_MS = 3 * 60 * 1000.0

#: أقلُّ ما بين كتابتين للدماغ من نبض الحياة حين يفكّر أو يستريح (`Zubair.will_act`)
WILL_FLUSH_S = 600.0

#: مفتاحُ النسخة التي تُكتب قبل أن يُبدَّل أساسُه القديم بالفصيح (`Zubair.renew_heritage`)
HERITAGE_BACKUP_KEY = "before_fusha_foundation"


@dataclass(slots=True)
class SeeResult:
    salience: float
    motion: float
    dark: bool
    recognized: Recognition | None


@dataclass(slots=True)
class LookResult:
    """ما جرى حين نُظر إلى صورةٍ وسُمّيت — لا رقمَ تقديريّ فيه، كلُّه واقع."""

    #: الاسمُ الذي قُرن بالشكل
    name: str
    #: أعرفَه قبل أن يُسمَّى له؟ فيكون هذا تثبيتاً لا تعلّماً جديداً
    knew: str | None
    #: أدخل الشكلُ قشرتَه فعلاً؟ يكذب `False` حين يكون المنظر مظلماً أو خالياً
    learned: bool
    #: بروزُ المنظر: كم فيه من حدودٍ وتضادّ. الخالي لا يُتعلَّم منه شيء
    salience: float
    #: منظرٌ مظلم لا يُرى فيه شيء
    dark: bool
    #: كم اسماً مرئياً يحمل بعد هذه النظرة
    known_count: int


@dataclass(slots=True)
class ListenResult:
    kind: str
    loudness: float
    pitch_hz: float | None
    familiarity: float


@dataclass(slots=True)
class FeelResult:
    kind: str
    intensity: float
    valence: float


@dataclass(slots=True)
class WebReport:
    report: ReadingReport
    source: str
    warning: str | None
    #: ما كتبه الأب في خانة البحث — به تُحفَظ المقالة وبه تُسترجَع
    topic: str = ""
    #: عنوان المقالة كما سمّتها الموسوعة، أو الموضوع إن جاءت من مكتبته
    title: str = ""
    #: نصُّ المقالة كما قُرئ — يُحفَظ في مكتبته إن أذِن الأب
    text: str = ""
    #: أجاءت من مكتبته لا من الشبكة؟ يُقال للأب فلا يظنّه جلب الجديد
    from_library: bool = False
    #: رابطُ صورة المقالة إن كان لها صورة — تراها عينُه وتُقرَن بعنوانها.
    #: وتُنقَل كما هي من `WebResult`: هذه الطبقةُ تنقل ولا تجلب.
    image: str | None = None
    #: أسقطت الشبكةُ الطلبَ؟ وهذا غيرُ «لا مقالة بهذا الاسم»، والفرقُ يعني
    #: للأب شيئاً: الأوّل يُعاد بعد قليل، والثاني لا يُعاد أبداً.
    offline: bool = False
    #: نوعُ المصدر («موسوعة» أو «نموذج») — انظر `core/sources.py`
    kind: str = "موسوعة"
    #: الشهودُ من غير نوع المصدر الذي قالوا الجنسَ نفسه، والجنسُ الذي شهدوا له
    agreed_by: tuple[str, ...] = ()
    witnessed: str = ""


@dataclass(slots=True)
class SelfSearch:
    """ما رجع به من بحثٍ بدأه **هو** لا أبوه: كلمةٌ جهلها فذهب يسأل عنها.

    والفرق بين هذا و`WebReport` ليس في المحتوى بل في من فتح الكتاب. فالقراءة
    كلُّها في `read()` يبدؤها الأب: يكتب موضوعاً، ويرى ما فُهم، ويشطب. وهذه
    يبدؤها زبير حين يقف: يُسأل عن كلمةٍ لا يعرفها فيقول «ما بعرف» — ثم يبحث.

    وثلاثةٌ لا تتغيّر بتغيّر من بدأ:

     ١) **لا يُحفَظ حرفٌ بلا إذن.** يرجع بحقيقةٍ واحدة يعرضها، والأب يقول
        «احفظها» أو لا. وما لم يُؤذَن فيه يذهب مع الجلسة.
     ٢) **ووسمُها «المقروء» لا وسمُ أبيه**، فلا تبلغ اليقين ولو حُفظت. يقولها
        «بظنّي» حتى يؤكّدها الأب بلسانه.
     ٣) **ولا يُختلَق شيء.** لم يجد؟ يقولها: «دوّرت وما لقيت». وهذا هو الجواب
        الصحيح، والفراغ خيرٌ من ادّعاء.
    """

    #: الكلمة التي جهلها فبحث عنها، كما وصلت من كلام أبيه
    word: str
    #: ما يقوله لأبيه عمّا وجد — يُصاغ هنا لا في الواجهة، فالكلامُ كلامُه
    said: str
    #: الحقيقةُ الواحدة التي وجدها، أو None إن لم يجد شيئاً يفكّه نحوُه
    fact: ReadFact | None = None
    #: المقالةُ كما جاءت، لتدخل مكتبته مع الحقيقة إن أذِن الأب
    article: Article | None = None
    #: تسمية المصدر كما تُعرَض: «ويكيبيديا: قط»
    source: str = ""
    #: سببُ الخيبة بالعربية إن خاب البحث — سقوطُ شبكةٍ أو مقالةٌ لا تُوجَد
    warning: str | None = None
    #: أسقطت الشبكةُ الطلب؟ (`WebReport.offline`) — به يُفرَّق الرعيُ بين انقطاعٍ لا يُحسَب خيبةً
    #: وبين مقالةٍ لا وجود لها. انظر `forage._bite`.
    offline: bool = False
    #: نوعُ مصدر ما وجده: «موسوعة» أو «نموذج». وما قاله النموذجُ وحده لا يُحفَظ بلا شاهد.
    kind: str = "موسوعة"
    #: من شهد لجنس `fact` من غير نوع مصدره (`core/sources.corroborate`) — فراغٌ إن لم يشهد أحد
    agreed_by: tuple[str, ...] = ()


@dataclass(slots=True)
class CrawlReport:
    """ما رجع به من زحفةٍ على المواقع (`Zubair.crawl_read`)."""

    #: عناوينُ الصفحات التي قرأها
    pages: tuple[str, ...]
    #: ما حفظه بنفسه — بالكلام الذي قاله عند الحفظ
    kept: tuple[str, ...]
    #: تعريفاتٌ وجدها ولم يحفظها: لم تجتز مرشِّح ما لا يراه أحد، أو يعرف موضوعها أصلاً
    offered: int
    #: ألفاظٌ جهلها فصارت فجواتٍ يجوع إليها
    noted: int
    said: str


@dataclass(slots=True)
class WebCheck:
    """مراجعةُ درسٍ علّمه الأبُ على الموسوعة — **ليكون الأبُ ليس مصدرَ المعرفة الوحيد**.

    قال الأب: «أحياناً أعطيه معلومةً خطأ». فمن عُلِّم «القطة نبات» صدّق ولم يجد من يقول له
    غير ذلك — كلُّ ما عنده من مراجعةٍ حكمُ أبيه نفسه. وهذا يذهب فيسأل الموسوعة عمّا عُلِّم للتوّ:
    `توافق` يُطمئنه، و`تخالف` **تنبيهٌ** يُقال في وجه أبيه **بجملة الموسوعة نفسها** لا بمحمولٍ
    مستخرَج منها — ولا يُغيَّر به شيءٌ في معرفته ولا يُعرَض حفظُه. وهذا بعد أن قِيس على ويكيبيديا الحقيقية:
    من تسعة دروسٍ صحيحة، أربعةٌ أُنذر منها كذباً حين قورن **المحمولُ المستخرَج** («التفاح ← مستانس»،
    «الحوت ← شائع»، «الذهب ← عنصر» وهو غيرُ مناقِضٍ لـ«معدن»)؛ فالمقارنةُ صارت بنصّ المقدّمة كلِّه، والمعروضُ
    الجملةُ لا المستخرَج، والقرارُ لأبيه.

    ولا يُسأل إلا ما يسأله عنه الأبُ من **جنسٍ** («القطة حيوان»): تعريفُ صدر المقالة يقول جنسَ
    الشيء لا صفتَه ولا مكانَه، فلا يُخترَع تحقُّقٌ لما لا يملكه.
    """

    verdict: Literal["توافق", "تخالف"]
    #: ما يقوله لأبيه، بلهجته
    said: str
    #: جملةُ الموسوعة التي بُني عليها القول — ليحكم الأبُ على السياق لا على الطرفين
    sentence: str
    #: تسمية المصدر كما تُعرَض
    source: str


class ComputeReport(NamedTuple):
    unit: ComputeUnit
    describe_ar: str
    details: str


class LobeInfo(NamedTuple):
    name: str
    ar: str
    role: str


# ————— أدوات صغيرة —————

QUESTION_WORDS: frozenset[str] = frozenset(
    {
        # بصورتها المطبَّعة كما تصل من الحاسّة: الألف المقصورة تصير ياءً، فـ«متى»
        # تصل «متي». وكانت مكتوبةً بألفها المقصورة فلم تطابق شيئاً أبداً.
        "ما", "ماذا", "شو", "مين", "من", "كيف", "ليش", "لماذا", "هل", "اين", "وين", "متي",
        "امتي", "كم", "ايش", "شنو", "شلون", "قديش", "ليه", "اي", "فين",
    }
)

#: علاماتُ صفحة التوضيح وجملِ «قد يُراد به»: لا تُعرِّف شيئاً بل تُحيل إلى مواضع. و«مؤنث ويذكر» ملاحظةُ
#: جنسٍ لغوية لا تعريف («الحال مؤنث ويذكر…» حُفظت `حال ← ويذكرحال`).
_DISAMBIGUATION_MARKERS: tuple[str, ...] = (
    "قد يقصد", "قد تقصد", "قد تشير", "قد يشير", "قد يراد", "قد تراد", "قد تعني", "قد يعني",
    "مؤنث ويذكر", "يذكر ويؤنث", "may refer",
)


def _is_disambiguation(text: str) -> bool:
    """أصفحةُ توضيحٍ هذه، أو جملةُ «قد يُراد به» — تُفحَص مقدّمتُها (١٢٠ حرفاً) لا متنُها كلُّه."""
    head = normalize_arabic(text or "")[:120]
    return any(normalize_arabic(marker) in head for marker in _DISAMBIGUATION_MARKERS)


def _without_parenthetical(title: str) -> str:
    """«ذرة (فيزياء)» ← «ذرة»: ما بين القوسين مُفرِّقٌ للمعنى لا كلمةٌ من العنوان."""
    return title.split("(")[0].strip()


#: حرارةُ من يعرف: أدنى ما تسمح به العُقد القاعدية، فيُختار الأرجحُ لا القرعة.
#:
#: ولا تُجعل صفراً: صفرٌ يعني حتميةً تامّة تُبطل التعلّم بالمكافأة حتى حين يكون
#: المالك مخطئاً. وهذه تُبقي بابَ التعلّم مفتوحاً بمقدار ما لا يُخرس جواباً يعرفه.
EXPLOIT_TEMPERATURE = 0.08

#: مقدار ما يُرجَّح به ما يوافق هدفه. صغيرٌ بقصد: ميلٌ يُزيح ولا يحسم، فتبقى
#: تجربتُه مع أبيه هي الحاكمة.
GOAL_LEAN = 0.3

#: مَن يُغار مما عنده: أبوه وكل ثالث. ولا يغار المرء مما عنده هو.
OTHER_OWNERS: frozenset[str] = frozenset({"الأب", "غيره"})

#: «شو **أول** شي علّمتني؟» / «**آخر** شي» — أيَّ درسٍ من الجلسة يُسأل عنه (مطبَّعةً كما تخرج رموزُ الجملة).
FIRST_LESSON_WORDS: frozenset[str] = frozenset({"اول", "اولا"})
LAST_LESSON_WORDS: frozenset[str] = frozenset({"اخر", "اخرا"})

#: أسماء الإشارة بصورتها المطبَّعة: بها يُعرَف أن الأب يشير إلى ما تراه الكاميرا — قائمةُ الجُداري نفسُها لا نسخةٌ ثانية.
DEMONSTRATIVE_KEYS: frozenset[str] = DEMONSTRATIVES

STOP_WORDS: frozenset[str] = frozenset(
    {
        "هذا", "هذه", "هاد", "هاي", "هو", "هي", "ذلك", "تلك", "في", "من", "على", "عن",
        "الى", "ال", "و", "يعني", "انا", "انت",
    }
)

#: ألفاظٌ تقع في موضع الاسم من «أنا أبوك …» وليست اسماً: تحبّبٌ وحشوٌ وقرابة (`Zubair._could_be_name`).
#: قائمةٌ مغلقة تُسكت ولا تُضيف: ما ليس فيها يمرّ على شروط الاسم الأخرى.
NAME_FILLERS: frozenset[str] = frozenset(
    {
        "بس", "كمان", "برضو", "هلق", "هون", "هيك", "حبيبي", "حبيبتي", "عمري", "قلبي", "روحي",
        "بابا", "ماما", "يابا", "يمه",
    }
)

#: إرادةُ المتكلم أو المخاطَب بلا ضمير ظاهر («بدي انام»، «ابغى اكل»): حالٌ لا حقيقةُ عالم (`about_speaker`).
#: و«ابي» ليست منها بقصد: هي «أبي» أيضاً، و«ابي طبيب» خبرٌ عن أبيه.
SPEAKER_WANTS: frozenset[str] = frozenset(
    {"بدي", "بدك", "بدنا", "بدكم", "بدكن", "ودي", "ابغي", "نبغي", "عايز", "عاوز", "عايزه", "عاوزه"}
)

#: ما لا تعرفه موسوعة: شأنُ البيت وأهلِه.
#:
#: وهذه القائمة تحرس بحثه عن نفسه حين يبحث وحده. فالأب يسأل «مين انا؟» فيجهل،
#: وموضوعُ سؤاله «اسمي» — فلو ذهب يسأل ويكيبيديا عن «اسمي» لجاء بمقالةٍ عن أي
#: شيء. وأخطرُ منها «بابا»: عند الموسوعة بابا الفاتيكان، وعند زبير أبوه.
#: وهذه أسماءٌ يعلّمها الأبُ بلسانه أو لا تُعرَف — ولا ثالث.
PRIVATE_WORDS: frozenset[str] = frozenset(
    {
        "اسمي", "اسمك", "اسمه", "اسمها", "حالي", "حالك", "بابا", "ماما",
        "امي", "ابي", "اخي", "اختي", "جدي", "جدتي", "بيتي", "بيتنا",
    }
)

#: نافذة طزاجة الإدراك: خمس ثوانٍ — أطول من ذلك ليس «الآن».
FRESH_MS = 5000

#: دماغٌ محفوظٌ لم يُقرأ عند الفتح يُنسَخ هنا **قبل** أن يُكتب فوقه وليد (`Zubair._load`): إصدارٌ أحدث من تثبيتٍ
#: أقدم، أو ملفٌّ تالف. كان يُستبدَل به الوليدُ صامتاً ويُكتب فوقه في أول حفظ — أي يُمحى دماغُ الأب كلُّه. ويُعرَض في
#: قائمة الاسترجاع (`web/app.py:_auto_backups`) ليُستعاد متى صار يُقرأ.
UNREADABLE_KEY = "zubair.brain.unreadable"

#: خزائنُ لا تكون نسخةُ دماغٍ بدونها. ما عداها اختياريٌّ عمداً (دماغٌ حُفظ قبل المكتبة لا مفتاحَ لها فيه) — لكن
#: ملفّاً بلا معجمٍ ولا جُداريٍّ ولا `meta` ليس دماغاً: كان `{"version":…, "lobes":{}}` يُقبَل «استرجاعاً» فتُبدَّل
#: أرقامُه وتبقى خزائنُ الدماغ الحاضر، فيخرج خليطٌ من الاثنين.
ESSENTIAL_LOBES: tuple[str, ...] = ("meta", "lexicon", "parietal")


def _read_top(state: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """حقولُ اللقطة العليا مقروءةً **قبل** أن يُمَسّ شيء — وترمي `ValueError` لنوعٍ خاطئ.

    والنوعُ الخاطئ (نصٌّ في موضع عدد، عددٌ في موضع قائمة) علامةُ ملفٍّ عطب أو حُرّر بيد، فيُرفَض كلُّه. أمّا عددٌ غيرُ
    منتهٍ (`NaN`) فخطأُ كتابةٍ منّا لا ملفٌّ غريب: يُقرأ صفراً ولا يُفقَد به الدماغ.
    """

    def number(value: Any) -> float:
        if value is None:
            return 0.0
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"عددٌ متوقَّع: {value!r}")
        return float(value) if math.isfinite(value) else 0.0

    def listed(value: Any) -> list[Any]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError(f"قائمةٌ متوقَّعة: {value!r}")
        return value

    from .core.compat import pick

    return {
        "born_at": number(pick(state, "born_at")),
        "last_seen_at": number(pick(state, "last_seen_at")),
        "ticks": int(number(state.get("ticks"))),
        "sleeps": int(number(state.get("sleeps"))),
        "questions_asked": int(number(pick(state, "questions_asked"))),
        "verdicts": [
            float(v)
            for v in listed(state.get("verdicts"))
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        ],
        "lessons": int(number(meta.get("lessons"))),
        "lessons_since_sleep": int(number(pick(meta, "lessons_since_sleep"))),
        "asked_words": [w for w in listed(pick(meta, "asked_words")) if isinstance(w, str)],
    }

#: أطولُ ما تُستعاد به مواضيعُ الحوار بعد إعادة فتح التطبيق: نصفُ ساعة. أبعدُ من ذلك لا يُحمَل «هي» على موضوعٍ قديم.
RECENT_TOPICS_TTL_MS = 30 * 60 * 1000

#: طلباتٌ تصير «تحية» إن كانت الجملةُ فاتحةً اجتماعية بأيّ تغطية: كلامٌ لا يطلب شيئاً، وتحية، وسؤالُ تصديقٍ
#: مهذّب («هل يمكنك مساعدتي؟»). وما سواها له مالكُه (حالُه، وشعورُ محدّثه، وأسئلةُ المعرفة) فلا يُمسّ.
SOCIAL_REQUESTS = frozenset({"حديث", "تحية", "تصديق"})
#: و«تعليم» لا يصير «تحية» إلا إن غطّت الفاتحةُ نصفَ الجملة فأكثر: «عيد مبارك» تحية، و«مرحباً، القطة
#: حيوان» درسٌ قبله تحية فيبقى درساً.
SOCIAL_TEACHING_COVERAGE = 0.5

#: أكثرُ ما يحفظه بنفسه من الموسوعة بلا ضغطةٍ في جلسةٍ واحدة — انظر `Zubair.auto_learn`. وعشرون: الجلسةُ العادية
#: بضعُ كلماتٍ مجهولة، وما فوقها حلقةٌ لا حوارٌ (والرعيُ الحرّ له بابُه: `forage`).
AUTO_LEARN_CAP = 20

#: كم درجةً يُصعَد في سلسلة «جنس» ليُعرف أن جنساً أعلى من آخر («زرافة ← ثدييات ← حيوان ← كائن»). قِيس على دماغ الأب (2026-10-16):
#: أعمقُ ما فوق موضوعٍ مقروء أربعُ درجات (١٨ من ٢٠٠٠)، والسلسلةُ الدائرية تقف حين لا يأتي جديد (`Zubair._genus_ancestors`)
GENUS_CHAIN_DEPTH = 8

#: كم ترفع إثارةُ جسده الكاملة جِدّةَ الذكرى المخزّنة (من الباقي إلى الواحد) — والجِدّةُ ترجّح ما يُعاد في النوم وما يُنسى أخيراً
#: (`Episode.novelty`). أوّلُ ما يضبطه جسدُه في الحُصين (2026-10-16، البند ٥): تقديرٌ لا قياس، ويُقاس أثرُه بالامتحان والجبهة
AROUSAL_MEMORY = 0.5
#: وما دون هذه الإثارة لا يحفر شيئاً: الحوارُ العادي يحرّك الجسدَ قليلاً (قِيس ~٠٫٠٢ في `tests/test_memory_live.py`)، فكانت جملةٌ مكرّرةٌ
#: حرفاً تُحفَظ بجِدّة ٠٫٠١ لا صفر. والإثارةُ المحسوسة تبدأ فوقها ثم تُمدّ إلى الواحد
AROUSAL_MEMORY_FLOOR = 0.1

#: الأجناسُ التي يُقبَل حفظُها **بلا رؤيةٍ** فوق ما يعرفه هو من أجناس (`Zubair._plausible_definition`). قائمةٌ **مغلقةٌ محافظة** لا استدلال:
#: قِيس على ويكيبيديا الحقيقية أن استخراج المحمول يخرج أحياناً ما ليس جنساً («الحوت ← شائع»، «الجمل ← مؤنث»، «البنفسج ← ثالوث»، «الكركدن ←
#: فصائل») — والقائمةُ تُدخل ما هو جنسٌ حقاً (آلة، حشرة، حجر، سفينة…) وتُخرج ما عداه. وما ليس فيها لا يضيع: يُعرَض على أبيه بالزرّ.
AUTO_LEARN_GENERA = frozenset(
    ["حيوان", "حيوانات", "ثدييات", "زواحف", "طائر", "طيور", "سمك", "أسماك", "حشرة", "حشرات", "نبات", "نباتات", "شجرة", "أشجار", "زهرة", "أزهار", "فاكهة", "فواكه", "خضار", "خضروات", "آلة", "آلات", "جهاز", "أجهزة", "أداة", "أدوات", "مركبة", "مركبات", "سفينة", "سفن", "سيارة", "طائرة", "قطار", "مدينة", "مدن", "دولة", "دول", "قرية", "نهر", "أنهار", "جبل", "جبال", "بحر", "بحيرة", "جزيرة", "قارة", "عاصمة", "حجر", "أحجار", "معدن", "معادن", "فلز", "عنصر", "سائل", "غاز", "مادة", "كوكب", "نجم", "قمر", "لغة", "مهنة", "رياضة", "لعبة", "طعام", "شراب", "مشروب", "دواء", "مرض", "ملابس", "أثاث", "سلاح", "كتاب", "رواية", "فيلم", "مسلسل", "عالم", "كاتب", "شاعر", "مخترع", "رسام", "ممثل",
     # أُضيفت 2026-09-21 لمنهج المدوّنة (قِيس على ١٢٠ موضوعاً بارزاً: كانت تُرفَض وهي صحيحة): بلدانٌ وأديانٌ ومواقع
     "جمهورية", "مملكة", "إمارة", "سلطنة", "ولاية", "محافظة", "مقاطعة", "بلدة", "بلدية", "ديانة", "دين", "موقع"]
)
#: أكثرُ ما يُعاد من دروس **قصدٍ واحد** على القشرة الصدغية في نومةٍ واحدة — انظر `Zubair.sleep`.
SLEEP_INTENT_QUOTA = 3

#: ومعدّلُ تعلّم تلك الإعادة. **صغيرٌ عمداً**: قِيس أن خمس نومات على ذاكرةٍ من دروس التعليم وحدها تُسقط دقّة قصد
#: الجمل العادية من ١٩/٢٤ إلى ١٣/٢٤ عند ٠٫٠٢، وتُبقيها ١٩/٢٤ عند ٠٫٠٠٢ (وواحدةً متغيّرة عند ٠٫٠٠٥).
SLEEP_INTENT_LR = 0.003

#: أقلُّ بروزٍ يُبيح أن يُقرَن منظرٌ باسم — انظر `look_at`.
#:
#: والبروز في `visual_cortex` هو طاقةُ الحدود مضروبةً في ستّة، مزيدةً بالتضادّ.
#: فالصورةُ المسطّحة — بيضاءُ أو سوداءُ أو لونٌ واحد — تُخرج قرابة الصفر، ولو
#: حُفظت لصار «نموذجُ» ذلك الاسم شبيهاً بكلِّ فراغٍ يراه بعدها فيسمّيه به.
#: والرقم مقيسٌ لا مقدَّر: `tests/test_eyes.py` يقيس المسطّح والمرسوم معاً.
MIN_LOOK_SALIENCE = 0.10


class _Link(NamedTuple):
    frm: str
    to: str
    weight: float


def _strongest_link(attention_map: Sequence[Sequence[float]], tokens: Sequence[str]) -> _Link | None:
    """أقوى صلةٍ في خريطة الانتباه: أي كلمةٍ نظرت إلى أيّها."""
    best: _Link | None = None
    for i, row in enumerate(attention_map):
        for j, weight in enumerate(row):
            # الكلمة تنظر إلى نفسها دائماً، وذاك ليس صلةً تُعرَض
            if i == j:
                continue
            if best is None or weight > best.weight:
                best = _Link(
                    tokens[i] if i < len(tokens) else "؟",
                    tokens[j] if j < len(tokens) else "؟",
                    float(weight),
                )
    return best if best is not None and best.weight > 0.35 else None


def _goal_ar(goal: Goal) -> str:
    return {
        "LEARN": "أن يتعلّم",
        "ANSWER": "أن يجيب",
        "BOND": "أن يقترب منك",
        "REST": "أن يستريح",
    }[goal]


def _strategy_ar(strategy: Strategy) -> str:
    return {
        "ANSWER_MEMORY": "الجواب من ذاكرته",
        "ANSWER_GENERAL": "الجواب بالتعميم",
        "ASK_QUESTION": "السؤال",
        "ADMIT": "الإقرار بجهله",
        "ACKNOWLEDGE": "الإقرار بالتلقّي",
        "GREET_BACK": "ردّ التحية",
    }[strategy]


def _separator_pronoun(percept: Percept) -> bool:
    """أضميرُ فصلٍ بعد أداة استفهام هو؟ — «ما **هو** الوقت» لا يعود على شيء.

    والفرقُ ليس نحوياً محضاً: الضميرُ العائد يُحمَل على آخر ما تحدّثنا عنه،
    وضميرُ الفصل لا يُحمَل على شيء. وقد قِيس بتشغيل الواجهة: عُلِّم «القطة
    حيوان» ثم سُئل «ماهي السعادة؟» فأجاب **«القطة حيوان»** — حمل «هي» على
    القطة، والسؤالُ عن السعادة.
    """
    tokens = percept.tokens
    return (
        len(tokens) >= 2
        and tokens[0] in QUESTION_WORDS
        and tokens[1] in SEPARATOR_PRONOUNS
    )


def _now_ms() -> float:
    """ساعة قياسٍ رتيبة للأثر — لا تتأثّر بتعديل ساعة الجهاز."""
    return time.perf_counter() * 1000


def _wall_ms() -> float:
    """لحظةُ الجدار: بها يُقاس غياب الأب بين الجلسات."""
    return time.time() * 1000


def _round2(x: float) -> float:
    return math.floor(x * 100 + 0.5) / 100 if x >= 0 else -math.floor(-x * 100 + 0.5) / 100


@dataclass(slots=True)
class _Sensed[T]:
    percept: T
    at: float


@dataclass(slots=True)
class _RecentTopic:
    stem: str
    gender: Gender
    number: NumberForm = "مفرد"


def _number_clash(pronoun_gender: Gender, pronoun_number: NumberForm, topic: _RecentTopic) -> bool:
    """أيعود ضميرُ المذكر المفرد («هو»/«ذلك») على اسمٍ وُسم جمعاً أو مثنّى؟ لا.

    ضيّقٌ بقصد، وكلُّ قيدٍ فيه له سبب:
    ١) **المذكر وحده**: «الحيوانات هي مفيدة» صحيحةٌ نحواً، فغيرُ العاقل يُضمَّر بالمؤنث
       المفرد — فـ«هي» لا تُمنع من الجمع.
    ٢) **الدليلُ الإيجابي وحده** (جمعٌ/مثنّى): غيابُه لا يُوقع تعارضاً. وقد صُلِّح وسمُ
       العدد لهذا (`Syntax._number_of`، قوائمُ مقيسةٌ على المفردات الموروثة كلِّها) بعدما
       كان يقرأ «حيوان» مثنّى و«ليمون» جمعاً فتُسيء المطابقةُ أكثر مما تُحسن.
    ٣) **تفضيلٌ لا منع**: يُحذَف المتعارضُ من الترشيح أولاً، فإن لم يبقَ غيره رجع
       السلوكُ القديم (الأحدثُ بالجنس وحده).
    """
    return (
        pronoun_number == "مفرد"
        and pronoun_gender == "مذكر"
        and topic.number in ("مثنى", "جمع")
    )


class Zubair:
    """طفلٌ إلكتروني يتعلّم من أبيه وحده."""

    def __init__(
        self,
        *,
        name: str = "زبير",
        seed: int = 0x2B17A1,
        storage: StoragePort | None = None,
        accelerator: Accelerator | None = None,
    ) -> None:
        self.name = name
        self._rng = Rng(seed)
        self._compute: ComputePort = cpu_compute()
        self._accel: Accelerator = accelerator or CpuAccelerator("لم يُطلب مسرّع")
        self._storage: StoragePort = storage if storage is not None else device_storage()

        rng = Rng(seed ^ 0x51AB)

        # ————— الفصوص —————
        self.brainstem = Brainstem()
        self.lexicon = Lexicon(rng)
        self.thalamus = Thalamus(rng)
        self.temporal = TemporalLobe(rng)
        self.hippocampus = Hippocampus()
        self.parietal = Parietal()
        self.amygdala = Amygdala(rng)
        self.hypothalamus = Hypothalamus()
        self.insula = Insula()
        self.cingulate = Cingulate()
        self.emotion = Emotion()
        self.entorhinal = Entorhinal()
        self.nucleus_accumbens = NucleusAccumbens()
        #: توقُّعُه لنوع ردّك قبل أن تردّ (المرحلة ٥) — ونواةُ المتكأ تتوقّع قيمتَه
        self.anticipation = ReplyForecaster()
        #: آخرُ ردٍّ قرأه وكم أخطأ توقّعُه فيه — للعرض والقياس، لا يُحفَظ
        self.last_reply_observed: ObservedReply | None = None
        self.orbitofrontal = Orbitofrontal()
        self.basal_ganglia = BasalGanglia(rng)
        self.prefrontal = Prefrontal()
        self.cerebellum = Cerebellum()
        self.broca = Broca()
        self.visual_cortex = VisualCortex()
        self.auditory_cortex = AuditoryCortex()
        self.somatosensory = Somatosensory()
        self.inferotemporal = Inferotemporal()
        self.syntax = Syntax()
        # وليست فصّاً: خزانةُ ما قرأ بنصّه لا بمعناه — انظر `core/library.py`
        self.library = Library()
        # ولا هذه: شهيّتُه للمعرفة — إذنُ أبيه أن يتعلّم وحده، وما أكل، وما
        # طلبه فخاب. انظر `core/hunger.py`.
        # ————— يعتمد على نفسه: الرعيُ مأذونٌ افتراضاً (2026-09-24) —————
        #
        # كان الإذنُ «لا» حتى يرفعه الأب؛ فصار الأصلُ أن يبحث ويحفظ بنفسه، والحارسُ مرشِّحُ ما لا
        # يراه أحد (`autonomous_accepts`) لا إذنٌ ينتظره. ويبقى الزرُّ يطفئه لمن أراد.
        self.appetite = Appetite(permitted=True)
        # مسارُ المحادثة من أساسه: أزواجُ التخاطب وما تعلّمه منها من حواراتٍ بشرية (`core/conversation.py`)
        self.conversation = Conversation()
        # وسجلُّ صدق المصادر: يحسب بنفسه أخطاءَ كلِّ مصدرٍ قرأ منه وحضورَه (`core/credibility.py`)
        self.credibility = Credibility()
        # وإرادتُه: هو من يتكلّم ويفكّر ويتصرّف حين لا يُكلَّم — يختار فعله بتعلّمٍ معزَّز (`core/will.py`)
        self.will = Will(seed=seed)
        # ورتبةُ يقينه: شبكةٌ وُلدت تحسب شروطَ الرتبة وتتعلّم التواضعَ من التصحيح (`core/certainty_net.py`)
        self.certainty = CertaintyNet()
        # ونوعُ ما يُقال له: سؤالٌ أم أمرٌ ينفّذه أم غيرُهما — شبكةٌ تتعلّم من تصحيحه (`core/speech_act.py`)
        self.speech_acts = SpeechActs()
        # وكيف يكتب محدِّثُه (همزةُ الألف والتشكيل): يكتب له بعادته (`core/orthography.py`)
        self.orthography = Orthography()
        #: الدبقيّات: ما حجره الحارسُ وما يحمله من محفِّزاتٍ معلَّقة (`core/glia.py`)
        self.glia = GliaState()
        # وجهازُه العصبي بفيزيائه وكيميائه (`nervous/`): جسدُه وهرموناتُه ونواقلُه، وما يصله من حواسّ جواله، وتجاربُ
        # الإحساس والإدراك والشعور. يعمل إلى جانب فصوصه ولا يرجع منه شيءٌ إلى قراره — انظر `nervous/system.py`.
        self.nervous = NervousSystem()
        # ورقيبُه الداخلي (2026-10-18): لا ينظر إلى العالم بل إليه — يعدّ عودةَ كلّ ذكرى من الخارج وطفوَها منه، ويُطفي في فراغه
        # ما لم يُحَلّ بقدر ضغطه، فيرفع فضولَه أو توتّرَه عند إرادته — `core/introspection.py`. ولا يقول شيئاً.
        self.monitor = Monitor()
        # وديناميكاه المستمرة (خطة النمو، المرحلة ١، 2026-10-18): وحداتٌ بحالةٍ مستمرة يدخلها معنى ما يسمع وجسدُه وانحرافُ حاجاته
        # الأربع (D) — طبقةٌ **موازية** تُحدَّث ولا يقرؤها قرارٌ بعد، ولا تأخذ من مولّده العشوائي (`dynamics/`).
        self.dynamics = Dynamics(DIMS.meaning)
        #: حيرتُه وقلقُه فيما لم يُحَلّ كما حُسبا في آخر نبضة حياة (`will_choose`) — منهما «الاتساق»؛ ويُقرآن في السمع ولا
        #: يُعاد حسابُهما فيه (المرورُ على ذكرياته كلِّها أثقلُ من أن يُعاد مع كل رسالة)
        self._puzzled = 0.0
        self._worried = 0.0
        #: النموُّ العصبيّ: ما نما من شبكاته وما قُصّ (`core/neurogenesis.py`)
        self.neuro = NeuroState()
        #: عددُ فجواته محسوباً، ومعه بصمةُ معرفته حين حُسب. والحسابُ يمرّ على
        #: حقائقه كلِّها وعلى معجمه، والامتحانُ يُنبض ألوفاً — فيُعاد إن تغيّرت
        #: البصمة وحدها، ولا يُعاد في كلّ نبضة.
        self._gaps = 0
        self._gaps_at: tuple[int, int, int, int] = (-1, -1, -1, -1)

        # آخر ما وصل من الحواسّ، ولحظة وصوله.
        #
        # اللحظة ليست تفصيلاً: إدراكٌ عمره دقيقة ليس «ما يراه الآن»، واستعماله
        # يجعل زبير يسمّي شيئاً رُفع عن الكاميرا. فما تجاوز نافذة الطزاجة يُعدّ غائباً.
        self._last_vision: _Sensed[VisualPercept] | None = None
        self._last_hearing: _Sensed[AuditoryPercept] | None = None
        self._last_body: _Sensed[SomaticPercept] | None = None

        # ————— حالة الدماغ العامة —————
        self._born_at = 0.0
        self._last_seen_at = 0.0
        self._ticks = 0
        self._sleeps = 0
        self._lessons = 0
        self._lessons_since_sleep = 0
        self._questions_asked = 0
        self._verdicts: list[float] = []
        #: كم مرّةً كلّم نفسه في هذا الإقلاع — يُدوِّر اختيارَه فلا يكرّر (لا يُحفَظ)
        self._reflections = 0
        #: كتابةُ الدماغ المؤجَّلة أثناء الرعي الطويل (`deferred_saves`) — لا تُحفَظ
        self._defer_saves = False
        self._dirty = False
        self._last_write = 0.0
        #: نسخة الميراث الذي وُرِثه، وصفرٌ لمن لم يورَّث شيئاً
        self._heritage_version = 0
        self._heritage_supplement = 0
        self._asked_words: list[str] = []
        #: المواضيع التي جرى الكلام عليها قريباً بجنسها — عليها تعود الضمائر
        self._recent_topics: list[_RecentTopic] = []
        #: ما عُلِّمه في هذه الجلسة وحدها، بترتيبه. لا يُحفَظ مع الدماغ ولا
        #: يُستعاد: سؤالُ «شو تعلّمت اليوم؟» يطلب اليوم، وعمرُه كلُّه في الحُصين.
        #: ويُفرَّغ بالنوم كما تُفرَّغ الجلسة.
        self._session_learned: list[str] = []
        #: ما ورد في كلامٍ عند الحُصين (`_met_in_conversation`) وختمُ الحُصين الذي حُسب عليه — يُعاد حين يتغيّر
        self._met_cache: tuple[tuple[int, int, int], set[str]] | None = None
        self._pending: PendingJudgement | None = None
        #: الكلمةُ التي وقف عندها في آخر نبضة وتصلح أن يبحث عنها بنفسه. تُقرأ
        #: بـ`wonders_about()` بعد كل نبضة، ولا شبكةَ تُلمَس في النبضة نفسها:
        #: الامتحانُ يُنبض ألوفاً، وطلبُ شبكةٍ في كل نبضة يجعله لا يعمل أصلاً.
        self._wonder: str | None = None
        #: وما بحث عنه في هذه الجلسة، فلا يُعاد الطلبُ كلّما أعاد الأب سؤاله
        self._looked_up: list[str] = []
        #: ما علّمه أبوه في آخر نبضة من **جنسٍ** (موضوع، محمول) — ينتظر أن تُراجعه الواجهةُ على الموسوعة
        #: إن كان بابُه على الشبكة مفتوحاً. لا يُحفَظ في اللقطة: هو حالُ نبضةٍ لا معرفة. انظر `take_lesson`.
        self._lesson: tuple[str, str] | None = None
        #: آخرُ جملةٍ لم يتبيّن طلبُها فاستوضحها، ومتى — فإن أعاد محدِّثُه سؤالَه بصيغةٍ واضحة تعلّمت شبكةُ الطلب
        #: أن الأولى تعني ما طلبته الثانية (`_learn_from_clarification`). حالُ حوارٍ لا معرفة: لا يُحفَظ.
        self._unclear: tuple[RequestDecision, float] | None = None
        #: ما سُمع شاهداً على تصنيف كلمة (الكلمة، الجملة) — فالجملةُ المكرَّرة شاهدٌ واحد (`_fresh_evidence`)
        self._word_evidence: set[tuple[str, str]] = set()
        #: كم حقيقةً حفظها بنفسه من الموسوعة في هذه الجلسة — سقفُه `AUTO_LEARN_CAP` (انظر `auto_learn`)
        self._auto_learned = 0
        #: ما راجعه على الموسوعة في هذه الجلسة — طلبٌ واحد لكل موضوع، فلا يُعاد درسُ الأب ثلاثاً فيُسأل ثلاثاً
        self._verified: list[str] = []
        #: أيبحث وحده أصلاً؟ مفتاحٌ بيد الأب، يُحفَظ مع الدماغ لأنه قرارُه هو لا
        #: حالُ جلسة: أبٌ على بيانات جواله يُطفئه مرّةً فيبقى مطفأً بعد الإغلاق.
        self._curious = True

    @classmethod
    async def create(
        cls,
        *,
        name: str = "زبير",
        seed: int = 0x2B17A1,
        storage: StoragePort | None = None,
        accelerator: Accelerator | None = None,
        fresh: bool = False,
        heritage: bool = False,
    ) -> Zubair:
        child = cls(name=name, seed=seed, storage=storage, accelerator=accelerator)
        child._accel = accelerator if accelerator is not None else await best_accelerator()
        if not fresh:
            await child._load()
        if child._born_at == 0:
            child._born_at = _wall_ms()
        # الميراث مرة واحدة في العمر: من وُرِث لا يورَّث ثانيةً في كل فتح للتطبيق. ومن ورث أساساً
        # أقدم يُبدَّل أساسُه بنسخةٍ قبلها، ولا يُمسّ ما علّمه أبوه أو قرأه (`renew_heritage`)
        if heritage and child._heritage_version < HERITAGE_VERSION:
            if child._heritage_version > 0:
                await child.renew_heritage()
            else:
                await child.inherit()
        # والإضافيُّ بعده وبنسخته هو: يلحق به الدماغُ القديم بلا إعادةِ توريثٍ ولا مساسٍ بما علّمه أبوه
        if heritage and child._heritage_supplement < HERITAGE_SUPPLEMENT_VERSION:
            await child.inherit_supplement()
        return child

    # ————— ما يراه الأب عن حال ابنه —————

    @property
    def metrics(self) -> GrowthMetrics:
        vocab = self.lexicon.size
        accuracy = accuracy_of(self._verdicts)
        inherited = 0
        from_reading = 0
        for fact in self.parietal.facts:
            if fact.taught_by == HERITAGE_SOURCE:
                inherited += 1
            elif fact.taught_by == READ_SOURCE:
                from_reading += 1
        total = len(self.parietal.facts)
        return GrowthMetrics(
            ticks=self._ticks,
            lessons=self._lessons,
            vocab=vocab,
            facts=total,
            facts_inherited=inherited,
            facts_from_father=total - inherited - from_reading,
            facts_read=from_reading,
            objects_seen=self.inferotemporal.known_count,
            episodes=self.hippocampus.count,
            episodes_protected=self.hippocampus.protected_count,
            questions_asked=self._questions_asked,
            recent_accuracy=accuracy.recent,
            previous_accuracy=accuracy.previous,
            sleeps=self._sleeps,
        )

    # ————— جوعه: كلّما عرف أكثر جاع أكثر —————
    #
    # وهذه ثلاثةٌ لا واحد بقصد: **العدد** يُبطَل حسابُه ببصمة معرفته فلا يُعاد
    # في كل نبضة، و**الجوع** يُشتقّ منه ومن شبعه فيتحرّك بالوقت وحده، و**الورقة**
    # تُبنى للأب حين يفتح تبويبه لا قبله. انظر `core/hunger.py`.

    @property
    def open_gaps(self) -> int:
        """كم لفظاً يقوله ولا يعرف ما هو — عددُ فجواته المفتوحة."""
        stamp = (
            len(self.parietal.facts),
            self.lexicon.size,
            len(self.appetite.tried),
            len(self.appetite.eaten),
        )
        if stamp != self._gaps_at:
            self._gaps_at = stamp
            self._gaps = len(gaps_of(self, self.appetite, limit=0))
        return self._gaps

    @property
    def hunger(self) -> float:
        """جوعه المعرفي الآن، من صفر إلى واحد. يهبط بالوجبة ويعود بالهضم."""
        return hunger_of(self.open_gaps, self.appetite, now=_wall_ms())

    def wants(self, limit: int = WANTS) -> HungerReport:
        """ورقةُ جوعه كاملةً: الرقم، وعددُ فجواته، وأشدُّ ما يشتهي، وجملةٌ تُقرأ."""
        return hunger_report(self, self.appetite, now=_wall_ms(), limit=limit)

    # ————— إرادتُه: يتكلّم ويفكّر ويتصرّف حين لا يُكلَّم —————

    def will_choose(
        self,
        now: float | None = None,
        *,
        where: str = ALONE,
        can_study: bool = True,
        study_gap_s: float = STUDY_GAP_S,
        can_sleep: bool = True,
        can_review: bool = False,
    ) -> Choice:
        """يحسّ حاله ويختار فعله — بتعلّمٍ معزَّز لا بجدول (`core/will.py`). لا يفعل شيئاً بعد: `will_act` تفعل.

        و`study_gap_s` و`can_sleep` من سياسة جهازه (`core/environment.py`): قاعدتا بطاريةٍ يمرّرهما المضيف، لا تفضيلٌ يتعلّمه.
        """
        moment = _wall_ms() if now is None else now
        self.will.expire(moment)
        # ورقيبُه: ما لم يُحَلّ يُقابَل بما كان (فيُعرَف ما انحلّ)، وفي الفراغ قد يطفو منه شيءٌ وحده بقدر ضغطه، وضغطُه حاجةٌ:
        # فضولٌ أو توتّرٌ (`core/introspection.py`). وما يطفو يصير «حاضراً» فيُتاح له أن يرجع إليه
        unresolved = self.open_memories(moment)
        self.monitor.settle_open((m.key for m in unresolved), moment)
        if where != TALKING:
            self.monitor.surface([(m.key, m.pressure) for m in unresolved], moment)
        puzzled, worried = understanding_need((m.pressure, m.valence) for m in unresolved)
        self._puzzled, self._worried = puzzled, worried
        situation = self.will.sense(
            moment,
            where=where,
            hunger=self.hunger,
            lessons_since_sleep=self._lessons_since_sleep,
            can_study=can_study and self._curious and self.appetite.permitted,
            study_gap_s=study_gap_s,
            can_sleep=can_sleep,
            # «يراجع» يُتاح حين تجيزه البيئةُ ويراه الحارسُ مستحقّاً: محفِّزٌ معلَّق، أو مضت فترتُه، أو ضاقت ذاكرتُه
            can_review=can_review and self.needs_review(moment),
            # وكربُ جسده (كورتيزولُ جهازه العصبي) توتّرٌ لإرادته: نظاما التوتّر واحدٌ (`will.sense_needs`)
            cortisol_ug=self.nervous.vitals(moment).cortisol_ug,
            puzzled=puzzled,
            worried=worried,
            has_open=self.monitor.present(moment) is not None,
        )
        # وديناميكاه تلحق بالزمن في نبضة حياته (لا مؤقّتَ كلَّ ٥٠ مث قبل قياس البطارية على الجوال)
        self._sense_dynamics(moment)
        return self.will.choose(situation)

    async def will_act(
        self, choice: Choice, now: float | None = None, *, study: Callable[[], Awaitable[int]] | None = None
    ) -> LifeEvent:
        """يفعل ما اختاره، ويتعلّم من نتيجته — إلا ما قاله لمحدِّثه: ذاك يُتعلَّم من ردّه (`Will.heard`/`expire`).

        و`study` يُمرّرها المضيف (الواجهة تمسك قفلها وتعرف المدوّنة المحلية)، وتعيد كم حقيقةً حُفظت. وبلاها
        يتعلّم من منهج الإنترنت في أساسه ثم من فجواته (`forage.graze`). وما حفظه وحده يصير خبراً يشاركه.
        """
        moment = _wall_ms() if now is None else now
        shami = self.broca.speaks_shami
        said: str | None = None
        thought: str | None = None
        action = choice.action
        if action == THINK:
            before = len(self.will.questions)
            thought = self._think()
            self.will.learn(choice, thought_outcome(len(self.will.questions) - before))
        elif action == SHARE and self.will.news:
            said = self._share_text(self.will.news.popleft(), shami=shami)
        elif action == ASK and self.will.questions:
            said = self.will.next_question()
        elif action == STUDY:
            before = self._read_keys()
            kept = await (study() if study is not None else self._study_alone())
            self.will.studied(moment)
            for key in sorted(self._read_keys() - before):
                self.will.note_news(key)
            self.will.learn(choice, studied_outcome(kept))
            thought = (
                (f"قريت لحالي وحفظت {kept}." if shami else f"قرأتُ وحدي فحفظتُ {kept}.")
                if kept
                else ("قريت وما لقيت شي جديد." if shami else "قرأتُ فلم أجد جديداً.")
            )
        elif action == RECALL:
            # يرجع إلى ما طفا: سلوكٌ لا كلام — لا يقول شيئاً ولا يخزّن ذكرى ولا يدرّب شبكة؛ ما يتغيّر الرقيبُ ومكافأةُ إرادته
            self.will.learn(choice, self._ruminate(moment))
        elif action == REVIEW:
            report = await self.review_self()
            self.will.reviewed(moment)
            self.will.learn(choice, reviewed_outcome(report.found, report.fixed))
            # ما وجدته المراجعةُ يُسجَّل في «ما يدور في رأسه» ولا يُقال: «راجعت حالي…» عبارةٌ عن مراجعة الذات (مبدأ «لا تمثيل»)
            thought = report.said_ar
        elif action == SLEEP_ACT:
            fatigue = self.will.needs().get("نوم", 0.0)
            # دوراتٌ بقدر دروسه (٢..٤) لا اثنتان دائماً: نومةٌ بعد أربعين درساً تستحقّ أكثر من نومةٍ بعد عشرة —
            # تسريعُ التعلّم من جهة التثبيت (`core/environment.py:sleep_cycles`)
            result = await self.sleep(sleep_cycles(self._lessons_since_sleep))
            # التعلّمُ قبل تصفير النعاس: المحرّكُ يحسب المكافأةَ خفضاً من الحاجة الحاضرة (`Drives.satisfy`)، فإن صُفّرت
            # أوّلاً لم يبقَ ما يُخفَض — قِيس 2026-10-24: حاجةٌ ٠ لحظةَ التعلّم ودلتا ٠، وبهذا الترتيب حاجةٌ ٠٫٥ ودلتا ٠٫٢
            self.will.learn(choice, slept_outcome(fatigue))
            self.will.slept()
            thought = f"نمت شوي فثبّتت {result.consolidated}." if shami else f"نمتُ قليلاً فثبّتُّ {result.consolidated}."
        else:
            self.will.learn(choice, Outcome())
        if said is not None and choice.action in SPEAKING:
            self.will.spoke(choice, said, moment)
        text = said or thought or ""
        if text:
            self.will.remember(Deed(moment, choice.action, text, choice.drive))
        # والحفظُ يكتب الدماغَ كلَّه (حتى ٧ ميغابايت على الجوال): والتفكيرُ والاستراحةُ كلَّ دقيقةٍ تقريباً، فيُؤجَّلان إلى كتابةٍ
        # كلَّ `WILL_FLUSH_S` — وإلا صارت غيغابايتاتٍ في اليوم على ذاكرة الجوال. وما بادر به أو تعلّمه أو ثبّته يُكتب فوراً.
        if choice.action in (THINK, REST, RECALL):
            self._dirty = True
            await self.flush(every_s=WILL_FLUSH_S)
        else:
            await self.save()
        return LifeEvent(choice.action, said, thought, choice.drive, choice.options)

    async def live(
        self,
        now: float | None = None,
        *,
        where: str = ALONE,
        study: Callable[[], Awaitable[int]] | None = None,
        can_study: bool = True,
    ) -> LifeEvent:
        """نبضةُ حياةٍ واحدة: يحسّ، فيختار، فيفعل، فيتعلّم. ويُنادى من المضيف كلَّ دقيقة (`web/app.py:_life_loop`)."""
        moment = _wall_ms() if now is None else now
        choice = self.will_choose(moment, where=where, can_study=can_study)
        return await self.will_act(choice, moment, study=study)

    def _think(self) -> str:
        """يفكّر: يحاور نفسه من ذاكرته (`reflect`، قراءةٌ محضة)، ويخرج بما يريد أن يسأل عنه. يعيد ما دار في رأسه."""
        shami = self.broca.speaks_shami
        reflection = self.reflect()
        for question in reflection.questions:
            self.will.note_question(question)
        for gap in self.wants(limit=2).wants:
            self.will.note_question(f"شو يعني «{gap.shown}»؟" if shami else f"ما معنى «{gap.shown}»؟")
        if reflection.lines:
            return " — ".join(line.text for line in reflection.lines[:2])
        return ""

    # ————— ما لم يُحَلّ: يُشتقّ من معرفته الحاضرة، ويطفو بقدر ضغطه، ويرجع إليه (2026-10-18) —————

    def _memory_key(self, episode: Episode) -> str | None:
        """مفتاحُ الذكرى عند الرقيب: موضوعُ ما عُلِّمه وخزانتُه، أو ما سُئل عنه وخزانتُه — فالدرسُ والسؤالُ عنه والتصحيحُ فيه
        ذكرى واحدة تعود. وذكرى لا موضوعَ لها (تحية، دردشة) لا مفتاحَ لها."""
        if episode.subject and episode.relation:
            subject, relation = episode.subject, episode.relation
        elif episode.about and episode.asked:
            subject, relation = episode.about, episode.asked
        else:
            return None
        key = self.parietal.key_of(subject)
        return memory_key(key, relation) if key else None

    def open_memories(self, now: float | None = None) -> list[OpenMemory]:
        """ذكرياتُه التي لم تُحَلّ — **تُشتقّ من معرفته الحاضرة ولا تُخزَّن حكماً** (كالجوع): نزاعٌ قائمٌ في خزانتها، أو سؤالٌ
        سُئله ولا جوابَ عنده الآن، أو تصحيحٌ هدم ما عرفه ولم يحلّ محلَّه شيء. فتنحلّ وحدها حين يعلّمه أبوه أو يقرأ ما
        يُجيبها. ومعها ضغطُها عند الرقيب، مرتّبةً به."""
        moment = _wall_ms() if now is None else now
        groups: dict[str, list[Episode]] = {}
        for episode in self.hippocampus.all:
            key = self._memory_key(episode)
            if key is not None:
                groups.setdefault(key, []).append(episode)
        out: list[OpenMemory] = []
        for key, episodes in groups.items():
            subject, relation = split_key(key)
            if relation not in RELATION_KINDS:
                continue
            store: RelationKind = relation  # type: ignore[assignment]
            known = self.parietal.lookup(subject, store)
            if self.parietal.dispute_of(subject, store) == "قائم":
                reason = DISPUTED
            elif known is None and any(e.about for e in episodes):
                reason = UNKNOWN
            elif known is None and any(e.reward < 0 for e in episodes):
                reason = LOST
            else:
                continue
            intensity = max(e.intensity for e in episodes)
            weight = sum(e.intensity for e in episodes)
            valence = sum(e.valence * e.intensity for e in episodes) / weight if weight > 0 else 0.0
            out.append(
                OpenMemory(
                    key,
                    subject,
                    relation,
                    reason,
                    len(episodes),
                    intensity,
                    valence,
                    max(e.tick for e in episodes),
                    self.monitor.pressure(key, moment, intensity),
                )
            )
        out.sort(key=lambda m: (-m.pressure, -m.last_tick))
        return out

    def _ruminate(self, moment: float) -> Outcome:
        """يرجع إلى ما طفا في فراغه: أما زال لم يُحَلّ؟ فإن انحلّ فمكافأةٌ وارتياح، وإلا فجهدٌ يسير — والذكرى نفسُها تبقى
        «حاضرةً» فتتقدّم في تعلّمه (`study_focus`) وفي حواره مع نفسه (`reflect`). لا كلامَ هنا ولا ذكرى ولا تدريب."""
        key = self.monitor.present(moment)
        if key is None:
            return Outcome()
        still_open = any(m.key == key for m in self.open_memories(moment))
        relief = self.monitor.pressure(key, moment)
        worried = self.monitor.valence(key) < 0
        self.monitor.recalled(key, moment)
        return recalled_outcome(not still_open, relief=relief, worried=worried)

    def study_focus(self, limit: int = 2, now: float | None = None) -> list[Gap]:
        """ما لم يُحَلّ ويُرجى أن يحلّه التعلّم — سؤالٌ لا يعرف جوابه، أو تصحيحٌ ضاع — الحاضرُ أوّلاً ثم الأشدُّ ضغطاً، وما لا
        ضغطَ له لا يُطلَب (لم يعد من الخارج). والنزاعُ بين قولَي أبيه لا يُطلَب: قراءةٌ لا تغلب كلامَه (`READ_MARGIN`).
        ومواضيعُ لـ`forage.graze(topics=)` بطريقه نفسِه: الإذنُ والمرشِّحُ ووسمُ «المقروء» كما في كلّ ما يقرؤه وحده."""
        moment = _wall_ms() if now is None else now
        present = self.monitor.present(moment)
        wanted = [m for m in self.open_memories(moment) if m.reason in (UNKNOWN, LOST) and m.pressure > 0]
        wanted.sort(key=lambda m: (m.key != present, -m.pressure))
        return [
            Gap(
                word=m.subject,
                shown=self.lexicon.as_said(m.subject) or self.lexicon.pretty(m.subject) or m.subject,
                why=UNRESOLVED_TOPIC,
                weight=0.5 + 0.5 * m.pressure,
            )
            for m in wanted[: max(0, limit)]
        ]

    def monitor_view(self, now: float | None = None, limit: int = 12) -> list[dict[str, Any]]:
        """ما يراه رقيبُه — أرقامٌ لبطاقة «دماغه» للمطوّر، لا كلامٌ له."""
        moment = _wall_ms() if now is None else now
        reasons = {m.key: m for m in self.open_memories(moment)}
        present = self.monitor.present(moment)
        rows = self.monitor.rows(moment, {k: m.pressure for k, m in reasons.items()}, limit)
        out: list[dict[str, Any]] = []
        for row in rows:
            subject, relation = split_key(row.key)
            memory = reasons.get(row.key)
            out.append(
                {
                    "shown": self.lexicon.as_said(subject) or subject,
                    "relation": relation,
                    "reason": memory.reason if memory else "",
                    "outer": row.outer,
                    "inner": row.inner,
                    "intensity": row.intensity,
                    "valence": row.valence,
                    "recalls": row.recalls,
                    "pressure": row.pressure,
                    "present": row.key == present,
                }
            )
        return out

    def _seed_monitor(self) -> None:
        """دماغٌ حُفظ قبل الرقيب: يُبذَر مرّةً من ذكرياته الحاضرة — كلُّ ذكرى بمفتاحٍ عودةٌ من الخارج (`Monitor.seed`)."""
        counts: dict[str, tuple[int, float, float]] = {}
        for episode in self.hippocampus.all:
            key = self._memory_key(episode)
            if key is None:
                continue
            count, intensity, valence = counts.get(key, (0, 0.0, 0.0))
            if episode.intensity > intensity:
                intensity, valence = episode.intensity, episode.valence
            counts[key] = (count + 1, intensity, valence)
        self.monitor.seed(counts, _wall_ms())

    def _read_keys(self) -> set[str]:
        """مفاتيحُ ما قرأه (الموضوع والعلاقة) — به يُعرَف ما حفظه وحده في جولة تعلّم. ومعه ما ينتظر على رفّ مكتبته
        (المرحلة ٤): ما قرأه وحده لا يدخل جُداريَّه قبل أن يُصادَف، فلا يُعرَف من الجُداري وحده."""
        return {
            f"{record.main.subject}\t{record.relation}"
            for record in self.parietal.memory_records()
            if record.main.taught_by == READ_SOURCE
        } | {f"{subject}\t{relation}" for subject, relation in self.library.staged_keys()}

    def _share_text(self, key: str, *, shami: bool) -> str | None:
        """ما يقوله حين يشارك ما عرفه وحده — الحقيقةُ كما هي في ذاكرته الآن، ومن أين قرأها، بلهجة الظنّ (المقروءُ لا يبلغ
        اليقين). ولا عبارةَ عن داخله ولا سؤالَ مسرحيّاً (2026-10-18، مبدأ «لا تمثيل»)، وما غاب من ذاكرته لا يُقال (None).

        وما ينتظر على الرفّ يُوحَّد حين يُشارَك: أبوه يراه الآن فيصحّحه إن أخطأ — وذاك معنى «صادفه» (المرحلة ٤)."""
        subject, _, relation = key.partition("\t")
        if self.parietal.lookup(subject, relation or "جنس") is None:  # type: ignore[arg-type]
            self._promote_staged([subject])
        fact = self.parietal.lookup(subject, relation or "جنس")  # type: ignore[arg-type]
        if fact is None:
            return None
        said = self.lexicon.as_said(fact.subject) or fact.subject
        obj = self.lexicon.pretty(fact.object) or fact.object
        where = self.credibility.source_of(fact.subject)
        origin = (f" من {where}" if where else "")
        return f"قريت{origin}: أتوقّع {said} {obj}" if shami else f"قرأتُ{origin}: أتوقّع أنّ {said} {obj}"

    async def _study_alone(self) -> int:
        """يتعلّم من الويب بلا مضيف: منهجُ الإنترنت في أساسه، ثم أشدُّ فجواته. يعيد كم حقيقةً حفظ."""
        from .core.forage import graze

        # وما لم يُحَلّ ويُرجى أن يحلّه التعلّم يُطلَب أوّلاً — دافعُ الفهم يصير سلوكاً (`study_focus`)
        focus = self.study_focus(2)
        asked = {gap.word for gap in focus}
        topics = [*focus, *(t for t in self.internet_curriculum(2) if t.word not in asked)]
        card = await graze(
            self,
            self.appetite,
            rounds=len(topics) or 1,
            judge=False,
            topics=topics or None,
            accept=self.autonomous_accepts,
        )
        return card.kept

    def source_report(self) -> list[SourceRow]:
        """سجلُّ صدق مصادره كما حسبه بنفسه: ما أخذ من كلٍّ، وما صُدِّق فيه ونوزع وصُحِّح، وحضورُه."""
        return self.credibility.report()

    def speech_act(self, text: str, *, working: bool = False, at: float | None = None) -> SpeechAct:
        """ما نوعُ ما قيل له: سؤالٌ يُجيبه، أم أمرٌ ينفّذه (أو لا يقدر عليه)، أم كلامٌ غيرُهما — **يعرفه بنفسه**.

        قرارُ شبكةٍ (`core/speech_act.py`) لا نمط: تولد تحسب ما كانت تحسبه أنماطُ الأوامر، وتتعلّم من تصحيحه
        (`correct_speech_act`). و`working`: أيعمل شيئاً الآن في الخلفية — فـ«كفى» حينها أمرٌ بالتوقّف. ويُذكَر القرارُ
        ليقع عليه التصحيحُ التالي؛ ولا يُكتَب في دماغه شيءٌ بالقرار وحده.
        """
        return self.speech_acts.heard(text, working=working, at=_now_ms() if at is None else at)

    def correct_speech_act(self, text: str, at: float | None = None) -> Correction | None:
        """«هذا سؤال»، «هذا أمر»، «قصدي ابحث عن…»، «مو أمر»: إن كان `text` تصحيحاً لنوع آخر ما قيل له تعلّم منه
        وأعاد ما يُعاد به. وإلا None ولا يمسّ شيئاً.
        """
        return self.speech_acts.correct(text, at=_now_ms() if at is None else at)

    def observe_writing(self, text: str) -> None:
        """رسالةٌ من محدِّثه كما كتبها: يتعلّم منها عادتَه في همزة الألف والتشكيل (`core/orthography.py`)."""
        self.orthography.observe(text)

    def write(self, text: str) -> str:
        """ما يقوله مكتوباً بعادة محدِّثه — «اتوقع» لمن يكتب «اتوقع». للعرض وحده: جوابُ `hear` نفسُه بإملائه."""
        return self.orthography.write(text)

    def reflect(self) -> Reflection:
        """يكلّم نفسه ويناقشها: حوارٌ بين صوتين من ذاكرته + أسئلةٌ يريد أن يسألها أباه — **بلا تعلّم**.

        قراءةٌ محضة كـ`self_report`: لا `hear` ولا ذكرى ولا مكافأة ولا كتابةَ في أيّ فصّ (انظر `core/reflection.py`). وعدّادُ التدوير
        `_reflections` ليس من حالته المحفوظة: يبدأ من الصفر كلَّ إقلاع، فلا رفعَ لـ`BRAIN_STATE_VERSION`.
        """
        facts = [
            MemoryFact(
                subject=record.main.subject,
                relation=record.relation,
                object=record.main.object,
                confidence=record.main.confidence,
                source=record.main.taught_by,
                alt_object=record.alt.object if record.alt else None,
                alt_confidence=record.alt.confidence if record.alt else 0.0,
            )
            for record in self.parietal.memory_records()
        ]
        self._reflections += 1
        # وما يضغط عند رقيبه يتقدّم على التدوير: ضغطُه، والحاضرُ (ما طفا أو رجع إليه) فوقه
        moment = _wall_ms()
        present = self.monitor.present(moment)
        pressing = {m.key: m.pressure + (1.0 if m.key == present else 0.0) for m in self.open_memories(moment)}

        def priority(fact: MemoryFact) -> float:
            return pressing.get(memory_key(self.parietal.key_of(fact.subject), fact.relation), 0.0)

        return reflect_on(
            facts,
            [gap.word for gap in self.wants().wants],
            shami=self.broca.speaks_shami,
            turn=self._reflections - 1,
            shown=lambda word: self.lexicon.pretty(word) or word,
            priority=priority if pressing else None,
        )

    def self_report(self) -> SelfReport:
        """ما يعرفه عن نفسه الآن، مشتقّاً لا مخزَّناً — انظر `core/selfmodel.py`.

        قراءةٌ محضة: لا تُدرِّب شيئاً ولا تخزّن ذكرى (درسُ `self_judge`).
        """
        return self_report_of(self.metrics, self.wants(), self._accel.unit)

    def _source_of(self, word: str) -> Source:
        """من أين جاءه هذا الموضوع؟ أبوه، أم الميراث، أم قراءتُه — أو `None` إن لم يعرفه.

        والأبُ أوّلاً: كلمتُه تعلو الميراثَ والمقروءَ (`WEAKER_SOURCES`)، فلو اجتمعت مع
        غيرها فهو من علّمه. ثم المقروءُ قبل الميراث: ما قرأه بعد ميراثه أحدثُ عهداً.
        """
        found = self.parietal.lookup_all(word)
        if not found:
            return None
        sources = {item.fact.taught_by for item in found}
        if "أبوه" in sources:
            return "father"
        if READ_SOURCE in sources:
            return "read"
        if HERITAGE_SOURCE in sources:
            return "heritage"
        return "other"

    def _evidence_of(self, fact: Fact | None, relation: RelationKind) -> tuple[int, int]:
        """كم ذكرى ولّدت هذه الحقيقةَ بمحمولها هذا، وكم ليلةً ثبّتها النوم — `(0, 0)` بلا حقيقةٍ أو بلا ربط. أعدادٌ من الجُداري."""
        if fact is None:
            return 0, 0
        return (
            len(self.parietal.episodes_of(fact.subject, relation, fact.object)),
            self.parietal.consolidated_times(fact.subject, relation, fact.object),
        )

    def _complement_of(self, subject: str, verb: str) -> str | None:
        """مفعولُ الفعل كما قاله الأب: من ذكرى الدرس التي ولّدت الحقيقة (الأحدثُ أولاً) — قراءةٌ محضة بلا حالةٍ جديدة."""
        ids = self.parietal.episodes_of(subject, "فعل", verb)
        if not ids:
            return None
        alive = {episode.id: episode for episode in self.hippocampus.all if episode.id in ids}
        for i in reversed(ids):
            episode = alive.get(i)
            found = self.syntax.verb_complement(episode.tokens) if episode is not None else None
            if found is not None and self.parietal.key_of(found[0]) == self.parietal.key_of(verb):
                return found[1]
        return None

    def _origin_of(self, word: str) -> Origin | None:
        """أصلُ ما يعرفه عن هذا الموضوع: ذكرياتُه وليالي تثبيته، من الجُداري ثم الحُصين — قراءةٌ محضة بلا حالةٍ جديدة.

        والعددان من الجُداري (يبقيان وإن نُسيت الذكرى)، والصفوفُ مما بقي حيّاً في الحُصين. ولا ذكرى ولا ليلةَ ← `None`
        (الميراثُ والمقروءُ بلا ذكرى: لا يُختلَق لهما أصل).
        """
        ids: set[int] = set()
        nights = 0
        for item in self.parietal.lookup_all(word):
            ids.update(self.parietal.episodes_of(word, item.relation, item.fact.object))
            nights += self.parietal.consolidated_times(word, item.relation, item.fact.object)
        if not ids and not nights:
            return None
        wanted = sorted(ids)[-ORIGIN_ROWS:]
        alive = {episode.id: episode for episode in self.hippocampus.all if episode.id in ids}
        rows = tuple(
            OriginRow(episode.id, episode.tick, episode.replays, episode.said)
            for i in wanted
            if (episode := alive.get(i)) is not None
        )
        return Origin(episodes=len(ids), nights=nights, rows=rows)

    @property
    def compute(self) -> ComputeReport:
        return ComputeReport(self._accel.unit, self._accel.describe_ar, self._accel.details)

    @property
    def ticks(self) -> int:
        return self._ticks

    @property
    def lessons_since_sleep(self) -> int:
        """كم درساً لم يُثبَّت بنوم — به تعرف نافذةُ الصيانة (`web/app.py`) أيستحقّ نومةً وكم دورة."""
        return self._lessons_since_sleep

    # ————— الدبقيّات: الحارسُ الذي يقف لينظّف (2026-10-01) —————

    def lobe_table(self) -> dict[str, Any]:
        """الفصوصُ بأسمائها كما في اللقطة — يمشي عليها الحارسُ ليجد الشبكاتِ ويستعيد فصّاً وحده."""
        return {
            "brainstem": self.brainstem,
            "lexicon": self.lexicon,
            "thalamus": self.thalamus,
            "temporal": self.temporal,
            "hippocampus": self.hippocampus,
            "parietal": self.parietal,
            "amygdala": self.amygdala,
            "hypothalamus": self.hypothalamus,
            "insula": self.insula,
            "cingulate": self.cingulate,
            "emotion": self.emotion,
            "basalGanglia": self.basal_ganglia,
            "prefrontal": self.prefrontal,
            "cerebellum": self.cerebellum,
            "syntax": self.syntax,
            "broca": self.broca,
            "visualCortex": self.visual_cortex,
            "auditoryCortex": self.auditory_cortex,
            "somatosensory": self.somatosensory,
            "inferotemporal": self.inferotemporal,
            "entorhinal": self.entorhinal,
            "nucleusAccumbens": self.nucleus_accumbens,
            "anticipation": self.anticipation,
            "orbitofrontal": self.orbitofrontal,
            "library": self.library,
            "appetite": self.appetite,
            "conversation": self.conversation,
            "credibility": self.credibility,
            "will": self.will,
            "certainty": self.certainty,
            "speechActs": self.speech_acts,
            "orthography": self.orthography,
        }

    def needs_review(self, now_ms: float | None = None) -> bool:
        """أتستحقّ المراجعةُ أن تُعرَض على إرادته أو تُفرَض؟ محفِّزٌ معلَّق، أو مضت فترتُها، أو ضاقت ذاكرتُه العرضية."""
        moment = _wall_ms() if now_ms is None else now_ms
        pressure = self.hippocampus.count >= MEMORY_PRESSURE * self.hippocampus.capacity
        return self.glia.due(moment) or pressure

    async def review_self(self, *, clean: bool = True, exam: bool = True) -> GliaReport:
        """يقف ليفحص دماغه وينظّفه — `core/glia.py`. والقفلُ عند المنادي، ويحفظ بعدها."""
        report = await glia_review(self, self._storage, clean=clean, exam=exam)
        await self.save()
        return report

    async def rehearse(self, count: int = FATHER_SAMPLE) -> Rehearsal:
        """تمرينٌ على دروس أبيه (البند ٤٫٤): يسأل نسخةً منه ويعيد ما أصاب وما أخفق — قياسٌ لا تدريب."""
        return await glia_rehearse(self, count)

    @property
    def lessons(self) -> int:
        return self._lessons

    @property
    def facts(self) -> Sequence[Fact]:
        """حقائقه كلها بمصادرها — يُعرَف بها ما وُرِث وما علّمه أبوه."""
        return self.parietal.facts

    @property
    def mood(self) -> Feelings:
        """ما يشعر به الآن: الستّة الأساسية والأربعة المركَّبة، بشدّاتها."""
        return self.emotion.feelings

    @property
    def mood_list(self) -> list[Any]:
        """قائمة مشاعره للعرض — أساسيّها ثم معقّدها."""
        return self.emotion.list()

    @property
    def dialect_ar(self) -> str:
        return self.broca.dialect_ar

    @property
    def lobes(self) -> list[LobeInfo]:
        """خريطة الدماغ كما تُعرض للأب: كل فص ووظيفته.

        و«كلُّ» هنا تُؤخذ على ظاهرها. كانت هذه القائمة تُسقط ثلاثة فصوصٍ مبنيّةٍ
        عاملة — القشرة الانتورينالية ونواة المتكأ والقشرة المدارية الجبهية —
        فكان الأب يرى إحدى وعشرين ويملك أربعاً وعشرين. ومنها انتقل النقص إلى
        README. فحارسُ `test_readme.py` يقارن هذه القائمة بما رُكّب فعلاً.
        """
        everyone = [
            self.brainstem, self.lexicon, self.thalamus, self.temporal, self.hippocampus,
            self.entorhinal, self.parietal, self.amygdala, self.hypothalamus, self.insula,
            self.cingulate, self.emotion, self.basal_ganglia, self.nucleus_accumbens, self.anticipation,
            self.prefrontal, self.orbitofrontal, self.cerebellum, self.broca,
            self.visual_cortex, self.auditory_cortex, self.somatosensory, self.inferotemporal,
            self.syntax,
        ]
        return [LobeInfo(lobe.name, lobe.ar, lobe.role) for lobe in everyone]

    # ————— الميراث —————

    async def inherit(self, *, keep: bool = False) -> InheritResult:
        """الميراث: عربيةُ محيطه قبل أن يعلّمه أبوه.

        لا يمرّ على دورة النبضة كاملة بل على المسار المعرفي منها وحده — لا ذكريات
        تُخزَّن ولا أحكام تُحسَب ولا كلام يُقال. والسبب أن الميراث ليس حواراً جرى:
        لو خُزِّن ذكرياتٍ لظنّ زبير أن أباه قال له مئتي جملة لم يقلها، ولاختلط
        عليه من علّمه.

        ويُوسَم كل ما وُرِث بمصدره، فيبقى الفصل بين ميراثه وتعليم أبيه قائماً في
        سجل نموّه إلى الأبد.

        و`keep` لدماغٍ عاش قبله (`renew_heritage`): يُتخطّى كلُّ موضوعٍ له حقيقةٌ في خزانتها
        أياً كان مصدرُها — كما في `inherit_supplement` — فلا يُكتب «الميراث» فوق ما علّمه أبوه.
        """
        started = _now_ms()
        vocab_before = self.lexicon.size
        facts_before = len(self.parietal.facts)

        # وكلُّ حقيقةٍ مرّةً واحدة: الميراثُ الثاني أعاد ١٠٢ حقيقةً من الأول بنصّها، فكانت المكرَّرةُ تبلغ ٠٫٧٤
        # والمفردةُ ٠٫٦ («حلب» أوثقُ من «دمشق» بلا سبب)، وتُعدّ كلماتُها مسموعةً مرّتين (2026-09-23). والقائمةُ تبقى كما
        # هي بقصد: `HERITAGE_VERSION` لا يُرفَع لأجل هذا (انظر `heritage.py`)، والأدمغةُ الموروثةُ قبله لا تُمسّ.
        for entry in dict.fromkeys(HERITAGE_FACTS):
            subject, obj = entry[0], entry[1]
            relation = entry[2] if len(entry) > 2 else None
            # تُمرَّر الجملة على الحاسّة أولاً لا على المعجم مباشرة: بها تُسجَّل
            # صور الكلمات كما تُكتب («تفاحة» لا «تفاحه») فيتكلّم بإملاء صحيح،
            # وتنمو مفرداته كما تنمو بالسماع. والعدُّ في عدّاد الميراث لا في «ما سمعه من أبيه».
            percept = self.lexicon.perceive(f"{subject} {obj}", True, inherited=True)
            bound = self.parietal.bind(percept, "TEACH_FACT")
            # والنحو يسدّ ما يعجز عنه الرابط: «العصفور يطير» فعلٌ لا يقبله الرابط
            # جملةً اسمية، وهو موروثٌ صحيح يجب أن يصل.
            parsed = self.syntax.parse(percept)
            s = bound.subject or parsed.topic
            o = bound.object or parsed.comment
            if not s or not o:
                continue
            kind = relation or parsed.relation or "جنس"
            if keep and self.parietal.lookup(s, kind) is not None:
                continue
            self.parietal.learn_fact(s, o, 0, HERITAGE_SOURCE, kind)
            a = self.lexicon.id_of(s)
            c = self.lexicon.id_of(o)
            if a >= 0 and c >= 0:
                self.lexicon.embedding.associate(a, c, 0.03)

        # القصد الموروث أنفع من المفردات: به يفهم ماذا يُراد منه من أول رسالة،
        # بدل أن يتعلّمه على حساب أبيه في عشرين درساً أولى.
        prepared = []
        for sentence, intent in HERITAGE_INTENTS:
            percept = self.lexicon.perceive(sentence, True, inherited=True)
            gate = self.thalamus.gate(percept, self.hypothalamus.state, self._compute)
            prepared.append((percept, gate.bag.copy(), intent))
        for _ in range(HERITAGE_EPOCHS):
            for percept, bag, intent in prepared:
                self.temporal.teach_intent(percept, bag, intent, 0.03)

        self._heritage_version = HERITAGE_VERSION
        await self.save()

        return InheritResult(
            words=self.lexicon.size - vocab_before,
            facts=len(self.parietal.facts) - facts_before,
            intents=len(HERITAGE_INTENTS),
            ms=_round2(_now_ms() - started),
        )

    async def renew_heritage(self) -> InheritResult:
        """يبدّل أساسَه القديم بالأساس الفصيح — **بنسخةٍ قبله**، ولا يمسّ إلا ما ورثه.

        طلبُ صاحب المشروع (2026-09-24): «صفّر أساسه التعليمي وخلّ تعليمه عربياً فصيحاً»، واختار
        «امسح الموروث منه بنسخة». فعلى دماغٍ ورث أساساً أقدم، أوّلَ ما يُفتح:

         ١) يُكتب الدماغُ كلُّه كما هو في `HERITAGE_BACKUP_KEY` قبل أن يُمسّ شيء — ويُسترجَع من
            تبويب «نموّه».
         ٢) يُسقَط كلُّ محمولٍ مصدرُه «الميراث» (`Parietal.forget_source`)؛ وما علّمه الأبُ أو قرأه
            باقٍ كما هو، ومعجمُه وذكرياتُه وشبكاتُه لا تُمسّ.
         ٣) يُورَّث الأساسُ الجديد **بلا كتابةٍ فوق شيء** (`inherit(keep=True)`)، ويُعاد الإضافيُّ بعده
            (`create` ← `inherit_supplement`، فنسختُه رُفعت معه).
        """
        await self._storage.write(HERITAGE_BACKUP_KEY, self.serialize())
        dropped = self.parietal.forget_source(HERITAGE_SOURCE)
        self._heritage_supplement = 0
        result = await self.inherit(keep=True)
        result.dropped = dropped
        return result

    async def inherit_supplement(self) -> InheritResult:
        """الميراثُ الإضافي: ما زِيد على الميراث بعد أن وُرِث — **بلا كتابةٍ فوق شيء**.

        وهو بابٌ آخر لا `inherit()` مرّةً ثانية، وقِيس لِمَ: إعادةُ التوريث تكتب
        `taught_by = الميراث` فوق ما علّمه الأبُ إن تطابق المحمول، فتُمحى نسبتُه وتعلو
        ثقتُه. هنا يُتخطّى كلُّ موضوعٍ له حقيقةٌ في خزانته أياً كان مصدرُها — فما علّمه
        الأبُ أو قرأه أو ورثه يبقى كما هو، وتُضاف الأسماءُ الجديدة وحدها.

        ولا تمرّ على القصد الموروث (لا تدريب للفص الصدغي): كلماتٌ لا أحكام.
        """
        started = _now_ms()
        vocab_before = self.lexicon.size
        facts_before = len(self.parietal.facts)

        for entry in HERITAGE_SUPPLEMENT_ALL:
            subject, obj = entry[0], entry[1]
            relation = entry[2] if len(entry) > 2 else None
            percept = self.lexicon.perceive(f"{subject} {obj}", True, inherited=True)
            bound = self.parietal.bind(percept, "TEACH_FACT")
            parsed = self.syntax.parse(percept)
            s = bound.subject or parsed.topic
            o = bound.object or parsed.comment
            if not s or not o:
                continue
            kind = relation or parsed.relation or "جنس"
            if self.parietal.lookup(s, kind) is not None:
                continue  # لهذا الموضوع حقيقةٌ فلا يُكتب فوقها
            self.parietal.learn_fact(s, o, 0, HERITAGE_SOURCE, kind)
            a = self.lexicon.id_of(s)
            c = self.lexicon.id_of(o)
            if a >= 0 and c >= 0:
                self.lexicon.embedding.associate(a, c, 0.03)

        self._heritage_supplement = HERITAGE_SUPPLEMENT_VERSION
        await self.save()
        return InheritResult(
            words=self.lexicon.size - vocab_before,
            facts=len(self.parietal.facts) - facts_before,
            intents=0,
            ms=_round2(_now_ms() - started),
        )

    # ————— الحواسّ: ما يصل قبل أن يُقال شيء —————
    #
    # تُستدعى هذه من التطبيق مع كل إطار كاميرا أو مقطع صوت أو لمسة، وهي أسرع من
    # النبضة بكثير: العين ترى ثلاثين مرة في الثانية والكلام يأتي مرة في دقيقة.
    # فلا تُشغّل دورة الدماغ كلها، بل تُحدّث ما يراه ويسمعه ويحسّه فحسب.

    def see(self, frame: RawFrame, at: float | None = None) -> SeeResult:
        """يرى: إطار كاميرا واحد. يعيد ما رآه وما عرفه فيه إن عرف."""
        moment = _wall_ms() if at is None else at
        percept = self.visual_cortex.see(transduce_vision(frame))
        self._last_vision = _Sensed(percept, moment)
        # شحن الخلية النبضية بمعدّل العين لا بمعدّل الكلام: هنا يتراكم البروز
        # الخافت المُلحّ حتى يعبر، وهنا يتسرّب البروز الخافت العابر فلا يعبر.
        self.thalamus.excite("vision", percept.salience, moment)
        recognized = self.inferotemporal.recognize(percept.features)
        return SeeResult(percept.salience, percept.motion, percept.dark, recognized)

    def look_at(self, name: str, frame: RawFrame, at: float | None = None) -> LookResult:
        """ينظر إلى صورةٍ ويُقال له ما هي — فيقرن الشكل بالاسم.

        وهذا هو طريقُ «أرِه الشيء وسمِّه» الذي في `hear()` نفسُه، مأخوذاً من
        طرفه الآخر: هناك يُشير الأب بالكاميرا ويسمّي بلسانه، وهنا تجيء الصورة
        من الشبكة ويجيء الاسمُ معها. والفصّان لا يعلمان بالفرق ولا ينبغي: عينٌ
        ترى شكلاً، وقشرةٌ تقرنه باسم — كما في الحالين.

        **والمنظرُ الخالي لا يُتعلَّم منه**: صورةٌ مظلمة أو بيضاء بلا حدود
        تُنتج وصفاً هندسياً قريباً من الصفر، ولو حُفظ لصار «نموذج» اسمٍ يُشبه
        كلَّ شيءٍ فارغ بعده. فيُردّ ويُقال إنه رُدّ، ولا يُدَّعى تعلّمٌ لم يقع.
        """
        moment = _wall_ms() if at is None else at
        percept = self.visual_cortex.see(transduce_vision(frame))
        self._last_vision = _Sensed(percept, moment)
        self.thalamus.excite("vision", percept.salience, moment)

        # ما كان يعرفه قبل أن يُسمَّى له: به يُفصَل التثبيتُ عن التعلّم الجديد
        before = self.inferotemporal.recognize(percept.features)
        knew = before.name if before is not None else None

        worth = not percept.dark and percept.salience >= MIN_LOOK_SALIENCE
        if worth:
            self.inferotemporal.teach(name, percept.features, self._ticks)

        return LookResult(
            name=name,
            knew=knew,
            learned=worth,
            salience=percept.salience,
            dark=percept.dark,
            known_count=self.inferotemporal.known_count,
        )

    def listen(self, audio: RawAudio, at: float | None = None) -> ListenResult:
        """يسمع: مقطع صوت واحد. لا يفهم حروفاً — يعرف نوع الصوت ونبرته."""
        moment = _wall_ms() if at is None else at
        percept = self.auditory_cortex.listen(transduce_audio(audio))
        self._last_hearing = _Sensed(percept, moment)
        self.thalamus.excite("hearing", percept.salience, moment)
        return ListenResult(
            kind=percept.kind,
            loudness=percept.loudness,
            pitch_hz=percept.pitch_hz,
            familiarity=self.auditory_cortex.familiarity(percept.pitch_hz),
        )

    def feel(
        self, touch: RawTouch | None, body: RawBody | None, at: float | None = None
    ) -> FeelResult:
        """يحسّ: لمسة أو حركة جهاز.

        والإحساس يمرّ على اللوزة فوراً لا في النبضة التالية: الهزّ العنيف يُوسَم
        سلباً ساعتَه كما يفعل الألم، ولا ينتظر أن يُكلَّم زبير حتى يتأذّى.
        """
        moment = _wall_ms() if at is None else at
        percept = self.somatosensory.feel(transduce_body(touch, body))
        self._last_body = _Sensed(percept, moment)
        # جسدُه **قبل** هذا الإحساس: إندورفينُ كربٍ سابق يُخمد ألمَ هذه الهزّة، وإندورفينُها هي يأتي بعد أن يعبر ألمُها
        before = self._soma(moment)
        # وجهازُه العصبي يقرأ اللمسةَ نفسها بفيزيائها: Piezo2 والمسحُ وألياف C اللمسية، والهزُّ إنذارٌ للوزة
        self.nervous.on_touch(
            moment,
            x=touch.x if touch is not None else 0.0,
            y=touch.y if touch is not None else 0.0,
            force=touch.force if touch is not None else 0.0,
            duration_ms=touch.duration_ms if touch is not None else 0.0,
            shake=percept.intensity if percept.innate_valence < -0.1 else 0.0,
        )
        # الطريق القصير: يشعر قبل أن يفهم. المشاعر تُستدعى في كل إحساس لا عند
        # الشديد وحده، لأنها هي التي تُميّز المباغت من المستمرّ — وذاك فرق الخوف
        # من الاشمئزاز، ولا يُعرَف إلا بمقارنة الإحساس بما قبله.
        self.emotion.startled(percept.innate_valence, before)
        if abs(percept.innate_valence) > 0.25:
            # الوسم على متجه الإحساس نفسه: تجربةٌ جسدية تُقترن بحالتها لا بكلام
            meaning = self._embed_body(percept)
            self.amygdala.condition(
                meaning, percept.innate_valence, 0.03 * self.emotion.imprint
            )
        return FeelResult(percept.kind, percept.intensity, percept.innate_valence)

    def _lesson_relation(self, pending: PendingJudgement, subject: str) -> RelationKind | None:
        """الخزانةُ التي حُفظ فيها الدرسُ المعلَّق فعلاً — إن كان التصحيحُ عن موضوعه نفسِه وما زال محمولُه فيها."""
        if not pending.subject or not pending.object:
            return None
        key = self.parietal.key_of(pending.subject)
        if key != self.parietal.key_of(subject):
            return None
        said = self.parietal.key_of(pending.object)
        for relation in RELATION_KINDS:
            fact = self.parietal.lookup(key, relation)
            if fact is not None and self.parietal.key_of(fact.object) == said:
                return relation
        return None

    def _soma(self, moment: float) -> Soma:
        """ما تقرؤه الجزيرةُ من جهازه العصبي الآن، بلغة فصّ المشاعر (الفصُّ لا يستورد الجهاز)."""
        felt = self.nervous.bodily(moment)
        return Soma(arousal=felt.arousal, bond=felt.bond, relief=felt.relief, stress=felt.stress)

    def _embodied(self, moment: float, feelings: Feelings) -> None:
        """ما يشعر به يدفع جسدَه: الخوفُ والغضبُ خفقاناً، والحزنُ والخوفُ كورتيزولاً (`NervousSystem.on_feelings`)."""
        basic = feelings.basic
        self.nervous.on_feelings(
            moment,
            fear=basic.get("خوف", 0.0),
            anger=basic.get("غضب", 0.0),
            sadness=basic.get("حزن", 0.0),
            joy=basic.get("سعادة", 0.0),
        )

    def _sense_dynamics(self, moment: float) -> None:
        """تلحق الديناميكا بالزمن، ثم تأخذ جسدَه وحاجاتِه الحاضرة مدخلاً (`dynamics/`). قراءةٌ لآلياته لا حاجاتٌ ثانية."""
        felt = self.nervous.vitals(moment)
        fields = {name: float(getattr(felt, name)) for name in felt.__slots__}
        fields["dopamine_nm"] = float(self.nervous.modulators.dopamine_nm)
        vitals = vitals_of(
            self.brainstem.arousal, self.will.needs(), puzzled=self._puzzled, worried=self._worried
        )
        self.dynamics.sense(moment, fields, vitals)

    def _embed_body(self, percept: SomaticPercept) -> Vec:
        """يُسقِط الإحساس الجسدي في فضاء المعنى كي تفهمه اللوزة كما تفهم الكلام."""
        meaning = vec(DIMS.meaning)
        n = min(percept.features.size, meaning.size)
        meaning[:n] = percept.features[:n]
        return meaning

    def _remembered_intent(
        self,
        guessed: Intent,
        learned_pair: tuple[str, str] | None,
        introduced: bool,
        request: Request,
    ) -> Intent:
        """القصدُ الذي تحمله الذكرى إلى النوم — **ما ثبت بالبنية** لا ما خمّنه المصنِّف وحدَه.

        النومُ يُدرِّب الفصَّ الصدغي على `episode.intent`. وكان يحمل تخمينَ المصنِّف نفسه في لحظته، فيُدرَّب
        المصنِّفُ على ما قاله هو: قِيس على مسار الجوال أن «الفيل هو كبير» و«الجمل هو صبور» خرجتا GREET (وهو
        يحفظهما حقيقتين) ثم **صارت «البحر واسع» نفسُها GREET بعد خمس نومات** — إشاعةُ خطئه بتدريبه على خطئه.
        فما حُفظ حقيقةً فهو تعليم، وما قرأه النحو مدحاً أو تصحيحاً أو تحيةً أو سؤالاً فذاك — والباقي
        تخمينُه كما هو. (القرارُ للبنية والجداول المغلقة؛ المصنِّفُ يتعلّم منهما لا العكس.)
        """
        if introduced:
            return "TEACH_NAME"
        if learned_pair is not None:
            return guessed if guessed in ("TEACH_FACT", "TEACH_WORD", "TEACH_NAME") else "TEACH_FACT"
        if request == "تحية":
            return "GREET"
        if request == "مدح":
            return "PRAISE"
        if request == "تصحيح":
            return "CORRECT"
        if request in ASKS_KNOWLEDGE:
            return "ASK"
        return guessed

    def _fresh[T](self, slot: _Sensed[T] | None, now: float) -> T | None:
        """أما زال ما رآه طازجاً؟ خمس ثوانٍ: أطول من ذلك ليس «الآن»."""
        if slot is None:
            return None
        return slot.percept if now - slot.at <= FRESH_MS else None

    async def _semantic_generalize(self, topic: str, wanted: RelationKind | None) -> Generalization | None:
        """تعميمٌ بالمعنى حين يعجز المطابقُ الدقيق والتعميمُ الإملائي معاً.

        و«الذكاء الاصطناعي» و«ذكاء اصطناعي» مفهومٌ واحد لا يفرّق بينهما مفتاحُ
        الحقيقة (`Parietal.fact_key`) ولا الشبهُ الإملائي (ثلاثيّات حروف) —
        كلاهما يقارن الحروف لا المعنى. هذا المصدر الثالث وحده يقارن المعنى،
        عبر جسر Kotlin (`zubair/brain/core/embed.py`).

        ولا مسار ثانٍ: خارج تطبيق أندرويد `best_embedder()` تعيد `None`
        فوراً — أداةُ الاختبار على الحاسوب وامتحانه وورقةُ جبهته لا يمسّها هذا
        المصدر بحال، ولا يتغيّر شيء ممّا يقيسونه.

        ومقصورٌ على «جنس»: هو نفس نطاق `Parietal.generalize`، ولا حقائقَ من
        علاقاتٍ أخرى تُقاس عليه.

        وتُستبعَد أجناسُ `SEMANTIC_UNRELIABLE_GENERA` من المرشَّحين قبل أي حساب متجه — قِيست
        2026-09-22 (انظر تعليق `SEMANTIC_THRESHOLD` في `parietal.py`) فلم تُفرَّق عن العشوائي
        بهذا التمثيل، فتصفيتُها هنا أوفر (لا تُهدَر عبَرات تضمينٍ على مرشَّحٍ لن يُقبل أصلاً)
        وأوضح من ترك القرار لعتبةٍ لا تُميّزه.
        """
        if wanted != "جنس":
            return None
        embedder = await best_embedder()
        if embedder is None:
            return None
        candidates = [
            c for c in self.parietal.category_facts() if c.object not in SEMANTIC_UNRELIABLE_KEYS
        ]
        if not candidates:
            return None
        query = await embedder.embed(topic, cache_key=topic)
        if query is None:
            return None
        pairs: list[tuple[Fact, Vec]] = []
        for candidate in candidates:
            vector = await embedder.embed(candidate.subject, cache_key=candidate.subject)
            if vector is not None:
                pairs.append((candidate, vector))
        return self.parietal.semantic_generalize(topic, query, pairs)

    async def _meaning_vetoes(self, topic: str, guess: Generalization) -> bool:
        """أينقض المعنى نقلاً حرفياً؟ — لا يعمل إلا حيث يوجد نموذج التضمين (الجوال).

        ويُسكت عند العجز: تضمينٌ متعثّر أو أصلٌ مجهول لا يُنقَض به شيء (النقضُ ادّعاءٌ بأن المعنى
        يخالف، ولا ادّعاءَ بلا متجهين).
        """
        if guess.origin is None:
            return False
        embedder = await best_embedder()
        if embedder is None:
            return False
        query = await embedder.embed(topic, cache_key=topic)
        source = await embedder.embed(guess.origin, cache_key=guess.origin)
        if query is None or source is None:
            return False
        return cosine(query, source) < ORTHOGRAPHIC_VETO

    async def _semantic_synonym(self, topic: str, wanted: RelationKind | None) -> Generalization | None:
        """أهو موضوعٌ يعرفه أصلاً بلفظٍ آخر؟ — لا شبيهٌ يخمَّن له.

        والفرقُ عن `_semantic_generalize`: ذاك يقول «يشبه القطةَ بالمعنى فلعلّه
        حيوانٌ مثلها» — مقصورٌ على «جنس» لأن الصفة والسبب لا ينتقلان بالتشابه
        (انظر تعليق `Parietal.generalize`). وهذا يقول «هذا هو القطةُ نفسها
        بلفظٍ آخر» («هرّ»/«قطة») — فينتقل معه **أيّ** شيءٍ يعرفه عن القطة، لأن
        الاثنين شيءٌ واحد لا شيئان متشابهان. عتبتُه (`SYNONYM_THRESHOLD`) أعلى
        بكثير لهذا بعينه — انظر تعليقها في `parietal.py`.

        ولا مسار ثانٍ هنا كذلك: خارج تطبيق أندرويد `best_embedder()` تعيد
        `None` فوراً، فامتحانه وورقةُ جبهته وقياساتُ الحاسوب لا يمسّها هذا
        المصدر بحال.
        """
        if wanted is None:
            return None
        embedder = await best_embedder()
        if embedder is None:
            return None
        subjects = self.parietal.known_subjects()
        if not subjects:
            return None
        query = await embedder.embed(topic, cache_key=topic)
        if query is None:
            return None
        pairs: list[tuple[str, Vec]] = []
        for subject in subjects:
            vector = await embedder.embed(subject, cache_key=subject)
            if vector is not None:
                pairs.append((subject, vector))
        return self.parietal.synonym_lookup(topic, wanted, query, pairs)

    # ————— النبضة: من كلامك إلى كلامه —————

    def _names(self) -> set[str]:
        """الاسمان اللذان يُنادى بهما في هذا البيت: اسمُه، واسمُ أبيه إن علّمه إياه — مطبَّعين."""
        names = {normalize_arabic(self.name)}
        father = self.parietal.lookup(FATHER_NAME_KEY)
        if father is not None:
            names.add(father.object)
        return names - {""}

    def _split_vocative(self, text: str) -> str:
        """«ياباسل» و«يازبير» ملتصقتين ← «يا باسل» — للاسمين المعروفين وحدهما.

        والنداءُ الملتصق كان يُقرأ كلمةً واحدةً مجهولة: «ياباسل تعال» تُحفَظ `ياباسل ← تعال` حقيقةً مختلَقة
        (قِيس على مسار الجوال). ولا يُفصَل بالشكل وحده: «ياسمين» و«ياقوت» و«يانصيب» كلماتٌ لا نداءات — فلا
        يُفصَل إلا إن كان ما بعد «يا» اسمَ أبيه الذي علّمه إياه أو اسمَه هو.
        """
        names = self._names()
        if not names:
            return text

        def split(match: re.Match[str]) -> str:
            rest = match.group(1)
            return f"يا {rest}" if normalize_arabic(rest) in names else match.group(0)

        # حروفُ الاسم وحدها لا ما لصق به: «يازبير، الياقوت حجر» كانت تلتقط «زبير،» بفاصلتها فلا تطابق الاسم،
        # فتُحفَظ `يازبير ← ياقوت` ويضيع الدرس (قِيس 2026-09-23، ثلاثُ بذور).
        return re.sub(r"(?<!\S)يا([^\s\W\d_]+)", split, text)

    async def hear(self, text: str, at: float | None = None) -> TickOutput:
        text = self._split_vocative(text)
        moment = _wall_ms() if at is None else at
        trace: list[TraceStep] = []
        self._lesson = None

        def timed[T](lobe: Any, note: str, where: ComputeUnit, fn: Callable[[], T]) -> T:
            started = _now_ms()
            value = fn()
            trace.append(
                TraceStep(lobe.name, lobe.ar, note, where, _round2(_now_ms() - started))
            )
            return value

        # ١. جذع الدماغ: النبضة واليقظة والغياب
        vitals = timed(self.brainstem, "نبضة جديدة", "cpu", lambda: self.brainstem.tick(moment))
        self._ticks = vitals.ticks

        # ٢. الحاسّة: يقرأ حرفك وينمّي مفرداته بما سمع
        vocab_before = self.lexicon.size
        percept = timed(self.lexicon, "قرأ كلامك", "cpu", lambda: self.lexicon.perceive(text, True))
        # ولسانُك يُحسَب من رسالتك قبل أن يجيبها لا بعدها (2026-10-25): كان الجوابُ لا يرى علامات رسالته نفسِها، فيبقى
        # فصيحاً رسالةً زائدة ثم يتبدّل في وسط الحوار («لا أعرف ما هذا» ثم «ما بعرف شو هاد»)
        self.broca.learn_style(percept.raw)
        # ٢ب. ما قرأه وحده عن موضوعٍ ذكرتَه الآن يُوحَّد في معرفته قبل أن يُجيب (المرحلة ٤) — صادفه في حوارك
        promoted = self._promote_staged(percept.tokens)
        if promoted:
            trace.append(
                TraceStep(
                    self.parietal.name, self.parietal.ar,
                    f"وحّد من مكتبته {promoted} حقيقةً قرأها وحده وصادفها في كلامك", "cpu", 0,
                )
            )
        grown = self.lexicon.size - vocab_before
        if grown > 0:
            trace.append(
                TraceStep(
                    self.lexicon.name, self.lexicon.ar, f"تعلّم {grown} كلمة جديدة", "cpu", 0
                )
            )

        # ٣. الردود الفطرية: تخمين ما تريده مني قبل أن تتعلّم قشرتي
        reflex = timed(
            self.brainstem,
            "غريزة: قصدك المبدئي",
            "cpu",
            lambda: self.brainstem.reflex_intent(percept),
        )

        # ٤. الوطاء: الدوافع تتبدّل بما سمع.
        #
        # والجهل يُقاس بكلمات المعنى وحدها: أدوات الاستفهام وأسماء الإشارة وحروف
        # الوصل ليست أشياءً يُسأل عنها. الطفل لا يقول «ما معنى هذا؟» عن كلمة
        # «هذا»، ولو عُدَّت جهلاً لصار زبير يردّ سؤالك بسؤالٍ عن أداة سؤالك.
        #
        # والحرف يُعرَف من النحو لا من قائمةٍ هنا، وهذا فرقٌ عملي لا ترتيبيّ:
        # قِيسَ فخرج «وماذا أيضاً عن هيك؟» — عُدّت «هيك» شيئاً يجهله فسأل عنها،
        # لأنها لم تكن في القائمة المكتوبة هنا وهي في قائمة الحروف عند النحو.
        # والقوائم المكرّرة تفترق، وقسمُ الكلمة موضعه فصٌّ واحد.
        def is_content(word: str) -> bool:
            return (
                word not in QUESTION_WORDS
                and word not in STOP_WORDS
                and word not in DEMONSTRATIVE_KEYS
                and self.syntax.classify(word).pos != "حرف"
                # ولا لفظُ تحيّةٍ أو مدح: «شو يعني مرحبا؟» سؤالٌ عن تحيّة أبيه
                and not self.syntax.social(replace(percept, tokens=[word]))
            )

        unknown_content = [w for w in percept.unknown if is_content(w)]
        #: كلمات المعنى في جملته كلها — عنها يُسأل، لا عن أدوات سؤاله
        content_tokens = [t for t in percept.tokens if is_content(t)]
        recent_turns = self.prefrontal.recent
        # التكرار بالرموز المطبَّعة لا بالنصّ الخام: «شو  القطة ؟» و«شو القطة؟» الشيءُ نفسه. قِيس: بالنصّ
        # الخام كان تبادلُ صيغتين تختلفان بمسافةٍ أو علامةٍ لا يُملّ أبداً.
        repeated = bool(recent_turns) and tokenize(recent_turns[-1].said) == list(percept.tokens)
        intero = timed(
            self.hypothalamus,
            "حدّث دوافعه",
            "cpu",
            lambda: self.hypothalamus.update(
                DriveInput(
                    unknown_count=len(unknown_content),
                    repeated_input=repeated,
                    away_ms=vitals.away_ms,
                    lessons_since_sleep=self._lessons_since_sleep,
                    known_vocab=self.lexicon.size,
                    # وجوعُه يدخل هنا لا في الواجهة: فضولٌ يقيسه رقمٌ ولا
                    # يُحرّك شيئاً في الدماغ زينةٌ لا دافع. انظر `Hypothalamus`.
                    hunger=self.hunger,
                ),
                # وحاجاتُه حاجاتُ إرادته نفسُها: الوطاءُ نافذةٌ عليها لا نظامٌ ثانٍ (`will.sense_needs`)
                self.will.engine.drives,
            ),
        )

        # ٤٫٥ المهاد كبرج توزيع: أي حاسّة تصل قشرتها الآن.
        # يُستدعى قبل بوابة الكلمات لأن ترتيبه التشريحي كذلك: كل الحواسّ تمرّ به
        # أولاً، ثم يُفصّل داخل كل مجرى.
        vision = self._fresh(self._last_vision, moment)
        hearing = self._fresh(self._last_hearing, moment)
        somatic = self._fresh(self._last_body, moment)
        relay = timed(
            self.thalamus,
            "وزّع حواسّه",
            "cpu",
            lambda: self.thalamus.relay(
                StreamSalience(
                    vision=vision.salience if vision else None,
                    hearing=hearing.salience if hearing else None,
                ),
                intero,
                vitals.arousal,
                moment,
            ),
        )
        trace.append(
            TraceStep(
                self.thalamus.name,
                self.thalamus.ar,
                relay.reason_ar,
                "none",
                0,
            )
        )

        # ٤٫٥٥ ما يسمعه: يصل الحوفي إن مرّ المهاد. وما يحسّه بجسده يصل مشاعرَه ولوزتَه من `feel` ساعتَه
        # (لا ينتظر النبضة)، فهنا سطرُ أثرٍ له وحده.
        if hearing and relay.passed["hearing"]:
            familiarity = self.auditory_cortex.familiarity(hearing.pitch_hz)
            self.emotion.heard(
                Heard(
                    loudness=hearing.loudness,
                    familiarity=familiarity,
                    # الضجيج والطرق يُفزعان، وصوت الإنسان لا يُفزع بعلوّه وحده
                    harsh=hearing.kind in ("ضجيج", "طرق"),
                )
            )
            trace.append(
                TraceStep(
                    self.auditory_cortex.name,
                    self.auditory_cortex.ar,
                    f"سمع {hearing.kind} بعلوّ {int(hearing.loudness * 100 + 0.5)}٪"
                    + (" — صوتٌ يعرفه" if familiarity > 0.5 else ""),
                    "cpu",
                    0,
                )
            )
        if somatic and abs(somatic.innate_valence) > 0.1:
            trace.append(
                TraceStep(
                    self.somatosensory.name,
                    self.somatosensory.ar,
                    f"{somatic.kind}{' — أراحه' if somatic.innate_valence > 0 else ' — أزعجه'}",
                    "cpu",
                    0,
                )
            )

        # ٤٫٦ ما يراه الآن: تُستدعى القشرة تحت الصدغية إن مرّ مجرى البصر فقط.
        # والشرط ليس تحسيناً للأداء بل معنى: ما لم يمرّ المهاد لم يصل الوعي.
        recognized: Recognition | None = None
        if vision and relay.passed["vision"] and not vision.dark:
            started = _now_ms()
            recognized = self.inferotemporal.recognize(vision.features)
            trace.append(
                TraceStep(
                    self.inferotemporal.name,
                    self.inferotemporal.ar,
                    f"عرف ما يراه: {recognized.name} ({int(recognized.confidence * 100 + 0.5)}٪)"
                    if recognized
                    else "يرى شيئاً لا يعرفه",
                    "cpu",
                    _round2(_now_ms() - started),
                )
            )

        # ٥. المهاد: أي كلماتك تستحقّ الانتباه
        gated = timed(
            self.thalamus,
            "وزّع انتباهه على كلماتك",
            self._compute.unit,
            lambda: self.thalamus.gate(percept, intero, self._compute),
        )

        # أعلى ما نظرت إليه كلمةٌ في الجملة: يُعرَض للأب كي يرى الانتباه لا يُوصَف له
        focus_pair = _strongest_link(self.thalamus.attention_map, percept.tokens)
        if focus_pair:
            trace.append(
                TraceStep(
                    self.thalamus.name,
                    self.thalamus.ar,
                    f"«{focus_pair.frm}» نظرت إلى «{focus_pair.to}» بوزن {focus_pair.weight:.2f}",
                    "cpu",
                    0,
                )
            )

        # ٦. الفص الصدغي: الفهم
        understanding = timed(
            self.temporal,
            "فهم المعنى والقصد",
            self._compute.unit,
            lambda: self.temporal.understand(percept, gated.bag, reflex, self._compute),
        )

        # ٧. الحُصين: هل علّمتني هذا قبلاً؟
        # البحث هو العملية الوحيدة التي تستحقّ المسرّع العصبي: معنى واحد يُقارَن
        # بآلاف الذكريات دفعة واحدة. لذلك وحدها تمرّ من هنا لا كل حساب.
        recall_started = _now_ms()
        if self._accel.unit == "cpu":
            recall = self.hippocampus.recall(understanding.meaning, 4, self._compute)
        else:
            recall = await self.hippocampus.recall_fast(understanding.meaning, 4, self._accel)
        # وأثرُ البحث يقول أين جرى فعلاً: تحت عتبة المسرّع يرجع إلى المعالج ولا يُسمّى «npu» (`unit_for`)
        unit_for = getattr(self._accel, "unit_for", None)
        recall_unit: ComputeUnit = (
            unit_for(len(self.hippocampus._episodes)) if callable(unit_for) else self._accel.unit
        )
        trace.append(
            TraceStep(
                self.hippocampus.name,
                self.hippocampus.ar,
                f"استدعى ذكرى بتشابه {recall.best_score:.2f}" if recall.best else "لا ذكرى مشابهة",
                recall_unit,
                _round2(_now_ms() - recall_started),
            )
        )

        lessons_before = self._lessons

        # ٧٫٥ النحو: تركيب الجملة قبل الربط.
        # يُستدعى قبل الجُداري لأن الجُداري يبني على ما يُخرجه: نوع العلاقة (جنسٌ
        # أم صفة أم فعل)، والنفي، وما يطلبه السؤال.
        parse = timed(self.syntax, "فكّ تركيب جملتك", "cpu", lambda: self.syntax.parse(percept))
        if parse.asks is not None:
            note = f"{parse.kind}: {self.syntax.describe_ask(parse.asks)}"
        else:
            note = (
                f"{parse.kind}"
                + (" منفيّة" if parse.negated else "")
                + (f" · علاقة {parse.relation}" if parse.relation else "")
            )
        trace.append(TraceStep(self.syntax.name, self.syntax.ar, note, "cpu", 0))

        # ٨. الفص الجُداري: الربط والحقائق والتعميم
        bound = timed(
            self.parietal,
            "ربط طرفي الجملة",
            "cpu",
            lambda: self.parietal.bind(percept, understanding.intent),
        )

        # ————— التعريف بالنفس: «أنا باسل أبوك» —————
        #
        # وهي جملةٌ لا رابطَ فيها ولا لفظَ تسمية، فكان يُقرأ «باسل» لفظاً غريباً
        # فيسأل عنه: «ليش قلت باسل؟» — يسأل أباه عن اسمه بدل أن يحفظه. رآه الأب.
        introduced = self._introduction(percept)
        if introduced is not None:
            bound = Binding(*introduced)
            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    f"تعريفٌ بالنفس: {introduced[0]} ← {introduced[1]}",
                    "cpu",
                    0,
                )
            )

        # مرجع الضمير يُحسب هنا لأن التعليم يبني عليه: «هي صغيرة» بعد «القطة
        # حيوان» تعليمٌ عن القطة لا عن ضمير. والبحث بالجنس في آخر ما تحدّثنا عنه.
        resolved_subject: str | None = None
        if parse.pronoun and not _separator_pronoun(percept):
            pronoun = parse.pronoun
            fits = [
                seen
                for seen in reversed(self._recent_topics)
                if pronoun.gender == "مجهول" or seen.gender == pronoun.gender
            ]
            agreeing = [t for t in fits if not _number_clash(pronoun.gender, pronoun.number, t)]
            # المتّفقُ عدداً أولاً؛ فإن لم يوجد رجعنا للأحدث بالجنس وحده (السلوكُ القديم).
            chosen = agreeing or fits
            if chosen:
                resolved_subject = chosen[0].stem

        # الحذف: محمولٌ بلا موضوع يعود على آخر ما تحدّثنا عنه.
        #
        # «القطة حيوان» ثم «صغيرة» — والثانية تعليمٌ عن القطة لا كلمةٌ مبتورة. وهو
        # من جنس إرجاع الضمير فوُضع معه: كلاهما يستكمل الجملة الحاضرة بما سبقها،
        # ومرجعهما واحد — آخر المواضيع.
        ellipsis: tuple[str, RelationKind] | None = None
        if not parse.topic and not parse.pronoun and self._recent_topics:
            bare = self.syntax.ellipsis(percept)
            last = self._recent_topics[-1]
            # واسمُه أو اسمُ أبيه وحده نداءٌ لا خبر: «القطة حيوان» ثم «زبير» ليست «القطة زبير»
            if bare and normalize_arabic(bare[0]) in self._names():
                bare = None
            if bare and bare[0] != last.stem:
                ellipsis = bare
                resolved_subject = last.stem
                trace.append(
                    TraceStep(
                        self.syntax.name,
                        self.syntax.ar,
                        f"«{bare[0]}» محمولٌ محذوف الموضوع — حمله على «{last.stem}»",
                        "cpu",
                        0,
                    )
                )

        # ما يقوله الأب عن نفسه أو عن زبير بضمير متكلمٍ/مخاطَب («انا تعبان»، «انت ذكي»، «انا
        # بحب القطط») حالٌ لا حقيقةُ عالم: بنيتُه خبرٌ تامّ (ضمير ← وصف) فكانت تُحفَظ `انا ←
        # تعبان` بمصدر «أبوه» — وقِيس أنّ «انا باسل» و«انا بحب القطط» تُحفَظان كذلك مزيَّفتين.
        # والتعريفُ بالنفس بصيغته المدعومة (`introduced`) يبقى، وسابقةُ الحارس `reports_feeling`.
        #
        # والضميرُ حيث وقع لا موضوعاً وحده: «اليوم انا تعبان» موضوعُها «اليوم» فكانت تُحفَظ `يوم ← انا`، و«بدي انام»
        # (لا ضميرَ فيها، وفعلُها إرادةُ المتكلم) `بدي ← انام` (قِيس 2026-09-23).
        about_speaker = introduced is None and any(
            is_speaker_pronoun(token) or token in SPEAKER_WANTS for token in percept.tokens
        )

        # ————— الضميرُ موضوعاً: مرجعُه أو لا شيء —————
        #
        # «هي مش نبات» كانت تنفي عن «هي» لا عن القطة، و«هي صغيرة» بلا مرجعٍ تُحفَظ `هي ← صغيرة`. فالضميرُ الذي هو
        # الموضوعُ نفسُه يحلّ محلّه مرجعُه، وإن لم يوجد مرجعٌ فلا درسَ ولا نفي. وضميرُ الفصل («القطة هي حيوان»)
        # ليس موضوعاً فلا يمسّه هذا.
        topic_is_pronoun = parse.pronoun is not None and parse.topic == parse.pronoun.word
        unresolved_pronoun = topic_is_pronoun and resolved_subject is None
        negated_subject = resolved_subject if topic_is_pronoun else parse.topic

        teaches_negation = (
            parse.negated
            # والسؤالُ المنفيّ («ليش القطة ما بتنام؟») سؤالٌ لا نفي: كان يهدم ما علّمه الأبُ ويُسجّل نقيضه
            and not percept.is_question
            and negated_subject is not None
            and parse.comment is not None
            # والمدحُ يُستثنى بلفظه لا بتصنيفه — كما في `teaches_by_structure` أدناه: «القطة مو نبات ابدا» صنّفها المصنِّفُ
            # مدحاً في بذرةٍ فلم يُنفَ شيء وبقي «القطة نبات» (قِيس 2026-09-23)
            and not self.syntax.social(percept)
            and not about_speaker
        )

        # جملةٌ خبرية تامّة الطرفين بلا نفي: تعليمٌ مهما قال المصنِّف.
        #
        # قِيسَ: «القطة صغيرة» صنّفها المصنِّف **تصحيحاً**، والنحو يقول عنها
        # «اسمية · علاقة صفة» — أي خبرٌ تامّ. فلم يُحفظ شيء. والبنية أوثق من
        # التصنيف المتعلَّم في هذا الموضع بعينه: التصحيح في العربية لا يخلو من
        # نفيٍ أو لفظ تخطئة، وكلاهما يراه النحو. أما المدح والتحية فيُستثنيان
        # لأنهما خبرٌ في الصورة وليسا تعليماً في القصد.
        #: العلاقة التي حُفظ بها درسُ هذه النبضة — تُرافق الذكرى، وNone لغير الدرس
        learned_relation: RelationKind | None = None
        #: الطرفان اللذان حُفظا فعلاً في هذه النبضة. **هما ما تحمله الذكرى** لا `bound`: الرابطُ يشترط قصداً
        #: تعليمياً صريحاً فيعود فارغاً إن أخطأ المصنِّف، والحقيقةُ تُحفَظ بالبنية مع ذلك — فكانت الذكرى تحمل
        #: علاقةً بلا طرفين والنومُ يتجاوزها (قِيس على مسار الجوال: الدرسُ الأول من كلّ حقيقةٍ بلا موضوع).
        learned_pair: tuple[str, str] | None = None
        teaches_by_structure = (
            parse.topic is not None
            and parse.comment is not None
            and parse.asks is None
            and not parse.negated
            # والمدحُ يُستثنى بلفظه لا بتصنيفه: «البحر أزرق» خبرٌ صنّفه المصنِّف
            # مدحاً بعد أن اتّسع ميراثه، فسقط الدرس. والألفاظ تُحصى، والتصنيف يُخطئ.
            and not self.syntax.social(percept)
        )

        # وسؤالُه عن نفسه ليس درساً مهما بدت بنيتُه خبراً: «حدثني عن نفسك» طرفاها
        # «حدثني» و«نفسك»، فحُفظ منها **بالقياس** «حدثني ← نفسك» حقيقةً مختلَقة.
        # والجملةُ التي كلُّها من إطار السؤال عن الذات لا تُعلِّم شيئاً.
        asks_about_self = self.syntax.self_kind(percept.tokens) is not None
        # وأبوه حين يقول شعوره («أنا حزين اليوم») لا يُعلّمه شيئاً: بنيتُها خبرٌ تامّ (انا ← حزين)
        # فكانت تُحفَظ **معرفةً دائمة** وهي حالٌ عابرة، و«أحس بالوحدة» تُحفَظ `احس ← وحده`. تُقرأ
        # فيُردّ عليها (`Syntax.request`: «مشاعر») ولا تُحفَظ.
        reports_feeling = (
            not percept.is_question and parse.asks is None and report_of(percept.tokens) is not None
        )

        # و«الفيل أكبر من الحصان» ترتيبٌ لا خبرُ فعل: كانت تُحفَظ `فيل ← حصان` في خزانة **الأفعال** (فلو
        # سُئل «شو يعمل الفيل؟» لقال «حصان»). تُقرأ ترتيباً (`Parietal.order_statement`) فتُحفَظ ترتيباً
        # ويُستنتَج منه التعدّي عند المفاضلة، ولا تُحفَظ حقيقةً بمحمول.
        ordering = None if percept.is_question else self.parietal.order_statement(percept.tokens)

        # و«عندي ثلاث قطط» عدٌّ لا خبرٌ اسميّ طرفاه «ثلاث» و«قطط»: تُقرأ عدداً وتُحفَظ تحت المعدود
        # (`Syntax.counting`)، وإلا حُفظت `ثلاثه ← قطط` مختلَقةً ولم يُجَب عن «كم قطة عندي؟» قطّ.
        counted = None if asks_about_self or reports_feeling else self.syntax.counting(percept)

        # و«عيد مبارك» و«شكراً لك» فاتحتان اجتماعيتان لا درسان وإن تمّ طرفاهما (مسار المحادثة): قِيس فكانت
        # تُحفَظ `عيد ← مبارك` حقيقةً. والتعارفُ («اسمي أحمد») خارجٌ من هذا: هو درسُ اسمٍ حقّاً.
        social_phrase = self.conversation.match(percept.raw)
        exchanges = (
            social_phrase is not None
            and social_phrase.name is None
            and social_phrase.coverage >= SOCIAL_TEACHING_COVERAGE
        )

        teaching = (
            not asks_about_self
            and not reports_feeling
            and not exchanges
            and not about_speaker
            and not unresolved_pronoun
            and ordering is None
            and counted is None
        ) and (
            understanding.intent in ("TEACH_FACT", "TEACH_WORD", "TEACH_NAME")
            or teaches_negation
            or teaches_by_structure
            # والتعريفُ بالنفس تعليمُ اسمٍ مهما قال المصنِّف: قِيس فخرج «أنا
            # باسل أبوك» تصحيحاً، وهي أوضحُ من أن تُترك للتصنيف.
            or introduced is not None
            # والحذف تعليمٌ كالتعليم الصريح: «صغيرة» بعد «القطة حيوان» درسٌ عن
            # القطة. ولولا هذا لسمعه زبير كلمةً غريبة يسأل عنها.
            or ellipsis is not None
        )

        if teaches_negation and negated_subject and parse.comment:
            # النفي يُهدم به المحمول المنفيّ ولا يُبنى محمولٌ جديد: «القطة ليست
            # نبات» تُخبرنا ما ليست، لا ما هي.
            self.parietal.contradict(negated_subject, parse.comment)
            # ويُسجَّل النفيُ معرفةً لا يُكتفى بهدم المحمول: الهدمُ يترك غياباً،
            # والغياب لا يحرس الاستثناء في وجه ما يلزم عن الجنس. «البطريق ما
            # بيطير» يجب أن تبقى قائمةً في وجه «الطير بيطير».
            denied_relation = self.parietal.refine_relation(
                negated_subject, parse.comment, parse.relation or "جنس"
            )
            self.parietal.deny(negated_subject, parse.comment, denied_relation)
            self._lessons += 1
            self._lessons_since_sleep += 1
            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    f"نفى أن {negated_subject} {parse.comment}",
                    "cpu",
                    0,
                )
            )
        elif ordering is not None and not asks_about_self:
            higher, family, lower = ordering
            if self.parietal.learn_order(higher, family, lower):
                # درسٌ نزل: يُحسَب ويُذكَر في جلسته فيُردّ عليه بالتلقّي كسائر الدروس (`lesson_landed`)
                self._lessons += 1
                self._lessons_since_sleep += 1
                if higher not in self._session_learned:
                    self._session_learned.append(higher)
                trace.append(
                    TraceStep(
                        self.parietal.name,
                        self.parietal.ar,
                        f"ترتيب: {higher} فوق {lower} ({family})",
                        "cpu",
                        0,
                    )
                )
            else:
                trace.append(
                    TraceStep(
                        self.parietal.name,
                        self.parietal.ar,
                        f"رفض ترتيباً يناقض ما يعرفه بسلسلة: {higher} فوق {lower}",
                        "cpu",
                        0,
                    )
                )
        elif counted is not None:
            noun, amount = counted
            keys = count_keys(noun)
            for key in keys:
                self.parietal.learn_fact(key, str(amount), self._ticks, "أبوه", "عدد")
            # والمعدودُ بعد الثلاثة إلى العشرة جمع، وبعد الحادي عشر فما فوق مفرد — شاهدٌ على عدد الكلمة
            for note in self._learn_word_number(noun, amount, percept):
                trace.append(TraceStep(self.syntax.name, self.syntax.ar, note, "cpu", 0))
            if keys:
                learned_relation = "عدد"
                learned_pair = (keys[0], str(amount))
                self._lessons += 1
                self._lessons_since_sleep += 1
                if keys[0] not in self._session_learned:
                    self._session_learned.append(keys[0])
                trace.append(
                    TraceStep(
                        self.parietal.name,
                        self.parietal.ar,
                        f"عدّ: {keys[0]} ← {amount}",
                        "cpu",
                        0,
                    )
                )
        elif (
            teaching
            and (bound.subject or resolved_subject or parse.topic)
            and (bound.object or parse.comment or (ellipsis[0] if ellipsis else None))
        ):
            # طرفا الجملة يُؤخذان من النحو حين يعجز الرابط عنهما.
            #
            # والرابط في الجُداري يشترط قصداً تعليمياً صريحاً، فإذا أخطأ المصنِّف
            # القصد عاد بطرفين فارغين — فيسقط الدرس وإن كانت الجملة تامّة البنية.
            #
            # والضمير يحلّ محلّه مرجعه قبل الحفظ: «هي صغيرة» تُحفَظ «قطة ← صغيرة».
            subject = bound.subject or resolved_subject or parse.topic
            obj = bound.object or parse.comment or (ellipsis[0] if ellipsis else None)
            assert subject is not None and obj is not None
            # والجُداري يصحّح نوع العلاقة بما يعرفه: «القطة شرسة» ليست جنساً
            # جديداً يمحو «حيوان»، لأن «شرسة» لم تكن جنساً لشيء قط.
            #
            # والتعريفُ بالنفس اسمٌ في خزانة الجنس أيّاً كان نحوُ الجملة: «انا ابوك باسل» يقرؤها النحو فعلاً
            # (`relation='فعل'`) فكان الاسمُ يُحفَظ حيث لا يبحث عنه «شو اسمي؟» ويُجاب «ما بعرف».
            relation = (
                "جنس"
                if introduced is not None
                else self.parietal.refine_relation(
                    subject, obj, parse.relation or (ellipsis[1] if ellipsis else None) or "جنس"
                )
            )
            # ————— الاستدراك يُصحّح في خزانته لا في خزانةٍ مجاورة —————
            #
            # «المرنجل أداة» ثم «لا، المرنجل آلة»: الثانية استدراكٌ على الأولى،
            # فلا تُحفظ إلى جانبها بل تحلّ محلّها. وبلا هذا يقع أسوأ ما في تعليم
            # — الأب يصحّح، والجواب يبقى الخطأ الأول.
            #
            # والخزانةُ خزانةُ ما يُصحَّح به حين يقولها النحوُ صراحةً — صفةً أو فعلاً — وأوّلُ خزانةٍ للموضوع حين
            # لا يقولها (اسمٌ قد يكون جنساً أو صفة). كانت أوّلَ خزانةٍ دائماً، فـ«لا، القطة كبيرة» تكتب «كبيرة»
            # فوق «حيوان» جنساً (فيُقرّ بجهله بالقطة)، و«لا، الفيل بياكل موز» تجعل الفيلَ «بياكل».
            #
            # ————— والعددُ خبراً يُحفَظ عدداً لا جنساً —————
            #
            # «الفيل عشرة» كانت تُحفَظ `فيل ← عشرة` في خزانة الجنس (فتنازع «حيوان» ويُقرّ بجهله بالفيل) ثم عدداً
            # فوقها. والعددُ الذي ليس هو الخبر («الفيل عمره عشرين سنة») ليس عدَّ الموضوع: كان يُحفَظ فيُجاب
            # «كم فيل عندي؟» بـ«عندك 20». فالعددُ يُحفَظ حين يكون هو الخبرَ وحده، وفي خزانته وحدها.
            if parse.count is not None and self.syntax.answer_kind(obj, None) == "عدد":
                relation = "عدد"
                obj = str(int(parse.count)) if parse.count == int(parse.count) else str(parse.count)
            if not parse.corrects:
                corrected = None
            elif parse.relation in ("صفة", "فعل") or relation == "عدد":
                corrected = relation
            else:
                corrected = self.parietal.relation_of(subject)
            target = corrected if corrected is not None else relation
            if corrected is not None:
                old = self.parietal.lookup(subject, corrected)
                # ولا يُكذَّب ما يُعاد تأكيدُه («لا الحوت حيوان» مرّةً ثانية كانت تُنزل «حيوان» نفسَه ٠٫٦ ← ٠٫٥١) — كما في `judge`
                if old and self.parietal.key_of(old.object) != self.parietal.key_of(obj):
                    self.parietal.contradict(subject, old.object, corrected)
                trace.append(
                    TraceStep(
                        self.parietal.name,
                        self.parietal.ar,
                        f"استدراك: يُصحّح ما في خزانة «{corrected}»",
                        "none",
                        0,
                    )
                )
            self.parietal.learn_fact(subject, obj, self._ticks, "أبوه", target)
            # وشواهدُ أقسام الكلام من الدرس نفسه: موضوعُه اسم، ومحمولُ خزانة الفعل فعل، والصفةُ تدلّ على جنس موصوفها
            for note in self._learn_word_classes(subject, obj, target, percept):
                trace.append(TraceStep(self.syntax.name, self.syntax.ar, note, "cpu", 0))
            # تخزين ثانوٍ: «الزرافة رقبتها طويلة» → رقبه ← طويله (صفة)
            # لأن «كيف رقبة الزرافة؟» سؤالٌ مشروع ولازم يظل يشتغل
            if parse.possession and target == "صفة":
                self.parietal.learn_fact(parse.possession, obj, self._ticks, "أبوه", "صفة")
            # ما علّمه أبوه من جنسٍ ينتظر مراجعتَه على الموسوعة (`take_lesson`)
            if target == "جنس":
                self._lesson = (self.parietal.key_of(subject), self.parietal.key_of(obj))
            learned_relation = target
            learned_pair =(self.parietal.key_of(subject), self.parietal.key_of(obj))
            self._lessons += 1
            self._lessons_since_sleep += 1
            if subject not in self._session_learned:
                self._session_learned.append(subject)
            # ترابط هيبي: طرفا الحقيقة يتقاربان في تمثيله، فيصير «قطة» و«حيوان»
            # متجاورين في ذهنه لا رمزين منفصلين — وهذا أصل التعميم لاحقاً
            a = self.lexicon.id_of(subject)
            b = self.lexicon.id_of(obj)
            if a >= 0 and b >= 0:
                self.lexicon.embedding.associate(a, b)

            # ————— والسببُ يُحفظ في خزانته: «الثلج بارد لأنه جامد» —————
            #
            # درسٌ واحدٌ يحمل حقيقتين: «الثلج بارد» (صفة) و«الثلج ← جامد» (سبب).
            # ولا يُشتقّ السبب من ترتيبِ الجملتين بل من أداةٍ صريحة، فما لم
            # يُقَل له سببٌ بقي «ما بعرف ليش» — وهو حال أكثر ما يعرفه.
            because = self.syntax.cause(percept)
            if because is not None:
                self.parietal.learn_fact(subject, because[1], self._ticks, "أبوه", "سبب")
                trace.append(
                    TraceStep(
                        self.parietal.name,
                        self.parietal.ar,
                        f"وحفظ سببه: {subject} ← {because[1]} (سبب)",
                        "cpu",
                        0,
                    )
                )

            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    f"حفظ: {subject} ← {obj}" + (f" ({relation})" if relation != "جنس" else ""),
                    "cpu",
                    0,
                )
            )

        # ٨٫٥ الوصل بين حاسّتين: ما تراه العين وما يقوله الأب.
        #
        # «هذه تفاحة» والكاميرا على تفاحة: يُقرن الشكل بالاسم فيعرفها بعينه بعدها.
        # وهذا أصل تعلّم الأسماء عند الطفل — يُشار له إلى الشيء ويُسمّى، لا يُلقَّن.
        named_what_he_sees: str | None = None
        if vision and relay.passed["vision"] and not vision.dark and teaching and bound.object:
            pointing = bound.subject is not None and bound.subject in DEMONSTRATIVE_KEYS
            # إشارةٌ صريحة («هذه») أو تعليمُ كلمة والكاميرا مفتوحة: كلاهما تسمية لما يُرى
            if pointing or understanding.intent == "TEACH_WORD":
                named_what_he_sees = self.lexicon.pretty(bound.object)
                self.inferotemporal.teach(named_what_he_sees, vision.features, self._ticks)
                trace.append(
                    TraceStep(
                        self.inferotemporal.name,
                        self.inferotemporal.ar,
                        f"ربط ما يراه بالاسم: {named_what_he_sees}",
                        "cpu",
                        0,
                    )
                )

        # الضمير يعود على آخر موضوع جرى الكلام عليه — إرجاعٌ بالجنس والعدد.
        if parse.pronoun and resolved_subject:
            trace.append(
                TraceStep(
                    self.syntax.name,
                    self.syntax.ar,
                    f"«{parse.pronoun.word}» تعود على «{resolved_subject}»",
                    "cpu",
                    0,
                )
            )

        # موضوع الحوار يُصفّى بالنحو مهما كان مصدره: الحرف لا يصلح موضوعاً بحال،
        # لا من الربط ولا من الانتباه. قِيسَ فخرج «وماذا أيضاً عن هيك؟».
        # ————— وفي السؤال: بنيةُ النحو أوثق من وزن الانتباه —————
        #
        # «ليش الثلج بارد؟» موضوعُها «الثلج»، والنحو يقولها. لكن الانتباه كان
        # يُرجّح «بارد» — لأن «الثلج» موروثةٌ مألوفة و«بارد» أبرزُ في الجملة —
        # فيبحث عن سبب «بارد» فلا يجد، ويُقرّ بجهلٍ عن سببٍ يملكه.
        #
        # ولا يقع هذا في اللفظ المخترع («ليش الفسطاق ضخم؟») لأن المجهول يُرجَّح
        # وحده — فكان العطبُ يظهر في المألوف وحده ويختفي في المُختبَر عليه.
        #
        # والقاعدة هي قاعدةُ هذا الدماغ المعلنة: رأيُ النحو في **البنية** أوثق
        # من وزنٍ متعلَّم. ومحصورةٌ في السؤال: الخبرُ يبقى على ما كان.
        #
        # ويُصفّى بإطار السؤال قبل أن يُؤخذ. وهذا شرطٌ أُضيف بعد أن أسقط تركُه
        # بنداً كان يمرّ: «شو تعمل الدرقاوة؟» موضوعُها عند النحو «تعمل» — وهي
        # من أداة السؤال لا من مضمونه — فبحث عن أفعال «تعمل» فلم يجد، فامتنع
        # عن جوابٍ يملكه. والامتحان المجمَّد كشفها في أول تشغيل، وهذا شغله.
        structural_topic = parse.topic if parse.asks is not None else None
        #: «شو بيحب الكلب؟»: فعلُ السؤال من إطاره لا من مضمونه — فالموضوع «الكلب» لا «بيحب»
        question_verb = self.syntax.question_verb(percept.tokens)
        if structural_topic and (
            self.syntax.frames_question(structural_topic)
            or (question_verb is not None and structural_topic == self.syntax.classify(question_verb).stem)
        ):
            structural_topic = None
        bound_topic = (
            bound.subject
            or resolved_subject
            or structural_topic
            or self._salient_topic(percept, gated.weights)
        )
        topic: str | None = None
        if (
            bound_topic
            and self.syntax.classify(bound_topic).pos != "حرف"
            # ولا تحيّةٌ ولا مدح: «ومرحبا شو كمان؟» سؤالٌ عن تحيّة أبيه لا عن شيء
            and not self.syntax.social(replace(percept, tokens=[bound_topic]))
        ):
            topic = bound_topic
        # «مين انا؟» — «انا» حرف توقف فيفوت من `_salient_topic`، لكن المعنى «من
        # أسمّاني الأب؟» فالموضوع هو «اسمي» — المفتاح الذي يُخزَّن به «اسمي أحمد».
        # و«مين إنت؟» مثلُها ومفتاحُها «اسمك».
        if not topic and parse.asks == "شخص":
            if any(t in ("انا", "احنا", "نحن") for t in percept.tokens):
                topic = FATHER_NAME_KEY
            elif any(t in SECOND_PERSON_P for t in percept.tokens):
                topic = SELF_NAME_KEY

        # ————— جدول الملكية: من يجيب عن هذا الطلب؟ —————
        #
        # الاستخراج أولاً، ومالكه النحو وحده. ثم يُقرأ الصفُّ من الجدول فيُعرف
        # المالك، والبقيّة أدلّة. ولا سطرَ هنا يقرّر شيئاً: كلُّه قراءةُ جدول.
        understood = self.syntax.decide_request(percept, parse)
        request: Request = understood.request  # type: ignore[assignment]
        if understood.request != understood.prior:
            trace.append(
                TraceStep(
                    self.syntax.name,
                    self.syntax.ar,
                    f"فهم الطلبَ «{understood.request}» كما تعلّمه من استيضاحك، لا «{understood.prior}»",
                    "cpu",
                    0,
                )
            )
        self._learn_from_clarification(understood, moment, trace)
        # ————— ومسارُ المحادثة: أفاتحةٌ اجتماعية هذه؟ —————
        #
        # «عيد مبارك» و«شكراً لك» جملتان اسميّتان تامّتا الطرفين فيقرؤهما النحو درساً ويُحفَظ «عيد ← مبارك».
        # فإن غطّت فاتحةٌ يعرفها أكثرَ الجملة صار الطلبُ «تحية» (صفُّ أفعال الكلام الاجتماعية)، ويُقال ردُّها.
        # ولا يُمَسّ ما له مالكٌ آخر: حالُه («كيف حالك؟») وشعورُ محدّثه والسؤالُ عن المعرفة؛ ولا التعارف
        # («اسمي أحمد»): يبقى درسَ اسمٍ ويُرَدّ عليه بلطف.
        social = self._social(percept.raw, request)
        if social is not None and social.name is None:
            request = "تحية"
        row = row_of(request)
        trace.append(
            TraceStep(
                self.syntax.name,
                self.syntax.ar,
                f"الطلب «{row.ar}» — مالكه {row.owner_ar}",
                "cpu",
                0,
            )
        )

        wanted = self.syntax.store_for(request)
        # والصفةُ والفعل في زمن السؤال إن ذُكر («كيف الشاي بالصيف؟»): ما قُيّد بزمنٍ آخر لا يُقال (`Parietal.in_context`)
        asked_context = context_in(percept.tokens, exclude=(topic,)) if topic else None
        known_fact = self.parietal.in_context(topic, wanted, asked_context) if topic and wanted else None
        #: مفعولُ الفعل المحفوظ — من الذكرى التي ولّدت الحقيقة (`_complement_of`)
        complement: str | None = None
        if wanted == "فعل" and topic and question_verb is not None:
            # سُئل عن فعلٍ بعينه: «شو بيحب الكلب؟» ← فعلُه المطابق وحده، لا «ينبح» لمجرّد أنه فعلٌ محفوظ للكلب
            known_fact = self.parietal.verb_fact(topic, question_verb)
        if wanted == "فعل" and known_fact is not None:
            complement = self._complement_of(topic, known_fact.object)
        if asked_context and topic and wanted in CONTEXTUAL_RELATIONS:
            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    f"سُئل عن «{topic}» في «{asked_context}»: "
                    + (f"وجد «{known_fact.object}»" if known_fact else "ما يعرفه مقيَّدٌ بزمنٍ آخر — فلا يُقال"),
                    "cpu",
                    0,
                )
            )
        #: خزانةُ الحقيقة التي بُني منها الرأي (`رأي` لا خزانةَ لطلبه، لكنّ جوابه حقيقةٌ مخزَّنة)
        opinion_relation: RelationKind | None = None
        #: أجاء جوابُ التصديق انتشاراً من إخوته (`Parietal.spread`)؟ يُقال ظنّاً كالقاعدة المستقرأة
        spread_inferred = False

        # ————— المفاضلة: مالكها الجُداري، وطرفاها من النحو —————
        #
        # ولا تمرّ على `topic` لأن للسؤال طرفين لا موضوعاً واحداً. والجواب اسمٌ
        # من الطرفين، فيُصاغ حقيقةً آنيّة كما يُصاغ ما يراه بعينه.
        if request == "اختيار":
            compared = self.syntax.comparison(percept)
            picked = self.parietal.compare(*compared) if compared is not None else None
            if picked is not None:
                known_fact = Fact(
                    subject=picked,
                    object=picked,
                    confidence=0.7,
                    taught_by="أبوه",
                    last_seen_tick=self._ticks,
                )
            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    (
                        f"فاضل بين «{compared[1][0]}» و«{compared[1][1]}» على «{compared[0]}»: "
                        + (f"رجّح «{picked}»" if picked else "لا يستطيع — صفةُ أحدهما غير محفوظة")
                    )
                    if compared is not None
                    else "سؤالُ مفاضلةٍ لم يتبيّن طرفاه",
                    "cpu",
                    0,
                )
            )

        # ————— التصديق: أيلزم من معرفته أن هذا صحيح؟ —————
        #
        # وهذا التركيب: «العصفور طير» و«الطير بيطير» ← «العصفور بيطير؟». ويُقال
        # ظنّاً لا جزماً حين يجيء عن الجنس: ليس كلُّ فردٍ يفعل ما يفعله جنسُه،
        # وذاك بابُ البطريق. أما النفي الصريح فيغلب الاستنتاج كلَّه.
        if request == "تصديق" and topic and parse.comment:
            # والعلاقةُ المسؤولُ عنها من **بنية** النحو لا من `refine_relation`:
            # تلك تفاضل بين جنسٍ وصفة وحدهما، فتردّ «بتنام» صفةً وهي فعل، فيُبحث
            # في خزانةٍ غير خزانته فلا يُوجد ما هو موجود.
            asked_relation: RelationKind = parse.relation or (
                "فعل" if self.syntax.classify(parse.comment).pos == "فعل" else "صفة"
            )
            verdict_ar, because = self.parietal.entails(topic, parse.comment, asked_relation)
            # وإن لم يلزم عن جنسه شيءٌ فما يفعله أكثرُ إخوته في جنسه — انتشارٌ جانبيٌّ على رسم الحقائق (المرحلة ٤)،
            # يُقال ظنّاً: رتبتُه رتبةُ القاعدة المستقرأة (`spread_inferred` في المراجعة أدناه).
            spread = (
                self.parietal.spread(topic, parse.comment, asked_relation) if verdict_ar == "لا أدري" else None
            )
            if spread is not None:
                verdict_ar = spread.verdict
                because = f"{spread.support} من {spread.informed} من إخوته في «{spread.genus}» هيك"
                spread_inferred = True
            if verdict_ar != "لا أدري":
                known_fact = Fact(
                    subject=topic,
                    object=verdict_ar,
                    confidence=0.9
                    if because == "قيل لي صريحاً"
                    else (spread.confidence if spread is not None else 0.6),
                    taught_by="أبوه"
                    if because == "قيل لي صريحاً"
                    else ("انتشارٌ من إخوته" if spread is not None else "لزومٌ عن جنسه"),
                    last_seen_tick=self._ticks,
                )
            trace.append(
                TraceStep(
                    self.parietal.name,
                    self.parietal.ar,
                    f"تصديق «{topic} {parse.comment}»: {verdict_ar}"
                    + (f" — {because}" if because else ""),
                    "cpu",
                    0,
                )
            )

        # ————— الجلسة: ما جرى الآن، من الذاكرة العاملة لا من العمر —————
        #
        # وما يُذكَر هو ما **عُلِّمه** لا كلُّ ما قيل: «شو تعلّمت اليوم؟» تطلب
        # الدروس، لا تحيّةً ولا سؤالاً مرّ.
        if request == "جلسة":
            # «شو أول شي علّمتني؟» تسأل عن **الأول** لا عن آخر ثلاثة: كان الملخّصُ يحمل الأخيرَ وحده،
            # فيسرد الأخيرَ وهو سُئل عن الأول — صدقٌ فيما يقول وحيدةٌ عمّا سُئل. و«آخر» كذلك.
            # وكلٌّ منهما درسٌ **واحد**: من سأل عن الأول لا يُجاب بثلاثة.
            spoken = set(percept.tokens)
            if spoken & FIRST_LESSON_WORDS:
                recent_lessons = self._session_learned[:1]
            elif spoken & LAST_LESSON_WORDS:
                recent_lessons = self._session_learned[-1:]
            else:
                recent_lessons = self._session_learned[-3:]
            if recent_lessons:
                known_fact = Fact(
                    subject=recent_lessons[-1],
                    object="، ".join(self.lexicon.as_said(s) for s in reversed(recent_lessons)),
                    confidence=0.8,
                    taught_by="أبوه",
                    last_seen_tick=self._ticks,
                )
            trace.append(
                TraceStep(
                    self.prefrontal.name,
                    self.prefrontal.ar,
                    f"ما جرى في الجلسة: {len(self._session_learned)} درساً"
                    if self._session_learned
                    else "لم يجرِ درسٌ في هذه الجلسة",
                    "none",
                    0,
                )
            )

        # ————— الذات: ما يعرفه عن معرفته، من أرقامه لا من خزانة —————
        #
        # وتُبنى حقيقةً آنيّةً كما تُبنى «جلسة»، فيمرّ الجواب من قانون النوع
        # والاستراتيجية كسائر الأجوبة ولا يخرج عن الجدول. وهي قراءةٌ محضة:
        # لا ذكرى تُخزَّن ولا مكافأةَ تُعطى (درسُ `self_judge`، انظر `selfmodel`).
        self_ar: str | None = None
        self_admits = False
        if request == "ذات":
            kind_of_self = self.syntax.self_kind(percept.tokens) or "knows"
            if kind_of_self == "taught_of":
                # «مين علّمك الزقفوط؟» — مصدرُ حقيقةٍ بعينها، يُقرأ من `taught_by` لا من العدّ العام
                word = self.syntax.self_subject(percept.tokens) or ""
                self_ar = provenance_of_ar(
                    self.lexicon.pretty(word) or word,
                    self._source_of(word),
                    shami=self.broca.speaks_shami,
                )
                # وما لم يكن يقرؤه أحدٌ — ذكرياتُها وليالي تثبيتها — صفوفُ دليلٍ في الأثر وحده (`selfmodel.origin_notes`):
                # لا جملةَ تصل لسانَه، والجوابُ هو هو
                for note in origin_notes(self._origin_of(word)):
                    trace.append(TraceStep("hippocampus", self.hippocampus.ar, note, "none", 0))
            else:
                # وسؤالُ شعوره («هل بتحس؟»، «هل انت حزين؟»، «شو حاسس؟»…) لا جوابَ مكتوباً له (`answer_ar` يعيد None):
                # يقول مالكُه فراغَه (مبدأ «لا تمثيل، فقط آليات»)
                self_ar = answer_ar(self.self_report(), kind_of_self, shami=self.broca.speaks_shami)
            self_admits = is_admission(kind_of_self)
            if self_ar is not None:
                known_fact = Fact(
                    subject="نفسي",
                    object=self_ar,
                    confidence=1.0,
                    taught_by="أرقامه",
                    last_seen_tick=self._ticks,
                )
            trace.append(
                TraceStep(
                    self.insula.name,
                    self.insula.ar,
                    f"سُئل عن نفسه («{kind_of_self}»): "
                    + ("يُجيب من أرقام معرفته لا من خزانة" if self_ar is not None else "لا جوابَ مكتوباً عن شعوره — الفراغ"),
                    "none",
                    0,
                )
            )

        # ————— أبوه يقول شعوره: لا يُحفَظ، ولا يُردّ عليه بتعاطفٍ مكتوب —————
        #
        # كانت هنا ردودُ مواساةٍ وفرحٍ واعتذار تُختار بوسم كلامه (`emotion_words.reply_ar`) — قائمةُ عباراتٍ عاطفية، فحُذفت
        # (مبدأ «لا تمثيل»). يبقى أنه يُقرأ شعوراً فلا يُحفَظ معرفةً (`reports_feeling`)، ويقول مالكُه فراغَه.
        if request == "مشاعر":
            told = report_of(percept.tokens)
            if told is not None:
                trace.append(
                    TraceStep(
                        self.emotion.name,
                        self.emotion.ar,
                        f"قال أبوه شعوره ({told.key}، {told.valence}"
                        f"{'، منه' if told.toward_me else ''}): لا يُحفَظ",
                        "none",
                        0,
                    )
                )

        # ————— الرأي: ما يعرفه عنه، ووسمُه العاطفي إن بلغ عتبة —————
        #
        # ولا تفضيلَ مخترع: مَن لا يعرف الشيء أصلاً لا رأيَ له فيه. وأيُّ علاقةٍ
        # يعرفها عنه تكفي — جنساً كانت أو صفةً أو فعلاً — لأن الرأي لا يطلب
        # خزانةً بعينها بل يطلب أن يكون له فيه قولٌ أصلاً.
        if request == "رأي" and topic:
            about = self.parietal.lookup_all(topic)
            if about:
                known_fact = about[0].fact
                opinion_relation = about[0].relation
            trace.append(
                TraceStep(
                    "limbic",
                    "الحوفي",
                    f"رأيُه في «{topic}»: "
                    + (f"يعرف عنه «{about[0].fact.object}»" if about else "لا يعرفه فلا رأيَ له"),
                    "none",
                    0,
                )
            )

        # مفتاحٌ مركَّب (إضافة: «لون السماء») يُسأل عنه بـ«شو/ما» فيُجاب من أيّ خزانةٍ حُفظ فيها (جنسٌ أو صفةٌ أو فعل)
        if known_fact is None and topic and COMPOUND_JOINER in topic and request == "جنس":
            about = self.parietal.lookup_all(topic)
            if about:
                known_fact = about[0].fact

        # سؤالٌ عن المشار إليه («شو هذا؟») وهو يرى شيئاً يعرفه: الجواب مما يراه لا
        # مما حُفظ نصّاً. فيُصاغ ما يراه حقيقةً آنيّة تُقدَّم على المحفوظ، لأن
        # السؤال عن الحاضر لا عن الذاكرة.
        asking_about_sight = (
            understanding.intent == "ASK"
            and recognized is not None
            and (topic is None or topic in DEMONSTRATIVE_KEYS)
        )
        seen_fact: Fact | None = None
        if asking_about_sight and recognized is not None:
            seen_fact = Fact(
                subject=topic or "هذا",
                object=recognized.name,
                confidence=recognized.confidence,
                taught_by="رآه بعينه",
                last_seen_tick=self._ticks,
            )

        # ————— القانون الثاني: النوع —————
        #
        # مقارنةُ وسمين لا حكمٌ دلاليّ: للطلب وسمُ نوعه، وللجواب وسمُ نوعه، وما
        # لم يتطابقا رُدّ الجواب. رخيصة، ولا تُخطئ، وتصطاد ما أفلت من الملكية.
        candidate = seen_fact if seen_fact is not None else known_fact
        fact = candidate
        #: أطابق وسمُ الجواب وسمَ الطلب؟ يُحفَظ لتقرأه المراجعة، فلا تُعيد الحساب
        kind_fits = True
        if candidate is not None and parse.asks is not None:
            # ووسمُ الجواب هو خزانتُه: ما خرج من خزانة الصفات صفةٌ وإن كان لفظُه اسماً
            from_store: RelationKind | None = "جنس" if seen_fact is not None else wanted
            # والمفاضلةُ لا تخرج من خزانة، بل تُحسَب من خزانتين. فوسمُها وسمُ
            # طلبها — كما أن ما يراه بعينه يُوسَم جنساً وإن لم يخرج من خزانة.
            kind = (
                request
                if request in ("اختيار", "رأي", "جلسة", "تصديق", "ذات") and seen_fact is None
                else self.syntax.answer_kind(candidate.object, from_store)
            )
            kind_fits = type_fits(request, kind)
            if not kind_fits:
                trace.append(
                    TraceStep(
                        self.syntax.name,
                        self.syntax.ar,
                        f"«{candidate.object}» وسمُه «{kind}» والطلب «{request}» — فلا يُقال",
                        "cpu",
                        0,
                    )
                )
                fact = None

        # موضوع الكلام وما وجده عنه: يُعرَض للأب صراحةً.
        #
        # وهو أنفع سطرٍ في أثر النبضة على الإطلاق: أكثر ما يبدو «عجزاً عن الجواب»
        # سببُه أن الموضوع الذي بحث عنه غير الذي سأل عنه أبوه.
        if topic:
            found = f"وجد «{known_fact.object}»" if known_fact else "لا شيء"
            where_note = f" — بحث في {wanted}" if wanted else ""
            topic_note = f"موضوع الكلام «{topic}»{where_note}: {found}"
        else:
            topic_note = "لم يتبيّن موضوع الكلام"
        trace.append(TraceStep(self.parietal.name, self.parietal.ar, topic_note, "none", 0))

        # ————— القانون الأول: الفراغ —————
        #
        # طلبٌ لا خزانةَ لعنده تعني أن مالكه فارغ، وجوابُ المالك الفارغ **نهائي**:
        # لا تعميمَ يملأ مكانه، ولا فصَّ آخر يُدلي بما يملك.
        # ————— والفراغ فراغُ المالك لا غيابُ الخزانة —————
        #
        # كان يُقاس بـ«لا خزانةَ لهذا الطلب»، وذاك تقريبٌ صحّ ما دام كلُّ مالكٍ
        # يجيب من خزانة. فلمّا صارت المفاضلة تُحسَب من خزانتين ولا خزانةَ لها،
        # صار المالكُ يملك جواباً ويُقال عنه إنه فارغ — فيُقرّ بجهلٍ وهو يعرف.
        #
        # والشرط الآن: فارغٌ إن لم يجد المالكُ شيئاً. وهو أصدقُ تعبيرٍ عن
        # القانون كما كُتب في `ownership.py`، ولا يُغيّر شيئاً في الطلبات التي
        # لا يجد لها المالكُ شيئاً أبداً (مكان، زمان، شخص).
        owner_void = wanted is None and known_fact is None and void_is_final(request)
        if owner_void:
            trace.append(
                TraceStep(
                    self.parietal.name,
                    row.owner_ar,
                    f"لا خزانةَ عنده لطلب «{row.ar}» — والفراغ جوابٌ نهائي",
                    "none",
                    0,
                )
            )

        # والتعميم يمرّ على قانون النوع كما يمرّ المحفوظ.
        #
        # وهذا سدُّ ثغرةٍ كُشفت بالفحص لا بالنظر: الاستدعاء المحفوظ **مفهرسٌ
        # بالعلاقة**، فالبحث في خزانة الأفعال لا يُخرج جنساً أصلاً. لكنّ التعميم
        # ليس مفهرساً: يُخرج ما يُشبه الموضوعَ من أي خزانة. فهو **المنفذ الوحيد**
        # الذي يستطيع أن يُسلّم جواباً بوسمٍ غير وسم الطلب — وكان مفتوحاً.
        generalized: Generalization | None = None
        if fact is None and not owner_void and topic:
            # ————— المعنى يُقدَّم على الحروف — قِيس لا خُمِّن —————
            #
            # كان الدلاليّ يُجرَّب **بعد** الإملائي، على ظنّ أن الإملائي أرخص
            # فيُغني عنه غالباً. فكُشف على جهازٍ حقيقي 2026-09-18: سُئل «شو
            # الهرّ؟» — و«الهرّ» يشبه «ظهر» في حروفه الأخيرة فقط لا في معناه،
            # فعمّم الإملائي خطأً إلى «وقت» بتشابه 0.46 — يعبر عتبة `generalize`
            # (0.3) فيُسجَّل «نجاحاً» ويُغلق الباب أمام الدلاليّ (`if generalized
            # is None`)، ثم يسقط عند بوابة الكلام الأصرم (`STRONG_LIKENESS`
            # 0.55 في prefrontal.py) فيصمت زبير — وهذا بعينه ما حذّر منه تعليق
            # تلك البوابة: «الشبهُ الإملائي هو أصل الهلوسة». فلم يكن الترتيب
            # القديم يمنع الهلوسة فحسب، بل كان يمنع **الفهمَ الصحيح** من الوصول
            # أصلاً كلّما ادّعى الإملائي شبهاً زائفاً.
            #
            # فيُجرَّب الدلاليّ أولاً الآن: مصدرٌ يقارن المعنى لا الحروف، وعتبتُه
            # (0.6) أصرم أصلاً من عتبة الإملائي. وكلفتُه (نداءات Kotlin) تُدفَع
            # مرّةً واحدة فعلياً: خبّاء `Embedder` يحفظ متجه كل موضوعٍ حُسب، فأوّل
            # سؤالٍ في الجلسة يدفع الثمن والبقيّة من الذاكرة.
            #
            # والترادف («هرّ»/«قطة») يُجرَّب قبل التعميم بالجنس: عتبتُه أصرم
            # (0.85 لا 0.6) لأنها تزعم أن الطرفين شيءٌ واحد لا شيئان متشابهان،
            # فينقل معه أيّ علاقةٍ لا الجنس وحده. انظر `_semantic_synonym`.
            generalized = await self._semantic_synonym(topic, wanted)
            if generalized is None:
                generalized = await self._semantic_generalize(topic, wanted)
            if generalized is None:
                generalized = self.parietal.generalize(topic, self.lexicon)
                # وللمعنى حقُّ النقض حيث يوجد: جذرٌ مشترك ليس جنساً مشتركاً («الجزيرة» عن «جزّار»)
                if generalized is not None and await self._meaning_vetoes(topic, generalized):
                    trace.append(
                        TraceStep(
                            self.parietal.name,
                            self.parietal.ar,
                            f"نقض المعنى تعميماً حرفياً: «{topic}» ليست من جنس «{generalized.origin}»",
                            "cpu",
                            0,
                        )
                    )
                    generalized = None
                # ————— والقاعدةُ المستقرأة لا يحجبها شبهٌ حرفيٌّ لا يقوى على الكلام —————
                #
                # كانت تُجرَّب عند **غياب** الإملائي وحده. وقِيس ما يفعله ذلك: في
                # `rul-04` و`rul-05` يعيد `generalize` «مركبه» بشبهٍ ٠٫٥٠ — حرفيٌّ
                # كاذب — فتُهمَل `induce` وهي تعطي الجوابَ الصحيح بقوة ٠٫٨٠، ثم تُسقط
                # بوابةُ الكلام (`STRONG_LIKENESS`) الشبهَ الكاذب فيصمت. وهذا عيبُ
                # «الهرّ/ظهر» نفسُه: مصدرٌ ضعيف يُغلق الباب أمام الأقوى.
                #
                # فتُجرَّب القاعدةُ حين يغيب الإملائي **أو يضعف دون بوابة الكلام**
                # (فما كان سيُقال أصلاً لا يُحجب بها)، وتسبقه إن كانت أقوى منه. وهي
                # أبطأُ الثلاثة، فلا تُطلَب حيث الإملائي قويٌّ. وشرطُها (ثلاثةُ شواهد
                # يتّفق محمولُهم كلُّهم) هو ما يحرس هذا من أن يصير هلوسةً بديلة.
                if wanted is not None and (
                    generalized is None or generalized.similarity < STRONG_LIKENESS
                ):
                    ruled = self.parietal.induce(topic, wanted)
                    if ruled is not None and (
                        generalized is None or ruled.similarity > generalized.similarity
                    ):
                        generalized = ruled
        if generalized and parse.asks is not None:
            kind = self.syntax.answer_kind(generalized.fact.object, wanted)
            if not type_fits(request, kind):
                trace.append(
                    TraceStep(
                        self.syntax.name,
                        self.syntax.ar,
                        f"تعميمٌ وسمُه «{kind}» والطلب «{request}» — فلا يُقال",
                        "cpu",
                        0,
                    )
                )
                generalized = None

        # أنزل الدرس فعلاً؟ يُقاس بما حُفظ لا بما قيل: أبٌ يُعلّم جملةً لم يفهمها
        # ابنه لم يُعلّمه شيئاً بعد. وعليه وحده يُكبَح «علّمني» و«شو هذا؟».
        lesson_landed = self._lessons > lessons_before

        #: أخٌ في جنس موضوع الحوار: به يمتحن قاعدته بدل أن يسأل عن لفظ
        akin = self.parietal.sibling(topic) if topic else None

        #: تعادلٌ بين مرشَّحين للتعميم — لا يُحسَب إلا حين عجز كل التعميم عن
        #: جوابٍ حاسم، وإلا سُئل عن تعادلٍ وعنده جوابٌ أوثق منه أصلاً.
        ambiguity: Ambiguity | None = (
            self.parietal.ambiguous_kin(topic, self.lexicon)
            if topic and fact is None and generalized is None
            else None
        )

        #: قسمُ كل كلمة في جملة أبيه — من النحو، ليصوغ بروكا سؤالاً غير ملحون
        word_forms: dict[str, AskForm] = {}
        word_genders: dict[str, Gender] = {}
        for form in parse.words:
            word_forms[form.word] = "صفة" if self.syntax.describes(form.stem) else form.pos
            word_genders[form.word] = form.gender

        # ٩. اللوزة: هل هذا المعنى مقترن بمدح أم بخطأ في تجربتي؟
        valence = timed(
            self.amygdala,
            "وسم عاطفي للمعنى",
            self._compute.unit,
            lambda: self.amygdala.valence(understanding.meaning, self._compute),
        )
        # وللمشاعر تقييمٌ **نسبةً إلى معتاده** لا الرقمُ الخام (`Amygdala.appraise`). والخامُ يبقى للحزام
        # والعقد القاعدية والرأي ونواة المتكأ: تعلّمت عليه.
        appraisal = self.amygdala.appraise(valence)
        # وكلامُ محدِّثه يُحسَب لإرادته: يُشبع حاجتَه إلى الحديث، وإن كان ما بادر به ينتظر ردّاً فهذا ردُّه —
        # ومكافأتُه بوسم اللوزة **المتعلَّم** لهذا الردّ لا بقائمة ألفاظ (`Will.heard`)
        self.will.heard(moment, float(valence))

        # ١٠. الجزيرة والحزام: حالته الداخلية، وهل هو متأكّد أصلاً
        insula_vec = timed(self.insula, "استبطن حاله", "cpu", lambda: self.insula.encode(intero))
        conflict = timed(
            self.cingulate,
            "قاس تعارضه الداخلي",
            "cpu",
            lambda: self.cingulate.conflict(
                ConflictInput(
                    intent_probs=understanding.intent_probs,
                    recall_score=recall.best_score,
                    fact_confidence=fact.confidence if fact else 0,
                    valence=valence,
                )
            ),
        )

        # ١٠٫٥ المشاعر: من الوسم الواحد إلى حالة شعورية.
        #
        # موضعها بعد اللوزة والحزام لأنها تقرأ منهما، وقبل العُقد القاعدية لأنها
        # تُغيّر قراره. ولو وُضعت بعد القرار لصارت زينةً تُعرَض ولا تفعل شيئاً.
        #
        # وجسدُه يصلها: ما تقرؤه الجزيرةُ من جهازه العصبي الآن — وفيه ما دفعته مشاعرُه السابقة في جسده منذ آخر كلام
        soma = self._soma(moment)
        feelings = timed(
            self.emotion,
            "شعر بما جرى",
            "cpu",
            lambda: self.emotion.perceive(
                Perceived(
                    valence=appraisal,
                    conflict=conflict.level,
                    intero=intero,
                    novelty=(len(unknown_content) / len(percept.tokens)) if percept.tokens else 0,
                    others_have=(self.syntax.possession(percept) or "") in OTHER_OWNERS,
                    away_ms=vitals.away_ms,
                    soma=soma,
                )
            ),
        )
        # وما أصعده هذا الكلامُ نفسُه — وزنُ ذكراه العاطفي (يُحفَظ معها في الخطوة ١٥)
        impact = self.emotion.impact
        # وما شعر به يدفع جسدَه بدوره — ويجري فيه حتى الكلام التالي
        self._embodied(moment, feelings)
        # وديناميكاه المستمرة: تلحق بالزمن، ويدخلها جسدُه وحاجاتُه، ومعنى ما سمع نبضةً — بالتوازي ولا يقرؤها قرار (المرحلة ١)
        self._sense_dynamics(moment)
        self.dynamics.stimulate(moment, understanding.meaning)
        flow = self.dynamics.reading()
        trace.append(
            TraceStep(
                "dynamics",
                "ديناميكاه",
                f"D {flow.drive:.3f} (طاقة {flow.vitals.energy:.2f}، حاجةُ جِدّة {flow.vitals.novelty_need:.2f}، "
                f"صلة {flow.vitals.social_bond:.2f}، اتساق {flow.vitals.coherence:.2f})، نشاطُ وحداته {flow.activity:.2f}",
                "cpu",
                0,
            )
        )
        if soma.arousal >= 0.05 or soma.bond >= 0.02:
            trace.append(
                TraceStep(
                    "nervous",
                    "جهازه العصبي",
                    f"جسدُه إلى مشاعره: نبضٌ {self.nervous.body.heart_bpm:.0f} (إثارة {soma.arousal:.2f})"
                    f" وأوكسيتوسين {self.nervous.modulators.oxytocin_pm:.1f} بيكومول",
                    "cpu",
                    0,
                )
            )
        # ومزاجه يتراكم بما شعر به: نبضةٌ واحدة تحرّكه خطوةً لا قفزة، ويُقال في
        # «كيفك؟» (`Insula.how_am_i`) لا في كل جملة
        mood = self.insula.mood
        mood.observe(moment, feelings, away_ms=vitals.away_ms)
        if abs(mood.valence) >= MOOD_TELL:
            trace.append(
                TraceStep(
                    self.insula.name,
                    self.insula.ar,
                    f"مزاجه {'مرتاح' if mood.valence > 0 else 'منزعج'} ({mood.valence:+.2f})",
                    "cpu",
                    0,
                )
            )
        if feelings.dominant:
            trace.append(
                TraceStep(
                    self.emotion.name,
                    self.emotion.ar,
                    f"{feelings.dominant.name} {int(feelings.dominant.intensity * 100 + 0.5)}٪",
                    "cpu",
                    0,
                )
            )

        #: أسُئل سؤالاً يطلب معرفة؟ من النحو لا من المصنِّف — بنيةٌ لا احتمال.
        #: و«حدّثني عن نفسك» بلا أداة استفهام لكنها طلبُ معرفةٍ أيضاً
        asks_knowledge = (parse.asks is not None and request in ASKS_KNOWLEDGE) or request == "ذات"

        #: أالجوابُ محسومٌ بنيوياً؟ أي: سُئل عن معرفةٍ، ومالكُها ليس فارغاً، ونوعُ
        #: ما عنده يطابق نوعَ الطلب. فلا مجالَ لقرعةٍ ولا لسؤالٍ يردّ السؤال.
        settled = (
            asks_knowledge
            and kind_fits
            and (fact is not None or generalized is not None)
            and not owner_void
        )

        # ١١. الفص الجبهي: الهدف والكبح
        goal = timed(
            self.prefrontal, "حدّد هدفه", "cpu", lambda: self.prefrontal.goal(intero, understanding)
        )
        allowed = timed(
            self.prefrontal,
            "كبح ما لا يصلح الآن",
            "cpu",
            lambda: self.prefrontal.inhibit(
                STRATEGIES,
                InhibitContext(
                    # التحيةُ يقطع فيها النحو: طلبُها «تحية» ومالكها الحوفي، فلا يُمنَع ردُّها
                    # بما تعلّمه المصنِّف. قِيس على دماغ الجوال (٢٨٨ نبضة): انزاح قصدُ «مرحبا»
                    # إلى ASK فحُذف `GREET_BACK` وأُجيب «شو بدك نحكي اليوم؟». وفي اتجاهٍ
                    # واحد: النحو يُبيح التحية، ولا يمنع شيئاً (`tests/test_greeting_drift.py`).
                    intent="GREET" if request == "تحية" else understanding.intent,
                    asked_recently=self._asked_words[-8:],
                    last_strategies=self.prefrontal.recent_strategies,
                    has_fact=fact is not None,
                    has_generalization=generalized is not None,
                    recall_score=recall.best_score,
                    vocab=self.lexicon.size,
                    unknown_count=len(unknown_content),
                    fact_confidence=fact.confidence if fact else 0,
                    generalize_strength=generalized.similarity if generalized else 0,
                    lesson_landed=lesson_landed,
                    # ولا يمتحن قاعدةً في وجه سؤال: مَن سُئل يُجيب.
                    rule_to_test=akin is not None and understanding.intent != "ASK",
                    ambiguous_choice=ambiguity is not None,
                    asks_knowledge=asks_knowledge,
                    answer_ready=settled,
                ),
            ),
        )

        # ————— قانونا الفراغ والغريزة على المسموحات —————
        #
        # الكبح الجبهي يقول ما **يصلح الآن**، وهذان يقولان ما **يجوز أصلاً**.
        # وهما فوقه لا فيه: الجبهي يتعلّم ويُرجّح، والقانون لا يُرجَّح.
        lawful = allowed
        # والفراغ يُقرّ به إقراراً ولا يُلتفّ عليه بسؤال
        if owner_void:
            lawful = ["ADMIT"]
        if not instinct_may_speak(request):
            without_instinct = [s for s in lawful if s != "GREET_BACK"]
            # ولو لم يبقَ غيرُها فالإقرار أولى: تحيّةٌ في وجه سؤالٍ أسوأ من «لا أعرف»
            lawful = without_instinct or ["ADMIT"]
        # وللتحية قانونٌ **موجب** كذلك: طلبُها «تحية» يقطع فيه النحو ومالكُها الحوفي، فردُّها هو
        # المشروع الوحيد. قِيس على دماغ الجوال بعد تدريبٍ بمنهجٍ كلّه «س ص» ممدوح: انزاح قصدُ
        # التحيات إلى `TEACH_FACT` فرجّحت العُقدُ القاعدية `ACKNOWLEDGE` لـ«السلام عليكم» («واضح
        # برضو»). والقانونُ لا يُرجَّح (`tests/test_greeting_drift.py`).
        # وفاتحةٌ اجتماعية من مسار المحادثة ردُّها بالعُرف لا بالترجيح: لا يكبحه الجبهيُّ لأنه «كرّر الأسلوب» —
        # من شُكر بعد شكرٍ يقول «العفو» ثانيةً. قِيس: رابعُ فاتحةٍ متتالية («هل يمكنك مساعدتي؟») حُذف فيها
        # `GREET_BACK` كبحاً للتكرار فسأل «مساعدتي تعني ماذا؟».
        greeting_law = (
            request == "تحية" and ("GREET_BACK" in lawful or (social is not None and social.name is None)) and not owner_void
        )
        if greeting_law:
            lawful = ["GREET_BACK"]
        # وللتعريف باسمٍ كذلك: ما حُفظ اسماً يُتلقّى ولا يُسأل عن لفظه («باسل تعني ماذا؟» بعد «اسمي باسل»)
        naming_law = (
            (introduced is not None or (social is not None and social.name is not None))
            and "ACKNOWLEDGE" in lawful
            and not owner_void
        )
        if naming_law:
            lawful = ["ACKNOWLEDGE"]
        if len(lawful) != len(allowed):
            law_name = "الفراغ" if owner_void else ("التحية" if greeting_law else "الغريزة")
            trace.append(
                TraceStep(
                    "ownership",
                    "جدول الملكية",
                    f"قانونُ {law_name}: بقي {'، '.join(lawful)}",
                    "none",
                    0,
                )
            )

        # ————— ومن عنده جوابٌ محسومٌ لا يُقرّ بجهله —————
        #
        # `settled` معناه: سُئل عن معرفة، وعنده جوابٌ نوعُه نوعُ الطلب، ومالكُه
        # غير فارغ. وكان أثرُه أن تنخفض الحرارةُ فقط، فيبقى «لا أعرف» **مسموحاً**
        # ويختار بينه وبين الجواب ميلٌ متعلَّمٌ في العُقد القاعدية. وقِيس ما يفعله
        # ذلك: `rul-01` — قاعدةٌ استقرأها من ثلاثة شواهد ونجح استقراؤها في البذور
        # الثلاث — أجابت بذرتان وأقرّت الثالثة بجهلٍ لأن شبكتَها مالت هكذا. فالجوابُ
        # محسومٌ بنيوياً والقرارُ متروكٌ للحظّ، وهذا عكس ما يقوله التعليقُ التالي.
        #
        # وسلامةُ الجواب لا تتوقّف على هذا الاختيار: المراجعة بعده تُنزل الضعيفَ إلى
        # ظنٍّ أو إقرار (`review`)، فرفعُ «ADMIT» هنا لا يُطلق جزماً بلا رقيب.
        if settled:
            answering_only = [s for s in lawful if s != "ADMIT"]
            if answering_only and len(answering_only) != len(lawful):
                lawful = answering_only
                trace.append(
                    TraceStep(
                        "ownership",
                        "جدول الملكية",
                        "الجوابُ محسوم: الإقرارُ بالجهل ليس بين المسموحات",
                        "none",
                        0,
                    )
                )

        # ١٢. العُقد القاعدية: أي استجابة أختار؟
        #
        # ————— ولا استكشافَ فوق قرارٍ حتميّ —————
        #
        # الحرارة تُجرّب بين المسموحات ليتعلّم أيّها يُرضي أباه، وكان لها معنى يوم
        # كان الاختيار مفتوحاً. أما بعد جدول الملكية فالجوابُ **محدَّدٌ بنيوياً**.
        # والعشوائية فوق ذلك ليست استكشافاً بل ضجيج — وقد قِيست: «شو تعمل
        # الدرقاوة؟» على ٢٤ دماغاً، اثنا عشر أجابوا واثنا عشر سألوا.
        if settled:
            temperature = EXPLOIT_TEMPERATURE
        else:
            temperature = clamp(
                0.22
                + 0.9 * conflict.level
                + 0.35 * intero.boredom
                + 0.25 * intero.curiosity
                - 0.5 * intero.confidence
                + self.emotion.temperature_shift
                # والمتعب لا يجرّب: من هدفه أن يستريح يلتزم أقصر ما يعرف
                + (-0.25 if goal == "REST" else 0),
                0.08,
                0.65,
            )
        # ————— ١٢أ. ردُّك المتوقَّع على كلّ مسموح (البند ١ من المرحلة ٣، 2026-10-24) —————
        #
        # كان المتنبّئ يتوقّع ردَّك على ما قاله **بعد** أن اختاره، فيُعرَض توقّعُه ولا يمسّ قراراً. فصار يتخيّله على كلّ مسموحٍ قبل
        # الاختيار، وميزةُ كلٍّ (مكافأتُه المتوقَّعة ناقصاً متوسّطَها) تُضاف إلى قيمته بكسبٍ متعلَّمٍ يولد صفراً (`ReplyForecaster.gain`)
        # — فالوليدُ يختار كما كان بالبايت. وردُّك على جوابه السابق يُقرأ هنا قراءةً محضة لأنه دخلُ التوقّع، ويُتعلَّم منه بعد الجواب كما كان.
        asked_now = request in CLARIFYING or percept.is_question
        reply_now = self._read_reply(
            asked=asked_now,
            next_topic=topic,
            next_request=request,
            taught=(learned_pair[0], learned_relation, learned_pair[1]) if learned_pair and learned_relation else None,
            tokens=percept.tokens,
            moment=moment,
        )

        def claim_for(choice: Strategy) -> Claim:
            """الدعوى التي يقولها لو اختار هذا — بها تُرتَّب رتبتُه قبل الاختيار وتُراجَع بعده."""
            claim_fact = (generalized.fact if generalized else None) if choice == "ANSWER_GENERAL" else fact
            episodes, nights = self._evidence_of(claim_fact, wanted or opinion_relation or "جنس")
            return Claim(
                fact=claim_fact,
                # والانتشارُ من الإخوة تعميمٌ بقاعدةٍ من جمعٍ متّفق: «راجح» لا يقين (`certainty_net.RULES`)
                generalized=choice == "ANSWER_GENERAL" or spread_inferred,
                induced=(generalized is not None and generalized.source == "induced") or spread_inferred,
                semantic=generalized is not None and generalized.source == "semantic",
                # والنزاعُ في خزانة الجواب وحدها: الجوابُ المركَّب لا خزانةَ له (`wanted is None`) فلا نزاعَ فيه — كان يُقاس
                # بنزاع **جنس** موضوعه فيُسقَط: «شو تعلمت اليوم؟» ← «لسا ما حكينا شي» لأن آخر درسٍ عليه قولان، و«مين أكبر؟»
                # ← «ما بعرف أفاضل» لأن جنسَ الفائز متنازَع (قِيس 2026-09-23). والرأيُ من حقيقةٍ حقيقية فيُقاس بخزانتها.
                dispute="لا نزاع"
                if fact is None or (wanted or opinion_relation) is None
                else self.parietal.dispute_of(fact.subject, wanted or opinion_relation or "جنس"),
                read=(fact.taught_by if fact else "") == READ_SOURCE,
                seen=seen_fact is not None and fact is seen_fact,
                # ودليلُها: كم ذكرى ولّدتها وكم ليلةً ثبّتها النوم — عددان تتعلّم منهما شبكةُ اليقين وزنَهما من أحكام أبيه (م٢)
                episodes=episodes,
                nights=nights,
            )

        # ومتنبّئٌ لم يتعلّم شيئاً يتوقّع الأنواعَ سواءً فلا ميزةَ لأحد: لا تُحسَب رتبٌ لا تُقرأ
        advantages: dict[str, float] = {}
        if len(lawful) > 1 and self.anticipation.lesson_count > 0:
            previous_kind = reply_now.kind if reply_now is not None else None
            advantages = self.anticipation.advantages(
                {
                    choice: reply_features(
                        choice,
                        KIND_OF.get(choice, "answer"),
                        self.certainty.rank(claim_for(choice)).rank
                        if choice in ("ANSWER_MEMORY", "ANSWER_GENERAL")
                        else None,
                        False,
                        asked_now,
                        previous_kind,
                    )
                    for choice in lawful
                }
            )

        def lean_of(choice: Strategy) -> float:
            # ميل الهدف: يُرجّح ما يوافقه ولا يمنع ما يخالفه — وميلُ المتنبّئ بكسبه المتعلَّم، صفرٌ حتى يصدّقه حكمُك
            goal_lean = GOAL_LEAN if choice in GOAL_FITS[goal] else 0
            return goal_lean + self.anticipation.lean(advantages[choice]) if choice in advantages else goal_lean

        state = self.basal_ganglia.encode_state(
            StateInput(
                understanding=understanding,
                recall_score=recall.best_score,
                has_fact=fact is not None,
                has_generalization=generalized is not None,
                valence=valence,
                conflict=conflict.level,
                intero=intero,
                insula=insula_vec,
                vocab=self.lexicon.size,
                unknown_count=len(unknown_content),
            )
        )
        decision = timed(
            self.basal_ganglia,
            f"اختار استجابته (حرارة {temperature:.2f})",
            self._compute.unit,
            lambda: self.basal_ganglia.select(
                state,
                lawful,
                temperature,
                self._rng,
                self._compute,
                lean_of,
            ),
        )
        lean_adv = advantages.get(decision.strategy)
        if advantages and self.anticipation.gain > 0:
            ranked = sorted(advantages, key=lambda choice: -advantages[choice])
            trace.append(
                TraceStep(
                    self.anticipation.name,
                    self.anticipation.ar,
                    f"مال باختياره بتوقّع ردّك (كسبٌ {self.anticipation.gain:.2f}): "
                    + "، ".join(f"{choice} {self.anticipation.lean(advantages[choice]):+.3f}" for choice in ranked),
                    "cpu",
                    0,
                )
            )

        # ————— ١٢٫٥ المراجعة: مرورٌ واحد، إعادةٌ واحدة، بلا تعاود —————
        #
        # تجري **بعد** اختيار الاستجابة لا قبله، لأنها تراجع دعوىً قائمة لا تختار
        # بين دعاوى. ولها ثلاث سلطات لا رابع: تُعيد إلى المالك، أو تُخفض إلى ظنّ،
        # أو تُسقط إلى «لا أعرف». ولا تُستدعى على الملتبس — ذاك جوابه سؤال.
        asserting = decision.strategy in ("ANSWER_MEMORY", "ANSWER_GENERAL")
        claim = claim_for(decision.strategy)
        certain = self.certainty.rank(claim)
        rank: Rank = certain.rank
        if certain.rank != certain.prior:
            trace.append(
                TraceStep(
                    "review",
                    "المراجعة",
                    f"تواضع: «{certain.rank}» لا «{certain.prior}» — صُحِّح في هذا من قبل",
                    "none",
                    0,
                )
            )
        verdict = Verdict("أُقرّت", "لا دعوى تُراجَع")
        hedge = False
        if asserting and request != "مُلتبس":
            verdict = review(
                ReviewInput(
                    request=request, rank=rank, claim=claim, type_fits=kind_fits, is_redo=False
                )
            )
            if verdict.action == "أُعيدت":
                # الإعادة الوحيدة: يُسأل المالك ثانيةً في أعمّ خزائنه
                again = self.parietal.lookup(topic, "جنس") if topic else None
                again_fits = again is not None and type_fits(
                    request, self.syntax.answer_kind(again.object, "جنس")
                )
                redo_episodes, redo_nights = self._evidence_of(again, "جنس")
                redo_claim = replace(claim, fact=again, episodes=redo_episodes, nights=redo_nights)
                verdict = review(
                    ReviewInput(
                        request=request,
                        rank=self.certainty.rank(redo_claim).rank,
                        claim=redo_claim,
                        type_fits=again_fits,
                        is_redo=True,
                    )
                )
                fact = None if verdict.action == "أُسقطت" else again
            if verdict.action == "أُسقطت":
                fact = None
                generalized = None
            if verdict.action == "أُخفضت":
                hedge = True
            trace.append(
                TraceStep(
                    "review",
                    "المراجعة",
                    f"رتبةُ ما يقوله «{rank}» — {verdict.action}: {verdict.why}",
                    "none",
                    0,
                )
            )

        # ————— والاستراتيجية تتبع المراجعة —————
        #
        # أسقطت المراجعةُ الدعوى؟ إذن لم يُجب من ذاكرته، بل أقرّ بجهله. وترك
        # الاسم الأول على الفعل الثاني يكذب في ثلاثة مواضع معاً. والاسم يتبع الفعل.
        strategy: Strategy = (
            "ADMIT" if asserting and fact is None and generalized is None else decision.strategy
        )

        # ١٣. بروكا: الكلام
        speech = timed(
            self.broca,
            "صاغ جملته",
            "cpu",
            lambda: self.broca.speak(
                SpeechRequest(
                    strategy=strategy,
                    percept=percept,
                    understanding=understanding,
                    recall=recall,
                    fact=fact,
                    generalized=generalized,
                    intero=intero,
                    unknown_words=unknown_content,
                    content_words=content_tokens,
                    word_forms=word_forms,
                    word_genders=word_genders,
                    topic=topic,
                    akin=akin,
                    ambiguity=ambiguity,
                    topic_gender=self.syntax.classify(topic).gender if topic else None,
                    # موضوع سؤالك يُضاف إلى ما سأل عنه في هذه النبضة وحدها: طفل
                    # يُسأل «شو القطة؟» فيردّ «شو القطة؟» يبدو ساخراً لا جاهلاً.
                    asked_before=[*self._asked_words, topic] if topic else self._asked_words,
                    lexicon=self.lexicon,
                    self_name=self.name,
                    rng=self._rng,
                    request=request,
                    complement=complement if fact is known_fact else None,
                    self_report_ar=self_ar,
                    self_admits=self_admits,
                    owner_void=owner_void,
                    # والمراجعة تبلّغ بروكا كيف يُقال ما يُقال، لا ماذا يُقال
                    hedge=hedge,
                    social_reply=social.reply if social is not None else None,
                )
            ),
        )

        # ١٤. المخيخ: الإتقان ومنع التكرار
        refined = timed(
            self.cerebellum,
            "أتقن صياغته",
            "cpu",
            lambda: self.cerebellum.refine(speech.text),
        )

        # ١٥. ما بعد الكلام: تخزين، وتعلّم أسلوب أبيه، وتعلّم من غريزته
        # والجِدّةُ خطأُ تنبّؤ (المرحلة ٥): ما توقّعه قبل كلامك — قصدُك وأوّلُ كلمة — ثم مفاجأتُه بكلّ كلمةٍ وبالقصد
        expected = self.entorhinal.expectation()
        novelty = self.entorhinal.novelty(percept.tokens, understanding.intent)
        # والإثارةُ تحفر الذكرى: ما جرى وقلبُه يخفق يُعاد في النوم أكثر ويُنسى آخراً (النورأدرينالين يقوّي التثبيت). الهرمونُ
        # يرفع جِدّتَها فيُرجِّح إعادتَها ويؤخّر نسيانَها — لا الجوابَ، **ولا عتبةَ حفظ**: كلُّ ما يُقال يُحفَظ (كان هذا التعليقُ
        # يقول «يضبط عتبةَ الحفظ» ولا عتبةَ في الشيفرة — قِيس 2026-10-18). والجسدُ الساكن صفرٌ فلا يتغيّر شيء
        felt_arousal = max(0.0, soma.arousal - AROUSAL_MEMORY_FLOOR) / (1 - AROUSAL_MEMORY_FLOOR)
        novelty = clamp(novelty + AROUSAL_MEMORY * felt_arousal * (1 - novelty), 0, 1)
        stored_episode = self.hippocampus.store(
            said=percept.raw,
            tokens=percept.tokens,
            meaning=[float(x) for x in understanding.meaning],
            intent=self._remembered_intent(
                understanding.intent, learned_pair, introduced is not None, request
            ),
            subject=learned_pair[0] if learned_pair else bound.subject,
            object=learned_pair[1] if learned_pair else bound.object,
            novelty=novelty,
            # ولا تُخمَّن علاقةٌ لذكرى لم تُعلَّم حقيقةً: None تعني «لا علاقة هنا»،
            # والنومُ يتجاوزها. والتخمين هو ما احتلّ خزانة الجنس أوّلاً.
            relation=learned_relation,
            replied=refined,
            reward=0,
            tick=self._ticks,
            # ووزنُها العاطفي: ما أصعده هذا الكلام (2026-10-18)
            feeling=impact.feeling,
            intensity=impact.intensity,
            valence=impact.valence,
            # وما سُئل عنه وفي أيّ خزانة: به يُعرَف أنها لم تُحَلّ ما دام لا يعرف جوابها (`open_memories`)
            about=self.parietal.key_of(topic) if percept.is_question and topic and wanted else None,
            asked=wanted if percept.is_question and topic and wanted else None,
        )
        # ورقيبُه: عادت هذه الذكرى من الخارج — أبوه علّمها أو سأل عنها (`core/introspection.py`)
        observed = self._memory_key(stored_episode)
        if observed is not None:
            self.monitor.observe(
                observed, moment, outer=True, intensity=impact.intensity, valence=impact.valence
            )
        # والحقيقةُ تحمل ذكراها (المرحلة ٤): من أين عرفها يُسأل عنه الحُصين، والنومُ يوحّدها منه
        if learned_pair and learned_relation:
            self.parietal.link_episode(learned_pair[0], learned_relation, learned_pair[1], stored_episode.id)
            # وزمنُها إن قيّدها به («الشاي سخن بالشتاء»)، وبلاه يُطلَق ما كان مقيَّداً — قالها أبوه عامّةً
            self.parietal.note_context(
                learned_pair[0], learned_relation, learned_pair[1], context_in(percept.tokens, exclude=learned_pair)
            )
        self.entorhinal.record(percept.tokens, understanding.intent)

        # ما تحدّثنا عنه يبقى حاضراً للضمير التالي — وللمحمول المحذوف بعده.
        remembered_topic = bound.subject or resolved_subject or parse.topic or topic
        if remembered_topic:
            form = self.syntax.classify(remembered_topic)
            self._recent_topics.append(_RecentTopic(remembered_topic, form.gender, form.number))
            if len(self._recent_topics) > 6:
                self._recent_topics = self._recent_topics[-6:]

        self.prefrontal.push(
            Turn(
                said=percept.raw,
                replied=refined,
                tick=self._ticks,
                strategy=strategy,
            )
        )

        # التعلّم من الغريزة: حين يكون النمط السطحي صريحاً، تُدرَّب القشرة عليه.
        # هكذا يتعلّم الطفل الأول: غريزته معلّمه حتى يأتي معلّم أحسن — أبوه.
        if reflex.strength >= 0.6:
            self.temporal.teach_intent(percept, gated.bag, reflex.intent, 0.01)

        if speech.kind == "question":
            self._questions_asked += 1
            if speech.about:
                self._asked_words.append(speech.about)
            if len(self._asked_words) > 64:
                self._asked_words = self._asked_words[-64:]

        # ————— خطأُ التنبّؤ: ما جاء بعد جوابه السابق (المرحلة ٥) —————
        #
        # كان الجوابُ المعلَّق يُكتَب فوقه هنا بلا أثرٍ إن لم يكن كلامُك حكماً صريحاً: من ٤٨ جواباً في حوارٍ طبيعي على نسخة دماغ
        # الأب وصلت نواةَ المتكأ إشارةٌ من ١٢ والعقدَ القاعدية من صفر. فيُقرأ ردُّك عليه أوّلاً (متابعة، إعادة، تصويب، سؤال، تجاهل)
        # ويتعلّم منه — ثم يُكتَب الجديد.
        # (قُرئ قبل الاختيار في ١٢أ — قراءةٌ محضة — ويُتعلَّم منه هنا كما كان، فلا يتغيّر ما تراه العقدُ ساعةَ اختيارها)
        reply_read = (
            self._learn_from_reply(self._pending, reply_now.kind, reply_now.why)
            if reply_now is not None and self._pending is not None
            else None
        )
        if reply_read is not None:
            trace.append(TraceStep(self.nucleus_accumbens.name, self.nucleus_accumbens.ar, reply_read.ar(), "cpu", 0))
        forced_now = len(lawful) == 1 or strategy != decision.strategy
        forecast_x = reply_features(
            strategy, speech.kind, rank if asserting else None, forced_now, asked_now,
            reply_read.kind if reply_read is not None else None,
        )
        forecast = self.anticipation.forecast(forecast_x)

        self._pending = PendingJudgement(
            tick=self._ticks,
            said=percept.raw,
            replied=refined,
            meaning=understanding.meaning.copy(),
            state=state.copy(),
            strategy=strategy,
            intent=understanding.intent,
            subject=bound.subject,
            object=bound.object,
            topic=topic,
            saw_features=vision.features.copy() if asking_about_sight and vision else None,
            named_from_sight=(recognized.name if recognized else None)
            if asking_about_sight
            else None,
            # وما جزم به حقيقةٌ **من خزانة** وحدها: الجوابُ المركَّب (تصديقٌ، اختيارٌ، جلسةٌ، ذاتٌ، رأيٌ، شعورٌ)
            # يُبنى حقيقةً آنيّة لا خزانةَ لها (`wanted is None`) ومحمولُها لفظُ الجواب — «اي»، «الفيل»، «حكينا عن…».
            # وكان المدحُ عليه يكتبه جنساً بلسان أبيه: «العصفور بيطير؟ ← اي ← أحسنت» محت «طائر» وكتبت `عصفور ← نعم`.
            # وما يراه بعينه شأنُ الصدغية السفلية (`named_from_sight`)، لا الجُداري.
            asserted_object=(
                (fact.object if fact else None)
                if strategy == "ANSWER_MEMORY"
                else ((generalized.fact.object if generalized else None) if strategy == "ANSWER_GENERAL" else None)
            )
            if wanted is not None and (seen_fact is None or fact is not seen_fact)
            else None,
            relation=wanted,
            request=request,
            request_decision=understood,
            phrase_choice=self.broca.phrasing.last,
            certainty=certain if asserting and claim.fact is not None else None,
            # ومفروضةٌ كذلك ما غيّرته المراجعةُ بعد اختيارها: اختارت العقدُ القاعدية جواباً فأسقطته
            # المراجعةُ إلى إقرار، فتصحيحُ الأب على «لا أعرف» لا يُنسَب إلى اختيارٍ لم تختره (نظيرُ قانون الفراغ).
            forced=forced_now,
            lean_adv=lean_adv,
            predicted_valence=valence,
            conflict_signals=conflict.signals.copy() if conflict.signals is not None else None,
            conflict_level=conflict.level,
            at_ms=moment,
            forecast_x=forecast_x,
            forecast=forecast,
        )
        trace.append(
            TraceStep(
                self.anticipation.name,
                self.anticipation.ar,
                f"يتوقّع ردَّك على جوابه: {forecast.ar()}",
                "cpu",
                0,
            )
        )
        self._last_seen_at = moment

        # ————— وما وقف عنده، يُذكَر ولا يُطلَب —————
        #
        # يُحسَب هنا لأن ما يلزمه كلُّه حاضر — الموضوع، وما جهله من كلماته، وجنس
        # كلامه — ولا يُنفَّذ هنا: النبضةُ لا تلمس شبكةً أبداً. والامتحان ينبض
        # مئات النبضات في ثوانٍ، فطلبٌ على الشبكة في كل نبضة يُبطله من أصله.
        # والذي يطلب هو الأب حين يرى «يدوّر…» — انظر `wonders_about` و`look_up`.
        self._wonder = self._wonder_word(
            topic, unknown_content, content_tokens, speech.kind, percept.is_question
        )

        trace.append(
            TraceStep(
                self.entorhinal.name,
                self.entorhinal.ar,
                f"جِدّة اللحظة {novelty * 100:.0f}% — مفاجأتُه بكلامك"
                + (
                    f"؛ توقّع قصدك «{expected.intent}» بـ{expected.intent_p * 100:.0f}% وجاء «{understanding.intent}»"
                    if expected.intent
                    else ""
                ),
                "none",
                0,
            )
        )
        trace.append(
            TraceStep(
                self.orbitofrontal.name,
                self.orbitofrontal.ar,
                f"قيمة «{strategy}» التاريخية: {self.orbitofrontal.expected(strategy):.2f}، "
                f"وفي مثل هذا القصد: {self.orbitofrontal.expected(strategy, understanding.intent):.2f}",
                "none",
                0,
            )
        )
        trace.append(TraceStep("goal", "هدفه الآن", _goal_ar(goal), "none", 0))

        return TickOutput(
            text=refined,
            kind=speech.kind,
            strategy=strategy,
            intent=understanding.intent,
            confidence=clamp(1 - conflict.level, 0, 1),
            # وعددُ ما يعرفه يقين، فهو يعدّه لا يتذكّره. أمّا سؤالُ الشعور فإقرارٌ
            # لا يُوسَم بيقين — ولا يتركه للمراجعة، فحقيقتُه الآنية ثقتُها واحد
            # وكانت تُخرجه «يقين» وهو يقول «ما بعرف». وسؤالُ حاله («حال») جوابُه فراغٌ منذ 2026-10-18
            # فيُوسَم كبقية الإقرارات (كان «يقين» لكل «حال»).
            rank="يقين"
            if request == "ذات" and speech.kind == "answer"
            else "ضعيف"
            if request == "ذات"
            else (rank if asserting else "ضعيف"),
            used_episodes=tuple(e.id for e in recall.episodes),
            trace=tuple(trace),
        )

    def _introduction(self, percept: Percept) -> tuple[str, str] | None:
        """طرفا التعريف بالنفس: «أنا **باسل** أبوك» ← («اسمي»، «باسل»)، أو None.

        ومفتاحُه مفتاحُ «اسمي باسل» نفسُه، وإلا صار للأب اسمان لا يلتقيان: يسأل
        «شو اسمي؟» فيبحث تحت «اسمي» ولا يجد شيئاً تحت «انا».

        ولفظُ القرابة شرطٌ لا زينة: «أنا مشغول» و«أنا هون» جملتان كجملة التعريف
        في كل علامةٍ ظاهرة — ضميرٌ ثم كلمة — والنحوُ لا يفرّق بينهما إلا بها.
        وبلا هذا الشرط يُحفَظ «اسمي ← مشغول». فمن قال «أنا باسل» وحدها لم يُحفَظ
        له اسم، وبابُ «اسمي باسل» مفتوحٌ ويعمل — والفراغ خيرٌ من اسمٍ مختلَق.

        ————— والصيغةُ ثلاثُ كلماتٍ لا أكثر، والاسمُ ما لا علامةَ فيه على غير الاسم (2026-09-23) —————

        كان يأخذ **أوّلَ** كلمةٍ ليست قرابةً ولا فعلاً في جملةٍ فيها لفظُ قرابة، فقِيس: «انا صديق ابوك» ← «اسمك صديق»،
        و«انا ابوك يا حبيبي» و«…بس» و«…الله يحميك» و«…وبحبك» تجعل الاسمَ «حبيبي» و«بس» و«الله» و«وبحبك». فصارت
        الصيغةُ ما يقوله الأبُ حين يعرّف بنفسه وحده: ضميرٌ وقرابةٌ واسمٌ بأيّ ترتيب («أنا باسل أبوك»، «أنا أبوك
        باسل»)، والنداءُ في آخرها لا يدخلها («… يا زبير»). وما سواها يبقى بلا اسم — وبابُ «اسمي باسل» مفتوح.
        """
        if percept.is_question:
            return None
        tokens = list(percept.tokens)
        if "يا" in tokens:
            tokens = tokens[: tokens.index("يا")]
        if len(tokens) != 3:
            return None
        key = PRONOUN_NAME_KEYS.get(tokens[0])
        if key is None:
            return None
        if tokens[1] in KINSHIP and tokens[2] not in KINSHIP:
            word = tokens[2]
        elif tokens[2] in KINSHIP and tokens[1] not in KINSHIP:
            word = tokens[1]
        elif tokens[1] == key and tokens[1] in NAME_INTRODUCERS:
            # «انا اسمي باسل» / «انت اسمك زبير»: لفظُ التسمية نفسُه قرينةٌ أقوى من القرابة، والموقعُ يحكم
            # كما في «اسمي باسل» — فلا يُمتحن اللفظ بـ`_could_be_name`.
            return (key, tokens[2])
        else:
            return None
        return (key, word) if self._could_be_name(word) else None

    def _could_be_name(self, word: str) -> bool:
        """أيصلح هذا اللفظ اسماً لأبيه؟ الاسمُ نكرةٌ بلا أداة، لا فعلٌ ولا حرفٌ ولا صفة، ولا شيءٌ يعرف جنسَه.

        وكلُّ شرطٍ هنا يُسكت ولا يزيد ادّعاءً: أبٌ اسمُه «نور» (يعرف جنسَه) أو «وليد» (يبدأ بواو العطف) لا يُحفَظ
        اسمُه من هذه الصيغة — ويُحفَظ من «اسمي نور». والفراغُ خيرٌ من اسمٍ مختلَق.
        """
        if len(word) < 2 or word in STOP_WORDS or word in NAME_FILLERS:
            return False
        if normalize_arabic(word) in self._names() - self._father_name():
            return False  # اسمُه هو: «انا ابوك زبير» نداءٌ لا تعريف
        if word.startswith("ال") or (word.startswith("و") and len(word) > 3):
            return False  # معرَّفٌ («الله»، «اليوم») أو معطوفٌ («وبحبك»)
        form = self.syntax.classify(word)
        # والحالُ ليست اسماً: «أنا تعبان أبوك» — والصفةُ تُعرَف من النحو
        if form.pos in ("فعل", "حرف") or self.syntax.describes(form.stem):
            return False
        # واسمُ جنسٍ يعرفه ليس اسمَ عَلَم: «انا صديق ابوك» — «صديق» إنسانٌ عنده
        return self.parietal.lookup(word, "جنس") is None

    def _father_name(self) -> set[str]:
        father = self.parietal.lookup(FATHER_NAME_KEY)
        return {father.object} if father is not None else set()

    def _salient_topic(self, percept: Percept, weights: Sequence[float]) -> str | None:
        """أعلى كلمة انتباهاً ليست أداة استفهام — عمّا يسألني أبي."""
        if not percept.tokens:
            return None
        best: str | None = None
        best_weight = -math.inf
        for i, token in enumerate(percept.tokens):
            if token in QUESTION_WORDS or token in STOP_WORDS:
                continue
            # والحرف لا يصلح موضوعاً بحال، ويُعرَف من النحو لا من قائمةٍ هنا
            if self.syntax.classify(token).pos == "حرف":
                continue
            # وإطارُ السؤال ليس موضوعَه: «شو تعمل الدرقاوة؟» موضوعُها «الدرقاوة»
            if percept.is_question and (
                self.syntax.frames_question(token) or token == self.syntax.question_verb(percept.tokens)
            ):
                continue
            w = weights[i] if i < len(weights) else 0
            if w > best_weight:
                best_weight = w
                best = token
        return best

    # ————— حكم الأب: هنا يقع أهم تعلّم في الدماغ كله —————

    @property
    def pending_tick(self) -> int | None:
        """نبضةُ الجواب الذي ينتظر حكمَ الأب (`PendingJudgement.tick`) — أو None إن لم يبقَ جوابٌ معلَّق.

        بها تُلحِق الشاشةُ وسمَ الحكم بفقاعة ذلك الجواب بعينها، لا بآخر ما قاله: بينهما قد تقع مبادرةٌ منه، أو مراجعةُ
        درسٍ على الموسوعة، أو ردُّ أمرٍ لا يُنشئ جواباً معلَّقاً — وحكمُك يقع على الجواب المعلَّق لا عليها.
        """
        return self._pending.tick if self._pending is not None else None

    # ————— خطأُ التنبّؤ بردّك (المرحلة ٥) —————

    def _read_reply(
        self,
        *,
        asked: bool,
        next_topic: str | None,
        next_request: str,
        taught: tuple[str, str, str] | None,
        tokens: Sequence[str],
        moment: float,
    ) -> ReadReply | None:
        """يقرأ كلامَك ردّاً على جوابه المعلَّق (`anticipation.read_reply`) — قراءةٌ محضة، أو None حين لا يُقرأ.

        والتعلّمُ منه في `_learn_from_reply`: يُقرأ قبل الاختيار لأن نوعَه دخلُ التوقّع، ويُتعلَّم منه بعد الجواب كما كان.
        """
        pending = self._pending
        if pending is None or pending.observed or pending.forecast_x is None:
            return None
        key = self.parietal.key_of
        return read_reply(
            ReplyContext(
                topic=key(pending.topic) if pending.topic else None,
                asserted=key(pending.asserted_object) if pending.asserted_object else None,
                request=pending.request,
                relation=pending.relation,
                strategy=pending.strategy,
                asked=asked,
                next_topic=key(next_topic) if next_topic else None,
                next_request=next_request,
                taught=(key(taught[0]), taught[1], key(taught[2])) if taught else None,
                tokens=frozenset(key(t) for t in tokens) - {""},
                gap_ms=max(0.0, moment - pending.at_ms) if pending.at_ms else 0.0,
            )
        )

    def _learn_from_reply(
        self, pending: PendingJudgement, kind: ReplyKind, why: str, *, explicit_rpe: float | None = None
    ) -> ObservedReply:
        """ما جاء بعد جوابه: يتعلّم منه المتنبّئُ دائماً، ونواةُ المتكأ والعقدُ القاعدية حين يكون للردّ مكافأة.

        والصريحُ («أحسنت»، «لا غلط») تعلّمت منه النواةُ والعقدُ في `judge` بالمعدّل الكامل (`explicit_rpe` خطؤه هناك)؛
        والضمنيُّ هنا بنسبةٍ منه (`IMPLICIT_RATE`) كما قال الأب. وما فُرض لا تتعلّم منه العقد — قانونُ الفراغ نفسُه.
        """
        pending.observed = True
        forecast = pending.forecast
        expected = forecast.of(kind) if forecast is not None else 1 / len(REPLY_KINDS)
        surprise = self.anticipation.learn(pending.forecast_x, kind) if pending.forecast_x is not None else 0.0
        reward = REPLY_REWARD[kind]
        reward_error: float | None = None
        reached_accumbens = reached_ganglia = False
        if kind in EXPLICIT:
            reward_error = explicit_rpe
            reached_accumbens = True
            reached_ganglia = not pending.forced
        elif reward != 0:
            context = self.nucleus_accumbens.context(
                pending.predicted_valence, pending.conflict_level, pending.forced, pending.strategy
            )
            reward_error = self.nucleus_accumbens.rpe(reward, self.nucleus_accumbens.predict(context))
            self.nucleus_accumbens.learn(context, reward, ACCUMBENS_LR * IMPLICIT_RATE)
            reached_accumbens = True
            if not pending.forced:
                ganglia = self.basal_ganglia.learn(pending.state, pending.strategy, reward, GANGLIA_LR * IMPLICIT_RATE)
                self.anticipation.learn_gain(pending.lean_adv, ganglia.dopamine, LEAN_LR * IMPLICIT_RATE)
                reached_ganglia = True
        observed = ObservedReply(kind, why, expected, surprise, reward_error, reached_accumbens, reached_ganglia)
        self.last_reply_observed = observed
        return observed

    async def judge_from_reply(
        self, text: str
    ) -> tuple[Literal["praise", "correct"], JudgeResult] | None:
        """يحكم على جوابه الأخير من **كلامك التالي** — بلا زرّ — ويقول لماذا.

        تعيد (نوعَ الحكم، نتيجتَه)، ونتيجتُه أوّلُ ما فيها «لماذا». و`None` إن لم
        تكن الجملة حكماً بيقين (انظر `core/verdict.py`): فتمرّ درساً عادياً في
        `hear`. ولا حكمَ على ما لا حكمَ عليه: لا جوابَ معلَّق، أو كان آخرُ ما
        قاله **سؤالاً** — فما تقوله بعده جوابُك لا حكمُك.
        """
        pending = self._pending
        # وسؤالُ التوضيح («شو بدّك تعرف عن هالشي؟») سؤالٌ وإن جاء باستراتيجية الإقرار: «لا، قصدي القطة» بعده جوابٌ
        # لا حكم — وكانت تُقرأ تصحيحاً (‎−١ وحزن) وتُحفَظ `قصدي ← قطه` بلسان أبيه (قِيس 2026-09-23)
        if pending is None or pending.strategy == "ASK_QUESTION" or pending.request == "مُلتبس":
            return None
        reading = read_verdict(text)
        # والشكرُ ليس حكماً على الجواب: لا يمرّ هنا (`thanked`)، والجوابُ المعلَّق يبقى لحكمٍ يأتي بعده
        if reading is None or reading.verdict == "thanks":
            return None

        result = await self.judge(Feedback(verdict=reading.verdict, correction=reading.correction))
        if reading.verdict == "praise":
            why = f"فهم من كلامك «{reading.cue}» أنك تمدحه"
        elif reading.correction:
            why = f"فهم من كلامك «{reading.cue}» أنك تصحّحه، والصواب عندك «{reading.correction}»"
        else:
            why = f"فهم من كلامك «{reading.cue}» أنك تصحّحه — ولم تقل الصواب فلم يتعلّم بديلاً"
        return reading.verdict, replace(result, learned=[why, *result.learned])

    async def thanked(self, text: str, at: float | None = None) -> str | None:
        """«شكرا»، «يسلمو»، «مشكور»، «تسلم»، «ممنون»: شكرٌ لا حكم — يعيد ردَّه، أو `None` إن لم تكن الجملةُ شكراً.

        لا يمرّ بـ`judge` فلا يتعلّم منه شيءٌ عن **جودة الجواب** (العقد والحزام والمتكأ والمدارية واليقين والصيغة)،
        والجوابُ المعلَّق يبقى كما هو فيُحكَم عليه بعده. ويذهب إلى **حاجة الاجتماع** في إرادته (`Will.heard`): كلامٌ من
        محدِّثه يُشبعها، وإن كان ما بادر به ينتظر ردّاً فهذا ردُّه — بوسم اللوزة **المتعلَّم** لكلامه لا بقائمة ألفاظ،
        كما يُكافأ كلُّ ردٍّ (قاعدةُ الإرادة). وإلى التعلّق حين يصير التعلّقُ يتحرّك (المرحلة ٣، بقرار الأب) — لا الآن:
        تعلّقُه على جوال الأب ٠٫٩٩٨ مشبَع. ولا يُسمَع (`hear`): لا ذكرى ولا نبضة، كما لا يُسمَع الحكمُ المقروء.
        """
        reading = read_verdict(text)
        if reading is None or reading.verdict != "thanks":
            return None
        moment = _wall_ms() if at is None else at
        self.will.heard(moment, self._heard_valence(text))
        # والشكرُ نوعُ ردٍّ يتوقّعه المتنبّئ (المرحلة ٥) بلا مكافأة — لا يُعلِّم النواةَ ولا العقدَ شيئاً عن الجودة
        pending = self._pending
        if pending is not None and not pending.observed and pending.forecast_x is not None:
            self._learn_from_reply(pending, "شكر", "شكرتَه")
        await self.save()
        found = self.conversation.match(text)
        return found.reply if found is not None and found.act == "شكر" else THANKS_REPLY

    def _heard_valence(self, text: str) -> float:
        """وسمُ اللوزة المتعلَّم لكلامٍ سمعه — قراءةٌ محضة كما في `self_judge`: `perceive` بلا تعلّم و`peek` لا `gate`."""
        percept = self.lexicon.perceive(text, False)
        reflex = self.brainstem.reflex_intent(percept)
        gate = self.thalamus.peek(percept, self.hypothalamus.state, self._compute)
        understanding = self.temporal.understand(percept, gate.bag, reflex, self._compute)
        return self.amygdala.valence(understanding.meaning, self._compute)

    def verdict_reply(self, verdict: Literal["praise", "correct"], result: JudgeResult) -> str:
        """ردٌّ قصيرٌ على حكم أبيه — بالكلام أو بالزرّ — لا يقول إلا ما وقع في `judge` (المرحلة ١، بقرار الأب).

        المدحُ ردُّه موجز. والتصحيحُ يعيد المعلومةَ المصحَّحة كما حُفظت («آه، الشمس نجم»)، فيرى أبوه أنها وصلت
        بلفظها؛ وما لم يُحفَظ لا يُدَّعى حفظُه: صوابٌ لا خزانةَ له يُقال إنه سُمع ولم يُحفَظ. و«خطأ» وحدها على ما جزم
        به تُهدَم بها ثقتُه ويُقال «طيب» — كانت «ما عدت متأكّد منها»، عبارةٌ عن حال يقينه (مبدأ «لا تمثيل»)؛ والثقةُ ترى في الأثر.
        """
        shami = self.broca.speaks_shami
        if verdict == "praise":
            return "شكراً" if shami else "شكراً لك"
        if result.seen_as:
            return f"آه، هاد {result.seen_as}" if shami else f"فهمت: هذا {result.seen_as}"
        if result.restated is not None:
            subject, obj = result.restated
            return f"آه، {subject} {obj}" if shami else f"فهمت: {subject} {obj}"
        if result.homeless:
            return "سمعتها، بس ما عندي وين أحفظها لسا" if shami else "سمعتُها، لكن لا مكانَ عندي أحفظها فيه بعد"
        return "طيب" if shami else "حسناً"

    def _fresh_evidence(self, percept: Percept, word: str) -> bool:
        """أشاهدٌ جديدٌ هذا على الكلمة؟ — نُطقت صريحةً في الجملة (لا مرجعاً مقدَّراً)، ولم تُسمَع الجملةُ نفسُها قبلُ.

        قِيس: «الكلب حيوان» ثم «صغيرة» ثلاثاً — فتُقدَّر «صغيرة» للكلب، وتُعَدّ ثلاثَ شواهد، فيصير الكلبُ مؤنّثاً
        ويسأل «هل الكلب دائماً صغيرة؟». والجملةُ المكرَّرة شاهدٌ واحد، والمقدَّرُ ليس شاهداً على لفظه.
        """
        key = self.parietal.key_of(word)
        if not key or not any(self.parietal.key_of(t) == key for t in percept.tokens):
            return False
        heard = (key, " ".join(percept.tokens))
        if heard in self._word_evidence:
            return False
        self._word_evidence.add(heard)
        return True

    def _learn_word_classes(self, subject: str, obj: str, relation: str, percept: Percept) -> list[str]:
        """شواهدُ تصنيف الكلمة من درسٍ سمعه — كما يتعلّم الطفلُ أقسامَ الكلام من الكلام (`core/word_net.py`).

        ويعيد ما انقلب فيه تصنيفٌ ليُعرَض في «ما جرى في دماغه». ولا تنقلب كلمةٌ من شاهدٍ واحد: ثلاثةٌ متّفقة، في
        جملٍ مختلفة، ولفظُها فيها صريح (`_fresh_evidence`).
        """
        if not self._fresh_evidence(percept, subject):
            return []
        before = self.syntax.classify(subject)
        gender = self.syntax.agreement_gender(obj) if relation == "صفة" else None
        self.syntax.learn_word(subject, pos="اسم", gender=gender)
        notes: list[str] = []
        after = self.syntax.classify(subject)
        shown = self.lexicon.as_said(after.stem) or subject
        if gender is not None and after.gender != before.gender and after.gender == gender:
            notes.append(f"تعلّم من المطابقة أن «{shown}» {'مؤنّثة' if gender == 'مؤنث' else 'مذكّر'}")
        if after.pos != before.pos and after.pos == "اسم":
            notes.append(f"تعلّم أن «{shown}» اسم")
        if relation == "فعل":
            was = self.syntax.classify(obj).pos
            self.syntax.learn_word(obj, pos="فعل")
            if was != "فعل" and self.syntax.classify(obj).pos == "فعل":
                notes.append(f"تعلّم أن «{obj}» فعل")
        return notes

    def _learn_word_number(self, noun: str, amount: int, percept: Percept) -> list[str]:
        """«عندي ثلاث قطط»: المعدودُ من الثلاثة إلى العشرة جمع، ومن الحادي عشر مفرد («عشرون قطة»). وما سواها لا يدلّ."""
        number = "جمع" if 3 <= amount <= 10 else "مفرد" if amount >= 11 else None
        if number is None or not self._fresh_evidence(percept, noun):
            return []
        was = self.syntax.classify(noun).number
        self.syntax.learn_word(noun, number=number)
        now = self.syntax.classify(noun).number
        if now != was and now == number:
            return [f"تعلّم من العدّ أن «{noun}» {'جمع' if number == 'جمع' else 'مفرد'}"]
        return []

    def _learn_from_clarification(self, understood: RequestDecision, moment: float, trace: list[TraceStep]) -> None:
        """استوضح جملةً («ما فهمت عليك») فأعاد محدِّثُه سؤالَه بصيغةٍ واضحة: الأولى تعني ما طلبته الثانية.

        وهذا تعلّمُ الطفل للمسكوكات: لا يعرف «كيف بتعمل هالشي؟» أصفةٌ أم فعل، فيسأل، فيُقال له «شو بيعمل؟» — فيعرفها
        المرّةَ القادمة. ولا يُتعلَّم إلا من سؤالٍ واضح الطلب (`CLARIFYING`) وفي مهلةٍ قصيرة (`CLARIFY_WINDOW_MS`):
        خبرٌ أو تحيةٌ بعد الاستيضاح ليسا جواباً عنه.
        """
        asked = self._unclear
        self._unclear = (understood, moment) if understood.request == "مُلتبس" else None
        if asked is None or understood.request not in CLARIFYING:
            return
        unclear, at = asked
        if not 0 <= moment - at <= CLARIFY_WINDOW_MS:
            return
        self.syntax.learn_request(unclear, understood.request, lex_rate=CLARIFY_LEX_RATE)
        trace.append(
            TraceStep(
                self.syntax.name,
                self.syntax.ar,
                f"تعلّم من استيضاحك أن «{unclear.said}» تطلب «{understood.request}»",
                "cpu",
                0,
            )
        )

    def _judge_source(self, pending: PendingJudgement, *, praised: bool) -> str | None:
        """المصدرُ الذي يُحسَب عليه حكمُ الأب: إن كان الجوابُ جزماً بحقيقةٍ **مقروءة** عُرف من أين قُرئت."""
        asserted = pending.subject or pending.topic
        if not asserted or not pending.asserted_object:
            return None
        held = self.parietal.lookup(asserted, pending.relation or "جنس")
        if held is None or held.taught_by != READ_SOURCE:
            return None
        domain = self.fact_domain(asserted, held.object, pending.relation or "جنس")
        return self.credibility.judged(self.parietal.key_of(asserted), praised, domain=domain, now=_wall_ms())

    async def judge(self, feedback: Feedback) -> JudgeResult:
        pending = self._pending
        if pending is None:
            return JudgeResult(0.0, [])
        # نبضةٌ مطلوبة بعينها ولم تعد هي المعلّقة: لا خزانة إلا لآخر تبادل،
        # فالصدق ألّا نحكم على غيره بدل أن نحكم على الخطأ بحكمٍ يخصّ نبضةً غيرها
        if feedback.tick is not None and feedback.tick != pending.tick:
            return JudgeResult(0.0, [])

        reward = 1.0 if feedback.verdict == "praise" else -1.0
        learned: list[str] = []
        # ما يفعله الحكمُ بعينه — يُعاد في `JudgeResult` ومنه يُصاغ ردُّه القصير (`verdict_reply`)
        restated: tuple[str, str] | None = None
        doubted = homeless = False
        seen_as: str | None = None

        judged_episode = self.hippocampus.annotate(pending.tick, pending.replied, reward)

        # تصحيح التسمية البصرية: أخطر من تصحيح الكلام لأنه يُعدّل ما يراه لا ما
        # يحفظه. ويمرّ على نفس منطق الحقائق: لا يُمحى النموذج من مرة واحدة.
        if pending.saw_features is not None and pending.named_from_sight:
            if reward > 0:
                self.inferotemporal.confirm(
                    pending.named_from_sight, pending.saw_features, self._ticks
                )
                learned.append(f"ثبّت أن ما رآه هو «{pending.named_from_sight}»")
            else:
                # والاسمُ الصحيح كلمتُه وحدها: «لا، هذه كرة» كانت تُعلّم العينَ أن اسمَ ما تراه «هذه كرة»
                named = [
                    w
                    for w in (feedback.correction or "").split()
                    if normalize_arabic(w).strip("،,.!") not in DEMONSTRATIVE_KEYS | STOP_WORDS
                ]
                right_name = named[0].strip("،,.!") if len(named) == 1 else None
                self.inferotemporal.correct(
                    pending.named_from_sight, right_name, pending.saw_features, self._ticks
                )
                seen_as = right_name
                learned.append(
                    f"تعلّم بعينه أن هذا «{right_name}» لا «{pending.named_from_sight}»"
                    if right_name
                    else f"أضعف أن ما رآه «{pending.named_from_sight}»"
                )
        # ما يُشعِر يُحفَر أعمق: شدّة شعوره تضاعف معدّل وسم اللوزة.
        self.amygdala.condition(pending.meaning, reward, 0.05 * self.emotion.imprint)
        self.thalamus.reinforce(reward)

        # ————— ولا يُعاقَب على ما لم يختره —————
        #
        # قانونُ الفراغ يفرض الإقرارَ فرضاً: سُئل «وين الكنكارو؟» ولا خزانةَ
        # أمكنةٍ عنده، فلم يبقَ في يده إلا «لا أعرف وين» — وهو الصواب. فإن صحّحه
        # أبوه بعدها ضُعِّف «الإقرار بالجهل» في مثل هذا الموضع.
        #
        # فما فُرض لا يُعزَّز ولا يُثبَّط. ويبقى الدرسُ نفسه محفوظاً: الحقيقة
        # تُهدَم، والتصحيح يُتعلَّم، والذكرى تُوسَم — كلُّ ذلك يجري. الذي يُستثنى
        # سطرٌ واحد: قيمةُ الاستراتيجية التي لم يخترها.
        if pending.forced:
            dopamine = 0.0
        else:
            dopamine = self.basal_ganglia.learn(pending.state, pending.strategy, reward).dopamine
            # وكسبُ ميل المتنبّئ: كم سبقت ميزتُه ساعةَ الاختيار ما فات العقدَ من حكمك (دوبامينها) — صفرٌ حتى تصدق
            self.anticipation.learn_gain(pending.lean_adv, dopamine)
        # والحزام يتعلّم من الحكم أيَّ شكوكه صدق: التصحيح يقول «كان هنا خطأ»، والمدح «لم يكن».
        # ويتعلّم ولو كانت الاستراتيجية مفروضة: هو لم يختر شيئاً، بل تنبّأ — والحكمُ يصدّق تنبّؤه أو يكذّبه.
        self.cingulate.learn(pending.conflict_signals, reward)
        # نواة المتكأ: خطأ التنبّؤ — مفاجأة الحكم بالنسبة لما توقّعه ناقدُها في هذا الحال (وسمُ اللوزة
        # والتعارض والفعل). والناقد يتعلّم بعدها ما نال، فلا يُفاجأ بمثله مرّةً أخرى بالقدر نفسه.
        accumbens_context = self.nucleus_accumbens.context(
            pending.predicted_valence, pending.conflict_level, pending.forced, pending.strategy
        )
        rpe = self.nucleus_accumbens.rpe(reward, self.nucleus_accumbens.predict(accumbens_context))
        self.nucleus_accumbens.learn(accumbens_context, reward)
        # والمتنبّئ بنوع ردّك يتعلّم الحكمَ الصريح كما يتعلّم الضمنيّ (المرحلة ٥) — مرّةً لكل جواب
        if not pending.observed:
            told = self._learn_from_reply(
                pending, "مدح" if reward > 0 else "تصحيح", "حكمك الصريح", explicit_rpe=rpe
            )
            learned.append(told.ar())
        # المدارية الجبهية: حدِّث تاريخ هذا الأسلوب
        if not pending.forced:
            self.orbitofrontal.update(pending.strategy, reward, pending.intent)
        # ومفاجأتُه بالحكم: الأكبرُ من إشارتين. دوبامين العقد القاعدية **يصمت** حين فرض القانونُ الاستراتيجية
        # (وهو أغلب الأسئلة)، فكان يُصحَّح جوابٌ محسومٌ بعد ١٥ مدحاً فلا يُفاجَأ بشيء: قِيس دوبامين ٠٫٠٠
        # ومفاجأة ٠٫٠٠ (وقد كان `rpe` نواة المتكأ يُحسَب ثم يُرمى). فتُعطي النواةُ ما عجزت عنه العقد.
        surprise = dopamine if abs(dopamine) >= abs(rpe) else rpe
        feelings = self.emotion.judged(
            Judged(reward=reward, strategy=pending.strategy, dopamine=surprise)
        )
        # وما أصعده الحكمُ يُلحَق بذكرى الجواب المحكوم عليه إن كان أشدّ (2026-10-18): التصحيحُ يشحن ذكرى حُفظت هادئة
        verdict_impact = self.emotion.impact
        self.hippocampus.feel(pending.tick, verdict_impact.feeling, verdict_impact.intensity, verdict_impact.valence)
        # حكمُ أبيه سببُ مزاجه المسجَّل: رضاً أو تصحيحاً، فيقوله بصدق إن سُئل
        self.insula.mood.observe(_wall_ms(), feelings)
        self.insula.mood.verdict(_wall_ms(), reward)
        # وفي جهازه العصبي: المفاجأةُ نفسُها دفقةُ دوبامين أو هبوطُه، والتصحيحُ كربٌ صغيرٌ في جسده، والحكمُ منبّهٌ تتعلّمه
        # لوزتُه — ثم ما شعر به من الحكم يدفع جسدَه حتى يكلّمه أبوه بعدها
        verdict_at = _wall_ms()
        self.nervous.on_verdict(verdict_at, reward, surprise)
        self._embodied(verdict_at, feelings)
        if abs(rpe) > 0.5:
            learned.append(
                f"نواة المتكأ: مفاجأة {'إيجابية' if rpe > 0 else 'سلبية'} ({rpe:.2f})"
            )
        self._verdicts.append(reward)
        if len(self._verdicts) > 400:
            self._verdicts = self._verdicts[-400:]

        if pending.forced:
            learned.append(
                f"«{_strategy_ar(pending.strategy)}» فرضها القانون فرضاً، فلا تُحاسَب عليها"
            )
        elif reward > 0:
            learned.append(f"عزّز «{_strategy_ar(pending.strategy)}» في مثل هذا الموضع")
        else:
            learned.append(f"أضعف «{_strategy_ar(pending.strategy)}» في مثل هذا الموضع")

        # ومدحُ جوابٍ يُثبّت الطلبَ الذي فهمه من جملتك — إن كان هو الطلبَ الذي أُجيب به فعلاً (لا تحيةً غلبت عليه).
        # ولا يُتعلَّم من التصحيح هنا: التصحيحُ في الأغلب عن المضمون لا عن فهم الطلب (`core/request_net.py`).
        understood = pending.request_decision
        if reward > 0 and understood is not None and understood.request == pending.request:
            self.syntax.learn_request(understood, understood.request, lex_rate=PRAISE_RATE)
        # ويقينُه في الحقيقة التي جزم بها: التصحيحُ يعلّمه التواضعَ فيها، والمدحُ يعيده إلى ما تقوله الشروط لا فوقه
        if pending.certainty is not None:
            if reward > 0:
                self.certainty.praised(pending.certainty)
            else:
                self.certainty.corrected(pending.certainty)
        # وأيُّ صيغةٍ قالها: المدحُ يرفعها والتصحيحُ يخفضها قليلاً (`core/phrasing.py` — التصحيحُ عن المضمون في الأغلب)
        if pending.phrase_choice is not None:
            self.broca.phrasing.learn(
                pending.phrase_choice, PHRASE_PRAISE_REWARD if reward > 0 else PHRASE_CORRECT_REWARD
            )

        # وحكمُك على جوابٍ بُني على ما قرأه يُحسَب على المصدر الذي قرأه منه — قبل أن يُهدَم:
        # المدحُ تصديقٌ له، والتصحيحُ خطأٌ مؤكَّدٌ عليه (`core/credibility.py`)
        where = self._judge_source(pending, praised=reward > 0)
        if where:
            learned.append(
                f"حسب {'صواباً' if reward > 0 else 'خطأً'} على «{where}» الذي قرأ منه"
            )

        # الحقيقة التي جزم بها تُهدَم بكلمة «خطأ» وحدها، ولا تنتظر أن يكتب الأب
        # الصواب. ولا يُمحى المحمول من مرة: تُخفَض ثقته، فإن أصرّ الأب سقط.
        if feedback.verdict == "correct":
            asserted = pending.subject or pending.topic
            if asserted and pending.asserted_object:
                # ويُهدَم في الخزانة التي أُخرج منها الجواب، لا في الافتراضية
                self.parietal.contradict(asserted, pending.asserted_object, pending.relation)
                doubted = True
                learned.append(
                    f"هدم ثقته في «{asserted} ← {pending.asserted_object}»"
                    f" ({pending.relation or 'جنس'})"
                )

        correction_relation: RelationKind | None = None
        # وتصحيحُ ما رآه بعينه شأنُ الصدغية السفلية وحدها (فوق): كان يمرّ هنا أيضاً فيُحفَظ «هذه ← كره» جنساً
        about_sight = pending.saw_features is not None and pending.named_from_sight is not None
        if (
            feedback.verdict == "correct"
            and feedback.correction
            and feedback.correction.strip()
            and not about_sight
        ):
            correction = feedback.correction.strip()

            # نمط الخطأ: ما قاله خطأً وما كان صحيحاً — يتعلّمه المخيخ لئلا يعيده.
            #
            # **وللصياغة وحدها**: من جزم بحقيقةٍ (`asserted_object`) فتصحيحُه تصحيحُ مضمونٍ شأنُه
            # الجُداري فوق (`contradict` ثم `learn_fact`). وكان يمرّ أيضاً على المخيخ فيبني منه قاعدةَ
            # استبدالٍ عامّة: صُحِّح «الفيل صغير» بـ«الفيل كبير» مرّتين فصار كلُّ «صغير» في كلامه «كبير» —
            # وقِيس أن «الفأر صغير» (وهي حقيقةٌ يحفظها) خرجت «الفأر كبير». قاعدةُ صياغةٍ تكذب على الذاكرة.
            if pending.asserted_object is None:
                self.cerebellum.learn_from_correction(pending.replied, correction)

            # وتصحيحك درس كامل لا كلمة «خطأ»: يُقرأ ويُفهم ويُحفظ كما لو علّمته ابتداءً
            c_percept = self.lexicon.perceive(correction, True)
            c_reflex = self.brainstem.reflex_intent(c_percept)
            c_gate = self.thalamus.gate(c_percept, self.hypothalamus.state, self._compute)
            c_understanding = self.temporal.understand(
                c_percept, c_gate.bag, c_reflex, self._compute
            )
            c_bound = self.parietal.bind(c_percept, "TEACH_FACT")
            # `pending.subject` فارغٌ دائماً بعد سؤال — bind يرفض الأسئلة — فبلا
            # topic لا يُحفظ تصحيحٌ بكلمة واحدة على إجابة سؤال أبداً
            subject = c_bound.subject or pending.subject or pending.topic
            obj = c_bound.object or (c_percept.tokens[0] if len(c_percept.tokens) == 1 else None)

            # ————— وما لا خزانةَ له لا يُحفَظ في خزانةٍ مجاورة —————
            #
            # سُئل «وين الكنكارو؟» فأقرّ بجهله، فصُحِّح «الكنكارو بأستراليا». ولا
            # خزانةَ أمكنةٍ عنده. فحفظُه صفةً يجعل «كيف الكنكارو؟ ← بأستراليا»،
            # وهو جوابٌ خطأ عن سؤالٍ آخر — وذاك عين العطب الذي فكّه جدول الملكية.
            homeless_store = (
                pending.request in ASKS_KNOWLEDGE
                and self.syntax.store_for(pending.request) is None
            )
            if homeless_store:
                homeless = True
                learned.append(
                    f"ما عندي مكانٌ أحفظ فيه جواب «{pending.request}» بعد — سمعتُه ولم أحفظه"
                )
            elif subject and obj:
                # ————— التصحيح يدخل خزانة السؤال لا خزانةَ الافتراض —————
                #
                # قِيس فوقع: سُئل «وين الكنكارو؟» فأقرّ بجهله — وهو الصواب —
                # فصُحِّح «الكنكارو بأستراليا». فدخل التصحيح خزانةَ **الجنس** لأنها
                # الافتراضي، فنازعت «أستراليا» «حيوان» فسقط الاثنان.
                #
                # وهذا لسؤالٍ **سأله الأب** وحده. أمّا ردُّه على درسٍ («القطة صغيرة» ← «واضح» ← «لا، القطة كبيرة»)
                # فخزانتُه المعلَّقة `store_for("تعليم")` = الجنس دائماً أيّاً كانت خزانةُ الدرس، فكانت «كبيرة» تكتب
                # فوق «حيوان» جنساً وتبقى «صغيرة» صفة. فيُؤخذ نوعُ علاقة التصحيح من نحوه هو.
                #
                # والأوثقُ من نحو التصحيح **خزانةُ الدرس المصحَّح نفسُه**: «البندورة حيوان» حُفظت جنساً، فـ«لا، البندورة
                # خضار» تصحيحُ جنسٍ — ونحوُها وحده كان يقرؤها جنساً ثم يُنزلها `refine_relation` صفةً (للبندورة جنسٌ و«خضار»
                # ليست جنساً يعرفه)، فبقيت «البندورة حيوان» بعد التصحيح (قِيس 2026-10-08: أربعةُ اختباراتٍ سقطت بهذا).
                # فإن وُجدت الخزانةُ التي فيها محمولُ الدرس لموضوعه نفسِه فهي المقصودة، وإلا فنحوُ التصحيح.
                if pending.request in ASKS_KNOWLEDGE and pending.relation is not None:
                    where = pending.relation
                elif (lesson_where := self._lesson_relation(pending, subject)) is not None:
                    where = lesson_where
                else:
                    own = self.syntax.parse(c_percept).relation
                    where = self.parietal.refine_relation(subject, obj, own or "جنس")
                # التصحيح يدخل جهاز المنازعة نفسه لا ممرّاً حوله: القديم يُكذَّب
                # صراحةً في خزانته المستهدفة قبل أن يدخل الجديد المنازعة، فيربحها
                # لا يتعادل معها.
                old = self.parietal.lookup(subject, where)
                if old and old.object != obj:
                    self.parietal.contradict(subject, old.object, where)
                self.parietal.learn_fact(subject, obj, self._ticks, "أبوه", where)
                correction_relation = where
                # وتصحيحُه هو الآخر قد يكون خطأً منه: يُراجَع على الموسوعة كدرسٍ جديد
                if where == "جنس":
                    self._lesson = (self.parietal.key_of(subject), self.parietal.key_of(obj))
                a = self.lexicon.id_of(subject)
                b = self.lexicon.id_of(obj)
                if a >= 0 and b >= 0:
                    self.lexicon.embedding.associate(a, b, 0.05)
                learned.append(f"تعلّم من تصحيحك: {subject} ← {obj} ({where})")
                # ويُعاد كما قاله أبوه بلفظه («آه، الشمس نجم») — لا بمفتاحه المطبَّع
                restated = (
                    self._said_in(correction, subject) or self.lexicon.as_said(self.parietal.key_of(subject)) or subject,
                    self._said_in(correction, obj) or obj,
                )

            # ٤. الذكرى الصحيحة تُخزَّن بمكافأة موجبة كي يُعاد عليها في النوم — **بمفتاحَي** ما حُفظ كذكرى الدرس في
            # `hear` (`learned_pair`): `latest_lessons` يقارن موضوعَ الذكرى بموضوع الذكرى، وكان هذا يُخزَّن بلفظه
            # («الخبنتر») وذاك بمفتاحه («خبنتر») فلا يلتقيان، فيُثبّت النومُ تصحيحاً عاد عنه الأبُ بدرسٍ أحدث.
            self.hippocampus.store(
                said=correction,
                tokens=c_percept.tokens,
                meaning=[float(x) for x in c_understanding.meaning],
                intent="TEACH_FACT",
                subject=self.parietal.key_of(subject) if subject else subject,
                object=self.parietal.key_of(obj) if obj else obj,
                relation=correction_relation,
                replied=None,
                reward=0.5,
                tick=self._ticks,
                feeling=verdict_impact.feeling,
                intensity=verdict_impact.intensity,
                valence=verdict_impact.valence,
            )
            # ودرسٌ ما حُفظ منه شيء ليس درساً («لا، بأستراليا» ولا خزانةَ أمكنة): كان يُعدّ فيرتفع «تعلّم اليوم»
            if correction_relation is not None:
                self._lessons += 1
                self._lessons_since_sleep += 1

        if feedback.verdict == "praise":
            # المدح على جواب من ذاكرة صريحة يقوّي الحقيقة نفسها لا الاستراتيجية وحدها
            asserted = pending.subject or pending.topic
            if asserted and pending.asserted_object:
                # في خزانة السؤال نفسها لا في الجنس افتراضاً
                self.parietal.learn_fact(
                    asserted,
                    pending.asserted_object,
                    self._ticks,
                    "أبوه",
                    pending.relation or "جنس",
                )

        # ورقيبُه: حكمُ أبيه عودةٌ من الخارج إلى ذكرى الجواب — مرّةً للحدث، بمفتاح ما صُحِّح إن صُحِّح وإلا بمفتاح الجواب
        returned = (
            memory_key(self.parietal.key_of(restated[0]), correction_relation)
            if feedback.verdict == "correct" and restated and correction_relation
            else (self._memory_key(judged_episode) if judged_episode is not None else None)
        )
        if returned:
            self.monitor.observe(
                returned,
                verdict_at,
                outer=True,
                intensity=verdict_impact.intensity,
                valence=verdict_impact.valence,
            )

        # الحكم يُستهلك مرّة: بلا هذا يُعيد حكمٌ ثانٍ على نفس الجواب نفس الهدم
        self._pending = None
        await self.save()
        return JudgeResult(dopamine, learned, restated, doubted, homeless, seen_as)

    def _said_in(self, text: str, word: str) -> str | None:
        """الكلمةُ كما كتبها أبوه في جملته — التي مفتاحُها مفتاحُ `word` — أو `None`."""
        key = self.parietal.key_of(word)
        if not key:
            return None
        for token in text.split():
            bare = token.strip("،,.!؛:«»\"'()")
            if bare and self.parietal.key_of(bare) == key:
                return bare
        return None

    # ————— القراءة: مصدرٌ ثالث لا مصدرٌ مساوٍ —————
    #
    # ثلاث خطواتٍ منفصلة بقصد: يقرأ، فيعرض، فيحفظ ما أُذن فيه. وبين الثانية
    # والثالثة يقف الأب — ولولاه لكان الكتاب معلّماً ثانياً لا يُراجَع.

    async def read_file(self, data: bytes) -> PdfText:
        """يقرأ ملفَّ PDF ويُخرج نصّه، ويقول بالعربية ما عجز عنه ولماذا."""
        return read_pdf(data)

    # ————— عينُه على الورق —————
    #
    # الملفُّ الممسوح لا نصَّ فيه، فلا يُقرأ بـ`read_file`. بل تُستخرَج صورُ صفحاته
    # (`page_images`) ويفكّها المتصفّح، فيمرّ رماديُّها على `read_scan` — قارئُ
    # الحروف (`letters.py`) بأوزانه الموروثة. وبلا أوزان لا عينَ تقرأ: تُقال
    # الحال ولا يُدَّعى شيء.

    @property
    def can_read_print(self) -> bool:
        """أعنده عينٌ تقرأ الحروف؟ — أي أوزانُها مشحونةٌ مع التطبيق."""
        return default_net() is not None

    def scan_pages(self, data: bytes) -> PageImages:
        """صورُ صفحات الملف التي يفكّها المتصفّح، وما لا يُفكّ منها مُعدَّداً."""
        return page_images(data)

    def read_scan(self, gray: np.ndarray) -> PageReading:
        """يقرأ صفحةً واحدة (رماديٌّ uint8، ٢٥٥=ورق) بعينه — ثقيلةٌ فتُنادى من خيطٍ لا من الحلقة."""
        net = default_net()
        if net is None:
            return PageReading(warning_ar="ما عندي أوزانُ عينٍ تقرأ الحروف في هذا التطبيق.")
        return read_page(net, gray)

    def study(self, text: str) -> ReadingReport:
        """يقرأ نصّاً ويُخرج ما فهمه منه — **ولا يحفظ حرفاً**.

        والرقم الذي يخرج منها أصدقُ ما في هذه الميزة كلِّها: «قرأتُ ٤٠٠ جملة،
        فهمتُ منها ٣١». وسيبدو قليلاً، وهو الحقيقة: نحوُه يفكّ الجملة التعريفية
        («النمر حيوان مفترس») ولا يفكّ السرد.
        """
        return read_text(
            text, ReadDeps(lexicon=self.lexicon, syntax=self.syntax, parietal=self.parietal)
        )

    async def web_search(self, topic: str, *, loose: bool = True) -> WebReport:
        """يبحث عن موضوع في ويكيبيديا العربية ويُخرج ما فهمه — **ولا يحفظ حرفاً**.

        وإن خاب الجلب سُئلت مكتبتُه: ما جُلب مرّةً لا يُجلَب ثانيةً، فيقرأ في
        المصعد وفي السيارة. انظر `core/library.py`.

        و`loose=False` لما يبحث عنه **وحده** (`look_up`، `verify_lesson`): المكتبةُ تُسأل عن العنوان بعينه لا عمّا
        يحويه (`Library.recall`) — كانت «قطار» بلا شبكة تجد مقالة «قط» فيقول «دوّرت على القطار ولقيت: قط حيوان»،
        وتُنذر المراجعةُ الأبَ «ما لقيت «مركبة» بتعريف القطار» مستشهدةً بالقطّ باسم ويكيبيديا (قِيس 2026-09-23).
        """
        topic = topic.strip()
        result: WebResult = await fetch_topic(topic)
        # حضورُ المصدر الذي أجاب (أو سقط): «لم أجد» جوابٌ، والانقطاعُ سقوط
        self.credibility.requested(origin_of(result.source), not result.offline)

        if not result.text:
            # خابَ الجلب؟ تُسأل مكتبتُه قبل أن يُقال للأب «تعذّر». وسواءٌ سقطت
            # الشبكة أو لم تجد الموسوعةُ العنوان: ما عنده خيرٌ من لا شيء،
            # ويُقال من أين جاء فلا يُظنّ جديداً.
            stored = self.library.recall(topic, loose=loose)
            if stored is not None:
                return self.reread(stored, note="بلا شبكة" if result.offline else "")
            return WebReport(
                ReadingReport(sentences=0, understood=[], skipped=0, characters=0),
                result.source,
                result.warning,
                topic=topic,
                offline=result.offline,
            )

        definition = self._defined(result.title or topic, result.text)
        report = self._studied(
            result.text,
            topic=topic,
            title=result.title or topic,
            source=result.source,
            definition=definition,
            warning=result.warning,
            image=result.image,
        )
        report.kind = result.kind
        await self._witness(report, topic, definition)
        return report

    def relate_genera(self, a: str, b: str) -> GenusRelation:
        """أيتنافى جنسان فيما يعرف؟ — نفسُه، أو أعلى/أدنى في سلسلة «جنس» عنده، أو متنافيان، أو لا يُدرى (`sources.relate_genera`)."""
        return relate_genera(a, b, self._genus_ancestors, self._knows_genus)

    def _genus_ancestors(self, word: str) -> frozenset[str]:
        """صورُ ما فوق اللفظ في سلسلة «جنس» عنده — من اللفظ نفسه أو من مفرده («الثدييات» ← «ثديي»)."""
        seen: set[str] = set()
        frontier = [word, *genus_forms(word)]
        for _ in range(GENUS_CHAIN_DEPTH):
            fact = next((f for f in (self.parietal.lookup(w, "جنس") for w in frontier) if f is not None), None)
            if fact is None:
                break
            forms = genus_forms(fact.object)
            if not forms or forms <= seen:
                break
            seen |= forms
            frontier = [fact.object]
        return frozenset(seen)

    def genus_domain(self, genus: str) -> str:
        """مجالُ ما قيل عن جنسٍ — جذرُ سلسلة «جنس» فوقه، أو هو نفسُه إن لم يكن فوقه شيء (`Credibility`: ثقةٌ لمصدرٍ في مجال).

        قِيس على دماغ الأب (2026-10-16): ٧٧٣٨ من ٩٢٧٠ جنساً لا جنسَ فوقها، والجذورُ ١١٥ — أكثرُها «مدينة» (٥٠٨٩).
        فالمجالُ دقيقٌ (الجغرافيا مدينةٌ وبلدةٌ وجزيرة) لا عامٌّ، وما لا يُعرَف جنسُه «عامّ»."""
        forms = genus_forms(genus)
        if not forms:
            return GENERAL_DOMAIN
        root = min(forms, key=len)
        frontier = [genus, *forms]
        seen = set(forms)
        for _ in range(GENUS_CHAIN_DEPTH):
            fact = next((f for f in (self.parietal.lookup(w, "جنس") for w in frontier) if f is not None), None)
            if fact is None:
                break
            above = genus_forms(fact.object)
            if not above or above <= seen:
                break
            seen |= above
            root = min(above, key=len)
            frontier = [fact.object]
        return root

    def fact_domain(self, subject: str, obj: str, relation: str) -> str:
        """مجالُ حقيقة: لجنسٍ مجالُ جنسه، ولصفةٍ أو فعلٍ مجالُ جنس موضوعها إن عُرف."""
        if relation == "جنس":
            return self.genus_domain(obj)
        genus = self.parietal.lookup(subject, "جنس")
        return self.genus_domain(genus.object) if genus is not None else GENERAL_DOMAIN

    def _knows_genus(self, word: str) -> bool:
        """أيعرف هذا اللفظ جنساً: موضوعاً له جنس، أو جنساً لشيءٍ عنده (بصورته أو بمفرده)."""
        forms = [word, *genus_forms(word)]
        return any(self.parietal.lookup(w, "جنس") is not None or self.parietal.is_category(w) for w in forms)

    async def _witness(self, report: WebReport, topic: str, definition: Definition | None) -> None:
        """يطلب شاهداً على جنس التعريف من مصدرٍ من غير نوعه — حين يلزم وحده.

        جنسٌ يعرفه أو في القائمة المغلقة يُحفَظ بلا شاهد كما كان؛ وما عداه لا يُحفَظ بلا أن يراه
        أحد إلا إن قاله مصدرٌ من نوعٍ آخر (موسوعةٌ ونموذج). والشاهدُ طلبٌ على الشبكة — قد يكون
        نموذجاً يأخذ عشر ثوانٍ — فلا يُطلَب لما لا يحتاجه. انظر `core/sources.corroborate`.
        """
        if definition is None:
            return
        origin = origin_of(report.source)
        domain = self.genus_domain(definition.object)
        now = _wall_ms()
        # ومصدرٌ كثُرت أخطاؤه (في مجال ما قاله) يُطلَب له شاهدٌ ولو قال جنساً معروفاً: لا يُحفَظ منه شيءٌ بلا شاهد
        trusted = self.credibility.trusted(origin, domain, now)
        if report.kind != MODEL and trusted and self._known_genus(definition.subject, definition.object):
            return
        testimonies: list[Testimony] = []
        report.agreed_by = await corroborate(
            topic, definition.object, report.kind, testimonies=testimonies, relate=self.relate_genera
        )
        report.witnessed = definition.object if report.agreed_by else ""
        # وكلُّ شاهدٍ سُئل يُحسَب: حضورُه، ثم صدقُه وصدقُ من شهد له — وافقه أو خالفه
        for said in testimonies:
            self.credibility.requested(said.witness, said.answered)
            if said.agreed is not None:
                self.credibility.witnessed(origin, said.witness, said.agreed, domain=domain, now=now)

    def reread(self, article: Article, *, note: str = "") -> WebReport:
        """يقرأ مقالةً من مكتبته — بلا شبكة، وبتعريف صدرها كما جُلبت أوّل مرّة.

        والتعريفُ يُستخرَج ثانيةً من النصّ المحفوظ لا يُخزَّن معه: استخراجُه
        دالّةٌ محضةٌ على النصّ، وتخزينُ ناتجٍ يُحسَب في مِللي ثانية يُجمّده على
        قواعد يومِ حُفظ.
        """
        tail = f" — من مكتبته، {note}" if note else " — من مكتبته"
        return self._studied(
            article.text,
            topic=article.topic,
            title=article.title,
            source=f"{article.source}{tail}",
            definition=self._defined(article.title, article.text),
            from_library=True,
        )

    def _defined(self, title: str, text: str) -> Definition | None:
        """تعريفُ صدر المقالة مستخرَجاً **بنحوه** لا بحروفه وحدها.

        وقد استُخرج مرّةً في `web.py` بلا نحو، ويُعاد هنا بنحوه: تلك نسخةُ من
        نادى الدالّة وحدها، وهذه نسخةُ الدماغ. والاستخراجُ دالّةٌ محضةٌ تُحسَب
        في مِللي ثانية، فإعادتُها أرخص من تمرير فصٍّ كامل عبر الشبكة.

        وما يزيده النحو شيءٌ واحد يعرفه وحده: أنّ هذه الكلمة **فعل**. وبلا هذا
        خرج من مقالة «طائر» تعريفٌ محمولُه «وتُجمع».
        """
        return lead_definition(title, text, is_verb=self._is_verb)

    def _is_verb(self, word: str) -> bool:
        return self.syntax.classify(word).pos == "فعل"

    def _studied(
        self,
        text: str,
        *,
        topic: str,
        title: str,
        source: str,
        definition: Definition | None,
        warning: str | None = None,
        from_library: bool = False,
        image: str | None = None,
    ) -> WebReport:
        """يقرأ نصّ المقالة، ويُقدّم تعريفَ صدرها على ما استُخرج من متنها.

        وتقديمُه مقصود: هو أنفعُ ما فيها وأصدقُه — موضوعُه عنوانُ المقالة نفسه،
        وهو الذي يُسأل عنه بعدُ فيجيب. وما دونه من المتن سردٌ يُستخرَج منه ما
        يُستخرَج. ولا يتكرّر الموضوعُ والعلاقةُ مرّتين: إن جاء المتنُ بمثله
        سقط الثاني كما يسقط المكرّر في `read()`.
        """
        report = self.study(text)
        lead = self._lead_fact(topic, definition)
        if lead is not None:
            # وإن جاء المتنُ بمثله **سقط المتن** لا الصدر. وكان العكس، وقِيس على
            # مقالة «زرافة»: صدرُها يُخرج «زرافة ← الثدييات»، ومتنُها يُخرج
            # «زرافة ← جنس» — وهو جنسُ التصنيف لا جنسُ الشيء، لا يعني للأب
            # شيئاً. فكان الأنفعُ يسقط لأن الأضعف سبقه في القائمة.
            report.understood = [
                fact
                for fact in report.understood
                if (fact.subject, fact.relation) != (lead.subject, lead.relation)
            ]
            report.understood.insert(0, lead)
        return WebReport(
            report,
            source,
            warning,
            topic=topic,
            title=title,
            text=text,
            from_library=from_library,
            image=image,
        )

    def _lead_fact(self, topic: str, definition: Definition | None) -> ReadFact | None:
        """حقيقةُ التعريف، وموضوعُها لفظُ الأب إن كان عنوانُ المقالة يحويه.

        فالأبُ كتب «الخوارزمي» وسمّته الموسوعة «محمد بن موسى الخوارزمي» — ولفظُه
        هو الذي سيسأل به: «شو الخوارزمي؟». وإن لم يكن لفظُه في العنوان فالعنوانُ
        أولى: كتب «القطة» وعنوانُها «قط»، والجملةُ تقول «القِطّ حيوان» لا غير.
        """
        if definition is None:
            return None
        deps = ReadDeps(lexicon=self.lexicon, syntax=self.syntax, parietal=self.parietal)
        titled = self.lexicon.perceive(definition.subject, False).tokens
        asked = self.lexicon.perceive(topic, False).tokens
        # ولفظُه يُقبَل أصلاً لا مطابقاً وحده: سأل عن «الأخطبوط» فسمّت الموسوعة
        # مقالتها «أخطبوطيات الشكل». وجوابٌ موضوعُه اسمُ تصنيفٍ لن يسأل به أبداً
        # يضيع، ولفظُه هو الذي سيعود به: «شو الأخطبوط؟».
        bare = key_of(asked[0]) if len(asked) == 1 else ""
        fits = len(asked) == 1 and (
            asked[0] in titled
            or (len(bare) >= 4 and any(key_of(word).startswith(bare) for word in titled))
        )
        subject = topic if fits else definition.subject
        return definition_fact(subject, definition.object, definition.sentence, deps)

    async def shelve(self, article: Article) -> None:
        """يحفظ المقالة في مكتبته — بإذن الأب لا قبله، كسائر ما يُحفَظ."""
        self.library.remember(article)
        await self.save()

    async def absorb(
        self,
        facts: Sequence[ReadFact],
        *,
        encountered: bool = False,
        source: str = "",
        witnesses: Sequence[str] = (),
    ) -> tuple[int, int]:
        """يحفظ ما أذِن به الأب من قراءته.

        ويُحفَظ بوسم `المقروء` لا بوسم أبيه: يُفصَل في الأرقام، ولا يبلغ اليقين في
        الرتبة، ويُقال «بظنّي». فإن أكّده أبوه بلسانه صار كلامَ أبيه وبلغه.

        و**`encountered`** (المرحلة ٤): ما رآه الأبُ فأجازه أو صادفه في الحوار يدخل الجُداري؛ وما قرأه وحده **ينتظر في
        مكتبته** (`Library.stage`) حتى يذكر أبوه موضوعَه (`_promote_staged`) — ولا تنمو بها كلماتُه قبل ذلك.

        يعيد (كم حقيقة حُفظت أو وُضعت على رفّ الانتظار، كم كلمة نمت).

        و«صادفه» يحكم به الدماغُ أيضاً لكلّ حقيقة (`encountered`): موضوعٌ ذكره أبوه في الحوار يدخل ولو لم يقل المنادي.
        """
        if not encountered:
            met = self._met_in_conversation()
            waiting = [f for f in facts if self.parietal.key_of(f.subject) not in met]
            if len(waiting) < len(facts):
                # ما صادفه منها يدخل، وما لم يصادفه ينتظر — في نداءين لا في واحد
                seen = [f for f in facts if self.parietal.key_of(f.subject) in met]
                stored, grown = await self.absorb(seen, encountered=True)
                # ونسبتُه إلى مصدره وشهوده كما يُنسَب ما يُوحَّد من الرفّ (`_promote_staged`)
                for fact in seen:
                    key = self.parietal.key_of(fact.subject)
                    if not self.parietal.holds(fact.subject, fact.object, fact.relation, READ_SOURCE):
                        continue
                    if source:
                        self.credibility.claimed(origin_of(source), key)
                    if witnesses:
                        self.credibility.corroborated(key, tuple(witnesses))
                shelved, _ = await self.absorb(waiting, source=source, witnesses=witnesses) if waiting else (0, 0)
                return stored + shelved, grown
            staged = 0
            for fact in facts:
                key = self.parietal.key_of(fact.subject)
                if not fact.accepted or not key or not self.parietal.key_of(fact.object):
                    continue
                self.library.stage(
                    StagedFact(key, fact.object, fact.relation, source, tuple(witnesses), _wall_ms())
                )
                staged += 1
            if staged:
                await self.save()
            return staged, 0
        before = self.lexicon.size
        learned = 0
        for fact in facts:
            if not fact.accepted:
                continue
            # الآن تُضاف كلماته إلى معجمه — بما فُهم لا بما مرّ عليه البصر
            self.lexicon.perceive(f"{fact.subject} {fact.object}", True)
            self.parietal.learn_fact(
                fact.subject, fact.object, self._ticks, READ_SOURCE, fact.relation
            )
            a = self.lexicon.id_of(fact.subject)
            b = self.lexicon.id_of(fact.object)
            if a >= 0 and b >= 0:
                self.lexicon.embedding.associate(a, b, 0.03)
            # ويُعدّ ما حُفظ فعلاً لا ما طُلب حفظُه: بديلٌ قائمٌ من أبيه يمنع المقروءَ أن يُزاحمه، وحقيقةٌ يعرفها من أبيه
            # لا يأخذها كتابٌ منه — وكان يُعدّ فيقول «حفظتها» ولم يتغيّر شيء (قِيس 2026-09-23)
            if self.parietal.holds(fact.subject, fact.object, fact.relation, READ_SOURCE):
                learned += 1
        if learned > 0:
            await self.save()
        return learned, self.lexicon.size - before

    # ————— يبحث وحده عمّا جهل —————
    #
    # وهذا أوّلُ بابٍ يدخل منه إلى معرفته شيءٌ لم يبدأه أبوه. فمن قال «ما بعرف
    # شو الزقفوط» صار له أن يذهب فيسأل الموسوعة بنفسه.
    #
    # والذي **لم** يتغيّر هو الأهم: الأبُ ما زال واقفاً بين ما وجد وبين معرفته.
    # يعرض عليه حقيقةً واحدة بمصدرها وجملتِها، ويقول «بظنّي»، فإن ضغط الأب حُفظت
    # بوسم `المقروء` — لا بوسمه هو، فلا تبلغ اليقين. وإن لم يضغط ذهبت مع الجلسة.
    #
    # وثلاث خطوات كخطوات القراءة سواء: يقف، فيبحث، فيُجيز الأب.

    @property
    def curious(self) -> bool:
        """أيبحث وحده حين يجهل؟ مفتاحٌ بيد الأب، والأصل أن يبحث."""
        return self._curious

    async def be_curious(self, on: bool) -> None:
        """يفتح البابَ على الشبكة أو يغلقه — ويبقى على ما اختير بعد الإغلاق.

        وإغلاقُه لا يُنقص شيئاً ممّا يعرف: يعود كما كان قبل هذه الميزة — يقف
        عند ما يجهل ويقول «ما بعرف»، وأبوه يعلّمه. وبابُ «يقرأ» يبقى مفتوحاً
        على كل حال: ذاك بحثٌ يبدؤه الأب بيده.
        """
        if self._curious == on:
            return
        self._curious = on
        if not on:
            self._wonder = None
        await self.save()

    def wonders_about(self) -> str | None:
        """الكلمةُ التي وقف عندها في آخر نبضة وتصلح أن يبحث عنها، أو None.

        والصمتُ هو الأصل: أكثرُ النبضات تُخرج None، فلا تُلمَس شبكةٌ إلا حين
        يقف فعلاً عند كلمةٍ لا يعرف عنها شيئاً — وإلا أن يكون الأب أغلق البابَ.
        """
        return self._wonder if self._curious else None

    def _wonder_word(
        self,
        topic: str | None,
        unknown: Sequence[str],
        content: Sequence[str],
        kind: OutputKind,
        asked: bool,
    ) -> str | None:
        """أيُّ كلمةٍ من هذه النبضة تستحقّ بحثاً، إن استحقّت.

        وأربعةُ شروطٍ تضيّقها، وكلُّها تمنع طلباً على الشبكة لا معنى له:

         ١) **أن يكون وقف**: أقرّ بجهله، أو ردّ سؤال أبيه بسؤال. أمّا إن أجاب أو
            تلقّى درساً فلا حاجة به إلى موسوعة — أبوه يعلّمه وهو أولى. ولذلك
            قُيّد السؤال بأن يكون أبوه سائلاً: من عُلِّم «القطة حيوان» فسأل
            «والكلب كمان حيوان؟» يمتحن قاعدةً عند أبيه، ولا يسأل الشبكة.
         ٢) **وأن تكون الكلمة مجهولةً عنده أصلاً**: لا حقيقةَ واحدة في أيّ خزانة.
            فمن سُئل «وين القطة؟» وهو يعرف أنها حيوان لا يجهل «القطة» بل يجهل
            مكانها — وويكيبيديا لا تعرف مكان قطّة أبيه.
         ٣) **ولا تكون من شأن البيت**: انظر `PRIVATE_WORDS`.
         ٤) **ولا يكون بحث عنها في هذه الجلسة**: طلبٌ واحدٌ لكل كلمة. وإلّا أعاد
            الأب سؤاله ثلاثاً فذهب إلى الشبكة ثلاثاً ليرجع بالجواب نفسه.

        ويسقط الفعلُ قبلها كلِّها: عناوينُ الموسوعة أسماءٌ لا أفعال. وقد قِيس:
        «شو بيعمل بابا؟» — «بابا» شأنُ بيتٍ فتسقط، فبقيت «بيعمل» فذهب يسأل
        الموسوعة عن فعلٍ مضارع.

        والترتيب معنيّ: موضوعُ الكلام أوّلاً، ثم ما جهله من كلماته، ثم سائرُ
        كلمات المعنى. والثالثةُ ليست زيادةً بلا داعٍ: «ماهو الوقت» يُخرج موضوعاً
        هو الضمير «هو» — والضميرُ يسقط هنا — ولا شيءَ في المجهول لأن «الوقت»
        كلمةٌ يعرفها لفظاً وإن كان لا يعرف عنها حقيقةً واحدة. فلولا الثالثة لبقي
        واقفاً عند سؤالٍ يعرف موضوعه.
        """
        if kind != "admission" and not (kind == "question" and asked):
            return None
        seen: set[str] = set()
        for word in (topic, *unknown, *content):
            if not word or len(word) < 2 or word in seen:
                continue
            seen.add(word)
            # والضميرُ وأداةُ الاستفهام واسمُ الإشارة ليست أشياءً يُسأل عنها.
            # ولا يُعتمَد على تصفيةٍ سابقة: موضوعُ الكلام يجيء من النحو أحياناً
            # فيكون ضميراً — «ما **هو** الوقت» — وقد وقع.
            if word in STOP_WORDS or word in QUESTION_WORDS or word in DEMONSTRATIVE_KEYS:
                continue
            if word in PRIVATE_WORDS or word in self._looked_up:
                continue
            if self.syntax.classify(word).pos in ("فعل", "حرف"):
                continue
            if self.parietal.lookup_all(word):
                continue
            return word
        return None

    async def look_up(self, word: str) -> SelfSearch:
        """يبحث بنفسه عن كلمةٍ جهلها: مكتبتُه أوّلاً ثم ويكيبيديا — **ولا يحفظ**.

        ومكتبتُه أوّلاً بالمطابقة وحدها لا بالاحتواء: هو الذي يسأل، ولا أحد يرى
        ما فُتح فيصحّحه. انظر `Library.recall`.
        """
        word = word.strip()
        shami = self.broca.speaks_shami
        if not word:
            return SelfSearch(word="", said="ما في كلمة أدوّر عليها." if shami else "لا كلمة أبحث عنها.")

        # ولا يُطلَب مرّتين: الطلبُ نفسه يُخرجها من الحسبان ولو خاب
        self._looked_up.append(word)
        del self._looked_up[:-32]
        if self._wonder == word:
            self._wonder = None

        stored = self.library.recall(word, loose=False)
        report = self.reread(stored) if stored is not None else await self.web_search(word, loose=False)
        fact = self._found_fact(word, report)

        # ويتكلّم بإملاء أبيه لا بمفاتيحه: «الزرافة» لا «الزرافه». وهذه هي
        # `as_said`/`pretty` نفسُها التي تتكلّم بها بروكا — الصورتان محفوظتان في
        # المعجم لهذا بعينه.
        asked = self.lexicon.as_said(word) or word
        if fact is None:
            # ثلاثةُ أحوالٍ لا حالان، ولكلٍّ ما يليق به من كلامه. وكان تحذيرُ
            # الطبقة يُلصَق بجملته كما هو، فيخرج: «ما قدرت أدوّر على «الوقت»:
            # لم أجد «الوقت» في ويكيبيديا. جرّب اسماً آخر» — لسانان في جملة،
            # والكلمةُ مرّتين، ونصفُها كلامُ آلة.
            if report.offline:
                said = (
                    f"ما قدرت أدوّر على «{asked}» — ما في إنترنت هلق."
                    if shami
                    else f"لم أستطع البحث عن «{asked}» — لا اتصال الآن."
                )
            elif report.warning:
                said = (
                    f"دوّرت على «{asked}» وما لقيت عنها مقالة."
                    if shami
                    else f"بحثتُ عن «{asked}» فلم أجد عنها مقالة."
                )
            else:
                said = (
                    f"دوّرت على «{asked}» وما فهمت من المقالة شي."
                    if shami
                    else f"بحثتُ عن «{asked}» فلم أفهم من المقالة شيئاً."
                )
            return SelfSearch(
                word=word,
                said=said,
                source=report.source,
                warning=report.warning,
                offline=report.offline,
            )

        subject = self.lexicon.as_said(fact.subject) or fact.subject
        obj = self.lexicon.pretty(fact.object) or fact.object
        # وما خالف ما علّمه أبوه يُقال في وجهه لا يُمرَّر صامتاً — كما في `read()`
        clash = ""
        if fact.state == "مخالف" and fact.known:
            known = self.lexicon.pretty(fact.known) or fact.known
            clash = (
                f" بس هاد بيخالف اللي علّمتني: «{subject} {known}»."
                if shami
                else f" لكنّ هذا يخالف ما علّمتني: «{subject} {known}»."
            )
        # ————— ولا يُقرّ بجهله مرّتين —————
        #
        # كان يقول: «ما بعرف شو هاد» ثم «ما كنت بعرف شو المجهر، فدوّرت…» — إقرارٌ
        # مكرّرٌ في نفَسين، وفوقه المصدرُ كاملاً وهو مكتوبٌ في البطاقة تحته. فبقي
        # من كلامه ما يزيد: **ماذا فعل وماذا وجد**، ومن أين بكلمةٍ واحدة.
        where = origin_of(report.source)
        origin = (
            "من مكتبتي"
            if report.from_library
            else "من ويكيبيديا"
            if not where or where.startswith("ويكيبيديا")
            else f"من {where}"
        )
        # والشاهدُ يُحسَب لجنس الحقيقة التي وُجدت بعينها، لا لأيّ جنسٍ قيل في المقالة
        agreed = report.agreed_by if report.witnessed and same_genus(fact.object, report.witnessed) else ()
        if agreed:
            origin += (" ووافقها " if shami else " ووافقه ") + "، ".join(agreed)
        said = (
            f"دوّرت على «{asked}» ولقيت: {subject} {obj}. أتوقّع ذلك، {origin}.{clash}"
            if shami
            else f"بحثتُ عن «{asked}» فوجدت: {subject} {obj}. أتوقّع ذلك، {origin}.{clash}"
        )
        # ونصُّ المقالة يُحمل معها لتدخل مكتبته بالإذن نفسه — إلّا أن تكون منها
        article = (
            None
            if report.from_library or not report.text
            else Article(
                topic=word,
                title=report.title or word,
                source=report.source,
                text=report.text,
                facts=0,
                at=_wall_ms(),
            )
        )
        return SelfSearch(
            word=word,
            said=said,
            fact=fact,
            article=article,
            source=report.source,
            kind=report.kind,
            agreed_by=agreed,
        )

    def take_lesson(self) -> tuple[str, str] | None:
        """ما علّمه أبوه من جنسٍ في آخر نبضة (موضوع، محمول) — مرّةً واحدة: قراءتُه تُفرغه.

        تنادي به الواجهةُ **بعد** أن يصل الجوابُ إلى أبيه، فلا ينتظر الشبكةَ قبل أن يقرأ ردَّ ابنه
        (كما `wonders_about`). والنبضةُ نفسها لا تلمس شبكةً.
        """
        lesson, self._lesson = self._lesson, None
        return lesson

    async def verify_lesson(self, subject: str, told: str) -> WebCheck | None:
        """يسأل الموسوعةَ عمّا علّمه أبوه للتوّ، ويقول لأبيه أتوافقه أم تخالفه — أو لا شيء.

        ويسكت (`None`) في كل ما لا يُقال فيه صدقاً شيء: البابُ على الشبكة مغلق، أو الموضوعُ شأنُ بيتٍ
        لا تعرفه الموسوعة، أو سبق أن راجعه في هذه الجلسة، أو سقطت الشبكة (فيُعاد بعد قليل)، أو لم
        تجد مقالةً تقوم تعريفاً. **ولا يُغيَّر شيءٌ في معرفته ولا يُعرَض حفظُ ما وجد**: المخالفةُ تنبيهٌ يُقال بجملة
        الموسوعة والقرارُ لأبيه (انظر `WebCheck`).
        """
        if not self._curious:
            return None
        key = self.parietal.key_of(subject)
        if not key or key in self._verified or key in PRIVATE_WORDS or key in STOP_WORDS:
            return None
        if self.syntax.classify(key).pos in ("فعل", "حرف"):
            return None
        self._verified.append(key)
        del self._verified[:-32]

        word = self.lexicon.as_said(subject) or subject
        report = await self.web_search(word, loose=False)
        if report.offline:
            # لم تُسأل الموسوعةُ أصلاً: يُترك الموضوعُ ليُراجَع في درسٍ لاحق
            self._verified.remove(key)
            return None
        found = self._found_fact(word, report)
        if found is None:
            return None

        shami = self.broca.speaks_shami
        said_subject = self.lexicon.as_said(subject) or subject
        told_ar = self.lexicon.pretty(told) or told
        # والموافقةُ **في موضع التعريف** لا في أيّ موضعٍ من المقدّمة، ومطابقةً تامّة. قِيس على الجهاز أن «الفيل نبات»
        # أُقِرّت «صح» لأن مقدّمة الفيل تقول «يتغذّى على النباتات» (وقد كانت القاعدةُ السابقة تقبل كلَّ كلمةٍ تبدأ بمحمول
        # الأب) — فكلمتُه وردت **مفعولاً به لا خبراً**. وقبلها كان المحمولُ المستخرَج يُنذر دروساً صحيحةً بقراءاتٍ فاسدة
        # («التفاح ← مستانس»، «الحوت ← شائع»). فالموضعُ هو أوّلُ عشر كلماتٍ من الجملة الأولى («الفيل هو حيوان ثديي ضخم…»)؛
        # وما ليس فيها لا يُقال فيه «صح» أبداً (يُنذَر أو يسكت). الإقرارُ الكاذب أسوأ من الإنذار الكاذب: يُثبّت خطأ الأب.
        told_key = self.parietal.key_of(told)
        spaced = found.sentence.translate(str.maketrans(dict.fromkeys("،؛,.:()«»\"؟?!", " ")))
        head = {self.parietal.key_of(w) for w in spaced.split()[:10]}
        agrees = told_key in head
        # ولا يُنذَر إلا إن كان **جنسُ الموسوعة جنساً يعرفه هو** (حيوان، نبات، فاكهة…): استخراجُ المحمول
        # من الصدر يخرج أحياناً صفةً أو اسمَ استعمال («التفاح ← مستانس»، «الحوت ← شائع») — وأن يقول لأبيه
        # «لم أجد ما قلتَ» استناداً إلى كلمةٍ لا يعرفها جنساً إنذارٌ بلا سند. فيسكت، ويُلتقَط ما وُثِّق فقط.
        genera = {f.object for f in self.parietal.category_facts() if f.subject != key}
        if not agrees and self.parietal.key_of(found.object) not in genera:
            return None

        if agrees:
            said = (
                f"دوّرت عليها بويكيبيديا وطلعت «{said_subject} {told_ar}» صح."
                if shami
                else f"راجعتُها في ويكيبيديا فوجدتُ «{said_subject} {told_ar}» صحيحة."
            )
            verdict: Literal["توافق", "تخالف"] = "توافق"
        else:
            said = (
                f"دوّرت عليها بويكيبيديا وما لقيت «{told_ar}» بتعريف «{said_subject}». بتقول: «{found.sentence}»."
                if shami
                else f"بحثتُ عنها في ويكيبيديا فلم أجد «{told_ar}» في تعريف «{said_subject}». تقول: «{found.sentence}»."
            )
            verdict = "تخالف"
        return WebCheck(verdict, said, found.sentence, report.source)
    def _found_fact(self, word: str, report: WebReport) -> ReadFact | None:
        """حقيقةٌ واحدة عن الكلمة بعينها ممّا فهمه من المقالة، أو None.

        ولا تُؤخذ أوّلُ ما فُهم كيفما كان: مقالةُ «الزقفوط» قد يُفكّ من متنها
        «الدرنبوش حجر صلب»، فيرجع إلى أبيه بجوابٍ عن كلمةٍ لم يسأل عنها. فتُطابَق
        بالموضوع — لفظِ أبيه أو عنوانِ المقالة — ولا شيء سواها.
        """
        # ————— وما لا يصلح تعريفاً لا يُؤخذ (قِيس على ١٥ دقيقة رعيٍ على دماغ الجوال) —————
        #
        # ١) **صفحةُ توضيح**: «الدرقاوة» رجعت «قد يقصد من «درقاوة»: دوار تابع لجماعة…» فحُفظ
        #    `درقاوه ← دوار` تعريفاً، و«قياس» حُفظ محمولُها «يراد» من «قد يراد به».
        # ٢) **عنوانٌ يمتدّ على كلمته بكلماتٍ زائدة كيانٌ آخر**: «وقت» ← «وقت المغامرة» (مسلسل
        #    رسوم متحركة)، فحُفظ `وقت ← مسلسل` — يقوله بـ«بظنّي» عن الوقت نفسه. والاستخراج
        #    يأخذ أوّلَ كلمةٍ من العبارة رأساً فيطابق الموضوعَ زوراً.
        #    وويكيبيديا نفسُها تُسمّيها في **عنوانها**: «قياس (توضيح)» و«حال (توضيح)» — وهذا أقطعُ من
        #    قراءة المتن، فيُفحَص أوّلاً.
        if "(توضيح)" in (report.title or "") or _is_disambiguation(report.text):
            return None
        title_key = key_of(_without_parenthetical(report.title or ""))
        word_key = key_of(word)
        if title_key and word_key and title_key != word_key and title_key.startswith(word_key + " "):
            return None
        keys = {word_key, key_of(report.title or "")} - {""}
        for fact in report.report.understood:
            if key_of(fact.subject) in keys and not _is_disambiguation(fact.sentence):
                return fact
        return None

    async def learn(self, found: SelfSearch, *, approved: bool = False, encountered: bool = False) -> str:
        """يحفظ ما وجده بنفسه — بإذن الأب لا قبله — ويعيد ما يقوله بعد الحفظ.

        ووسمُه `المقروء` كوسم الكتاب: لا يبلغ اليقين ولو حُفظ، ويقوله «بظنّي»
        حتى يؤكّده أبوه بلسانه. وإن كان مخالفاً لما علّمه فقد رآه الأب مكتوباً
        أمامه وقُلبت له المخالفة قبل أن يضغط — فإذنُه هو الذي أجازه.

        وما لم يره الأب (`approved`) ولم يصادفه في حوار (`encountered`) ينتظر في مكتبته (المرحلة ٤، `absorb`).
        """
        shami = self.broca.speaks_shami
        if found.fact is None:
            return "ما في شي أحفظه." if shami else "ليس هناك ما أحفظه."
        found.fact.accepted = True
        witnesses = (*found.agreed_by, *((FATHER_WITNESS,) if approved else ()))
        # و«صادفه» يحكم به الدماغُ لا المنادي وحده: موضوعٌ ذكره أبوه في الحوار يدخل ولو نسي المنادي أن يقول
        encountered = encountered or self.encountered(found.fact.subject)
        if not (approved or encountered):
            staged, _ = await self.absorb([found.fact], source=found.source, witnesses=witnesses)
            if found.article is not None:
                await self.shelve(replace(found.article, facts=0))
            subject, obj = found.fact.subject, found.fact.object
            if not staged:
                return "ما في شي أحفظه." if shami else "ليس هناك ما أحفظه."
            return (
                f"قريتها: {subject} {obj}. بتستنّى بمكتبتي."
                if shami
                else f"قرأتُها: {subject} {obj}، وتنتظر في مكتبتي."
            )
        learned, _ = await self.absorb([found.fact], encountered=True)
        if learned:
            # ويُذكَر من أين قُرئ: فإن صُحِّح جوابٌ بُني عليه حُسب الخطأُ على مصدره
            key = self.parietal.key_of(found.fact.subject)
            self.credibility.claimed(origin_of(found.source), key)
            # ومن شهد عليه: مصدرٌ من نوعٍ آخر وافقه، أو الأبُ رآه فأجاز (`approved`) — تقرؤه الدبقيّات فلا تحجره
            if witnesses:
                self.credibility.corroborated(key, witnesses)
        if found.article is not None:
            await self.shelve(replace(found.article, facts=learned))
        fact = found.fact
        # وبعد الحفظ صارت الكلمتان في معجمه، فتخرجان بإملاء أبيه
        subject = self.lexicon.as_said(fact.subject) or fact.subject
        obj = self.lexicon.pretty(fact.object) or fact.object
        if learned == 0:
            # لم يُحفَظ شيء: يعرفه من أبيه أو ميراثه، أو عنده عنه قولٌ من أبيه لا يُزاحمه كتاب
            return (
                f"ما حفظت شي جديد: عندي عن {subject} من قبل."
                if shami
                else f"لم أحفظ جديداً: عندي عن {subject} ما سبق."
            )
        # ولا ذيلَ بعدها: «قول لي إذا غلط» يقولها لأبٍ يعرف أنه يصحّح، وزرّا
        # الحكم تحت كل جواب. والقصرُ أصدق.
        return (
            f"حفظتها: {subject} {obj}. أتوقّع ذلك، قريتها."
            if shami
            else f"حفظتُها: {subject} {obj}. أتوقّع ذلك، قرأتُها."
        )

    def _known_genus(self, subject: str, obj: str, *, strict: bool = False) -> bool:
        """أهذا جنسٌ يعرفه (غير الموضوع نفسه) أو في القائمة المغلقة؟ و`strict`: ما ورثه وحده."""
        key = self.parietal.key_of(obj)
        if not key:
            return False
        own = self.parietal.key_of(subject)
        genera = {
            f.object
            for f in self.parietal.category_facts()
            if f.subject != own and (not strict or f.taught_by == HERITAGE_SOURCE)
        }
        return key in genera or key in {self.parietal.key_of(g) for g in AUTO_LEARN_GENERA}

    def _plausible_definition(self, fact: ReadFact, *, strict: bool = False, witnessed: bool = False) -> bool:
        """أيصلح ما قرأه للحفظ **بلا أن يراه أحد**؟ — أشدُّ من الحفظ بزرّ الأب (انظر `auto_learn`).

        و`strict` لمنهج المدوّنة: الأجناسُ التي يعرفها **بميراثه** وحدها تُحسب مع القائمة المغلقة — لا ما قرأه ولا ما سُجِّل عن أبيه (قِيس على نسخة الجوال: جنسا «ثاني» و«تحويل» مسجَّلان بمصدر «أبوه» و«المقروء» — قراءةٌ خاطئةٌ لجملةٍ عابرة — فمرّ «الشيعة ← ثاني» و«وهران ← ثاني»). قِيس على نسخةٍ من دماغ الجوال
        (١٢٠ موضوعاً بارزاً): بلا `strict` مرّ «إستونيا ← تحويل» و«الصومال ← تحويل» و«الشيعة ← ثاني» لأن **مقروءاً فاسداً سابقاً** («ثاني»، «تحويل»)
        صار جنساً «يعرفه» — فيثبّت الفاسدُ فاسداً بعده. فالمقروءُ لا يُقاس عليه مقروءٌ.
        """
        key = self.parietal.key_of(fact.object)
        if not key or not re.fullmatch(r"[ء-ي]{3,}", key):
            return False
        # والشاهدُ يقوم مقامَ القائمة: جنسٌ لا يعرفه قاله مصدران من نوعين (موسوعةٌ ونموذج) —
        # انظر `core/sources.corroborate`. ولا يقوم مقامَ ما بعدها: كلمةٌ عربيةٌ في موضع التعريف.
        if not witnessed and not self._known_genus(fact.subject, fact.object, strict=strict):
            return False
        spaced = fact.sentence.translate(str.maketrans(dict.fromkeys("،؛,.:()«»\"؟?!", " ")))
        return key in {self.parietal.key_of(w) for w in spaced.split()[:10]}

    def _vouched(self, found: SelfSearch) -> bool:
        """أتكفي شهادةُ من وافق على ما وجده؟ — توزَن الشهادةُ بصدق الشاهد المتعلَّم (`Credibility.vouched`)، لا «أحدٌ وافق».
        فالنموذجُ على الويب شاهدٌ بوزنه بين الشهود، لا بوّابةٌ تُجيز الحفظ وحدها (2026-10-13، بقرار صاحب المشروع)."""
        return self.credibility.vouched(found.agreed_by, self.genus_domain(found.fact.object))

    def _distrusted(self, found: SelfSearch) -> bool:
        """مصدرٌ كثُرت أخطاؤه **في مجال ما قاله** (`Credibility.trusted`) لا يُحفَظ منه شيءٌ بلا شهادةٍ تكفي — ولو كان جنسُه معروفاً."""
        return not self._vouched(found) and not self.credibility.trusted(
            origin_of(found.source), self.genus_domain(found.fact.object)
        )

    def curriculum_accepts(self, found: SelfSearch) -> bool:
        """أيُحفَظ ما وجده منهجُ المدوّنة بلا أن يراه أحد؟ — بشرط `auto_learn` نفسِه مع `strict` (الدقّةُ مقدَّمةٌ على التغطية بقصد)."""
        if found.fact is None or self._distrusted(found):
            return False
        return self._plausible_definition(found.fact, strict=True, witnessed=self._vouched(found))

    def autonomous_accepts(self, found: SelfSearch) -> bool:
        """أيُحفَظ ما وجده في رعيه وحده بلا أن يراه أحد؟ (2026-09-24: الرعيُ صار مأذوناً افتراضاً)

        شرطُ `auto_learn` نفسُه: تعريفٌ يبدو موثوقاً — جنسٌ يعرفه أو في القائمة المغلقة أو **مشهود** —
        وما قاله النموذجُ وحده لا يُحفَظ بلا شاهد. وكان الرعيُ المأذون يحفظ كلَّ ما وجد لأن أحداً رفع
        إذنه بيده؛ فلمّا صار الإذنُ هو الأصل لزمه مرشِّحُ ما لا يراه أحد.
        """
        fact = found.fact
        vouched = self._vouched(found)
        if fact is None or (found.kind == MODEL and not vouched) or self._distrusted(found):
            return False
        return self._plausible_definition(fact, witnessed=vouched)

    async def auto_learn(self, found: SelfSearch, *, encountered: bool = False) -> str | None:
        """يحفظ ما وجده بنفسه **بلا ضغطة** — أو `None` إن وجب أن يقف عند أبيه.

        طلبُ الأب (2026-09-20): «اجعل التعلّم تلقائياً من ويكيبيديا لأنه يفشل» — يعني زرَّ «احفظ» الذي كان لازماً
        بعد كل بحث. وإذنُه هنا هو **فتحُه بابَ الشبكة** (`curious`): من فتحه فقد أذن أن يبحث ويتعلّم، ومن أغلقه لا
        يُحفَظ شيء. ولا يزال يقف عند أبيه في ثلاثة مواضع لا تُتجاوَز:

         ١) **موضوعٌ له أيُّ حقيقةٍ عنده** (علّمه أبوه أو ورثه): يُعرَض عليه بالزرّ كما كان. قراءةُ التعريف تخطئ نحو ثلثها،
            فلا تُقدَّم على كلمة الأب من غير أن يرى — ولا تُحفَظ فوقها (`Parietal.learn_fact` تُعيد كتابة مصدر الحقيقة
            بـ«المقروء» فوق «أبوه» فيُنسَب كلامُ أبيه إلى كتاب). **ولا يُعتمَد على `fact.state`**: يُحسَب بعلاقةٍ
            يخمّنها النحو للمحمول (`refine_relation`) فيخرج «جديد» لموضوعٍ عند أبيه فيه محمولٌ في خزانةٍ أخرى (قِيس).
         ٢) **ما لا يبدو تعريفاً موثوقاً** (`_plausible_definition`): لا يُحفَظ بلا أن يراه أحدٌ إلا ما اجتمعت فيه ثلاثة — محمولٌ
           كلمةٌ عربيةٌ خالصة (لا رقمَ فيها ولا حرفاً لاتينياً: «Au»، «404»، «HTTP» ليست معرفة)، وهو **جنسٌ** يعرفه هو أصلاً أو
           في القائمة المغلقة AUTO_LEARN_GENERA (القراءةُ تُخرج أحياناً صفةً أو اسم استعمال — «الحوت ← شائع»، «الجمل ← مؤنث»)،
           وواردٌ في **موضع التعريف** من الجملة (أول عشر كلماتٍ). وما لم يجتمع يُعرَض على أبيه بالزرّ. (قال الأب: انتبه من فهم معلوماتٍ أو أكواد خطأ.)
        ٣) **سقفٌ لكل جلسة** (`AUTO_LEARN_CAP`): قراءةٌ تخطئ أحياناً لا تتراكم بلا حدّ قبل أن يراها أحد.

        فيتعلّم ما لا يعرفه أصلاً فقط (وهو ما وقف عنده: `wonders_about` تشترط ذلك). وما يُحفَظ يبقى بوسم «المقروء» — لا يبلغ
        اليقين ويُقال «بظنّي» حتى يؤكّده أبوه — ويُقال له ما حُفظ فيصحّحه إن أخطأ.
        """
        fact = found.fact
        if not self._curious or fact is None or self.parietal.lookup_all(fact.subject):
            return None
        if self._auto_learned >= AUTO_LEARN_CAP or not self.autonomous_accepts(found):
            return None
        # و`encountered`: طلبه لكلمةٍ في الحوار (`/api/say/lookup`) فيدخل معرفته؛ وإلا (الزاحف) ينتظر في مكتبته
        text = await self.learn(found, encountered=encountered)
        self._auto_learned += 1
        return text

    def internet_curriculum(self, count: int) -> list[Gap]:
        """أوّلُ `count` موضوعاً من مسار الإنترنت في أساسه لم يطلبه بعد ولا يعرف عنه شيئاً.

        هو ما يبحث عنه حين لا تقوده فجواتُه: المعرفةُ عن العالم **يتعلّمها من الويب** لا يولد بها،
        فيبدأ بمواضيع عامّة يطلب تعريفها من المصادر ويحفظ منها ما يجتاز مرشِّح ما لا يراه أحد.
        """
        out: list[Gap] = []
        for topic in INTERNET_CURRICULUM:
            if len(out) >= count:
                break
            key = self.parietal.key_of(topic)
            if not key or self.appetite.knows_of(key) or self.parietal.lookup_all(key):
                continue
            out.append(Gap(word=key, shown=topic, why=INTERNET_TOPIC, weight=0.3))
        return out

    def _social(self, raw: str, request: Request) -> SocialMatch | None:
        """الفاتحةُ الاجتماعية في الجملة إن كان لطلبها أن يصير تحيةً — أو ردُّ تعارفٍ يُقال مع درس الاسم."""
        found = self.conversation.match(raw)
        if found is None:
            return None
        if found.name is not None:
            return found if request in ("تعليم", "تسمية", *SOCIAL_REQUESTS) else None
        if request in SOCIAL_REQUESTS:
            return found
        if request == "تعليم" and found.coverage >= SOCIAL_TEACHING_COVERAGE:
            return found
        # و«شكراً» وحدها يقرؤها النحو مدحاً — وهي مدحٌ إن جاءت بعد جواب، ويُقرأ الحكمُ منها في مكانه
        # (`judge_from_reply`). فالذي يتغيّر ردُّه وحده: «عفواً» لا «هذا لا أعرفه».
        if request == "مدح" and found.act == "شكر" and found.coverage == 1.0:
            return found
        return None

    async def learn_conversation(self, turns: Sequence[str]) -> int:
        """يتعلّم من حوارٍ بين اثنين (أدوارٌ متتالية) أزواجَ التخاطب فيه. يعيد عدد الأزواج التي سمعها.

        ولا يمرّ الحوارُ على النبضة: ليس كلاماً قيل له، بل كلامٌ سمعه بين غيره — فلا ذكرى تُخزَّن ولا
        حقيقة تُحفَظ ولا تُدرَّب شبكة. يتعلّم **العُرف** وحده: بماذا يُرَدّ على ماذا.
        """
        learned = self.conversation.learn_dialogue(turns)
        if learned:
            await self.save()
        return learned

    async def crawl_read(self, pages: Sequence[Page]) -> CrawlReport:
        """يقرأ ما زحف إليه بنفسه (`core/crawl.py`): صفحةً صفحة، بلا أن يطلبها أحد.

        وكلُّ صفحةٍ تُعامَل معاملةَ ما يجده في بحثه (`look_up`) لا أكثر: تعريفُ صدرها — موضوعُه
        عنوانُها — يُطلَب له شاهدٌ حين يلزم، ثم يُحفَظ **إن اجتاز مرشِّح ما لا يراه أحد**
        (`auto_learn` ← `autonomous_accepts`) بوسم «المقروء» وتحت سقف الجلسة نفسه. وألفاظُها التي لا
        يعرفها تصير فجواتٍ يجوع إليها (`note_reading`) — فالزحفُ يغذّي البحثَ بما لم يكن يعرف أنه يجهله.
        ولا تُلمَس نبضةٌ ولا شبكةٌ عصبية هنا: قراءةٌ وحفظٌ في الجداري وحده، كالرعي بلا حكم.
        """
        kept: list[str] = []
        titles: list[str] = []
        offered = 0
        noted = 0
        for page in pages:
            title = page.title.strip()
            if not title or not page.text:
                continue
            titles.append(title)
            host = page.url.split("/")[2] if page.url.count("/") >= 2 else page.url
            source = f"{host}: {title}"
            definition = self._defined(title, page.text)
            report = self._studied(page.text, topic=title, title=title, source=source, definition=definition)
            with self_study():  # الزحفُ دراسةٌ ذاتية: يُفتَح له النموذجُ شاهداً ما لم يُطفأ (`sources.model_enabled`)
                await self._witness(report, title, definition)
            fact = self._found_fact(title, report)
            skip = {self.parietal.key_of(fact.subject), self.parietal.key_of(fact.object)} if fact else set()
            noted += len(note_reading(self, self.appetite, page.text[:1200], skip=skip))
            if fact is None:
                continue
            agreed = report.agreed_by if report.witnessed and same_genus(fact.object, report.witnessed) else ()
            found = SelfSearch(
                word=title,
                said="",
                fact=fact,
                article=Article(topic=title, title=title, source=source, text=page.text, facts=0, at=_wall_ms()),
                source=source,
                agreed_by=agreed,
            )
            said = await self.auto_learn(found)
            if said is not None:
                kept.append(said)
            else:
                offered += 1
        shami = self.broca.speaks_shami
        if not titles:
            summary = "ما قدرت إقرا شي من المواقع هلق." if shami else "لم أستطع قراءة شيءٍ من المواقع الآن."
        else:
            summary = (
                f"قريت {len(titles)} صفحات، وحفظت {len(kept)}."
                if shami
                else f"قرأتُ {len(titles)} صفحات، وحفظتُ {len(kept)}."
            )
        return CrawlReport(pages=tuple(titles), kept=tuple(kept), offered=offered, noted=noted, said=summary)

    async def self_judge(self, subject: str, object: str | None, reward: float) -> float:
        """حكمٌ يُصدره على بحثه هو — لا على كلام أبيه — أصغر بكثير من `judge`.

        ويكبر مع ثقته بنفسه لا معه وحده: تُضاعَف المكافأة حتى ضعفين بقدر إصابته
        عند أبيه (`growth.self_trust`)، ودون سقفٍ هو نصفُ حكم الأب. ودماغٌ بلا
        سجلّ أحكام يبقى على المكافأة الأصلية بلا تغيير.

        لا يلمس `self._pending` قراءةً ولا كتابة: كل مدخلاته محسوبةٌ محلياً من
        جملةٍ اصطناعية («{subject} {object}»، أو الموضوع وحده إن خاب البحث)،
        لا من جملةٍ حقيقية ينتظر حكمَها حكمٌ أبٍ لم يصل بعد. والمهاد مستثنًى
        عمداً: بابه الوحيد للتدريب (`reinforce`) يعتمد على ذاكرة آخر بوابةٍ
        فتحها هو نفسه لا حجّةٌ صريحة، وقد تكون تلك بوابةَ جملةٍ حقيقية لم
        يُحكَم عليها بعد — فتُستعمَل `thalamus.peek` بدل `gate` هنا، ولا يُستدعى
        `reinforce` إطلاقاً.

        ولا تُخزَّن ذكرى: قِيس فوقع — تسجيلُها في `hippocampus` كان يجعل `sleep`
        يُدرّب فصَّه الصدغي المشترك على جملٍ اصطناعية من قراءته وحده، فيزيح تمثيل
        المعنى المشترك بما يكفي ليكسر إجاباتٍ صحيحة عن مواضيع أخرى لا صلة لها
        (قِيس: عشرون موضوعاً ثم نومة كسرا بندين من ١٧٤ لا علاقة لهما بما قُرئ).
        فعاطفته وقراره يتدرّبان هنا فوراً ومباشرة — لا حاجة لذكرى تُعاد لاحقاً.

        ولا تلمس `parietal` ولا `absorb`: الحقيقة محفوظةٌ بوسم «المقروء» أصلاً
        قبل هذا النداء. تُعيد الدوبامين (خطأ التنبّؤ) — يُقارَن بحجم مكافأة حكم
        الأب في `tests/test_hunger.py`.
        """
        text = f"{subject} {object}" if object else subject
        percept = self.lexicon.perceive(text, False)
        reflex = self.brainstem.reflex_intent(percept)
        intero = self.hypothalamus.state
        gate = self.thalamus.peek(percept, intero, self._compute)
        understanding = self.temporal.understand(percept, gate.bag, reflex, self._compute)
        valence = self.amygdala.valence(understanding.meaning, self._compute)
        state = self.basal_ganglia.encode_state(
            StateInput(
                understanding=understanding,
                recall_score=0.0,
                has_fact=False,
                has_generalization=False,
                valence=valence,
                conflict=0.0,
                intero=intero,
                insula=self.insula.encode(intero),
                vocab=self.lexicon.size,
                unknown_count=0,
            )
        )
        strategy: Strategy = "ACKNOWLEDGE" if object else "ADMIT"

        # وثقتُه بنفسه تكبر بقدر ما أصاب عند أبيه (`self_trust`): يبدأ صغيراً
        # كما هو، ويعتمد على نفسه أكثر كلّما جرّب فأصاب، ويرجع لأبيه إن أخطأ.
        reward = scaled_self_reward(reward, self._verdicts)
        self.amygdala.condition(understanding.meaning, reward, 0.05 * self.emotion.imprint)
        dopamine = self.basal_ganglia.learn(state, strategy, reward).dopamine
        return dopamine

    # ————— النوم: هنا يتحوّل الحفظ إلى فهم —————
    #
    # الحفظ الفوري يجعل درساً واحداً كافياً ليعرف، لكنه لا يجعله يفهم. الفهم
    # يحتاج تكراراً، والأب لا يكرّر ألف مرة. فيُعيد زبير على نفسه دروسه أثناء
    # النوم — وهذا ما يفعله دماغك كل ليلة.

    async def sleep(self, cycles: int = 3) -> SleepResult:
        vocab_before = self.lexicon.size
        accuracy_before = accuracy_of(self._verdicts).recent
        replayed = 0
        consolidated_facts = 0

        #: الدروسُ التي ثُبِّتت في هذه النومة: **مرّةً لكلّ ذكرى في الليلة**. النومُ يسحب ٧٢ إعادةً على ذكرياتٍ
        #: قليلة فيقع الدرسُ الواحد في السحبة عشرات المرات؛ وكلُّ وقعةٍ كانت شاهداً جديداً (`Parietal.consolidate`).
        consolidated: set[int] = set()
        taught: set[int] = set()
        taught_by_intent: dict[str, int] = {}
        #: وما سُبق بدرسٍ أحدث لا يُثبَّت — انظر `Hippocampus.latest_lessons`
        latest = self.hippocampus.latest_lessons()
        # وما لم يُحَلّ يطفو في الليل (2026-10-18): يُحسَب مرّةً للنومة، ويُرجِّح إعادتَه (`REPLAY_OPEN`). ولا يُثبَّت به شيء:
        # التثبيتُ بشروطه أدناه كما كان — والمتنازَعُ لا يرفعه `Parietal.consolidate`
        night = _wall_ms()
        unresolved = {m.key for m in self.open_memories(night)}

        def is_unresolved(episode: Episode) -> bool:
            key = self._memory_key(episode)
            return key is not None and key in unresolved

        for _ in range(cycles):
            batch = self.hippocampus.replay_batch(24, self._rng, is_unresolved if unresolved else None)
            for episode in batch:
                replayed += 1
                # ورقيبُه يعدّ ما طفا في نومه: من الداخل لا من الخارج، فلا يرفع ضغطاً
                surfaced = self._memory_key(episode)
                if surfaced is not None:
                    self.monitor.observe(surfaced, night, outer=False)
                percept = self.lexicon.perceive(episode.said, False)
                # `peek` لا `gate`: النومُ يُعيد جملاً **قديمة**، و`gate` تكتب `_last_inputs/_last_weights/_last_context`
                # وذاكرةَ الانتباه — وهي ما يقرؤه `thalamus.reinforce` حين يحكم الأبُ على جوابٍ **معلَّق** (`_pending` لا
                # يزول بالنوم). فمن مدح جواباً ثم نام زبير قبل أن يصله الحكم نُسب المديحُ إلى كلمات آخر ذكرى أُعيدت لا
                # كلمات جوابه (2026-09-19؛ القياسُ في CLAUDE.md، البند ١٣). كما تفعل `self_judge` لأنها تُعيد جملةً لم يقلها أحد.
                gate = self.thalamus.peek(percept, self.hypothalamus.state, self._compute)

                # تثبيت القصد: نفس الدرس يُعاد على القشرة فتنتقل معرفته من الحُصين إليها — **مرّةً للذكرى في
                # الليلة** ولا يُحسَب درساً (`counts=False`): وإلا صارت ٧٢ إعادةً على ذكرياتٍ قليلةٍ تُميل
                # المصنِّفَ إلى الأكثر منها وتُسكت غريزته.
                #
                # و**بحصّةٍ لكلّ قصدٍ في الليلة** (`SLEEP_INTENT_QUOTA`): ذاكرةٌ أكثرُها دروسُ تعليم تُنجِف
                # المصنِّفَ إلى «تعليم» ولو أُعيد كلُّ درسٍ مرّةً (Adam يُعاير الخطوةَ بحجم التدرّج فتُنتج كلُّ
                # إعادةٍ خطوةً كاملة). فالحصّةُ تُوازن الأصناف: ثلاثةُ دروسٍ من كلّ قصدٍ، لا كلُّ ما في الحُصين.
                if episode.id not in taught:
                    taught.add(episode.id)
                    if taught_by_intent.get(episode.intent, 0) < SLEEP_INTENT_QUOTA and not self.temporal.settled(
                        percept, gate.bag, episode.intent
                    ):
                        taught_by_intent[episode.intent] = taught_by_intent.get(episode.intent, 0) + 1
                        self.temporal.teach_intent(
                            percept, gate.bag, episode.intent, SLEEP_INTENT_LR, counts=False
                        )

                if episode.reward != 0:
                    meaning = np.asarray(episode.meaning, dtype=np.float32)
                    self.amygdala.condition(meaning, episode.reward, 0.02)

                # ————— التثبيت يُعيد الدرس في خزانته —————
                #
                # وكان يُعيده في **الجنس** دائماً، لأن الذكرى لم تكن تحمل علاقتها.
                # فكان النوم — وهو الموصوف بأنه يحوّل الحفظ إلى فهم — يدقّ الفعلَ
                # والصفةَ في خزانة الجنس أربعاً وعشرين مرّةً في الدورة حتى تحتلّها.
                #
                # وذكرى بلا علاقة لا تُخمَّن لها علاقة: تُتجاوَز.
                #
                # ولا يُثبَّت ما حكم الأبُ على ردّ زبير عليه خطأً (`reward < 0`)، ولا ما سُبق بدرسٍ أحدث في
                # موضعه، ولا يُثبَّت الدرسُ مرتين في الليلة الواحدة. وحكمُه على **جوابٍ** عن الدرس يُلحَق بذكرى
                # السؤال لا بهذه، فحارسُه في الحقيقة نفسِها: `Parietal.consolidate` لا يرفع ما هدمه الأب.
                if (
                    episode.subject
                    and episode.object
                    and episode.relation
                    and episode.id not in consolidated
                    and episode.reward >= 0
                    and latest.get((episode.subject, episode.relation)) == episode.id
                ):
                    consolidated.add(episode.id)
                    if self.parietal.consolidate(
                        episode.subject, episode.object, self._ticks, episode.relation
                    ):
                        consolidated_facts += 1
                    # والتوحيدُ يُسجَّل في الحقيقة نفسها: من أيّ ذكرى، وكم نام عليها
                    self.parietal.link_episode(
                        episode.subject, episode.relation, episode.object, episode.id, slept=True
                    )
                    a = self.lexicon.id_of(episode.subject)
                    b = self.lexicon.id_of(episode.object)
                    if a >= 0 and b >= 0:
                        self.lexicon.embedding.associate(a, b, 0.01)

        self.hypothalamus.on_sleep()
        self.brainstem.on_sleep()
        # النوم يهدّئ ما شُعِر به ولا يمحوه: يستيقظ أهدأ لا خالياً
        self.emotion.on_sleep()
        self.insula.on_sleep()
        self._sleeps += 1
        self._lessons_since_sleep = 0
        # والجلسة تُطوى بالنوم: ما بعد النوم يومٌ آخر
        self._session_learned.clear()
        # والنموُّ العصبيّ في النوم وحده: شبكةٌ كفّت عن التحسّن وبلغ طورُها تكبر، وما لم ينفع في فترة اختباره يُقصّ
        grown = neuro_develop(self, now_ms=_wall_ms())
        await self.save()

        return SleepResult(
            replayed=replayed,
            consolidated=consolidated_facts,
            vocab_before=vocab_before,
            vocab_after=self.lexicon.size,
            accuracy_before=accuracy_before,
            grew=[event.said_ar() for event in grown],
        )

    # ————— الحفظ: طفل لا يُحفظ دماغه ينسى أباه —————

    def _snapshot(self) -> dict[str, Any]:
        return {
            "version": BRAIN_STATE_VERSION,
            "name": self.name,
            "born_at": self._born_at,
            "last_seen_at": self._last_seen_at,
            "ticks": self._ticks,
            "sleeps": self._sleeps,
            "questions_asked": self._questions_asked,
            "verdicts": list(self._verdicts),
            "lobes": {
                "meta": {
                    "lessons": self._lessons,
                    "lessons_since_sleep": self._lessons_since_sleep,
                    "asked_words": list(self._asked_words),
                    "heritage_version": self._heritage_version,
                    "heritage_supplement": self._heritage_supplement,
                    "curious": self._curious,
                    # مواضيعُ الحوار الأخيرة تُحفَظ **لأن الأب يُكمل** بعد إعادة فتح التطبيق («هي صغيرة» بعد «القطة
                    # حيوان»)، وتُستعاد عمراً محدوداً (`RECENT_TOPICS_TTL_MS`) — انظر `_read_recent_topics`.
                    "recent_topics": [
                        {"stem": t.stem, "gender": t.gender, "number": t.number} for t in self._recent_topics
                    ],
                },
                "brainstem": self.brainstem.save(),
                "lexicon": self.lexicon.save(),
                "thalamus": self.thalamus.save(),
                "temporal": self.temporal.save(),
                "hippocampus": self.hippocampus.save(),
                "parietal": self.parietal.save(),
                "amygdala": self.amygdala.save(),
                "hypothalamus": self.hypothalamus.save(),
                "insula": self.insula.save(),
                "cingulate": self.cingulate.save(),
                "emotion": self.emotion.save(),
                "basalGanglia": self.basal_ganglia.save(),
                "prefrontal": self.prefrontal.save(),
                "cerebellum": self.cerebellum.save(),
                "syntax": self.syntax.save(),
                "broca": self.broca.save(),
                "visualCortex": self.visual_cortex.save(),
                "auditoryCortex": self.auditory_cortex.save(),
                "somatosensory": self.somatosensory.save(),
                "inferotemporal": self.inferotemporal.save(),
                "entorhinal": self.entorhinal.save(),
                "nucleusAccumbens": self.nucleus_accumbens.save(),
                "anticipation": self.anticipation.save(),
                "orbitofrontal": self.orbitofrontal.save(),
                "library": self.library.save(),
                "appetite": self.appetite.save(),
                "conversation": self.conversation.save(),
                "credibility": self.credibility.save(),
                "will": self.will.save(),
                "certainty": self.certainty.save(),
                "speechActs": dict(self.speech_acts.save()),
                "orthography": self.orthography.save(),
                # ودماغٌ حُفظ قبل الدبقيّات ليس فيه مفتاحُها: تبقى بلا محجور — ولا رفعَ لنسخة الحالة
                "glia": self.glia.save(),
                "nervous": self.nervous.save(),
                # ورقيبُه (2026-10-18): دماغٌ حُفظ قبله بلا مفتاحه يُبذَر رقيبُه مرّةً من ذكرياته — ولا رفعَ لنسخة الحالة
                "monitor": self.monitor.save(),
                # وديناميكاه (المرحلة ١ من خطة النمو): دماغٌ حُفظ قبلها بلا مفتاحها تبقى ساكنةً — ولا رفعَ لنسخة الحالة
                "dynamics": self.dynamics.save(),
                "neurogenesis": self.neuro.save(),
            },
        }

    @staticmethod
    def _migrate(state: dict[str, Any]) -> dict[str, Any] | None:
        """يرقّي دماغاً محفوظاً بنسخةٍ أقدم حتى يبلغ النسخة الحالية.

        ————— ولماذا لم يكن هذا موجوداً —————

        كان `_restore` يرفض كلَّ نسخةٍ لا تطابق الحالية ويعود بـ`False`، فأوّلُ
        رفعٍ لـ`BRAIN_STATE_VERSION` كان يمحو دماغ الأب كلَّه صامتاً: يفتح
        التطبيق فيجد ابناً وليداً بلا كلمةٍ ولا حقيقة. و`types.py` يعد بعكس
        ذلك نصّاً: «وجب أن نعرف كيف نرقّي دماغاً قديماً **لا أن نمحوه**».

        فهذه السلسلة تُنفّذ الوعد: لكل نسخةٍ دالّةٌ تنقلها إلى التي تليها،
        وتُطبَّق واحدةً بعد أخرى حتى تبلغ الحالية. والنسخةُ **الأحدث** من
        الحالية وحدها تُرفض — فدماغٌ من مستقبلٍ لا يُقرأ بماضٍ.

        ولا مرقٍّ اليوم لأن النسخة واحدة، والسلسلة فارغةٌ بقصد: موضعُها معلومٌ
        قبل أن يُحتاج إليه، فمن رفع النسخة كتب مرقّيه هنا ولم يبحث عن مكان.
        """
        version = state.get("version")
        if not isinstance(version, int) or version < 1 or version > BRAIN_STATE_VERSION:
            return None
        #: من نسخةٍ إلى التي تليها. المفتاح نسخةُ المصدر.
        steps: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        while version < BRAIN_STATE_VERSION:
            step = steps.get(version)
            if step is None:
                return None
            state = step(state)
            version += 1
            state["version"] = version
        return state

    def _restore(self, state: Any) -> bool:
        """أطُبِّقت الحالة فعلاً؟ يُستعمَل ليصدق `adopt` حين تُرفض نسخة.

        ————— وهو ذرّيّ: يُطبَّق كلُّه أو لا يُمَسّ شيء (2026-09-23) —————

        كان يكتب الحقولَ واحداً واحداً ثم يتعثّر في الذي يليه: ملفٌّ فيه `"ticks": "x"` يُرفَض («الملف لا يصلح») وقد
        تبدّل `born_at` في الدماغ الحيّ، وآخرُ فيه `"verdicts": 5` يُسقط الخادم ٥٠٠ بعد أن صفّر أرقامه — وأوّلُ رسالةٍ
        بعدهما تكتب الخليطَ على القرص. فالحقولُ العليا تُقرأ أوّلاً ولا يُمَسّ شيء (`_read_top`)، والخزائنُ الأساسية
        شرط (`ESSENTIAL_LOBES`)، وإن تعثّر فصٌّ في منتصف الاستعادة أُرجع الدماغُ إلى لقطته قبلها.
        """
        if not isinstance(state, dict):
            return False
        if state.get("version") != BRAIN_STATE_VERSION:
            upgraded = self._migrate(state)
            if upgraded is None:
                return False
            state = upgraded
        lobes = state.get("lobes")
        if not isinstance(lobes, dict) or not all(isinstance(lobes.get(k), dict) for k in ESSENTIAL_LOBES):
            return False
        try:
            top = _read_top(state, lobes["meta"])
        except (TypeError, ValueError):
            return False

        before = self._snapshot()
        try:
            self._apply(top, lobes)
        except Exception:
            # لقطتُه هو تُطبَّق بلا عثرة؛ وفصٌّ يتعثّر ثانيةً يُترك على ما هو ولا يُسقط الإرجاعَ كلَّه
            self._apply(_read_top(before, before["lobes"]["meta"]), before["lobes"], forgiving=True)
            return False
        return True

    def _apply(self, top: dict[str, Any], lobes: dict[str, Any], *, forgiving: bool = False) -> None:
        """يكتب لقطةً قُرئت حقولُها العليا (`_read_top`) في الدماغ. وبـ`forgiving` لا يوقفه فصٌّ متعثّر (الإرجاع)."""
        from .core.compat import pick

        self._born_at = top["born_at"]
        self._last_seen_at = top["last_seen_at"]
        self._ticks = top["ticks"]
        self._sleeps = top["sleeps"]
        self._questions_asked = top["questions_asked"]
        self._verdicts = top["verdicts"]

        meta = lobes["meta"]
        self._lessons = top["lessons"]
        self._lessons_since_sleep = top["lessons_since_sleep"]
        self._asked_words = top["asked_words"]
        # ودماغٌ حُفظ قبل هذا المفتاح ليس فيه مفتاحُه — فيبقى على الأصل: يبحث.
        curious = meta.get("curious")
        self._curious = bool(curious) if isinstance(curious, bool) else True
        raw_heritage = pick(meta, "heritage_version")
        self._heritage_version = (
            max(0, int(raw_heritage))
            if isinstance(raw_heritage, (int, float)) and math.isfinite(raw_heritage)
            else 0
        )
        # ودماغٌ حُفظ قبل الميراث الإضافي لا مفتاحَ فيه: يبقى صفراً فيلحق به عند الفتح
        raw_supplement = pick(meta, "heritage_supplement")
        self._heritage_supplement = (
            max(0, int(raw_supplement))
            if isinstance(raw_supplement, (int, float))
            and not isinstance(raw_supplement, bool)
            and math.isfinite(raw_supplement)
            else 0
        )

        # وحالُ الجلسة: مواضيعُ الحوار الأخيرة تُستعاد إن لم يمضِ عليها زمنٌ طويل، وما تعلّمه اليوم **يُشتقّ** من
        # ذكرياته بعد أن تُحمَّل (أدناه) لا يُخزَّن — فلا تنقص مجموعةٌ ولا تتضخّم أخرى. وما عدا ذلك عابرٌ بطبيعته.
        self._recent_topics = self._read_recent_topics(meta.get("recent_topics"))

        # كل فص يتولّى التحقّق من حالته: نمرّرها ولا نفحصها هنا، وأي فص يجدها
        # غير مطابقة يُبقي تهيئته. لهذا استعادة دماغ قديم لا تُسقط الجديد.
        #
        # ودماغٌ حُفظ قبل المكتبة ليس فيه مفتاحُها: تصل None فتبقى فارغة، ولا
        # يُرفَع `BRAIN_STATE_VERSION` لأجلها — ورفعُه يُبطل نسخة الأب المحفوظة.
        # وشهيّتُه كذلك: دماغٌ حُفظ قبلها ليس فيه مفتاحُها، فتصل None وتبقى
        # الشهيّةُ الحاضرة — وهي في الوليد نظيفةٌ إذنُها «لا». ولا يُرفَع
        # `BRAIN_STATE_VERSION` لأجلها كما لم يُرفَع للمكتبة.
        for key, lobe in (
            ("brainstem", self.brainstem),
            ("lexicon", self.lexicon),
            ("thalamus", self.thalamus),
            ("temporal", self.temporal),
            ("hippocampus", self.hippocampus),
            ("parietal", self.parietal),
            ("amygdala", self.amygdala),
            ("hypothalamus", self.hypothalamus),
            ("insula", self.insula),
            ("cingulate", self.cingulate),
            ("emotion", self.emotion),
            ("basalGanglia", self.basal_ganglia),
            ("prefrontal", self.prefrontal),
            ("cerebellum", self.cerebellum),
            ("syntax", self.syntax),
            ("broca", self.broca),
            ("visualCortex", self.visual_cortex),
            ("auditoryCortex", self.auditory_cortex),
            ("somatosensory", self.somatosensory),
            ("inferotemporal", self.inferotemporal),
            ("entorhinal", self.entorhinal),
            ("nucleusAccumbens", self.nucleus_accumbens),
            ("anticipation", self.anticipation),
            ("orbitofrontal", self.orbitofrontal),
            ("library", self.library),
            ("appetite", self.appetite),
            ("conversation", self.conversation),
            ("credibility", self.credibility),
            ("will", self.will),
            ("certainty", self.certainty),
            ("speechActs", self.speech_acts),
            ("orthography", self.orthography),
            ("glia", self.glia),
            ("nervous", self.nervous),
            ("monitor", self.monitor),
            ("dynamics", self.dynamics),
            ("neurogenesis", self.neuro),
        ):
            if forgiving:
                with contextlib.suppress(Exception):
                    lobe.load(lobes.get(key))
            else:
                lobe.load(lobes.get(key))
        # وشهيّةٌ حُفظت قبل عهد الاستقلال كان «لا» فيها افتراضاً لا قراراً: يُرفَع. وما حُفظ بعده يبقى كما هو.
        # (والفصولُ بعد الشهيّة — المحادثةُ وصدقُ المصادر والإرادةُ واليقينُ ونوعُ الكلام والإملاءُ والدبقيّاتُ والجهازُ العصبي —
        # دماغٌ حُفظ قبل أيٍّ منها لا مفتاحَ له فيبقى على وليده.)
        saved_appetite = lobes.get("appetite")
        if isinstance(saved_appetite, dict) and saved_appetite.get(AUTONOMY_MARK) is not True:
            self.appetite.permit(True)
        # وبصمةُ الفجوات تسقط: المعرفةُ كلُّها تبدّلت الآن
        self._gaps_at = (-1, -1, -1, -1)
        # وما تعلّمه «اليوم» يُشتقّ بعد أن حُمِّلت ذكرياتُه: آخرُ `lessons_since_sleep` درساً حُفظ حقيقةً
        self._session_learned = self._derive_session_learned()
        # ودماغٌ حُفظ قبل أن تحمل الحقائقُ ذكرياتها (2026-10-16) يُربَط من ذكرياته الحاضرة مرّةً
        if not self.parietal.has_provenance:
            self._relink_episodes()
        # ودماغٌ حُفظ قبل رفّ الانتظار يُرحَّل مقروؤه الذي لم يصادفه مرّةً (المرحلة ٤)
        if not self.library.staging_known:
            self._stage_unencountered_reading()
        # ودماغٌ حُفظ قبل أن تتنبّأ الانتورينالية (المرحلة ٥) تُبنى أزواجُ كلماته وانتقالاتُ قصده من ذكرياته بترتيبها
        if not self.entorhinal.has_sequences:
            self.entorhinal.seed([(episode.tokens, episode.intent) for episode in self.hippocampus.all])
        # ودماغٌ حُفظ قبل الرقيب يُبذَر رقيبُه مرّةً من ذكرياته الحاضرة (2026-10-18)
        if not self.monitor.seeded:
            self._seed_monitor()

    def _promote_staged(self, tokens: Sequence[str]) -> int:
        """ما ينتظر في مكتبته عن موضوعٍ في هذا الكلام يدخل الجُداريَّ الآن «مقروءاً» — صادفه فوُحِّد. يعيد: كم دخل.

        والأولويةُ كما طلب صاحبُ المشروع: ما علّمه الأبُ أقوى (`READ_MARGIN` في `learn_fact`)، فمقروءٌ يخالفه يبقى تحته."""
        if not self.library.staged_count:
            return 0
        promoted = 0
        for token in tokens:
            key = self.parietal.key_of(token)
            for staged in self.library.take_staged(key) if key else ():
                relation: RelationKind = staged.relation if staged.relation in RELATION_KINDS else "جنس"  # type: ignore[assignment]
                self.lexicon.perceive(f"{staged.subject} {staged.object}", True)
                self.parietal.learn_fact(staged.subject, staged.object, self._ticks, READ_SOURCE, relation)
                if not self.parietal.holds(staged.subject, staged.object, relation, READ_SOURCE):
                    continue
                a, b = self.lexicon.id_of(staged.subject), self.lexicon.id_of(staged.object)
                if a >= 0 and b >= 0:
                    self.lexicon.embedding.associate(a, b, 0.03)
                if staged.source:
                    self.credibility.claimed(origin_of(staged.source), staged.subject)
                if staged.witnesses:
                    self.credibility.corroborated(staged.subject, staged.witnesses)
                promoted += 1
        return promoted

    def _met_in_conversation(self) -> set[str]:
        """مفاتيحُ كلِّ ما ورد في كلامٍ عند الحُصين — لفظاً أو طرفاً لدرس. هو معنى «صادفه في الحوار» في المرحلة ٤.

        ويُخبَّأ حتى يتغيّر الحُصين (عددُ ذكرياته وأوّلُها وآخرُها): قِيس على نسخة دماغ الأب (٤٧١ ذكرى) ٤٠ مث للمسح على
        الحاسوب، ويُنادى في كلّ لقمةِ رعيٍ (`absorb`/`learn`) — والحُصينُ يبلغ ٨١٩٢ والجوالُ أبطأ. لا يُعدَّل ما يعيده."""
        episodes = self.hippocampus.all
        stamp = (len(episodes), episodes[0].id if episodes else -1, episodes[-1].id if episodes else -1)
        if self._met_cache is not None and self._met_cache[0] == stamp:
            return self._met_cache[1]
        key = self.parietal.key_of
        met: set[str] = set()
        for episode in episodes:
            met.update(key(t) for t in episode.tokens)
            met.update(key(x) for x in (episode.subject, episode.object) if x)
        met.discard("")
        self._met_cache = (stamp, met)
        return met

    def encountered(self, word: str) -> bool:
        """أصادف هذا اللفظَ في حوار؟ — به يدخل ما وجده في رعيه معرفتَه مباشرةً، وإلا انتظر في مكتبته (`forage.keep`)."""
        key = self.parietal.key_of(word)
        return bool(key) and key in self._met_in_conversation()

    def _stage_unencountered_reading(self) -> int:
        """دماغٌ حُفظ قبل رفّ الانتظار: ما قرأه وحده ولم يصادفه في حوارٍ قطّ يُرفع عن الجُداري إلى المكتبة مرّةً. يعيد: كم.

        «صادفه» = ذكر الأبُ موضوعَه في كلامٍ عند الحُصين (لفظاً أو طرفاً)، أو أجازه بضغطة (شاهدُه الأب). وما بقي يبقى كما هو:
        لا تُمسّ حقيقةٌ علّمها الأب أو ورثها، ولا مقروءٌ تحت كلام الأب (يرحل وحده، ويبقى كلامُ الأب)."""
        met = self._met_in_conversation()
        moved = 0
        for record in list(self.parietal.memory_records()):
            for fact in (record.main, record.alt):
                if fact is None or fact.taught_by != READ_SOURCE or fact.subject in met:
                    continue
                witnesses = self.credibility.witnesses_of(fact.subject)
                if FATHER_WITNESS in witnesses:
                    continue
                source = self.credibility.source_of(fact.subject) or ""
                if self.parietal.retract(fact.subject, record.relation, fact.object):
                    self.library.stage(StagedFact(fact.subject, fact.object, record.relation, source, witnesses, 0.0))
                    moved += 1
        self.library.mark_staging_known()
        return moved

    def _relink_episodes(self) -> int:
        """كلُّ ذكرى درسٍ في الحُصين تُربط بالحقيقة التي بالطرفين نفسيهما إن كانت قائمة. يعيد: كم ربط.

        قراءةٌ من الحُصين لا كتابةٌ فيه، ولا تُرفع ثقةٌ ولا يُغيَّر مصدر — يُعرَف من أين جاءت الحقيقة فقط."""
        linked = 0
        for episode in self.hippocampus.all:
            if episode.subject and episode.object and episode.relation:
                linked += self.parietal.link_episode(
                    episode.subject, episode.relation, episode.object, episode.id, slept=episode.replays > 0
                )
        return linked

    def _read_recent_topics(self, raw: Any) -> list[_RecentTopic]:
        """مواضيعُ الحوار من اللقطة، إن كان آخرُ لقاءٍ **قريباً** وكان المحفوظُ سليماً — وإلا فارغة.

        قرارُ ما يُحفَظ من الحال العابرة (بنداً بنداً، وما لم يُحفَظ فلعلّةٍ):
          • **مواضيعُ الحوار** تُحفَظ: تعود عليها الضمائرُ والمحمولُ المحذوف، والأبُ يُكمل بعد أن يقتل الجوالُ
            العمليةَ. لكن **عمراً محدوداً** (`RECENT_TOPICS_TTL_MS`): «هي» بعد يومٍ كاملٍ لا تعود على قطّةِ الأمس.
          • **درسُ الجلسة** يُشتقّ ولا يُخزَّن (`_derive_session_learned`).
          • **الحكمُ المعلَّق** (`_pending`) عابر: متجهاتٌ كبيرة وسياقُ نبضةٍ لن تتكرّر، وأبٌ يمدح بعد إعادة
            الفتح يمرّ كلامُه حديثاً عادياً لا حكماً على شيءٍ غاب.
          • **`_wonder` و`_looked_up` و`_verified`**: منعُ تكرار الشبكة داخل الجلسة، ولا ضرر أن يُعاد الطلبُ بعد
            إغلاق التطبيق. **و`_lesson`**: حالُ نبضةٍ واحدة. **و`_last_*` الحسّية**: عمرُها خمسُ ثوانٍ (`FRESH_MS`).
        """
        age = _wall_ms() - self._last_seen_at
        if self._last_seen_at <= 0 or not 0 <= age <= RECENT_TOPICS_TTL_MS or not isinstance(raw, list):
            return []
        kept: list[_RecentTopic] = []
        for item in raw[-6:]:
            if not isinstance(item, dict):
                continue
            stem, gender, number = item.get("stem"), item.get("gender"), item.get("number", "مفرد")
            if (
                isinstance(stem, str)
                and stem
                and gender in ("مذكر", "مؤنث", "مجهول")
                and number in ("مفرد", "مثنى", "جمع", "مجهول")
            ):
                kept.append(_RecentTopic(stem, gender, number))
        return kept

    def _derive_session_learned(self) -> list[str]:
        """موضوعاتُ ما تعلّمه منذ آخر نومة، بترتيبها — من ذكرياته لا من حقلٍ مخزَّن.

        `_lessons_since_sleep` محفوظٌ أصلاً: حدُّ ما يُقرأ من آخر ذكرياتِ الدروس. (يعدّ دروسَ الترتيب والنفي ولا
        ذكرى لها، فالحدُّ أعلى من المشتقّ لا أقلّ — وهذا اتجاهٌ آمن: لا يدّعي دروساً لم تكن.)
        """
        wanted = max(0, self._lessons_since_sleep)
        if wanted == 0:
            return []
        subjects: list[str] = []
        for episode in reversed(self.hippocampus.all):
            if len(subjects) >= wanted:
                break
            if episode.subject and episode.relation and episode.subject not in subjects:
                subjects.append(episode.subject)
        subjects.reverse()
        return subjects

    async def save(self) -> None:
        # ورعيُ المنهج يُؤجّل الكتابة (`deferred_saves`): كلُّ حفظٍ يكتب الدماغَ **كلَّه**، وقِيس أن الموضوع الواحد يُطلق نحو سبع كتاباتٍ
        # (learn/absorb/shelve/keep/graze) — فمع ٩٣٨٦ موضوعاً وحجمٍ يبلغ ٧ ميغابايت تصير عشراتِ الغيغابايتات على ذاكرة الجوال.
        if self._defer_saves:
            self._dirty = True
            return
        # محفِّزٌ صلب للدبقيّات: وزنٌ غيرُ منتهٍ في شبكةٍ بعد خطوة تعلّم — يُعلَّم هنا ويُراجَع في أول فرصة (الفحصُ رخيص:
        # الطبقاتُ الكثيفة وحدها، لا صفوفُ المعجم)
        if quick_weight_check(self.lobe_table()):
            self.glia.pending.add("وزنٌ معطوب")
        try:
            await self._storage.write(
                STORAGE_KEY, json.dumps(self._snapshot(), ensure_ascii=False)
            )
            self._dirty = False
            self._last_write = time.monotonic()
        except Exception:
            # فشل الحفظ لا يجوز أن يُسقط الجلسة: يبقى زبير حاضراً في الذاكرة،
            # وأسوأ ما يحدث أن ينسى بعد الإغلاق. التطبيق يُنبّه الأب.
            return

    @contextlib.asynccontextmanager
    async def deferred_saves(self) -> AsyncIterator[None]:
        """أثناءه لا يُكتَب الدماغُ على القرص (يُعلَّم «متّسخاً» فقط) — للرعي الطويل وحده، **تحت قفل الخادم** فلا يبتلع حفظَ أبيه.

        وتُكتَب الحالةُ بعده بـ`flush` (كلَّ `FLUSH_EVERY_S` ثانيةً) وعند التوقّف. فإن قُتلت العمليةُ بين ذلك ضاع ما رُعي في آخر
        نافذةٍ فقط (لا دروسُ أبيه: `save()` منها تكتب فوراً وتكتب معها كلَّ ما تأجّل).
        """
        self._defer_saves = True
        try:
            yield
        finally:
            self._defer_saves = False

    async def flush(self, *, every_s: float = 0.0) -> bool:
        """يكتب ما تأجّل إن مضى `every_s` على آخر كتابة — وإلا لا شيء. يعيد: أكُتب؟"""
        if not self._dirty or time.monotonic() - self._last_write < every_s:
            return False
        await self.save()
        return not self._dirty

    async def _load(self) -> None:
        """يستعيد الدماغ المحفوظ، أو يبدأ من الميلاد إن لم يُقرأ — **ولا يُكتب فوق ما لم يُقرأ**.

        دماغٌ تالف أو من إصدارٍ أحدث (تثبيتٌ أقدم فوق أحدث) كان يُترَك فيُستبدَل به وليدٌ يُكتب فوقه في أول حفظ: دماغُ
        الأب كلُّه يُمحى بلا كلمة. فيُنسَخ نصُّه كما هو إلى `UNREADABLE_KEY` قبل أن يُمَسّ، ويُعرَض للاسترجاع.
        """
        try:
            raw = await self._storage.read(STORAGE_KEY)
        except Exception:
            return
        if not raw:
            return
        try:
            restored = self._restore(json.loads(raw))
        except Exception:
            restored = False
        if not restored:
            # الأوّلُ يُحفَظ لا الأحدث: إن تكرّر العطب فالأقدمُ هو الأرجح أن يكون دماغَه الحقيقي
            with contextlib.suppress(Exception):
                if not await self._storage.read(UNREADABLE_KEY):
                    await self._storage.write(UNREADABLE_KEY, raw)

    def serialize(self) -> str:
        """نسخة احتياطية كاملة لدماغه — ذاكرة الجهاز تُمحى وزبير الوحيد لا نسخة له."""
        return json.dumps(self._snapshot(), ensure_ascii=False)

    async def adopt(self, raw: str) -> None:
        # لا يُحفَظ فوق المخزون إلا بعد أن يُطبَّق فعلاً: نسخةٌ من إصدارٍ مختلف أو
        # ملفٌّ مبتور كانا يمرّان بصمت، فيظنّ الأب استعادته تمّت وقد لا يحتفظ
        # بنسخته الحقيقية.
        if not self._restore(json.loads(raw)):
            raise ValueError("نسخةٌ لا تصلح: إصدارها لا يطابق دماغ زبير الحالي، أو الملف ناقص")
        # وحالُ الجلسة لا تعبر إلى الدماغ المسترجَع: كان «أحسنت» بعد الاسترجاع يُلحَق بجوابٍ من الدماغ الذي غاب
        # (`_pending`) فيكتب حقيقتَه في المسترجَع بلسان أبيه — والحوارُ نفسُه يُمسَح من الشاشة.
        self._pending = None
        self._lesson = None
        self._wonder = None
        self._looked_up = []
        self._verified = []
        self._last_vision = self._last_hearing = self._last_body = None
        await self.save()
