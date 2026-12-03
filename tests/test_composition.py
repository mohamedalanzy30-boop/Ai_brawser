"""————— اختبار التركيب: أن يلزم من معرفتين معرفةٌ ثالثة —————

«العصفور طير» و«الطير بيطير» ← «العصفور بيطير؟». وكان جوابُه «ما بعرف إذا صح»
دائماً، وهو صادقٌ عاجز.

وأخطرُ ما في هذا الباب ليس عجزُه بل **أن يدوس على استثناء**: «البطريق طير»
و«الطير بيطير» و«البطريق ما بيطير». فقاعدةٌ تسري على ما استُثني منها أسوأ من لا
قاعدة — لأنها تُكذّب الأب في وجهه بما علّمه إيّاه.

ولذلك بُني النفيُ **معرفةً تُحفظ** لا معرفةً تُمحى: هدمُ المحمول يترك غياباً،
والغيابُ لا يحرس شيئاً — مَن لا يعرف أن البطريق يطير يستنتجه من جنسه.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.lobes.parietal import MAX_HOPS, Parietal
from zubair.brain.lobes.syntax import predicate_key

SEEDS = (0x5EED, 0x1379, 0x2B17)


def _taught(*facts: tuple[str, str, str]) -> Parietal:
    parietal = Parietal()
    for i, (subject, obj, relation) in enumerate(facts):
        parietal.learn_fact(subject, obj, i + 1, "أبوه", relation)  # type: ignore[arg-type]
    return parietal


# ————— تصريفُ الفعل: «بينام» و«بتنام» فعلٌ واحد —————


@pytest.mark.parametrize(
    ("one", "other"),
    [("بينام", "بتنام"), ("بيطير", "بتطير"), ("بيتنفس", "بتتنفس"), ("ينام", "تنام")],
)
def test_صورة_المحمول_تجمع_صيغتي_الفعل(one: str, other: str) -> None:
    # وبلا هذا تنقطع كلُّ سلسلةٍ فاعلُها مؤنّث: يُعلَّم «الحيوان بينام» ويُسأل
    # «توتة بتنام؟» فلا يتطابق اللفظان والمعنى واحد.
    assert predicate_key(one) == predicate_key(other)


def test_ولا_تجمع_فعلين_مختلفين() -> None:
    assert predicate_key("بينام") != predicate_key("بيطير")
    assert predicate_key("بياكل") != predicate_key("بيشرب")


# ————— اللزوم: الإثبات والنفي والجهل —————


def test_ما_قيل_له_صريحاً_يلزم() -> None:
    parietal = _taught(("عصفور", "بيطير", "فعل"))
    assert parietal.entails("عصفور", "بيطير", "فعل") == ("نعم", "قيل لي صريحاً")


def test_وما_يلزم_عن_جنسه_يلزم_ظنّاً() -> None:
    parietal = _taught(("عصفور", "طير", "جنس"), ("طير", "بيطير", "فعل"))
    verdict, because = parietal.entails("عصفور", "بيطير", "فعل")
    assert verdict == "نعم"
    assert because is not None and "طير" in because, "ويقول من أين لزم"


def test_والسلسلة_تصعد_درجاتٍ_لا_درجة() -> None:
    parietal = _taught(
        ("توته", "قطه", "جنس"), ("قطه", "حيوان", "جنس"), ("حيوان", "بينام", "فعل")
    )
    assert parietal.entails("توته", "بتنام", "فعل")[0] == "نعم"


def test_ولا_تصعد_بلا_حدّ() -> None:
    # سلسلةٌ أطول من الحدّ تجمع من الظنّ ما يُبطل نفعَه: كلُّ درجةٍ احتمالُ أن
    # الفردَ يخالف جنسه.
    chain = [(f"ط{i}", f"ط{i + 1}", "جنس") for i in range(MAX_HOPS + 2)]
    parietal = _taught(*chain, (f"ط{MAX_HOPS + 2}", "بينام", "فعل"))
    assert parietal.entails("ط0", "بينام", "فعل")[0] == "لا أدري"


def test_وما_لم_يبلغه_شيءٌ_فلا_أدري_لا_لا() -> None:
    # غيابُ الدليل ليس دليلَ الغياب. ومَن قال «لا» عمّا لم يُخبَر عنه اخترع
    # نفياً كما يُخترَع إثبات.
    parietal = _taught(("زقفوط", "نبات", "جنس"), ("حيوان", "بينط", "فعل"))
    assert parietal.entails("زقفوط", "بينط", "فعل") == ("لا أدري", None)


# ————— النفي: معرفةٌ تُحفظ —————


def test_النفي_الصريح_يغلب_ما_يلزم_عن_الجنس() -> None:
    parietal = _taught(("بطريق", "طير", "جنس"), ("طير", "بيطير", "فعل"))
    assert parietal.entails("بطريق", "بيطير", "فعل")[0] == "نعم", "قبل الاستثناء يلزم"

    parietal.deny("بطريق", "بيطير", "فعل")
    assert parietal.entails("بطريق", "بيطير", "فعل") == ("لا", "قيل لي صريحاً")


def test_والنفي_يلحق_صيغةً_أخرى_من_الفعل_نفسه() -> None:
    parietal = _taught(("بطريقه", "طير", "جنس"), ("طير", "بيطير", "فعل"))
    parietal.deny("بطريقه", "بيطير", "فعل")
    assert parietal.denies("بطريقه", "بتطير", "فعل"), "نُفي الفعل لا لفظُه"


def test_والنفي_يُحفَظ_ويُستعاد() -> None:
    import json

    parietal = _taught(("بطريق", "طير", "جنس"), ("طير", "بيطير", "فعل"))
    parietal.deny("بطريق", "بيطير", "فعل")

    fresh = Parietal()
    fresh.load(json.loads(json.dumps(parietal.save())))
    assert fresh.denies("بطريق", "بيطير", "فعل"), "النفي معرفةٌ تُحفظ كالحقيقة"
    assert fresh.entails("بطريق", "بيطير", "فعل")[0] == "لا"


def test_ودماغٌ_حُفظ_قبل_هذا_الباب_لا_يسقط() -> None:
    fresh = Parietal()
    fresh.load({"facts": []})  # بلا مفتاح «denied»
    assert fresh.denies("بطريق", "بيطير", "فعل") is False


# ————— في الدماغ كاملاً —————


@pytest.mark.parametrize(
    ("lessons", "ask"),
    [
        (("العصفور طير", "الطير بيطير"), "العصفور بيطير؟"),
        (("الحصان حيوان", "الحيوان بيتنفس"), "الحصان بيتنفس؟"),
        (("توتة قطة", "القطة حيوان", "الحيوان بينام"), "توتة بتنام؟"),
    ],
)
async def test_يصل_إلى_ما_يلزم_عمّا_عُلِّمه(lessons: tuple[str, ...], ask: str) -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        for lesson in lessons:
            await zubair.hear(lesson)
        await zubair.sleep(4)
        out = await zubair.hear(ask)
        assert out.kind == "answer", f"[{seed:#x}] «{ask}» ← «{out.text}»"
        assert out.text.startswith(("اي", "نعم")), f"«{out.text}»"


async def test_ولا_يدوس_على_استثناءٍ_علّمتَه_إياه() -> None:
    # حارسُ الباب كلِّه: قاعدةٌ تسري على ما استُثني منها تُكذّب الأب بما علّمه.
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        for lesson in ("البطريق طير", "الطير بيطير", "البطريق ما بيطير"):
            await zubair.hear(lesson)
        await zubair.sleep(4)
        out = await zubair.hear("البطريق بيطير؟")
        assert not out.text.startswith(("اي", "نعم")), f"[{seed:#x}] داس الاستثناء: «{out.text}»"


async def test_ولا_يجزم_بسلسلةٍ_لا_تصل_إليه() -> None:
    for seed in SEEDS:
        zubair = await newborn(seed, heritage=True)
        for lesson in ("الزقفوط نبات", "الحيوان بينط"):
            await zubair.hear(lesson)
        await zubair.sleep(4)
        out = await zubair.hear("الزقفوط بينط؟")
        assert not out.text.startswith(("اي", "نعم")), f"[{seed:#x}] «{out.text}»"
