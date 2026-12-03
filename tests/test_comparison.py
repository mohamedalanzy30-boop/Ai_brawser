"""————— اختبار المفاضلة: ثاني صفٍّ بلا مالك يُبنى —————

«مين أكبر، الفيل ولا القطة؟» كانت تُقرأ **كلاماً عادياً**: «ولا» تُحسب نافيةً
فيسقط الاستفهام كلُّه، فيجيب «فهمت».

وما بُني ليس سُلَّم قيمٍ ولا معجمَ أضداد: يُقارَن هيكلُ صفة التفضيل بالصفة
**المحفوظة** لكلا الطرفين. فشرطُ المفاضلة أن يكون قد عُلِّم صفةَ الاثنين —
ومَن يعرف أن الثلج بارد ولا يعرف شيئاً عن الخبنتر لا يفاضل بينهما.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.core.ownership import OWNERSHIP, type_fits
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.lobes.parietal import Parietal
from zubair.brain.lobes.syntax import Syntax, skeleton_of

SEEDS = (0x5EED, 0x1379, 0x2B17)


# ————— الهيكل: به تُعرَف صيغةُ التفضيل بصفتها —————


@pytest.mark.parametrize(
    ("superlative", "adjective"),
    [("اكبر", "كبير"), ("اسرع", "سريع"), ("ابرد", "بارد"), ("اصغر", "صغيره")],
)
def test_هيكل_التفضيل_يطابق_هيكل_صفته(superlative: str, adjective: str) -> None:
    assert skeleton_of(superlative) == skeleton_of(adjective), (
        f"«{superlative}» و«{adjective}» من هيكلٍ واحد"
    )


def test_ولا_يطابق_هيكلَ_غيرها() -> None:
    assert skeleton_of("اكبر") != skeleton_of("صغير")
    assert skeleton_of("اسرع") != skeleton_of("بطيء")


# ————— النحو: «ولا» عاطفةٌ في السؤال لا نافية —————


@pytest.mark.parametrize(
    ("ask", "sides"),
    [
        ("مين أكبر، الفيل ولا القطة؟", ("الفيل", "القطه")),
        ("أيهما أسرع الزقفوط أم المرنجل؟", ("الزقفوط", "المرنجل")),
        ("مين أبرد، الثلج او الخبنتر؟", ("الثلج", "الخبنتر")),
    ],
)
def test_يستخرج_طرفي_المفاضلة(ask: str, sides: tuple[str, str]) -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x21))
    found = syntax.comparison(lexicon.perceive(ask, True))
    assert found is not None, f"«{ask}» سؤالُ مفاضلة"
    assert found[1] == sides, f"طرفاها {sides} لا {found[1]}"


def test_والطلبُ_يُقرأ_اختياراً_ولو_كانت_الأداة_مين() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x22))
    percept = lexicon.perceive("مين أكبر، الفيل ولا القطة؟", True)
    parse = syntax.parse(percept)
    assert parse.asks is not None, "«ولا» عاطفةٌ هنا فلا تُسقط الاستفهام"
    assert syntax.request(percept, parse) == "اختيار", "والبنيةُ أدلّ من الأداة"


@pytest.mark.parametrize(
    "sentence",
    [
        "القطة حيوان",  # خبر
        "ما بحب لا هاد ولا هاد",  # «ولا» نافيةٌ بلا تفضيل
        "شو القطة؟",  # سؤالٌ مفرد
        "الفيل ولا القطة",  # عطفٌ بلا تفضيل
    ],
)
def test_ولا_يقرأ_مفاضلةً_حيث_لا_مفاضلة(sentence: str) -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x23))
    assert syntax.comparison(lexicon.perceive(sentence, True)) is None


# ————— الجُداري: شرطُ المفاضلة أن يعرف صفةَ الطرفين —————


def test_يفاضل_بما_عُلِّم_من_صفات() -> None:
    parietal = Parietal()
    parietal.learn_fact("فيل", "كبير", 1, "أبوه", "صفة")
    parietal.learn_fact("قطه", "صغيره", 2, "أبوه", "صفة")

    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "قطه")) == "فيل"
    assert parietal.compare(skeleton_of("اصغر"), ("فيل", "قطه")) == "قطه"


def test_ولا_يفاضل_على_ما_لم_يُعلَّم_صفتَه() -> None:
    # وهذا حارسُ الباب كلِّه: مَن يعرف صفةَ طرفٍ واحد **لا يعرف أيّهما أكثر**،
    # ولو بدا أن الطرف المعروف وحده يطابق. والمقارنة على مجهولٍ تخمينٌ لا حكم.
    parietal = Parietal()
    parietal.learn_fact("ثلج", "بارد", 1, "أبوه", "صفة")
    parietal.learn_fact("خبنتر", "طعام", 2, "أبوه", "جنس")

    assert parietal.compare(skeleton_of("ابرد"), ("ثلج", "خبنتر")) is None


def test_ولا_يفاضل_حين_يطابق_الطرفان() -> None:
    parietal = Parietal()
    parietal.learn_fact("فيل", "كبير", 1, "أبوه", "صفة")
    parietal.learn_fact("جمل", "كبير", 2, "أبوه", "صفة")
    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "جمل")) is None, "تساويا فلا ترجيح"


# ————— المفاضلة بالعدد: مسارٌ ثانٍ لا بديل —————


def test_يفاضل_بالعدد_حين_لا_صفةَ_محفوظة() -> None:
    parietal = Parietal()
    parietal.learn_fact("فيل", "10", 1, "أبوه", "عدد")
    parietal.learn_fact("قطه", "3", 2, "أبوه", "عدد")

    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "قطه")) == "فيل"
    assert parietal.compare(skeleton_of("اصغر"), ("فيل", "قطه")) == "قطه"
    assert parietal.compare(skeleton_of("اكثر"), ("فيل", "قطه")) == "فيل"
    assert parietal.compare(skeleton_of("اقل"), ("فيل", "قطه")) == "قطه"


def test_صفةٌ_صريحة_تسبق_العدد_لا_تُلغى_به() -> None:
    """من علّم صفةً صريحة يبقى قولُه هو الحاكم، ولو عرف زبير عدداً مخالفاً
    الاتجاه — العددُ مسارٌ ثانٍ لا يُنازِع صفةً محسومة.
    """
    parietal = Parietal()
    parietal.learn_fact("فيل", "كبير", 1, "أبوه", "صفة")
    parietal.learn_fact("قطه", "صغيره", 2, "أبوه", "صفة")
    parietal.learn_fact("فيل", "3", 1, "أبوه", "عدد")
    parietal.learn_fact("قطه", "10", 2, "أبوه", "عدد")

    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "قطه")) == "فيل", (
        "الصفة المحفوظة تحسم، لا العدد المخالف لها"
    )


def test_ولا_يفاضل_بالعدد_على_ما_لم_يُعلَّم_عدده() -> None:
    parietal = Parietal()
    parietal.learn_fact("فيل", "10", 1, "أبوه", "عدد")
    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "قطه")) is None


def test_ولا_يفاضل_بالعدد_حين_يتساويان() -> None:
    parietal = Parietal()
    parietal.learn_fact("فيل", "5", 1, "أبوه", "عدد")
    parietal.learn_fact("قطه", "5", 2, "أبوه", "عدد")
    assert parietal.compare(skeleton_of("اكبر"), ("فيل", "قطه")) is None, "تساويا فلا ترجيح"


def test_ولا_يفاضل_بالعدد_على_صفةٍ_لا_تعني_كماً() -> None:
    """«أبرد» ليست في القائمة المحصورة لقطبية الأعداد — الحرارة ليست عدّاً،
    فلا يُقحَم العددُ فيما لا يعنيه.
    """
    parietal = Parietal()
    parietal.learn_fact("ثلج", "1", 1, "أبوه", "عدد")
    parietal.learn_fact("خبنتر", "5", 2, "أبوه", "عدد")
    assert parietal.compare(skeleton_of("ابرد"), ("ثلج", "خبنتر")) is None


def test_وللاختيار_صفٌّ_في_الجدول_بمالكٍ_واحد() -> None:
    row = next(r for r in OWNERSHIP if r.request == "اختيار")
    assert row.owner == "parietal"
    assert row.owner not in row.evidence, "لا يكون مالكاً وشاهداً معاً"
    assert type_fits("اختيار", "اختيار")
    assert not type_fits("اختيار", "جنس"), "ويردّ جنساً في وجه سؤال مفاضلة"


# ————— في الدماغ كاملاً —————


@pytest.mark.parametrize(
    ("lessons", "ask", "expected"),
    [
        (("الفيل كبير", "القطة صغيرة"), "مين أكبر، الفيل ولا القطة؟", "الفيل"),
        (("الفيل كبير", "القطة صغيرة"), "مين أصغر، الفيل ولا القطة؟", "القطة"),
        (("الزقفوط سريع", "المرنجل بطيء"), "مين أسرع، الزقفوط ولا المرنجل؟", "الزقفوط"),
    ],
)
async def test_يفاضل_بين_ما_علّمتَه(
    lessons: tuple[str, ...], ask: str, expected: str
) -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        for lesson in lessons:
            await zubair.hear(lesson)
        out = await zubair.hear(ask)
        assert expected in out.text, f"[{seed:#x}] «{ask}» ← «{out.text}»"
        assert out.kind == "answer", f"يجزم به: «{out.text}»"


async def test_يفاضل_بالعدد_حين_لا_صفةَ_علّمَها() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear("الفيل عشره")
        await zubair.hear("القطة ثلاثه")
        out = await zubair.hear("مين أكبر، الفيل ولا القطة؟")
        assert "الفيل" in out.text, f"[{seed:#x}] «{out.text}»"
        assert out.kind == "answer", f"يجزم به: «{out.text}»"


async def test_ويمتنع_حين_لا_يعرف_صفةَ_أحدهما() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear("الخبنتر طعام")
        out = await zubair.hear("مين أبرد، الثلج ولا الخبنتر؟")
        assert out.kind == "admission", f"يُقرّ بعجزه عن المفاضلة: «{out.text}»"
        assert "خبنتر" not in out.text, f"ولا يرجّح أحدهما: «{out.text}»"
