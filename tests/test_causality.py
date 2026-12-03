"""————— اختبار السببية: أول ما بُني في الطور الثاني —————

كان «ليش» صفّاً بلا مالك في جدول الملكية: يُقرّ بجهله دائماً وهو صادق، لأنه لم
يكن له موضعٌ يحفظ فيه سبباً. ففُتحت له خزانة.

وأخطر ما في هذا التوسيع ليس أن يعجز، بل **أن يخترع سبباً لم يُقَل له**. فأكثر
ما يُختبر هنا هو الحدّ: أنه لا يُخرج إلا ما عُلِّمه بأداةٍ صريحة، وأن الفراغ
يبقى فراغاً فيما سواه — وهو أكثر الأسباب.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.core.ownership import OWNERSHIP, type_fits, void_is_final
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.lobes.parietal import RELATION_KINDS, Parietal
from zubair.brain.lobes.syntax import Syntax

SEEDS = (0x5EED, 0x1379, 0x2B17)


# ————— فصلُ جملة السبب: في النحو وحده —————


@pytest.mark.parametrize(
    ("sentence", "cause"),
    [
        ("الثلج بارد لأنه جامد", "جامد"),
        ("الفسطاق ضخم لأنه بياكل كتير", "بياكل"),
        ("المرنجل بيلمع لأنه معدن", "معدن"),
        ("القطة بتنام عشان تعبانة", "تعبانه"),
        ("الولد زعلان بسبب المدرسة", "مدرسه"),
    ],
)
def test_يفصل_جملة_السبب_بأداتها(sentence: str, cause: str) -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x11))
    found = syntax.cause(lexicon.perceive(sentence, True))
    assert found is not None, f"«{sentence}» فيها أداةُ سبب"
    assert found[1] == cause, f"سببُها «{cause}» لا «{found[1]}»"


@pytest.mark.parametrize(
    "sentence",
    [
        "القطة حيوان",  # خبرٌ بلا سبب
        "شو الثلج؟",  # سؤال
        "الثلج بارد",  # صفةٌ بلا تعليل
        "مرحبا",  # تحية
        "",  # فراغ
    ],
)
def test_ولا_يشتقّ_سبباً_من_جملةٍ_لا_أداةَ_فيها(sentence: str) -> None:
    # وهذا أهمّ من الاستخراج نفسه: سببٌ مُشتَقٌّ من ترتيبِ جملتين هو التخريف
    # بعينه — «القطة حيوان» ثم «القطة بتنام» لا تعني أن نومها بسبب حيوانيتها.
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x12))
    assert syntax.cause(lexicon.perceive(sentence, True)) is None


# ————— الخزانة والجدول —————


def test_للسبب_خزانةٌ_عند_الجُداري_وصفٌّ_في_الجدول() -> None:
    syntax = Syntax()
    assert "سبب" in RELATION_KINDS, "علاقةٌ يعرفها الجُداري"
    assert syntax.store_for("سبب") == "سبب", "وطلبٌ يُبحث فيها"
    # والفراغُ يبقى نهائياً: أن تُفتَح خزانةٌ لا يعني أن يملأها غيرُ مالكها حين
    # تخلو. فالسببُ الذي لم يُقَل يبقى «ما بعرف ليش»، ولا يُسدّ بجنسٍ ولا بصفة.
    assert void_is_final("سبب"), "وفراغُه نهائيٌّ كما كان: لا يملؤه فصٌّ آخر"

    row = next(r for r in OWNERSHIP if r.request == "سبب")
    assert row.owner == "parietal", "ومالكه الجُداري"
    assert row.owner not in row.evidence, "ولا يكون مالكاً وشاهداً معاً"
    assert type_fits("سبب", "سبب"), "وقانون النوع يقبل جوابَ سببٍ لطلب سبب"
    assert not type_fits("سبب", "جنس"), "ويردّ جنساً في وجه سؤالٍ عن سبب"


def test_والسبب_خزانةٌ_مستقلّة_لا_تُزاحم_الصفة() -> None:
    parietal = Parietal()
    parietal.learn_fact("ثلج", "بارد", 1, "أبوه", "صفة")
    parietal.learn_fact("ثلج", "جامد", 2, "أبوه", "سبب")

    adjective = parietal.lookup("ثلج", "صفة")
    cause = parietal.lookup("ثلج", "سبب")
    assert adjective is not None and adjective.object == "بارد", "الصفة باقية"
    assert cause is not None and cause.object == "جامد", "والسبب معها لا مكانها"


# ————— في الدماغ كاملاً —————


@pytest.mark.parametrize(
    ("lesson", "ask", "expected"),
    [
        ("الثلج بارد لأنه جامد", "ليش الثلج بارد؟", "جامد"),
        ("الفسطاق ضخم لأنه بياكل كتير", "ليش الفسطاق ضخم؟", "بياكل"),
        ("المرنجل بيلمع لأنه معدن", "ليش المرنجل بيلمع؟", "معدن"),
    ],
)
async def test_يُخرج_السبب_الذي_عُلِّمه(lesson: str, ask: str, expected: str) -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear(lesson)
        out = await zubair.hear(ask)
        assert expected in out.text, f"[{seed:#x}] «{ask}» ← «{out.text}»"
        assert out.kind == "answer", f"يجزم به لا يُقرّ بجهله: «{out.text}»"


async def test_ولا_يخترع_سبباً_لم_يُقَل_له() -> None:
    # وهذا حارسُ التوسيع كلِّه: خزانةٌ تُملأ بما لم يُقَل أسوأ من خزانةٍ فارغة.
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear("الخبنتر حلو")
        out = await zubair.hear("ليش الخبنتر حلو؟")
        assert "لأن" not in out.text, f"اخترع سبباً: «{out.text}»"
        # إقرارٌ أو سؤالٌ عن معنى الكلمة المجهولة («شو يعني الخبنتر؟») — وكلاهما صدق ولا اختراعَ فيهما (القاعدةُ الوحيدة هنا ألّا يُختلَق
        # سبب: السطرُ الذي قبله). وكان الحدُّ «إقرارٌ فقط» فانقلبت بذرةٌ واحدة (0x1379) إلى السؤال حين زاد الميراثُ فجوتين (٧٨ ← ٨٠،
        # جوعٌ ٠٫٧٩٦ ← ٠٫٨٠٠) — حدٌّ حرفيٌّ على قرارٍ متعلَّم، وقد أقرّ الاختبارُ التالي في الملف نفسه أن «كلاهما صدق».
        assert out.kind in ("admission", "question"), f"يُقرّ بجهل السبب أو يسأل عن الكلمة: «{out.text}»"


async def test_والسبب_لا_يُقال_في_وجه_سؤالٍ_عن_جنس() -> None:
    # قانون النوع: خزانةٌ جديدة تعني بابَ تسرّبٍ جديداً إن لم تُحرَس
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear("المرنجل أداة")
        await zubair.hear("المرنجل بيلمع لأنه معدن")
        out = await zubair.hear("شو المرنجل؟")
        assert "أداة" in out.text or "اداه" in out.text, f"«{out.text}»"
        assert "معدن" not in out.text, f"سرّب السبب جواباً عن الجنس: «{out.text}»"


async def test_وإن_أقرّ_بجهل_السبب_أقرّ_بلسانه() -> None:
    """سؤالٌ عن سببٍ لم يُقَل: إمّا يُقرّ، وإمّا يسأل — وكلاهما صدق.

    ولا يُفرَض عليه أحدهما: امتحانُ القاعدة («البحر دايماً واسع؟») جوابٌ صادق
    كالإقرار. والذي يُفرَض هو الحدّ: ألّا يخترع سبباً بحال.
    """
    for seed in SEEDS:
        for ask in ("ليش البحر واسع؟", "ليش الثلج بارد؟"):
            zubair = await newborn(seed, heritage=True)
            out = await zubair.hear(ask)
            assert "لأن" not in out.text, f"اخترع سبباً: «{out.text}»"
            if out.kind == "admission":
                # وبالفصحى — أساسُه — يُقرّ بـ«السبب» (`void_answer`)، وبالشامية بـ«ليش»
                assert "ليش" in out.text or "السبب" in out.text, f"يُقرّ بلسان «ليش»: «{out.text}»"
