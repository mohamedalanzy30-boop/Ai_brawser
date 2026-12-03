"""————— الترتيب والتعدّي: «الفيل أكبر من الحصان، والحصان أكبر من القطة» ← الفيل أكبر من القطة —————

بندا الجبهة الأخيران (`cho-04` و`tim-03`) كانا امتناعاً وحيدة. وقِيس قبل الإصلاح أن جملة الترتيب
كانت تُحفَظ **حقيقةً مزيَّفة**: «الفيل أكبر من الحصان» بنيتُها خبرٌ تامّ (فيل ← أكبر)، فخرجت `فيل ← حصان`
في خزانة الأفعال — فلو سُئل «شو يعمل الفيل؟» لقال «حصان». والوعودُ التي يحرسها هذا الملف:

 ١) **القراءةُ ضيّقة**: أربعُ كلماتٍ بالضبط بصيغة تفضيلٍ معروفة — لا «البيت أكبر» ولا «كبير من».
 ٢) **الترتيبُ لا يُحفَظ حقيقةً بمحمول**، ويُستنتَج منه التعدّي ولو بسلسلةٍ أطول.
 ٣) **قولُ الأب الصريح يعلو الاستنتاج**: من علّم صفةً («القطة كبيرة») لا يُقلَب قولُه بترتيبٍ عرَضي.
 ٤) **المناقضةُ المباشرةُ تصحيحٌ** والمناقضةُ بسلسلةٍ (دورة) تُرفَض.
 ٥) يُحفَظ ويُستعاد، ودماغٌ قديمٌ بلا مفتاحه يُفتح سليماً.
 ٦) و«أول شي علّمتني؟» تُجاب بالأول لا بآخر ثلاثة، و«آخر شي» بالأخير.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.lobes.parietal import Parietal
from zubair.brain.lobes.syntax import skeleton_of

CLOCK = 1_700_000_000_000.0


async def teach(child: Zubair, *lines: str, start: float = CLOCK) -> float:
    clock = start
    for line in lines:
        await child.hear(line, clock)
        clock += 45_000
    return clock


# ————— ١) القراءة —————


def test_جملة_الترتيب_تُقرأ_بأعلاها_وهيكلها_وأدناها() -> None:
    parietal = Parietal()
    assert parietal.order_statement(["الفيل", "اكبر", "من", "الحصان"]) == ("فيل", "كبر", "حصان")
    # «س أصغر من ص» هي «ص أكبر من س» بعينها: تُخزَّن بالصيغة الصاعدة
    assert parietal.order_statement(["القطه", "اصغر", "من", "الحصان"]) == ("حصان", "كبر", "قطه")
    assert parietal.order_statement(["الولد", "اطول", "من", "البنت"]) == ("ولد", "طل", "بنت")
    assert parietal.order_statement(["الولد", "اقصر", "من", "البنت"]) == ("بنت", "طل", "ولد")


@pytest.mark.parametrize(
    "tokens",
    [
        ["البيت", "اكبر"],  # ناقصة
        ["الفيل", "اكبر", "من", "الحصان", "بكثير"],  # زيادةٌ لا نعرف أثرها
        ["الفيل", "كبير", "من", "الحصان"],  # صفةٌ لا صيغة تفضيل
        ["الفيل", "اكبر", "عن", "الحصان"],  # ليست «من»
        ["الفيل", "اكبر", "من", "الفيل"],  # طرفان متطابقان
        ["الفيل", "ياكل", "من", "الحصان"],  # فعلٌ لا تفضيل
    ],
)
def test_ما_ليس_ترتيباً_لا_يُقرأ_ترتيباً(tokens: list[str]) -> None:
    assert Parietal().order_statement(tokens) is None


def test_والهيكل_يفرّق_أكبر_من_كبير() -> None:
    assert skeleton_of("اكبر") == skeleton_of("كبير") == "كبر"  # الفرق بالألف الأولى فقط: تحرسه القراءة


# ————— ٢) الحفظ والاستنتاج —————


def test_التعدّي_بسلسلتين_وثلاث() -> None:
    parietal = Parietal()
    assert parietal.learn_order("فيل", "كبر", "حصان")
    assert parietal.learn_order("حصان", "كبر", "قطه")
    assert parietal.compare("كبر", ("الفيل", "القطه")) == "الفيل"
    assert parietal.compare("كبر", ("القطه", "الفيل")) == "الفيل"  # لا يتبع ترتيبَ الطرفين
    assert parietal.compare("صغر", ("الفيل", "القطه")) == "القطه"  # «أصغر»: عكسُها
    # وسلسلةٌ ثالثة
    assert parietal.learn_order("قطه", "كبر", "فار")  # الرموزُ تصل مطبَّعةً: بلا همزة
    assert parietal.compare("كبر", ("الفيل", "الفأر")) == "الفيل"


def test_ولا_يجزم_بين_طرفين_لا_سلسلة_بينهما() -> None:
    parietal = Parietal()
    parietal.learn_order("فيل", "كبر", "حصان")
    parietal.learn_order("قطه", "كبر", "فأر")
    assert parietal.compare("كبر", ("الفيل", "القطه")) is None  # لا يصل أحدُهما إلى الآخر
    assert parietal.compare("كبر", ("الفيل", "الزقفوط")) is None  # موضوعٌ لا يعرفه أصلاً


def test_وقولُ_الأب_الصريح_بالصفة_يعلو_الترتيب() -> None:
    parietal = Parietal()
    parietal.learn_order("فيل", "كبر", "قطه")  # الترتيبُ يقول الفيل
    parietal.learn_fact("الفيل", "صغير", 0, "أبوه", "صفة")
    parietal.learn_fact("القطة", "كبيرة", 0, "أبوه", "صفة")
    # لكنّ صفتَيهما الصريحتين تقولان القطة — وقولُه الصريح هو الحاكم
    assert parietal.compare("كبر", ("الفيل", "القطة")) == "القطة"


def test_المناقضة_المباشرة_تصحيح_والدورة_تُرفَض() -> None:
    parietal = Parietal()
    parietal.learn_order("فيل", "كبر", "حصان")
    parietal.learn_order("حصان", "كبر", "قطه")
    # دورةٌ بسلسلة: القطة فوق الفيل وهي تحته بالتعدّي — تُرفَض ولا يتغيّر شيء
    assert parietal.learn_order("قطه", "كبر", "فيل") is False
    assert parietal.compare("كبر", ("الفيل", "القطه")) == "الفيل"
    # ومناقضةٌ مباشرة: تصحيحٌ من الأب — الأحدثُ يحلّ محلّ الأقدم
    assert parietal.learn_order("حصان", "كبر", "فيل") is True
    assert parietal.compare("كبر", ("الفيل", "الحصان")) == "الحصان"


def test_والحفظ_والاستعادة_ودماغٌ_قديمٌ_بلا_المفتاح_يُفتح_سليماً() -> None:
    parietal = Parietal()
    parietal.learn_fact("الكلب", "حيوان", 0, "أبوه")
    parietal.learn_order("فيل", "كبر", "حصان")
    parietal.learn_order("حصان", "كبر", "قطه")

    restored = Parietal()
    restored.load(parietal.save())
    assert restored.compare("كبر", ("الفيل", "القطه")) == "الفيل"
    assert restored.lookup("الكلب") is not None

    old = Parietal()
    state = parietal.save()
    del state["orders"]  # type: ignore[misc]
    old.load(state)
    assert old.compare("كبر", ("الفيل", "القطه")) is None  # لا ترتيبَ محفوظ — لا خسارةَ سواه
    assert old.lookup("الكلب") is not None

    junk = Parietal()
    state["orders"] = {"كبر": [["فيل"], "x", ["", "قطه"], ["حصان", "قطه"]], 5: []}  # type: ignore[typeddict-item,misc]
    junk.load(state)
    assert junk._orders == {"كبر": {("حصان", "قطه")}}  # ما يصلح وحده


# ————— في زبير كاملاً —————


async def test_ترتيبٌ_يُقال_بعد_الدرسين_ويُستنتَج_منه_ما_لم_يُقَل() -> None:
    child = await newborn(0x5E1F, heritage=True)
    clock = await teach(child, "الفيل أكبر من الحصان", "الحصان أكبر من القطة")
    out = await child.hear("مين أكبر، الفيل ولا القطة؟", clock)
    assert "الفيل" in out.text, out.text
    assert out.kind == "answer"


async def test_وجملة_الترتيب_لا_تُحفَظ_حقيقةً_مزيَّفة_في_خزانة_الأفعال() -> None:
    """العطبُ الأصلي: `فيل ← حصان` بمحمول «فعل» — فيُقال «حصان» جواباً عن «شو يعمل الفيل؟»."""
    child = await newborn(0x5E1F, heritage=True)
    before = {(f.subject, f.object) for f in child.parietal.facts}
    out = await child.hear("الفيل أكبر من الحصان", CLOCK)
    assert out.kind == "acknowledge"
    assert {(f.subject, f.object) for f in child.parietal.facts} == before
    verb = child.parietal.lookup("الفيل", "فعل")
    assert verb is None or verb.object != "حصان"
    # ودرسٌ نزل: يُعدّ ويُذكَر في جلسته
    assert child.metrics.lessons == 1


async def test_و_أصغر_تعمل_كأكبر_بالعكس() -> None:
    child = await newborn(0x5E1F, heritage=True)
    clock = await teach(child, "القطة أصغر من الحصان", "الحصان أصغر من الفيل")
    out = await child.hear("مين أصغر، الفيل ولا القطة؟", clock)
    assert "القطة" in out.text, out.text
    out = await child.hear("مين أكبر، الفيل ولا القطة؟", clock + 45_000)
    assert "الفيل" in out.text, out.text


async def test_وما_لا_سلسلة_بينهما_لا_يُجزَم_به() -> None:
    child = await newborn(0x5E1F, heritage=True)
    clock = await teach(child, "الفيل أكبر من الحصان", "القطة أكبر من الفأر")
    out = await child.hear("مين أكبر، الفيل ولا القطة؟", clock)
    assert out.kind == "admission", out.text  # لا أحدَهما يصل إلى الآخر


async def test_والترتيب_يبقى_بعد_إغلاق_التطبيق_وفتحه() -> None:
    storage = MemoryStorage()
    first = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True)
    clock = await teach(first, "الفيل أكبر من الحصان", "الحصان أكبر من القطة")
    await first.save()

    again = await Zubair.create(storage=storage, seed=0x5E1F)
    out = await again.hear("مين أكبر، الفيل ولا القطة؟", clock)
    assert "الفيل" in out.text, out.text


# ————— «أول شي علّمتني؟» —————


async def test_أول_شيء_علّمه_يُقال_لا_آخر_ثلاثة() -> None:
    child = await newborn(0x5E1F)
    clock = await teach(child, "الخبنتر طعام", "الفسطاق مكان", "الزقفوط نبات", "المرنجل أداة")
    first = await child.hear("شو أول شي علمتني؟", clock)
    assert "خبنتر" in first.text and "مرنجل" not in first.text, first.text
    last = await child.hear("شو آخر شي علمتني؟", clock + 45_000)
    assert "مرنجل" in last.text and "خبنتر" not in last.text, last.text
    # وبلا «أول/آخر» يبقى ملخّصَ آخر ثلاثة كما كان
    recent = await child.hear("شو تعلّمت اليوم؟", clock + 90_000)
    assert "مرنجل" in recent.text and "خبنتر" not in recent.text, recent.text
