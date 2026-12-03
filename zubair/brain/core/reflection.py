"""————— يراجع ذاكرته: تناقضٌ وشكٌّ ومعروفٌ ومجهول — **بلا تعلّم** (طلب الأب 2026-09-21) —————

سأل الأبُ: «هل يمكن جعله يكلّم نفسه ويناقشها؟». وجوابُ التصميم أن **ما يُقال لنفسه لا يدخل معرفتَه أبداً**: نحو ثلث ما يقرؤه خاطئٌ
(قِيس) فحفظُ كلامه عن كلامه يُثبّت أخطاءه ويزيح المصنِّفَ المتعلَّم كما فعل التعليمُ المتكرّر (CLAUDE.md، `zubair teach`). فهذا الملف **قراءةٌ
محضة**: يأخذ ما في ذاكرته ويستخرج منه ما يستحقّ النظر، ويجمع **أسئلةً يريد أن يسألها أباه** — ولا يُخزَّن منه شيء، ولا `hear`، ولا مكافأة، ولا ذكرى.

وكان يُركِّب من ذلك حواراً بين صوتين («أنا» و«أنا الثاني»: «مين الصح؟»، «وأنت متأكد؟ ما حدا قالها لي غير الكتاب»، «بقول X كتير…
وشو يعني؟ ما بعرف») — تساؤلٌ ذاتيٌّ مكتوبٌ مسبقاً وصوتٌ ثانٍ مُسرَح، فحُذف (2026-10-18، مبدأ «لا تمثيل، فقط آليات»). والآليةُ باقيةٌ كما
هي، وما تخرج به **صفوفُ بيانات** لا جمل:
 • **تناقض**: حقيقتان لموضوعٍ واحد في خزانةٍ واحدة («القطة: حيوان / نبات») — وسؤالُ أبيه: أيُّهما الصحيح؟
 • **مقروء**: حقيقةٌ بوسم «المقروء» ثقتُها دون الجزم — وسؤالُه أن يؤكّدها.
 • **معروف**: حقيقةٌ راسخة بمصدرها.
 • **مجهول**: لفظٌ يقوله ولا يعرف ما هو — وسؤالُه عن معناه.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple

from .types import FATHER_SOURCE, HERITAGE_SOURCE, READ_SOURCE

#: أقصى ما يُستخرَج في المراجعة الواحدة — أكثرُ من ذلك سردٌ لا نظر
MAX_EXCHANGES = 4
#: ثقةٌ دونها لا يُجزَم بما قرأه فيُسأل عنه أبوه
READ_DOUBT = 0.8

#: نوعُ ما وجده في ذاكرته
type Kind = Literal["تناقض", "مقروء", "معروف", "مجهول"]


class MemoryFact(NamedTuple):
    """حقيقةٌ من ذاكرته كما تُقرأ هنا — بلا اعتمادٍ على `Parietal` (هذا الملفُّ نقيّ)."""

    subject: str
    relation: str
    object: str
    confidence: float
    source: str
    #: المحمول البديل المتنازَع معها إن وُجد
    alt_object: str | None = None
    alt_confidence: float = 0.0


@dataclass(frozen=True, slots=True)
class Line:
    """صفُّ بياناتٍ ممّا وجده: نوعُه، وما في ذاكرته كما هو."""

    kind: Kind
    text: str


@dataclass(frozen=True, slots=True)
class Reflection:
    """ما وجده في ذاكرته، وما يريد أن يسأله أباه. لا يُخزَّن."""

    lines: tuple[Line, ...]
    questions: tuple[str, ...]
    conflicts: int
    doubts: int

    @property
    def empty(self) -> bool:
        return not self.lines


def _pick(shami: bool, spoken: str, formal: str) -> str:
    return spoken if shami else formal


def reflect(
    facts: Sequence[MemoryFact],
    gaps: Sequence[str],
    *,
    shami: bool,
    turn: int = 0,
    shown: Callable[[str], str] = lambda word: word,
    priority: Callable[[MemoryFact], float] | None = None,
) -> Reflection:
    """يستخرج من ذاكرته ما يستحقّ النظر، وأسئلةً لأبيه. `turn` يُدوِّر الاختيار فلا يكرّر نفسه كلَّ مرّة.

    و`priority` (2026-10-18): ضغطُ كلِّ تناقضٍ عند رقيبه (`core/introspection.py`) — ما عاد من الخارج ولم يُحَلّ يتقدّم على
    التدوير، وما تساوى ضغطُه يبقى على تدويره. ترتيبٌ بقانون لا جملةٌ جديدة.

    ترتيبُ الأولوية: التناقضُ أوّلاً (أنفعُ ما يُسأل عنه)، ثم المقروءُ المشكوك فيه، ثم المعروفُ الراسخ، ثم المجهول — حتى
    `MAX_EXCHANGES` صفّاً. وحين لا شيءَ في ذاكرته لا يختلق: مراجعةٌ فارغة (`Reflection.empty`).
    """
    lines: list[Line] = []
    questions: list[str] = []
    conflicts = doubts = 0

    def rotate[T](items: Sequence[T]) -> list[T]:
        if not items:
            return []
        start = turn % len(items)
        return [*items[start:], *items[:start]]

    contested = rotate([f for f in facts if f.alt_object])
    if priority is not None:
        contested.sort(key=lambda f: -priority(f))
    doubtful = rotate([f for f in facts if f.source == READ_SOURCE and f.confidence < READ_DOUBT and not f.alt_object])
    settled = rotate([f for f in facts if not f.alt_object and f.source in (FATHER_SOURCE, HERITAGE_SOURCE)])
    unknown = rotate(list(gaps))

    def room() -> bool:
        return len(lines) < MAX_EXCHANGES

    for fact in contested:
        if not room():
            break
        subject, first, second = shown(fact.subject), shown(fact.object), shown(fact.alt_object or "")
        lines.append(Line("تناقض", f"{subject}: {first} / {second}"))
        questions.append(
            _pick(shami, f"{subject} {first} ولا {second}؟", f"هل {subject} {first} أم {second}؟")
        )
        conflicts += 1

    for fact in doubtful:
        if not room():
            break
        subject, obj = shown(fact.subject), shown(fact.object)
        lines.append(Line("مقروء", f"{subject} {obj} ({round(fact.confidence * 100)}٪)"))
        questions.append(_pick(shami, f"{subject} {obj} — صح؟", f"هل {subject} {obj} صحيح؟"))
        doubts += 1

    for fact in settled:
        if not room():
            break
        lines.append(Line("معروف", f"{shown(fact.subject)} {shown(fact.object)} — {fact.source}"))

    for word in unknown:
        if not room():
            break
        shown_word = shown(word)
        lines.append(Line("مجهول", shown_word))
        questions.append(_pick(shami, f"شو معنى «{shown_word}»؟", f"ما معنى «{shown_word}»؟"))

    return Reflection(lines=tuple(lines), questions=tuple(questions), conflicts=conflicts, doubts=doubts)
