"""————— حراسةُ ما بُني في الطور الثاني: الرأي والجلسة والقاعدة —————

ثلاثةُ أبوابٍ فُتحت، وثلاثةُ أبوابٍ تُحرَس. والحراسة هنا في اتّجاهٍ واحد: أن
**لا يُملأ الباب بما لم يُقَل**. فقدرةٌ تُضاف بلا حارس هي بابُ هلوسةٍ جديد.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.core.ownership import OWNERSHIP, void_answer
from zubair.brain.core.review import Claim, rank_of
from zubair.brain.core.types import Fact, Feedback
from zubair.brain.lobes.parietal import RULE_WITNESSES, Parietal

SEEDS = (0x5EED, 0x1379, 0x2B17)


def _fact(subject: str, obj: str, taught_by: str = "أبوه") -> Fact:
    return Fact(subject=subject, object=obj, confidence=0.6, taught_by=taught_by, last_seen_tick=1)


# ————— الرأي —————


async def test_رأيُه_ما_يعرفه_عن_الشيء() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        out = await zubair.hear("شو رأيك بالتفاحة؟")
        assert out.kind == "answer", f"له فيها قولٌ: «{out.text}»"
        assert "فاكهة" in out.text or "فاكهه" in out.text, f"«{out.text}»"


async def test_ولا_رأيَ_له_فيما_لا_يعرفه() -> None:
    # وهذا حارسُ الباب: رأيٌ في مجهولٍ هو أصفى صور الاختلاق — لا يكذب في
    # حقيقةٍ بل في نفسه.
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        out = await zubair.hear("شو رأيك بالدرنبوش؟")
        assert out.kind == "admission", f"يُقرّ بأنه لا يعرفه: «{out.text}»"
        for hype in ("حلو", "منيح", "بحبه", "عاجبني"):
            assert hype not in out.text, f"ادّعى هوىً في مجهول: «{out.text}»"


async def test_ولا_يدّعي_ميلاً_لم_ينشأ_عن_تجربة() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("شو رأيك بالتفاحة؟")
    assert "عاجبني" not in out.text, f"وليدٌ لم يُمدَح بعد لا هوى له: «{out.text}»"


async def test_والميلُ_ينشأ_بعد_تجربةٍ_متكرّرة_ولا_يُقال_بعبارة() -> None:
    """كان يُلحق «عاجبني» بالرأي حين يبلغ وسمُ اللوزة عتبة — حُذف (مبدأ «لا تمثيل»، 2026-10-18). والوسمُ نفسُه يتعلّم من المدح."""
    zubair = await newborn(0x5EED, heritage=True)
    before = await zubair.hear("شو رأيك بالتفاحة؟")
    for _ in range(6):
        await zubair.hear("شو التفاحة؟")
        await zubair.judge(Feedback(verdict="praise"))
    out = await zubair.hear("شو رأيك بالتفاحة؟")
    assert "عاجبني" not in out.text and "فاكهة" in out.text, f"رأيُه ما يعرفه عنها: «{out.text}»"
    assert out.text == before.text or out.text.endswith("التفاحة فاكهة"), out.text


# ————— الجلسة —————


async def test_يذكر_ما_جرى_في_الجلسة() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        await zubair.hear("الزقفوط نبات")
        await zubair.hear("المرنجل أداة")
        out = await zubair.hear("شو تعلّمت اليوم؟")
        assert out.kind == "answer", f"«{out.text}»"
        assert "مرنجل" in out.text or "زقفوط" in out.text, f"«{out.text}»"


async def test_ولا_يزعم_جلسةً_لم_تجرِ() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        out = await zubair.hear("شو تعلّمت اليوم؟")
        assert out.kind == "admission", f"«{out.text}»"
        assert out.text in (void_answer("جلسة"), void_answer("جلسة", shami=False)), f"يُقرّ بلسان الطلب: «{out.text}»"


async def test_والجلسة_تُطوى_بالنوم() -> None:
    # «شو تعلّمت اليوم؟» تطلب اليوم لا العمر. وعمرُه كلُّه في الحُصين لا هنا.
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("الزقفوط نبات")
    await zubair.sleep(2)
    out = await zubair.hear("شو تعلّمت اليوم؟")
    assert out.kind == "admission", f"ما بعد النوم يومٌ آخر: «{out.text}»"


async def test_ولا_يُحسَب_الموروث_من_جلسته() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("شو تعلّمت اليوم؟")
    assert "تفاح" not in out.text and "قط" not in out.text, (
        f"الموروثُ ليس ممّا جرى اليوم: «{out.text}»"
    )


# ————— القاعدة المستقرأة —————


def test_تقوم_القاعدة_بثلاثة_شواهد_متّفقة() -> None:
    parietal = Parietal()
    for subject in ("زمهروش", "خنفروش", "دلنفروش"):
        parietal.learn_fact(subject, "نبات", 1, "أبوه")

    ruled = parietal.induce("شفنتروش")
    assert ruled is not None, "لاحقةٌ يشترك فيها ثلاثة"
    assert ruled.fact.object == "نبات"
    assert "قاعدة" in ruled.fact.taught_by, "ويُفصح أنها قاعدة لا درس"


def test_ولا_تقوم_بشاهدين() -> None:
    parietal = Parietal()
    for subject in ("زمهروش", "خنفروش"):
        parietal.learn_fact(subject, "نبات", 1, "أبوه")
    assert parietal.induce("شفنتروش") is None, f"شاهدان دون {RULE_WITNESSES}: مصادفةٌ لا نمط"


def test_ويُسقطها_شاهدٌ_واحدٌ_يخالف_في_اللاحقة_نفسها() -> None:
    # وهذا حارسُها الأهمّ: بلا شرط الاتّفاق تقوم قاعدةٌ على «ـة» في لغةٍ نصفُ
    # أسمائها ينتهي بها، فيصير كلُّ مؤنّثٍ مجهولٍ نباتاً.
    parietal = Parietal()
    for subject in ("زمهروش", "خنفروش", "دلنفروش"):
        parietal.learn_fact(subject, "نبات", 1, "أبوه")
    parietal.learn_fact("زهروش", "حيوان", 2, "أبوه")
    assert parietal.induce("شفنتروش") is None, "شاهدٌ خالف في «روش» فسقطت القاعدة"


def test_وحدٌّ_يُسجَّل_مخالفٌ_في_لاحقةٍ_أعمّ_لا_يُسقط_الأخصّ() -> None:
    """«برطوش» حيوانٌ ولا يُسقط قاعدة «ـروش».

    وهذا سلوكٌ مقصود لا سهو: «روش» و«طوش» علامتان مختلفتان، والأخصّ أدلّ من
    الأعمّ. لكنّه **حدٌّ يُقال**: من ضاق عليه الشاهد المخالف يستطيع أن ينجو
    منه بلاحقةٍ أطول، وتلك هي مزلقةُ الاستقراء المعروفة.

    ويكفي أن يُحرَس اليوم بأمرين: أطولُ لاحقةٍ أربعةُ أحرف، وثلاثةُ شواهد
    مطلوبة. فلا يُبنى نمطٌ على كلمةٍ بعينها.
    """
    parietal = Parietal()
    for subject in ("زمهروش", "خنفروش", "دلنفروش"):
        parietal.learn_fact(subject, "نبات", 1, "أبوه")
    parietal.learn_fact("برطوش", "حيوان", 2, "أبوه")

    ruled = parietal.induce("شفنتروش")
    assert ruled is not None and ruled.fact.object == "نبات", "قاعدةُ «ـروش» قائمة"
    assert parietal.induce("برنطوش") is None, "ولا تُطبَّق على «ـطوش»"


def test_ولا_تُطبَّق_على_ما_لا_يحمل_العلامة() -> None:
    parietal = Parietal()
    for subject in ("زمهروش", "خنفروش", "دلنفروش"):
        parietal.learn_fact(subject, "نبات", 1, "أبوه")
    assert parietal.induce("دلنبير") is None, "لا يحمل اللاحقة فلا قاعدة عليه"


def test_والقاعدة_تبلغ_راجحاً_ولا_تبلغ_يقيناً() -> None:
    """استقراءٌ من جمعٍ متّفق، أو تضمينٌ دلاليّ بثقةٍ مقيسة، بيّنتان تُقالان
    ظنّاً — لا صمتاً ولا جزماً.

    وهذا موضعُ التمييز كلِّه بين مصادر التعميم الثلاثة: الشبه الثنائي بالحروف
    «ضعيف» بحقّ (قِيس فعلاً على جهازٍ حقيقي 2026-09-18: «الهر» يشبه «ظهر»
    حروفاً فقط فيُخرج «وقت» — تخريفٌ لا يجوز أن يُقال جزماً ولا حتى ظنّاً بلا
    تمييز)، والاستقراءُ والتضمينُ الدلاليّ كلاهما «راجح». ولو بلغا يقيناً
    لقالهما جزماً فلا يسمع الأب أنهما ظنٌّ فلا يصحّح.
    """
    base = {"dispute": "لا نزاع", "seen": False, "read": False}
    likeness = Claim(fact=_fact("س", "ص"), generalized=True, induced=False, **base)  # type: ignore[arg-type]
    ruled = Claim(fact=_fact("س", "ص"), generalized=True, induced=True, **base)  # type: ignore[arg-type]
    meant = Claim(
        fact=_fact("س", "ص"), generalized=True, semantic=True, **base
    )  # type: ignore[arg-type]

    assert rank_of(likeness) == "ضعيف", "الشبه الثنائي ظنٌّ ضعيف"
    assert rank_of(ruled) == "راجح", "والاستقراء بيّنةٌ تُقال ظنّاً"
    assert rank_of(meant) == "راجح", "والتضمين الدلاليّ بيّنةٌ تُقال ظنّاً كذلك"


@pytest.mark.parametrize("request_kind", ["رأي", "جلسة"])
def test_ولكل_بابٍ_جديدٍ_صفٌّ_بمالكٍ_واحد(request_kind: str) -> None:
    row = next(r for r in OWNERSHIP if r.request == request_kind)
    assert row.owner is not None, f"«{request_kind}» صار له مالك"
    assert row.owner not in row.evidence, "ولا يكون مالكاً وشاهداً معاً"
    assert row.void_ar.strip(), "وله عبارةُ فراغٍ بلسانه"
