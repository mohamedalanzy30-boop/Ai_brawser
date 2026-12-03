"""————— مقارنة دماغين: أثرُ التعليم رقمياً لا انطباعياً —————

نسختان محفوظتان — يدوية عبر زرّ «نزّل نسخة»، أو تلقائية عبر النسخ الأسبوعي
(`zubair/web/app.py::_maybe_auto_backup`) — تُحمَّلان معاً، وتُقارَن أرقامُهما
(`GrowthMetrics`) وحقائقُهما. والفرقُ وحده هو الخبر: لا حكمَ هنا ولا تخمين،
كما تنصّ قاعدة المشروع — تقريرٌ يُقرأ لا اختبارٌ ينجح أو يسقط.

وليس هذا `zubair exam`/`frontier`: تانك تُقاسان على أدمغةٍ مبنيّةٍ بذوراً
ثابتة لحراسة الكود نفسه، لا على دماغ الأب الحقيقي — فتشغيلهما على نسخةٍ
حقيقية لا يقيس شيئاً ذا معنى (مفرداتُها ليست مفردات الامتحان). المقارنة هنا
مختلفة القصد كلّياً: أرقام نموٍّ ودرسٌ درسٌ، لا صواب أو خطأ.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..brain.brain import Zubair
from ..brain.core.heritage import HERITAGE_SOURCE
from ..brain.core.persist import MemoryStorage
from ..brain.core.reading import READ_SOURCE
from ..brain.core.types import GrowthMetrics


async def load_snapshot(path: Path) -> Zubair:
    """يحمّل نسخةً محفوظة من ملفٍّ — بلا لمس تخزين الجهاز الحقيقي."""
    raw = path.read_text(encoding="utf-8")
    child = await Zubair.create(storage=MemoryStorage(), fresh=True)
    await child.adopt(raw)
    return child


@dataclass(slots=True, frozen=True)
class Delta:
    label: str
    before: int
    after: int

    @property
    def diff(self) -> int:
        return self.after - self.before

    @property
    def ar(self) -> str:
        sign = "+" if self.diff >= 0 else ""
        return f"{self.label}: {self.before:,} ← {self.after:,}  ({sign}{self.diff:,})"


def _deltas(before: GrowthMetrics, after: GrowthMetrics) -> list[Delta]:
    return [
        Delta("الكلمات", before.vocab, after.vocab),
        Delta("الحقائق", before.facts, after.facts),
        Delta("  منها من أبيه", before.facts_from_father, after.facts_from_father),
        Delta("  منها موروثة", before.facts_inherited, after.facts_inherited),
        Delta("  منها مقروءة", before.facts_read, after.facts_read),
        Delta("الدروس", before.lessons, after.lessons),
        Delta("مرّات النوم", before.sleeps, after.sleeps),
        Delta("الذكريات", before.episodes, after.episodes),
    ]


def _father_taught(child: Zubair) -> set[tuple[str, str]]:
    """ما علّمه الأب بنفسه — لا ميراثاً ولا مقروءاً — بمفتاح (موضوع، محمول).

    ونفسُ الاستبعاد الذي تحسبه `Zubair.metrics.facts_from_father` بعينه
    (كلُّ ما ليس ميراثاً ولا مقروءاً)، فلا يُخترَع تعريفٌ ثانٍ لـ«من أبيه».
    """
    return {
        (fact.subject, fact.object)
        for fact in child.parietal.facts
        if fact.taught_by not in (HERITAGE_SOURCE, READ_SOURCE)
    }


def _new_facts(before: Zubair, after: Zubair) -> list[tuple[str, str]]:
    """حقائق علّمها الأب بنفسه، لم تكن من تعليمه المباشر في النسخة القديمة.

    والمقياسُ هنا **مصدر** الحقيقة لا وجودُها المجرّد: «الفيل ضخم» قد تكون
    معروفةً ميراثاً أصلاً، فتعليمُها فعلياً نقلُ مصدرها من الميراث إلى الأب لا
    حقيقةً من عدم — وهذا بعينه ما يستحقّ أن يُقال «علّمه هذا الأسبوع»، لا مجرّد
    وجود الزوج في خزانته أياً كان من وضعه فيها.
    """
    had = _father_taught(before)
    return sorted(_father_taught(after) - had)


def format_report(before: Zubair, after: Zubair) -> str:
    lines = ["مقارنة دماغين: القديم ← الجديد", ""]
    lines.extend(delta.ar for delta in _deltas(before.metrics, after.metrics))

    old_dialect, new_dialect = before.dialect_ar, after.dialect_ar
    if old_dialect != new_dialect:
        lines.append(f"اللهجة: {old_dialect} ← {new_dialect}")

    new_facts = _new_facts(before, after)
    lines.append("")
    if new_facts:
        lines.append(f"حقائق علّمها الأب بنفسه بين النسختين ({len(new_facts)}):")
        lines.extend(f"  {subject} ← {obj}" for subject, obj in new_facts)
    else:
        lines.append("لا حقائق جديدةً علّمها الأب بنفسه بين النسختين.")

    return "\n".join(lines)


async def compare(old_path: Path, new_path: Path) -> str:
    before = await load_snapshot(old_path)
    after = await load_snapshot(new_path)
    return format_report(before, after)
