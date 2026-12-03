"""المرحلة ٤ — التمثيل: الحقيقةُ تحمل ذكرياتها ويوحّدها النوم، والمقروءُ ينتظر في المكتبة حتى يُصادَف (2026-10-16).

قِيس على دماغ الأب قبلها: ٩٣٪ من معرفته مقروءٌ لم يمرّ عليه حديث (٨٧١٨ من ٩٤٠٤) يدخل التعميمَ والجوعَ كأنه عرفه، ولا حقيقةَ
تعرف من أيّ ذكرى جاءت. وكلُّ بندٍ هنا يسقط لو رجع القديم.
"""

from __future__ import annotations

import json

from tests.conftest import newborn
from zubair.brain.brain import Zubair
from zubair.brain.core.library import Library, StagedFact
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.reading import READ_SOURCE
from zubair.brain.exam.frontier import _as_read as _read

CLOCK = 1.7e12
STEP = 20_000.0


# ————— الحقيقةُ تحمل ذكرياتها —————


async def test_الدرسُ_يحمل_ذكراه_والنومُ_يسجّل_أنه_وحّده() -> None:
    z = await newborn(0x71, heritage=True)
    await z.hear("الزقفوط نبات", at=CLOCK)
    episode = z.hippocampus.all[-1]
    assert z.parietal.episodes_of("الزقفوط", "جنس") == (episode.id,)
    assert z.parietal.consolidated_times("الزقفوط", "جنس") == 0, "حديثٌ لم ينم عليه"
    await z.sleep(1)
    assert z.parietal.consolidated_times("الزقفوط", "جنس") >= 1, "والنومُ يوحّده من ذكراه"


async def test_دماغٌ_قديمٌ_يُربَط_من_ذكرياته_عند_الفتح() -> None:
    z = await newborn(0x72, heritage=True)
    await z.hear("الزقفوط نبات", at=CLOCK)
    state = json.loads(z.serialize())
    del state["lobes"]["parietal"]["episodes"]
    again = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert again._restore(state)
    assert again.parietal.episodes_of("الزقفوط", "جنس"), "بلا مفتاحه يُعاد الربطُ من الحُصين"


# ————— المقروءُ ينتظر حتى يُصادَف —————


async def test_ما_قرأه_وحده_ينتظر_ثم_يُوحَّد_حين_يُذكر() -> None:
    z = await newborn(0x73, heritage=True)
    staged, _ = await z.absorb([_read("الخبنتر", "معدن")], source="المعرفة: خبنتر")
    assert staged == 1
    assert z.parietal.lookup("الخبنتر", "جنس") is None, "لا يدخل معرفته قبل أن يصادفه"
    assert z.library.staged_for("خبنتر")
    out = await z.hear("شو الخبنتر؟", at=CLOCK)
    fact = z.parietal.lookup("الخبنتر", "جنس")
    assert fact is not None and fact.taught_by == READ_SOURCE and "معدن" in out.text
    assert not z.library.staged_for("خبنتر"), "ورُفع عن الرفّ"
    assert z.credibility.source_of("خبنتر") == "المعرفة", "ويُنسَب إلى مصدره حين يُوحَّد"


async def test_وما_رآه_الأبُ_أو_صادفه_يدخل_مباشرة() -> None:
    z = await newborn(0x74, heritage=True)
    learned, _ = await z.absorb([_read("الخبنتر", "معدن")], encountered=True)
    assert learned == 1 and z.parietal.lookup("الخبنتر", "جنس") is not None
    assert not z.library.staged_for("خبنتر")


async def test_كلامُ_الأب_أولى_من_المقروء_المنتظر() -> None:
    """أولويةُ التعلّم: المستخدمُ ثم ما صودف ثم القراءةُ الذاتية."""
    z = await newborn(0x75, heritage=True)
    await z.absorb([_read("الخبنتر", "معدن")])
    await z.hear("الخبنتر نبات", at=CLOCK)  # يذكره الأبُ فيُوحَّد المقروءُ ثم يُعلَّم درسَ أبيه
    fact = z.parietal.lookup("الخبنتر", "جنس")
    assert fact is not None and fact.object == "نبات" and fact.taught_by == "أبوه"


async def test_ترحيلُ_الدماغ_القديم_يرفع_ما_لم_يُصادَف_ويُبقي_ما_صودف() -> None:
    z = await newborn(0x76, heritage=True)
    await z.absorb([_read("الخبنتر", "معدن"), _read("الطرطوش", "نبات")], encountered=True)
    await z.hear("شو الطرطوش؟", at=CLOCK)  # صادفه في حوار
    state = json.loads(z.serialize())
    del state["lobes"]["library"]["staged"]  # دماغٌ حُفظ قبل رفّ الانتظار
    again = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert again._restore(state)
    assert again.parietal.lookup("الخبنتر", "جنس") is None and again.library.staged_for("خبنتر"), "لم يُصادَف: يرحل"
    kept = again.parietal.lookup("الطرطوش", "جنس")
    assert kept is not None and kept.taught_by == READ_SOURCE, "صودف: يبقى"
    assert again.library.staging_known, "ويُرحَّل مرّةً لا في كل فتح"


# ————— انتشارُ التنشيط من الإخوة —————

MEMBERS = ("الكربوز", "الطنفيش", "المزلوق")


async def _family(seed: int, lines: tuple[str, ...]) -> tuple[Zubair, float]:
    z = await newborn(seed, heritage=True)
    clock = CLOCK
    for line in lines:
        clock += STEP
        await z.hear(line, at=clock)
    return z, clock


def _shines(members: tuple[str, ...] = MEMBERS) -> tuple[str, ...]:
    return tuple(line for m in members for line in (f"{m} درنوب", f"{m} بيلمع"))


async def test_ما_يفعله_ثلاثةٌ_من_إخوته_يُظَنّ_فيه_ولا_يُجزَم() -> None:
    z, clock = await _family(0x81, (*_shines(), "الشملوخ درنوب", "الفرطوش حيوان"))
    inside = await z.hear("الشملوخ بيلمع؟", at=clock + STEP)
    assert inside.kind == "answer" and "أتوقّع" in inside.text, inside.text
    assert inside.text.split("،")[0].strip() in ("اي", "نعم"), ("الحكمُ أوّلَ الجواب ثم الظنّ", inside.text)
    outside = await z.hear("الفرطوش بيلمع؟", at=clock + 2 * STEP)
    assert outside.kind == "admission", ("وما ليس من جنسهم لا يرث منهم", outside.text)


async def test_ولا_يكفي_أخوان() -> None:
    z, clock = await _family(0x82, (*_shines(MEMBERS[:2]), "الشملوخ درنوب"))
    out = await z.hear("الشملوخ بيلمع؟", at=clock + STEP)
    assert out.kind == "admission", out.text


async def test_ونفيُ_أخٍ_واحدٍ_يُسقط_الانتشار() -> None:
    z, clock = await _family(0x83, (*_shines(), "القعطور درنوب", "القعطور ما بيلمع", "الشملوخ درنوب"))
    assert z.parietal.denies("القعطور", "بيلمع", "فعل"), "شرطُ الاختبار: حُفظ النفي"
    out = await z.hear("الشملوخ بيلمع؟", at=clock + STEP)
    assert out.kind == "admission", out.text


async def test_ولا_يرث_ما_تفعله_أقليةُ_إخوته() -> None:
    """ثلاثةٌ يلمعون وأربعةٌ يُعرَف لهم فعلٌ آخر: ليس اللمعانُ من شأن الجنس."""
    others = tuple(line for m in ("الحنفوش", "الملبوص", "البعشوم", "الطملوس") for line in (f"{m} درنوب", f"{m} بيركض"))
    z, clock = await _family(0x84, (*_shines(), *others, "الشملوخ درنوب"))
    out = await z.hear("الشملوخ بيلمع؟", at=clock + STEP)
    assert out.kind == "admission", out.text


def test_الانتشارُ_يحكم_بالنفي_كما_بالإثبات_ولا_يتجاوز_الجنس_المباشر() -> None:
    from zubair.brain.lobes.parietal import Parietal

    p = Parietal()
    for m in MEMBERS:
        p.learn_fact(m, "درنوب", 1, "أبوه", "جنس")
        p.deny(m, "بيلمع", "فعل")
    p.learn_fact("الشملوخ", "درنوب", 1, "أبوه", "جنس")
    found = p.spread("الشملوخ", "بيلمع", "فعل")
    assert found is not None and found.verdict == "لا" and found.support == 3
    # والجنسُ فوق الجنس لا يجمع إخوة: «الدرنوب شيء» و«الحجر شيء» لا يجعلان الحجرَ أخاً للكربوز
    p.learn_fact("درنوب", "شيء", 1, "أبوه", "جنس")
    p.learn_fact("الحجر", "شيء", 1, "أبوه", "جنس")
    assert p.spread("الحجر", "بيلمع", "فعل") is None


# ————— الفعلان يجتمعان، والصفةُ تتقيّد بزمنها —————


async def test_فعلان_مختلفان_يجتمعان_ولا_يتنازعان() -> None:
    """قِيس قبلها: «بيكتب» و«بيلعب» نزاعٌ قائم فيُسقَط «شو بيعمل الولد؟» إلى «لا أعرف» وكلاهما محفوظ."""
    z, clock = await _family(0x85, ("الولد بيكتب بالقلم", "الولد بيلعب بالحديقة"))
    assert z.parietal.dispute_of("الولد", "فعل") == "لا نزاع"
    what = await z.hear("شو بيعمل الولد؟", at=clock + STEP)
    assert what.kind == "answer" and ("بيكتب" in what.text or "بيلعب" in what.text), what.text
    second = await z.hear("الولد بيلعب؟", at=clock + 2 * STEP)
    assert second.kind == "answer" and "لا" not in second.text.split(), second.text
    never = await z.hear("الولد بيطبخ؟", at=clock + 3 * STEP)
    assert never.kind == "admission", ("وما لم يُقَل لا يُصدَّق", never.text)


def test_وما_كذّبه_الأبُ_من_الأفعال_لا_يجتمع_مع_غالبه() -> None:
    from zubair.brain.lobes.parietal import Parietal

    p = Parietal()
    p.learn_fact("القطة", "بتنبح", 1, "أبوه", "فعل")
    p.learn_fact("القطة", "بتموء", 2, "أبوه", "فعل")
    assert p.dispute_of("القطة", "فعل") == "لا نزاع"
    assert p.entails("القطة", "بتنبح", "فعل")[0] == "نعم", "قبل التكذيب: كلاهما قيل"
    p.contradict("القطة", "بتنبح", "فعل")
    assert p.entails("القطة", "بتنبح", "فعل")[0] != "نعم", "المكذَّبُ لا يُصدَّق لأنه في مقعد البديل"
    assert p.entails("القطة", "بتموء", "فعل")[0] == "نعم"


async def test_الصفةُ_المقيَّدةُ_بزمنٍ_لا_تُقال_عن_زمنٍ_آخر() -> None:
    z, clock = await _family(0x86, ("الشاي سخن بالشتاء",))
    summer = await z.hear("كيف الشاي بالصيف؟", at=clock + STEP)
    assert summer.kind == "admission", ("قِيس قبلها: «الشاي سخن كمان»", summer.text)
    winter = await z.hear("كيف الشاي بالشتاء؟", at=clock + 2 * STEP)
    assert "سخن" in winter.text, winter.text
    plain = await z.hear("كيف الشاي؟", at=clock + 3 * STEP)
    assert "سخن" in plain.text, ("وبلا زمنٍ في السؤال يبقى الجوابُ كما كان", plain.text)


async def test_وصفتان_في_زمنين_تجتمعان_ويُختار_منهما_ما_يوافق_السؤال() -> None:
    z, clock = await _family(0x87, ("الشاي سخن بالشتاء", "الشاي بارد بالصيف"))
    assert z.parietal.dispute_of("الشاي", "صفة") == "لا نزاع"
    summer = await z.hear("كيف الشاي بالصيف؟", at=clock + STEP)
    winter = await z.hear("كيف الشاي بالشتاء؟", at=clock + 2 * STEP)
    assert "بارد" in summer.text and "سخن" not in summer.text, summer.text
    assert "سخن" in winter.text and "بارد" not in winter.text, winter.text


async def test_والزمنُ_موضوعاً_ليس_قيداً_والقيدُ_يُحفَظ_ويُطلَق() -> None:
    z, clock = await _family(0x88, ("الشتاء بارد", "الشاي سخن بالشتاء"))
    assert z.parietal.context_of("الشتاء", "صفة", "بارد") is None, "«الشتاء بارد» عن الشتاء نفسه"
    assert z.parietal.context_of("الشاي", "صفة", "سخن") == "شتاء"
    state = json.loads(z.serialize())
    again = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert again._restore(state) and again.parietal.context_of("الشاي", "صفة", "سخن") == "شتاء"
    await z.hear("الشاي سخن", at=clock + STEP)
    assert z.parietal.context_of("الشاي", "صفة", "سخن") is None, "قالها أبوه عامّةً فأُطلق القيد"


async def test_ما_ينتظر_على_الرفّ_ليس_فجوةً_يرعاها_ثانيةً() -> None:
    """قِيس بلاه: كلُّ مقروءٍ رُحِّل صار فجوةً، فزاد سؤالُ اللفظ المخترع على نسخة دماغ الأب من ١٫٧ إلى ٢٫١ ثانية."""
    from zubair.brain.core.hunger import gaps_of

    z = await newborn(0x89, heritage=True)
    z.appetite.see("خبنتر", "الخبنتر")
    assert any(g.word == "خبنتر" for g in gaps_of(z, z.appetite, limit=0)), "شرطُ الاختبار: فجوةٌ قبل القراءة"
    await z.absorb([_read("الخبنتر", "معدن")])
    assert z.library.staged_for("خبنتر")
    assert not any(g.word == "خبنتر" for g in gaps_of(z, z.appetite, limit=0)), "جوابُه على الرفّ"


def test_الرفُّ_يُحفَظ_ويُستعاد_ولا_يتجاوز_سقفه(monkeypatch) -> None:
    import zubair.brain.core.library as lib

    monkeypatch.setattr(lib, "STAGED_CAP", 3)
    shelf = Library()
    for n in range(5):
        shelf.stage(StagedFact(f"موضوع{n}", "نبات", "جنس", "", (), float(n)))
    assert shelf.staged_count == 3 and not shelf.staged_for("موضوع0"), "الأقدمُ يُنسى أوّلاً"
    again = Library()
    again.load(json.loads(json.dumps(shelf.save(), ensure_ascii=False)))
    assert again.staged_count == 3 and again.staging_known
    old = Library()
    old.load({"articles": []})
    assert not old.staging_known, "دماغٌ قديم بلا مفتاح الرفّ يُعلَّم ليُرحَّل"
