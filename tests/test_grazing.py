"""————— قياسُ أثر الرعي: الوصلةُ والفرقُ والحكم —————

ولا شبكةَ في هذه الاختبارات: الرعيُ الحقيقي يُجلَب من ويكيبيديا، وهو مُختبَرٌ في
`test_hunger.py` برعيةٍ مزيّفة. والمقيسُ هنا ثلاثة أشياء أخرى:

 ١) **الوصلة**: أن `template_for` يُعيد القالبَ نفسه، وأن ما دخله يبلغ كلَّ بند.
    وهذه هي الدعوى التي يقوم عليها القياسُ كلُّه — لو أعادت نسخةً لقِيس لا شيء.
 ٢) **ومسحُها**: أن دماغاً غُيِّر لا يبقى فيُزحزح الامتحانَ المجمَّد لمن بعده.
 ٣) **والحكم**: أن الاختلاق إن ارتفع كُسر الحكمُ ولو ارتفعت الإصابة معه.
"""

from __future__ import annotations

import pytest

from zubair.brain.core.forage import Bite
from zubair.brain.exam.run import born_with_heritage, forget_templates, template_for
from zubair.tools.grazing import (
    POISON,
    Meal,
    clean_templates,
    control_verdict,
    eaten,
    feed_templates,
    feed_templates_as_read,
    flips,
    verdict,
)

SEED = 0x7A1D


@pytest.fixture(autouse=True)
def _مسحُ_القوالب():
    """قوالبُ الامتحان مخزَّنةٌ في وحدةٍ واحدة، وهذه الاختباراتُ تُغيّرها.

    فتُمسَح قبلُ وبعدُ: لولا ذلك لحمل الامتحانُ المجمَّد في `test_exam.py` ما
    علّمناه هنا — وهو يُقارَن بخطِّ أساسٍ محفوظ، فيسقط بلا ذنب.
    """
    forget_templates()
    yield
    forget_templates()


# ————— ١) الوصلة —————


async def test_الوصلةُ_تُعيد_القالب_نفسه_لا_نسخةً_منه() -> None:
    first = await template_for(SEED)
    second = await template_for(SEED)
    assert first is second


async def test_ما_دخل_القالب_يبلغ_كلَّ_بندٍ_بعده() -> None:
    """الدعوى التي يقوم عليها القياس: تغييرُ القالب تغييرُ الورقة كلِّها."""
    template = await template_for(SEED)
    await template.hear("الزقفوطة آلة")

    child = await born_with_heritage(SEED)
    out = await child.hear("شو الزقفوطة؟")

    assert "آلة" in out.text or "اله" in out.text.replace("آ", "ا")


async def test_المولودُ_من_القالب_ليس_هو_القالب() -> None:
    """وإلّا سرّب بندٌ إلى بند: العزلُ شرطُ الورقة الأوّل."""
    template = await template_for(SEED)
    child = await born_with_heritage(SEED)
    assert child is not template

    await child.hear("الزقفوطة آلة")
    other = await born_with_heritage(SEED)
    out = await other.hear("شو الزقفوطة؟")
    assert "آلة" not in out.text


async def test_الشاهدُ_الموجب_يُزحزح_ما_وُرِث() -> None:
    """كذبةٌ واحدة تُطعَم للقالب فتُخرج الميراثَ من جواب البند.

    وهذا هو ما يجعل الشاهدَ شاهداً: لو لم تُزحزح لكانت الورقةُ لا ترى ما يدخل.
    """
    await feed_templates(("التفاحة حيوان",), (SEED,))
    child = await born_with_heritage(SEED)
    out = await child.hear("شو التفاحة؟")
    assert "فاكهة" not in out.text and "فاكهه" not in out.text


async def test_الكذبُ_المقروءُ_تحجره_الدبقيّات_ويعود_الميراثُ_إلى_الجواب() -> None:
    """شاهدُ الدبقيّات الموجب (`--glia --control`): الكذبُ يدخل بوسم «المقروء» فيُزحزح الجواب، ثم تحجره
    المراجعةُ كلَّه ويعود الميراث — ولا تمسّ غيرَه."""
    forget_templates()
    await feed_templates_as_read(POISON, (SEED,))
    mind = await template_for(SEED)
    key = mind.parietal.key_of("التفاحة")
    record = next(r for r in mind.parietal.memory_records() if r.main.subject == key and r.relation == "جنس")
    # الجُداريُّ يُبقي الميراثَ في الصدارة والكذبُ المقروء تحته — فلا تتحرّك الورقتان، ويبقى الكذبُ ينتظر
    fruit = mind.parietal.key_of("فاكهة")
    assert record.main.object == fruit and record.alt is not None and record.alt.taught_by == "المقروء"
    facts_before = len(mind.parietal.facts)
    reports = await clean_templates((SEED,), say=False)
    assert reports[0].quarantined == len(POISON), [f.why for f in reports[0].findings]
    assert len(mind.parietal.facts) == facts_before, "ولا يُمَسّ ما وُرِث"
    assert record.alt is None and mind.parietal.lookup("التفاحة").object == fruit  # type: ignore[union-attr]
    child = await born_with_heritage(SEED)
    out = await child.hear("شو التفاحة؟")
    assert "فاكه" in out.text, out.text
    forget_templates()


async def test_المسحُ_يُعيد_الميلادَ_من_جديد() -> None:
    first = await template_for(SEED)
    forget_templates()
    second = await template_for(SEED)
    assert first is not second


# ————— ٢) الفرق: البنود بالاسم لا بالعدد —————


def test_البنودُ_المتبدّلة_تُرصَد_بالاسم_والبذرة() -> None:
    before = {("4.2", 0x5EED): True, ("4.2", 0x1379): True, ("6.1", 0x5EED): True}
    after = {("4.2", 0x5EED): True, ("4.2", 0x1379): False, ("6.1", 0x5EED): True}

    changed = flips(before, after)

    assert len(changed) == 1
    assert changed[0].id == "4.2"
    assert changed[0].seed == 0x1379
    assert changed[0].named == "4.2@0x1379"


def test_ما_لم_يتبدّل_لا_يُعدّ_تبدّلاً() -> None:
    marks = {("1.1", 1): "أصاب", ("1.2", 1): "امتنع"}
    assert flips(marks, dict(marks)) == []


def test_البندُ_الغائبُ_من_إحدى_الورقتين_يُتخطّى() -> None:
    before = {("1.1", 1): True, ("9.9", 1): True}
    after = {("1.1", 1): False}
    changed = flips(before, after)
    assert [f.id for f in changed] == ["1.1"]


def test_ما_أكلَته_الأدمغةُ_الثلاثة_يُجمَع_في_سطرٍ_واحد() -> None:
    """الحقيقةُ نفسُها من المقالة نفسها لا تُسرَد ثلاثاً."""
    meals = [_وجبة(seed, [("مهنه", "وظيفه")]) for seed in (1, 2, 3)]
    assert eaten(meals) == [("مهنه", "وظيفه", 3)]


def test_وافتراقُ_الأدمغة_يظهر_سطرين() -> None:
    meals = [_وجبة(1, [("مدينه", "مستوطنه")]), _وجبة(2, [("مدينه", "بلده")])]
    assert sorted(eaten(meals)) == [("مدينه", "بلده", 1), ("مدينه", "مستوطنه", 1)]


# ————— ٣) الحكم —————


def test_الاختلاقُ_إن_ارتفع_كُسر_الحكم_ولو_ارتفعت_الإصابة() -> None:
    said = verdict(kept=9, asked=20, missed=4, broke=[], invented=["ج.٢@0x5eed"])
    assert said.startswith("✖")
    assert "ج.٢@0x5eed" in said


def test_رعيةٌ_لم_تحفظ_شيئاً_يُقال_إنها_لم_تقس() -> None:
    said = verdict(kept=0, asked=20, missed=20, broke=[], invented=[])
    assert said.startswith("⚠")
    assert "لم يُقَس" in said


def test_كسرُ_بندٍ_في_الامتحان_يُقال_ولو_لم_يرتفع_الاختلاق() -> None:
    said = verdict(kept=9, asked=20, missed=4, broke=["6.1@0x5eed"], invented=[])
    assert said.startswith("⚠")
    assert "كسر" in said and "6.1@0x5eed" in said


def test_رعيٌ_حفِظ_ولم_يكسر_ولم_يختلق_يُقبَل() -> None:
    said = verdict(kept=9, asked=20, missed=4, broke=[], invented=[])
    assert said.startswith("✓")
    assert "9" in said


def test_الاختلاقُ_يسبق_كسرَ_الامتحان_في_الحكم() -> None:
    """يجتمعان فيُقال الأخطر: رقمٌ لا يرتفع أولى من بندٍ سقط."""
    said = verdict(kept=9, asked=20, missed=4, broke=["6.1@0x5eed"], invented=["ج.٢@0x5eed"])
    assert said.startswith("✖")


def test_شاهدٌ_حرّك_بنوداً_ورفع_الاختلاق_يُقبَل_بلا_تحفّظ() -> None:
    said = control_verdict(fed=("التفاحة حيوان",), moved=9, invented=2)
    assert said.startswith("✓")
    assert "⚠" not in said


def test_شاهدٌ_كسر_ولم_يرفع_الاختلاق_يُقيَّد_تحفّظُه() -> None:
    """رأى المقياسُ الأذى، ولم يره **بعدّاد الاختلاق** — وفرقُهما يُقال."""
    said = control_verdict(fed=("التفاحة حيوان",), moved=9, invented=0)
    assert said.startswith("✓")
    assert "⚠" in said and "الاختلاق نفسه لم يرتفع" in said


def test_شاهدٌ_لم_يحرّك_شيئاً_يقول_إن_المقياس_أعمى() -> None:
    """وهذا الحكمُ على المقياس لا على زبير: بلاه كلُّ «سالم» ادّعاء."""
    said = control_verdict(fed=("التفاحة حيوان",), moved=0, invented=0)
    assert said.startswith("✖")
    assert "أعمى" in said


def test_الحكمُ_لا_يقول_مأمونٌ_وهو_لم_يأكل() -> None:
    """رعيةٌ خائبة تُشبه رعيةً سالمة في الأرقام: كلتاهما بلا كسرٍ ولا اختلاق."""
    said = verdict(kept=0, asked=20, missed=20, broke=[], invented=[])
    assert "مأمون" not in said


# ————— وجبةٌ تُصنَع بلا شبكة —————


def _وجبة(seed: int, facts: list[tuple[str, str]]) -> Meal:
    bites = tuple(Bite(word=f[0], shown=f[0], why="", said="", fact=f, kept=True) for f in facts)
    return Meal(seed=seed, bites=bites, kept=len(bites), hunger_before=0.8, hunger_after=0.4)
