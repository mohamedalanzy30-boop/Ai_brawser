"""————— نموذجه الذاتي: ما يقوله عن نفسه، من أرقامه لا من إنشاء —————

سُئل زبير «شو بتعرف؟» فما عنده عن نفسه إلا ما يُقال لكل سؤالٍ عن الحال. وهذا
الملف يسدّ الثغرة بأصغر ما يمكن: **تقريرٌ يُركَّب مما عنده أصلاً** —
`GrowthMetrics` (ما يعرفه ومن أين) و`HungerReport` (ما يجهله وما يشتهيه) ووحدةُ
حسابه — ثم جملٌ عربيةٌ تُقرأ منه. لا حالةَ جديدة تُخزَّن، فلا رفعَ لـ
`BRAIN_STATE_VERSION`، ولا رقمَ يدرج عن الحقيقة: هو دالّةٌ على ما في الدماغ
لحظةَ السؤال، كالجوع سواءً بسواء.

——— وما لا يفعله هذا الملف عمداً ———

 • **لا يقول إنه يشعر ولا إنه لا يشعر**. عنده أرقامٌ داخلية تتغيّر (جوعٌ وفضول
   وتعب)، وهذا يُقال. أمّا أن يكون وراءها تجربةٌ فذاك ما لا يملك عنه شيئاً —
   لا هو ولا من صمّمه — فجوابه **إقرارٌ بالجهل**، لا نفيٌ مطمئن ولا إثباتٌ
   مبهج. والنفيُ ادّعاءٌ بقدر الإثبات: كلاهما يزعم علماً لا سند له.
 • **لا يُدرَّب عليه شيء**. التقرير قراءةٌ لا كتابة: لا مكافأةَ على وصف النفس
   ولا ذكرى تُخزَّن (وهذا درسُ `Zubair.self_judge` — ذكرى واحدة عن نفسه دخلت
   `hippocampus` فكسر النومُ بندين من الامتحان).
 • **لا يجزم بما لم يقس**. مقدارُ ثقته بنفسه لا يدخل هنا: الامتحان يقيس فارق
   معايرته على ورقةٍ مجمَّدة، ولا يجوز أن يُقال منه رقمٌ حيٌّ لم يُقَس.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .hunger import HungerReport
    from .types import GrowthMetrics

#: كم فجوةً تُسمّى في الجواب — الباقي يُذكَر عدداً. أكثرُ من ثلاثٍ يصير سرداً.
NAMED_GAPS = 3

@dataclass(frozen=True, slots=True)
class SelfReport:
    """ما يعرفه زبير عن نفسه الآن — أرقامٌ فقط، والجمل تُبنى منها."""

    #: كل حقائقه، وما يليه تفصيلُها بمصدرها. مجموعُها هذا الرقمُ بالضبط
    facts: int
    from_father: int
    inherited: int
    read: int
    #: كم لفظاً يقوله ولا يعرف ما هو، وأشدُّ ما يشتهي منها (كما يكتبها أبوه)
    gaps: int
    wanted: tuple[str, ...]
    #: من صفر إلى واحد
    hunger: float
    #: أمأذونٌ له أن يحفظ ما يرعاه وحده؟ وكم حقيقةً دخلت معرفته من رعيه هو
    permitted: bool
    facts_alone: int
    lessons: int
    sleeps: int
    #: أين يُنفَّذ حسابه: npu | gpu | cpu | none
    unit: str


def report_of(metrics: GrowthMetrics, hunger: HungerReport, unit: str) -> SelfReport:
    """يُركِّب تقريره مما عنده — بلا دماغ ولا شبكة، فيُختبَر بأرقامٍ صنعتها اليد."""
    return SelfReport(
        facts=metrics.facts,
        from_father=metrics.facts_from_father,
        inherited=metrics.facts_inherited,
        read=metrics.facts_read,
        gaps=hunger.open,
        wanted=tuple(gap.shown for gap in hunger.wants[:NAMED_GAPS]),
        hunger=hunger.value,
        permitted=hunger.permitted,
        facts_alone=hunger.facts_alone,
        lessons=metrics.lessons,
        sleeps=metrics.sleeps,
        unit=unit,
    )


def _pick(shami: bool, spoken: str, formal: str) -> str:
    return spoken if shami else formal


def _list_ar(items: tuple[str, ...]) -> str:
    """«أ»، «أ وب»، «أ، ب وج» — بالواو العربية لا بالفاصلة وحدها."""
    if len(items) <= 1:
        return "".join(items)
    return "، ".join(items[:-1]) + " و" + items[-1]


# ————— الجمل: كلٌّ منها يقول ما في الأرقام ولا يزيد عليه —————


def knows_ar(report: SelfReport, *, shami: bool) -> str:
    """كم يعرف ومن أين — والأجزاءُ الصفرية تسقط فلا تُقال."""
    if report.facts == 0:
        return _pick(shami, "لسا ما بعرف شي", "لا أعرف شيئاً بعد")
    head = _pick(shami, f"بعرف {report.facts} شي", f"أعرف {report.facts} معلومة")
    # مصدرٌ واحد يغطّي كلَّ شيء: «كلهن» لا «٣: ٣ علّمني…» — العدد لا يُقال مرّتين
    if report.from_father == report.facts:
        return head + _pick(shami, "، كلهن علّمني ياهن بابا", "، كلُّها علّمني إياها أبي")
    if report.inherited == report.facts:
        return head + _pick(shami, "، كلهن ورثتهن", "، كلُّها ورثتُها")
    if report.read == report.facts:
        return head + _pick(shami, "، كلهن قريتهن", "، كلُّها قرأتُها")
    parts: list[str] = []
    if report.from_father:
        parts.append(
            _pick(shami, f"{report.from_father} علّمني ياهن بابا", f"{report.from_father} علّمني إياها أبي")
        )
    if report.inherited:
        parts.append(_pick(shami, f"{report.inherited} ورثتهن", f"{report.inherited} ورثتُها"))
    if report.read:
        parts.append(_pick(shami, f"{report.read} قريتهن", f"{report.read} قرأتُها"))
    return f"{head}: {_list_ar(tuple(parts))}"


def lacks_ar(report: SelfReport, *, shami: bool) -> str:
    """ما يجهله: كم لفظاً يقوله ولا يعرف ما هو، ومنه أشدُّ ما يشتهي."""
    if report.gaps == 0:
        return _pick(shami, "ما في كلمة بقولها وما بعرف شو هي", "لا لفظَ أقولُه ولا أعرف معناه")
    said = _pick(
        shami,
        f"في {report.gaps} كلمة بقولها وما بعرف شو هي",
        f"أقول {report.gaps} لفظاً لا أعرف ما هو",
    )
    if not report.wanted:
        return said
    named = _list_ar(report.wanted)
    return f"{said}، منها {named}"


def provenance_ar(report: SelfReport, *, shami: bool) -> str:
    """من علّمه، وبأي يقين — وما رعاه وحده ظنٌّ لا يبلغ اليقين."""
    if report.facts == 0:
        return _pick(shami, "ما حدا علّمني شي لسا", "لم يعلّمني أحدٌ شيئاً بعد")
    lines: list[str] = []
    if report.from_father:
        lines.append(_pick(shami, "بابا علّمني، وهاد يقين", "أبي علّمني، وهذا يقين"))
    if report.inherited:
        lines.append(_pick(shami, "وفي شي ورثته من قبل ما يعلّمني بابا", "وشيءٌ ورثتُه قبل أن يعلّمني أبي"))
    if report.read:
        lines.append(_pick(shami, "وفي شي قريته وما بجزم فيه", "وشيءٌ قرأتُه ولا أجزم به"))
    return "، ".join(lines)


def about_me_ar(report: SelfReport, *, shami: bool) -> str:
    """الجواب الجامع: ما يعرف، وما يجهل. وهو ما يُقال لـ«حدّثني عن نفسك»."""
    return "؛ ".join((knows_ar(report, shami=shami), lacks_ar(report, shami=shami)))


# ————— أي سؤالٍ عن نفسه؟ —————

#: ما يُسأل عنه: كم يعرف، أيشعر، من علّمه، حدّثني عنك. والنحوُ هو الذي يقرّر أيّها
#: (`Syntax.self_kind`) — وهذا الملف لا يقرأ ألفاظاً، يقرأ نوعاً جاهزاً.
#:
#: و«lacks» عمّا يجهله («شو ما بتعرف؟»)، و«taught_of» عمّن علّمه شيئاً **بعينه**
#: («مين علّمك الزقفوط؟») — وهذا الأخير يحتاج موضوعاً فلا يُجاب بـ`answer_ar` وحدها بل
#: بـ`provenance_of_ar` بعد أن يبحث الدماغ عن مصدر حقيقةٍ بعينها.
#:
#: و«felt» عمّا يشعر به **الآن** («شو حاسس؟»)، و«feeling_of» عن شعورٍ بعينه («هل انت حزين؟») — وكلاهما
#: من أرقام وحدة المشاعر، لا من خزانة ولا من إقرارٍ ثابت: `felt_ar` و`feeling_of_ar`.
#: وثلاثةٌ أُضيفت 2026-09-21 (شكوى الأب: «ما يعرف يعبّر عن مشاعره»): «bond» علاقتُه بأبيه («هل تحبني؟»)،
#: و«cause» ما يرفع سعادته أو حزنه («شو بيفرحك؟»)، و«why» لِمَ شعورٌ بعينه («ليش زعلان؟»).
type SelfKind = Literal[
    "knows", "feels", "taught", "about", "lacks", "taught_of", "felt", "feeling_of", "bond", "cause", "why"
]

#: مصدرُ حقيقةٍ بعينها كما يقرؤه الدماغ من `taught_by`: أبوه، أم ورثها، أم قرأها،
#: أم لا يعرف الموضوعَ أصلاً (`None`)، أم له مصدرٌ لا يُصنَّف (`other`).
type Source = Literal["father", "heritage", "read", "other"] | None


def answer_ar(report: SelfReport, kind: SelfKind, *, shami: bool) -> str | None:
    """جوابُه عن معرفته بمعرفته — أو None لسؤالٍ عن شعوره (`FEELING_KINDS`): لا جوابَ مكتوباً عنه."""
    if kind in FEELING_KINDS:
        return None
    match kind:
        case "taught":
            return provenance_ar(report, shami=shami)
        case "about":
            return about_me_ar(report, shami=shami)
        case "lacks":
            return lacks_ar(report, shami=shami)
        case _:
            return knows_ar(report, shami=shami)


# ————— ولا جوابَ مكتوباً عن شعوره (2026-10-18، مبدأ «لا تمثيل، فقط آليات») —————
#
# كانت هنا أجوبةُ «هل بتحس؟» و«هل انت حزين؟» و«هل تحبني؟» و«شو بيفرحك؟» و«ليش زعلان؟» و«شو حاسس؟»: قوالبُ تُملأ
# بأرقام وحدة المشاعر («على حسب أرقامي الحزن عندي ٢٢٪… وما بعرف إذا هاد شعور فعلي») — وهي ما يمنعه المبدأ: نتيجةٌ
# مكتوبةٌ لا قانون. فحُذفت، ويُجاب هذا النوعُ من الأسئلة بفراغ مالكه (`ownership`، محايدٌ لا يصف حاله). والتعبيرُ عن الحال
# إن جاء فمن النموذج اللغويّ مشروطاً بالحال، ولم يُبنَ بعد. وما بقي هنا معرفتُه بمعرفته: كم يعرف ومن أين وما يجهل.

#: أنواعُ السؤال عن شعوره — لا جوابَ لها هنا (`answer_ar` يعيد None) فيقول مالكُها فراغَه
FEELING_KINDS: frozenset[str] = frozenset({"feels", "felt", "feeling_of", "bond", "cause", "why"})


# ————— أصلُ الحقيقة: دليلٌ لا جملة (2026-10-22) —————
#
# «مين علّمك الزقفوط؟» تُجاب بنسبتها (`provenance_of_ar`) كما كانت. وما لم يكن يقرؤه أحدٌ — ذكرياتُ الحقيقة وليالي تثبيتها
# (`Parietal.episodes_of`/`consolidated_times`، تُكتب وتُحفَظ في كلّ لقطة) — يُعرَض **في الأثر** صفوفَ بياناتٍ لا كلاماً له:
# أعدادٌ، وكلامُ الأب كما قاله حرفاً. فلا جملةَ جديدةً تصل لسانَه، ولا قالبَ يُملأ.


#: كم صفّاً من ذكريات الحقيقة يُعرَض — وللحقيقة الواحدة ثمانٍ كحدٍّ أقصى (`parietal.EPISODES_PER_FACT`)
ORIGIN_ROWS = 8
#: وأطولُ ما يُعرَض من كلام الأب في صفّ: الأثرُ لا يتّسع لصفحة
SAID_SHOWN = 160


@dataclass(frozen=True, slots=True)
class OriginRow:
    """ذكرى واحدة ولّدت الحقيقة — كما في الحُصين لا كما يُروى عنها."""

    episode: int
    tick: int
    replays: int
    #: كلامُ الأب كما كتبه، بلا تطبيع
    said: str


@dataclass(frozen=True, slots=True)
class Origin:
    """أصلُ حقيقةٍ بعينها: كم ذكرى ولّدتها (حتى ما نُسي منها)، وكم ليلةً ثبّتها النوم، وما بقي منها حيّاً في الحُصين."""

    episodes: int
    nights: int
    rows: tuple[OriginRow, ...]


def origin_notes(origin: Origin | None) -> tuple[str, ...]:
    """صفوفُ الدليل للأثر: ترويسةٌ بالعددين، ثم صفٌّ لكلّ ذكرى بقيت. أعدادٌ وكلامُ الأب فقط."""
    if origin is None:
        return ()
    head = f"ذكريات: {origin.episodes} · ليالي التثبيت: {origin.nights}"
    rows = tuple(
        f"ذكرى {row.episode} · نبضة {row.tick} · إعادات {row.replays} · «{_shown(row.said)}»" for row in origin.rows
    )
    return (head, *rows)


def _shown(said: str) -> str:
    return said if len(said) <= SAID_SHOWN else said[: SAID_SHOWN - 1] + "…"


def provenance_of_ar(shown: str, source: Source, *, shami: bool) -> str:
    """من علّمه **هذه** الحقيقة بعينها — لا حصيلةَ المصادر كلِّها.

    والمذكّر والمؤنّث محايدان في كل الجمل («معي من الميراث»، «من اللي قريته»): الموضوعُ قد
    يكون أيَّ لفظ، ولا جنسَ له عنده يُقرأ. ومن لا يعرف الموضوعَ يقول ذلك ولا يختلق مصدراً.
    """
    match source:
        case "father":
            return _pick(shami, f"بابا علّمني {shown}", f"أبي علّمني {shown}")
        case "heritage":
            return _pick(
                shami,
                f"{shown} معي من الميراث، مو من بابا",
                f"{shown} معي من الميراث، لا من أبي",
            )
        case "read":
            return _pick(
                shami,
                f"{shown} من اللي قريته، مو من بابا",
                f"{shown} مما قرأتُه، لا من أبي",
            )
        case "other":
            return _pick(shami, f"ما بعرف مين علّمني {shown}", f"لا أعرف من علّمني {shown}")
        case _:
            return _pick(shami, f"ما بعرف {shown} أصلاً", f"لا أعرف {shown} أصلاً")


def is_admission(kind: SelfKind) -> bool:
    """أجوابُ هذا النوع إقرارٌ بالجهل لا معلومة؟ — سؤالُ الشعور كلُّه: لا جوابَ له فيقال فراغُ مالكه."""
    return kind in FEELING_KINDS
