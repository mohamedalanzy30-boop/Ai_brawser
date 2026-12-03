"""الدوافع والمشاعر: ثلاثةُ عيوبٍ قِيست على دماغ الجوال وعلى وليدٍ عاش حياةً مصطنَعة.

١. **اللوزةُ لا تتعوّد**: تُعطي على دماغ الجوال ‎+٠٫٩٩٨ لكل جملةٍ عادية (حتى «غلط»)، وعند الوليد بعد خمسة
   تصحيحاتٍ تصير ‎-١٫٠‎ على كل شيء — فكانت المشاعرُ تقرأ هذا الرقمَ الخام فتبقى السعادةُ (أو الحزنُ)
   مرفوعةً بلا سبب. الحلّ `Amygdala.appraise`: ما يُشعَر به انحرافُ الوسم عن معتاده لا مستواه.
٢. **المللُ يُمحى دفعةً ويفوته التكرارُ المطبَّع**: جملةٌ واحدة جديدة تُصفّره من ٠٫٨٤، وتبادلُ صيغتين تختلفان
   بمسافةٍ أو علامةٍ لا يُعدّ تكراراً قطّ.
٣. **المفاجأةُ عمياء**: دوبامين العقد القاعدية صفرٌ حين فرض القانونُ الاستراتيجية (وهو أغلب الأسئلة)،
   فيُصحَّح جوابٌ محسومٌ بعد ١٥ مدحاً ولا مفاجأة (٠٫٠٠)، و`rpe` نواة المتكأ يُحسَب ثم يُرمى.

وكلُّ اختبارٍ هنا سقط على الشيفرة القديمة قبل الإصلاح (شاهدٌ سالب): اختبارٌ لم يُرَ يسقط لا يُصدَّق.
"""

from __future__ import annotations

import pytest

from tests.conftest import newborn
from zubair.brain.brain import Zubair
from zubair.brain.core.types import Feedback
from zubair.brain.lobes.limbic import Amygdala

T0 = 1_790_000_000_000.0
STEP = 30_000.0

QUESTIONS = ["شو القطة؟", "كيف الفيل؟", "شو الكلب؟", "شو التفاح؟", "شو الشمس؟", "شو الماء؟"]
FACTS = ["القطة حيوان", "الفيل كبير", "الكلب وفي", "التفاح فاكهة", "الشمس نجم", "الماء سائل", "البحر واسع", "القمر جميل"]


class _Clock:
    def __init__(self) -> None:
        self.t = T0

    def tick(self) -> float:
        self.t += STEP
        return self.t


async def _praised_life(clock: _Clock, praises: int = 15) -> Zubair:
    z = await newborn()
    for fact in FACTS[:4]:
        await z.hear(fact, clock.tick())
    for n in range(praises):
        await z.hear(QUESTIONS[n % len(QUESTIONS)], clock.tick())
        await z.judge(Feedback(verdict="praise"))
    return z


# ————— ١) اللوزة: تقييمٌ نسبةً إلى المعتاد —————


def test_التقييم_الثابت_لا_يُشعَر_به_مهما_بلغ_مستواه() -> None:
    amygdala = Amygdala()
    values = [amygdala.appraise(0.998) for _ in range(30)]
    assert all(abs(v) < 1e-9 for v in values), "مستوىً مقيمٌ عند +٠٫٩٩٨ لا ينبغي أن يُشعِر بشيء"


def test_الانحراف_عن_المعتاد_يُشعَر_به_ثم_يُتعوَّد_عليه() -> None:
    amygdala = Amygdala()
    for _ in range(10):
        amygdala.appraise(0.9)
    drop = amygdala.appraise(0.2)
    assert drop < -0.6, f"هبوطٌ حقيقي من ٠٫٩ إلى ٠٫٢ يجب أن يُشعَر به: {drop}"
    later = [amygdala.appraise(0.2) for _ in range(15)]
    assert abs(later[-1]) < 0.05, "ثم يصير معتاداً الجديد فلا يُشعَر به"
    rise = amygdala.appraise(0.9)
    assert rise > 0.4, "والعودةُ إلى الأعلى انحرافٌ كذلك"


def test_أوّل_ما_يراه_يبدأ_منه_فلا_قفزةَ_عند_أوّل_فتح() -> None:
    amygdala = Amygdala()
    assert amygdala.appraise(-0.97) == 0.0


def test_التقييم_يتحمّل_القيم_غير_المنتهية() -> None:
    amygdala = Amygdala()
    amygdala.appraise(0.5)
    assert amygdala.appraise(float("nan")) == pytest.approx(-0.5, abs=1e-9)
    assert -1.0 <= amygdala.appraise(float("inf")) <= 1.0


def test_معتاده_يُحفَظ_ويُستأنف_ودماغٌ_بلا_مفتاحه_يُفتَح() -> None:
    amygdala = Amygdala()
    for _ in range(20):
        amygdala.appraise(0.8)
    state = amygdala.save()
    assert state["baseline"] == pytest.approx(0.8, abs=1e-6)

    restored = Amygdala()
    restored.load(state)
    assert restored.appraise(0.8) == pytest.approx(0.0, abs=1e-6), "لا قفزةَ بعد إعادة الفتح"

    old = {k: v for k, v in state.items() if k != "baseline"}
    legacy = Amygdala()
    legacy.load(old)  # type: ignore[arg-type]
    assert legacy.appraise(-0.9) == 0.0, "دماغٌ قديم يبدأ من أوّل ما يرى"


@pytest.mark.asyncio
async def test_حزنٌ_بعد_تصحيحاتٍ_يخفت_بالهدوء_لا_يبقى_على_مستواه() -> None:
    """بعد ١٥ مدحاً و٥ تصحيحاتٍ تُوسَم كلُّ الجمل ‎-١‎؛ وبلا تعوّدٍ بقي الحزنُ ٠٫٨٦ بعد ١٢ نبضةً هادئة."""
    clock = _Clock()
    z = await _praised_life(clock)
    for _ in range(5):
        await z.hear("شو القطة؟", clock.tick())
        await z.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    peak = z.emotion.feelings.basic["حزن"]
    assert peak > 0.8, "التصحيحاتُ المتتابعة تُحزنه — هذا لا يتغيّر"
    for n in range(12):
        await z.hear(FACTS[n % 8], clock.tick())
    assert z.emotion.feelings.basic["حزن"] < 0.65, z.emotion.feelings.basic


# ————— ٢) الملل: تكرارٌ مطبَّع ويتلاشى تدريجياً —————


@pytest.mark.asyncio
async def test_صيغتان_تختلفان_بمسافةٍ_أو_علامةٍ_تُعدّان_تكراراً() -> None:
    clock = _Clock()
    z = await newborn()
    for n in range(8):
        await z.hear("شو القطة؟" if n % 2 == 0 else "شو  القطة ؟", clock.tick())
    assert z.hypothalamus.state.boredom > 0.5, z.hypothalamus.state.boredom


@pytest.mark.asyncio
async def test_جملةٌ_مختلفةٌ_لا_تُصفّر_الملل_دفعةً() -> None:
    clock = _Clock()
    z = await newborn()
    for _ in range(10):
        await z.hear("شو القطة؟", clock.tick())
    bored = z.hypothalamus.state.boredom
    assert bored > 0.7
    await z.hear("الفيل كبير", clock.tick())
    after_new = z.hypothalamus.state.boredom
    assert 0.0 < after_new < bored, (bored, after_new)
    await z.hear("الشمس نجم", clock.tick())
    assert z.hypothalamus.state.boredom < after_new, "ويتلاشى مع كل جديد"


@pytest.mark.asyncio
async def test_كيفك_بعد_تكرارٍ_لا_تمحو_مللَه_ولا_تقوله_بعبارة() -> None:
    """كان يقول «زهقان شوي» (`Insula.how_am_i`) — حُذف (مبدأ «لا تمثيل»، 2026-10-18). والمللُ نفسُه قانونٌ رقميّ: لا يمحوه سؤالٌ عن حاله."""
    clock = _Clock()
    z = await newborn()
    for _ in range(8):
        await z.hear("شو القطة؟", clock.tick())
    bored = z.hypothalamus.state.boredom
    assert bored > 0.5, bored
    out = await z.hear("كيفك؟", clock.tick())
    assert "زهقان" not in out.text and "ملل" not in out.text, out.text
    assert z.hypothalamus.state.boredom > 0.3, "سؤالٌ جديد يخفّف مللَه تدريجاً لا دفعةً"


@pytest.mark.asyncio
async def test_النوم_يُصفّر_الملل() -> None:
    clock = _Clock()
    z = await newborn()
    for _ in range(10):
        await z.hear("شو القطة؟", clock.tick())
    assert z.hypothalamus.state.boredom > 0.7
    await z.sleep()
    await z.hear("الفيل كبير", clock.tick())
    assert z.hypothalamus.state.boredom < 0.65


# ————— ٣) نواة المتكأ: المفاجأةُ بالحكم لا تصمت مع القانون —————


@pytest.mark.asyncio
async def test_تصحيحٌ_بعد_مدائحَ_متتابعة_يُفاجئه() -> None:
    clock = _Clock()
    z = await _praised_life(clock)
    await z.hear("شو القطة؟", clock.tick())
    await z.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    assert z.emotion.feelings.basic["مفاجأة"] >= 0.4, z.emotion.feelings.basic


@pytest.mark.asyncio
async def test_مدحٌ_بعد_مدحٍ_لا_يُفاجئ_وهذا_الشاهدُ_السالب() -> None:
    clock = _Clock()
    z = await _praised_life(clock, praises=14)
    await z.hear("شو القطة؟", clock.tick())
    await z.judge(Feedback(verdict="praise"))
    assert z.emotion.feelings.basic["مفاجأة"] < 0.2, z.emotion.feelings.basic


@pytest.mark.asyncio
async def test_ما_يحفظه_المتكأ_لا_يتغيّر_بإشارة_المفاجأة() -> None:
    """المفاجأةُ للشعور وحده: دوبامين العقد القاعدية المُعلَن في `JudgeResult` يبقى كما هو (٠ عند القانون)."""
    clock = _Clock()
    z = await _praised_life(clock)
    await z.hear("شو القطة؟", clock.tick())
    result = await z.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    assert result.dopamine == pytest.approx(0.0, abs=1e-9)
