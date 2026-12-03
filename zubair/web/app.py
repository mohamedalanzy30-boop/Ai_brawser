"""————— تطبيق زبير —————

هذه الطبقة لا تحتوي ذكاءً: كل التفكير في `zubair/brain`. وظيفتها أن تنقل كلامك
إلى دماغه وحكمك إلى فصوصه، وأن تُظهر لك حاله بصدق — بما فيه ما لا يسرّ: إن هبطت
نسبة إصابته قالت ذلك، وإن كان يفكّر على المعالج العادي لا العصبي قالته.

ولماذا خادمٌ لا نافذةُ سطح مكتب: لأن الدماغ يعمل داخل تطبيق أندرويد على الجوال،
والواجهة تُعرَض في `WebView` عليه. فالخادم والواجهة في العملية نفسها، ولا يخرج من
الجهاز حرفٌ واحد — `127.0.0.1` وحدها.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import json
import math
import os
import secrets
import time
import zlib
from collections.abc import Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np

# ————— Starlette لا FastAPI، وهذا قرارُ عتادٍ لا ذوق —————
#
# FastAPI تجرّ pydantic، وpydantic تجرّ `pydantic-core` — وهو امتدادٌ مكتوبٌ
# بـRust. ولا عجلةَ له لأندرويد في مستودع Chaquopy، ولا يُبنى من المصدر إلا
# بسلسلة أدوات Rust كاملة. فسقط بناءُ التطبيق عليه بعد أن مرّت numpy.
#
# وFastAPI مبنيّةٌ على Starlette أصلاً، وكلُّ ما كنّا نستعمله منها إعادةُ تصدير:
# الاستجابات، والملفات الساكنة، والقوالب. والذي فُقد شيءٌ واحد — حقنُ `Form(...)`
# في توقيع الدالة — ويُستعاض عنه بقراءة `await request.form()`.
#
# وما فُقد معه: التحقّق التلقائي من الأنواع وصفحةُ التوثيق. وكلاهما لا معنى له
# في خادمٍ محلّيٍّ يخدم مستعملاً واحداً هو صاحبُ الجهاز.
from starlette.applications import Starlette
from starlette.datastructures import UploadFile
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from starlette.types import ASGIApp, Receive, Scope, Send

from ..brain.brain import HERITAGE_BACKUP_KEY, UNREADABLE_KEY, SelfSearch, WebReport, Zubair, _wall_ms
from ..brain.core import sources, voice
from ..brain.core.crawl import DEFAULT_SEEDS
from ..brain.core.crawl import crawl as crawl_sites
from ..brain.core.credibility import FATHER_WITNESS
from ..brain.core.environment import (
    LIFE_SETTINGS_KEY,
    MAINTENANCE_SLEEP_GAP_S,
    MAINTENANCE_SLEEP_LESSONS,
    Environment,
    LifeSettings,
    Policy,
    policy_for,
    read_environment,
    sleep_cycles,
)
from ..brain.core.eyes import ArticleEyes, Picture, frame_from_rgba
from ..brain.core.forage import MIN_HUNGER, ROUNDS, GrazeReport, graze, keep
from ..brain.core.glia import GLIA_BEFORE_KEY, GLIA_LKG_KEY, GliaReport
from ..brain.core.growth import WINDOW, summarize
from ..brain.core.hunger import CORPUS_TOPIC, Gap, counted
from ..brain.core.library import Article
from ..brain.core.neurogenesis import table as neuro_table
from ..brain.core.nightlog import LIFE_LOG_KEY, NightLog, pulse_of
from ..brain.core.pdf import PageImage, PdfText
from ..brain.core.persist import DescribedStorage, device_storage, quota_hint
from ..brain.core.reading import ReadFact, ReadingReport
from ..brain.core.scan import PageReading
from ..brain.core.senses import SENSE_DIMS
from ..brain.core.speech_act import Correction, SpeechAct
from ..brain.core.types import Feedback, OutputKind, TraceStep
from ..brain.core.voice import Draft, Spoken
from ..brain.core.will import ALONE, LULL_S, NEAR, REVIEW, SLEEP_ACT, STUDY, TALKING, Deed, LifeEvent
from ..brain.nervous import catalogue as nerve_catalogue
from .faces import face, heat

HERE = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=str(HERE / "templates"))

# وجوه المشاعر تُحسَب في بايثون وتُنادى من القالب — انظر `faces.py`
TEMPLATES.env.globals["face"] = face
TEMPLATES.env.globals["heat"] = heat


def _assets_version() -> str:
    """بصمةُ الورقة والمنطق: أحدثُ تعديلٍ في `static/`، يُلحَق برابطيهما.

    وبغيرها يبقى المتصفّح على نسخةٍ قديمة من التنسيق ولا يعلم أنها قديمة:
    الخادم يُرسل `ETag` ولا يُرسل `Cache-Control`، فيقدّر المتصفّح الصلاحية
    تقديراً ولا يسأل. وقد وقع هذا فعلاً وقتَ تبديل التصميم — صفحةٌ جديدة
    بورقةٍ قديمة. وعلى الجوال أسوأ: `WebView` بعد تحديث التطبيق يعرض تصميماً
    لم يعد في الشيفرة.

    وتُحسَب مع كل صفحةٍ لا مرّةً عند الإقلاع: ستُّ نداءات `stat` لا تُقاس إلى
    جانب بناء اللوحات، والمقابل أن تعديل ملفٍّ ساكن يظهر بلا إعادة تشغيل.
    """
    files = (HERE / "static").glob("*.*")
    return format(max((f.stat().st_mtime_ns for f in files), default=0), "x")

TABS: tuple[tuple[str, str], ...] = (
    ("chat", "الحوار"),
    ("read", "يقرأ"),
    # وهذا التبويب وحده يقول ما يريده **هو**: البقيّة تنتظر من الأب كلاماً أو
    # نصّاً أو حكماً، وهذا يعرض فجواته وما رجع به حين ذهب يسأل وحده.
    ("hunger", "جوعه"),
    ("growth", "نموّه"),
    ("brain", "دماغه"),
)

#: سطرٌ تحت اسمه في الترويسة يقول ما هذا التبويب — يتبدّل بتبدّله. وهو هنا لا
#: في جافاسكربت: القاعدة في هذا المشروع أن ما يُعرَض يُكتب في بايثون مرّةً
#: واحدة، وapp.js ينقله كما ينقل اللوحة نفسها ولا يحمل نسخةً ثانية منه.
TAB_TAGLINES: dict[str, str] = {
    "chat": "علّمه بلسانك، وصحّح له",
    "read": "يقرأ لك، ولا يحفظ بلا إذنك",
    "hunger": "ما يريد هو أن يعرفه",
    "growth": "أرقامٌ تُصدَّق، لا وعود",
    "brain": "أربعةٌ وعشرون فصّاً، لكلٍّ وظيفة",
}

#: أيقونةُ كلّ تبويب، مرسومةً لا محمَّلة: لا خطَّ أيقوناتٍ يُجلَب من شبكةٍ لا
#: توجد على الجوال أصلاً، ولا صورةً تُطلَب طلباً ثانياً. وهي هنا لا في القالب
#: لأن `TABS` هنا — فالمفاتيح لا تفترق عن أسمائها.
TAB_ICONS: dict[str, str] = {
    "chat": '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M20 11.6a7.6 7.6 0 0 1-7.6 7.6H8l-4 2.9v-4.3a7.6 7.6 0 0 1 8.4-13'
    'A7.6 7.6 0 0 1 20 11.6Z"/></svg>',
    "read": '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M12 6.6C10.4 5 8.4 4.5 4.8 4.5v13c3.6 0 5.6.5 7.2 2 1.6-1.5 3.6-2 7.2-2'
    'v-13c-3.6 0-5.6.5-7.2 2Z"/><path d="M12 6.6v12.9"/></svg>',
    # شعلةٌ لا وعاءٌ فارغ: الجوع هنا لا يُطفَأ بالأكل بل يشتعل به — كلّما تعلّم
    # أكثر انفتحت فجواتٌ أكثر. انظر `core/hunger.py`.
    "hunger": '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M12 3.2c3.3 3.2 5 5.9 5 8.5a5 5 0 0 1-10 0c0-1.9.9-3.5 2.4-4.9 0 1.5.6 2.5 1.5 2.9'
    '.5-2.3.8-4.4 1.1-6.5Z"/>'
    '<path d="M12 20.8a2.4 2.4 0 0 0 2.4-2.4c0-1.2-.8-2.2-2.4-3.7-1.6 1.5-2.4 2.5-2.4 3.7'
    'a2.4 2.4 0 0 0 2.4 2.4Z"/></svg>',
    "growth": '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M12 21v-7.5"/><path d="M12 13.5c0-3.3 2.2-5.4 6-5.4 0 3.3-2.2 5.4-6 5.4Z"/>'
    '<path d="M12 15.6c0-3-2-4.9-5.4-4.9 0 3 2 4.9 5.4 4.9Z"/></svg>',
    "brain": '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M9.4 4.2A2.9 2.9 0 0 0 6.5 7a2.9 2.9 0 0 0-1.4 5.4A2.9 2.9 0 0 0 7.4 17.6'
    'a2.9 2.9 0 0 0 4.6 1.2V5.5a2.9 2.9 0 0 0-2.6-1.3Z"/>'
    '<path d="M14.6 4.2A2.9 2.9 0 0 1 17.5 7a2.9 2.9 0 0 1 1.4 5.4 2.9 2.9 0 0 1-2.3 5.2'
    'a2.9 2.9 0 0 1-4.6 1.2"/></svg>',
}

#: أيقونةُ كلّ فصٍّ في تبويب «دماغه»، على وظيفته الحقيقية المكتوبة في `role`
#: — لا زينة عشوائية. والمفتاح `lobe.name` نفسه المعرَّف في كل فصّ (`brain.py`
#: `LobeInfo`)، فمن أُضيف فصٌّ جديد ولم يُذكر هنا يخرج بعلامة استفهام ظاهرة
#: (انظر `UNKNOWN` في `faces.py`) لا أيقونةً باهتة تُخفي النقص.
LOBE_ICONS: dict[str, str] = {
    "brainstem": "💓",
    "lexicon": "🔤",
    "thalamus": "📡",
    "temporal": "🎯",
    "hippocampus": "💾",
    "entorhinal": "🚪",
    "parietal": "🧩",
    "amygdala": "🏷️",
    "hypothalamus": "🌡️",
    "insula": "🪞",
    "cingulate": "🚧",
    "emotion": "❤️",
    "basalGanglia": "🕹️",
    "nucleusAccumbens": "✨",
    "anticipation": "🔮",
    "prefrontal": "🎓",
    "orbitofrontal": "📊",
    "cerebellum": "🛠️",
    "broca": "🗣️",
    "visualCortex": "👁️",
    "auditoryCortex": "👂",
    "somatosensory": "✋",
    "inferotemporal": "🆔",
    "syntax": "📐",
}
LOBE_ICON_UNKNOWN = "❔"

KIND_AR: dict[str, str] = {
    "answer": "جواب",
    "question": "سؤال",
    "admission": "إقرار بجهل",
    "acknowledge": "إقرار بالتلقّي",
    "greeting": "تحية",
    "initiative": "بادر بها",
}

#: رتبةُ ما قاله بعبارةٍ يقرؤها الأب — لا رقماً لا يعني شيئاً.
RANK_AR: dict[str, str] = {"يقين": "يجزم", "راجح": "يظنّ", "ضعيف": "ضعيف"}

UNIT_AR: dict[str, str] = {
    "npu": "المعالج العصبي",
    "gpu": "الرسوميات",
    "cpu": "المعالج",
    "none": "—",
}

#: ————— سؤالٌ أم أمرٌ أم غيرُهما: يعرفه بنفسه (2026-09-25) —————
#:
#: كانت هنا ثلاثةُ أنماطٍ ثابتة («ابحث عن…»، «نام»، «كلّم نفسك») تُقرأ أمراً إن طابقت الرسالةُ كلُّها. وطلبُ صاحب المشروع:
#: «لحاله يعرف سؤال عن تنفيذ عن غيره». فصار القرارُ شبكةً في دماغه (`Zubair.speech_act`، `core/speech_act.py`) تولد تحسب
#: ما كانت تحسبه الأنماطُ («الولد نام» و«نام الولد» و«تنام؟» ليست أمراً)، وتزيد عليها الطلبَ غيرَ المباشر وطلبَ المعلومة
#: والأمرَ الذي لا يقدر عليه — وتتعلّم من تصحيح أبيه («هذا سؤال»، «هذا أمر»، «قصدي ابحث عن…»). والتنفيذُ هنا: الواجهةُ
#: تملك البحثَ والتبويبَ ومهمّةَ الخلفية، والدماغُ يملك النومَ وحوارَه الداخلي.

#: ما يقدر عليه إن أُمر — يقوله حين يُؤمر بما لا يقدر عليه
CAN_DO = "أقدر أن أبحث عن شيء، وأن أنام، وأن أكلّم نفسي، وأن أتعلّم وحدي، وأن أتوقّف، وأن أقول ما تطلبه"
#: وبلسان من يكلّمه بالعامية (`Broca.speaks_shami`) — كانت الرسالةُ فصيحةً دائماً ولو كلّمه بالشامية (قِيس 2026-10-25)
CAN_DO_SHAMI = "بقدر دوّر على شي، وأنام، وأكلّم حالي، وأتعلّم لحالي، وأوقّف، وأقول اللي بتطلبه"


@dataclass(slots=True)
class Turn:
    """دورٌ واحد كما يُعرَض — لا كما يُحسَب."""

    role: Literal["father", "child"]
    text: str
    kind: OutputKind | None = None
    rank: str | None = None
    trace: tuple[TraceStep, ...] = ()
    verdict: Literal["praise", "correct"] | None = None
    learned: list[str] = field(default_factory=list)
    #: ما قرّره دماغُه قبل أن يصوغه لسانُه (`core/voice.py`) — وبه يتعلّم لسانُه من مدح أبيه. `None` إن قاله بروكا
    voiced: Draft | None = None
    #: نبضةُ الجواب المعلَّق الذي أنشأه هذا الدور (`Zubair.pending_tick`) — به يقع وسمُ الحكم على فقاعته هو. `None` لكلّ
    #: دورٍ لا يُحكَم عليه (مبادرة، مراجعةُ درس، ردُّ أمر)
    tick: int | None = None

    def __post_init__(self) -> None:
        # ما يقوله يُكتَب بعادة محدِّثه في الكتابة (بلا همزةٍ لمن لا يكتبها — `core/orthography.py`): هنا لا في كل
        # موضعٍ يُلحِق دوراً منه، فلا يفوت دورٌ
        child = getattr(STATE, "child", None)  # والاختباراتُ قد تضع مكانَ الحال حالاً مصطنعة بلا دماغ
        if self.role == "child" and child is not None:
            self.text = child.write(self.text)


@dataclass(slots=True)
class ReadingSession:
    """حال شاشة القراءة: يقرأ، فيعرض، فتُجيز."""

    stage: Literal["idle", "review", "saved"] = "idle"
    report: ReadingReport | None = None
    facts: list[ReadFact] = field(default_factory=list)
    source: str | None = None
    warning: str | None = None
    note: str | None = None
    query: str = ""
    #: المقالةُ المعروضة الآن، تنتظر إذنَ الأب لتدخل مكتبته
    pending: Article | None = None
    #: رابطُ صورة المقالة، واسمُ ما فيها — وهو عنوان المقالة نفسه
    image: str | None = None
    image_name: str = ""
    #: الصورةُ بعد جلبها: تُحفَظ هنا فلا تُجلَب مرّتين لو أعادت الصفحةُ طلبها
    picture: Picture | None = None
    #: ما قاله دماغُه بعد أن نظر — يُعرَض تحت الصورة بلا تجميل
    saw: str | None = None
    #: ملفٌّ ممسوح يقرؤه بعينه: صورُ صفحاته، وما قرأه من كل صفحةٍ حتى الآن
    #: (`None` لصفحةٍ لم تُقرأ بعد)، واسمُ الملف كما رُفع
    pages: list[PageImage] = field(default_factory=list)
    page_readings: list[PageReading | None] = field(default_factory=list)
    file_label: str = ""
    #: نصُّ الملف المضمَّن إن وُجد — يُرجَع إليه إن لم تقرأ العينُ شيئاً ذا قيمة
    text_layer: PdfText | None = None
    #: رمزُ الملفّ الممسوح الذي يُقرأ الآن: يُعطى للصفحة مع عدد صفحاته، وتردّه مع كلّ صفحةٍ تطلبها أو ترسلها. فصفحةٌ من
    #: ملفٍّ سبقه (أُرفق ملفٌّ ثانٍ والأولُ ما زال يُقرأ) لا تُخدَم ولا تُقرأ في مكان صفحةٍ من الجديد — انظر `scan_read`
    scan_token: str = ""

    def reset(self) -> None:
        self.pages = []
        self.page_readings = []
        self.file_label = ""
        self.text_layer = None
        self.scan_token = ""
        self.stage = "idle"
        self.report = None
        self.facts = []
        self.source = None
        self.warning = None
        self.note = None
        self.pending = None
        self.image = None
        self.image_name = ""
        self.picture = None
        self.saw = None


@dataclass(slots=True)
class DeepProgress:
    """حالُ «يذهب بعيداً» — حالُ شاشةٍ كسائر ما في `Session`، لا شيء منها يُحفَظ.

    وما دخل معرفته فعلاً محفوظٌ في `Appetite.eaten` كعادته؛ هذه فقط ما يُعرَض
    وهي جارية أو بعد أن توقّفت.
    """

    running: bool = False
    rounds: int = 0
    kept: int = 0
    last_said: str = ""
    stopped_reason: str = ""
    #: «deep» (يذهب بعيداً: ويكيبيديا أو مدوّنتها المحلية، بوتيرةٍ مهذَّبة) أو «study» (تعلّم: المدوّنة المحلية بوتيرةٍ
    #: سريعة وبسقفٍ يحدّه) — انظر `_deep_forage`
    mode: str = ""


@dataclass(slots=True)
class Session:
    """حالُ الشاشة، لا حالُ الدماغ. الدماغ يحفظ نفسه، وهذه تُنسى بإغلاق الخادم."""

    turns: list[Turn] = field(default_factory=list)
    last_sleep: str | None = None
    reading: ReadingSession = field(default_factory=ReadingSession)
    #: ما وجده بنفسه عن كلمةٍ جهلها، ينتظر إذنك ليدخل معرفته. ويذهب مع الجلسة
    #: إن لم تأذن: ما لم يُحفَظ لا يبقى.
    lookup: SelfSearch | None = None
    #: حصيلةُ آخر رعية — ما ذهب إليه وحده وما رجع به. وهي حالُ شاشةٍ لا حالُ
    #: دماغ: ما حُفظ منها في الجُداري، وما لم يُحفَظ يذهب مع الجلسة.
    grazed: GrazeReport | None = None
    #: تقدّمُ «يذهب بعيداً» — انظر `DeepProgress`.
    deep: DeepProgress = field(default_factory=DeepProgress)


class App:
    """ما يملكه الخادم: طفلٌ واحد، وحالُ شاشته، وقفلٌ يمنع تداخل النبضات."""

    __slots__ = (
        "child",
        "deep_auto",
        "deep_task",
        "environment",
        "grazing",
        "last_pulse_at",
        "lock",
        "maintenance_slept_at",
        "nightlog",
        "policy",
        "seen_at",
        "session",
        "settings",
        "storage",
        "touched_at",
        "voice_off",
        "wake",
    )

    def __init__(self) -> None:
        self.child: Zubair | None = None
        self.storage: DescribedStorage | None = None
        self.session = Session()
        # نبضتان متداخلتان تكتبان في الفصوص نفسها: القفل يجعل الدماغ يفكّر في
        # شيءٍ واحد كل مرة، كما هو في الأصل — نافذةٌ واحدة ونبضةٌ واحدة.
        self.lock = asyncio.Lock()
        #: مهمّةُ الرعي التلقائي — تعمل ما دام التطبيق مفتوحاً وتُلغى بإغلاقه
        self.grazing: asyncio.Task[None] | None = None
        #: مهمّةُ «يذهب بعيداً» — يبدأها الأب بضغطة ويُلغيها بضغطة «كفى»، بخلاف
        #: `grazing` التي تعمل صامتةً طول عمر التطبيق
        self.deep_task: asyncio.Task[None] | None = None
        #: متى آخر طلبٍ من الأب. وبها وحدها يعرف الرعيُ التلقائي أن يبتعد:
        #: أبٌ يكتب الآن لا يُحبَس اثنتي عشرة ثانيةً خلف طلبٍ على الشبكة.
        self.touched_at = 0.0
        #: متى آخرُ مرّةٍ نظرت الشاشةُ إليه (`/api/life`) — بها يعرف أن محدِّثه «معه» وإن سكت
        self.seen_at = -math.inf
        #: أطفأ الأبُ لسانَه؟ فيقول ما كتبه بروكا كما هو ولو كان النموذجُ جاهزاً (`VOICE_OFF_KEY`)
        self.voice_off = False
        # ————— حياتُه على الجوال (2026-10-01): بيئتُه وسياستُها واختياراتُ الأب —————
        #: ما اختاره الأب في بطاقة «حياته على جوّالك» — يُقرأ من التخزين عند الإقلاع (`LIFE_SETTINGS_KEY`)
        self.settings = LifeSettings()
        #: حالُ الجهاز كما قرأه الجسر في آخر نبضة (`DeviceState.kt`)، وافتراضيٌّ آمن خارج الجوال
        self.environment = Environment.unknown()
        #: وما تُجيزه الآن — تُحسَب كلَّ نبضة
        self.policy = Policy.permissive()
        #: «يذهب بعيداً» الجاري بدأته نافذةُ الصيانة لا الأب: يُوقَف وحده حين تُغلَق النافذة، بخلاف ما بدأه الأب
        self.deep_auto = False
        #: آخرُ نبضةِ حياة (ساعةُ الجدار) — تُعرَض في البطاقة
        self.last_pulse_at = 0.0
        #: آخرُ نومةٍ في نافذة الصيانة (ساعةٌ رتيبة)
        self.maintenance_slept_at = -math.inf
        #: يوقظه الجسرُ قبل أوان النبضة (شاحنٌ وُصل، شاشةٌ انطفأت — `android_boot.poke`)
        self.wake = asyncio.Event()
        #: سجلُّ لياليه: صفٌّ كلَّ نبضة، ومنه الليالي بأرقامها (`core/nightlog.py`، البند ٣٫١٠)
        self.nightlog = NightLog()

    def require(self) -> Zubair:
        if self.child is None:
            raise RuntimeError("لم يستيقظ زبير بعد")
        return self.child

    def touch(self) -> None:
        self.touched_at = time.monotonic()

    @property
    def idle_seconds(self) -> float:
        return time.monotonic() - self.touched_at


STATE = App()


# ————— النموّ التلقائي: يرعى حين لا تكون معه —————
#
# وثلاثةُ شروطٍ تحكمه، وكلُّها تحمي شيئاً بعينه:
#
#  ١) **إذنُ الأب مرفوع** — وإلّا لم يخرج أصلاً. وهو الشرط الذي يُبقي عهد هذا
#     الدماغ قائماً: لا يدخل معرفتَه شيءٌ لم يأذن به أبوه.
#  ٢) **والأبُ غير حاضر** — دقيقتان بلا طلبٍ منه. فطلبٌ على الشبكة مهلتُه اثنتا
#     عشرة ثانية يمسك القفل، ولو جرى والأب يكتب لانتظر جوابَ ابنه خلفه.
#  ٣) **وهو جائع** — دون العتبة لا يُرسَل طلبٌ أصلاً، فبطاريةُ الجوال تُحسب.
#
# وموضوعٌ واحدٌ في المرّة: رعيةٌ من ثلاثةٍ تمسك القفل نصف دقيقة.

#: كم يسكت الأب حتى يُعدّ غائباً فيرعى ابنُه
IDLE_SECONDS = 120.0


#: ————— يأمر نفسه: دفعةٌ من الجولات حين تكون المدوّنةُ المحلية موضوعة (2026-09-20، بطلب الأب: «يدرّب ويأمر نفسه بنفسه») —————
#:
#: كان يرعى **موضوعاً واحداً كلَّ نصف ساعة** — لأن كلَّ موضوعٍ طلبٌ على الشبكة بمهلة اثنتي عشرة ثانية وبطاريةٌ تُحسَب. ومع المدوّنة
#: المحلية الموضوعة على الجهاز لا شبكةَ ولا مهلة: فيرعى **اثنتي عشرة جولةً** كلَّ عشر دقائق ما دام جائعاً وأبوه غائباً، ويقف من نفسه
#: حين يعود الأب أو يشبع أو يُسحَب الإذن. وهو الجوعُ نفسُه يقوده (`gaps_of`، ومنه ما يصادفه وهو يقرأ: `hunger.SEEN_PER_BITE`)
#: لا أمرُ أبيه — فهذا هو الفرق بين «يذهب بعيداً» (بأمرٍ منه) وهذا. و`judge=False` كما في «يذهب بعيداً»: مكافأةُ كلّ لقمةٍ تُزيح سياسةَ
#: العقد القاعدية (قِيس)، فلا تدريبَ أوزانٍ بلا أب — وتبقى المعرفةُ وحدَها.
SELF_STUDY_ROUNDS = 12
SELF_STUDY_PAUSE_MS = 100.0


#: ————— منهجُ المدوّنة: ما يتعلّمه حين لا تبقى له فجوة (2026-09-21، بطلب الأب: «احذف نظام الشبع وخلّه يتعلّم أكثر») —————
#:
#: قِيس على جواله: بعد نحو ٥٥ جولةً وقف بـ«شبع» وقد حفظ حقيقةً واحدة — لا لأن المدوّنة فرغت بل لأن **فجواتِه** فرغت: الباقي منها ٢٨ لفظاً
#: كلُّها من كلام أبيه («لقد، لكل، هذه، زبير…») لا مواضيع. فحُذف حدُّ الشبع (`DEEP_DRY_LIMIT`)، وصار له **منهجٌ من الفهرس نفسه** يرعى منه
#: حين لا فجوةَ تقوده: مواضيعُه البارزةُ (`local_corpus.notable_topics`، نحو ٩٦٠٠ بالأطول مقالةً أولاً) يتخطّى منها ما يعرفه وما خاب فيه.
#: ولا يبدأ إلا بمدوّنةٍ محلية موضوعة (بلاها لا منهجَ: الشبكةُ تُجامَل ولا يُدار عليها حلقةٌ بلا نهاية). والمقروءُ منها كلُّه «المقروء» بظنّه.
CORPUS_BATCH = 3
CORPUS_ROUND_PAUSE_MS = 1_000.0
#: ولا يُكتَب الدماغُ أكثرَ من مرّةٍ كلَّ نصف دقيقةٍ أثناء المنهج: من قُتلت عمليتُه ضاع أقلُّ من ثلاثين ثانيةً من الرعي — ودروسُ الأب لا تتأخّر
CORPUS_FLUSH_S = 30.0

_CORPUS_CURRICULUM: list[tuple[str, str]] | None = None
_CORPUS_CURSOR = 0


def _reset_curriculum() -> None:
    """للاختبارات: يُنسى المنهجُ المخبَّأ ومؤشّرُه."""
    global _CORPUS_CURRICULUM, _CORPUS_CURSOR
    _CORPUS_CURRICULUM, _CORPUS_CURSOR = None, 0


async def _corpus_gaps(child: Zubair, count: int) -> list[Gap]:
    """أقربُ `count` موضوعاً من المنهج لم يعرفه ولم يخب فيه — أو قائمةٌ فارغة إن فرغ المنهجُ أو غابت المدوّنة.

    والمسحُ الأولُ (ثوانٍ على الجوال) يجري في خيطٍ لا يحجز الحلقة، ويُخبَّأ في الذاكرة. والمؤشّرُ يتقدّم ولا يرجع: ما فاته لا يُعاد
    في هذه الجلسة، وما خاب فيه يُنسى بـ`REMEMBERED` فيُعاد بعد إعادة التشغيل لا قبلها.
    """
    global _CORPUS_CURRICULUM, _CORPUS_CURSOR
    from ..brain.core import local_corpus

    path = local_corpus.db_path()
    if path is None or not local_corpus.available():
        return []
    if _CORPUS_CURRICULUM is None:
        _CORPUS_CURRICULUM = await asyncio.to_thread(local_corpus.notable_topics, path)
    found: list[Gap] = []
    while len(_CORPUS_CURRICULUM) > _CORPUS_CURSOR and len(found) < count:
        key, title = _CORPUS_CURRICULUM[_CORPUS_CURSOR]
        _CORPUS_CURSOR += 1
        if child.appetite.knows_of(key) or child.parietal.lookup_all(key):
            continue
        found.append(Gap(word=key, shown=title, why=CORPUS_TOPIC, weight=0.3))
    return found


async def _study_round(child: Zubair, *, local: bool, judge: bool = False) -> GrazeReport:
    """جولةٌ واحدة: فجوتُه الأشدّ، وإلا موضوعُ المنهج إن كانت المدوّنةُ موضوعة. والقفلُ يُمسَك لكل طلبٍ على حدة.

    ومع المدوّنة: جولةٌ **لم يرجع منها بشيء** — بلا فجوة، أو خاب فيها، أو أسقطتها الشبكة — تُكمَل من المنهج. كانت تُعاد
    كما هي ما دامت فيها لقمة: فبلا إنترنت تبقى فجوتُه الأولى (ليست في المدوّنة، فتُسأل الشبكة) لقمةً ساقطةً لا تُحرَق
    (`Bite.offline`)، فيهدأ «يذهب بعيداً» دقيقةً ثم يعيدها — ولا يبلغ المنهجَ المحليَّ الذي لا يحتاج شبكةً أبداً.
    """
    async with STATE.lock:
        # ولا يحفظ من الشبكة إلا ما اجتاز مرشِّح ما لا يراه أحد: الرعيُ صار مأذوناً افتراضاً (2026-09-24)
        card = await graze(child, child.appetite, rounds=1, judge=judge, accept=child.autonomous_accepts)
    if not local or card.found:
        return card
    topics = await _corpus_gaps(child, CORPUS_BATCH)
    if not topics:
        return card
    async with STATE.lock:
        # الكتابةُ مؤجَّلةٌ: قِيس أن كلَّ موضوعٍ يكتب الدماغَ كلَّه نحو سبع مرّات (انظر Zubair.deferred_saves)
        async with child.deferred_saves():
            card = await graze(
                child, child.appetite, rounds=len(topics), judge=False, topics=topics, accept=child.curriculum_accepts
            )
        await child.flush(every_s=CORPUS_FLUSH_S)
        return card


#: صفحاتُ الزحفة الواحدة حين يشبع من فجواته — قليلةٌ بقصد: جوالٌ على بطاريته، ومهلةُ ثانيتين بين كل طلبين
CRAWL_PAGES = 4


#: مواضيعُ منهج الإنترنت في الجولة الواحدة
CURRICULUM_TOPICS = 3


async def _curriculum_round(child: Zubair, count: int = CURRICULUM_TOPICS) -> bool:
    """جولةٌ من منهج الإنترنت في أساسه (`Zubair.internet_curriculum`). يعيد أجرت أم فرغ المنهج.

    والحفظُ بمرشِّح ما لا يراه أحد (`autonomous_accepts`) وبلا تدريب (`judge=False`) كرعي المدوّنة.
    """
    topics = child.internet_curriculum(count)
    if not topics:
        return False
    async with STATE.lock:
        card = await graze(child, child.appetite, rounds=len(topics), judge=False, topics=topics, accept=child.autonomous_accepts)
        STATE.session.grazed = card
    return True


async def _crawl_round(child: Zubair, seeds: Sequence[str] = DEFAULT_SEEDS, pages: int = CRAWL_PAGES) -> str:
    """زحفةٌ واحدة على المواقع ثم قراءتُها (`Zubair.crawl_read`). والجلبُ خارج القفل: ثوانٍ على الشبكة لا تحبس الحوار."""
    found = await crawl_sites(seeds, max_pages=pages)
    async with STATE.lock:
        report = await child.crawl_read(found)
        await child.save()
    return report.said


async def _self_directed_burst() -> int:
    """دفعةٌ واحدة إن توفّرت شروطُها كلُّها — يعيد كم جولةً جرت (صفرٌ إن لم تُستوفَ).

    وتُعيد فحصَ الشروط **قبل كل جولة**: أبٌ فتح التطبيق أو سحب الإذنَ أثناءها يوقفها في الجولة التالية. والقفلُ يُمسَك لجولةٍ
    واحدةٍ لا للدفعة كلِّها — فيبقى الحوارُ متجاوباً. **ومع المدوّنة المحلية لا يُشترط الجوع** (منهجُها يمدّه بمواضيع حين تفرغ فجواتُه)؛
    وبلاها يبقى الجوعُ شرطاً كما كان — طلبُ الشبكة يُحسَب على البطارية.
    """
    child = STATE.require()
    local = _corpus_status()["ready"]
    rounds = SELF_STUDY_ROUNDS if local else 1
    done = 0
    # ودافعُ الفهم يصير سلوكاً (2026-10-18): ما لم يُحَلّ ويُرجى أن يحلّه التعلّم — سؤالٌ لا يعرف جوابه وقد عاد — يُطلَب أوّلاً
    # (`Zubair.study_focus`)، بالمرشِّح نفسِه وبلا تدريب كسائر ما يقرؤه وحده
    focus = child.study_focus(2)
    if focus and child.appetite.permitted and STATE.idle_seconds >= IDLE_SECONDS:
        async with STATE.lock:
            STATE.session.grazed = await graze(
                child, child.appetite, rounds=len(focus), judge=False, topics=focus, accept=child.autonomous_accepts
            )
        done += 1
    for _ in range(rounds):
        if not child.appetite.permitted or STATE.idle_seconds < IDLE_SECONDS:
            break
        if not local and child.hunger < MIN_HUNGER:
            # شبعان من فجواته: يدرس منهجَ الإنترنت في أساسه ما بقي منه، ثم يزحف على المواقع فيجد ما لم يكن
            # يعرف أنه يجهله — مرّةً في الدفعة
            if done == 0 and sources.extra_sources_enabled():
                with contextlib.suppress(Exception):
                    if not await _curriculum_round(child):
                        await _crawl_round(child)
                    done += 1
            break
        card = await _study_round(child, local=local, judge=not local)
        STATE.session.grazed = card
        done += 1
        if local:
            await asyncio.sleep(SELF_STUDY_PAUSE_MS / 1000)
    async with STATE.lock:
        await child.flush()  # ما تأجّل يُكتَب عند نهاية الدفعة
    return done


# ————— حياتُه: هو من يتكلّم ويفكّر ويتصرّف (2026-09-24) —————
#
# كان هنا مؤقّتٌ يرعى كلَّ نصف ساعة (`_graze_when_alone`). وطلبُ صاحب المشروع: «هو من يتكلّم ويفكّر ويتصرّف، مو بس
# أرسل له يرسل لي جواب». فصار كلَّ دقيقةٍ **يختار هو** ماذا يفعل — يبادر بكلام، أو يفكّر، أو يتعلّم من الويب، أو ينام،
# أو يستريح — بتعلّمٍ معزَّز (`core/will.py`). والطبقةُ هنا تعرف ثلاثةً لا يعرفها الدماغ: أين محدِّثُه (`_where`)،
# والقفل، والمدوّنة المحلية (`_self_directed_burst`). وما قاله بمبادرته يُلحَق بالحوار، وتجلبه الشاشةُ بـ`/api/life`.

#: من نظرت شاشتُه إليه خلال هذا فهو «معه» وإن سكت
SEEN_WITHIN_S = 90.0
#: `ZUBAIR_LIFE=off` يوقف نبضَ حياته (الاختباراتُ توقفه: `tests/conftest.py`، وتختبر النبضةَ نفسَها مباشرةً)
ENV_LIFE = "ZUBAIR_LIFE"


def _life_enabled() -> bool:
    return os.environ.get(ENV_LIFE, "on").strip().lower() not in {"off", "0", "no", "false"}


def _where() -> str:
    """أين محدِّثُه: يحادثه (كتب للتوّ)، أو معه (الشاشةُ مفتوحة عليه)، أو غائب.

    وشاشةُ الجوال مطفأةٌ (`DeviceState.kt`) = غائبٌ فوراً: لا ينتظر تسعين ثانيةً على شاشةٍ لا يراها أحد.
    """
    if STATE.idle_seconds < LULL_S:
        return TALKING
    env = STATE.environment
    if env.known and not env.screen_on:
        return ALONE
    if time.monotonic() - STATE.seen_at < SEEN_WITHIN_S:
        return NEAR
    return ALONE


async def _will_study(child: Zubair) -> int:
    """ما يفعله حين يختار أن يتعلّم: الدفعةُ نفسُها (بقفلها ومدوّنتها المحلية). يعيد كم حقيقةً قرأها فحفظها."""
    before = child.metrics.facts_read
    await _self_directed_burst()
    return max(0, child.metrics.facts_read - before)


async def _live_once() -> LifeEvent:
    """نبضةُ حياةٍ واحدة: يختار (تحت القفل)، ثم يتعلّم من الويب خارجه إن اختاره، ثم يفعل ويتعلّم من نتيجته."""
    child = STATE.require()
    where = _where()
    policy = STATE.policy
    can_study = STATE.idle_seconds >= IDLE_SECONDS and STATE.deep_task is None and policy.can_study
    async with STATE.lock:
        choice = child.will_choose(
            where=where,
            can_study=can_study,
            study_gap_s=policy.study_gap_s,
            can_sleep=policy.can_sleep,
            can_review=policy.can_review,
        )
    if choice.action == STUDY:
        kept = await _will_study(child)

        async def studied() -> int:
            return kept

        async with STATE.lock:
            event = await child.will_act(choice, study=studied)
    else:
        async with STATE.lock:
            event = await child.will_act(choice)
    if event.said:
        STATE.session.turns.append(Turn(role="child", text=event.said, kind="initiative"))
    return event


def _refresh_policy() -> Policy:
    """يقرأ حالَ الجهاز من الجسر ويحسب ما تُجيزه الآن — كلَّ نبضة، وعند كل سؤالٍ من الشاشة."""
    STATE.environment = read_environment()
    STATE.policy = policy_for(STATE.environment, STATE.settings, STATE.idle_seconds)
    return STATE.policy


async def _maintain_once() -> str | None:
    """نافذةُ الصيانة (2026-10-01، «يعمل دائماً على تدريب نفسه» و«تسريع التعلّم»): على الشاحن والشاشةُ مطفأة
    والأبُ غائب — يدرس وحده بلا ضغطة، وينام بقدر دروسه. يعيد ما فعله بالعربية أو `None`.

    قاعدةُ بطاريةٍ لا إرادة (البند الثالث من قاعدة «تعلّم الآلة أوّلاً»): خارجَ النافذة تختار الإرادةُ كلَّ دقيقة كما كانت.
    وما تبدؤه النافذة تُوقفه هي حين تُغلَق (`STATE.deep_auto`)؛ وما بدأه الأبُ بيده لا تمسّه إلا وقفاً مؤقّتاً تمليه
    السياسةُ داخل `_deep_forage`.
    """
    child = STATE.require()
    policy = STATE.policy
    running = STATE.deep_task is not None and not STATE.deep_task.done()
    # محفِّزٌ صلب للدبقيّات (وزنٌ معطوب…) يتخطّى الإرادة: أمانٌ لا تفضيل — متى أجازت البيئةُ المراجعة
    if child.glia.pending and policy.can_review:
        return await _review_now(child)
    if not policy.maintenance:
        if running and STATE.deep_auto:
            STATE.deep_task.cancel()  # type: ignore[union-attr]
            STATE.session.deep.running = False
            STATE.session.deep.stopped_reason = "وقف وحده: انتهت نافذةُ الشحن أو عدتَ"
            STATE.deep_auto = False
            return "أوقف درسَه الليليّ"
        return None
    # مراجعةٌ أوّلاً إن حان وقتُها (البند ٤٫١: مراجعة ← نوم ← درس): تنظّف قبل أن يثبّت النومُ ما قد يكون فاسداً
    if policy.can_review and child.glia.due(_wall_ms()):
        return await _review_now(child)
    # ثم نومٌ إن كانت دروسُه تستحقّ: يثبّت ما قرأه قبل أن يقرأ أكثر
    if (
        policy.can_sleep
        and child.lessons_since_sleep >= MAINTENANCE_SLEEP_LESSONS
        and time.monotonic() - STATE.maintenance_slept_at >= MAINTENANCE_SLEEP_GAP_S
    ):
        notice = _android_notice()
        # قفلُ يقظةٍ لدقائق النوم وحدها: الخدمةُ تمنع القتل ولا تضمن أن يعمل المعالج والشاشةُ مطفأة (`LifeService.hold`)
        if notice is not None:
            with contextlib.suppress(Exception):
                notice.hold()
        try:
            async with STATE.lock:
                result = await child.sleep(sleep_cycles(child.lessons_since_sleep))
        finally:
            if notice is not None:
                with contextlib.suppress(Exception):
                    notice.release()
        STATE.maintenance_slept_at = time.monotonic()
        STATE.session.last_sleep = (
            f"نام في نافذة الشحن: أعاد {result.replayed} ذكرى، وثبّت {result.consolidated} حقيقة."
            + _grew_text(result.grew)
        )
        return f"نام فثبّت {result.consolidated}"
    if not running and child.appetite.permitted:
        async with STATE.lock:
            refused = await _begin_deep(child, study=_corpus_status()["ready"], allow=False)
        if refused is None:
            STATE.deep_auto = True
            return "بدأ يدرس وحده على الشاحن"
    return None


async def _review_now(child: Zubair) -> str:
    """مراجعةُ الدبقيّات من غير الإرادة (محفِّزٌ صلب أو نافذةُ الصيانة): تحت القفل، ثم تُقال كما تُقال لو اختارها."""
    async with STATE.lock:
        report = await child.review_self()
        child.will.reviewed(_wall_ms())
    _announce_review(child, report)
    return report.said_ar


def _announce_review(child: Zubair, report: GliaReport) -> None:
    """ما يُسجَّل بعد مراجعة: فعلٌ في «ما يدور في رأسه». ولا دورَ بمبادرته في الحوار — كان يُقال لأبيه إن غيّرت شيئاً
    («راجعت حالي: …»)، عبارةٌ عن مراجعة ذاته (مبدأ «لا تمثيل»، 2026-10-18)؛ والتقريرُ كاملاً في بطاقة «الدبقيّات»."""
    child.will.remember(Deed(_wall_ms(), REVIEW, report.said_ar, None))


def _life_text() -> str:
    """سطرُ الإشعار: ما يفعله الآن وحالُ جهازه — بلا تجميل."""
    deep = STATE.session.deep
    if deep.running:
        doing = "يدرس وحده" if deep.mode == "study" else "يبحث بعيداً"
        if deep.last_said and deep.last_said.startswith("واقف"):
            doing = deep.last_said
    else:
        child = STATE.child
        last = child.will.deeds[-1].action if child is not None and child.will.deeds else "يستيقظ"
        doing = f"آخرُ ما فعل: {last}"
    return f"{doing} — {STATE.environment.describe_ar()}"


def _notify_life() -> None:
    """يبدّل نصَّ إشعار الخدمة إن كانت تعمل — وخارجَ الجوال لا شيء."""
    notice = _android_notice()
    if notice is None:
        return
    with contextlib.suppress(Exception):
        notice.update(_life_text())


async def _record_pulse(event: LifeEvent | None, did: str | None) -> None:
    """صفٌّ في سجلّ لياليه عن هذه النبضة (البند ٣٫١٠)، وسطرٌ في `logcat` بوسم `zubair-life`، وكتابةٌ كلَّ عشر نبضات."""
    child = STATE.child
    if child is None:
        return
    action = event.action if event is not None else ""
    slept = action == SLEEP_ACT or bool(did and did.startswith("نام"))
    reviewed = action == REVIEW or bool(did and did.startswith("راجع"))
    pulse = pulse_of(
        STATE.environment,
        at_s=time.time(),
        action=did if did and not action else action,
        lessons=child.lessons,
        slept=slept,
        reviewed=reviewed,
    )
    STATE.nightlog.add(pulse)
    notice = _android_notice()
    if notice is not None:
        with contextlib.suppress(Exception):
            notice.log(pulse.logcat())
    if STATE.nightlog.due_save:
        await _save_life_log()


async def _save_life_log() -> None:
    if STATE.storage is not None:
        await STATE.storage.write(LIFE_LOG_KEY, STATE.nightlog.dump())


async def _life_loop() -> None:
    """حياتُه ما دام التطبيق مفتوحاً — أو ما دامت `LifeService` تحميه: نبضةٌ كلَّ دقيقة (وأبطأ حين تنفد
    البطارية)، وعطبُ نبضةٍ لا يُسقط التي بعدها. والجسرُ يوقظه قبل الأوان حين يتبدّل حالُ الجهاز (`STATE.wake`)."""
    while True:
        STATE.wake.clear()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(STATE.wake.wait(), timeout=STATE.policy.pulse_s)
        if not _life_enabled():
            continue
        try:
            _refresh_policy()
            event = await _live_once()
            STATE.last_pulse_at = time.time()
            did = await _maintain_once()
            await _record_pulse(event, did)
            _notify_life()
        except asyncio.CancelledError:
            raise
        except Exception:
            # مهمّةٌ في الخلفية تموت باستثناءٍ واحدٍ صامتاً فتتوقّف حياتُه ولا يعلم أحد — فتُلتقَط ويُنتظَر الدورُ التالي
            continue


# ————— يذهب بعيداً: سلسلةٌ يبدؤها الأب وتستمرّ حتى يوقفها —————
#
# بخلاف الزرّ السريع (`hunger_graze`، ثلاثة مواضيع ثم يقف) وبخلاف النموّ الصامت
# أعلاه (كلَّ نصف ساعة، حين يكون الأب غائباً)، هذه مهمّةٌ يبدؤها الأب بيده صراحةً
# وتستمرّ جولةً بعد جولة **حتى يضغط «كفى»** — لا حتى شبعٍ ولا حتى سقفٍ يُحصيه
# الكود بدلاً منه. كان هنا سقفٌ احترازي (300 جولة) فحُذف بطلب الأب صراحةً: لا
# نهاية إلا التي يقرّرها هو.
#
# وليست `keep_grazing` (من `core/forage.py`) هي المُستعملة هنا، رغم أنها الحلقة
# نفسُها في الأصل: تلك تُخرج تقريراً فارغاً بلا لمس شبكة حين يشبع، وتُقيَّد بوتيرة
# ثابتة واحدة (`every_ms`) — وهذه تحتاج وتيرتين مختلفتين (بعد وجودٍ وبعد خيبة) وقفلاً
# يُمسَك لجولةٍ واحدة فقط من هذه الطبقة نفسها، فبقيت حلقةً مكتوبةً هنا حول `graze`
# مباشرة. المشترك الحقيقي هو `graze` (جولةٌ واحدة)، لا `keep_grazing` (الحلقة).
#
# وتُمسك القفل لجولةٍ واحدة فقط ثم تُفرج عنه، فيبقى الحوار وبقية التبويبات
# متجاوبةً أثناء عملها — لا كأنّ طلب HTTP واحداً حجزها طوال مدّته.
#
# ————— ويبقى حيّاً ولو غادر الأب الشاشة —————
#
# خيطُ بايثون وحده لا يكفي: أندرويد يُعلّق أو يقتل العمليات غير الظاهرة
# لتوفير البطارية (سامسونج تحديداً شرسة في هذا)، فتموت هذه المهمّة صامتةً لو
# بدّل الأب التطبيق أو أطفأ الشاشة. والحلّ الوحيد المعتمَد على أندرويد خدمةٌ
# أمامية (foreground service) — `LifeService.kt` (كانت `ForageService` للرعي وحده حتى 2026-10-01، وصارت لحياته
# كلِّها) — تُبقي العملية حيّة، وثمنُها إشعارٌ ثابتٌ ظاهر طَوَال العمل، شرطُ أندرويد نفسه لا اختيارنا.
#
# وبايثون هو من يقرّر بدأها وإيقافها لا Kotlin: عبر `_android_notice()` أدناه
# — على نمط `HexagonRecall` في `brain/core/npu.py` سواء. فمهما توقّفت هذه
# الحلقة (كفى، سحب الإذن، عطبٌ) يُطفأ الإشعار من `finally` الواحدة نفسها، لا
# من Kotlin يخمّن ذلك من عناوين الطلبات. وعلى الحاسوب `from java import
# jclass` يرمي `ImportError` فتُتجاهَل بهدوء — لا خدمة هناك أصلاً.

#: وتيرة الجولات حين يجد شيئاً: أسرع من نصف ساعة النموّ الصامت، لكن ليست بلا
#: مهلة — مجاملةً لويكيبيديا لا ضرورةً تقنية، إذ لا كابحَ فيها لطلبات متلاحقة.
DEEP_ROUND_PAUSE_MS = 2_000.0

#: وحين لا يبقى ما يشتهيه الآن أصلاً: ينتظر أطول قبل أن يحاول ثانيةً بدل أن
#: يلفّ فارغاً بلا فائدة.
DEEP_IDLE_RETRY_MS = 30_000.0

#: وحين تسقط الشبكة: دقيقةٌ بين المحاولتين لا ثانيتان. قِيس على نسخةٍ من دماغ الجوال: دورانٌ كلَّ
#: ثانيتين بلا شبكةٍ يُتعب البطارية في طلباتٍ تفشل، وكان يحرق فجواتِه كلَّها (أُصلح في `forage._bite`).
DEEP_OFFLINE_RETRY_MS = 60_000.0

#: **وكان هنا حدٌّ للشبع** (`DEEP_DRY_LIMIT` = ٣٠ جولةً بلا حفظ فيقف) — حُذف 2026-09-21 بطلب الأب. كان قد وُضع لأن الحلقةَ العقيمةَ دارت ١٦٣ جولةً
#: بعد التشبّع؛ وهي الآن لا تدور عقيمةً: جولةٌ بلا فجوةٍ تنتقل إلى منهج المدوّنة (`_corpus_gaps`)، والشبكةُ بلا فجوةٍ تنتظر `DEEP_IDLE_RETRY_MS` ولا تطلب شيئاً.

#: ————— المدوّنة المحلية بوتيرةٍ سريعة —————
#:
#: هي **المهمّةُ نفسُها** (`_deep_forage(study=True)`) حين تكون ويكيبيديا العربية موضوعةً على الجهاز: ووتيرتُها ١٠٠ms بين الجولات لأن لا
#: ويكيبيديا هنا تُجامَل (الاستعلام من ملفٍّ على الجهاز). **وكان لها سقفٌ ٤٠٠ جولة فحُذف (2026-09-21)** بعد أن اندمج زرّا «تعلّم» و«يذهب
#: بعيداً» في زرٍّ واحد بطلب الأب («تركتُه يذهب خلص يستمرّ في البحث»): ما يوقفها الآن كفى، أو سحبُ الإذن، أو إتمامُ
#: الفهرس كلِّه (لا شبع). **وجودةُ ما يقرؤه محدودةٌ مقيسة** (نحو ثلثه خاطئٌ أو ضعيف — CLAUDE.md، اختبار «يذهب بعيداً»): كلُّه بوسم
#: «المقروء» يُقال «بظنّي» ولا ينازع ما علّمه الأبُ ولا ما ورثه، ومكتوبٌ في «ما أكله» لفظاً لفظاً.
STUDY_ROUND_PAUSE_MS = 100.0

#: الصنف الذي يحمل جسر الخدمة الأمامية في تطبيق أندرويد — انظر LifeNotice.kt (كان ForageNotice حتى 2026-10-01:
#: خدمةُ الرعي وحده صارت خدمةَ حياته كلِّها، `LifeService.kt`)
LIFE_NOTICE_CLASS = "com.basil.zubair.LifeNotice"


def _corpus_status() -> dict[str, Any]:
    """أالمدوّنةُ المحلية (ويكيبيديا العربية على الجهاز) موضوعةٌ وصالحةٌ للقراءة؟ — لتشرح الشاشةُ لماذا يعمل «تعلّم» أو لا."""
    from ..brain.core import local_corpus

    if not local_corpus.available():
        return {"ready": False, "mb": 0, "why": "مكتبة الضغط (zstandard) غير موجودة في هذا التطبيق"}
    path = local_corpus.db_path()
    if path is None:
        return {"ready": False, "mb": 0, "why": "ملف المدوّنة (corpus.db) غير موضوع في مجلّد التطبيق على الجوال"}
    return {"ready": True, "mb": round(path.stat().st_size / 1024 / 1024), "why": ""}


def _android_notice() -> Any | None:
    """جسر Kotlin الذي يُبقي «يذهب بعيداً» حيّاً خارج التطبيق — أو لا شيء
    خارج أندرويد، ولا شيء إن تعثّر الجسر نفسه: إشعارٌ لا يظهر أهون من مهمّةٍ
    تسقط لأجله."""
    try:
        from java import jclass  # type: ignore[import-not-found]
    except ImportError:
        return None  # لسنا داخل Chaquopy — أي لسنا على الجوال
    try:
        return jclass(LIFE_NOTICE_CLASS)
    except Exception:
        return None


async def _deep_forage(study: bool = False) -> None:
    """يذهب بعيداً: جولةٌ فجولة، بلا نهايةٍ إلا التي يقرّرها الأب.

    يتحقّق من الإذن قبل كل جولة لا مرّةً واحدة في البداية: فلو سحبه الأب أثناء
    عملها توقّفت من نفسها في الجولة التالية بدل أن تستمرّ تبحث بلا طائل.

    و`study=True` حين تكون المدوّنةُ المحلية موضوعة: المهمّةُ نفسُها بوتيرةٍ سريعة — انظر ثوابتَها أعلاه.
    """
    child = STATE.require()
    STATE.session.deep = DeepProgress(running=True, mode="study" if study else "deep")
    notice = _android_notice()
    if notice is not None:
        with contextlib.suppress(Exception):
            notice.start()
            notice.update(_life_text())
    try:
        while True:
            if not child.appetite.permitted:
                STATE.session.deep.stopped_reason = "سُحب الإذن أثناء عمله"
                return
            # وقفٌ مؤقّت تمليه سياسةُ الجهاز (بطاريةٌ تنفد، بياناتٌ لم يأذن بها، حرارة): لا إلغاء — «لا نهاية إلا التي
            # يقرّرها الأب» باقية — بل انتظارٌ يقال في الإشعار، ويعود وحده حين يعود الشرط
            while not _refresh_policy().can_study:
                STATE.session.deep.last_said = f"واقف: {STATE.policy.blocked_ar}"
                _notify_life()
                await asyncio.sleep(DEEP_OFFLINE_RETRY_MS / 1000)
            # `judge=False`: يقرأ ويحفظ بلا تدريب اللوزة والعقد القاعدية. قِيس أن مكافأة كل لقمةٍ
            # في رعيٍّ طويل تُزيح السياسة: «أحسنت» صارت تُجاب «ما وصلني شي عن هيك» (انظر `graze`).
            card = await _study_round(child, local=study)
            STATE.session.deep.rounds += 1
            STATE.session.deep.kept += card.kept
            if card.said:
                STATE.session.deep.last_said = card.said
            if card.offline:
                # الانقطاعُ لا يُعدّ عقماً (لم يُسأل شيء) ويهدأ دقيقةً
                pause_ms = DEEP_OFFLINE_RETRY_MS
                STATE.session.deep.last_said = "ما في إنترنت."
            elif study and not card.bites:
                # لا فجوةَ تقوده ولا موضوعَ في المنهج: أتمّ الفهرسَ كلَّه — وهذا نهايةٌ حقيقية لا «شبعٌ» يُقطَع به
                STATE.session.deep.stopped_reason = "أتمّ كلَّ المواضيع البارزة في المدوّنة"
                return
            elif study:
                curriculum = bool(card.bites) and card.bites[0].why == CORPUS_TOPIC
                pause_ms = CORPUS_ROUND_PAUSE_MS if curriculum else STUDY_ROUND_PAUSE_MS
            else:
                # الشبكةُ بلا فجوةٍ تنتظر ولا تقف: تجيء فجواتٌ جديدة من كلامك ومن قراءته
                pause_ms = DEEP_ROUND_PAUSE_MS if card.bites else DEEP_IDLE_RETRY_MS
            await asyncio.sleep(pause_ms / 1000)
    except asyncio.CancelledError:
        STATE.session.deep.stopped_reason = "أوقفه الأب"
        raise
    except Exception as error:
        # كسائر مهامّ الخلفية هنا: لا تموت صامتة، بل تُقال الخيبةُ في مكانها
        STATE.session.deep.stopped_reason = f"توقّف بعطبٍ: {type(error).__name__}"
    finally:
        STATE.session.deep.running = False
        STATE.deep_task = None
        STATE.deep_auto = False
        with contextlib.suppress(Exception):
            async with STATE.lock:
                await child.flush()  # ما تأجّل يُكتَب عند التوقّف كيفما كان
        if notice is not None:
            with contextlib.suppress(Exception):
                # الخدمةُ تبقى إن اختار الأب «يعيش دائماً»، وإلا تُطفأ كما كانت تُطفأ مع الرعي
                if STATE.settings.always:
                    notice.update(_life_text())
                else:
                    notice.stop()


@asynccontextmanager
async def lifespan(app: Starlette):
    STATE.storage = device_storage()
    STATE.child = await Zubair.create(storage=STATE.storage, heritage=True)
    STATE.touch()
    await _load_voice(STATE.storage)
    await _load_life_settings(STATE.storage)
    # نسخةٌ احتياطية لا يجوز أن تمنع الإقلاع أبداً: عطبُها يُفقد نسخةَ أسبوعٍ، ورميُها كان يُفقد التطبيقَ كلَّه
    with contextlib.suppress(Exception):
        await _maybe_auto_backup(STATE.storage, STATE.child)
    STATE.grazing = asyncio.create_task(_life_loop())
    yield
    if STATE.grazing is not None:
        STATE.grazing.cancel()
    if STATE.deep_task is not None:
        STATE.deep_task.cancel()
    if STATE.child is not None:
        await STATE.child.save()


# ————— قراءةُ حقول النموذج —————
#
# كانت FastAPI تحقنها في توقيع الدالة (`text: str = Form(...)`). وStarlette
# تُسلّم الطلب كما هو، فتُقرأ منه. وهذه ثلاث دوالّ صغيرة تحفظ الوضوح: كلُّ
# مسارٍ يقول أيّ حقلٍ يقرأ وبأيّ نوع.


async def _field(request: Request, name: str, default: str = "") -> str:
    form = await request.form()
    value = form.get(name)
    return value if isinstance(value, str) else default


async def _upload(request: Request, name: str) -> UploadFile | None:
    form = await request.form()
    value = form.get(name)
    return value if isinstance(value, UploadFile) else None


async def _int_field(request: Request, name: str, default: int = -1) -> int:
    raw = await _field(request, name)
    try:
        return int(raw)
    except ValueError:
        return default


TEMPLATES.env.globals.update(
    kind_ar=lambda k: KIND_AR.get(k, k),
    rank_ar=lambda r: RANK_AR.get(r, r),
    unit_ar=lambda u: UNIT_AR.get(u, u),
)


# ————— بناء اللوحات —————


def _render(name: str, **context: Any) -> str:
    return TEMPLATES.get_template(name).render(**context)


def _judge_index() -> int | None:
    """موضعُ الدور الذي يقع عليه زرّا الحكم: آخرُ ردٍّ منه ما زال جوابُه معلَّقاً (`Zubair.pending_tick`) ولم يُحكَم عليه.

    زرٌّ واحد تحت ردٍّ واحد — الذي يقع عليه `/api/judge` فعلاً — فلا يَعِد زرٌّ تحت ردٍّ قديم بحكمٍ لا يقع. وبعد «شكرا»
    يبقى تحت الجواب نفسه (الشكرُ لا يُسقط المعلَّق)، وبعد الحكم يختفي (الحكمُ يُسقطه).
    """
    tick = STATE.require().pending_tick
    if tick is None:
        return None
    for index in range(len(STATE.session.turns) - 1, -1, -1):
        turn = STATE.session.turns[index]
        if turn.role == "child" and turn.tick == tick:
            return None if turn.verdict else index
    return None


def _chat_panel() -> str:
    child = STATE.require()
    metrics = child.metrics
    first_session = metrics.lessons == 0
    return _render(
        "chat.html",
        turns=STATE.session.turns,
        metrics=metrics,
        first_session=first_session,
        lookup=STATE.session.lookup,
        # في أول جلسة لا يُحكَم على تحيّةٍ لم تُعلَّم بعدها شيء
        can_judge=not first_session or len(STATE.session.turns) > 1,
        judge_index=_judge_index(),
    )


async def _growth_panel() -> str:
    child = STATE.require()
    m = child.metrics
    delta = m.recent_accuracy - m.previous_accuracy
    if m.previous_accuracy == 0 and m.recent_accuracy == 0:
        trend, trend_ar = "flat", ("لم تُعلّمه بعد" if m.lessons == 0 else "لا تغيّر يُذكر")
    elif delta > 0.001:
        trend, trend_ar = "up", f"تقدّم بمقدار {round(delta * 100)} نقطة"
    elif delta < -0.001:
        trend = "down"
        trend_ar = f"تراجع بمقدار {round(-delta * 100)} نقطة — راجع طريقة تعليمك"
    else:
        trend, trend_ar = "flat", ("لم تُعلّمه بعد" if m.lessons == 0 else "لا تغيّر يُذكر")

    _, quota_ar = await quota_hint(STATE.storage)

    return _render(
        "growth.html",
        m=m,
        summary=summarize(m),
        window=WINDOW,
        trend=trend,
        trend_ar=trend_ar,
        mood=child.mood,
        mood_list=child.mood_list,
        curious=child.curious,
        compute=child.compute,
        storage_ar=STATE.storage.describe_ar if STATE.storage else "—",
        quota_ar=quota_ar,
        dialect_ar=child.dialect_ar,
        backups=await _auto_backups(STATE.storage),
        last_sleep=STATE.session.last_sleep,
        glia=child.glia,
        glia_report=child.glia.last_report,
        # النموُّ العصبيّ: حجمُ كلِّ شبكةٍ تنمو ولماذا لا تنمو الآن، وآخرُ ما نما أو قُصّ (`core/neurogenesis.py`)
        neuro=neuro_table(child),
        neuro_history=list(reversed(child.neuro.history[-5:])),
        # ————— ثلاثةٌ تُقرأ، وعشرةٌ تُراجَع —————
        #
        # كانت ثلاثة عشر رقماً في شبكةٍ واحدة بحجمٍ واحد، فلم يكن فيها ما
        # يُقرأ أوّلاً. والثلاثة الأُوَل وحدها تُجيب «أين صار ابني؟»: كم كلمة
        # يملك، وكم حقيقةً منك أنت، وكم درساً أعطيتَه. والباقي سجلٌّ يُراجَع.
        hero=[
            (m.vocab, "كلمة يعرفها"),
            (m.facts_from_father, "حقيقة منك أنت"),
            (m.lessons, "درساً أعطيتَه"),
        ],
        stats=[
            (m.facts, "حقيقة يعرفها جملةً"),
            (m.facts_inherited, "حقيقة ورِثها"),
            (m.facts_read, "حقيقة قرأها"),
            (child.library.count, "مقالة في مكتبته"),
            (m.objects_seen, "شيئاً يعرفه بعينه"),
            (m.questions_asked, "مرة سألك"),
            (m.episodes, "ذكرى يحملها"),
            (m.episodes_protected, "ذكرى لا تُنسى"),
            (m.sleeps, "مرة نام"),
            (m.ticks, "مرة فكّر"),
        ],
    )


#: ترتيبُ طبقات التجارب في البطاقة: من المنبّه إلى الوعي
NERVE_LAYERS = nerve_catalogue.LAYERS


def _nerves_context(child: Zubair) -> dict[str, Any]:
    """بطاقةُ «جهازه العصبي»: جسدُه الآن (يتقدّم بزمن الجدار حتى لحظة العرض)، وما وصل من حواسّه، والتجارب وآخرُ تقرير."""
    nervous = child.nervous
    report = nervous.last_report
    return {
        "vitals": nervous.vitals(time.time() * 1000.0),
        "sensed": sorted(nervous.sensed.values(), key=lambda item: -item.at_ms),
        "catalogue": [
            (layer, [e for e in nerve_catalogue.ENTRIES if e.layer == layer]) for layer in NERVE_LAYERS
        ],
        "report": report.to_dict() if report is not None else None,
        "running": nervous.running,
    }


def _brain_panel() -> str:
    child = STATE.require()
    return _render(
        "brain.html",
        **_nerves_context(child),
        voice=voice.status(),
        voice_off=STATE.voice_off,
        voice_learned=len(voice.dump_learned()),
        will=child.will,
        monitor=child.monitor_view(),
        where=_where(),
        life=_life_card(),
        lobes=child.lobes,
        compute=child.compute,
        lobe_icons=LOBE_ICONS,
        lobe_icon_unknown=LOBE_ICON_UNKNOWN,
    )


#: كم كلمةً تُعرَض في «ما تعلّمه وحده» و«طلبها فخاب» — الأحدثُ أوّلاً
SHOWN_WORDS = 200


def _hunger_panel() -> str:
    """ما يريده ابنُك: جوعُه، وفجواتُه، وحصيلةُ آخر مرّةٍ ذهب فيها وحده."""
    child = STATE.require()
    card = child.wants()
    return _render(
        "hunger.html",
        card=card,
        percent=round(card.value * 100),
        last=STATE.session.grazed,
        deep=STATE.session.deep,
        corpus=_corpus_status(),
        # الأحدثُ أوّلاً في العرض: ما أكله للتوّ أولى بعينه من أوّل ما أكل
        # مئتان فقط تُعرَض: مع منهج المدوّنة تبلغ القائمتان آلافاً فتثقل الشاشةَ ولا يقرؤها أحد (والعددُ الكلّيّ في العنوان)
        eaten=[child.lexicon.pretty(word) or word for word in reversed(child.appetite.eaten)][:SHOWN_WORDS],
        tried=[child.lexicon.pretty(word) or word for word in reversed(child.appetite.tried)][:SHOWN_WORDS],
        tried_total=len(child.appetite.tried),
        sources=child.source_report(),
    )


def _read_panel() -> str:
    r = STATE.session.reading
    return _render(
        "read.html",
        stage=r.stage,
        report=r.report,
        facts=r.facts,
        source=r.source,
        warning=r.warning,
        note=r.note,
        query=r.query,
        image=r.image,
        image_name=r.image_name,
        saw=r.saw,
        retina=SENSE_DIMS.retina,
        chosen=sum(1 for f in r.facts if f.accepted),
        library=[
            {
                "topic": a.topic,
                "title": a.title,
                "facts": a.facts,
                "when": _day_ar(a.at),
            }
            for a in STATE.require().library.articles
        ],
    )


def _day_ar(at: float) -> str:
    """يومُ القراءة كما يُقرأ. وصفرٌ يعني مقالةً من نسخةٍ لا تاريخ فيها."""
    if at <= 0:
        return ""
    return datetime.fromtimestamp(at / 1000, UTC).date().isoformat()


async def _panel(tab: str) -> str:
    match tab:
        case "growth":
            return await _growth_panel()
        case "brain":
            return _brain_panel()
        case "read":
            return _read_panel()
        case "hunger":
            return _hunger_panel()
        case _:
            return _chat_panel()


def _mood_badge() -> dict[str, Any]:
    """وجهُ أقوى شعورٍ فيه الآن وشدّتُه — شارةُ المصباح في الترويسة.

    وحين يهدأ فلا وجه: الفراغُ أصدق من وجهٍ محايد يُقرأ شعوراً لم يقع.
    """
    dominant = STATE.require().mood.dominant
    if dominant is None:
        return {"mood_face": "", "mood_heat": 0.0, "mood_name": "هادئ"}
    return {
        "mood_face": face(dominant.name, dominant.intensity),
        "mood_heat": round(heat(dominant.intensity), 3),
        "mood_name": dominant.name,
    }


def _header() -> dict[str, Any]:
    """ما يتغيّر في الترويسة بعد كل نبضة — حقلاً حقلاً لا سطراً واحداً.

    وكان سطراً واحداً يُبنى هنا ويُلصَق هناك، فكان يُقصّ في منتصف كلمة على
    الجوال. فصار كلُّ رقمٍ في شارته، ووصفُ العتاد الطويل بقي حيث يُقرأ فعلاً:
    تبويبا «نموّه» و«دماغه».

    وهنا تُختَم لحظةُ حضور الأب: كلُّ ردٍّ يمرّ بهذه الدالّة، وبها يعرف الرعيُ
    التلقائي أنه لم يبتعد بعد — انظر `_where` و`_life_loop`.
    """
    STATE.touch()
    child = STATE.require()
    m = child.metrics
    return {
        "vocab": m.vocab,
        "facts": m.facts,
        "unit": UNIT_AR.get(child.compute.unit, child.compute.unit),
        # يُرى من أيّ تبويب لا من «جوعه» وحده — انظر نقطة «جوعه» النابضة في
        # index.html، فلا يظنّ الأب أن الضغطة ذهبت هباءً وهو في تبويبٍ آخر.
        "deep_running": STATE.session.deep.running,
        **_mood_badge(),
    }


async def _reply(
    tab: str,
    toast: str | None = None,
    bad: bool = False,
    *,
    wonder: str | None = None,
    scan: int | None = None,
    scan_token: str = "",
) -> JSONResponse:
    """كلُّ نداءٍ يُعيد اللوحة كاملةً مبنيّةً في بايثون — لا يبني المتصفّح شيئاً.

    و`wonder` كلمةٌ وقف عندها زبير: تُقال للمتصفّح ليطلب `/api/say/lookup` بعد
    أن يقرأ الأبُ جوابَه، فلا ينتظر الشبكةَ قبله. والقرارُ متّخذٌ هنا لا هناك.

    و`scan` عددُ صفحاتِ ملفٍّ ممسوح ينظر إليها الآن: يُقال للمتصفّح ليفكّ كلَّ صفحةٍ
    ويردّها إلى `/api/scan/read` — فالمتصفّح هو الذي يفكّ الصور، لا بايثون (انظر `eyes.py`).
    ومعه `scan_token`: رمزُ هذا الملفّ بعينه، تردّه الصفحةُ مع كلّ صفحة (`ReadingSession.scan_token`).
    """
    return JSONResponse(
        {
            "panel": await _panel(tab),
            "header": _header(),
            "toast": toast,
            "bad": bad,
            "wonder": wonder,
            "scan": {"pages": scan, "token": scan_token} if scan else None,
        }
    )


def _jump_to_read() -> JSONResponse:
    """ما بدأ من تبويبٍ آخر (حوار، جوع) ويُجاز في «يقرأ»: يُسلَّم اللوحة وينتقل إليها."""
    return JSONResponse(
        {
            "panel": _read_panel(),
            "header": _header(),
            "toast": None,
            "bad": False,
            "goto": "read",
        }
    )


# ————— الصفحة —————


async def index(request: Request) -> HTMLResponse:
    STATE.touch()
    child = STATE.require()
    tab = request.query_params.get("tab", "chat")
    return HTMLResponse(
        TEMPLATES.get_template("index.html").render(
            request=request,
            name=child.name,
            metrics=child.metrics,
            compute=child.compute,
            tabs=TABS,
            tab_icons=TAB_ICONS,
            assets=_assets_version(),
            tab=tab if tab in dict(TABS) else "chat",
            tagline=TAB_TAGLINES.get(tab, TAB_TAGLINES["chat"]),
            panel=await _panel(tab),
            deep_running=STATE.session.deep.running,
            **_mood_badge(),
        )
    )


# ————— الحوار —————


#: كم ينتظر الأبُ مراجعةَ درسه على الموسوعة قبل أن يُترَك الأمر: الجوابُ وصله أصلاً، وهذه زيادةٌ لا لازمة
VERIFY_TIMEOUT_S = 6.0


async def _verify_lesson(child: Zubair) -> None:
    """يراجع ما علّمه الأبُ للتوّ على الموسوعة ويكتب ما يجد في الحوار — أو يسكت.

    وهذا **ليكون الأبُ ليس مصدرَ المعرفة الوحيد** (`WebCheck`): أحياناً يُعطيه أبوه معلومةً خطأ.
    فإن لم تجد الموسوعةُ ما علّمه قال ذلك بجملتها **تنبيهاً** — لا يُحفَظ ولا يُغيَّر شيءٌ، والقرارُ لأبيه.
    ولا يُسقط الحوارَ أبداً: مهلةٌ قصيرة، وأيُّ خللٍ يمرّ صامتاً.
    """
    lesson = child.take_lesson()
    if lesson is None:
        return
    try:
        check = await asyncio.wait_for(child.verify_lesson(*lesson), VERIFY_TIMEOUT_S)
    except Exception:
        return
    if check is None:
        return
    STATE.session.turns.append(Turn(role="child", text=check.said))


async def say(request: Request) -> JSONResponse:
    said = (await _field(request, "text")).strip()
    if not said:
        return await _reply("chat")

    async with STATE.lock:
        child = STATE.require()
        STATE.session.turns.append(Turn(role="father", text=said))
        # وعرضٌ لم يُجَب عنه يسقط بأوّل كلمةٍ جديدة: إذنٌ يُعطى بعد كلامٍ آخر
        # إذنٌ على شيءٍ لم يعد معروضاً.
        STATE.session.lookup = None

        # وكيف يكتب: همزةُ الألف والتشكيل عادتان يتعلّمهما من كلِّ رسالة (`core/orthography.py`)
        child.observe_writing(said)
        working = STATE.deep_task is not None and not STATE.deep_task.done()
        # «هذا سؤال»، «هذا أمر»، «قصدي ابحث عن…»: تصحيحٌ لنوع كلامه السابق — يتعلّم منه ويعيده بنوعه الصحيح
        fix = child.correct_speech_act(said)
        if fix is not None:
            return await _corrected(child, fix)
        # سؤالٌ أم أمرٌ أم غيرُهما: يعرفه بنفسه — والأمرُ يُنفَّذ ولا يُسمَع درساً
        act = child.speech_act(said, working=working)
        if act.kind == "أمر":
            return await _execute(child, act)

        # والشكرُ ليس حكماً («شكرا»، «يسلمو»…): يُردّ عليه، ويذهب إلى حاجة الاجتماع في إرادته، والجوابُ المعلَّق يبقى
        # لحكمٍ يأتي بعده (`Zubair.thanked`). كان مدحاً يدرّب الشبكاتِ على جودة الجواب ولا يُردّ عليه (المرحلة ١).
        thanks = await child.thanked(said)
        if thanks is not None:
            STATE.session.turns.append(Turn(role="child", text=thanks))
            return await _reply("chat")

        # كلامُك التالي قد يكون حكماً على جوابه الأخير: «أحسنت»، «لا، القطة حيوان».
        # فإن كان يُقرأ حكماً بيقين حُكم به ولم يُعامَل درساً — وإلا مرّ كما كان.
        judged_tick = child.pending_tick  # يُقرأ قبل الحكم: الحكمُ يُسقط المعلَّق
        try:
            judged = await child.judge_from_reply(said)
        except Exception:
            STATE.session.turns.append(Turn(role="child", text="صار خطأ داخلي، وما طلع جواب"))
            return await _reply("chat", "تعثّر شيءٌ في دماغه — والحكم لم يصل", bad=True)
        if judged is not None:
            verdict, result = judged
            turn = _judged_turn(judged_tick)
            if turn is not None:
                turn.verdict = verdict
                turn.learned = list(result.learned)
                if verdict == "praise":
                    await _learn_voice(turn)
            # وردٌّ قصيرٌ على حكمك: المدحُ ردُّه موجز، والتصحيحُ يعيد ما حُفظ منه بلفظك (`Zubair.verdict_reply`)
            STATE.session.turns.append(Turn(role="child", text=child.verdict_reply(verdict, result)))
            await _verify_lesson(child)
            return await _reply("chat")

        # والسؤالُ في غير صورته («احكيلي عن القطة») يُسمَع في صورته («شو القطة؟»)
        wonder = await _hear(child, act.heard_as, act)
        if wonder is False:
            return await _reply("chat", "تعثّر شيءٌ في دماغه — والدرس لم يضِع", bad=True)
    return await _reply("chat", wonder=wonder or None)


def _judged_turn(tick: int | None) -> Turn | None:
    """الدورُ الذي وقع عليه حكمُ الأب: فقاعةُ الجواب المعلَّق بنبضته (`PendingJudgement.tick`) — لا آخرُ ما قاله زبير.

    كان الوسمُ يُلحَق بآخر دورٍ منه، وبين جوابه وحكمك قد تقع مبادرةٌ منه (`_live_once`) أو مراجعةُ درسٍ على الموسوعة
    (`_verify_lesson`) أو ردُّ أمر — فيظهر «أحسنت» وما تعلّمه منها تحت فقاعةٍ لم تُحكَم. ولا دورَ بتلك النبضة (مُسح
    الحوار) = لا وسم: لا يُلصَق الحكمُ بغير صاحبه.
    """
    if tick is None:
        return None
    for turn in reversed(STATE.session.turns):
        if turn.role == "child" and turn.tick == tick:
            return turn
    return None


def _act_step(act: SpeechAct) -> TraceStep:
    """سطرُ الأثر الذي يقول ماذا فهم من الكلام: سؤالاً أم أمراً أم غيرَهما، وبأيّ ثقة."""
    return TraceStep("pragmatics", "فهمُ القصد", act.note, "cpu", 0.0)


async def _hear(child: Zubair, text: str, act: SpeechAct) -> str | Literal[False] | None:
    """يسمع ويجيب ويحفظ — يعيد الكلمةَ التي وقف عندها (أو None)، أو False إن تعثّر. والقفلُ ممسوكٌ عند المنادي."""
    before = child.pending_tick
    try:
        out = await child.hear(text)
    except Exception:
        STATE.session.turns.append(Turn(role="child", text="صار خطأ داخلي، وما طلع جواب"))
        return False
    # ونبضتُه إن أنشأ جواباً معلَّقاً جديداً — وإلا بقي المعلَّقُ جوابَ دورٍ قبله، فلا يُنسَب إلى هذا
    after = child.pending_tick
    # يقرّر دماغُه ماذا يقول (`out.text`)، ويصوغه لسانُه إن كان له لسان — للعرض وحده، وما في ذاكرته ما قاله بروكا
    draft = Draft(text, out.text, out.kind, child.broca.speaks_shami)
    spoken = await _speak(draft)
    steps = (_act_step(act), *out.trace) + ((_voice_step(spoken),) if spoken.note != "لا لسان" else ())
    STATE.session.turns.append(
        Turn(
            role="child",
            text=spoken.text,
            kind=out.kind,
            rank=out.rank,
            trace=steps,
            voiced=draft if spoken.by == "لسانه" else None,
            tick=after if after != before else None,
        )
    )
    # الحفظ بعد كل درس لا بعد كل جلسة: جوال يُقفل فجأةً لا ينتظر إذناً
    await child.save()
    wonder = child.wonders_about()
    await _verify_lesson(child)
    return wonder


# ————— لسانُه (`core/voice.py`) —————

#: مفتاحا اللسان في التخزين — خارج لقطة الدماغ: ضياعُهما لا يمسّ ما يعرفه
VOICE_OFF_KEY = "voice_off"
VOICE_LEARNED_KEY = "voice_learned"


async def _load_voice(storage: DescribedStorage) -> None:
    STATE.voice_off = (await storage.read(VOICE_OFF_KEY)) == "1"
    raw = await storage.read(VOICE_LEARNED_KEY)
    if raw:
        with contextlib.suppress(ValueError):
            voice.load_learned(json.loads(raw))


async def _load_life_settings(storage: DescribedStorage) -> None:
    """اختياراتُ الأب لحياته على الجوال، ثم الخدمةُ إن اختار «يعيش دائماً» — بايثون هو من يبدؤها لا Kotlin."""
    STATE.settings = LifeSettings.load(await storage.read(LIFE_SETTINGS_KEY))
    STATE.nightlog = NightLog.load(await storage.read(LIFE_LOG_KEY))
    _refresh_policy()
    if STATE.settings.always:
        notice = _android_notice()
        if notice is not None:
            with contextlib.suppress(Exception):
                notice.start()
                notice.update(_life_text())


async def _save_life_settings() -> None:
    if STATE.storage is not None:
        await STATE.storage.write(LIFE_SETTINGS_KEY, STATE.settings.dump())


def _life_card() -> dict[str, Any]:
    """ما تعرضه بطاقة «حياته على جوّالك» في «دماغه» — وما يعيده `/api/life/state`."""
    env = STATE.environment
    policy = STATE.policy
    deep = STATE.session.deep
    return {
        "on_android": env.known or _android_notice() is not None,
        "always": STATE.settings.always,
        "cellular": STATE.settings.cellular,
        "environment": env.describe_ar(),
        "known": env.known,
        "battery": env.battery,
        "charging": env.charging,
        "screen_on": env.screen_on,
        "metered": env.metered,
        "online": env.online,
        "can_study": policy.can_study,
        "blocked": policy.blocked_ar,
        "pulse_s": int(policy.pulse_s),
        "study_gap_s": int(policy.study_gap_s),
        "maintenance": policy.maintenance,
        "deep_running": deep.running,
        "deep_auto": STATE.deep_auto,
        "last_pulse": _day_time_ar(STATE.last_pulse_at),
        "last_sleep": STATE.session.last_sleep,
        "doing": _life_text(),
        # آخرُ لياليه مقيسةً (البند ٣٫١٠): الأحدثُ أوّلاً
        "nights": STATE.nightlog.describe_ar(),
    }


def _day_time_ar(at_s: float) -> str:
    """وقتٌ يُقرأ: «٠٣:١٤» — أو فارغٌ إن لم يقع بعد."""
    if at_s <= 0:
        return ""
    return datetime.fromtimestamp(at_s).strftime("%H:%M")


async def _speak(draft: Draft) -> Spoken:
    """يصوغ المسودّةَ بلسانه في خيطٍ جانبيّ (لا يُحبَس الخادم) — وإلا يقولها كما كتبها بروكا.
    وإن كان لسانُه يستيقظ (عادت الشاشة لتوّها: `LocalSpeaker.shown`) انتظره من مهلة الصياغة نفسها."""
    if STATE.voice_off:
        return Spoken(draft.text, "بروكا", "أطفأتَ لسانه")
    return await asyncio.to_thread(voice.speak_awake, draft)


def _voice_step(spoken: Spoken) -> TraceStep:
    """سطرُ الأثر الذي يقول من صاغ الجواب: لسانُه، أم بروكا ولماذا — بلا تجميل."""
    if spoken.by == "لسانه":
        said = "صاغ جوابَه نموذجٌ لغويٌّ على جوالك، وفُحص أنه لم يغيّر المعنى"
        return TraceStep("voice", "لسانه", f"{said} — {spoken.note}" if spoken.note else said, spoken.where, spoken.ms)
    return TraceStep("voice", "لسانه", f"قال ما كتبه بروكا كما هو — {spoken.note}", "none", spoken.ms)


async def _learn_voice(turn: Turn) -> None:
    """مدحٌ لجوابٍ صاغه لسانُه: تصير صياغتُه مثالاً يقلّده — تعلّمٌ بالأمثلة لا بالأوزان (`voice.learn`)."""
    if turn.voiced is None or STATE.storage is None:
        return
    if voice.learn(turn.voiced, turn.text):
        await STATE.storage.write(VOICE_LEARNED_KEY, json.dumps(voice.dump_learned(), ensure_ascii=False))


def _child_says(text: str, act: SpeechAct | None = None) -> None:
    STATE.session.turns.append(Turn(role="child", text=text, trace=(_act_step(act),) if act is not None else ()))


async def _execute(child: Zubair, act: SpeechAct) -> JSONResponse:
    """أمرٌ عرفه: ينفّذه إن قدر عليه، ويقول بصدقٍ إن لم يقدر. والقفلُ ممسوكٌ عند المنادي."""
    match act.action:
        case "ابحث":
            topic = act.topic
            if not topic:
                _child_says("عن ماذا أبحث؟", act)
                return await _reply("chat")
            _child_says(f"أبحث في ويكيبيديا عن «{topic}»… راجع تبويب «يقرأ».", act)
            STATE.session.reading.reset()
            STATE.session.reading.query = topic
            await _do_search(topic)
            return _jump_to_read()
        case "نم":
            # ينام كما كان يفعل زرُّ «نموّه» ثم يقول ما ثبّت
            result = await child.sleep(4)
            STATE.session.last_sleep = (
                f"أعاد {result.replayed} ذكرى، وثبّت {result.consolidated} حقيقة. "
                f"مفرداته {result.vocab_after} كلمة، وحقائقه {child.metrics.facts}." + _grew_text(result.grew)
            )
            _child_says(
                f"نمت. أعدتُ {result.replayed} ذكرى وثبّتُّ {result.consolidated} حقيقة." + _grew_text(result.grew),
                act,
            )
        case "فكّر":
            # مراجعةٌ لذاكرته تُعرَض ولا تُحفَظ — لا `hear` ولا ذكرى ولا كتابةَ في دماغه. وما وجده صفوفُ بيانات
            # لا حوارٌ مُسرَح (مبدأ «لا تمثيل»)، وأسئلتُه أسئلةٌ عن العالم لا عن نفسه.
            reflection = child.reflect()
            if reflection.empty:
                _child_says("ذاكرتي ما فيها شي للمراجعة لسا", act)
            else:
                found = "\n".join(f"• {line.kind}: {line.text}" for line in reflection.lines)
                if reflection.questions:
                    asks = "\n".join(f"• {question}" for question in reflection.questions)
                    found = f"{found}\n\nأسئلة:\n{asks}"
                _child_says(found, act)
        case "ادرس":
            if STATE.deep_task is not None and not STATE.deep_task.done():
                _child_says("أنا أصلاً أتعلّم الآن — قل «توقّف» متى شئت.", act)
            else:
                # أمرُه بأن يتعلّم **هو الإذن** كضغطة الزرّ في «جوعه»
                refused = await _begin_deep(child, study=_corpus_status()["ready"], allow=True)
                _child_says(refused or "بدأت أتعلّم وحدي — قل «توقّف» متى شئت.", act)
        case "توقّف":
            if STATE.deep_task is not None and not STATE.deep_task.done():
                STATE.deep_task.cancel()
                STATE.session.deep.running = False
                _child_says("وقفت.", act)
            else:
                _child_says("ما كنت أعمل شيئاً أتوقّف عنه.", act)
        case "قل":
            _child_says(act.topic or "ماذا أقول؟", act)
        case _:
            if child.broca.speaks_shami:
                _child_says(f"فهمت إنو أمر، بس ما بقدر عليه لسا. {CAN_DO_SHAMI}.", act)
            else:
                _child_says(f"فهمتُ أنه أمر، لكني لا أقدر عليه بعد. {CAN_DO}.", act)
    return await _reply("chat")


#: كيف يقول ما تعلّمه من تصحيح أبيه — وما كان يعرفه أصلاً
_CORRECTED_AS = {"سؤال": "كان سؤالاً", "أمر": "كان أمراً", "غيره": "لم يكن سؤالاً ولا أمراً"}
_KNOWN_AS = {"سؤال": "سؤال", "أمر": "أمر", "غيره": "ليس سؤالاً ولا أمراً"}


async def _corrected(child: Zubair, fix: Correction) -> JSONResponse:
    """صحّح أبوه نوعَ كلامه السابق: تعلّم منه (في `correct_speech_act`)، ويعيده الآن بنوعه الصحيح."""
    redo = fix.redo
    if not fix.changed:
        _child_says(f"أعرف أنه {_KNOWN_AS[redo.kind]}.", redo)
        return await _reply("chat")
    _child_says(f"فهمت — {_CORRECTED_AS[redo.kind]}.", redo)
    await child.save()
    if redo.kind == "أمر":
        return await _execute(child, redo)
    if redo.kind == "سؤال" or fix.previous.kind == "أمر":
        # سؤالٌ فهمه كلاماً فيُجاب الآن، وأمرٌ نفّذه وما كان أمراً فيُسمَع الآن كما قيل
        wonder = await _hear(child, redo.heard_as, redo)
        if wonder is False:
            return await _reply("chat", "تعثّر شيءٌ في دماغه", bad=True)
        return await _reply("chat", wonder=wonder or None)
    return await _reply("chat")


async def say_lookup(request: Request) -> JSONResponse:
    """يبحث بنفسه عن كلمةٍ وقف عندها في آخر جواب، **ويحفظها بنفسه** إن لم تخالف أباه.

    وطلبٌ ثانٍ لا واحد بقصد: لو جرى البحث داخل `/api/say` لانتظر الأبُ الشبكةَ
    قبل أن يقرأ جواب ابنه — واثنتا عشرة ثانيةً مهلةً على شبكةٍ بطيئة. فيصل
    الجوابُ أوّلاً، ثم يجيء «يدوّر…» تحته.

    وكان لا يحفظ حرفاً بلا ضغطة «احفظ» من أبيه. وقال الأب (2026-09-20): اجعل التعلّم تلقائياً لأنه يفشل.
    فصار يحفظ ما لم يخالف ولا يعرفه (`Zubair.auto_learn`)، وما خالف يُعرَض على أبيه بالزرّ كما كان.
    """
    word = (await _field(request, "word")).strip()
    if not word:
        return await _reply("chat")
    async with STATE.lock:
        child = STATE.require()
        found = await child.look_up(word)
        STATE.session.turns.append(Turn(role="child", text=found.said))
        saved = None
        try:
            # طلبه لكلمةٍ في الحوار: صادفه فيدخل معرفته — لا ينتظر في المكتبة (المرحلة ٤)
            saved = await child.auto_learn(found, encountered=True)
        except Exception:
            # حفظٌ تعثّر يعود زرَّ الإذن كما كان — لا يُضيّع ما وجده
            saved = None
        if saved:
            STATE.session.lookup = None
            STATE.session.turns.append(Turn(role="child", text=saved))
        else:
            # ولا يبقى في الحال إلا ما يُعرَض عليه إذنٌ فعلاً
            STATE.session.lookup = found if found.fact is not None else None
    return await _reply("chat", "حفظ ما وجد بنفسه — بوسم «المقروء»" if saved else None)


async def say_learn(request: Request) -> JSONResponse:
    """إذنُ الأب فيما وجده زبير بنفسه — أو ردُّه. وبلا هذا الإذن لا يُحفَظ شيء."""
    keep = (await _field(request, "keep")) == "1"
    async with STATE.lock:
        child = STATE.require()
        found = STATE.session.lookup
        STATE.session.lookup = None
        if found is None:
            return await _reply("chat", "ما عاد فيه شيءٌ معروض.", bad=True)
        if not keep:
            return await _reply("chat", "ما حُفظت — وما وجده يذهب مع الجلسة")
        STATE.session.turns.append(Turn(role="child", text=await child.learn(found, approved=True)))
    return await _reply("chat", "حُفظت بوسم «المقروء» — يقولها «أتوقّع»")


async def curious(request: Request) -> JSONResponse:
    """يفتح بابَه على الشبكة أو يغلقه — ويبقى على ما اختير بعد إغلاق التطبيق."""
    async with STATE.lock:
        child = STATE.require()
        on = not child.curious
        await child.be_curious(on)
        if not on:
            STATE.session.lookup = None
    return await _reply(
        "growth",
        "صار يبحث وحده حين يجهل" if on else "أُغلق بابُه على الشبكة — يقف ويسألك",
    )


async def judge(request: Request) -> JSONResponse:
    raw = await _field(request, "verdict")
    # وحكمٌ لا يُقرأ لا يُنفَّذ: قبولُ ما ليس مدحاً ولا تصحيحاً يعني وسماً
    # عشوائياً على ذكرى — أخطر من رفض الطلب.
    if raw not in ("praise", "correct"):
        return await _reply("chat", "حكمٌ لا يُقرأ", bad=True)
    verdict: Literal["praise", "correct"] = raw  # type: ignore[assignment]
    correction = await _field(request, "correction")
    async with STATE.lock:
        child = STATE.require()
        judged_tick = child.pending_tick  # يُقرأ قبل الحكم: الحكمُ يُسقط المعلَّق
        result = await child.judge(
            Feedback(verdict=verdict, correction=correction.strip() or None)
        )
        # يُلحَق الحكم بفقاعة الجواب المحكوم عليه بنبضته — لا بآخر ما قاله
        turn = _judged_turn(judged_tick)
        if turn is not None:
            turn.verdict = verdict
            turn.learned = list(result.learned)
            if verdict == "praise":
                await _learn_voice(turn)
        # وبالزرّ كما بالكلام: ردٌّ قصيرٌ على الحكم — إن كان على جوابٍ معلَّقٍ فعلاً (بلا معلَّقٍ لا حكمَ وقع)
        if judged_tick is not None:
            STATE.session.turns.append(Turn(role="child", text=child.verdict_reply(verdict, result)))
        await _verify_lesson(child)
    return await _reply("chat")


# ————— النوم والنسخ —————

#: نُسخٌ تلقائية داخل تخزين الدماغ نفسه — لا مجلد التنزيلات: هذه شبكةُ أمانٍ
#: صامتة، لا بديلاً عن زرّ «نزّل نسخة» اليدوي الذي يُخرج ملفّاً يملكه الأب.
#: واجهةُ استرجاعٍ منها في تبويب «نموّه» (`_auto_backups` و`/api/restore/auto`): كانت تُكتَب ولا يصل إليها الأبُ من
#: الشاشة أصلاً — أسبوعٌ من النسخ لا يُغني إن لم يُستطَع استرجاعُها.
AUTO_BACKUP_DATES_KEY = "auto_backup_dates"
#: نسخةُ **ما قبل الاسترجاع**: كلُّ استرجاعٍ يستبدل الدماغَ الحاضر كلَّه، فيُحفَظ الحاضرُ قبله. وبها يُتراجَع عن استرجاعٍ
#: خاطئ (يُعرَض في القائمة نفسها). واحدةٌ لا أكثر: الأحدثُ يحلّ محلّ الأقدم.
BEFORE_RESTORE_KEY = "before_restore_backup"
AUTO_BACKUP_KEY_PREFIX = "auto_backup_"
#: أسبوعٌ بين نسخةٍ وأخرى — يكفي ألّا يضيع أكثر من أسبوع تعلّمٍ عند كارثة،
#: ولا يُثقل التخزين بنسخةٍ عند كل فتحٍ يوميّ للتطبيق.
AUTO_BACKUP_EVERY_DAYS = 7
#: كم نسخةً تُستبقى — الأقدم يُحذَف تلقائياً كي لا ينمو التخزين بلا حدّ.
AUTO_BACKUP_KEEP = 3


def _backup_dates(raw: str | None) -> list[str]:
    """سجلُّ تواريخ النسخ التلقائية: ما كان فيه تاريخاً صحيحاً وحده، وسجلٌّ تالفٌ فارغ.

    كان يُقبَل أيُّ عنصر، فسجلٌّ فيه `null` أو رقمٌ يرمي `TypeError` في `date.fromisoformat` — داخل `lifespan`،
    **فلا يقلع التطبيق**، ولأن السجلّ لا يُعاد كتابته لم يكن يقلع أبداً بعدها (قِيس 2026-09-23).
    """
    try:
        dates = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        return []
    kept: list[str] = []
    for stamp in dates if isinstance(dates, list) else []:
        if not isinstance(stamp, str):
            continue
        try:
            date.fromisoformat(stamp)
        except ValueError:
            continue
        kept.append(stamp)
    return kept


async def _maybe_auto_backup(storage: DescribedStorage, child: Zubair) -> None:
    """نسخةٌ داخلية تلقائية عند فتح التطبيق، إن مرّ أسبوعٌ على آخر واحدة.

    وعطبٌ في قراءة سجلّ التواريخ (ملفٌّ محفوظ بصيغةٍ قديمة أو تالف) لا يُسقط
    شيئاً: يُقرأ كأنه لا نسخة سابقة، فتُكتب نسخةٌ جديدة اليوم — والزيادة هنا
    أرخص من فقدان النسخ التلقائية صامتة.
    """
    dates = _backup_dates(await storage.read(AUTO_BACKUP_DATES_KEY))

    today = datetime.now(UTC).date()
    if dates and (today - date.fromisoformat(dates[-1])).days < AUTO_BACKUP_EVERY_DAYS:
        return

    stamp = today.isoformat()
    await storage.write(f"{AUTO_BACKUP_KEY_PREFIX}{stamp}", child.serialize())
    dates.append(stamp)
    while len(dates) > AUTO_BACKUP_KEEP:
        oldest = dates.pop(0)
        await storage.remove(f"{AUTO_BACKUP_KEY_PREFIX}{oldest}")
    await storage.write(AUTO_BACKUP_DATES_KEY, json.dumps(dates))


async def _auto_backups(storage: DescribedStorage | None) -> list[dict[str, str | int]]:
    """النسخُ الداخلية القابلة للاسترجاع، الأحدثُ أولاً: `[{key, label, kb}]`.

    والمفتاحُ ما يُرسَل إلى `/api/restore/auto`: تاريخُ النسخة الأسبوعية، أو `before` لنسخة ما قبل آخر استرجاع.
    وسجلُّ التواريخ التالف يُقرأ كأنه فارغ: القائمةُ تخلو ولا تُسقط اللوحة.
    """
    if storage is None:
        return []
    rows: list[dict[str, str | int]] = []
    for stamp in reversed(_backup_dates(await storage.read(AUTO_BACKUP_DATES_KEY))):
        raw = await storage.read(f"{AUTO_BACKUP_KEY_PREFIX}{stamp}")
        if raw:
            rows.append({"key": stamp, "label": f"نسخةٌ تلقائية — {stamp}", "kb": max(1, len(raw) // 1024)})
    before = await storage.read(BEFORE_RESTORE_KEY)
    if before:
        rows.append({"key": "before", "label": "ما قبل آخر استرجاع", "kb": max(1, len(before) // 1024)})
    # ونقطتا الدبقيّات (`core/glia.py`): آخرُ نقطةٍ سليمة، وما قبل آخر تنظيف
    lkg = await storage.read(GLIA_LKG_KEY)
    if lkg:
        rows.append({"key": "lkg", "label": "آخر نقطةٍ سليمة (راجع نفسه فوجدها نظيفة)", "kb": max(1, len(lkg) // 1024)})
    cleaned = await storage.read(GLIA_BEFORE_KEY)
    if cleaned:
        rows.append({"key": "clean", "label": "ما قبل آخر تنظيف", "kb": max(1, len(cleaned) // 1024)})
    # ونسخةُ ما قبل الأساس الفصيح: كُتبت قبل أن يُسقَط موروثُه القديم (`Zubair.renew_heritage`)
    old_base = await storage.read(HERITAGE_BACKUP_KEY)
    if old_base:
        rows.append({"key": "foundation", "label": "ما قبل الأساس الفصيح", "kb": max(1, len(old_base) // 1024)})
    # ودماغٌ لم يُقرأ عند الفتح فحُفظ جانباً (`UNREADABLE_KEY`): يُعرَض ليُستعاد متى صار يُقرأ (تحديثُ التطبيق مثلاً)
    lost = await storage.read(UNREADABLE_KEY)
    if lost:
        rows.append({"key": "unreadable", "label": "دماغٌ لم يُقرأ عند الفتح", "kb": max(1, len(lost) // 1024)})
    return rows


def _backup_key(key: str) -> str:
    """مفتاحُ التخزين لما يُرسَل إلى `/api/restore/auto`."""
    if key == "before":
        return BEFORE_RESTORE_KEY
    if key == "foundation":
        return HERITAGE_BACKUP_KEY
    if key == "lkg":
        return GLIA_LKG_KEY
    if key == "clean":
        return GLIA_BEFORE_KEY
    if key == "unreadable":
        return UNREADABLE_KEY
    return f"{AUTO_BACKUP_KEY_PREFIX}{key}"


async def restore_auto(request: Request) -> JSONResponse:
    """يستعيد الدماغَ من نسخةٍ تلقائية داخلية — بعد أن يُحفَظ الحاضرُ نسخةَ ما قبل الاسترجاع."""
    key = (await _field(request, "date")).strip()
    async with STATE.lock:
        child = STATE.require()
        storage = STATE.storage
        if storage is None or key not in {row["key"] for row in await _auto_backups(storage)}:
            return await _reply("growth", "ما لقيتُ هذه النسخة.", bad=True)
        source = _backup_key(key)
        raw = await storage.read(source)
        if not raw:
            return await _reply("growth", "النسخةُ فارغة.", bad=True)
        # الحاضرُ يُحفَظ **قبل** أن يُمَسّ، وبعد أن قُرئت النسخةُ المطلوبة (فاسترجاعُ «ما قبل» لا يمحو مصدرَه)
        current = child.serialize()
        try:
            await child.adopt(raw)
        except Exception:
            # `adopt` لا يمسّ الدماغ إن رفض (`Zubair._restore` ذرّيّ)، فأيُّ عطبٍ هنا رفضٌ لا نصفُ استرجاع
            return await _reply("growth", "النسخةُ لا تصلح: إصدارها لا يطابق دماغه الحاضر.", bad=True)
        await storage.write(BEFORE_RESTORE_KEY, current)
        if key == "unreadable":
            await storage.remove(UNREADABLE_KEY)  # قُرئ أخيراً: لا يبقى معروضاً «لم يُقرأ»
        STATE.session.turns.clear()
        STATE.session.last_sleep = "استُعيد دماغه من نسخةٍ تلقائية."
    return await _reply("growth", "استُعيد دماغه من النسخة")


async def sleep(request: Request) -> JSONResponse:
    async with STATE.lock:
        child = STATE.require()
        result = await child.sleep(4)
        STATE.session.last_sleep = (
            f"أعاد {result.replayed} ذكرى، وثبّت {result.consolidated} حقيقة. "
            f"مفرداته {result.vocab_after} كلمة، وحقائقه {child.metrics.facts}." + _grew_text(result.grew)
        )
    return await _reply("growth", "نام فثبّت ما تعلّمه")


# ————— جهازُه العصبي: تجربةٌ تُحسَب (تبويب «دماغه») —————


async def nerves_run(request: Request) -> JSONResponse:
    """يُشغّل تجربةً من تجارب الجهاز العصبي في خيطٍ جانبي — تحسب ثوانيَ ولا تحبس الخادم، ولا تمسّ حالَ زبير."""
    child = STATE.require()
    key = await _field(request, "key")
    if key not in nerve_catalogue.BY_KEY:
        return await _reply("brain", "لا تجربةَ بهذا الاسم", bad=True)
    if child.nervous.running is not None:
        return await _reply("brain", "تجربةٌ أخرى تُحسَب الآن — انتظرها", bad=True)
    child.nervous.running = key
    try:
        report = await asyncio.to_thread(child.nervous.experiment, key)
    except Exception as error:  # عطبُ تجربةٍ يُقال ولا يُسقط التطبيق
        child.nervous.running = None
        return await _reply("brain", f"تعذّرت التجربة: {error}", bad=True)
    return await _reply("brain", f"حُسبت «{report.title}» في {report.elapsed_s} ث")


def _grew_text(grew: list[str]) -> str:
    """ما نما من شبكاته أو قُصّ في النومة — يُلحَق بخبرها، ولا شيءَ إن لم يقع (أكثرُ النومات)."""
    return (" " + "، و".join(grew) + ".") if grew else ""


# ————— لسانُه: تنزيلُه وإطفاؤه ونسيانُ ما تعلّمه (تبويب «دماغه») —————


async def voice_download(request: Request) -> JSONResponse:
    """يبدأ تنزيلَ نموذج لسانه (٢٫٦ غيغابايت، مرّةً واحدة) — بضغطة الأب وحدها، على Wi-Fi أو باقة الجوال
    (طلبُه 2026-10-08)، وينقل إلى الباقة تنزيلاً قديماً واقفاً ينتظر Wi-Fi. و`cellular=0` يُبقيه على Wi-Fi."""
    cellular = (await _field(request, "cellular")) != "0"
    said = await asyncio.to_thread(voice.download, cellular)
    return await _reply("brain", said)


async def voice_status(request: Request) -> JSONResponse:
    """تحديثُ البطاقة وحدها — تسأله الواجهةُ كلَّ بضع ثوانٍ ما دام يُنزَّل أو يستيقظ."""
    return await _reply("brain")


async def voice_toggle(request: Request) -> JSONResponse:
    STATE.voice_off = not STATE.voice_off
    if STATE.storage is not None:
        await STATE.storage.write(VOICE_OFF_KEY, "1" if STATE.voice_off else "0")
    return await _reply("brain", "أطفأتُ لسانه — يقول ما يكتبه بروكا" if STATE.voice_off else "شغّلتُ لسانه")


async def voice_remove(request: Request) -> JSONResponse:
    """يحذف النموذجَ من الجوال — ودماغُه لا يتغيّر فيه حرف: ما يعرفه في فصوصه لا في لسانه."""
    removed = await asyncio.to_thread(voice.remove)
    return await _reply("brain", "حذفتُ لسانه من الجوال" if removed else "ما كان هناك ما يُحذف", bad=not removed)


async def voice_forget(request: Request) -> JSONResponse:
    """يُنسيه ما تعلّمه لسانُه من مدحك — الأمثلةُ وحدها، لا شيء من دماغه."""
    voice.forget_learned()
    if STATE.storage is not None:
        await STATE.storage.remove(VOICE_LEARNED_KEY)
    return await _reply("brain", "نسي لسانُه ما تعلّمه من مدحك")


async def backup(request: Request) -> Response:
    child = STATE.require()
    stamp = datetime.now(UTC).date().isoformat()
    return Response(
        content=child.serialize(),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="zubair-brain-{stamp}.json"'},
    )


async def restore(request: Request) -> JSONResponse:
    upload = await _upload(request, "file")
    if upload is None:
        return await _reply("growth", "ما وصلني ملف.", bad=True)
    async with STATE.lock:
        child = STATE.require()
        current = child.serialize()
        try:
            raw = (await upload.read()).decode("utf-8")
            await child.adopt(raw)
        except Exception:
            # كانت `TypeError` (`"verdicts": 5`) تمرّ فيردّ الخادم ٥٠٠ بعد أن صفّر أرقامه. و`adopt` ذرّيٌّ الآن: الرفضُ لا يمسّ شيئاً
            return await _reply("growth", "الملف لا يصلح: ليس نسخة دماغ زبير.", bad=True)
        # وكلُّ استرجاعٍ يستبدل الحاضرَ كلَّه: يُحفَظ قبله ليُتراجَع عنه (`BEFORE_RESTORE_KEY`)
        if STATE.storage is not None:
            await STATE.storage.write(BEFORE_RESTORE_KEY, current)
        STATE.session.turns.clear()
        STATE.session.last_sleep = "استُعيد دماغه من النسخة."
    return await _reply("growth", "استُعيد دماغه من النسخة")


# ————— القراءة —————


def _show(result: WebReport, topic: str) -> None:
    """يعرض ما فهمه من مقالة — جاءت من الشبكة أو من مكتبته سواء."""
    r = STATE.session.reading
    if result.warning or not result.report.understood:
        r.warning = result.warning or "ما فهمتُ من المقالة حقيقةً واحدة. جرّب موضوعاً آخر."
        r.stage = "idle"
        return
    r.report = result.report
    r.facts = list(result.report.understood)
    r.source = result.source
    r.warning = None
    r.stage = "review"
    # وصورةُ المقالة معها: لا تُجلَب هنا بل يُحفَظ رابطُها، فتُطلَب من الصفحة
    # بعد أن تُرسَم. وإلا لانتظر الأب جلبَ صورةٍ قبل أن يرى حرفاً ممّا فهمه.
    r.image = result.image
    r.image_name = result.title or result.topic or topic
    r.picture = None
    r.saw = None
    # تنتظر إذنه: تدخل المكتبة مع ما يُجيزه من حقائقها لا قبله
    r.pending = Article(
        topic=result.topic or topic,
        title=result.title or topic,
        source=result.source,
        text=result.text,
        facts=0,
        at=datetime.now(UTC).timestamp() * 1000,
    )


async def _do_search(topic: str) -> None:
    _show(await STATE.require().web_search(topic), topic)


def _do_recall(topic: str) -> None:
    """يفتح مقالةً من مكتبته بلا شبكة — ما قُرئ مرّةً لا يُجلَب ثانيةً."""
    stored = STATE.require().library.recall(topic)
    if stored is None:
        STATE.session.reading.warning = f"ما عندي في مكتبتي شيءٌ عن «{topic}»."
        STATE.session.reading.stage = "idle"
        return
    _show(STATE.require().reread(stored), stored.topic)


def _do_study(text: str, source: str | None = None) -> None:
    child = STATE.require()
    r = STATE.session.reading
    report = child.study(text)
    r.report = report
    r.facts = list(report.understood)
    r.source = source
    if report.understood:
        r.stage = "review"
    else:
        r.stage = "saved"
        r.note = (
            "ما فهمتُ من هذا النصّ حقيقةً واحدة. جرّب نصّاً فيه جملٌ تعريفية "
            "مثل «النمر حيوان مفترس»."
        )


# ————— عينُه: من صورةٍ على الشبكة إلى شكلٍ في قشرته —————
#
# ولماذا مسـاران لا واحد: فكُّ JPEG في بايثون يحتاج مكتبةً بامتدادٍ أصليّ، ولا
# عجلةَ لها في مستودع Chaquopy — وقد سقط بناءُ التطبيق من قبلُ على مثلها. وجهازُ
# العرض متصفّحٌ كامل يفكّها بلا مكتبة. فالأوّل يُسلّمه الملفَّ **من أصلنا نحن**
# (وصورةٌ من أصلٍ آخر تُلوّث `canvas` فيمتنع `getImageData`)، والثاني يستقبل
# البكسلات خاماً. ولا اعتمادية جديدة في التطبيق كلِّه.


async def see_picture(request: Request) -> Response:
    """يُسلّم صورة المقالة للصفحة — يجلبها مرّةً ويحفظها لما بعدها.

    ————— واسمُ المقالة في الرابط، وهو ليس زينة —————

    كان الرابط `/api/see/picture` وحده لكلّ مقالة، وعليه ترويسةُ تخزين. فبُحث
    عن «أسد» بعد «قط»، فأعاد المتصفّح **صورة القطط من مخزنه** — والكارثةُ
    ليست في الشاشة: البكسلاتُ التي مضت إلى قشرته كانت قططاً، فقُرن شكلُ القطط
    باسم «أسد» في دماغه. أي أن عطبَ تخزينٍ في المتصفّح صار **معرفةً كاذبة في
    الطفل**.

    فصار الاسمُ في الرابط، ويُقابَل بما في الجلسة: رابطٌ لا يُطابقها لا يُخدَم
    بحال. فلا يُخزَّن مكانَ غيره، ولا يُسلَّم شيءٌ باسمٍ ليس له.

    ————— وما جُلب يُقابَل ثانيةً قبل أن يُكتب —————

    والجلبُ ثوانٍ على الشبكة بلا قفل، وفيها قد يبحث الأبُ عن غيره (`_show` يُبدّل الاسمَ والرابطَ ويُفرغ الصورة).
    فكان ما رجع يُكتب في الجلسة كيفما كان: صورةُ «قط» تُحفَظ تحت «أسد»، ثم يُخدَم منها طلبُ «أسد» — فتُقرَن القططُ
    باسم الأسد في قشرته، وهو العطبُ نفسُه الذي وُضع الاسمُ في الرابط لأجله. فما جُلب يبقى في يد هذا الطلب، ولا يُكتب
    ولا يُسلَّم إلا إن بقيت المقالةُ هي هي (اسمُها ورابطُ صورتها).
    """
    r = STATE.session.reading
    asked = request.query_params.get("of", "")
    if not r.image or not r.image_name:
        return PlainTextResponse("لا صورة", status_code=404)
    if asked != r.image_name:
        return PlainTextResponse("ليست صورةَ ما يُقرأ الآن", status_code=404)
    picture = r.picture
    if picture is None:
        wanted = (r.image_name, r.image)
        picture = await ArticleEyes().picture(*wanted)
        now = STATE.session.reading
        if now is not r or (now.image_name, now.image) != wanted:
            return PlainTextResponse("ليست صورةَ ما يُقرأ الآن", status_code=404)
        if picture is None:
            return PlainTextResponse("تعذّر جلب الصورة", status_code=502)
        r.picture = picture
    return Response(
        picture.data,
        media_type=picture.mime,
        # ويبقى التخزين نافعاً بعد أن صار الرابط خاصّاً بمقالته: الصفحةُ تُعاد
        # رسمُها مع كل جواب، فلا تُجلَب الصورةُ من الشبكة في كل مرّة.
        headers={"Cache-Control": "private, max-age=300"},
    )


async def see(request: Request) -> JSONResponse:
    """ينظر: بكسلاتٌ فكّها المتصفّح، واسمٌ يُقرَن بها.

    ولا يُدَّعى ما لم يقع: منظرٌ مسطّحٌ أو مظلم يُردّ ويُقال إنه رُدّ، ولا
    يُحسَب اسماً مرئياً تعلّمه.
    """
    name = (await _field(request, "name")).strip()
    width = await _int_field(request, "width", 0)
    height = await _int_field(request, "height", 0)
    raw = await _field(request, "pixels")
    if not name or not raw:
        return await _reply("read")

    try:
        pixels = base64.b64decode(raw, validate=True)
    except (ValueError, binascii.Error):
        return await _reply("read", "بكسلاتٌ لا تُقرأ.", bad=True)

    frame = frame_from_rgba(width, height, pixels)
    if frame is None:
        return await _reply("read", "ما وصلني منظرٌ صحيح.", bad=True)

    async with STATE.lock:
        child = STATE.require()
        looked = child.look_at(name, frame)
        r = STATE.session.reading
        if not looked.learned:
            r.saw = f"نظر إلى صورة «{name}» فلم يجد فيها شكلاً — لم يتعلّم منها شيئاً."
        elif looked.knew == name:
            r.saw = f"رآها وعرفها: «{name}» — فثبّت ما عنده عنها."
        elif looked.knew:
            r.saw = f"رآها وظنّها «{looked.knew}»، فسُمّيت له «{name}» — وصحّح."
        else:
            shapes = counted(
                looked.known_count,
                "شكلٌ واحد يعرفه بعينه",
                "شكلان يعرفهما بعينه",
                "أشكالٍ يعرفها بعينه",
                "شكلاً يعرفها بعينه",
            )
            r.saw = f"رأى «{name}» أوّل مرّة، وصار يعرف شكلها. وعنده الآن {shapes}."
        await child.save()
    return await _reply("read")


async def read_search(request: Request) -> JSONResponse:
    topic = (await _field(request, "query")).strip()
    if not topic:
        return await _reply("read")
    async with STATE.lock:
        STATE.session.reading.reset()
        STATE.session.reading.query = topic
        await _do_search(topic)
    return await _reply("read")


async def read_text_endpoint(request: Request) -> JSONResponse:
    body = (await _field(request, "text")).strip()
    if not body:
        return await _reply("read")
    async with STATE.lock:
        STATE.session.reading.reset()
        _do_study(body)
    return await _reply("read")


#: أدنى ثقةٍ لما تقرؤه عينُه يُبنى عليها فهم. دونها لا يُقدَّم ركامُ حروفٍ على أنه قراءة
#: (وهو أسوأ ما يفعله قارئ: يُخرج شيئاً فيبدو أنه قرأ).
#:
#: والرقمُ مقيسٌ لا مخمَّن: صفحتان معلومتا النصّ دُهورتا بضجيجٍ وضبابيةٍ وتصغيرٍ حتى ضاعت
#: (٢٤ حالة، بالأوزان المشحونة). فكانت ثقةُ ٠٫٩٢ فأكثر ↔ CER ≤ ٠٫٠٤، و٠٫٨٩٨ ↔ ٠٫١٥، و٠٫٨٤٦ ↔
#: ٠٫٣٦، وما دون ٠٫٧٠ ↔ CER ≥ ٠٫٨٣. فالعتبةُ ٠٫٨٥ تقبل ما أخطأ دون الرُّبع وتردّ ما فوقه في
#: كلّ ما جُرِّب. **وليست ضماناً**: صفحةٌ ٢٢ بكسلاً بميل ١٫٢° وJPEG رديء قرأتها بثقة ٠٫٧٧
#: وخطأ ٠٫٨٣ (رُدّت بالعتبة، لكنّ الثقةَ كانت أعلى من صدقها). والأبُ يرى أوّل سطرٍ قرأه.
EYE_MIN_CONFIDENCE = 0.85


def _study_and_tell(label: str, text: str, source: str, warning: str | None, how: str) -> None:
    """يفهم النصَّ الذي قُرئ بأيّ طريقٍ، ويقول للأب ما جرى في الحوار."""
    r = STATE.session.reading
    _do_study(text, source=source)
    # التحذير يبقى مع النتيجة: قارئٌ عجز عن نصف الملف يجب أن يقول ذلك
    r.warning = warning
    if r.stage == "review" and r.report is not None:
        sentences = counted(r.report.sentences, "جملةً واحدة", "جملتين", "جمل", "جملةً")
        said = (
            f"قرأتُ «{label}» {how}: {sentences}، فهمتُ منها {len(r.facts)}. "
            "عرضتُ عليك ما فهمتُه في تبويب «يقرأ» لتُجيز منه."
        )
    else:
        # وتبقى الطريقةُ مذكورة: الأبُ يعرف أنّ العين نظرت وما فهمت، لا أنّ شيئاً لم يجرِ
        said = f"قرأتُ «{label}» {how}. " + (r.note or "ما فهمتُ من الملف حقيقةً واحدة.")
    if warning:
        said = f"{said} {warning}"
    STATE.session.turns.append(Turn(role="child", text=said))


async def say_pdf(request: Request) -> JSONResponse:
    """يقرأ ملفَّ PDF أُرفق من شريط الحوار — **بعينه** إن كانت صفحاتُه صوراً.

    كان لهذا تبويبٌ يُفتَح له، وصار الملفُّ كلاماً يُقال في الحوار كسائر ما يُقال:
    يُرى في مجرى الأب، ويجيبه ابنُه فيه بما جرى.

    والطريقُ اثنان، ويُقال للأب أيُّهما جرى:
      • **صفحاتٌ هي صور** (ملفٌّ ممسوح): تُستخرَج الصور، ويفكّها المتصفّح، وتُقرأ
        حروفُها بعينه صفحةً صفحة (`/api/scan/read`). وهذا الطلبُ يبدأ ذلك فقط.
      • **ملفٌّ نصّيٌّ بلا صور**: لا شيء يُرى، فيُقرأ النصُّ المضمَّن كما كان.

    أمّا **الإجازة** فتبقى في «يقرأ» بأدواتها (يشطب، ويرى ما يخالف ما علّمه) —
    الحوارُ لا يحفظ شيئاً، ولا يُكرَّر فيه ما بُني هناك.
    """
    upload = await _upload(request, "file")
    if upload is None:
        return await _reply("chat", "ما وصلني ملف.", bad=True)
    label = upload.filename or "ملف PDF"

    async with STATE.lock:
        child = STATE.require()
        turns = STATE.session.turns
        turns.append(Turn(role="father", text=f"📎 {label}"))
        # وعرضٌ لم يُجَب عنه يسقط بأوّل كلامٍ جديد — والملفُّ كلام (انظر `say`)
        STATE.session.lookup = None
        r = STATE.session.reading
        r.reset()
        try:
            data = await upload.read()
            pdf = await child.read_file(data)
            seen = child.scan_pages(data)
        except Exception:
            turns.append(Turn(role="child", text="ما قدرت أفتح هذا الملف على هذا الجهاز."))
            return await _reply("chat", "تعذّر فتح الملف", bad=True)

        if seen.images and child.can_read_print:
            r.file_label = label
            r.pages = seen.images
            r.page_readings = [None] * len(seen.images)
            r.text_layer = pdf if pdf.text.strip() else None
            r.scan_token = secrets.token_hex(8)
            pages = counted(len(seen.images), "صفحةٌ واحدة", "صفحتان", "صفحات", "صفحةً")
            turns.append(
                Turn(role="child", text=f"أنظر إلى «{label}» — {pages}. يقرؤها قارئُ الحروف صفحةً صفحة…")
            )
            return await _reply("chat", scan=len(seen.images), scan_token=r.scan_token)

        if not pdf.text.strip():
            said = pdf.warning_ar or "لم أجد في الملف نصّاً أقرؤه."
            if seen.unsupported:
                kinds = "، ".join(sorted(set(seen.unsupported)))
                said = (
                    f"صفحاتُ الملف صورٌ بترميزٍ لا يفكّه المتصفّح ولا أفكّه ({kinds}) — "
                    "فلا يصلها قارئُ الحروف. الصق نصّه بدل الملف."
                )
            elif seen.images:
                said = "صفحاتُ الملف صور، لكنّ قارئ الحروف بلا أوزانٍ في هذا التطبيق فلا تُقرأ."
            turns.append(Turn(role="child", text=said))
            return await _reply("chat")

        _study_and_tell(
            label,
            pdf.text,
            f"ملف PDF — {pdf.pages_with_text} من {pdf.pages} صفحة",
            pdf.warning_ar,
            "من نصّه المضمَّن (ما فيه صورُ صفحاتٍ لأنظر إليها)",
        )
    return _jump_to_read()


async def scan_page(request: Request) -> Response:
    """صورةُ صفحةٍ من الملف الذي يُقرأ الآن — يفكّها المتصفّح ويردّ رماديَّها إلى `scan_read`.

    و`t` رمزُ الملفّ الذي تقرؤه الصفحة (`ReadingSession.scan_token`): صفحةٌ تطلبها قراءةُ ملفٍّ سبقه لا تُخدَم من الجديد.
    """
    r = STATE.session.reading
    try:
        index = int(request.query_params.get("i", "-1"))
    except ValueError:
        index = -1
    if not r.scan_token or request.query_params.get("t", "") != r.scan_token:
        return PlainTextResponse("ليست صفحةً من الملف الذي يُقرأ الآن", status_code=404)
    if not 0 <= index < len(r.pages):
        return PlainTextResponse("لا صفحة", status_code=404)
    page = r.pages[index]
    return Response(page.data, media_type=page.mime, headers={"Cache-Control": "no-store"})


#: أكبرُ صفحةٍ تُقبَل بكسلاتُها: A4 بدقّة ٦٠٠ نقطة في البوصة نحو ٣٥ مليوناً. وما فوقها ليس صفحة.
MAX_SCAN_PIXELS = 40_000_000


def _decode_pixels(raw: bytes, width: int, height: int) -> np.ndarray | None:
    """رماديُّ الصفحة من جسده المرسَل (مضغوطاً بـgzip عادةً، وخاماً من متصفّحٍ بلا `CompressionStream`)، أو `None`.

    يُفكّ **إلى قدر ما تُعلنه أبعادُه لا أكثر**: كان `gzip.decompress` يفكّ كلَّ ما يصله، فمبتورٌ يرمي `EOFError` (لا
    `OSError`) فيردّ الخادم ٥٠٠، وقليلٌ مضغوطٌ يُفكّ إلى غيغابايتات قبل أن يُقاس طولُه.
    """
    expected = width * height
    if width <= 0 or height <= 0 or expected > MAX_SCAN_PIXELS:
        return None
    try:
        if raw[:2] == b"\x1f\x8b":
            raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, expected + 1)
        if len(raw) != expected:
            return None
        return np.frombuffer(raw, np.uint8).reshape(height, width)
    except (OSError, ValueError, EOFError, zlib.error):
        return None


async def scan_read(request: Request) -> JSONResponse:
    """يقرأ صفحةً واحدة بعينه: يصله رماديُّها مضغوطاً (gzip) بعد أن فكّها المتصفّح.

    وحين تكتمل الصفحاتُ كلُّها يُبنى الفهمُ من مجموع ما قرأ. وقبلها يُردّ تقدّمٌ
    صغيرٌ لا لوحةً: اللوحةُ تُعاد بعد القراءة كلِّها لا بعد كل صفحة.

    ————— وصفحةٌ من ملفٍّ سبقه لا تُقرأ في مكان صفحةٍ من الجديد —————

    أُرفق ملفٌّ ثانٍ والأولُ ما زال يُقرأ: `say_pdf` يُبدّل الصفحاتِ، وحلقةُ الصفحة للأول ما زالت ترسل رماديَّ صفحاته
    بأرقامها — فكانت تُقرأ قراءاتٍ للملف الثاني، ويُبنى فهمُه (ويُعرَض للإجازة باسمه) من حروف الأول. فكلُّ صفحةٍ تحمل
    رمزَ ملفّها (`token`)، وما لا يطابق رمزَ الملف الحاضر يُردّ `stale` ولا يمسّ شيئاً، فتقف حلقتُه بصمت.
    """
    index = await _int_field(request, "page")
    width = await _int_field(request, "width", 0)
    height = await _int_field(request, "height", 0)
    token = await _field(request, "token")
    upload = await _upload(request, "pixels")

    async with STATE.lock:
        child = STATE.require()
        r = STATE.session.reading
        if not r.scan_token or token != r.scan_token:
            return JSONResponse({"stale": True})
        if not 0 <= index < len(r.pages) or upload is None or width <= 0 or height <= 0:
            return await _reply("chat", "صفحةٌ لا تُقرأ.", bad=True)
        gray = _decode_pixels(await upload.read(), width, height)
        if gray is None:
            return await _reply("chat", "بكسلاتٌ لا تُقرأ.", bad=True)

        # ثقيلةٌ (ثوانٍ على جوال): خارج حلقة الأحداث كي لا يتجمّد الخادم كلُّه
        r.page_readings[index] = await asyncio.to_thread(child.read_scan, gray)
        left = sum(1 for x in r.page_readings if x is None)
        if left:
            return JSONResponse({"progress": f"قرأ {len(r.pages) - left} من {len(r.pages)}"})
        return await _finish_scan()


async def _finish_scan() -> JSONResponse:
    """اكتملت الصفحات: يُبنى الفهمُ من مجموع ما قرأته العين — أو يُقال إنها لم تقرأ ما يُوثَق به."""
    r = STATE.session.reading
    turns = STATE.session.turns
    label = r.file_label
    readings = [p for p in r.page_readings if p is not None]
    lines = [ln for p in readings for ln in p.lines]
    text = " ".join(lines)
    weights = [max(1, len(t)) for p in readings for t in p.lines]
    confs = [c for p in readings for c in p.confidences]
    confidence = float(np.average(confs, weights=weights)) if confs else 0.0
    percent = round(confidence * 100)
    layer = r.text_layer
    pages = len(r.pages)
    r.pages, r.page_readings, r.text_layer = [], [], None  # الصورُ تُترَك: ثقيلةٌ ولا حاجة لها
    r.scan_token = ""  # وانتهى هذا الملف: صفحةٌ تصل منه بعد الآن قديمة

    if len(text) >= 20 and confidence >= EYE_MIN_CONFIDENCE:
        pages_ar = counted(pages, "صفحةٍ واحدة", "صفحتين", "صفحات", "صفحةً")
        lines_ar = counted(len(lines), "سطرٍ واحد", "سطرين", "أسطر", "سطراً")
        _study_and_tell(
            label,
            text,
            f"ملف PDF — قرأه بعينه: {pages_ar}، {lines_ar}، ثقته {percent}٪",
            None,
            f"بقارئ الحروف ({pages_ar}، {lines_ar}، وثقةُ القراءة {percent}٪)",
        )
        # وأوّلُ ما قرأ يُعرَض كما قرأه: الأبُ يحكم على العين بنظره لا بنسبةٍ تُقال له
        turns[-1].text += f" وأوّلُ سطرٍ قرأتُه: «{lines[0][:70]}»."
        return _jump_to_read()

    # ما قرأته العينُ لا يُوثَق به. فإن كان في الملف نصٌّ مضمَّن رُجع إليه ويُقال ذلك،
    # وإلا لا يُبنى فهمٌ على ركام — ويُعرَض على الأب ما قرأ ليحكم بنفسه.
    if layer is not None:
        _study_and_tell(
            label,
            layer.text,
            f"ملف PDF — {layer.pages_with_text} من {layer.pages} صفحة",
            layer.warning_ar,
            f"من نصّه المضمَّن (قارئُ الحروف ما قرأ منه ما يُوثَق به — ثقةُ القراءة {percent}٪)",
        )
        return _jump_to_read()

    said = f"«{label}»: قارئُ الحروف ما قرأ منه ما يُوثَق به (ثقةُ القراءة {percent}٪)."
    if lines:
        said += f" وأوّلُ ما قرأه: «{lines[0][:60]}»."
    said += " " + next(
        (p.warning_ar for p in readings if p.warning_ar),
        "الصق نصّه بدل الملف، أو جرّب مسحاً أوضح.",
    )
    turns.append(Turn(role="child", text=said))
    return await _reply("chat")

async def read_toggle(request: Request) -> JSONResponse:
    index = await _int_field(request, "index")
    async with STATE.lock:
        facts = STATE.session.reading.facts
        if 0 <= index < len(facts):
            facts[index].accepted = not facts[index].accepted
    return await _reply("read")


async def read_absorb(request: Request) -> JSONResponse:
    async with STATE.lock:
        child = STATE.require()
        r = STATE.session.reading
        learned, words = await child.absorb(r.facts, encountered=True)
        # ضغطةُ «احفظ» شهادةُ الأب على ما أجازه: لا تحجره الدبقيّاتُ بعدها (`Credibility.corroborated`)
        for fact in r.facts:
            if fact.accepted:
                child.credibility.corroborated(child.parietal.key_of(fact.subject), (FATHER_WITNESS,))
        shelved = ""
        # والمقالةُ تدخل مكتبته بالإذن نفسه: ضغطةُ «احفظ» إذنٌ بها وبحقائقها.
        # وتدخل ولو لم يُجَز منها شيء — أبٌ شطب كلَّ ما فُهم قد يُراجعه غداً،
        # ولا يُعاد الجلب لأجل ذلك.
        if r.pending is not None:
            await child.shelve(replace(r.pending, facts=learned))
            shelved = f" والمقالة في مكتبته: {child.library.count} مقالة."
            r.pending = None
        r.note = (
            f"لم تُجِز شيئاً، فلم تُحفظ حقيقة.{shelved}"
            if learned == 0
            else (
                f"حفِظ {learned} حقيقة، وزادت مفرداته {words} كلمة. "
                f"يقولها «أتوقّع» حتى تؤكّدها بلسانك.{shelved}"
            )
        )
        r.stage = "saved"
    return await _reply("read", "حُفظ ما أجزتَه")


async def read_recall(request: Request) -> JSONResponse:
    """يفتح مقالةً من مكتبته — بلا شبكة، وبلا جلبٍ ثانٍ."""
    topic = (await _field(request, "topic")).strip()
    if not topic:
        return await _reply("read")
    async with STATE.lock:
        STATE.session.reading.reset()
        STATE.session.reading.query = topic
        _do_recall(topic)
    return await _reply("read")


async def read_forget(request: Request) -> JSONResponse:
    """ينسى مقالةً من مكتبته. وما تعلّمه منها يبقى: حقائقُه دخلت معرفته."""
    topic = (await _field(request, "topic")).strip()
    async with STATE.lock:
        child = STATE.require()
        if not child.library.forget(topic):
            return await _reply("read", "ما لقيتها في مكتبته.", bad=True)
        await child.save()
    return await _reply("read", f"نسي «{topic}» من مكتبته — وما تعلّمه منها باقٍ")


async def read_reset(request: Request) -> JSONResponse:
    async with STATE.lock:
        STATE.session.reading.reset()
        STATE.session.reading.query = ""
    return await _reply("read")


# ————— جوعه: أن يذهب وحده إلى ما يجهل —————
#
# وسبعةُ مساراتٍ لا أكثر، وكلُّها تدور على شيءٍ واحد: **أين يقف الأب**. يرعى
# بطلبه، أو يرعى وحده بإذنٍ رفعه، ويُجيز ما عُرض عليه، ويسحب الإذن متى شاء —
# أو يُطلقه بعيداً حتى يوقفه (`deep_start`/`deep_stop`، انظر `_deep_forage` فوق).


async def hunger_graze(request: Request) -> JSONResponse:
    """يرعى الآن بطلبٍ من الأب: يأخذ أشدّ ما يشتهي فيذهب يسأل عنه."""
    async with STATE.lock:
        child = STATE.require()
        card = await graze(child, child.appetite, rounds=ROUNDS)
        STATE.session.grazed = card
    # وخيبةٌ كاملة تُقال حمراء: أبٌ ضغط فانتظر ثلاثين ثانيةً يستحقّ أن يُقال له
    return await _reply("hunger", card.said, bad=bool(card.bites) and card.found == 0)


async def hunger_crawl(request: Request) -> JSONResponse:
    """يزحف الآن على المواقع ويقرأ ما وجد: يحفظ ما يجتاز المرشّح، ويجوع إلى ما جهل من ألفاظها."""
    child = STATE.require()
    try:
        said = await _crawl_round(child)
    except Exception as error:
        return await _reply("hunger", f"تعثّر الزحف: {type(error).__name__}", bad=True)
    return await _reply("hunger", said)


async def life_state(request: Request) -> JSONResponse:
    """حالُ حياته على الجوال كما تراها البطاقة والخدمة — وتُقرأ البيئةُ من الجسر الآن لا من آخر نبضة."""
    _refresh_policy()
    return JSONResponse(_life_card())


async def life_policy(request: Request) -> JSONResponse:
    """اختياراتُ الأب: «يعيش دائماً» و«يتعلّم على بيانات الجوال» — تُحفَظ، وتبدأ الخدمةُ أو تقف من هنا."""
    always = await _field(request, "always")
    cellular = await _field(request, "cellular")
    if always:
        STATE.settings.always = always == "1"
    if cellular:
        STATE.settings.cellular = cellular == "1"
    await _save_life_settings()
    _refresh_policy()
    notice = _android_notice()
    if notice is not None:
        with contextlib.suppress(Exception):
            if STATE.settings.always:
                notice.start()
                notice.update(_life_text())
            elif not STATE.session.deep.running:
                notice.stop()
    STATE.wake.set()
    if always:
        said = "صار يعيش دائماً: يبقى حيّاً والشاشةُ مطفأة، ويعود مع إقلاع الجوال" if STATE.settings.always else "لم يعد يعيش في الخلفية: يحيا ما دام التطبيق مفتوحاً"
    else:
        said = "أذنتَ له ببيانات الجوال" if STATE.settings.cellular else "لا يتعلّم إلا على Wi‑Fi"
    return await _reply("brain", said)


async def life_log(request: Request) -> JSONResponse:
    """سجلُّ لياليه كما هو (البند ٣٫١٠): الليالي بأرقامها، والصفوفُ الخام لمن يقيس بنفسه."""
    log = STATE.nightlog
    return JSONResponse(
        {
            "nights": [n.to_dict() for n in log.nights()],
            "rows": [p.to_row() for p in log.rows],
        }
    )


async def life_stop(request: Request) -> PlainTextResponse:
    """«كفى» من إشعار الخدمة: يوقف ما يتعلّمه في الخلفية ويُطفئ «يعيش دائماً» — ويبقى الدماغُ محفوظاً."""
    if STATE.deep_task is not None and not STATE.deep_task.done():
        STATE.deep_task.cancel()
        STATE.session.deep.running = False
    STATE.settings.always = False
    await _save_life_settings()
    child = STATE.child
    if child is not None:
        async with STATE.lock:
            await child.flush()
    return PlainTextResponse("وقف.")


# ————— الدبقيّات: يراجع نفسه بضغطة، ويُرجع ما حُجر خطأً (2026-10-01) —————


async def glia_run(request: Request) -> JSONResponse:
    """«راجع نفسك الآن»: مراجعةٌ كاملة تحت القفل — يفحص ويمتحن نسخةً وينظّف ويكتب نقطةً سليمة إن خرج أخضر."""
    async with STATE.lock:
        child = STATE.require()
        report = await child.review_self()
        child.will.reviewed(_wall_ms())
    return await _reply("growth", report.said_ar, bad=report.decline or bool(report.restored_lobes))


async def glia_report(request: Request) -> JSONResponse:
    """آخرُ تقريرٍ كما هو — للأدوات والقياس."""
    child = STATE.require()
    report = child.glia.last_report
    return JSONResponse(
        {
            "report": None if report is None else report.to_dict(),
            "quarantine": [q.to_dict() for q in child.glia.quarantine],
            "reviews": child.glia.reviews,
            "pending": sorted(child.glia.pending),
        }
    )


async def glia_restore(request: Request) -> JSONResponse:
    """«رجّعها»: الحارسُ أخطأ والأبُ يشهد — تعود الحقيقةُ **كلامَ أبيه** لا مقروءاً: فلا تُحجَر ثانيةً، ويصير جنسُها
    سنداً لمقروءٍ بعدها (كما يصير المقروءُ كلامَ أبيه إن أكّده بلسانه)."""
    index = await _int_field(request, "index")
    async with STATE.lock:
        child = STATE.require()
        if not 0 <= index < len(child.glia.quarantine):
            return await _reply("growth", "ما لقيتُ هذه الحقيقة في المحجور.", bad=True)
        item = child.glia.quarantine.pop(index)
        child.parietal.learn_fact(item.subject, item.object, child.ticks, "أبوه", item.relation)  # type: ignore[arg-type]
        await child.save()
    return await _reply("growth", f"أرجعتُها كلامَك: {item.subject} ← {item.object}")


async def glia_forget(request: Request) -> JSONResponse:
    """«صح، احذفها»: أقرّ الأبُ بالحجر — تُحذَف من القائمة ولا تعود."""
    index = await _int_field(request, "index")
    async with STATE.lock:
        child = STATE.require()
        if not 0 <= index < len(child.glia.quarantine):
            return await _reply("growth", "ما لقيتُ هذه الحقيقة في المحجور.", bad=True)
        item = child.glia.quarantine.pop(index)
        await child.save()
    return await _reply("growth", f"حُذفت: {item.subject} ← {item.object}")


async def life(request: Request) -> JSONResponse:
    """الشاشةُ تنظر إليه: يُعرَف أنه «معه»، وتُسلَّم الأدوارُ التي قالها بعد ما عندها (بمبادرته غالباً)."""
    STATE.seen_at = time.monotonic()
    try:
        shown = max(0, int(request.query_params.get("count", "0")))
    except ValueError:
        shown = 0
    turns = STATE.session.turns
    fresh = [
        _render("_turn.html", turn=turn, index=index, judgeable=False)
        for index, turn in enumerate(turns)
        if index >= shown
    ]
    return JSONResponse({"count": len(turns), "turns": fresh})


async def sources_report(request: Request) -> JSONResponse:
    """سجلُّ صدق المصادر كما حسبه بنفسه — ما أخذ من كلٍّ وأخطاؤه وحضورُه (`core/credibility.py`)."""
    child = STATE.require()
    return JSONResponse({"sources": [asdict(row) for row in child.source_report()]})


async def hunger_permit(request: Request) -> JSONResponse:
    """إذنُ الأب المسبق أن يحفظ ما يجده وحده — يُرفَع ويُسحَب بضغطة."""
    allowed = (await _field(request, "allow")) == "1"
    async with STATE.lock:
        child = STATE.require()
        child.appetite.permit(allowed)
        await child.save()
    return await _reply(
        "hunger",
        "رُفع الإذن: صار له أن يحفظ ما يجده وحده — بوسم «المقروء»"
        if allowed
        else "سُحب الإذن: يعرض عليك ولا يحفظ",
    )


async def hunger_keep(request: Request) -> JSONResponse:
    """إذنُ الأب على ما عُرض عليه بعد رعية — ولا يُجلَب من الشبكة ثانيةً."""
    index = await _int_field(request, "index")
    async with STATE.lock:
        child = STATE.require()
        card = STATE.session.grazed
        if card is None or not 0 <= index < len(card.bites):
            return await _reply("hunger", "ما عاد فيه شيءٌ معروض.", bad=True)
        # رآه الأبُ فضغط: صادفه فيدخل معرفته (لا ينتظر في المكتبة)
        if not await keep(child, child.appetite, card.bites[index], encountered=True):
            return await _reply("hunger", "ما فيه شيءٌ يُحفَظ هنا.", bad=True)
    return await _reply("hunger", "حُفظت بوسم «المقروء» — يقولها «أتوقّع» حتى تؤكّدها")


async def _begin_deep(child: Zubair, *, study: bool, allow: bool) -> str | None:
    """يبدأ «يذهب بعيداً» في الخلفية — أو يعيد لماذا لا يقدر. والقفلُ ممسوكٌ عند المنادي، ولا مهمّةَ جارية."""
    if study:
        corpus = _corpus_status()
        if not corpus["ready"]:
            return f"ما يقدر يتعلّم من ويكيبيديا المحلية: {corpus['why']}."
    if allow and not child.appetite.permitted:
        child.appetite.permit(True)
        await child.save()
    if not child.appetite.permitted:
        return (
            "لن يتقدّم بلا إذن: كل جولة ستعرض عليك نفس ما عرضته من قبل ولا تحفظ "
            "شيئاً جديداً — ائذن له أوّلاً."
        )
    STATE.deep_task = asyncio.create_task(_deep_forage(study=study))
    return None


async def hunger_deep_start(request: Request) -> JSONResponse:
    """يتعلّم وحده حتى يُوقفه الأب — في الخلفية لا في هذا الطلب.

    `mode`: **`auto`** (زرُّ الواجهة الوحيد: مدوّنةٌ محلية موضوعة ← سريعاً منها، وإلا على الشبكة بوتيرة «يذهب بعيداً»)،
    أو `study`/`deep` صريحاً (للاختبارات والأدوات).
    """
    mode = await _field(request, "mode")
    study = _corpus_status()["ready"] if mode == "auto" else mode == "study"
    # `allow=1`: ضغطتُه على الزرّ **هي الإذن** (`roam` في app.ts، ونصُّه مكتوبٌ على البطاقة) — يُرفَع هنا لا في طلبٍ منفصل، بعد أن يُتحقَّق أن
    # المهمّة تستطيع أن تبدأ أصلاً: إذنٌ يُرفَع ثم تفشل المهمّةُ بغياب المدوّنة يبقى مرفوعاً بلا أن يبدأ شيء.
    allow = (await _field(request, "allow")) == "1"
    async with STATE.lock:
        child = STATE.require()
        if STATE.deep_task is not None and not STATE.deep_task.done():
            return await _reply("hunger", "هو أصلاً يبحث الآن.", bad=True)
        refused = await _begin_deep(child, study=study, allow=allow)
        if refused is not None:
            return await _reply("hunger", refused, bad=True)
    if study:
        return await _reply("hunger", "بدأ يتعلّم من ويكيبيديا على جوالك — اضغط «كفى» متى شئت.")
    return await _reply("hunger", "راح يبحث بعيداً — اضغط «كفى» متى شئت.")


async def hunger_deep_stop(request: Request) -> JSONResponse:
    """كفى: يوقف مهمّة «يذهب بعيداً» فوراً."""
    if STATE.deep_task is not None:
        STATE.deep_task.cancel()
        # يُقال فوراً لا بعد أن تُعالَج الإلغاء فعلاً: بين `.cancel()` وتنفيذ
        # `finally` في `_deep_forage` نقطةُ تبديلٍ للحلقة لم تقع بعد — فلولا
        # هذا لعاد هذا الردّ نفسه يقول «لا يزال يبحث»، والنقطة النابضة معه.
        STATE.session.deep.running = False
    return await _reply("hunger", "وقف.")


async def hunger_seek(request: Request) -> JSONResponse:
    """يبحث عن فجوةٍ بعينها، وتُعرَض في «يقرأ» كسائر ما يُقرأ: تُجيز منه بيدك."""
    topic = (await _field(request, "topic")).strip()
    if not topic:
        return await _reply("hunger")
    async with STATE.lock:
        STATE.session.reading.reset()
        STATE.session.reading.query = topic
        await _do_search(topic)
    return _jump_to_read()


async def hunger_forget(request: Request) -> JSONResponse:
    """يُنسيه ما خاب فيه، فيُعاد طلبُه. للأب حين يعود الاتصال بعد انقطاع."""
    async with STATE.lock:
        child = STATE.require()
        child.appetite.forget_tried()
        await child.save()
    return await _reply("hunger", "نسي ما خاب فيه — سيُعيد الطلب")


# ————— الامتحان: يُقرأ من الطرفية لا من الشاشة —————


async def exam(request: Request) -> PlainTextResponse:
    """الامتحان المجمَّد — يُشغَّل عند الطلب لأنه يبني أدمغةً جديدة ويأخذ وقتاً."""
    from ..brain.exam.run import SEEDS, format_report, run_exam

    seeds = request.query_params.get("seeds", "")
    chosen: Sequence[int] = SEEDS
    if seeds:
        try:
            chosen = [int(s, 0) for s in seeds.split(",") if s.strip()]
        except ValueError:
            return PlainTextResponse("بذورٌ لا تُقرأ أعداداً", status_code=400)
    report = await run_exam(chosen)
    return PlainTextResponse(format_report(report))


# ————— الجدول: كلُّ مسارٍ في موضعٍ واحد يُقرأ —————
#
# وكان مبعثراً على المُزخرِفات فوق الدوالّ. وجمعُه هنا يجعل سطح التطبيق كلَّه
# يُقرأ في عشرين سطراً — كما يُقرأ جدولُ الملكية بلا قراءة الفصوص.

class SameOriginGuard:
    """————— لا يكتب في دماغه إلا صفحتُه (2026-10-01؛ البند ٣٫١ من خطة ١٠ سبتمبر) —————

    كلُّ مسارات POST تقبل نموذجاً، وهو طلبٌ «بسيط» لا فحصَ مسبقاً له: فصفحةٌ أخرى يفتحها الأبُ في المتصفّح نفسه
    (على الحاسوب) كانت تستطيع أن ترفع إذنه أو تستعيد دماغاً أو تُطفئ حياته. المتصفّحُ يرسل مع كل طلبٍ عابرٍ للأصل
    `Origin` و`Sec-Fetch-Site` **ولا يستطيع أن يُخفيهما**، فيُرفَض ما حمل أحدَهما من غير أصلنا. وما لم يحمل شيئاً
    (الجسرُ على الجوال، وhttpx في الاختبارات والأدوات) ليس متصفّحاً فيمرّ كما كان.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("method", "GET") not in ("GET", "HEAD", "OPTIONS"):
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            site = headers.get("sec-fetch-site", "")
            origin = headers.get("origin", "")
            host = headers.get("host", "")
            foreign_site = site not in ("", "same-origin", "none")
            foreign_origin = bool(origin) and origin.split("://", 1)[-1].rstrip("/") != host
            if foreign_site or foreign_origin:
                await PlainTextResponse("لا يكتب في دماغ زبير إلا صفحتُه.", status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


app = Starlette(
    debug=False,
    lifespan=lifespan,
    middleware=[Middleware(SameOriginGuard)],
    routes=[
        Route("/", index, methods=["GET"]),
        # الحوار
        Route("/api/say", say, methods=["POST"]),
        # بحثه عن نفسه عمّا جهل، ثم إذنك فيما وجد
        Route("/api/say/pdf", say_pdf, methods=["POST"]),
        # وعينُه على الورق: صورةُ الصفحة تخرج له، ورماديُّها يعود مفكوكاً
        Route("/api/scan/page", scan_page, methods=["GET"]),
        Route("/api/scan/read", scan_read, methods=["POST"]),
        Route("/api/say/lookup", say_lookup, methods=["POST"]),
        Route("/api/say/learn", say_learn, methods=["POST"]),
        Route("/api/curious", curious, methods=["POST"]),
        Route("/api/judge", judge, methods=["POST"]),
        # النوم والنسخ
        Route("/api/sleep", sleep, methods=["POST"]),
        Route("/api/backup", backup, methods=["GET"]),
        Route("/api/nerves/run", nerves_run, methods=["POST"]),
        Route("/api/voice/status", voice_status, methods=["POST"]),
        Route("/api/voice/download", voice_download, methods=["POST"]),
        Route("/api/voice/toggle", voice_toggle, methods=["POST"]),
        Route("/api/voice/remove", voice_remove, methods=["POST"]),
        Route("/api/voice/forget", voice_forget, methods=["POST"]),
        Route("/api/restore", restore, methods=["POST"]),
        Route("/api/restore/auto", restore_auto, methods=["POST"]),
        # القراءة
        Route("/api/see/picture", see_picture, methods=["GET"]),
        Route("/api/see", see, methods=["POST"]),
        Route("/api/read/search", read_search, methods=["POST"]),
        Route("/api/read/text", read_text_endpoint, methods=["POST"]),
        Route("/api/read/toggle", read_toggle, methods=["POST"]),
        Route("/api/read/absorb", read_absorb, methods=["POST"]),
        Route("/api/read/recall", read_recall, methods=["POST"]),
        Route("/api/read/forget", read_forget, methods=["POST"]),
        Route("/api/read/reset", read_reset, methods=["POST"]),
        # جوعه: أن يذهب وحده، وأن يقف الأب حيث كان يقف
        Route("/api/hunger/graze", hunger_graze, methods=["POST"]),
        Route("/api/hunger/permit", hunger_permit, methods=["POST"]),
        Route("/api/hunger/crawl", hunger_crawl, methods=["POST"]),
        Route("/api/hunger/keep", hunger_keep, methods=["POST"]),
        Route("/api/hunger/seek", hunger_seek, methods=["POST"]),
        Route("/api/hunger/forget", hunger_forget, methods=["POST"]),
        Route("/api/hunger/deep_start", hunger_deep_start, methods=["POST"]),
        Route("/api/hunger/deep_stop", hunger_deep_stop, methods=["POST"]),
        Route("/api/sources", sources_report, methods=["GET"]),
        Route("/api/life", life, methods=["GET"]),
        # حياتُه على الجوال: حالُها واختياراتُ الأب و«كفى» من الإشعار
        Route("/api/life/state", life_state, methods=["GET"]),
        Route("/api/life/policy", life_policy, methods=["POST"]),
        Route("/api/life/stop", life_stop, methods=["POST"]),
        Route("/api/life/log", life_log, methods=["GET"]),
        # الدبقيّات: يراجع نفسه ويُرجع ما حُجر خطأً
        Route("/api/glia/run", glia_run, methods=["POST"]),
        Route("/api/glia/report", glia_report, methods=["GET"]),
        Route("/api/glia/restore", glia_restore, methods=["POST"]),
        Route("/api/glia/forget", glia_forget, methods=["POST"]),
        # الامتحان
        Route("/api/exam", exam, methods=["GET"]),
        Mount("/static", StaticFiles(directory=str(HERE / "static")), name="static"),
    ],
)
