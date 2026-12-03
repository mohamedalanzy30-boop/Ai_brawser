"""————— الرعي: أن يذهب وحده فيسدّ فجوةً من فجواته —————

الجوعُ في `hunger.py` رقمٌ يصف حاله، وهذا الملف هو ما يفعله به: يأخذ أشدَّ ما
يشتهيه فيذهب يسأل عنه — مكتبتَه أوّلاً ثم الموسوعة — ويرجع بحقيقةٍ واحدة عن
الكلمة بعينها. وهو **يبدأ الطلب بنفسه**: لا كلمةَ من أبيه في تلك اللحظة، ولا
سؤال. هذا هو النموّ الذاتي في هذا المشروع، لا أكثر منه ولا أقلّ.

——— وما لم يتغيّر ———

الأبُ ما زال واقفاً بين ما يجد وبين معرفته. والذي أُضيف هنا **صورةٌ ثانية من
إذنه لا التفافٌ عليه**: إذنٌ مسبقٌ عامّ يرفعه بيده (`Appetite.permitted`) فيصير
له أن يحفظ ما وجد بلا سؤالٍ في كل مرّة. وثلاثةُ قيودٍ تجعل هذا الإذن مأموناً:

 ١) **لا يُرفَع إلّا بيد الأب**، وافتراضُه «لا».
 ٢) **ووسمُ ما حُفظ `المقروء`** كوسم الكتاب: لا يبلغ اليقين، ويقوله «بظنّي»
    حتى يؤكّده أبوه بلسانه. ويُفصَل في أرقامه فيُعرَف كم دخل معرفته بلا لسانه.
 ٣) **وكلُّ ما أكل مكتوبٌ عنده**: `Appetite.eaten` تقول ما تعلّمه وحده، لفظاً
    لفظاً — فلا يجد الأب في ابنه معرفةً لا يعرف من أين جاءت.

وما لم يُؤذَن فيه يُعرَض ولا يُحفَظ، ويذهب مع الجلسة. والفراغُ خيرٌ من ادّعاء.

——— ولا يُختلَق شيء ———

خاب الجلب؟ يُقال: «دوّرت وما لقيت». وسقطت الشبكة؟ يُقال سببُها. والموضوعُ الذي
خاب فيه يُكتب في شهيّته فلا يُطلَب ثانيةً — وإلّا صار الرعي طَرقاً على بابٍ
مغلقٍ كلَّ نصف ساعة.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from . import sources
from .hunger import (
    Appetite,
    Gap,
    Knowledge,
    counted,
    facts_ar,
    gaps_of,
    hunger_of,
    note_reading,
)

if TYPE_CHECKING:
    from ..brain import SelfSearch

#: كم موضوعاً يرعى في المرّة الواحدة إن لم يُحدَّد. وثلاثةٌ لأن كلَّ واحدٍ منها
#: طلبٌ على شبكةٍ بمهلة اثنتي عشرة ثانية، وأبٌ ينتظر على جواله لا يُترك دقيقة.
ROUNDS = 3

#: ودون هذا الجوع لا يخرج وحده أصلاً: شبعانُ يذهب إلى الشبكة يستهلك بطارية
#: الجهاز في شيءٍ لا يحتاجه.
MIN_HUNGER = 0.25

#: كم يفصل بين رعيةٍ وأخرى في النموّ التلقائي — نصفُ ساعة، وهي مدّةُ هضم الوجبة
#: نفسُها في `hunger.py`. فلا يخرج ثانيةً قبل أن يعود جائعاً.
EVERY_MS = 30 * 60 * 1000.0

#: مكافأةُ لقمةٍ وجدها وحُفظت — خُمس مكافأة الأب (١٫٠): هو الذي يحكم على جوابٍ
#: قاله لأبيه، لا مقالةٌ قرأها وحده ولم يُصدّق عليها أحد.
FORAGE_FOUND_REWARD = 0.2

#: وأصغر من الإيجاب حجماً: خيبةُ بحثٍ لم يجد شيئاً أهون من خطإٍ يُصحّحه الأب.
FORAGE_MISSED_REWARD = -0.15


class Forager(Knowledge, Protocol):
    """ما يلزم للرعي: معرفةٌ تُقاس (`Knowledge`)، ولسانٌ يسأل، ويدٌ تحفظ إن أُذن.

    و`Zubair` يطابقه كما هو — `look_up` و`learn` فيه من قبل هذا الملف، وهما
    البابُ الذي يدخل منه إلى معرفته ما لم يبدأه أبوه.
    """

    async def look_up(self, word: str) -> SelfSearch: ...

    async def learn(self, found: SelfSearch, *, encountered: bool = False) -> str: ...

    def encountered(self, word: str) -> bool: ...

    async def self_judge(self, subject: str, object: str | None, reward: float) -> float: ...

    async def save(self) -> None: ...


@dataclass(slots=True)
class Bite:
    """موضوعٌ واحد ذهب إليه: ماذا اشتهى، وماذا وجد، وأدخل معرفته أم لا."""

    #: مفتاحُ الموضوع كما تُخزَّن به الحقائق
    word: str
    #: وصورتُه كما تُعرَض
    shown: str
    #: لماذا اشتهاه — من `Gap.why`
    why: str
    #: ما قاله هو عمّا وجد. الكلامُ كلامُه لا كلامُ الواجهة.
    said: str
    #: طرفا الحقيقة إن وجد حقيقة: («شمس»، «نجم»)
    fact: tuple[str, str] | None = None
    #: الجملةُ كما وردت في المقالة — ليحكم الأب على السياق
    sentence: str = ""
    #: تسمية المصدر: «ويكيبيديا: نجم»
    source: str = ""
    #: أدخلت معرفته فعلاً؟ لا تكون صحيحةً إلّا بإذنٍ قائم
    kept: bool = False
    #: سببُ الخيبة بالعربية إن خاب
    warning: str | None = None
    #: ما رجع به كما هو، ما دام معروضاً ينتظر إذناً. وحملُه هنا هو الذي يجعل
    #: الأب يُجيز بعد أن يقرأ بلا أن يُعاد الجلبُ من الشبكة — وهو نفسُه الذي
    #: يمرّ إلى `Zubair.learn`. ويسقط متى حُفظ: ما دخل معرفته لا يُعرَض ثانيةً.
    found: SelfSearch | None = None
    #: أسقطت الشبكةُ الطلبَ؟ وهذه **ليست خيبة**: لم يُسأل الموضوعُ أصلاً، فلا يُحسب مجرَّباً ولا
    #: يُحسّ به. قِيس على نسخةٍ من دماغ الجوال: انقطاعُ الشبكة دقيقةً واحدة في «يذهب بعيداً» أحرق
    #: ٢٨ فجوةً من ١٠٢ بلا أكلٍ ولا تنبيه، وكلُّها في نحو أربع دقائق.
    offline: bool = False


@dataclass(slots=True)
class GrazeReport:
    """حصيلةُ رعيةٍ واحدة."""

    bites: tuple[Bite, ...]
    #: كم حقيقةً دخلت معرفته فعلاً
    kept: int
    #: وكم حقيقةً عُرضت عليه ولم تُحفَظ لأن الإذن لم يُرفَع
    offered: int
    hunger_before: float
    hunger_after: float
    permitted: bool
    said: str

    @property
    def found(self) -> int:
        """كم موضوعاً رجع منه بشيء — حُفظ أو عُرض."""
        return self.kept + self.offered

    @property
    def offline(self) -> bool:
        """أسقطت الشبكةُ بعضَ هذه الرعية؟ — به يهدأ «يذهب بعيداً» بدل أن يدور كلَّ ثانيتين."""
        return any(bite.offline for bite in self.bites)


async def graze(
    mind: Forager,
    appetite: Appetite | None = None,
    *,
    rounds: int = ROUNDS,
    permitted: bool | None = None,
    now: float | None = None,
    judge: bool = True,
    topics: Sequence[Gap] | None = None,
    accept: Callable[[SelfSearch], bool] | None = None,
) -> GrazeReport:
    """يرعى: يأخذ أشدَّ ما يشتهيه فيذهب يسأل عنه، موضوعاً بعد موضوع.

    و`topics` مواضيعُ تُعطى له من خارج جوعه (منهجُ المدوّنة، `web/app.py:_corpus_gaps`) فتُرعى بدل فجواته — والطريقُ واحدٌ
    (`_bite`)، فالإذنُ وسمُ «المقروء» ومنعُ التكرار كلُّها تسري عليها كما على فجواته.

    و`accept` مرشِّحُ جودةٍ يُسأل قبل الحفظ **بلا رؤية**: ما لم يَقبله لا يُحفَظ ويُكتَب في المجرَّب فلا يُعاد (منهجُ المدوّنة يمرّره: `Zubair.curriculum_accepts`).

    و`permitted` تُقدَّم على ما في شهيّته إن مُرّرت — بها يقول الأب «هذه المرّة
    وحدها» بلا أن يرفع الإذن دائماً.

    و`judge=False` يقرأ ويحفظ **بلا** `self_judge` (تدريب اللوزة والعقد القاعدية بمكافأة كل لقمة).
    قِيس على نسخةٍ من دماغ الجوال، رعيٌّ واحدٌ بعينه مرّتين ١٥ دقيقة (١١٠ حقيقة): **بلا** `self_judge`
    لم يتغيّر قصدُ أيٍّ من ٢٠ جملةً عادية والامتحان ١٧١/١٧٤ كما كان، و**معه** تغيّرت استجابةُ ٧ منها
    وسقط `coh-03` («أحسنت» ← «ما وصلني شي عن هيك»). فالمكافأةُ هي التي تُزيح السياسة لا القراءة —
    ولذلك يمضي «يذهب بعيداً» بـ`judge=False`، وتبقى المكافأةُ للرعي الصامت الصغير وللحفظ بيد الأب.
    """
    appetite = appetite if appetite is not None else Appetite()
    allowed = appetite.permitted if permitted is None else bool(permitted)
    clock = time.time() * 1000 if now is None else float(now)

    before = hunger_of(len(gaps_of(mind, appetite, limit=0)), appetite, now=clock)

    wants = list(topics) if topics is not None else gaps_of(mind, appetite, limit=max(0, int(rounds)))
    # الرعيُ دراسةٌ ذاتية: وحده (مع الزحف) يُفتَح له النموذجُ على الويب افتراضاً — لا لكلام الأب (`sources.model_enabled`)
    with sources.self_study():
        bites = [
            await _bite(mind, appetite, gap, allowed=allowed, now=clock, judge=judge, accept=accept) for gap in wants
        ]
    if bites:
        # وشهيّتُه تُحفَظ ولو لم يأكل: ما خاب فيه مكتوبٌ فيها، ولولا الحفظ
        # لأعاد طلبَه بعد إغلاق التطبيق. و`learn` تحفظ الدماغ بنفسها، وهذه
        # كتابةٌ ثانيةٌ رخيصةٌ تُغني عن شرطٍ يُخطئ.
        await mind.save()

    after = hunger_of(len(gaps_of(mind, appetite, limit=0)), appetite, now=clock)
    kept = sum(1 for bite in bites if bite.kept)
    offered = sum(1 for bite in bites if bite.fact is not None and not bite.kept)
    return GrazeReport(
        bites=tuple(bites),
        kept=kept,
        offered=offered,
        hunger_before=before,
        hunger_after=after,
        permitted=allowed,
        said=_summarize(bites, kept, offered, before, after, allowed),
    )


async def _bite(
    mind: Forager,
    appetite: Appetite,
    gap: Gap,
    *,
    allowed: bool,
    now: float,
    judge: bool = True,
    accept: Callable[[SelfSearch], bool] | None = None,
) -> Bite:
    """موضوعٌ واحد من أوّله إلى آخره — ولا يُسقط تعثّرُه الرعيةَ كلَّها.

    فطلبٌ يتعثّر في موضوعٍ واحد (شبكةٌ تقطع، أو مقالةٌ تكسر قارئه) يجب أن يترك
    الموضوعات الباقية تمضي: الرعيُ يعمل وحده وقد لا يكون الأب حاضراً ليُعيده.
    """
    try:
        found = await mind.look_up(gap.shown)
    except Exception as error:
        # ولا يُبتلَع صامتاً: نوعُه يُكتب في التحذير فيصل إلى الأب
        appetite.missed(gap.word)
        return Bite(
            word=gap.word,
            shown=gap.shown,
            why=gap.why,
            said=f"تعثّر بحثُه عن «{gap.shown}».",
            warning=f"تعثّر: {type(error).__name__}",
        )

    if found.fact is None:
        # وانقطاعُ الشبكة غيرُ الخيبة: لم يُسأل الموضوعُ فيُحرَق. كان يُحرَق فتنتهي فجواتُه كلُّها
        # في دقائق ولا يأكل شيئاً — والأب لا يعلم أن عليه `forget_tried`.
        if found.offline:
            return Bite(
                word=gap.word,
                shown=gap.shown,
                why=gap.why,
                said=found.said,
                source=found.source,
                warning=found.warning,
                offline=True,
            )
        # ما خاب فيه لا يُعاد طلبُه. وما كان سببُه الشبكةَ فقد خرج بالأعلى.
        appetite.missed(gap.word)
        # وخيبةٌ مأذونةٌ تُحسّ خفيفاً — لا كخطإٍ يصحّحه الأب، بل كبحثٍ لم يثمر.
        # وبلا إذنٍ: لا يمسّ شيئاً غير هذه القائمة، كسائر ما لم يُحفَظ بعد.
        if allowed and judge:
            await mind.self_judge(gap.word, None, FORAGE_MISSED_REWARD)
        return Bite(
            word=gap.word,
            shown=gap.shown,
            why=gap.why,
            said=found.said,
            source=found.source,
            warning=found.warning,
        )

    fact = found.fact
    if accept is not None and not accept(found):
        # وَجد تعريفاً لا يبلغ مرشِّحَ الجودة: لا يُحفَظ ولا يُعرَض (لا أحدَ يراه) ولا يُعاد طلبُه
        appetite.missed(gap.word)
        return Bite(
            word=gap.word,
            shown=gap.shown,
            why=gap.why,
            said=found.said,
            source=found.source,
            warning="لا يبدو تعريفاً موثوقاً — تركه",
        )
    bite = Bite(
        word=gap.word,
        shown=gap.shown,
        why=gap.why,
        said=found.said,
        fact=(fact.subject, fact.object),
        sentence=fact.sentence,
        source=found.source,
        found=found,
    )
    if not allowed:
        # عُرض ولم يُحفَظ. ولا يُكتب في شهيّته أنه أكله: لم يأكل. ويبقى ما وجده
        # محمولاً في اللقمة، فإن أذِن الأب بعد أن قرأ حُفظ بلا جلبٍ ثانٍ.
        return bite

    # وما طلبه للفظٍ **صادفه في الحوار** (في ذكرياته: قاله أبوه أو علّمه به) يدخل معرفتَه؛ وما سواه (رآه وهو يقرأ، أو موضوعُ
    # منهج، أو محمولُ مقروءٍ لم يُذكر) قراءةٌ ذاتيةٌ تنتظر في مكتبته حتى يذكره أبوه (المرحلة ٤، `Library.stage`)
    await keep(mind, appetite, bite, now=now, judge=judge, encountered=mind.encountered(gap.word))
    if bite.kept and bite.sentence:
        # يجوع مما قرأ: ألفاظُ الجملة التي لا يعرفها تصير فجواتٍ أخفَّ شهوةً — انظر `hunger.SEEN_PER_BITE`
        note_reading(mind, appetite, bite.sentence, skip=set(bite.fact or ()))
    return bite


async def keep(
    mind: Forager,
    appetite: Appetite,
    bite: Bite,
    *,
    now: float | None = None,
    judge: bool = True,
    encountered: bool = False,
) -> str:
    """يحفظ ما وجده في هذه اللقمة — بإذن الأب — ويعيد ما يقوله بعد الحفظ.

    و`encountered`: صادفه في الحوار (أو رآه الأبُ فضغط «احفظها») فيدخل الجُداري؛ وإلا انتظر في المكتبة.

    وهي موضعُ الحفظ الوحيد في هذا الملف: يستدعيها الرعيُ حين يكون الإذن قائماً،
    وتستدعيها الواجهةُ حين يضغط الأب «احفظها» على ما عُرض عليه. ولو كُتب
    الحسابُ مرّتين لافترقا — فيُطعَم في موضعٍ ولا يُطعَم في الآخر.
    """
    if bite.found is None or bite.kept:
        return ""
    fact = bite.fact
    said = await mind.learn(bite.found, encountered=encountered)
    bite.said = said
    bite.kept = True
    bite.found = None
    appetite.feed(bite.word, 1, now=time.time() * 1000 if now is None else now)
    if fact is not None and judge:
        await mind.self_judge(fact[0], fact[1], FORAGE_FOUND_REWARD)
    await mind.save()
    return said


def _summarize(
    bites: list[Bite], kept: int, offered: int, before: float, after: float, allowed: bool
) -> str:
    """جملةٌ عربية تقول ما جرى بصدق — ولا تُسمّي خيبةً نجاحاً."""
    if not bites:
        return "لا فجوةَ مفتوحة الآن — كلُّ ما يقوله مفسَّرٌ عنده."
    moved = f" جوعه {_percent(before)}٪ ← {_percent(after)}٪."
    stalled = sum(1 for bite in bites if bite.offline)
    missed = len(bites) - kept - offered - stalled
    parts = [f"ذهب إلى {counted(len(bites), 'موضوعٍ واحد', 'موضوعين', 'مواضيع', 'موضوعاً')}"]
    if stalled:
        parts.append("وما في إنترنت فلم يُحسَب ذلك خيبة")
    if kept:
        parts.append(f"وحفظ {facts_ar(kept)} يتوقّعها صحيحة")
    if offered:
        parts.append(f"وعرض عليك {facts_ar(offered)} ولم يحفظها")
    if missed:
        which = "واحدٍ" if missed == 1 else ("اثنين" if missed == 2 else str(missed))
        parts.append(f"وخاب في {which}")
    # وسببُ العرض بلا حفظٍ يُقال في جملةٍ مستقلّة بعد التمام، لا معترضاً بينها
    why = " والإذن لم يُرفَع بعد." if offered and not allowed else ""
    return "، ".join(parts) + "." + why + moved


def _percent(value: float) -> int:
    """تقريبٌ إلى أقرب صحيح والنصفُ يصعد — كما في `growth.py` سواء."""
    return int(value * 100 + 0.5)


async def keep_grazing(
    mind: Forager,
    appetite: Appetite,
    *,
    every_ms: float = EVERY_MS,
    rounds: int = 1,
    min_hunger: float = MIN_HUNGER,
) -> AsyncIterator[GrazeReport]:
    """النموّ التلقائي: يرعى وحده كلّما جاع، ما دام هذا المولّد يُدار.

    ولا يخرج وهو شبعان: دون `min_hunger` يُخرج تقريراً فارغاً ولا يلمس شبكة —
    والبطاريةُ على جوال الأب حسابٌ يُحسب لا تفصيل.

    وما أكله وما خاب فيه يُحفظان في دماغه بعد كل رعية (`graze` تحفظ)، فلا يُعاد
    الطلبُ بعد إغلاق التطبيق.
    """
    while True:
        clock = time.time() * 1000
        hunger = hunger_of(len(gaps_of(mind, appetite, limit=0)), appetite, now=clock)
        if hunger < min_hunger:
            yield GrazeReport(
                bites=(),
                kept=0,
                offered=0,
                hunger_before=hunger,
                hunger_after=hunger,
                permitted=appetite.permitted,
                said=f"جوعه {_percent(hunger)}٪ — لم يخرج، ولم يُطلَب من الشبكة شيء.",
            )
        else:
            yield await graze(mind, appetite, rounds=rounds, now=clock)
        await asyncio.sleep(max(1.0, every_ms / 1000))


__all__ = [
    "EVERY_MS",
    "MIN_HUNGER",
    "ROUNDS",
    "Bite",
    "Forager",
    "GrazeReport",
    "graze",
    "keep",
    "keep_grazing",
]
