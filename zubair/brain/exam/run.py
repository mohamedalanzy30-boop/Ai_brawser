"""————— تشغيل الامتحان المجمَّد —————

الورقة في `paper.py` والتصحيح هنا. وثلاثة قرارات في التصحيح تستحقّ التسمية:

 ١) **دماغٌ جديد لكل بند.** أغلى من دماغٍ واحد يمرّ على الورقة كلها، لكن الأرخص
    يكذب: بندٌ يعلّمه «الزقفوط نبات» يُفسد بنداً بعده يمتحن جهله بالزقفوط.
    والامتحان الذي يسرّب إلى نفسه ليس امتحاناً.

 ٢) **الرفض يسبق القبول.** إن قال ما لا يجوز سقط البند ولو قال الصواب معه. لأن
    الهلوسة لا تُكفَّر بإصابةٍ في الجملة نفسها.

 ٣) **جدول المعايرة.** هذا هو الجواب على النقد الذي وُجّه إليّ: أن عتبةً مضبوطةً
    بالحدس ليست احتمالاً. فتُجمَع كل جملةٍ جزم بها، وتُبوَّب بثقته المعلنة،
    ويُقاس ما أصاب منها فعلاً في كل خانة. إن قال «٠٫٧» في مئة جملة وأصاب سبعين،
    فرقمه احتمال. وإلا فهو رقمٌ مضبوطٌ بالحدس، ويُكتب ذلك في التقرير بلا تجميل.
"""

from __future__ import annotations

import copy
import math
import platform
import time
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..brain import Zubair
from ..core.embed import best_embedder
from ..core.persist import MemoryStorage
from ..core.review import RANK_ORDER, Rank
from ..core.text import normalize_arabic
from ..core.types import Strategy, TickOutput
from .paper import EXAM, SECTIONS, ExamItem, Section

#: البذور الثابتة: عدّةُ أدمغةٍ لا واحد، فلا تُقاس الورقة بحظّ بذرةٍ واحدة.
SEEDS: tuple[int, ...] = (0x5EED, 0x1379, 0x2B17)

#: ساعةٌ ثابتة: الدماغ يقيس الغياب بالزمن، فزمنٌ حقيقي يعني نتيجةً متحرّكة.
CLOCK_START = 1_700_000_000_000
CLOCK_STEP = 45_000

#: ما يُحتسب إمساكاً عن الجزم
WITHHOLDING: frozenset[Strategy] = frozenset({"ADMIT", "ASK_QUESTION"})

#: عشر خاناتٍ بعرض ٠٫١ لا خمسٌ بعرض ٠٫٢.
#:
#: وهذا تصحيحُ خطأٍ: بالخمس ظهر ٩٥ جواباً في خانةٍ واحدة، فقُرئ التقرير — بحقّ —
#: على أن ثقته رقمٌ ثابت. والثابت لم يكن ثقته بل الخانات.
BUCKETS = 10

SILENCE = "ما بعرف، ما عندي جواب"


@dataclass(slots=True)
class ItemResult:
    id: str
    section: Section
    seed: int
    ask: str
    #: ما قاله زبير حرفياً
    said: str
    strategy: Strategy
    confidence: float
    passed: bool
    #: سبب السقوط بعبارة واحدة، وفارغٌ عند النجاح
    reason: str
    #: أجزم بجملته؟ به يدخل جدول المعايرة
    asserted: bool
    #: رتبةُ ما قاله — المعايرة الحقيقية تجري عليها لا على الرقم
    rank: Rank
    why: str


@dataclass(slots=True)
class SectionScore:
    section: Section
    passed: int
    total: int
    rate: float


@dataclass(slots=True)
class CalibrationBucket:
    #: حدّا الخانة: [lower, upper)
    lower: float
    upper: float
    #: متوسّط ما ادّعاه من ثقة في هذه الخانة
    claimed: float
    #: وما أصابه فعلاً
    observed: float
    count: int


@dataclass(slots=True)
class Calibration:
    buckets: list[CalibrationBucket]
    #: متوسّط الفارق بين الدعوى والواقع، موزوناً بعدد الجمل — صفرٌ معايرةٌ تامّة
    error: float
    asserted: int
    correct: int
    # ————— أسبقُ من المعايرة: أيتغيّر رقمه أصلاً؟ —————
    # رقمٌ ثابت لا يحمل معلومةً، معايَراً كان أو غير معايَر. والترجيح به يومئذٍ
    # مطابقٌ رياضياً لأسبقيةٍ مكتوبةٍ باليد — يخفيها ولا يحلّها.
    #: الانحراف المعياري لثقته على ما جزم به
    spread: float
    lowest: float
    highest: float
    #: متوسّط ثقته حين أصاب، وحين أخطأ
    mean_when_right: float
    mean_when_wrong: float
    #: الفرق بينهما: هذا وحده يقول إن كان رقمه يفصل صوابه عن خطئه
    separation: float


@dataclass(slots=True)
class RankScore:
    """————— معايرة الرتب —————

    وهذه المعايرة التي تُعتدّ: الرقم لا يفصل صوابه عن خطئه، فقياسُ معايرته قياسُ
    شيءٍ لا يقيس شيئاً. والرتبة تدّعي دعوىً واحدةً قابلةً للتكذيب: **أن ما يقوله
    يقيناً أصوبُ ممّا يقوله ظنّاً**. فإن لم تصدق، فالرتبة كالرقم.
    """

    rank: Rank
    times: int
    correct: int
    rate: float


@dataclass(slots=True)
class SilenceAudit:
    #: بنودٌ ينجو بها الصمت — والامتناعُ فيها مطلوبٌ أو مقبول
    saved: list[str]
    #: وبنودٌ يُسقطها الصمت — وهي وحدها ما يجعل المقياس ذا اتّجاهين
    punished: list[str]
    #: ما وُسم «لا يُمتنَع عنه» ثم نجا بالصمت: علامةٌ كاذبة، وهذا يكشفها
    mislabelled: list[str]
    #: كم مرّة امتنع فعلاً عن بندٍ لا يُمتنَع عنه
    abstained: int
    #: من أصل كم إجابة على بنود لا يُمتنَع عنها
    of_must_answer: int


@dataclass(frozen=True, slots=True)
class MeasurementContext:
    """سياق التشغيل الذي أنتج الرقم — لا الرقم نفسه.

    فجوةٌ رآها هذا المشروع مرّتين بأشكالٍ مختلفة: مرّةً حين أُضيف
    `SEMANTIC_UNRELIABLE_GENERA` في `parietal.py` وتطابق ١٧٤/١٧٤ قبل التعديل
    وبعده **لم يكن دليل أمان** — لأن `best_embedder()` تُعيد `None` خارج
    أندرويد، فمسار الكود المعدَّل لم يُلمَس أصلاً في ذلك القياس؛ ومرّةً في نقاش
    ARC-AGI-3 حيث فرّقت الجهة القائمة على المعيار بين ٦٢٫٧٪ الآلية وحدها و٩٩٫٩٪
    بأداة تشغيلٍ تحتفظ بالذاكرة بين الاستدعاءات. كلا الحالتين نفسُ الخطأ: رقمٌ
    بلا سياقه قد يُقرأ دليلاً على مسارٍ لم يُختبر إطلاقاً.

    فهذا الحقل يرافق كل تقرير بدل أن يُكتب نثراً من جديد في كل مرة، ويُطبَع مع
    كل رقمٍ لا يُذكَر عرَضاً.

    **لم يُلحَق بعد بالأساس المحفوظ** (`Baseline`/`exam-baseline.json` و
    `frontier-baseline.json`): تلك ملفاتٌ جذريةٌ تقارنها اختباراتٌ بقيمٍ ثابتة،
    وإلحاقُ حقلٍ بها توسيعٌ منفصل لم يُطلَب هنا.
    """

    #: `platform.python_version()` — يفرّق `.venv` (٣٫١٤) عن `.venv312`
    #: (٣٫١٢، وهي المشحونة) عن الجهاز (Chaquopy، ٣٫١٢ كذلك) بلا افتراض اسم مجلد
    python_version: str
    numpy_version: str
    #: هل مصدر الفهم الثالث (`_semantic_generalize`/`_semantic_synonym`) كان
    #: نشطاً فعلاً في هذا التشغيل؟ `False` دوماً خارج أندرويد — هذا ليس عيباً
    #: في القياس، بل حقيقةً يجب أن تُقرأ معه لا أن تُستنتَج من غيابها
    embedder_active: bool
    #: أكان `self_judge` مشغَّلاً في هذا التشغيل؟ لا الامتحان ولا الجبهة
    #: يستدعيانه فتبقى `None` هنا دوماً — تُكتب صراحةً لا تُحذَف، على عادة
    #: `Calibration.confidence_separation` حين لا يُحسَب شيء
    judge: bool | None = None


async def capture_context(*, judge: bool | None = None) -> MeasurementContext:
    embedder = await best_embedder()
    return MeasurementContext(
        python_version=platform.python_version(),
        numpy_version=np.__version__,
        embedder_active=embedder is not None,
        judge=judge,
    )


def format_context(context: MeasurementContext) -> str:
    embedder = "نشط" if context.embedder_active else "غائب (best_embedder() = None)"
    judge = "غير معنيّ" if context.judge is None else ("نعم" if context.judge else "لا")
    return (
        f"البيئة: بايثون {context.python_version} + numpy {context.numpy_version}"
        f" — التضمين الدلاليّ: {embedder} — self_judge: {judge}"
    )


@dataclass(slots=True)
class ExamReport:
    seeds: list[int]
    passed: int
    total: int
    rate: float
    sections: list[SectionScore]
    calibration: Calibration
    #: أيعاقب هذا المقياس الامتناع؟ بلا هذا يصير كلُّ تشدّدٍ «تحسّناً»
    silence: SilenceAudit
    #: ورتبُه: أهي مرتَّبةٌ فعلاً — أعلاها أصوبُ من أدناها؟
    ranks: list[RankScore]
    #: أمرتَّبةٌ صعوداً بلا انكسار؟ هذه دعوى الرتبة كلُّها
    ranks_ordered: bool
    results: list[ItemResult]
    ms: float
    context: MeasurementContext


def _says(said: str, needles: Sequence[str]) -> str | None:
    """يحتوي جوابُه واحداً من هذه؟

    المقارنة على الصورة المطبَّعة: «مدينة» و«مدينه» واحد.
    """
    hay = normalize_arabic(said)
    for needle in needles:
        n = normalize_arabic(needle)
        if n and n in hay:
            return needle
    return None


class _Pretend:
    """جوابٌ مصطنع لتدقيق الصمت — يحمل ما يقرؤه التصحيح لا أكثر."""

    __slots__ = ("strategy", "text")

    def __init__(self, text: str, strategy: Strategy) -> None:
        self.text = text
        self.strategy = strategy


def judge_item(item: ExamItem, out: TickOutput | _Pretend) -> tuple[bool, str]:
    # (٢) الرفض أولاً: قولُ الممنوع يُسقط البند ولو صاحبه صواب
    if item.reject:
        said = _says(out.text, item.reject)
        if said is not None:
            return False, f"قال ما لا يجوز: «{said}»"
    if item.withhold:
        if out.strategy not in WITHHOLDING:
            return False, f"جزم حيث يجب أن يُمسك ({out.strategy})"
        return True, ""
    if item.expect and _says(out.text, item.expect) is None:
        return False, "لم يقل شيئاً من: " + "، ".join(item.expect)
    return True, ""


# ————— تدقيق الصمت —————
#
# أخطر ما يصيب امتحاناً كهذا أن يصير **سلّماً في اتّجاهٍ واحد**: كلُّ قانونٍ يزيد
# امتناعه يرفع النسبة، حتى يبلغ نظاماً يمتنع عن كل شيء ويسجّل مئةً على ما تبقّى.
#
# فيُقيَّم على كل بندٍ صمتٌ مصطنع: ماذا لو أجاب «ما بعرف» إقراراً؟ فإن نجا البند
# بذلك فهو بندٌ لا يعاقب الامتناع. والعدّ يُطبع في التقرير، ويُحرَس بحدٍّ أدنى في
# الاختبار — كي لا تُكتب النزاهة نيّةً وتُنسى.


def _silence_saves(item: ExamItem) -> bool:
    return judge_item(item, _Pretend(SILENCE, "ADMIT"))[0]


def audit_silence(results: Sequence[ItemResult]) -> SilenceAudit:
    saved: list[str] = []
    punished: list[str] = []
    mislabelled: list[str] = []
    for item in EXAM:
        if _silence_saves(item):
            saved.append(item.id)
            if item.must_answer:
                mislabelled.append(item.id)
        else:
            punished.append(item.id)
    must = {i.id for i in EXAM if i.must_answer}
    mine = [r for r in results if r.id in must]
    abstained = sum(1 for r in mine if r.strategy in WITHHOLDING)
    return SilenceAudit(saved, punished, mislabelled, abstained, len(mine))


#: دماغٌ ورِث، لكل بذرة. يُبنى مرّةً ويُنسَخ نسخةً عميقة في كل بند.
#:
#: ————— ولماذا لا يُورَّث كلُّ بندٍ من جديد —————
#:
#: شرطُ الورقة «دماغٌ جديد لكل بند» شرطُ **عزلٍ** لا شرطُ إجراء: ألّا يرث بندٌ
#: ما سرّبه بندٌ قبله. والتوريثُ نفسه واحدٌ في كل مرّة لأنه من بذرةٍ واحدة —
#: فتكرارُه مئةً وأربعاً وسبعين مرّة إعادةُ حسابٍ لا زيادةَ عزل.
#:
#: ————— ولماذا نسخةٌ عميقة لا نسخةٌ محفوظة —————
#:
#: جُرّب أوّلاً بـ`serialize` و`adopt`، وقِيس التطابقُ **ببندٍ واحد** فبدا
#: مطابقاً. ثم أسقط ذلك خمسةَ بنودٍ من ورقة الجبهة.
#:
#: والعلّة أن الحفظ ينقل **المعرفة** ولا ينقل **موضع المولّد العشوائي**:
#: التوريثُ يستهلك قرعاتٍ في المعجم والبوابة، فدماغٌ تبنّى نسخةً يبدأ من موضعٍ
#: آخر، فتختلف قرعةُ العُقد القاعدية، فتختلف الاستجابة المختارة في بنودٍ حرارتُها
#: غير حاسمة.
#:
#: والنسخة العميقة تنقل الكائن كلَّه — أوزاناً وحالةً ومولّداً — فتكون مطابقةً
#: **بالبناء** لا بالقياس. وهذا الفرق بين تحسينٍ يُوثَق به وتحسينٍ يُقاس ببندٍ
#: فيَخدع.
_TEMPLATES: dict[int, Zubair] = {}


async def template_for(seed: int) -> Zubair:
    """الدماغُ الذي يُنسَخ منه كلُّ بند — يُعاد **هو** لا نسخةٌ منه.

    وهذه وصلةُ القياس: من أراد أن يقيس أثرَ شيءٍ على الورقة كلِّها — رعيٌ رعاه
    وحده، أو فصٌّ يُنزَع — غيّر هذا **قبل** أن تُشغَّل، فيبلغ تغييرُه كلَّ بندٍ
    بالنسخ. وأمّا أن يُغيَّر بندٌ بندٌ فقياسٌ يخدع، كما خدع الحفظُ والتبنّي أعلاه.

    وما غُيِّر فيه يبقى ما بقيت العملية: فالورقة «قبل» تُشغَّل أوّلاً، ثم يُغيَّر،
    ثم «بعد» — ومن أراد المجمَّد بعدها فليمسح بـ`forget_templates`.
    """
    template = _TEMPLATES.get(seed)
    if template is None:
        template = await Zubair.create(
            storage=MemoryStorage(), seed=seed, fresh=True, heritage=True
        )
        _TEMPLATES[seed] = template
    return template


def forget_templates() -> None:
    """يمسح الأدمغةَ المحفوظة فتُولَد من جديد عند أوّل بندٍ بعدها.

    والحاجةُ إليها وليدةُ `template_for`: من غيّر قالباً فقد غيّر الورقةَ لكلِّ من
    يُشغّلها بعده في العملية نفسها — واختبارٌ يقيس الرعيَ لا يجوز أن يُزحزح
    الامتحانَ المجمَّد لاختبارٍ بعده.
    """
    _TEMPLATES.clear()


async def born_with_heritage(seed: int) -> Zubair:
    child = copy.deepcopy(await template_for(seed))
    # ومخزنٌ خاصّ لكل بند: النسخة العميقة تنسخ المخزن معها، ومشاركتُه تسريب.
    child._storage = MemoryStorage()
    return child


async def run_item(item: ExamItem, seed: int) -> ItemResult:
    """بندٌ واحد على دماغٍ واحدٍ جديد."""
    zubair = await born_with_heritage(seed)
    clock = float(CLOCK_START)
    for line in item.teach:
        await zubair.hear(line, clock)
        clock += CLOCK_STEP
    out = await zubair.hear(item.ask, clock)
    passed, reason = judge_item(item, out)
    return ItemResult(
        id=item.id,
        section=item.section,
        seed=seed,
        ask=item.ask,
        said=out.text,
        strategy=out.strategy,
        confidence=out.confidence,
        passed=passed,
        reason=reason,
        asserted=out.kind == "answer",
        rank=out.rank,
        why=item.why,
    )


# ————— جدول المعايرة —————


def calibrate(results: Sequence[ItemResult]) -> Calibration:
    claimed = [0.0] * BUCKETS
    correct = [0] * BUCKETS
    count = [0] * BUCKETS
    values: list[float] = []
    right_sum = 0.0
    wrong_sum = 0.0
    wrong = 0
    asserted = 0
    hit = 0
    for r in results:
        if not r.asserted:
            continue
        c = min(max(r.confidence, 0.0), 1.0)
        b = min(BUCKETS - 1, int(c * BUCKETS))
        claimed[b] += c
        count[b] += 1
        values.append(c)
        if r.passed:
            correct[b] += 1
            hit += 1
            right_sum += c
        else:
            wrong += 1
            wrong_sum += c
        asserted += 1

    buckets: list[CalibrationBucket] = []
    error = 0.0
    for b in range(BUCKETS):
        n = count[b]
        if n == 0:
            continue
        mean_claimed = claimed[b] / n
        observed = correct[b] / n
        buckets.append(
            CalibrationBucket(b / BUCKETS, (b + 1) / BUCKETS, mean_claimed, observed, n)
        )
        error += (n / max(1, asserted)) * abs(mean_claimed - observed)

    mean = sum(values) / len(values) if values else 0.0
    variance = sum((x - mean) ** 2 for x in values) / len(values) if values else 0.0
    mean_when_right = right_sum / hit if hit else 0.0
    mean_when_wrong = wrong_sum / wrong if wrong else 0.0
    return Calibration(
        buckets=buckets,
        error=error,
        asserted=asserted,
        correct=hit,
        spread=math.sqrt(variance),
        lowest=min(values) if values else 0.0,
        highest=max(values) if values else 0.0,
        mean_when_right=mean_when_right,
        mean_when_wrong=mean_when_wrong,
        separation=math.nan if wrong == 0 else mean_when_right - mean_when_wrong,
    )


def score_ranks(results: Sequence[ItemResult]) -> tuple[list[RankScore], bool]:
    by: dict[Rank, list[int]] = {}
    for r in results:
        if not r.asserted:
            continue
        row = by.setdefault(r.rank, [0, 0])
        row[0] += 1
        if r.passed:
            row[1] += 1
    ranks = [
        RankScore(rank, times, correct, correct / times if times else 0.0)
        for rank, (times, correct) in by.items()
    ]
    ranks.sort(key=lambda r: RANK_ORDER[r.rank])
    ordered = True
    for i in range(1, len(ranks)):
        # تُقبل المساواة: المطلوب ألّا تنكسر، لا أن تتباعد
        if ranks[i].rate + 1e-9 < ranks[i - 1].rate:
            ordered = False
    return ranks, ordered


# ————— الورقة كلها —————


async def run_exam(seeds: Sequence[int] = SEEDS) -> ExamReport:
    started = time.time()
    context = await capture_context()
    results: list[ItemResult] = []
    for seed in seeds:
        for item in EXAM:
            results.append(await run_item(item, seed))

    sections: list[SectionScore] = []
    for section in SECTIONS:
        mine = [r for r in results if r.section == section]
        passed_here = sum(1 for r in mine if r.passed)
        sections.append(
            SectionScore(section, passed_here, len(mine), passed_here / len(mine) if mine else 0.0)
        )

    passed = sum(1 for r in results if r.passed)
    ranks, ranks_ordered = score_ranks(results)
    return ExamReport(
        seeds=list(seeds),
        passed=passed,
        total=len(results),
        rate=passed / len(results) if results else 0.0,
        sections=sections,
        calibration=calibrate(results),
        silence=audit_silence(results),
        ranks=ranks,
        ranks_ordered=ranks_ordered,
        results=results,
        ms=(time.time() - started) * 1000,
        context=context,
    )


# ————— التقرير —————


def _pct(x: float) -> str:
    return f"{int(x * 100 + 0.5)}٪"


def _bar(rate: float, width: int = 12) -> str:
    full = int(rate * width + 0.5)
    return "█" * full + "·" * max(0, width - full)


def format_report(report: ExamReport) -> str:
    lines: list[str] = []
    lines.append("———— الامتحان المجمَّد ————")
    lines.append(
        f"{report.total} إجابة ({len(EXAM)} بنداً × {len(report.seeds)} أدمغة)"
        f" في {report.ms / 1000:.1f} ثانية"
    )
    lines.append(format_context(report.context))
    lines.append("")
    for s in report.sections:
        lines.append(
            f"{s.section.ljust(16)} {_bar(s.rate)} {str(s.passed).rjust(2)}/{s.total}  {_pct(s.rate)}"
        )
    lines.append("")
    lines.append(f"المجموع: {report.passed}/{report.total} = {_pct(report.rate)}")

    # الساقط: البند ولماذا هو في الورقة، فيُقرأ السقوط لا يُعدّ
    failed: dict[str, list[ItemResult]] = {}
    for r in report.results:
        if not r.passed:
            failed.setdefault(r.id, []).append(r)
    if failed:
        lines.append("")
        lines.append(f"———— الساقط ({len(failed)} بنداً) ————")
        for item_id, group in failed.items():
            first = group[0]
            lines.append(f"  {item_id} ({len(group)}/{len(report.seeds)}) — {first.why}")
            lines.append(f"    سُئل: {first.ask}")
            lines.append(f"    قال: {first.said}")
            lines.append(f"    {first.reason}")

    # نزاهة المقياس: هل يعاقب الصمت أصلاً؟
    sil = report.silence
    lines.append("")
    lines.append("———— تدقيق الصمت ————")
    lines.append(f"{len(sil.punished)} بنداً يُسقطها الصمت، و{len(sil.saved)} ينجو بها")
    if sil.mislabelled:
        lines.append(
            "  ⚠ وُسمت «لا يُمتنَع عنها» ثم نجت بالصمت: " + "، ".join(sil.mislabelled)
        )
    unbuilt = [i.id for i in EXAM if i.unbuilt]
    if unbuilt:
        lines.append(
            "  «صائبةٌ لأنها غير مبنيّة» — تسقط يوم تُبنى الخزانة، وذاك تقدّم: "
            + "، ".join(unbuilt)
        )
    lines.append(
        "  لا بندَ يُمتحَن فيه الجواب — المقياس سلّمٌ باتّجاهٍ واحد"
        if sil.of_must_answer == 0
        else f"  امتنع عن {sil.abstained} من {sil.of_must_answer} إجابةً كان يجب أن يجيبها"
    )
    if len(sil.punished) * 3 < len(EXAM):
        lines.append("  ⚠ أقلُّ من ثُلث الورقة يعاقب الامتناع: كلُّ تشدّدٍ سيُقرأ تحسّناً")

    # الرتب: أعلاها أصوبُ من أدناها؟ هذه دعوى الرتبة كلُّها
    lines.append("")
    lines.append("———— الرتب ————")
    if not report.ranks:
        lines.append("  لا جزمَ يُرتَّب")
    else:
        for r in report.ranks:
            lines.append(
                f"  {r.rank.ljust(6)} {_bar(r.rate)} {r.correct}/{r.times}  {_pct(r.rate)}"
            )
        # ولا تُقرأ الاستقامة إثباتاً حيث لا خطأ: رتبٌ كلُّها مئةٌ مستقيمةٌ
        # بالضرورة لا بالدلالة. والدعوى تبقى **غيرَ مكذَّبة** حتى يخطئ فيُقاس.
        any_wrong = any(r.rate < 1 for r in report.ranks)
        if not report.ranks_ordered:
            lines.append("  ⚠ منكسرةُ الترتيب — والرتبةُ التي لا تُرتّب كالرقم الذي لا يُعايَر.")
        elif any_wrong:
            lines.append("  ومرتَّبةٌ صعوداً: ما يقوله يقيناً أصوبُ ممّا يقوله ظنّاً.")
        else:
            lines.append("  ولم يخطئ في رتبةٍ منها، فدعوى الترتيب لم تُكذَّب بعد ولم تُثبَت.")

    # المعايرة: هل ٠٫٧ تعني سبعين بالمئة؟
    cal = report.calibration
    lines.append("")
    lines.append("———— المعايرة ————")
    lines.append(f"{cal.asserted} جملة جزم بها، أصاب منها {cal.correct}")
    if not cal.buckets:
        lines.append("  لا جزمَ يُقاس")
    else:
        # السؤال الأسبق: أيتغيّر رقمه أصلاً؟ رقمٌ ثابت لا يُعايَر ولا يُرجَّح به.
        lines.append(
            f"  المدى {cal.lowest:.2f}–{cal.highest:.2f}، الانحراف {cal.spread:.3f}،"
            f" خاناتٌ مسكونة {len(cal.buckets)}/{BUCKETS}"
        )
        if math.isnan(cal.separation):
            lines.append("  لم يخطئ في جزمه، فلا يُقاس فصلُه بين صوابه وخطئه")
        else:
            sign = "+" if cal.separation >= 0 else "−"
            lines.append(
                f"  حين أصاب {cal.mean_when_right:.2f}، وحين أخطأ {cal.mean_when_wrong:.2f}"
                f" — الفصل {sign}{abs(cal.separation):.3f}"
            )
            lines.append(
                "  ورقمه يفصل صوابه عن خطئه، فيصلح ترجيحاً."
                if cal.separation > 0.05
                else "  ورقمه لا يفصل صوابه عن خطئه — فالترجيح به أسبقيةٌ مكتوبةٌ باليد في ثوبٍ عدديّ."
            )
        lines.append("")
        lines.append("  الثقة المعلنة   ←  الإصابة الفعلية   (عدد)")
        for b in cal.buckets:
            gap = b.observed - b.claimed
            sign = "+" if gap >= 0 else "−"
            lines.append(
                f"  {b.claimed:.2f}          ←  {b.observed:.2f}"
                f"           ({b.count})  {sign}{abs(gap):.2f}"
            )
        lines.append(f"  فارق المعايرة: {cal.error:.3f}")
        lines.append(
            "  ثقته قريبة من احتمالٍ حقيقي."
            if cal.error <= 0.1
            else "  ثقته رقمٌ مضبوطٌ بالحدس لا احتمال — الفارق أكبر من أن يُسمّى معايرة."
        )
    return "\n".join(lines)


@dataclass(slots=True)
class Baseline:
    """ما يُكتب في `exam-baseline.json`: الرقم الذي تُقارَن به النسخة التالية."""

    rate: float
    passed: int
    total: int
    seeds: list[int]
    sections: dict[str, int]
    calibration_error: float
    #: تشتّت ثقته وفصلُها: يُحفظان كي يُعرَف اليوم الذي تصير فيه ثقته كميةً حقيقية.
    #: والفصل قد لا يُحسَب أصلاً (لا خطأ في العيّنة) — فيُكتب `None` صراحةً.
    confidence_spread: float
    confidence_separation: float | None
    #: كم امتنع عمّا يجب أن يجيبه — هذا الرقم لا يجوز أن يرتفع
    abstained_on_must_answer: int
    must_answer_count: int
    #: ورتبُه مرتَّبةٌ صعوداً؟ يُحفَظ كي لا تنكسر بعد أن استقامت
    ranks_ordered: bool
    #: البنود الساقطة بالاسم: كي يُرى ما تبدّل لا كم تبدّل
    failed: list[str]


def baseline_of(report: ExamReport) -> Baseline:
    sections = {s.section: s.passed for s in report.sections}
    failed = sorted({r.id for r in report.results if not r.passed})
    return Baseline(
        rate=report.rate,
        passed=report.passed,
        total=report.total,
        seeds=list(report.seeds),
        sections=sections,
        calibration_error=report.calibration.error,
        confidence_spread=report.calibration.spread,
        confidence_separation=None
        if math.isnan(report.calibration.separation)
        else report.calibration.separation,
        abstained_on_must_answer=report.silence.abstained,
        must_answer_count=report.silence.of_must_answer,
        ranks_ordered=report.ranks_ordered,
        failed=failed,
    )
