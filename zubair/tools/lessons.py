"""مراجعةُ ما علّمه الأب: يُصحَّح ما اتّفق مصدران مستقلّان على خلافه، ويُعرَض الباقي قائمةً (2026-10-25).

طلبُ صاحب المشروع: «احذف أخطاء ما تعلّمه منّي بشكلٍ كامل وصحّح له المفاهيم… حسب الأكثر اتفاقاً». ثم اختار حين سُئل:
أداةٌ **يشغّلها هو** على نسخة دماغه (فلا يخرج دماغُه ولا محادثاتُه من جهازه)، و«يصحّح عند اتفاق مصدرين، وكلُّ ما عدا ذلك
قائمةٌ يراجعها».

لكلّ حقيقةٍ علّمها الأب (`taught_by` «أبوه»، ووسمُ النوم القديم «التثبيت» الذي يُقرأ «أبوه»):

١) **لفظٌ لا يصلح**: موضوعٌ أو محمولٌ ليس كلمةً عربية، أو ضميرٌ أو لفظُ وظيفة («وانا ← كمان»، «عصفور ← نعم») ← قائمة.
٢) **النحو اليوم لا يحفظها من جملتك**: تُعاد جملتُه كما قالها (من ذكراه، ومعها التي قبلها سياقاً) على وليدٍ بالكود الحالي؛ فإن لم
   يحفظ منها الحقيقةَ نفسَها ← قائمة، ومعها ما يحفظه منها اليوم. أخطاءُ نحوٍ قديمة سُدّت بعد أن حُفظت بلسانه تُرى هنا.
٣) **الجنسُ على مصدرين**: الموسوعة (ويكيبيديا أو نسختُها المحلية أو «المعرفة» — نوعٌ واحد، تنقل إحداها عن الأخرى) ثم النموذج على الويب:
   - توافقه الموسوعة ← «توافق» ولا يُسأل النموذج.
   - تخالفه الموسوعة **والنموذج**، ويتّفقان على جنسٍ واحد (أو صنفٍ واحد)، وصنفُهما **ينافي** صنفَ جنس الأب (`KINDS`: صنفان عليان
     لا يجتمعان في شيء) ← **يُصحَّح**: يُحجَر درسُ الأب (يُرى في بطاقة «الدبقيّات» وله «رجّعها») ويُحفَظ جنسُ المصدرين بوسم «المقروء»
     فيقوله «أتوقّع» لا يقيناً.
   - وما سوى ذلك (الموسوعة وحدها، أو اختلف المصدران، أو وافقه النموذج، أو التنافي غير مثبَت) ← قائمة بجملتي المصدرين.
٤) ما ليس جنساً (صفةٌ، فعل، سبب، عدد…) لا تقول عنه مقدّمةُ المقالة شيئاً يُوثَق به ← «لم يُفحص».

**لماذا مصدران لا واحد (مقيس)**: قراءةُ التعريف من صدر المقالة تخطئ في نحو ثلث الحالات («وقت ← مسلسل»، «ملابس ← جسد» — CLAUDE.md،
«يذهب بعيداً»)، فتصحيحٌ بمصدرٍ واحد يُدخل أخطاءً جديدة باسم الصواب. والشاهدُ الثاني الوحيد المستقلّ اليوم النموذج، ويُرسَل إليه **الموضوعُ وحده**
(كلمةٌ عربية ≤ ٤٠ حرفاً) لا جملةُ الأب — وهذا يخالف إغلاقه عن كلام الأب في التطبيق (2026-10-22) بقرار الأب هنا؛ و`--no-model` يحفظه مغلقاً،
فلا يُصحَّح شيءٌ ويصير كلُّه قائمة. ويجيب النموذجُ مرّةً كلَّ ثلاثين ثانية للعنوان الواحد (رمز ٤٠٢) فيُسأل بفاصلٍ `MODEL_GAP_S`، ولا يُسأل
إلا عمّا خالفته الموسوعة.

**ولماذا صنفٌ أعلى من قائمةٍ مغلقة لا `relate_genera` وحده (مقيس 2026-10-25)**: سلسلةُ «جنس» في الميراث مسطّحة — ٦٣ جنساً وليس
فوق «طائر» ولا «سمك» ولا «حشرة» «حيوان»، ولا فوق «فاكهة» ولا «خضار» «نبات» — فيقول `relate_genera` إن «طائر» و«حيوان» متنافيان.
ولو صُحِّح به لأُبدل «النسر طائر» بـ«النسر حيوان» وهو أدقّ. فالتنافي يُثبَت هنا بصنفين عليين من `KINDS` لا يجتمعان (حيوانٌ ونبات،
مكانٌ ولون…) وما لا صنفَ له فيها لا يُصحَّح أبداً. وهي قاعدةُ أمانٍ معلَنة (البندُ الثالث من «تعلّم الآلة أوّلاً»: مرشِّحُ ما يُغيَّر بلا
رؤية)، تُسكت ولا تُضيف: نقصُها يُرسل إلى القائمة لا إلى التصحيح.

**والكتابةُ جراحية**: لا تُكتب لقطةٌ من الكود الحالي (تطبيقُ الجوال أقدمُ منه وقد لا يقرأ لقطته)، بل يُعدَّل في الملف نفسِه صفُّ الحقيقة وحده
في `lobes.parietal.facts` بمفاتيح صفوفه، ويُلحَق المحجورُ بـ`lobes.glia.quarantine`، ويُكتب ملفٌّ جديد بجانبه — **والأصلُ لا يُمسّ أبداً**،
فهو نفسُه النسخةُ الاحتياطية.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import re
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from ..brain.brain import AUTO_LEARN_GENERA, STOP_WORDS, Zubair
from ..brain.core import sources
from ..brain.core.persist import MemoryStorage
from ..brain.core.types import FATHER_SOURCE, HERITAGE_SOURCE, READ_SOURCE
from ..brain.lobes.parietal import INITIAL_CONFIDENCE, LEGACY_CONSOLIDATION_SOURCE, NON_NOMINAL, fact_key

#: ما يُعدّ كلامَ الأب في الملف: «أبوه»، ووسمُ النوم القديم الذي كتبه فوقه (`LEGACY_CONSOLIDATION_SOURCE`)
FATHER_MARKS: frozenset[str] = frozenset({FATHER_SOURCE, LEGACY_CONSOLIDATION_SOURCE})
#: فاصلٌ بين سؤالين للنموذج: يجيب مرّةً كلَّ ثلاثين ثانية للعنوان الواحد (CLAUDE.md، المرحلة ٢)
MODEL_GAP_S = 31.0
#: ما يقرّ به جنساً للمقروء المضاف: ما يسنده كلامُ الأب أو الميراث أو القائمةُ المغلقة — وإلا حجره الحارسُ (`WHY_GENUS`)
SUPPORTED_SOURCES: frozenset[str] = frozenset({FATHER_SOURCE, HERITAGE_SOURCE})
#: سببُ الحجر كما يُرى في بطاقة «الدبقيّات»
WHY_CONSENSUS = "خالفه مصدران مستقلّان واتّفقا على غيره"
WHY_DROPPED = "حذفه الأبُ من قائمة المراجعة"

_ARABIC_WORD = re.compile(r"^[ء-ي]+$")

#: أصنافٌ عليا لا يجتمع اثنان منها في شيءٍ واحد، وما تحت كلٍّ منها — قائمةٌ مغلقة للأمان (انظر صدر الملف).
#: وما ليس فيها، ولا في سلسلة «جنس» فوقه عنده، لا صنفَ له: فلا يُثبَت به تنافٍ.
KINDS: dict[str, tuple[str, ...]] = {
    "حيوان": ("حيوان", "حيوانات", "طائر", "طيور", "سمك", "سمكة", "أسماك", "حشرة", "حشرات", "زواحف", "ثدييات", "ثديي", "برمائيات"),
    "نبات": ("نبات", "نباتات", "شجرة", "أشجار", "زهرة", "أزهار", "فاكهة", "فواكه", "خضار", "خضروات", "عشب", "ثمرة"),
    "جماد": ("جماد", "حجر", "أحجار", "معدن", "معادن", "صخر", "صخور"),
    "مكان": ("مكان", "مدينة", "مدن", "بلد", "بلدان", "دولة", "دول", "قرية", "عاصمة", "قارة", "جزيرة"),
    "مصنوع": ("أداة", "أدوات", "جهاز", "أجهزة", "آلة", "آلات", "مركبة", "سيارة", "لباس", "ملابس"),
    "لون": ("لون", "ألوان"),
    "عدد": ("عدد", "أعداد", "رقم"),
    "زمن": ("وقت", "يوم", "أيام", "فصل", "شهر", "سنة"),
}
_KIND_OF: dict[str, str] = {form: kind for kind, words in KINDS.items() for w in words for form in sources.genus_forms(w)}

Status = Literal["agrees", "corrected", "review", "unchecked"]
STATUS_AR: dict[str, str] = {
    "agrees": "توافق",
    "corrected": "صُحِّح",
    "review": "يُراجَع",
    "unchecked": "لم يُفحص",
}


@dataclass(slots=True)
class Lesson:
    """حقيقةٌ علّمها الأبُ كما في الملف: رقمُها ترتيبُها فيه — ثابتٌ بين تشغيلين على الملف نفسه، فيُشار إليه بـ`--drop`."""

    id: int
    subject: str
    relation: str
    object: str
    #: أفي المحمول الغالب أم في البديل
    slot: Literal["main", "alt"]
    confidence: float
    #: جملُه كما قالها من ذكرياته: (الجملةُ التي قبلها سياقاً، الجملةُ نفسُها)
    said: tuple[tuple[str, str], ...] = ()


@dataclass(slots=True)
class Witness:
    source: str
    genus: str
    sentence: str


@dataclass(slots=True)
class Finding:
    lesson: Lesson
    status: Status
    why: str
    encyclopedia: Witness | None = None
    model: Witness | None = None
    #: الجنسُ الذي اتّفق عليه المصدران — يُحفَظ مقروءاً مكان درس الأب
    consensus: str = ""
    #: ما يحفظه النحوُ اليوم من جملته (`relation:object`)
    today: tuple[str, ...] = field(default_factory=tuple)


type Ask = Callable[[str], Awaitable[Witness | None]]


# ————— ما علّمه الأب كما في الملف —————


def father_lessons(raw: dict[str, Any]) -> list[Lesson]:
    """كلُّ محمولٍ مصدرُه الأب في `lobes.parietal.facts` — الغالبُ والبديل، بترتيب الملف."""
    facts = raw.get("lobes", {}).get("parietal", {}).get("facts", [])
    lessons: list[Lesson] = []
    for entry in facts if isinstance(facts, list) else []:
        if not isinstance(entry, dict):
            continue
        subject, relation = str(entry.get("subject") or ""), str(entry.get("relation") or "جنس")
        main_by = str(entry.get("taught_by") or FATHER_SOURCE)
        if main_by in FATHER_MARKS and entry.get("object"):
            lessons.append(
                Lesson(len(lessons) + 1, subject, relation, str(entry["object"]), "main", _num(entry.get("confidence")))
            )
        # وبديلٌ بلا مصدرٍ مسجَّل يُقرأ بمصدر الغالب — كذلك يقرؤه الجُداريُّ (`StoredFact.alt_taught_by`)
        alt_by = str(entry.get("alt_taught_by") or main_by)
        if entry.get("alt_object") and alt_by in FATHER_MARKS:
            lessons.append(
                Lesson(
                    len(lessons) + 1, subject, relation, str(entry["alt_object"]), "alt", _num(entry.get("alt_confidence"))
                )
            )
    return lessons


def with_memories(child: Zubair, lessons: Sequence[Lesson]) -> list[Lesson]:
    """يُلحِق بكلّ درسٍ جملَ الأب التي ولّدته (من ذكرياته الباقية) والجملةَ التي قبل كلٍّ منها سياقاً."""
    episodes = sorted(child.hippocampus.all, key=lambda e: e.id)
    by_id = {e.id: i for i, e in enumerate(episodes)}
    out: list[Lesson] = []
    for lesson in lessons:
        pairs: list[tuple[str, str]] = []
        for eid in child.parietal.episodes_of(lesson.subject, lesson.relation, lesson.object):  # type: ignore[arg-type]
            at = by_id.get(eid)
            if at is None or not episodes[at].said:
                continue
            before = episodes[at - 1].said if at > 0 else ""
            pairs.append((before or "", episodes[at].said))
        out.append(
            Lesson(lesson.id, lesson.subject, lesson.relation, lesson.object, lesson.slot, lesson.confidence, tuple(pairs))
        )
    return out


# ————— الفحوص —————


def unfit(lesson: Lesson) -> str:
    """لفظٌ لا يصلح طرفاً في حقيقة — أو فراغ إن صلح. قائمةٌ مغلقة تُسكت ولا تُضيف."""
    s, o = fact_key(lesson.subject), fact_key(lesson.object)
    if lesson.relation != "عدد" and not _ARABIC_WORD.match(o or ""):
        return f"المحمول «{lesson.object}» ليس كلمةً عربية"
    if not _ARABIC_WORD.match(s or ""):
        return f"الموضوع «{lesson.subject}» ليس كلمةً عربية"
    if s in NON_NOMINAL or s in STOP_WORDS:
        return f"الموضوع «{lesson.subject}» ضميرٌ أو لفظُ وظيفة لا شيء"
    if o in NON_NOMINAL or o in STOP_WORDS:
        return f"المحمول «{lesson.object}» لفظُ وظيفة لا معنى"
    return ""


async def replay(template: Zubair, lesson: Lesson) -> tuple[bool, tuple[str, ...]]:
    """أيحفظ النحوُ اليوم هذه الحقيقة من جملة الأب؟ — يعيد (نعم/لا، ما يحفظه منها عن موضوعها).

    على نسخةٍ من وليدٍ بالكود الحالي، بالمسار نفسِه الذي يمرّ به كلامُه في التطبيق: الحكمُ من كلامه ثم السمع.
    """
    today: set[str] = set()
    for before, said in lesson.said:
        probe = copy.deepcopy(template)
        probe._storage = MemoryStorage()
        for text in (before, said):
            if not text.strip():
                continue
            if await probe.judge_from_reply(text) is None:
                await probe.hear(text)
        for item in probe.parietal.lookup_all(lesson.subject):
            today.add(f"{item.relation}:{item.fact.object}")
    wanted = f"{lesson.relation}:{fact_key(lesson.object)}"
    return wanted in today, tuple(sorted(today))


def mentions(child: Zubair, sentence: str, told: str) -> bool:
    """أفي **موضع التعريف** (أوّل عشر كلماتٍ من الجملة) لفظُ الأب بعينه؟ — قاعدةُ `verify_lesson` نفسُها."""
    spaced = sentence.translate(str.maketrans(dict.fromkeys("،؛,.:()«»\"؟?!", " ")))
    head = {child.parietal.key_of(w) for w in spaced.split()[:10]}
    return child.parietal.key_of(told) in head


def kind_of(child: Zubair, genus: str) -> str | None:
    """صنفُه الأعلى من `KINDS` — من لفظه أو من سلسلة «جنس» فوقه عنده؛ و`None` إن لم يكن له صنفٌ واحد."""
    forms = sources.genus_forms(genus) | child._genus_ancestors(genus)
    kinds = {_KIND_OF[f] for f in forms if f in _KIND_OF}
    return next(iter(kinds)) if len(kinds) == 1 else None


def _consistent(child: Zubair, a: str, b: str) -> bool:
    """جنسان لا يتنافيان: نفسُه أو أعلاه أو أدناه فيما يعرف، أو صنفٌ واحد («طائر» و«حيوان»)."""
    if child.relate_genera(a, b) in sources.AGREEING:
        return True
    ka = kind_of(child, a)
    return ka is not None and ka == kind_of(child, b)


async def check_genus(
    child: Zubair, lesson: Lesson, encyclopedia: Ask | None, model: Ask | None
) -> Finding:
    """الجنسُ على مصدرين — انظر صدر الملف (البند ٣)."""
    if encyclopedia is None:
        return Finding(lesson, "unchecked", "بلا شبكة (--offline)")
    word = child.lexicon.as_said(lesson.subject) or lesson.subject
    told = lesson.object
    enc = await encyclopedia(word)
    if enc is None:
        return Finding(lesson, "unchecked", "لا تعريفَ له في الموسوعة يُقرأ")
    if _consistent(child, told, enc.genus) or mentions(child, enc.sentence, told):
        return Finding(lesson, "agrees", "توافقه الموسوعة", encyclopedia=enc)
    if model is None:
        return Finding(lesson, "review", "خالفته الموسوعة وحدها (النموذجُ مطفأ)", encyclopedia=enc)
    got = await model(word)
    if got is None:
        return Finding(lesson, "review", "خالفته الموسوعة، والنموذجُ لم يُجب", encyclopedia=enc)
    if _consistent(child, told, got.genus) or mentions(child, got.sentence, told):
        return Finding(lesson, "review", "خالفته الموسوعة ووافقه النموذج", encyclopedia=enc, model=got)
    if not _consistent(child, enc.genus, got.genus):
        return Finding(lesson, "review", "خالفه المصدران واختلفا فيما بينهما", encyclopedia=enc, model=got)
    told_kind = kind_of(child, told)
    their_kind = kind_of(child, enc.genus) or kind_of(child, got.genus)
    if told_kind is None or their_kind is None or told_kind == their_kind:
        return Finding(
            lesson, "review", "خالفه المصدران، لكنّ تنافيَ الجنسين غيرُ مثبَت (لا صنفَ لهما في KINDS)", encyclopedia=enc, model=got
        )
    consensus = next((g for g in (enc.genus, got.genus) if _supported(child, g)), enc.genus)
    return Finding(lesson, "corrected", WHY_CONSENSUS, encyclopedia=enc, model=got, consensus=consensus)


async def audit(
    child: Zubair,
    lessons: Sequence[Lesson],
    *,
    encyclopedia: Ask | None,
    model: Ask | None,
    template: Zubair | None,
    progress: Callable[[int, int], None] | None = None,
) -> list[Finding]:
    """يمرّ على دروس الأب ويحكم في كلٍّ منها — **قراءةٌ محضة**: لا يكتب شيئاً في `child` ولا في الملف."""
    findings: list[Finding] = []
    for i, lesson in enumerate(lessons, 1):
        if progress is not None:
            progress(i, len(lessons))
        reason = unfit(lesson)
        if reason:
            findings.append(Finding(lesson, "review", reason))
            continue
        if template is not None and lesson.said:
            kept, today = await replay(template, lesson)
            if not kept:
                findings.append(Finding(lesson, "review", "النحوُ اليوم لا يحفظ هذه الحقيقة من جملتك", today=today))
                continue
        if lesson.relation != "جنس":
            findings.append(Finding(lesson, "unchecked", "ليست جنساً: مقدّمةُ المقالة لا تقول فيها شيئاً يُوثَق به"))
            continue
        findings.append(await check_genus(child, lesson, encyclopedia, model))
    return findings


# ————— المصادر الحقيقية —————


def encyclopedia_of(child: Zubair) -> Ask:
    """الموسوعةُ كما يسألها `verify_lesson`: صدرُ المقالة بعينها، وحقيقةٌ عن الكلمة نفسها، والنموذجُ ليس منها."""

    async def ask(word: str) -> Witness | None:
        report = await child.web_search(word, loose=False)
        if report.offline or sources.origin_of(report.source) == sources.MODEL_LABEL:
            return None
        found = child._found_fact(word, report)
        # ومحمولُ الصدر يُؤخذ أيّاً كان وسمُ القارئ له، كما يأخذه `verify_lesson`: القارئُ يُنزل إلى «صفة» كلَّ جنسٍ لا يعرفه
        # («الزرافة ← ثدييات»، «الذهب ← عنصر»، «النسر ← طيور») — قِيس في التشغيل الأوّل (2026-10-25) أن ١٣ من ٢٠ سقطت بذلك «بلا تعريف»
        if found is None:
            return None
        return Witness(sources.origin_of(report.source), found.object, found.sentence)

    return ask


def model_of(client: Any, gap_s: float = MODEL_GAP_S) -> Ask:
    """النموذجُ على الويب بفاصلٍ بين سؤالين — ويُرسَل إليه الموضوعُ وحده."""
    last = [float("-inf")]

    async def ask(word: str) -> Witness | None:
        wait = last[0] + gap_s - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            got = await sources.ask_model(client, word)
        finally:
            last[0] = time.monotonic()
        if got is None or got.definition is None:
            return None
        return Witness(sources.MODEL_LABEL, got.definition.object, got.text)

    return ask


# ————— الكتابة الجراحية —————


def _same(a: Any, b: str) -> bool:
    return isinstance(a, str) and fact_key(a) == fact_key(b)


def _entry_of(facts: list[Any], lesson: Lesson) -> dict[str, Any] | None:
    for entry in facts:
        if (
            isinstance(entry, dict)
            and _same(entry.get("subject"), lesson.subject)
            and str(entry.get("relation") or "جنس") == lesson.relation
            and _same(entry.get("object" if lesson.slot == "main" else "alt_object"), lesson.object)
        ):
            return entry
    return None


def _drop_object(facts: list[Any], entry: dict[str, Any], slot: str) -> None:
    """يسحب المحمول من صفّه كما يسحبه `Parietal.retract`: الغالبُ يرتفع بديلُه مكانه، أو يُرفع الصفُّ كلُّه."""
    if slot == "main" and entry.get("alt_object"):
        entry["object"] = entry["alt_object"]
        entry["confidence"] = entry.get("alt_confidence", INITIAL_CONFIDENCE)
        entry["taught_by"] = entry.get("alt_taught_by") or entry.get("taught_by")
        if entry.get("alt_tick") is not None:
            entry["last_seen_tick"] = entry["alt_tick"]
    elif slot == "main":
        facts.remove(entry)
        return
    entry["alt_object"] = None
    entry["alt_confidence"] = 0.0
    for key in ("alt_taught_by", "alt_tick"):
        if key in entry:
            entry[key] = None


def _supported(child: Zubair, genus: str) -> bool:
    """أيعرف هذا جنساً بسندٍ غير المقروء؟ — وإلا حجر الحارسُ ما يُضاف (`glia.WHY_GENUS`)."""
    key = fact_key(genus)
    if key in {fact_key(g) for g in AUTO_LEARN_GENERA}:
        return True
    for record in child.parietal.memory_records():
        if record.relation != "جنس":
            continue
        for fact in (record.main, record.alt):
            if fact is not None and fact.taught_by in SUPPORTED_SOURCES and key in {fact.object, fact.subject}:
                return True
    return False


def corrected_copy(
    raw: dict[str, Any], child: Zubair, findings: Sequence[Finding], drop: frozenset[int], now_ms: float
) -> tuple[dict[str, Any], list[str]]:
    """نسخةٌ من الملف بالتصحيحات وحدها — صفوفُ الحقائق والمحجور، وما سواهما كما هو بايتاً بايتاً بعد القراءة."""
    out = copy.deepcopy(raw)
    facts = out.setdefault("lobes", {}).setdefault("parietal", {}).setdefault("facts", [])
    glia = out["lobes"].setdefault("glia", {})
    if not isinstance(glia.get("quarantine"), list):
        glia["quarantine"] = []
    template = next((e for e in facts if isinstance(e, dict)), {})
    done: list[str] = []
    tick = _num(raw.get("ticks"))
    for finding in findings:
        lesson = finding.lesson
        chosen = finding.status == "corrected" or (finding.status == "review" and lesson.id in drop)
        if not chosen:
            continue
        entry = _entry_of(facts, lesson)
        if entry is None:
            done.append(f"#{lesson.id}: لم يُوجد صفُّه في الملف — لم يُغيَّر")
            continue
        _drop_object(facts, entry, lesson.slot)
        why = WHY_CONSENSUS if finding.status == "corrected" else WHY_DROPPED
        sentence = " | ".join(w.sentence for w in (finding.encyclopedia, finding.model) if w is not None)
        glia["quarantine"].append(
            {
                "subject": fact_key(lesson.subject),
                "relation": lesson.relation,
                "object": fact_key(lesson.object),
                "why": f"{why}: {sentence}" if sentence else why,
                "source": FATHER_SOURCE,
                "at_ms": now_ms,
                "confidence": lesson.confidence,
            }
        )
        line = f"#{lesson.id}: حُجر «{lesson.subject} ← {lesson.object}»"
        if finding.status == "corrected" and finding.consensus:
            remains = any(
                isinstance(e, dict) and _same(e.get("subject"), lesson.subject) and str(e.get("relation") or "جنس") == "جنس"
                for e in facts
            )
            if remains:
                line += " — وبقي ما تحته، فلم يُضَف شيء"
            elif not _supported(child, finding.consensus):
                line += f" — ولم يُضَف «{finding.consensus}»: جنسٌ لا يسنده عنده إلا مقروء فيحجره الحارس"
            else:
                added: dict[str, Any] = {
                    "subject": fact_key(lesson.subject),
                    "object": fact_key(finding.consensus),
                    "confidence": INITIAL_CONFIDENCE,
                    "taught_by": READ_SOURCE,
                    "last_seen_tick": tick,
                    "alt_object": None,
                    "alt_confidence": 0.0,
                    "relation": "جنس",
                }
                for key in ("alt_taught_by", "alt_tick"):
                    if key in template:
                        added[key] = None
                facts.append(added)
                line += f" وحُفظ «{lesson.subject} ← {finding.consensus}» مقروءاً"
        done.append(line)
    return out, done


# ————— التقرير —————


def summary(findings: Sequence[Finding]) -> dict[str, int]:
    counts = dict.fromkeys(STATUS_AR, 0)
    for f in findings:
        counts[f.status] += 1
    return counts


def report_md(findings: Sequence[Finding], *, brain: str, model_on: bool) -> str:
    counts = summary(findings)
    lines = [
        "# مراجعةُ ما علّمتَه زبير",
        "",
        f"الملف: `{brain}` — الدروس: {len(findings)} — النموذجُ على الويب: {'مفتوح' if model_on else 'مغلق'}",
        "",
        "| الحال | العدد |",
        "|---|---|",
        *(f"| {STATUS_AR[k]} | {v} |" for k, v in counts.items()),
        "",
        "يُصحَّح وحده ما اتّفق مصدران مستقلّان على خلافه وكان جنسُهما ينافي ما قلتَه. وما في «يُراجَع» لا يُمسّ حتى تختاره",
        "بـ`--drop` (أرقامُه في العمود الأوّل)، فيُحجَر ولا يُحذَف: يبقى في بطاقة «الدبقيّات» وله «رجّعها».",
        "",
    ]
    for status in ("corrected", "review", "unchecked", "agrees"):
        rows = [f for f in findings if f.status == status]
        if not rows:
            continue
        lines += [f"## {STATUS_AR[status]} ({len(rows)})", "", "| # | ما علّمتَه | لماذا | الموسوعة | النموذج | النحو اليوم |", "|---|---|---|---|---|---|"]
        for f in rows:
            enc = f"{f.encyclopedia.genus}: «{_short(f.encyclopedia.sentence)}»" if f.encyclopedia else ""
            mod = f"{f.model.genus}: «{_short(f.model.sentence)}»" if f.model else ""
            said = f" (قلتَ: «{_short(f.lesson.said[-1][1])}»)" if f.lesson.said else ""
            lines.append(
                f"| {f.lesson.id} | {f.lesson.subject} ← {f.lesson.object} ({f.lesson.relation}){said} | {f.why}"
                f"{' ← ' + f.consensus if f.consensus else ''} | {enc} | {mod} | {'، '.join(f.today)} |"
            )
        lines.append("")
    return "\n".join(lines)


def _short(text: str, limit: int = 140) -> str:
    text = " ".join(text.split()).replace("|", "/")
    return text if len(text) <= limit else text[:limit] + "…"


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and value == value else 0.0


# ————— الطرفية —————


async def run(
    path: Path,
    *,
    apply: bool,
    drop: frozenset[int],
    model_on: bool,
    offline: bool,
    out_dir: Path | None,
) -> int:
    raw_text = path.read_text(encoding="utf-8")
    raw = json.loads(raw_text)
    child = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    await child.adopt(raw_text)
    template = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=True)
    lessons = with_memories(child, father_lessons(raw))
    print(f"دروسُ الأب في الملف: {len(lessons)} — منها {sum(1 for x in lessons if x.said)} بجملته الأصلية")
    if model_on and not offline:
        print("تنبيه: يُرسَل الموضوعُ وحده (كلمةٌ واحدة) إلى text.pollinations.ai لِما تخالفه الموسوعة — و--no-model يمنعه.")

    def progress(i: int, n: int) -> None:
        print(f"\r{i}/{n}", end="", file=sys.stderr, flush=True)

    client = sources._client() if model_on and not offline else None
    try:
        findings = await audit(
            child,
            lessons,
            encyclopedia=None if offline else encyclopedia_of(child),
            model=model_of(client) if client is not None else None,
            template=template,
            progress=progress,
        )
    finally:
        if client is not None:
            await client.aclose()
    print(file=sys.stderr)

    folder = out_dir or path.parent
    folder.mkdir(parents=True, exist_ok=True)
    stem = path.name.removesuffix(".json")
    report = folder / f"{stem}.lessons.md"
    report.write_text(report_md(findings, brain=path.name, model_on=model_on and not offline), encoding="utf-8")
    (folder / f"{stem}.lessons.json").write_text(
        json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=1), encoding="utf-8"
    )
    counts = summary(findings)
    print("، ".join(f"{STATUS_AR[k]}: {v}" for k, v in counts.items()))
    print(f"التقرير: {report}")

    unknown = sorted(drop - {f.lesson.id for f in findings if f.status == "review"})
    if unknown:
        print(f"أرقامٌ في --drop ليست في «يُراجَع» فلم تُمسّ: {', '.join(map(str, unknown))}")
    if not apply:
        print("لم يُكتب شيء (بلا --apply).")
        return 0
    fixed, done = corrected_copy(raw, child, findings, drop, time.time() * 1000)
    target = folder / f"{stem}.corrected.json"
    target.write_text(json.dumps(fixed, ensure_ascii=False), encoding="utf-8")
    for line in done:
        print(line)
    print(f"كُتبت النسخةُ المصحَّحة إلى: {target} — والأصلُ كما هو.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="zubair lessons", description="يراجع ما علّمه الأبُ على مصدرين مستقلّين ويكتب نسخةً مصحَّحة بجانب الملف"
    )
    parser.add_argument("--brain", required=True, help="ملفُّ الدماغ (zubair.brain.v1.json من «نزّل دماغه»)")
    parser.add_argument("--apply", action="store_true", help="يكتب النسخة المصحَّحة (والأصلُ لا يُمسّ)")
    parser.add_argument("--drop", default="", help="أرقامٌ من «يُراجَع» تُحجَر أيضاً، مفصولةٌ بفواصل")
    parser.add_argument("--no-model", action="store_true", help="لا يُسأل النموذجُ على الويب — فلا يُصحَّح شيءٌ وحده")
    parser.add_argument("--offline", action="store_true", help="بلا شبكة: الألفاظُ والنحوُ وحدهما")
    parser.add_argument("--out", default=None, help="مجلّدُ التقرير والنسخة (الأصل: بجانب الملف)")
    args = parser.parse_args(argv)
    drop = frozenset(int(x) for x in args.drop.replace("،", ",").split(",") if x.strip().isdigit())
    return asyncio.run(
        run(
            Path(args.brain),
            apply=args.apply,
            drop=drop,
            model_on=not args.no_model,
            offline=args.offline,
            out_dir=Path(args.out) if args.out else None,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
