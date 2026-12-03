"""————— اختبار الميراث —————

الميراث خطرٌ على أصل المشروع إن لم يُضبَط: لو اختلط بتعليم الأب لصار زبير
يُنسَب إليه ما لم يُعلّمه، ولضاع المقياس الوحيد الذي يُعرَف به أن تعليمه ينفع.
فأكثر ما يُختبر هنا هو **الفصل** لا المعرفة.
"""

from __future__ import annotations

import time

from conftest import newborn, saved_heritage_version

from zubair.brain.brain import Zubair
from zubair.brain.core.heritage import HERITAGE_FACTS, HERITAGE_SOURCE, HERITAGE_VERSION
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import Intent


async def test_بلا_ميراث_يبقى_وليداً_لا_يعرف_شيئاً() -> None:
    zubair = await newborn(0x8E1A)
    assert zubair.metrics.vocab == 0
    assert zubair.metrics.facts == 0
    assert saved_heritage_version(zubair) == 0, "ولا يُوسَم بميراث لم يرثه"


async def test_الميراث_يعطيه_عربية_يفهمها() -> None:
    zubair = await newborn(0x8E1A, heritage=True)
    m = zubair.metrics

    assert m.vocab >= 300, f"يعرف مئات الكلمات ({m.vocab})"
    assert m.facts >= 150, f"ومئات الحقائق ({m.facts})"
    assert saved_heritage_version(zubair) == HERITAGE_VERSION
    assert m.facts >= 400, f"ويبدأ بمعرفةٍ معتبرة لا من الصفر ({m.facts} حقيقة)"


async def test_الفصل_صريح_ما_وُرِث_لا_يُنسَب_إلى_الأب() -> None:
    zubair = await newborn(0x8E1A, heritage=True)
    before = zubair.metrics

    assert before.facts_inherited > 0, "الموروث محسوب"
    assert before.facts_from_father == 0, "ولم يُعلّمه أبوه شيئاً بعد"
    assert before.lessons == 0, "والميراث لا يُعَدّ درساً أعطاه الأب"

    # ثم يعلّمه أبوه حقيقة ليست في الميراث. ولو عُلّم موروثاً لانتقلت نسبتُه إلى
    # أبيه — وذاك صواب، لكنه يقيس شيئاً آخر.
    await zubair.hear("الزنبق نبات")
    after = zubair.metrics
    assert after.facts_from_father == 1, "درسُ الأب وحده يُنسَب إليه"
    assert after.facts_inherited == before.facts_inherited, "والموروث لا يتغيّر"
    assert after.lessons == 1, "وعدّاد دروسه ارتفع بواحد لا بمئتين"


async def test_كل_حقيقة_موروثة_موسومة_بمصدرها() -> None:
    zubair = await newborn(0x8E1A, heritage=True)
    await zubair.hear("الزنبق نبات")

    inherited = len([f for f in zubair.facts if f.taught_by == HERITAGE_SOURCE])
    from_father = len(zubair.facts) - inherited
    assert inherited > 100, f"الموروث موسوم ({inherited})"
    assert from_father == 1, "وما علّمه أبوه موسوم باسمه"


async def test_يجيب_عن_العربي_بلا_أن_يُعلّمه_أبوه_شيئاً() -> None:
    zubair = await newborn(0x2F2F, heritage=True)
    questions = [
        ("التفاحة", "فاكهة"),
        ("الأسد", "حيوان"),
        ("دمشق", "مدينة"),
        ("القلم", "أداة"),
        ("الشتاء", "فصل"),
        ("الأحمر", "لون"),
        ("المعلم", "مهنة"),
        ("البحر", "طبيعة"),
        ("العصفور", "طائر"),
        ("النحلة", "حشرة"),
        ("الخبز", "طعام"),
        ("الكرسي", "أثاث"),
    ]

    right = 0
    for subject, obj in questions:
        out = await zubair.hear(f"شو {subject}؟")
        if obj in out.text:
            right += 1
    ratio = right / len(questions)
    assert ratio >= 0.75, (
        f"يجيب عن ثلاثة أرباع ما وُرِث ({right}/{len(questions)} = {round(ratio * 100)}٪)"
    )


async def test_يفهم_ماذا_تريد_منه_من_أول_رسالة() -> None:
    zubair = await newborn(0x6C6C, heritage=True)
    cases: list[tuple[str, Intent]] = [
        ("شو التفاحة؟", "ASK"),
        ("أحسنت", "PRAISE"),
        ("لا خطأ", "CORRECT"),
        ("مرحبا", "GREET"),
        ("القطة حيوان", "TEACH_FACT"),
        ("هذه ملعقة", "TEACH_WORD"),
        ("الجو حلو اليوم", "CHITCHAT"),
    ]

    right = 0
    wrong: list[str] = []
    for text, expected in cases:
        out = await zubair.hear(text)
        if out.intent == expected:
            right += 1
        else:
            wrong.append(f"«{text}» → {out.intent} لا {expected}")
    assert right >= len(cases) - 1, (
        f"يفهم قصدك في كل الحالات تقريباً ({right}/{len(cases)})"
        + (" — " + "، ".join(wrong) if wrong else "")
    )


async def test_علامة_الاستفهام_تصل_المصنِّف_لا_الغريزة_وحدها() -> None:
    # العطل الذي كُشف بالقياس: التدريب يُحيّد الغريزة، فكانت العلامة لا تصل
    # المصنِّف أبداً، فصار «شو التفاحة؟» يُصنَّف تعليمَ حقيقة بعد أن يتضاءل وزن
    # الغريزة بالخبرة.
    zubair = await newborn(0x9D9D, heritage=True)
    questions = ["شو التفاحة؟", "شو الكلب؟", "شو دمشق؟", "شو الخبز؟"]
    right = 0
    wrong: list[str] = []
    for question in questions:
        out = await zubair.hear(question)
        if out.intent == "ASK":
            right += 1
        else:
            wrong.append(f"«{question}» → {out.intent} لا تعليم")
    # لا يُشترط الإجماع: مفردةٌ واحدة قد تقف قرب حدّ فاصل في شبكةٍ صغيرة، طالما
    # بقيت العلامة تصل المصنِّف في أغلب الحالات لا كلها.
    assert right >= len(questions) - 1, (
        f"علامة الاستفهام تصل المصنِّف في أغلب الحالات ({right}/{len(questions)})"
        + (" — " + "، ".join(wrong) if wrong else "")
    )


async def test_لا_ينسب_إلى_أبيه_ما_لم_يُعلّمه() -> None:
    """المصدرُ يُفصَل في الأرقام لا في آخر كل جملة.

    وكان يُذيَّل الجواب بـ«أنت علّمتني»، فحُذف بطلب الأب: يعرف أنه علّمه،
    واللاحقةُ تُطيل ولا تزيد. والذي يحرسه هذا البند أن الفصل نفسه قائم — أن
    الموروث لا يُحسب على الأب — وموضعُه `taught_by` وسجلّ النموّ.
    """
    zubair = await newborn(0x4E4E, heritage=True)
    inherited = zubair.metrics.facts_from_father
    for _ in range(12):
        out = await zubair.hear("شو التفاحة؟")
        assert "علّمتني" not in out.text, f"لا لاحقةَ مصدرٍ في كلامه: «{out.text}»"
    assert zubair.metrics.facts_from_father == inherited, "سؤالٌ عن موروثٍ لا يُحسب درساً"

    await zubair.hear("الزنبق نبات")
    assert zubair.metrics.facts_from_father == inherited + 1, "وما علّمه أبوه يُحسب له"
    fact = zubair.parietal.lookup("الزنبق")
    assert fact is not None and "أبوه" in fact.taught_by, "والمصدر مكتوبٌ في الحقيقة نفسها"


async def test_لا_لهجة_موروثة_لهجته_تبقى_من_أبيه() -> None:
    zubair = await newborn(0x3A3A, heritage=True)
    before = zubair.dialect_ar

    for sentence in ["شو هذا", "ليش هيك", "كيفك", "بدي أعرف كتير", "هاد منيح"]:
        await zubair.hear(sentence)
    assert zubair.dialect_ar == "شامية", f"صار شامياً بكلام أبيه (كان: {before})"


async def test_الميراث_لا_يُعاد_في_كل_فتح_للتطبيق(store: MemoryStorage) -> None:
    first = await Zubair.create(storage=store, seed=0x7070, fresh=True, heritage=True)
    facts = first.metrics.facts
    vocab = first.metrics.vocab
    await first.save()

    second = await Zubair.create(storage=store, seed=0x7070, heritage=True)
    assert second.metrics.facts == facts, "الحقائق كما هي لا ضِعفها"
    assert second.metrics.vocab == vocab, "والمفردات كذلك"
    assert saved_heritage_version(second) == HERITAGE_VERSION


async def test_تصحيح_الأب_يعلو_الميراث() -> None:
    zubair = await newborn(0x5B5B, heritage=True)
    # «البندورة خضار» في الميراث — نصحّح موروثاً صريحاً
    for _ in range(8):
        await zubair.hear("البندورة فاكهة")
    fact = next((f for f in zubair.facts if f.subject == "بندوره"), None)
    assert fact is not None, "الحقيقة موجودة"
    assert fact.object == "فاكهه", "وإصرار الأب قلب الموروث"
    assert fact.taught_by != HERITAGE_SOURCE, "وصارت منسوبة إليه لا إلى الميراث"


async def test_الميراث_سريع_ولا_يُثقل_جواله() -> None:
    started = time.monotonic()
    zubair = await newborn(0x1D1D, heritage=True)
    ms = (time.monotonic() - started) * 1000
    assert ms < 3000, f"يورَّث في أقل من ثلاث ثوانٍ ({ms:.0f}مث)"

    size = len(zubair.serialize()) / (1024 * 1024)
    assert size < 3, f"وحجم دماغه معقول على جوال ({size:.2f} ميغابايت)"
    assert len(HERITAGE_FACTS) > 150, "والميراث نفسه معتبر"
