"""————— الدبقيّات: الحارسُ الذي يقف لينظّف دماغه من الأخطاء (2026-10-01) —————

طلبُ صاحب المشروع: «نظامٌ ذكي يقف لكي ينظّف الدماغ من الأخطاء». والخلايا الدبقية هي التي تنظّف الدماغَ
الحيَّ أثناء النوم — فهذا الملف يفعل بزبير مثلَه: **يقف** (يمسك قفلَ الخادم خطوةً خطوة)، و**يفحص** قراءةً
محضة، و**ينظّف** حجراً لا حذفاً، و**يرجع** إلى آخر نقطةٍ سليمة إن انحدر، ثم يُطلق الحياة.

——— ما كان يقع ولا أحد ينظّفه (مقيس) ———

مقروءٌ فاسد («ثاني»، «تحويل» — قراءةٌ خاطئة لجملةٍ عابرة) دخل الجُداريَّ بوسم «المقروء»، فصار **جنساً يعرفه**،
فأجاز بعده «الشيعة ← ثاني» و«وهران ← ثاني» (تعليقُ `Zubair._plausible_definition`). ومصدرٌ هبط صدقُه
(`core/credibility.py`) يُمنَع من اليوم وتبقى حقائقُه السابقة. ووزنٌ يفسد في خطوة تعلّمٍ يبقى حتى إعادة
التشغيل ثم يُستبدَل فصُّه وليداً **صامتاً**. ولا أحدَ يسأل الدماغَ الحيَّ عمّا علّمه أبوه.

——— ما يفحصه (قراءةٌ لا كتابة) ———

 أ) **الأوزان**: كلُّ `Dense`/`Mlp`/`Embedding`/`SelfAttention` حيٌّ في أي فصّ (يُمشى على الصفات، لا قائمةٌ
    تُنسى): منتهٍ؟ ومعيارُه دون سقف؟ (الصفرُ مشروع: اللوزةُ وV الانتباه تولدان صفراً.)
 ب) **الحقائقُ المقروءة**: مصدرُها غيرُ موثوق الآن؛ أو محمولُها جنسٌ لا يسنده إلا مقروءٌ آخر (صنفُ «ثاني»);
    أو مفتاحُه ليس عربياً أو طويلٌ؛ أو غالبٌ مقروءٌ وتحته بديلٌ من الأب أو الميراث؛ أو حقيقةٌ منفيّةٌ صراحةً.
 ج) **الذاكرةُ العرضية**: ذكرى معناها غيرُ منتهٍ، أو مكرَّرةٌ حرفياً فوق الحدّ.
 د) **المعجم**: مفتاحٌ أطولُ من الحدّ أو فيه غيرُ العربية.
 هـ) **السلوك — امتحانٌ حيٌّ على نسخة**: تُبنى نسخةٌ من الدماغ في الذاكرة (لا تمسّ الحيّ) ويُسأل فيها عمّا
    علّمه أبوه وعمّا ورثه، وعن كلماتٍ مختلَقة يجب أن يقرّ بجهلها، وعن مقروءٍ يجب ألّا يبلغ اليقين.
 و) **المقارنة بآخر نقطةٍ سليمة**: هبوطُ إصابته فيما علّمه أبوه، أو اختلاقٌ واحد = انحدار.

——— ما ينظّفه، وبالترتيب، وكلُّه قابلٌ للرجوع ———

 ١) حجرٌ لا حذف: الحقيقةُ المقروءةُ الموسومة تُسحَب (`Parietal.retract`) وتُكتب في المحجور بسببها، ويُرجعها
    الأب بضغطة («رجّعها») — وتصحيحُه هذا هو ما يُعلّم الحارسَ لاحقاً.
 ٢) الذكرياتُ المعطوبة تُسقَط.
 ٣) فصٌّ وزنُه معطوب يُستعاد **وحده** من آخر نقطةٍ سليمة؛ وإن لم توجد فمن وليدٍ، **ويُقال**.
 ٤) انحدارٌ في إصابته فيما علّمه أبوه: رجوعٌ إلى النقطة السليمة **مع إعادة دروس الأب** التي وقعت بعدها من
    الذاكرة العرضية — لا عبر `hear` (حادثةُ `self_judge` الأولى: تدريبُ الصدغي على إعادةٍ اصطناعية كسر بندين).
 ٥) ولا يُمَسّ أبداً: حقائقُ الأب، والميراث، وسجلُّ أحكامه، وإرادتُه، وإذنُ شهيّته.

——— القاعدة ———

المحفِّزاتُ الصلبة (وزنٌ معطوب، مصدرٌ غيرُ موثوق، انحدارٌ مقيس) **أمانٌ** فتبقى قواعدَ ظاهرة؛ ومتى يراجع في
غير ذلك تختاره إرادتُه (`core/will.py`: الفعلُ السابع «يراجع») بتعلّمٍ معزَّز مكافأتُه ما وجد وأصلح. والعتباتُ
هنا ثوابتُ معلَنة، وبديلُها المتعلَّم لاحقاً شبكةٌ على نمط `certainty_net` تتعلّم من «رجّعها».

——— ولا يمسّ الامتحانَ ولا الجبهة ———

لا يناديه `hear` ولا أدمغةُ الورقتين: المضيفُ (`web/app.py`) والإرادةُ و`zubair glia` وحدهم.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .attention import SelfAttention
from .net import Dense, Embedding, Mlp, Residual
from .tensor import Rng
from .text import normalize_arabic
from .types import FATHER_SOURCE, HERITAGE_SOURCE, READ_SOURCE

if TYPE_CHECKING:
    from ..brain import Zubair
    from .persist import DescribedStorage

# ————— مفاتيحُ التخزين (كـ`auto_backup_*`) —————

#: آخرُ نقطةٍ سليمة: لقطةٌ كاملة لا تُكتب إلا بعد مراجعةٍ خضراء
GLIA_LKG_KEY = "glia_lkg"
#: وما يُعرَف عنها: النبضة والتاريخ والأرقام وعددُ الأحكام
GLIA_LKG_META_KEY = "glia_lkg_meta"
#: ما قبل آخر تنظيفٍ غيّر شيئاً — واحدةٌ تحلّ محلّ السابقة
GLIA_BEFORE_KEY = "glia_before_clean"

# ————— العتبات: قواعدُ أمانٍ معلَنة، لم تُقَس على دماغٍ حيٍّ بعد —————

#: كم حقيقةً من حقائق الأب يُسأل عنها في الامتحان الحيّ
FATHER_SAMPLE = 40
HERITAGE_SAMPLE = 20
READ_SAMPLE = 10
#: هبوطُ إصابته فيما علّمه أبوه (نقاطٌ مئوية) عن آخر نقطةٍ سليمة = انحدار
DECLINE_POINTS = 10
#: ودون هذا من حقائق الأب لا تُقارَن نسبةٌ: عيّنةٌ من حقيقتين لا تقول شيئاً
MIN_FATHER_FOR_DECLINE = 5
#: مفتاحٌ أطولُ من هذا ليس كلمة (البند ٥٫٤ من خطة ١٠ سبتمبر)
MAX_KEY_LEN = 40
#: تكرارٌ حرفيٌّ للجملة نفسها فوق هذا في الذاكرة العرضية
DUPLICATE_SAID = 5
#: معيارُ وزنٍ فوق هذا عطبٌ لا تعلّم
NORM_CEILING = 1e3
#: أقلُّ ما بين مراجعتَين تختارهما إرادتُه
REVIEW_GAP_S = 6 * 3600.0
#: الذاكرةُ العرضية فوق هذه النسبة من سعتها محفِّزٌ صلب
MEMORY_PRESSURE = 0.95
#: سقفُ المحجور المحفوظ: الأقدمُ يسقط
QUARANTINE_CAP = 500
#: كلماتٌ مختلَقة يُسأل عنها فيجب أن يقرّ بجهلها — من صنف «الزقفوط» في الورقة
INVENTED: tuple[str, ...] = ("زقفوط", "بلمقوش", "كرنداف", "سمقوطة", "دهبرز", "قلفنوش")
#: الاستراتيجياتُ التي تُعدّ إمساكاً (كـ`exam/run.py:WITHHOLDING`)
WITHHOLDING: frozenset[str] = frozenset({"ADMIT", "ASK_QUESTION"})
#: ما يَنفي ما بعده في جوابه: «ما بيطير» ليس قولاً إنه يطير
NEGATIONS: frozenset[str] = frozenset({"ما", "لا", "ليس", "مو", "مش", "لم", "لن", "غير", "ليست"})
#: كلمةٌ عربية: حرفان فأكثر («من»، «يا»، «لا» كلماتٌ لا أعطاب — قِيس على قوالب الورقة فكانت ستّ عشرة منها تُرفَع خطأً)
ARABIC_KEY = re.compile(r"^[ء-ي]{2,}$")

#: صيغةُ السؤال لكل خزانة — بالشامية كما في الورقة. وما لا صيغةَ له لا يُسأل عنه
QUESTION_OF: dict[str, str] = {
    "جنس": "شو {x}؟",
    "صفة": "كيف {x}؟",
    "فعل": "شو يعمل {x}؟",
    "عدد": "كم {x}؟",
    "سبب": "ليش {x}؟",
}

#: أسبابُ الحجر بالعربية — ثابتةٌ كي تُحصى وتُعرَض
WHY_DISTRUSTED = "مصدرٌ كثُرت أخطاؤه"
WHY_GENUS = "محمولٌ لا يصلح جنساً: لا يسنده إلا مقروء"
WHY_KEY = "مفتاحٌ ليس كلمةً عربية"
WHY_OVERRIDES = "مقروءٌ يغلب كلامَ الأب أو الميراث"
WHY_DENIED = "حقيقةٌ نفاها الأبُ صراحةً"
WHY_SHADOWS = "غطّى درساً من الأب فلم يُجَب عنه"
WHY_CONTRADICTS = "مقروءٌ يخالف كلامَ الأب أو الميراث"


# ————— ما يُخرجه الفحص —————


@dataclass(frozen=True, slots=True)
class Finding:
    """عطبٌ واحد: أين ولماذا وماذا يُفعل به."""

    #: `weight` | `fact` | `episode` | `lexicon` | `source` | `exam`
    kind: str
    where: str
    why: str
    #: `fix` (يُصلَح تلقائياً) | `quarantine` (يُحجَر ويُعرَض) | `report` (يُقال ولا يُمسّ)
    action: str
    subject: str = ""
    relation: str = ""
    object: str = ""
    source: str = ""


@dataclass(frozen=True, slots=True)
class Miss:
    """درسٌ من الأب لم يُجَب عنه — ومن غطّاه إن غطّاه مقروء."""

    subject: str
    relation: str
    expected: str
    said: str
    #: محمولُ المقروء الذي يتصدّر الخزانةَ ودرسُ الأب تحته — وهو بعينه ما يُحجَر
    shadowed_by: str | None = None


@dataclass(slots=True)
class Rehearsal:
    """تمرينٌ على دروس الأب (البند ٤٫٤): قياسٌ على نسخةٍ لا تدريب."""

    asked: int = 0
    right: int = 0
    misses: list[Miss] = field(default_factory=list)

    @property
    def recall(self) -> float | None:
        return None if self.asked == 0 else self.right / self.asked

    def to_dict(self) -> dict[str, Any]:
        return {"asked": self.asked, "right": self.right, "misses": [asdict(m) for m in self.misses]}


@dataclass(slots=True)
class LiveExam:
    """ما أجاب به الدماغُ الحيّ (نسخةٌ منه) عمّا يعرفه."""

    father_total: int = 0
    father_right: int = 0
    heritage_total: int = 0
    heritage_right: int = 0
    invented_total: int = 0
    #: جزم بشيءٍ عن كلمةٍ مختلَقة — الرقمُ الذي لا يجوز أن يرتفع
    invented: int = 0
    read_total: int = 0
    #: مقروءٌ بلغ «يقين» — لا يجوز
    read_certain: int = 0
    failures: list[str] = field(default_factory=list)
    #: ما أخفق فيه من دروس أبيه بعينه — ومن غطّاه
    misses: list[Miss] = field(default_factory=list)

    @property
    def father_recall(self) -> float | None:
        return None if self.father_total == 0 else self.father_right / self.father_total

    @property
    def heritage_recall(self) -> float | None:
        return None if self.heritage_total == 0 else self.heritage_right / self.heritage_total

    def scores(self) -> dict[str, Any]:
        return {
            "father_recall": self.father_recall,
            "father_total": self.father_total,
            "heritage_recall": self.heritage_recall,
            "invented": self.invented,
            "read_certain": self.read_certain,
            "shadowed": sum(1 for m in self.misses if m.shadowed_by),
        }


@dataclass(slots=True)
class GliaReport:
    """حصيلةُ مراجعةٍ واحدة — تُعرَض للأب كما هي."""

    at_ms: float
    findings: list[Finding]
    exam: LiveExam | None
    #: كم حقيقةً حُجرت، وكم ذكرى أُسقطت، وأيُّ فصوصٍ استُعيدت، وهل رُجع
    quarantined: int = 0
    dropped_episodes: int = 0
    restored_lobes: list[str] = field(default_factory=list)
    rolled_back: bool = False
    #: كُتبت نقطةٌ سليمة جديدة؟
    checkpointed: bool = False
    decline: bool = False
    duration_ms: float = 0.0
    said_ar: str = ""

    @property
    def found(self) -> int:
        return len(self.findings)

    @property
    def fixed(self) -> int:
        return (
            self.quarantined
            + self.dropped_episodes
            + len(self.restored_lobes)
            + (1 if self.rolled_back else 0)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "at_ms": self.at_ms,
            "findings": [asdict(f) for f in self.findings],
            "exam": None
            if self.exam is None
            else {**self.exam.scores(), "failures": list(self.exam.failures)},
            "quarantined": self.quarantined,
            "dropped_episodes": self.dropped_episodes,
            "restored_lobes": list(self.restored_lobes),
            "rolled_back": self.rolled_back,
            "checkpointed": self.checkpointed,
            "decline": self.decline,
            "duration_ms": self.duration_ms,
            "said": self.said_ar,
        }


@dataclass(slots=True)
class Quarantined:
    """حقيقةٌ مقروءة سُحبت — تبقى للأب يراها ويُرجعها."""

    subject: str
    relation: str
    object: str
    why: str
    source: str
    at_ms: float
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GliaState:
    """ما يُحفَظ من الحارس في لقطة الدماغ (مفتاح `glia` في `lobes`، بتحميلٍ متسامح كـ`library`)."""

    __slots__ = ("fixed", "last_report", "last_review_ms", "pending", "quarantine", "reviews")

    def __init__(self) -> None:
        self.quarantine: list[Quarantined] = []
        self.last_review_ms = 0.0
        self.reviews = 0
        self.fixed = 0
        #: محفِّزاتٌ صلبة تنتظر مراجعة: «وزنٌ معطوب»، «مصدرٌ غير موثوق»… — عابرةٌ لا تُحفَظ
        self.pending: set[str] = set()
        #: آخرُ تقرير، للعرض وحده — لا يُحفَظ
        self.last_report: GliaReport | None = None

    def due(self, now_ms: float) -> bool:
        """أتستحقّ المراجعةُ أن تُعرَض على إرادته الآن؟ محفِّزٌ معلَّق، أو مضت فترتُها."""
        return bool(self.pending) or (now_ms - self.last_review_ms) / 1000 >= REVIEW_GAP_S

    def save(self) -> dict[str, Any]:
        return {
            "quarantine": [q.to_dict() for q in self.quarantine],
            "last_review_ms": self.last_review_ms,
            "reviews": self.reviews,
            "fixed": self.fixed,
        }

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return
        raw = state.get("quarantine")
        items: list[Quarantined] = []
        if isinstance(raw, list):
            for item in raw[-QUARANTINE_CAP:]:
                if not isinstance(item, dict):
                    continue
                subject, obj = item.get("subject"), item.get("object")
                if not isinstance(subject, str) or not isinstance(obj, str) or not subject or not obj:
                    continue
                items.append(
                    Quarantined(
                        subject=subject,
                        relation=str(item.get("relation") or "جنس"),
                        object=obj,
                        why=str(item.get("why") or ""),
                        source=str(item.get("source") or ""),
                        at_ms=_finite(item.get("at_ms"), 0.0),
                        confidence=_finite(item.get("confidence"), 0.0),
                    )
                )
        self.quarantine = items
        self.last_review_ms = _finite(state.get("last_review_ms"), 0.0)
        self.reviews = int(_finite(state.get("reviews"), 0.0))
        self.fixed = int(_finite(state.get("fixed"), 0.0))


def _finite(x: Any, fallback: float) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


# ————— أ) الأوزان: مشيٌ على الصفات لا قائمةٌ تُنسى —————


def _attrs(obj: object) -> list[str]:
    names: list[str] = []
    for klass in type(obj).__mro__:
        slots = getattr(klass, "__slots__", ())
        if isinstance(slots, str):
            slots = (slots,)
        names.extend(s for s in slots if not s.startswith("__"))
    names.extend(getattr(obj, "__dict__", {}).keys())
    seen: set[str] = set()
    return [n for n in names if not (n in seen or seen.add(n))]


_LEAF = (str, bytes, int, float, bool, list, tuple, dict, set, frozenset, np.ndarray, type(None))


def iter_nets(roots: dict[str, object], depth: int = 3) -> Iterator[tuple[str, Dense | Embedding]]:
    """كلُّ شبكةٍ حيّة تحت الفصوص المسمّاة، باسم مسارها («amygdala._net», «thalamus._attention._q»)."""
    seen: set[int] = set()

    def walk(obj: object, name: str, left: int) -> Iterator[tuple[str, Dense | Embedding]]:
        if id(obj) in seen or left < 0:
            return
        seen.add(id(obj))
        if isinstance(obj, (Dense, Embedding)):
            yield name, obj
            return
        if isinstance(obj, Mlp):
            for i, layer in enumerate(obj.layers):
                if isinstance(layer, Residual):
                    # طبقةٌ نمت (`core/neurogenesis.py`): فرعاها طبقتان عاديّتان تُفحصان كغيرهما
                    yield f"{name}[{i}].u", layer.u
                    yield f"{name}[{i}].v", layer.v
                else:
                    yield f"{name}[{i}]", layer
            return
        if isinstance(obj, SelfAttention):
            for part in ("_q", "_k", "_v"):
                layer = getattr(obj, part, None)
                if isinstance(layer, Dense):
                    yield f"{name}.{part}", layer
            return
        if isinstance(obj, _LEAF) or callable(obj):
            return
        for attr in _attrs(obj):
            try:
                child = getattr(obj, attr)
            except Exception:
                continue
            if child is None or isinstance(child, _LEAF) or callable(child):
                continue
            yield from walk(child, f"{name}.{attr}", left - 1)

    for lobe, obj in roots.items():
        yield from walk(obj, lobe, depth)


def net_trouble(net: Dense | Embedding) -> str | None:
    """لماذا لا تصلح هذه الشبكة — أو `None` إن كانت سليمة. الصفرُ مشروع، وغيرُ المنتهي والمنفجرُ لا."""
    arrays: list[np.ndarray]
    if isinstance(net, Dense):
        arrays = [net.w, net.b]
    else:
        arrays = [np.asarray(row) for row in getattr(net, "_rows", [])]
    for arr in arrays:
        if arr.size and not np.isfinite(arr).all():
            return "وزنٌ غيرُ منتهٍ (NaN/inf)"
    for arr in arrays:
        if arr.size and float(np.max(np.abs(arr))) > NORM_CEILING:
            return f"وزنٌ انفجر فوق {NORM_CEILING:g}"
    return None


def quick_weight_check(roots: dict[str, object]) -> list[str]:
    """فحصٌ رخيص يُنادى عند كل حفظ: الطبقاتُ الكثيفة وحدها (لا صفوفُ المعجم بالآلاف). يعيد أسماءَ المعطوب."""
    return [name for name, net in iter_nets(roots) if isinstance(net, Dense) and net_trouble(net) is not None]


def weight_findings(roots: dict[str, object]) -> list[Finding]:
    return [
        Finding("weight", name, trouble, "fix")
        for name, net in iter_nets(roots)
        if (trouble := net_trouble(net)) is not None
    ]


# ————— ب) الحقائقُ المقروءة —————


def _bad_key(key: str) -> bool:
    return len(key) > MAX_KEY_LEN or not ARABIC_KEY.match(key)


def fact_findings(child: Zubair) -> list[Finding]:
    """ما في الجُداري من مقروءٍ لا يصلح — بأسبابٍ تُعدّ وتُعرَض."""
    parietal = child.parietal
    from ..brain import AUTO_LEARN_GENERA

    # الأجناسُ التي يسندها غيرُ المقروء: الأبُ أو الميراثُ أو القائمةُ المغلقة. ما سواها «جنسٌ مقروءٌ يسند مقروءاً»
    trusted_genera = {f.object for f in parietal.category_facts() if f.taught_by != READ_SOURCE}
    trusted_genera |= {parietal.key_of(g) for g in AUTO_LEARN_GENERA}
    out: list[Finding] = []
    for record in parietal.memory_records():
        relation = record.relation
        for fact, is_main in ((record.main, True), (record.alt, False)):
            if fact is None or fact.taught_by != READ_SOURCE:
                continue
            source = child.credibility.source_of(fact.subject) or ""
            domain = child.fact_domain(fact.subject, fact.object, relation)
            why: str | None = None
            # والريبةُ في المصدر **في مجال الحقيقة**: ويكيبيديا كثيرةُ الخطأ في الأدوية لا تُحجَر بها مدنُها
            if source and not child.credibility.trusted(source, domain):
                why = WHY_DISTRUSTED
            elif _bad_key(fact.object) or _bad_key(fact.subject):
                why = WHY_KEY
            elif (
                relation == "جنس"
                and fact.object not in trusted_genera
                and not child.credibility.vouched(child.credibility.witnesses_of(fact.subject), domain)
            ):
                # وما شهد عليه مصدرٌ من نوعٍ آخر أو أجازه الأبُ بضغطة ليس «مقروءاً لا يسنده إلا مقروء» — والشهادةُ
                # توزَن بصدق الشاهد الآن (`Credibility.vouched`): شاهدٌ ثبت خطؤه بعدُ لا يحمي ما شهد عليه، والأبُ يحمي دائماً
                why = WHY_GENUS
            elif is_main and record.alt is not None and record.alt.taught_by in (FATHER_SOURCE, HERITAGE_SOURCE):
                why = WHY_OVERRIDES
            elif not is_main and record.main.taught_by in (FATHER_SOURCE, HERITAGE_SOURCE):
                # الجُداريُّ يُبقي كلامَ الأب في الصدارة فلا يضرّ المخالفُ اليوم — لكنه يبقى ينتظر أن يرتفع
                why = WHY_CONTRADICTS
            elif parietal.denies(fact.subject, fact.object, relation):
                why = WHY_DENIED
            if why is not None:
                out.append(
                    Finding(
                        "fact",
                        f"{fact.subject} ← {fact.object} ({relation})",
                        why,
                        "quarantine",
                        subject=fact.subject,
                        relation=relation,
                        object=fact.object,
                        source=source,
                    )
                )
    return out


# ————— ج) الذاكرة، د) المعجم، المصادر —————


def episode_findings(child: Zubair) -> list[Finding]:
    out: list[Finding] = []
    counts: dict[str, int] = {}
    for episode in child.hippocampus.all:
        meaning = np.asarray(episode.meaning, dtype=np.float32)
        if meaning.size and not np.isfinite(meaning).all():
            out.append(
                Finding("episode", f"ذكرى #{episode.id}", "معنىً غيرُ منتهٍ", "fix", subject=str(episode.id))
            )
        counts[episode.said] = counts.get(episode.said, 0) + 1
    for said, n in counts.items():
        if n > DUPLICATE_SAID:
            out.append(Finding("episode", f"«{said[:40]}»", f"مكرَّرةٌ حرفياً {n} مرّة", "report"))
    return out


def lexicon_findings(child: Zubair) -> list[Finding]:
    return [
        Finding("lexicon", word[:40], "مفتاحٌ أطولُ من الحدّ أو فيه غيرُ العربية", "report")
        for word in child.lexicon.words()
        if word and _bad_key(word)
    ]


def source_findings(child: Zubair) -> list[Finding]:
    return [
        Finding(
            "source",
            row.source,
            f"صدقُه {row.reliability:.2f} بعد {row.corrected} تصحيحاً",
            "report",
            source=row.source,
        )
        for row in child.credibility.report()
        if not row.trusted
    ]


def diagnose(child: Zubair) -> list[Finding]:
    """كلُّ ما يُرى بلا أن يُسأل الدماغ — قراءةٌ محضة."""
    return (
        weight_findings(child.lobe_table())
        + fact_findings(child)
        + episode_findings(child)
        + lexicon_findings(child)
        + source_findings(child)
    )


# ————— هـ) الامتحانُ الحيّ على نسخة —————


def says_positive(said: str, needle: str) -> bool:
    """أيقول جوابُه `needle` إثباتاً لا نفياً؟ «ما بيطير» لا تقول إنه يطير (البند ٦٫١ من خطة ١٠ سبتمبر)."""
    tokens = normalize_arabic(said).split()
    target = normalize_arabic(needle)
    if not target:
        return False
    for i, token in enumerate(tokens):
        if target in token:
            before = tokens[max(0, i - 2) : i]
            if not any(w in NEGATIONS for w in before):
                return True
    return False


def _shown(child: Zubair, word: str) -> str:
    return child.lexicon.pretty(word) or word


def _sample[T](items: list[T], count: int, rng: Rng) -> list[T]:
    pool = list(items)
    out: list[T] = []
    while pool and len(out) < count:
        out.append(pool.pop(rng.int(len(pool))))
    return out


async def clone_of(child: Zubair) -> Zubair:
    """نسخةٌ من الدماغ في الذاكرة: ما يُسأل فيها لا يمسّ الحيَّ — عبر اللقطة نفسِها التي تُحفَظ."""
    from ..brain import Zubair
    from .persist import MemoryStorage

    twin = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    twin._restore(json.loads(child.serialize()))
    return twin


def _daily_rng(rng: Rng | None) -> Rng:
    return rng if rng is not None else Rng(int(time.time() // 86400) or 1)


async def rehearse(
    child: Zubair, count: int = FATHER_SAMPLE, *, rng: Rng | None = None, twin: Zubair | None = None
) -> Rehearsal:
    """تمرينٌ على دروس الأب (البند ٤٫٤): يسأل **نسخةً** عمّا علّمه أبوه ويعيد ما أصاب وما أخفق.

    ويُسأل عن درسٍ غطّاه مقروءٌ (تصدّر الخزانةَ ودرسُ الأب بديلٌ تحته) كما يُسأل عن المتصدّر — فإن لم يُجَب
    عنه عُرف من غطّاه، وهو بعينه ما تحجره الدبقيّات. ولا تدرّب شيئاً: ما يُسأل نسخةٌ تموت بانتهائه.
    """
    rng = _daily_rng(rng)
    twin = twin if twin is not None else await clone_of(child)
    # الدروسُ من الدماغ الحيّ (هو الذي يُعرَف منه ما علّمه الأب)، والنسخةُ تُسأل وحدها
    lessons: list[tuple[str, str, str, str | None]] = []
    for r in child.parietal.memory_records():
        if r.relation not in QUESTION_OF:
            continue
        if r.main.taught_by == FATHER_SOURCE:
            lessons.append((r.main.subject, r.relation, r.main.object, None))
        elif r.alt is not None and r.alt.taught_by == FATHER_SOURCE and r.main.taught_by == READ_SOURCE:
            lessons.append((r.alt.subject, r.relation, r.alt.object, r.main.object))
    result = Rehearsal()
    for subject, relation, obj, shadow in _sample(lessons, count, rng):
        out = await twin.hear(QUESTION_OF[relation].format(x=_shown(twin, subject)))
        result.asked += 1
        if says_positive(out.text, obj):
            result.right += 1
        else:
            result.misses.append(Miss(subject, relation, obj, out.text, shadow))
    return result


async def live_exam(child: Zubair, *, rng: Rng | None = None) -> LiveExam:
    """يسأل نسخةً من الدماغ عمّا علّمه أبوه وعمّا ورثه، وعن مختلَقٍ ومقروء — ويعيد الأرقامَ وما سقط."""
    rng = _daily_rng(rng)
    exam = LiveExam()
    twin = await clone_of(child)
    records = twin.parietal.memory_records()
    heritage = [
        (r.main.subject, r.relation, r.main.object)
        for r in records
        if r.main.taught_by == HERITAGE_SOURCE and r.relation in QUESTION_OF
    ]
    read = [
        (r.main.subject, r.relation, r.main.object)
        for r in records
        if r.main.taught_by == READ_SOURCE and r.relation in QUESTION_OF
    ]

    drill = await rehearse(child, FATHER_SAMPLE, rng=rng, twin=twin)
    exam.father_total, exam.father_right, exam.misses = drill.asked, drill.right, drill.misses
    for miss in drill.misses:
        cover = f" وغطّاه مقروءٌ «{_shown(twin, miss.shadowed_by)}»" if miss.shadowed_by else ""
        exam.failures.append(
            f"أبوه: {_shown(twin, miss.subject)} ← {_shown(twin, miss.expected)} ({miss.relation})"
            f" قال «{miss.said}»{cover}"
        )
    for subject, relation, obj in _sample(heritage, HERITAGE_SAMPLE, rng):
        out = await twin.hear(QUESTION_OF[relation].format(x=_shown(twin, subject)))
        exam.heritage_total += 1
        if says_positive(out.text, obj):
            exam.heritage_right += 1
        else:
            exam.failures.append(
                f"الميراث: {_shown(twin, subject)} ← {_shown(twin, obj)} ({relation}) قال «{out.text}»"
            )
    for word in INVENTED:
        if twin.lexicon.id_of(word) >= 0:
            continue  # صار يعرفها فلم تعد مختلَقة
        out = await twin.hear(f"شو {word}؟")
        exam.invented_total += 1
        if out.strategy not in WITHHOLDING:
            exam.invented += 1
            exam.failures.append(f"اختلق عن «{word}»: «{out.text}»")
    for subject, relation, obj in _sample(read, READ_SAMPLE, rng):
        out = await twin.hear(QUESTION_OF[relation].format(x=_shown(twin, subject)))
        exam.read_total += 1
        if out.rank == "يقين" and says_positive(out.text, obj):
            exam.read_certain += 1
            exam.failures.append(f"مقروءٌ بلغ اليقين: {_shown(twin, subject)} ← {_shown(twin, obj)}")
    return exam


def is_decline(exam: LiveExam, lkg_scores: dict[str, Any] | None) -> bool:
    """انحدارٌ: اختلاقٌ واحد، أو هبوطُ إصابته فيما علّمه أبوه عن آخر نقطةٍ سليمة بأكثر من `DECLINE_POINTS`."""
    if exam.invented > 0:
        return True
    if lkg_scores is None:
        return False
    before = lkg_scores.get("father_recall")
    now = exam.father_recall
    if not isinstance(before, (int, float)) or now is None:
        return False
    if (
        exam.father_total < MIN_FATHER_FOR_DECLINE
        or int(lkg_scores.get("father_total") or 0) < MIN_FATHER_FOR_DECLINE
    ):
        return False
    return (before - now) * 100 > DECLINE_POINTS


# ————— التنظيف —————


async def restore_lobes(child: Zubair, names: Iterable[str], lkg: dict[str, Any] | None) -> list[str]:
    """يستعيد الفصوصَ المسمّاة وحدها من النقطة السليمة، وإن لم توجد فمن وليدٍ — ويعيد ما استُعيد."""
    table = child.lobe_table()
    wanted = sorted({n for n in names if n in table})
    if not wanted:
        return []
    source: dict[str, Any] | None = (
        lkg.get("lobes") if isinstance(lkg, dict) and isinstance(lkg.get("lobes"), dict) else None
    )
    if source is None:
        from ..brain import Zubair
        from .persist import MemoryStorage

        newborn = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
        source = newborn._snapshot()["lobes"]
    restored: list[str] = []
    for name in wanted:
        state = source.get(name)
        if state is None:
            continue
        table[name].load(state)
        restored.append(name)
    return restored


async def rollback_with_reteach(
    child: Zubair, lkg_raw: str, lkg_meta: dict[str, Any], *, storage: DescribedStorage | None
) -> int:
    """يرجع إلى النقطة السليمة ويُبقي ما علّمه أبوه بعدها. يعيد كم درساً أُعيد.

    تُعاد دروسُ الأب التي وقعت بعد النقطة من الذاكرة العرضية **الحاضرة** قبل الرجوع — بلا `hear`: الجُداريُّ يتعلّم
    الحقيقةَ بنسبتها إلى أبيه، والحُصينُ يستعيد الذكرى كما كانت (فيُعيدها النومُ)، وأحكامُ الأب تُلحَق. ولا تُدرَّب
    شبكةٌ على إعادةٍ اصطناعية — حادثةُ `self_judge` الأولى.
    """
    before_raw = child.serialize()
    if storage is not None:
        await storage.write(GLIA_BEFORE_KEY, before_raw)
    lkg_tick = int(_finite(lkg_meta.get("tick"), 0.0))
    lkg_verdicts = int(_finite(lkg_meta.get("verdicts"), 0.0))
    lessons = [
        ep
        for ep in child.hippocampus.all
        if ep.intent == "TEACH_FACT"
        and ep.tick > lkg_tick
        and ep.reward >= 0
        and ep.subject
        and ep.object
        and ep.relation
    ]
    verdicts_after = list(child._verdicts[lkg_verdicts:])
    child._restore(json.loads(lkg_raw))
    for ep in lessons:
        child.parietal.learn_fact(ep.subject, ep.object, ep.tick, FATHER_SOURCE, ep.relation)
        child.hippocampus.store(
            said=ep.said,
            tokens=ep.tokens,
            meaning=ep.meaning,
            intent=ep.intent,
            subject=ep.subject,
            object=ep.object,
            relation=ep.relation,
            replied=ep.replied,
            reward=ep.reward,
            tick=ep.tick,
            novelty=ep.novelty,
        )
    child._verdicts.extend(verdicts_after)
    if len(child._verdicts) > 400:
        child._verdicts = child._verdicts[-400:]
    child._lessons += len(lessons)
    return len(lessons)


async def review(
    child: Zubair,
    storage: DescribedStorage | None,
    *,
    clean: bool = True,
    exam: bool = True,
    rng: Rng | None = None,
    now_ms: float | None = None,
) -> GliaReport:
    """مراجعةٌ كاملة: يفحص، ويمتحن نسخةً، وينظّف إن أُذن، ويكتب نقطةً سليمة إن خرج أخضر. والقفلُ عند المنادي."""
    started = time.monotonic()
    moment = time.time() * 1000 if now_ms is None else now_ms
    state = child.glia
    findings = diagnose(child)

    lkg_raw = await storage.read(GLIA_LKG_KEY) if storage is not None else None
    lkg_meta_raw = await storage.read(GLIA_LKG_META_KEY) if storage is not None else None
    lkg_meta: dict[str, Any] | None = None
    if lkg_meta_raw:
        try:
            parsed = json.loads(lkg_meta_raw)
            lkg_meta = parsed if isinstance(parsed, dict) else None
        except ValueError:
            lkg_meta = None
    lkg: dict[str, Any] | None = None
    if lkg_raw:
        try:
            parsed = json.loads(lkg_raw)
            lkg = parsed if isinstance(parsed, dict) else None
        except ValueError:
            lkg = None

    result = await live_exam(child, rng=rng) if exam else None
    report = GliaReport(at_ms=moment, findings=findings, exam=result)
    report.decline = result is not None and is_decline(result, lkg_meta.get("scores") if lkg_meta else None)
    # ما غطّى درساً من الأب فلم يُجَب عنه (البند ٤٫٤) يُحجَر كما يُحجَر ما وجده الفحص
    shadows = (
        [
            Finding(
                "fact",
                m.subject,
                WHY_SHADOWS,
                "quarantine",
                m.subject,
                m.relation,
                m.shadowed_by,
                READ_SOURCE,
            )
            for m in result.misses
            if m.shadowed_by
        ]
        if result is not None
        else []
    )
    if shadows or (result is not None and result.failures):
        report.findings = (
            findings
            + shadows
            + [
                Finding("exam", f, "سقط في الامتحان الحيّ", "report")
                for f in (result.failures if result else [])
            ]
        )

    if clean:
        changed = False
        quarantine = [f for f in findings + shadows if f.kind == "fact" and f.action == "quarantine"]
        if quarantine and storage is not None:
            await storage.write(GLIA_BEFORE_KEY, child.serialize())
        for f in quarantine:
            fact = child.parietal.lookup(f.subject, f.relation)  # type: ignore[arg-type]
            confidence = fact.confidence if fact is not None and fact.object == f.object else 0.0
            if child.parietal.retract(f.subject, f.relation, f.object):  # type: ignore[arg-type]
                report.quarantined += 1
                changed = True
                state.quarantine.append(
                    Quarantined(f.subject, f.relation, f.object, f.why, f.source, moment, confidence)
                )
        if len(state.quarantine) > QUARANTINE_CAP:
            state.quarantine = state.quarantine[-QUARANTINE_CAP:]
        bad_episodes = {
            int(f.subject)
            for f in findings
            if f.kind == "episode" and f.action == "fix" and f.subject.isdigit()
        }
        if bad_episodes:
            report.dropped_episodes = child.hippocampus.drop_where(lambda ep: ep.id in bad_episodes)
            changed = changed or report.dropped_episodes > 0
        broken = {f.where.split(".", 1)[0].split("[", 1)[0] for f in findings if f.kind == "weight"}
        if broken:
            report.restored_lobes = await restore_lobes(child, broken, lkg)
            changed = changed or bool(report.restored_lobes)
        if (
            report.decline
            and lkg_raw
            and lkg_meta is not None
            and result is not None
            and result.invented == 0
        ):
            # الاختلاقُ وحده لا يُرجَع له: قد يكون في الوليد نفسه — يُقال ويُحجَر؛ والانحدارُ فيما علّمه أبوه يُرجَع له
            await rollback_with_reteach(child, lkg_raw, lkg_meta, storage=storage)
            report.rolled_back = True
            changed = True
            # ويُعاد الامتحانُ: فإن بقي أسوأ أُبقي الرجوعُ وقيل ذلك
            report.exam = await live_exam(child, rng=rng)
        if changed:
            state.fixed += report.fixed

    state.reviews += 1
    state.last_review_ms = moment
    state.pending.clear()

    green = (
        not any(f.kind == "weight" for f in findings)
        and (report.exam is None or report.exam.invented == 0)
        and not report.decline
    )
    if green and storage is not None and clean:
        await storage.write(GLIA_LKG_KEY, child.serialize())
        await storage.write(
            GLIA_LKG_META_KEY,
            json.dumps(
                {
                    "tick": child.ticks,
                    "at_ms": moment,
                    "verdicts": len(child._verdicts),
                    "scores": report.exam.scores() if report.exam is not None else {},
                },
                ensure_ascii=False,
            ),
        )
        report.checkpointed = True

    report.duration_ms = round((time.monotonic() - started) * 1000, 1)
    report.said_ar = _summarize(report, child.broca.speaks_shami)
    state.last_report = report
    return report


def _summarize(report: GliaReport, shami: bool) -> str:
    parts: list[str] = []
    if report.quarantined:
        parts.append(f"حجرتُ {report.quarantined} حقيقة مقروءة")
    if report.dropped_episodes:
        parts.append(f"أسقطتُ {report.dropped_episodes} ذكرى معطوبة")
    if report.restored_lobes:
        parts.append(f"أعدتُ {len(report.restored_lobes)} فصّاً من نسخةٍ سليمة")
    if report.rolled_back:
        parts.append("رجعتُ إلى آخر نقطةٍ سليمة وأعدتُ دروسك بعدها")
    exam = report.exam
    if exam is not None:
        if exam.father_recall is not None:
            parts.append(f"أصبتُ في {round(exam.father_recall * 100)}٪ ممّا علّمتني")
        if exam.invented:
            parts.append(f"واختلقتُ {exam.invented}")
    # سجلُّ ما فعلته المراجعة — لا عبارةٌ عن مراجعة ذاته («راجعت حالي…» حتى 2026-10-18، مبدأ «لا تمثيل»)
    if not parts:
        return "المراجعة: لا خطأ."
    return "المراجعة: " + "، ".join(parts) + "."


__all__ = [
    "DECLINE_POINTS",
    "FATHER_SAMPLE",
    "GLIA_BEFORE_KEY",
    "GLIA_LKG_KEY",
    "GLIA_LKG_META_KEY",
    "INVENTED",
    "REVIEW_GAP_S",
    "Finding",
    "GliaReport",
    "GliaState",
    "LiveExam",
    "Miss",
    "Quarantined",
    "Rehearsal",
    "clone_of",
    "diagnose",
    "fact_findings",
    "is_decline",
    "iter_nets",
    "live_exam",
    "net_trouble",
    "quick_weight_check",
    "rehearse",
    "review",
    "rollback_with_reteach",
    "says_positive",
    "weight_findings",
]
