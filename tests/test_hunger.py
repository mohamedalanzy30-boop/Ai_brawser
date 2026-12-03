"""————— اختبار الجوع المعرفي والرعي: أن يجوع بعلمه، وأن يذهب وحده —————

والوعدُ الذي يحرسه هذا الملف جملةٌ واحدة: **كلّما تعلّم أكثر جاع أكثر**. وهي
دعوى تُقاس لا تُقال — فأوّلُ اختبارٍ هنا يُعلّم زبير أربعة دروس فيقيس جوعه، ثم
يُعلّمه ثمانيةً فيقيسه ثانيةً، ويشترط أن يكون الثاني أعلى.

وثانيه أدقُّ منه: أن يسدّ فجوةً فتُفتَح غيرُها. فمن تعلّم «القطة حيوان» جهل
«حيوان»، فإن عرف «الحيوان كائن» جهل «كائن» — والجوع لا يُطفَأ بالعلم بل يُشعَل
به. وهذا هو البناء كلُّه، وما عداه عدّاد.

ولا شبكةَ في هذا الملف: `fetch_topic` تُبدَّل بموسوعةٍ صغيرة مثبَّتة، فيُقاس
الرعيُ على سلوكٍ ثابت لا على ما تعيده ويكيبيديا اليوم.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.forage import (
    FORAGE_FOUND_REWARD,
    FORAGE_MISSED_REWARD,
    MIN_HUNGER,
    graze,
    keep_grazing,
)
from zubair.brain.core.hunger import (
    BORN_OF_KNOWLEDGE,
    DIGEST_MS,
    HEARD_FROM_YOU,
    SEEN_MAX,
    SEEN_WHILE_READING,
    Appetite,
    gaps_of,
    hunger_of,
    note_reading,
    report,
)
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.reading import READ_SOURCE
from zubair.brain.core.types import Feedback
from zubair.brain.core.web import Definition, WebResult
from zubair.brain.lobes.limbic import HUNGER_LIFT, DriveInput, Hypothalamus

CLOCK = 1_700_000_000_000.0

#: دروسٌ محمولاتُها أسماءٌ لا صفات: كلُّ محمولٍ منها يفتح فجوةً بعينه
FIRST = ("القطة حيوان", "الشمس نجم", "حلب مدينة", "التفاحة فاكهة")
MORE = (
    "الكلب حيوان",
    "السيارة مركبة",
    "الوردة زهرة",
    "الحاسوب آلة",
    "النحلة حشرة",
    "الجبل صخر",
    "المعلم إنسان",
    "الكتاب ورق",
)

#: موسوعةٌ صغيرة: العنوان ← (نصُّ الصدر، عنوانُ المقالة، محمولُ التعريف)
PAGES: dict[str, tuple[str, str, str]] = {
    "حيوان": ("الحيوان هو كائن حي يتحرك ويأكل ويتنفس.", "حيوان", "كائن"),
    "نجم": ("النجم هو جرم سماوي مضيء يشع الضوء.", "نجم", "جرم"),
    "مدينة": ("المدينة هي تجمع سكاني كبير.", "مدينة", "تجمع"),
    "فاكهة": ("الفاكهة هي ثمرة تؤكل.", "فاكهة", "ثمرة"),
}


async def taught(
    seed: int,
    lessons: tuple[str, ...],
    *,
    start: float = CLOCK,
    storage: MemoryStorage | None = None,
) -> Zubair:
    """طفلٌ عُلّم هذه الدروس بمسار الدرس الحقيقي — `hear` لا حقنٌ في الجُداري."""
    child = await newborn(seed, storage=storage)
    clock = start
    for line in lessons:
        await child.hear(line, clock)
        clock += 45_000
    return child


async def teach_more(child: Zubair, lessons: tuple[str, ...], *, start: float) -> float:
    clock = start
    for line in lessons:
        await child.hear(line, clock)
        clock += 45_000
    return clock


def encyclopedia(pages: dict[str, tuple[str, str, str]] | None = None):
    """موسوعةٌ مثبَّتة تحلّ محلّ `fetch_topic` — ولا تعرف إلا ما كُتب فيها."""
    entries = PAGES if pages is None else pages

    async def fetch(topic: str) -> WebResult:
        page = entries.get(topic.strip())
        if page is None:
            return WebResult("", f"ويكيبيديا: {topic}", f"لم أجد «{topic}» في ويكيبيديا.")
        text, title, obj = page
        return WebResult(
            text,
            f"ويكيبيديا: {title}",
            None,
            title=title,
            definition=Definition(title, obj, text.split(".")[0]),
        )

    return fetch


# ————— الجوع: يجيء بالعلم لا قبله —————


async def test_وليدٌ_لا_يعرف_شيئاً_لا_يجوع() -> None:
    """الجوعُ المعرفي حالُ من يعرف: من لا معرفةَ عنده لا فجوةَ في معرفته."""
    child = await newborn(0x5EED)
    assert gaps_of(child) == []
    card = report(child, Appetite())
    assert card.value == 0.0
    assert card.open == 0
    assert "لم يتعلّم شيئاً بعد" in card.said


async def test_كلّما_تعلّم_أكثر_جاع_أكثر() -> None:
    """الوعدُ نفسُه، مقيساً: أربعةُ دروسٍ ثم اثنا عشر، والجوعُ يرتفع بينهما."""
    child = await taught(0x5EED, FIRST)
    few = gaps_of(child, limit=0)
    hungry_then = hunger_of(len(few))

    await teach_more(child, MORE, start=CLOCK + len(FIRST) * 45_000)
    many = gaps_of(child, limit=0)
    hungry_now = hunger_of(len(many))

    assert len(many) > len(few), "كلُّ درسٍ يُدخل لفظاً لا يعرف ما هو"
    assert hungry_now > hungry_then, "والجوع يرتفع بارتفاع الفجوات"


async def test_وسدُّ_فجوةٍ_يفتح_غيرها() -> None:
    """هذا هو الفرق بين عدّادٍ يهبط وجوعٍ يشتعل بالعلم."""
    child = await taught(0x5EED, ("القطة حيوان",))
    assert [gap.word for gap in gaps_of(child)] == ["حيوان"]

    await child.hear("الحيوان كائن", CLOCK + 90_000)
    words = [gap.word for gap in gaps_of(child)]
    assert "حيوان" not in words, "عرف ما الحيوان فسُدّت"
    assert "كائن" in words, "وانفتحت التي تحتها"


async def test_وما_تشير_إليه_حقائقُ_كثيرة_أشدُّ_اشتهاءً() -> None:
    """جهلُه بـ«حيوان» وثلاثةٌ عنده منه جهلٌ بثلاث، فيتقدّم على جهلٍ بواحدة."""
    child = await taught(0x5EED, ("القطة حيوان", "الكلب حيوان", "الأسد حيوان", "الشمس نجم"))
    wants = gaps_of(child)
    assert wants[0].word == "حيوان"
    assert wants[0].why == BORN_OF_KNOWLEDGE
    assert wants[0].weight > next(g.weight for g in wants if g.word == "نجم")


async def test_وما_تكرّر_على_لسانك_ولا_يعرف_عنه_شيئاً_فجوةٌ_كذلك() -> None:
    """المصدرُ الثاني: لفظٌ سمعه منك مرّتين ولا حقيقةَ عنده عنه."""
    child = await newborn(0x5EED)
    clock = CLOCK
    # أسئلةٌ لا دروس: لا تُدخل حقيقةً واحدة، فيبقى اللفظُ مسموعاً بلا معنى
    for line in ("وين الزقفوط؟", "شو الزقفوط؟", "وين الزقفوط؟"):
        await child.hear(line, clock)
        clock += 45_000
    found = {gap.word: gap.why for gap in gaps_of(child, limit=0)}
    assert "زقفوط" in found, "تكرّر ثلاثاً ولا يعرف عنه شيئاً"
    assert found["زقفوط"] == HEARD_FROM_YOU


async def test_ولا_يشتهي_فعلاً_ولا_اسماً_من_شأن_البيت() -> None:
    """شهوةٌ لا تُشبَع ليست شهوة: الموسوعةُ لا تعرف «بابا»، والفعلُ ليس موضوعاً."""
    child = await newborn(0x5EED)
    child.parietal.learn_fact("جدي", "بابا", 0, "أبوه", "جنس")
    child.parietal.learn_fact("قطه", "تاكل", 0, "أبوه", "فعل")
    words = [gap.word for gap in gaps_of(child, limit=0)]
    assert "بابا" not in words, "من شأن البيت — يعلّمه أبوه أو لا يُعرَف"
    assert "تاكل" not in words, "فعلٌ لا يُسأل عنه"


async def test_ولا_يُعاد_طلبُ_ما_خاب_فيه() -> None:
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite()
    assert [gap.word for gap in gaps_of(child, appetite)] == ["حيوان"]
    appetite.missed("حيوان")
    assert gaps_of(child, appetite) == [], "طلبٌ واحدٌ لكلّ موضوع حتى يُنسى"
    appetite.forget_tried()
    assert [gap.word for gap in gaps_of(child, appetite)] == ["حيوان"], "ونسيانُه يُعيده"


# ————— وأنه دافعٌ لا رقمٌ يُعرَض —————


def _drive(hunger: float) -> DriveInput:
    """نبضةٌ لا مجهولَ فيها: الفرقُ الوحيدُ بين الحالين هو الجوع."""
    return DriveInput(
        unknown_count=0,
        repeated_input=False,
        away_ms=0,
        lessons_since_sleep=0,
        known_vocab=300,
        hunger=hunger,
    )


def test_الجوع_يرفع_أرضية_فضوله() -> None:
    """جهلٌ مقيمٌ فيه يرفع فضوله كما يرفعه جهلٌ حاضرٌ في جملة أبيه."""
    calm, hungry = Hypothalamus(), Hypothalamus()
    for _ in range(8):
        calm.update(_drive(0.0))
        hungry.update(_drive(1.0))
    assert hungry.state.curiosity > calm.state.curiosity


def test_ولا_يبلغ_به_وحده_عتبة_السؤال() -> None:
    """وإلّا صار من عرف كثيراً يسأل عن كلّ شيء وإن لم يقف عند شيء — ضجيجٌ لا فضول."""
    hungry = Hypothalamus()
    for _ in range(20):
        hungry.update(_drive(1.0))
    assert hungry.state.curiosity <= HUNGER_LIFT + 1e-9
    assert HUNGER_LIFT < 0.7, "عتبةُ سؤال الفصّ الجبهي"


async def test_ومن_تعلّم_أكثر_صار_أشدّ_فضولاً() -> None:
    """الوعدُ نفسُه في دماغٍ كامل: لا في دالّةٍ معزولة."""
    little = await taught(0x5EED, FIRST[:1])
    lots = await taught(0x5EED, FIRST + MORE)
    clock = CLOCK + 30 * 45_000
    for _ in range(5):
        await little.hear("مرحبا", clock)
        await lots.hear("مرحبا", clock)
        clock += 45_000
    assert lots.hunger > little.hunger
    assert lots.hypothalamus.state.curiosity > little.hypothalamus.state.curiosity


# ————— الشبع —————


def test_الوجبة_تُشبعه_قليلاً_ثم_يعود_جائعاً() -> None:
    appetite = Appetite()
    raw = hunger_of(12)
    appetite.feed("حيوان", now=CLOCK)
    assert hunger_of(12, appetite, now=CLOCK) < raw, "يشبع بعد الوجبة"
    later = hunger_of(12, appetite, now=CLOCK + DIGEST_MS)
    assert later == pytest.approx(raw), "ويعود إلى جوعه بعد الهضم"


# ————— الشهية تُحفظ —————


async def test_الشهية_تمضي_مع_دماغه_فتبقى_بعد_إغلاق_التطبيق() -> None:
    """في لقطة الدماغ لا في ملفٍّ إلى جانبه: إذنٌ يُرفَع اليوم يبقى مرفوعاً غداً."""
    store = MemoryStorage()
    child = await newborn(0x5EED, storage=store)
    child.appetite.permit(True)
    child.appetite.feed("حيوان", now=CLOCK)
    child.appetite.missed("زقفوط")
    await child.save()

    again = await Zubair.create(storage=store, seed=0x5EED)
    assert again.appetite.permitted is True
    assert again.appetite.eaten == ("حيوان",)
    assert again.appetite.tried == ("زقفوط",)
    assert again.appetite.facts_alone == 1 and again.appetite.meals == 1


async def test_ودماغٌ_حُفظ_قبل_الشهية_يُقرأ_ولا_يسقط() -> None:
    """كما في المكتبة: مفتاحٌ غائبٌ يعني شهيّةً نظيفة، لا نسخةً مرفوضة."""
    child = await newborn(0x5EED)
    state = child._snapshot()
    del state["lobes"]["appetite"]

    fresh = await newborn(0xBEEF)
    assert fresh._restore(state), "تُقرأ النسخة القديمة"
    # ومنذ 2026-09-24 يعتمد على نفسه: الرعيُ مأذونٌ افتراضاً، والحارسُ مرشِّحُ ما لا يراه أحد
    assert fresh.appetite.permitted is True, "شهيّةٌ نظيفة في عهد الاستقلال: مأذونة"


async def test_الوليد_يعتمد_على_نفسه_ورعيه_مأذونٌ_افتراضاً() -> None:
    child = await newborn(0x5EED)
    assert child.appetite.permitted is True


async def test_وشهيّةٌ_حُفظت_قبل_الاستقلال_يُرفَع_إذنها_وما_بعده_يبقى_كما_قُرّر() -> None:
    """قبل 2026-09-24 كان «لا» افتراضاً لا قراراً، فيُرفَع. وإطفاءٌ صريحٌ بعده يبقى إطفاءً."""
    child = await newborn(0x5EED)
    state = child._snapshot()
    old = dict(state["lobes"]["appetite"])
    old.pop("autonomous", None)
    old["permitted"] = False
    state["lobes"]["appetite"] = old
    migrated = await newborn(0xBEEF)
    assert migrated._restore(state)
    assert migrated.appetite.permitted is True

    child.appetite.permit(False)
    chosen = child._snapshot()
    kept = await newborn(0xBEEF)
    assert kept._restore(chosen)
    assert kept.appetite.permitted is False, "من أطفأه بعد عهد الاستقلال يبقى مطفأً"


# ————— الرعي: أن يذهب وحده —————


async def test_يرعى_فيجد_ولا_يحفظ_حرفاً_بلا_إذن(monkeypatch: pytest.MonkeyPatch) -> None:
    """القاعدةُ التي لا تُنقَض: الأبُ واقفٌ بين ما يجد وبين معرفته."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite()

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.bites and card.bites[0].fact == ("حيوان", "كائن"), "وجدها"
    assert card.kept == 0 and card.offered == 1
    assert child.parietal.lookup("حيوان") is None, "ولم تدخل معرفته"
    assert child.library.count == 0, "ولا مكتبته"
    assert appetite.eaten == () and appetite.meals == 0
    assert "الإذن لم يُرفَع" in card.said


async def test_وبإذنه_يحفظ_ما_وجده_وحده_بوسم_المقروء(monkeypatch: pytest.MonkeyPatch) -> None:
    """وبإذنٍ مسبقٍ من الأب يحفظ — ولا يبلغ اليقين: وسمُه وسمُ الكتاب."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    before = child.metrics.facts

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.kept == 1
    known = child.parietal.lookup("حيوان")
    assert known is not None and known.object == "كائن"
    assert known.taught_by == READ_SOURCE, "لا يُنسَب إلى أبيه ما لم يقله أبوه"
    assert child.metrics.facts == before + 1
    assert child.library.count == 1, "والمقالةُ تدخل مكتبته بالإذن نفسه"
    assert appetite.eaten == ("حيوان",) and appetite.facts_alone == 1


async def test_وما_أكله_يفتح_فجوةً_جديدة(monkeypatch: pytest.MonkeyPatch) -> None:
    """رعيُه لا يُشبعه: يأكل «حيوان» فيجهل «كائن»."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)

    await graze(child, appetite, rounds=1, now=CLOCK)

    assert [gap.word for gap in gaps_of(child, appetite, limit=0)] == ["كائن"]


async def test_وما_لم_تجده_الموسوعة_لا_يختلقه(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia({}))
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.kept == 0 and card.found == 0
    assert card.bites[0].fact is None
    assert child.parietal.lookup("حيوان") is None
    assert appetite.tried == ("حيوان",), "ويُكتب أنه خاب فلا يُعاد"


async def test_وسقوطُ_الشبكة_لا_يُسقط_الرعي(monkeypatch: pytest.MonkeyPatch) -> None:
    """يرعى وقد لا يكون الأب حاضراً: تعثُّرُ موضوعٍ لا يمنع ما بعده."""

    async def broken(topic: str) -> WebResult:
        if topic.strip() == "حيوان":
            raise RuntimeError("الشبكة")
        return await encyclopedia()(topic)

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", broken)
    child = await taught(0x5EED, ("القطة حيوان", "الشمس نجم"))
    appetite = Appetite(permitted=True)

    card = await graze(child, appetite, rounds=2, now=CLOCK)

    assert len(card.bites) == 2
    stumbled = next(bite for bite in card.bites if bite.word == "حيوان")
    assert stumbled.warning and not stumbled.kept
    assert any(bite.kept for bite in card.bites), "والباقي يمضي"


# ————— النموّ التلقائي —————


async def test_وهو_شبعانُ_لا_يخرج_ولا_يلمس_شبكة(monkeypatch: pytest.MonkeyPatch) -> None:
    """بطاريةُ جوال الأب حسابٌ يُحسب: من لا فجوةَ عنده لا يُرسل طلباً."""
    called = False

    async def watched(topic: str) -> WebResult:
        nonlocal called
        called = True
        return await encyclopedia()(topic)

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", watched)
    child = await newborn(0x5EED)
    appetite = Appetite(permitted=True)

    loop = keep_grazing(child, appetite, every_ms=1000, min_hunger=MIN_HUNGER)
    card = await anext(loop)
    await loop.aclose()

    assert card.bites == () and card.kept == 0
    assert "لم يخرج" in card.said
    assert called is False, "ولم تُلمَس الشبكة أصلاً"


async def test_والنموُّ_التلقائي_يُطعمه_ويحفظ_شهيّته(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    store = MemoryStorage()
    child = await taught(0x5EED, FIRST, storage=store)
    child.appetite.permit(True)

    # وعتبةُ الخروج مُنزَلة هنا بقصد: المقيسُ أن الرعي يُطعمه ويحفظ شهيّته،
    # لا متى يخرج — ولذلك اختبارٌ آخر.
    loop = keep_grazing(child, child.appetite, every_ms=1000, rounds=2, min_hunger=0.0)
    card = await anext(loop)
    await loop.aclose()

    assert card.kept >= 1, "أكل وحده"
    again = await Zubair.create(storage=store, seed=0x5EED)
    assert again.appetite.facts_alone == card.kept, "وشهيّتُه محفوظةٌ في دماغه"


# ————— تدريبٌ حقيقي من رعيه: اللوزة والعُقد القاعدية، لا مجرّد حفظٍ رمزي —————
#
# وهذه الاختبارات تحرس ما لا يقيسه شيء آخر: أن حكمه على نفسه لا يبلغ حكم أبيه
# حجماً، وأنه لا يمسّ شيئاً بلا إذن كسائر الرعي. ولا ذكرى تُحفظ في حُصينه من
# هذا الباب عمداً: قِيس فوقع — عشرون موضوعاً ثم نومة كانا يكسران بندين من ١٧٤
# لا صلة لهما بما قُرئ، لأن `sleep` كان يدرّب الفصّ الصدغي المشترك على هذه
# الذكريات الاصطناعية فيزيح تمثيل المعنى المشترك. فعاطفته وقراره يتدرّبان هنا
# فوراً ومباشرة، ولا يمسّان حُصينه ولا نومه إطلاقاً.


async def test_رعيٌ_بلا_إذن_لا_يمسّ_عاطفته_ولا_قراره(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """كسائر الرعي بلا إذن: لا يُحفَظ حرفٌ، ولا يتحرّك شيء في لوزته أو عُقده."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite()
    before_amygdala = child.amygdala.save()
    before_basal = child.basal_ganglia.save()

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.offered == 1, "وجدها ولم يُؤذَن له بحفظها"
    assert child.amygdala.save() == before_amygdala
    assert child.basal_ganglia.save() == before_basal


async def test_وبإذنه_ما_وجده_يحرّك_لوزته_وعُقده_ولا_يمسّ_حُصينه(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """وبإذنٍ: ما وجده يدخل معرفته كما كان، ويحرّك عاطفته وقراره أيضاً الآن —
    فوراً ومباشرة، بلا ذكرى تدخل حُصينه فيدرّبها النومُ ثانيةً."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    before_amygdala = child.amygdala.save()
    before_basal = child.basal_ganglia.save()
    before_count = child.hippocampus.count

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.kept == 1
    assert child.amygdala.save() != before_amygdala, "شعر بشيء تجاه ما وجد"
    assert child.basal_ganglia.save() != before_basal, "تعزّز قراره بشيء"
    assert child.hippocampus.count == before_count, "ولا ذكرى تدخل حُصينه من هذا الباب"


async def test_وخيبةُ_بحثٍ_مأذونة_تحرّك_عاطفته_بعكس_الاتجاه(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """بحثٌ لم يثمر يُحسّ خفيفاً بعكس الإيجاب — لا كخطإٍ يصحّحه الأب."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia({}))
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    before_amygdala = child.amygdala.save()

    card = await graze(child, appetite, rounds=1, now=CLOCK)

    assert card.kept == 0 and card.offered == 0
    assert child.amygdala.save() != before_amygdala, "خيبةٌ خفيفة، لا لا-شيء"


async def test_حكمه_على_نفسه_أصغر_بكثير_من_حكم_أبيه() -> None:
    """مكافأتا الرعي أصغر حجماً من ‎±1.0 التي يضخّها حكم الأب المباشر."""
    assert 0 < FORAGE_FOUND_REWARD < 1.0
    assert -1.0 < FORAGE_MISSED_REWARD < 0

    child = await newborn(0x5EED)
    dopamine = await child.self_judge("حيوان", "كائن", FORAGE_FOUND_REWARD)
    # على دماغٍ لم يتعلّم بعد، الدوبامين ≈ المكافأة (لا فرق متوقَّعاً يُطرَح
    # منها) — فهذا فحصٌ مباشر لصغر المدخل نفسه لا لأثره النهائي فحسب.
    assert abs(dopamine) < 0.5


async def test_رعيٌ_يتدخّل_بين_سؤال_أبيه_وحكمه_لا_يُفسد_حكمه(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """رعيٌ يجري بين سؤالك وضغطك «أحسنت» لا يُضيع حكمك حين يصل.

    لا قفل بين الطلبين في الواجهة الحقيقية، فرعيٌ تلقائي قد يقع بينهما فعلاً —
    وهذا ما يحرسه هذا الاختبار على مستوى الدماغ نفسه.
    """
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    await child.hear("شو القطة؟", CLOCK + 1_000)

    appetite = Appetite(permitted=True)
    await graze(child, appetite, rounds=1, now=CLOCK + 2_000)

    result = await child.judge(Feedback(verdict="praise"))
    assert result.learned, "حكمُ الأب على سؤاله الأصلي لم يُفقَد بين يدي رعيٍ متداخل"


async def test_المقروء_يبقى_راجحاً_بعد_رعيٍ_ونوم(monkeypatch: pytest.MonkeyPatch) -> None:
    """الاختبار الحاسم: نومةٌ بعد رعيٍ لا ترفع «المقروء» إلى «يقين» صامتاً."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia())
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)

    await graze(child, appetite, rounds=1, now=CLOCK)
    known = child.parietal.lookup("حيوان")
    assert known is not None and known.taught_by == READ_SOURCE

    await child.sleep(3)

    known_after = child.parietal.lookup("حيوان")
    assert known_after is not None
    assert known_after.taught_by == READ_SOURCE, "نومةٌ واحدة كانت تكفي لرفعه صامتاً لولا الإصلاح"


# ————— يجوع مما يقرؤه (2026-09-20، بطلب الأب) —————
#
# كانت فجواتُه مصدرين: محمولُ ما يعرفه، وما تكرّر على لسان أبيه. فلا يجوع مما **يقرؤه** — يحفظ (دلفين ← حيوان) وتضيع كلماتُ
# الجملة، فإن فرغ من فجواته وقف («شبع») ولو أمامه عشراتُ الألفاظ التي لا يعرفها. قِيس على مدوّنة ويكيبيديا الحقيقية (١٥٠ جولة،
# دماغٌ بأربعين درساً): بلا هذا ٧٣ حقيقة ثم **صفرُ فجوات**؛ ومعه ٨٠ حقيقة و**٩٤ فجوةً باقية** (لا يشبع).

SENTENCE = "المدينة هي التجمع السكاني الكبير الذي تسكنه الجماعات ويتحرك فيه الناس وعندما يكثر السكان تتسع الشوارع والأحياء."


async def test_يسجّل_من_جملة_قرأها_المعرَّفات_المجهولة_وحدها(monkeypatch: pytest.MonkeyPatch) -> None:
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    taken = note_reading(child, appetite, SENTENCE, skip={"مدينه"})
    seen = set(appetite.seen)
    assert taken and seen == set(taken)
    # أسماءٌ معرَّفةٌ لا يعرف عنها شيئاً: تدخل
    assert {"جماعات", "شوارع"} <= seen, seen
    # وما ليس اسماً معرَّفاً لا يدخل أبداً: ظرفٌ وفعلٌ وحرفٌ ولاصقةُ عطف وصفةٌ منسوبة
    for junk in ("عندما", "تسكنه", "يتحرك", "ويتحرك", "هي", "الذي", "السكاني", "الكبير"):
        assert junk not in seen and child.parietal.key_of(junk) not in seen, junk
    assert len(taken) <= 4, "أربعةٌ لكل جملة"


async def test_وما_صادفه_فجوةٌ_أخفُّ_شهوةً_من_فجوات_أبيه() -> None:
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    note_reading(child, appetite, "الشوارع مليئة بالناس والأحياء قديمة.")
    gaps = gaps_of(child, appetite, limit=0)
    by_why = {gap.word: gap for gap in gaps}
    assert by_why["حيوان"].why == BORN_OF_KNOWLEDGE and by_why["حيوان"].weight >= 1.0
    seen_gaps = [gap for gap in gaps if gap.why == SEEN_WHILE_READING]
    assert seen_gaps, "ما صادفه صار فجوة"
    assert all(gap.weight < by_why["حيوان"].weight and gap.weight <= 0.5 for gap in seen_gaps)
    assert gaps[0].word == "حيوان", "وما اشتهاه أبوه يُقدَّم"


async def test_وسدُّ_ما_صادفه_يُخرجه_من_الفجوات_ولا_يُطلَب_ثانيةً() -> None:
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)
    note_reading(child, appetite, "الشوارع مليئة بالناس.")
    assert "شوارع" in appetite.seen
    appetite.feed("شوارع", 1, now=CLOCK)
    assert "شوارع" not in appetite.seen and appetite.knows_of("شوارع")
    note_reading(child, appetite, "الشوارع مليئة بالناس.")
    assert "شوارع" not in appetite.seen, "ما أكله لا يُسجَّل ثانيةً"


async def test_ذاكرةُ_ما_صادفه_محدودةٌ_وتُحفَظ_وتُقرأ_معطوبةً_بلا_سقوط() -> None:
    appetite = Appetite(permitted=True)
    for n in range(SEEN_MAX + 25):
        appetite.see(f"كلمة{n}", f"الكلمة{n}")
    assert len(appetite.seen) == SEEN_MAX and "كلمة0" not in appetite.seen and f"كلمة{SEEN_MAX + 24}" in appetite.seen

    restored = Appetite()
    restored.load(appetite.save())
    assert restored.seen == appetite.seen

    # وحالٌ قديمة بلا المفتاح، وقيمٌ معطوبة: تُهمَل بلا سقوط ولا يُرفَع بها إذن
    old = Appetite()
    old.load({"permitted": False, "meals": 1, "tried": [], "eaten": []})
    assert old.seen == {}
    junk = Appetite()
    junk.load({"seen": [None, 5, ["", "x", 1], ["ok", "الأُوك", 2], ["bad", 3, 1], ["b", "x", "n"], ["c", "الحال", True]]})
    assert junk.seen == {"ok": ("الأُوك", 2)}


async def test_رعيُه_يترك_شهيّةً_حيّةً_بعد_أن_يفرغ_من_فجوات_أبيه(monkeypatch: pytest.MonkeyPatch) -> None:
    """القياس المقصود: كان يأكل «حيوان» فيجهل «كائن» ثم يقف. الآن ما في جملة المقالة من معرَّفاتٍ مجهولة يُبقيه جائعاً."""
    pages = dict(PAGES)
    pages["حيوان"] = ("الحيوان هو كائن حي يتحرك ويأكل ويتنفس في البيئات والغابات والصحاري.", "حيوان", "كائن")
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", encyclopedia(pages))
    child = await taught(0x5EED, ("القطة حيوان",))
    appetite = Appetite(permitted=True)

    await graze(child, appetite, rounds=1, now=CLOCK)

    words = {gap.word: gap for gap in gaps_of(child, appetite, limit=0)}
    assert "كائن" in words and words["كائن"].why == BORN_OF_KNOWLEDGE
    born_of_reading = {word for word, gap in words.items() if gap.why == SEEN_WHILE_READING}
    assert born_of_reading and born_of_reading <= {"بيئات", "غابات", "صحاري"}, born_of_reading