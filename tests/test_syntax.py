"""————— اختبار النحو: أساس العربية —————

هذا الفص مفتاح خمسة عيوب كانت في زبير، فأكثر ما يُختبر هنا هو **زوالها**: أن
تتعايش الصفة مع الجنس، وأن يُفهَم النفي معرفةً، وأن يعود الضمير على شيء، وأن يعرف
ما يطلبه السؤال فلا يُجيب عن غيره، وأن يعرف نفسه.
"""

from __future__ import annotations

import re

from conftest import newborn

from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import Feedback
from zubair.brain.lobes.parietal import Parietal
from zubair.brain.lobes.syntax import Parse, Syntax

ARABIC = re.compile("[؀-ۿ]")

syntax = Syntax()
lexicon = Lexicon(Rng(0x5A17))


def parse(text: str) -> Parse:
    return syntax.parse(lexicon.perceive(text, True))


# ————— الصرف: الكلمة —————


def test_يميّز_الاسم_من_الفعل_من_الحرف() -> None:
    assert syntax.classify("القطه").pos == "اسم", "أداة التعريف أقطع علامة على الاسمية"
    assert syntax.classify("مدرسه").pos == "اسم", "وتاء التأنيث كذلك"
    assert syntax.classify("معلمون").pos == "اسم", "وجمع المذكر السالم"
    assert syntax.classify("يكتب").pos == "فعل", "وحرف المضارعة علامة الفعل"
    assert syntax.classify("كتبت").pos == "فعل", "وتاء الفاعل"
    assert syntax.classify("في").pos == "حرف"
    assert syntax.classify("هل").pos == "حرف"
    assert syntax.classify("هو").pos == "اسم", "والضمير اسم مبنيّ"


def test_يميّز_المذكر_من_المؤنث_والمفرد_من_الجمع() -> None:
    assert syntax.classify("القطه").gender == "مؤنث"
    assert syntax.classify("الكلب").gender == "مذكر"
    assert syntax.classify("بنت").gender == "مؤنث", "ومؤنثٌ بلا تاء يُحصى إحصاءً"
    assert syntax.classify("شمس").gender == "مؤنث"

    assert syntax.classify("معلمات").number == "جمع"
    assert syntax.classify("معلمون").number == "جمع"
    assert syntax.classify("الكتاب").number == "مفرد"
    assert syntax.classify("هم").number == "جمع"


def test_يعرف_المعرفة_من_النكرة() -> None:
    assert syntax.classify("الكتاب").definite is True
    assert syntax.classify("كتاب").definite is False
    assert syntax.classify("الكتاب").stem == "كتاب", "والجذع بلا أداة"
    assert syntax.classify("الان").definite is False, "«الآن» ليست «آن»: الجذع القصير لا يُنزع"


# ————— النحو: الجملة —————


def test_يميّز_نوع_الجملة() -> None:
    assert parse("القطه حيوان").kind == "اسمية"
    assert parse("يكتب الولد").kind == "فعلية"
    assert parse("شو هذا؟").kind == "استفهام"
    assert parse("القطه ليست نبات").kind == "نفي"
    assert parse("يا زبير").kind == "نداء"
    assert parse("مرحبا").kind == "مفردة"


def test_يعرف_ماذا_يطلب_كل_سؤال() -> None:
    assert parse("شو هذا؟").asks == "جنس"
    assert parse("ما التفاحه؟").asks == "جنس"
    assert parse("مين المعلم؟").asks == "شخص"
    assert parse("وين دمشق؟").asks == "مكان"
    assert parse("متي الصباح؟").asks == "زمان"
    assert parse("كم قطه عندي؟").asks == "عدد"
    assert parse("كيف الجو؟").asks == "كيفية"
    assert parse("ليش هيك؟").asks == "سبب"
    assert parse("هل القطه حيوان؟").asks == "تصديق"
    assert parse("القطه حيوان").asks is None, "والخبر ليس سؤالاً"


def test_الأدوات_الملتبسة_لا_تُقبل_إلا_أول_الجملة() -> None:
    assert parse("خرجت من البيت").asks is None, "«من» حرف جرّ هنا لا أداة سؤال"
    assert parse("مين معك؟").asks == "شخص", "و«مين» قاطعة في أي موضع"


def test_يفرّق_النفي_من_التصحيح() -> None:
    negation = parse("القطه ليست نبات")
    assert negation.negated is True
    assert negation.topic == "قطه"
    assert negation.comment == "نبات", "وللنفي طرفان: هذا ما يجعله معرفة لا تصحيحاً"

    correction = parse("لا")
    assert correction.topic is None, "وتصحيح الأب نفيٌ بلا طرفين"


def test_يفرّق_الصفة_من_الجنس_من_الفعل() -> None:
    assert parse("القطه حيوان").relation == "جنس"
    assert parse("القطه صغيره").relation == "صفة"
    assert parse("القطه تاكل").relation == "فعل"


def test_اسم_بعد_اسمي_جنسٌ_دائماً_ولو_أشبه_وزن_فعل() -> None:
    # «أحمد» و«يزيد» و«منى» أسماءٌ متصرّفة من أوزان أفعال، وكان التصنيف الصرفي
    # يقرؤها فعلاً فتُحفظ الحقيقة بخزانة «فعل» لا «جنس» — فيسأل الأب «شو اسمي؟»
    # فلا يجد شيئاً. الموقع بعد «اسمي» يغلب الوزن، مهما كان الاسم.
    assert parse("اسمي احمد").relation == "جنس", "«أحمد» يشبه وزن فعل من ح م د"
    assert parse("اسمي يزيد").relation == "جنس", "«يزيد» فعلٌ مضارع بصورته"
    assert parse("اسمها منى").relation == "جنس", "وكذا مع «اسمها» لا «اسمي» وحدها"
    assert parse("اسمي احمد").comment == "احمد", "والاسم نفسه يُلتقط سليماً"


def test_يجد_الضمير_وجنسه() -> None:
    feminine = parse("هي صغيره")
    assert feminine.pronoun is not None
    assert feminine.pronoun.word == "هي"
    assert feminine.pronoun.gender == "مؤنث"

    masculine = parse("هو كبير")
    assert masculine.pronoun is not None
    assert masculine.pronoun.gender == "مذكر"
    assert parse("القطه حيوان").pronoun is None


def test_يقرأ_العدد_رقماً_وكلمة() -> None:
    assert parse("عندي 3 قطط").count == 3
    assert parse("عندي ثلاثه قطط").count == 3
    assert parse("القطه حيوان").count is None


# ————— وسمُ الجواب —————
#
# كانت هنا `answerFits`: تحكم بقوائم أصنافٍ مغلقة فتقبل الجواب أو تردّه. وقد
# حُذفت مع جدول الملكية، وسقط معها وهمٌ كان فيها: أن نوع الجواب في **حروفه**.
# وهو في خزانته: «مدينة» جوابُ جنسٍ لسؤال «شو دمشق؟»، وجوابُ مكانٍ لا يكون إلا
# من خزانة أمكنةٍ لا يملكها.


def test_وسم_الجواب_من_خزانته_لا_من_حروفه() -> None:
    assert syntax.answer_kind("مدينه", "جنس") == "جنس"
    assert syntax.answer_kind("حيوان", "جنس") == "جنس"
    assert syntax.answer_kind("سريع", "صفة") == "صفة"
    assert syntax.answer_kind("يطير", "فعل") == "فعل"
    assert syntax.answer_kind("ثلاثه", None) == "عدد"


def test_وصف_السؤال_بالعربية_يظهر_للأب() -> None:
    assert "مكان" in syntax.describe_ask("مكان")
    assert ARABIC.search(syntax.describe_ask("عدد"))
    assert syntax.describe_ask(None) == "ليست سؤالاً"


def test_لا_ينهار_على_مدخلات_فارغة_أو_شاذّة() -> None:
    for text in ("", "   ", "؟", "!!!", "123", "ـــ"):
        result = parse(text)
        assert isinstance(result.words, list)
        assert isinstance(result.negated, bool)


# ————— أثر النحو في الدماغ كاملاً —————


async def test_الصفة_والجنس_يتعايشان() -> None:
    parietal = Parietal()
    parietal.learn_fact("قطه", "حيوان", 1, "أبوه", "جنس")
    parietal.learn_fact("قطه", "صغيره", 2, "أبوه", "صفة")
    parietal.learn_fact("قطه", "تاكل", 3, "أبوه", "فعل")

    assert parietal.lookup("قطه", "جنس").object == "حيوان", "جنسها باقٍ"
    assert parietal.lookup("قطه", "صفة").object == "صغيره", "وصفتها معه"
    assert parietal.lookup("قطه", "فعل").object == "تاكل", "وفعلها كذلك"
    assert len(parietal.lookup_all("قطه")) == 3, "ثلاث معارف عن شيء واحد"

    # وقبل هذا الإصلاح كانت الثانية تهدم الأولى
    assert parietal.lookup("قطه").object == "حيوان", "والافتراضي هو الجنس"


async def test_التعليم_بالصفة_لا_يمحو_الجنس_في_الدماغ_كاملاً() -> None:
    zubair = await newborn(0x77AA)
    await zubair.hear("القطة حيوان")
    await zubair.hear("القطة صغيرة")

    kinds = [f for f in zubair.facts if f.subject == "قطه"]
    assert len(kinds) >= 2, f"يعرف عن القطة أكثر من شيء ({len(kinds)})"
    assert "حيوان" in [f.object for f in kinds], "جنسها باقٍ بعد أن علّمه صفتها"


async def test_يفهم_النفي_معرفةً_لا_تصحيحاً() -> None:
    zubair = await newborn(0x31BB)
    await zubair.hear("القطة حيوان")
    before = next((f.confidence for f in zubair.facts if f.subject == "قطه"), 0)

    out = await zubair.hear("القطة ليست حيوان")
    after = next((f.confidence for f in zubair.facts if f.subject == "قطه"), 0)

    assert after < before, (
        f"النفي يهدم ثقته لا يُقرأ تصحيحاً ({before:.2f} ← {after:.2f})"
    )
    assert any("نفى" in step.note for step in out.trace), "وأثر النبضة يذكره"


async def test_لا_يجيب_عن_سؤال_بغير_ما_يطلبه() -> None:
    zubair = await newborn(0x9AC3)
    await zubair.hear("دمشق مدينة")
    await zubair.hear("المدينة مكان")

    # «شو دمشق؟» يطلب جنساً: يُجاب
    genus = await zubair.hear("شو دمشق؟")
    assert "مدينة" in genus.text or "مدينه" in genus.text, f"يجيب عن الجنس: «{genus.text}»"

    # «ليش دمشق؟» يطلب سبباً ولا سببية في دماغه: يُقرّ بجهله ولا يُجيب بجنسها
    cause = await zubair.hear("ليش دمشق؟")
    assert "مدينة" not in cause.text, f"لا يُجيب عن السبب بالجنس: «{cause.text}»"


async def test_الضمير_يعود_على_آخر_موضوع() -> None:
    zubair = await newborn(0x4D4D)
    await zubair.hear("القطة حيوان")
    out = await zubair.hear("هي صغيرة")

    assert any("تعود على" in step.note for step in out.trace), (
        "أثر النبضة يذكر على مَن عاد الضمير"
    )
    assert [f for f in zubair.facts if f.subject == "قطه"], "والكلام صار عن القطة"


async def test_ذلك_وتلك_يعودان_على_آخر_موضوع_كهو_وهي() -> None:
    """«ذلك»/«تلك» غائبان بعيدان كـ«هو»/«هي» حرفياً — نفس آلية `_recent_topics`
    بلا أي تعديلٍ في `brain.py`، إذ الإرجاع مبنيٌّ على الجنس لا على لفظ الضمير.
    """
    zubair = await newborn(0x4D4D)
    await zubair.hear("الفيل حيوان")
    out = await zubair.hear("ذلك ضخم")
    assert any("تعود على" in step.note for step in out.trace), "«ذلك» يعود كـ«هو»"
    assert [f for f in zubair.facts if f.subject == "فيل"], "والكلام صار عن الفيل"

    zubair2 = await newborn(0x4D4D)
    await zubair2.hear("القطة حيوان")
    out2 = await zubair2.hear("تلك صغيرة")
    assert any("تعود على" in step.note for step in out2.trace), "«تلك» تعود كـ«هي»"
    assert [f for f in zubair2.facts if f.subject == "قطه"], "والكلام صار عن القطة"


async def test_اسمٌ_بعد_اسمي_يُستدعى_لاحقاً() -> None:
    zubair = await newborn(0x0A4D)
    await zubair.hear("اسمي أحمد")
    await zubair.judge(Feedback(verdict="praise"))

    out = await zubair.hear("شو اسمي؟")
    assert "احمد" in out.text or "أحمد" in out.text, (
        f"يسترجع اسمه من خزانة الجنس لا يقرّ بجهل: «{out.text}»"
    )


async def test_المحمول_المحذوف_يُحمَل_على_سؤال_الأب() -> None:
    zubair = await newborn(0x0B0B)
    # موضوعٌ جديد كلياً بلا جملةٍ خبرية سابقة عنه — فلا مصدر لموضوعٍ إلا السؤال نفسه
    await zubair.hear("شو الروبوت؟")
    out = await zubair.hear("جهاز")

    facts = [f for f in zubair.facts if "روبوت" in f.subject]
    assert any(f.object == "جهاز" for f in facts), (
        f"حمل «جهاز» على «الروبوت» من سؤاله لا موضوعٍ سابق: {[f.subject for f in zubair.facts]}"
    )
    assert any("حمله على" in step.note and "روبوت" in step.note for step in out.trace), (
        "وأثر النبضة يذكر أنه حمله على الروبوت بعينه"
    )


async def test_جملة_اعتراضية_بين_السؤال_والجواب_الأحدث_يغلب() -> None:
    zubair = await newborn(0x0C0C)
    await zubair.hear("شو الروبوت؟")
    await zubair.hear("القطة حيوان")  # اعتراضٌ بموضوعٍ حقيقي بعد السؤال المعلَّق
    await zubair.hear("جهاز")

    # القرار هنا مقصود لا سهو: «آخر ما تحدّثنا عنه فعلياً» لا «آخر سؤالٍ معلَّق
    # إلى الأبد» — فسؤالٌ قديم لا يُحمَّل عليه محمولٌ بعد أن تغيّر الحديث فعلاً.
    robot_facts = [f for f in zubair.facts if "روبوت" in f.subject]
    assert not any(f.object == "جهاز" for f in robot_facts), (
        "السؤال المعلَّق لا يبقى هدفاً للأبد بعد موضوعٍ حقيقي لاحقٍ"
    )
