"""أعطابُ العربية التي قِيست على مسار التطبيق في 2026-10-25 (بطلب صاحب المشروع: «عربيّته سيئة جداً… كي يمشي شوي»)، كلٌّ بحارسه.

قِيست بـ`/api/say` على وليدٍ بميراثه قبل الإصلاح:
- «انا اسمي باسل» ← «لماذا باسل اسمي؟»، ثم «شو اسمي؟» و«مين انا؟» ← «لا أعرف ما هذا».
"""

from __future__ import annotations

import pytest
from conftest import newborn

AT = 1_700_000_000_000


def _by_father(child) -> set[tuple[str, str]]:
    return {(f.subject, f.object) for f in child.parietal.facts if f.taught_by == "أبوه"}


# ————— اسمُك —————


@pytest.mark.asyncio
async def test_انا_اسمي_باسل_يُحفَظ_اسماً_ويُجاب_عنه() -> None:
    child = await newborn(heritage=True)
    await child.hear("انا اسمي باسل", AT)
    assert ("اسمي", "باسل") in _by_father(child)
    assert not any(s == "انا" for s, _ in _by_father(child)), "لا حقيقةَ عن الضمير"
    for i, question in enumerate(("شو اسمي؟", "مين انا؟")):
        said = (await child.hear(question, AT + 20_000 * (i + 1))).text
        assert "باسل" in said, (question, said)


@pytest.mark.asyncio
@pytest.mark.parametrize("seed", range(12))
async def test_التعريف_بالاسم_يُتلقّى_ولا_يُسأل_عن_لفظه(seed: int) -> None:
    """قبلها: «اسمي باسل» ← سؤالٌ عن «باسل» («باسل تعني ماذا؟») في ٥ بذورٍ من ١٢ — والاسمُ حُفظ."""
    child = await newborn(seed=seed, heritage=True)
    out = await child.hear("اسمي باسل", AT)
    assert out.kind != "question", out.text


@pytest.mark.asyncio
async def test_اسمُك_قبل_أن_يُعلَّمه_يقرّ_بجهله_لا_بجهلٍ_عامّ() -> None:
    child = await newborn(heritage=True)
    said = (await child.hear("شو اسمي؟", AT)).text
    assert "اسمك" in said and "ما هذا" not in said, said


# ————— تصحيحُك لنفسك —————


async def _say(child, text: str, at: int):
    """كما في الحوار: كلامُك قد يكون حكماً على جوابه الأخير، وإلا سُمع."""
    if await child.judge_from_reply(text) is None:
        return await child.hear(text, at)
    return None


@pytest.mark.asyncio
@pytest.mark.parametrize("correction", ["لا الحوت حيوان ثديي", "لا، الحوت حيوان", "غلط، الحوت حيوان"])
async def test_ما_صحّحتَه_بعد_أن_علّمته_يُجاب_بلا_تردّد(correction: str) -> None:
    """قبلها: «الحوت سمكة» ثم «لا الحوت حيوان ثديي» ← «أتوقّع الحوت حيوان» — بقيت «سمكة» بديلاً منازعاً بثقة ٠٫٢٤."""
    child = await newborn(heritage=True)
    await _say(child, "الحوت سمكة", AT)
    await _say(child, correction, AT + 20_000)
    said = (await child.hear("شو الحوت؟", AT + 40_000)).text
    assert "حيوان" in said and "سمك" not in said, said
    assert "أتوقع" not in said.replace("ّ", ""), said


@pytest.mark.asyncio
async def test_قولان_منك_بلا_تصحيح_يبقيان_نزاعاً() -> None:
    """الحارسُ المقابل: ما قلتَه مرّتين بقولين ولم تُكذّب أحدَهما لا يُجزَم فيه (`tim-04…07`)."""
    child = await newborn(heritage=True)
    await child.hear("الخبنتر حيوان", AT)
    await child.hear("الخبنتر نبات", AT + 20_000)
    said = (await child.hear("شو الخبنتر؟", AT + 40_000)).text
    assert not ("حيوان" in said and "نبات" not in said and "أتوقع" not in said.replace("ّ", "")), said


@pytest.mark.asyncio
async def test_إعادةُ_التصحيح_تقوّيه_ولا_تُضعفه() -> None:
    child = await newborn(heritage=True)
    await _say(child, "الحوت سمكة", AT)
    await _say(child, "لا الحوت حيوان ثديي", AT + 20_000)
    first = child.parietal.lookup("الحوت", "جنس").confidence
    await _say(child, "لا الحوت حيوان ثديي", AT + 40_000)
    assert child.parietal.lookup("الحوت", "جنس").confidence > first


# ————— لهجتُك —————


@pytest.mark.asyncio
async def test_يتبع_لهجتك_في_الجواب_الذي_بلغت_به_علاماتُها_العتبة() -> None:
    """قبلها كان الجوابُ لا يرى علامات رسالته: الثالثةُ الشامية تُجاب بالفصحى («لا أعرف ما…») والرابعة بالشامية."""
    child = await newborn(heritage=True)
    await child.hear("شو القطة؟", AT)
    await child.hear("شو الكلب؟", AT + 20_000)
    said = (await child.hear("شو الزقفوط؟", AT + 40_000)).text
    words = said.replace("؟", " ").split()
    assert {"شو", "بعرف"} & set(words) and not {"ماذا", "معنى", "أعرف"} & set(words), said


# ————— مفعولُ الفعل —————


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lesson", "question", "wanted"),
    [
        ("الكلب يحب العظم", "شو بيحب الكلب؟", "العظم"),
        ("الولد يأكل التفاح", "شو بياكل الولد؟", "التفاح"),
        ("القطة تحب الحليب", "شو بتحب القطة؟", "الحليب"),
    ],
)
async def test_يُسأل_عن_مفعول_الفعل_فيُجاب_به(lesson: str, question: str, wanted: str) -> None:
    """قبلها: «الكلب يحب العظم» ثم «شو بيحب الكلب؟» ← «ما بعرف شو هاد» — المفعولُ لا يُحفَظ، والسؤالُ يُقرأ عن «بيحب»."""
    child = await newborn(heritage=True)
    await child.hear(lesson, AT)
    said = (await child.hear(question, AT + 20_000)).text
    assert wanted in said, said


@pytest.mark.asyncio
async def test_الفعلُ_المسؤول_عنه_وحده_يُجاب_لا_كلُّ_فعلٍ_محفوظ() -> None:
    child = await newborn(heritage=True)
    await child.hear("الكلب ينبح", AT)
    said = (await child.hear("شو بيحب الكلب؟", AT + 20_000)).text
    assert "ينبح" not in said, said
    await child.hear("الكلب يحب العظم", AT + 40_000)
    assert "العظم" in (await child.hear("شو بيحب الكلب؟", AT + 60_000)).text


@pytest.mark.asyncio
async def test_الجارُّ_والمجرور_ليس_مفعولاً() -> None:
    child = await newborn(heritage=True)
    await child.hear("الولد بيكتب بالقلم", AT)
    said = (await child.hear("شو بيعمل الولد؟", AT + 20_000)).text
    assert "القلم" not in said, said


# ————— الإضافة: «عاصمة فرنسا» —————


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["شو عاصمة فرنسا؟", "ما هي عاصمة فرنسا؟"])
async def test_المضافُ_والمضافُ_إليه_موضوعٌ_واحد(question: str) -> None:
    """قبلها: «عاصمة فرنسا باريس» حُفظت `عاصمه ← فرنسا`، و«شو عاصمة فرنسا؟» ← «عاصمة فرنسا»."""
    child = await newborn(heritage=True)
    await child.hear("عاصمة فرنسا باريس", AT)
    said = (await child.hear(question, AT + 20_000)).text
    assert "باريس" in said, said


@pytest.mark.asyncio
async def test_عاصمتان_لا_تختلطان() -> None:
    """قبلها: بعد «عاصمة مصر القاهرة» صارت «عاصمة فرنسا باريس» صفةً، و«شو عاصمة فرنسا؟» ← «عاصمة مصر»."""
    child = await newborn(heritage=True)
    await child.hear("عاصمة مصر القاهرة", AT)
    await child.hear("عاصمة فرنسا باريس", AT + 20_000)
    france = (await child.hear("شو عاصمة فرنسا؟", AT + 40_000)).text
    egypt = (await child.hear("شو عاصمة مصر؟", AT + 60_000)).text
    assert "باريس" in france and "القاهرة" not in france, france
    assert "القاهرة" in egypt and "باريس" not in egypt, egypt


@pytest.mark.asyncio
async def test_عاصمةٌ_لم_يُعلَّمها_لا_تُختلَق_ولا_تُعمَّم_من_البلد() -> None:
    child = await newborn(heritage=True)
    await child.hear("عاصمة فرنسا باريس", AT)
    said = (await child.hear("شو عاصمة اسبانيا؟", AT + 20_000)).text
    assert "باريس" not in said and "بلد" not in said, said


@pytest.mark.asyncio
async def test_العَلَمُ_المعرَّف_خبرٌ_والصفةُ_المعرَّفة_نعت() -> None:
    """«عاصمة السعودية الرياض» خبرُها «الرياض» ويُقال بأداته؛ و«عاصمة مصر الجميلة» لا تجعل «الجميلة» عاصمة."""
    child = await newborn(heritage=True)
    await child.hear("عاصمة السعودية الرياض", AT)
    said = (await child.hear("شو عاصمة السعودية؟", AT + 20_000)).text
    assert "الرياض" in said, said
    other = await newborn(heritage=True)
    await other.hear("عاصمة مصر الجميلة", AT)
    assert all(not f.subject.startswith("عاصمه_") for f in other.parietal.facts), [f.subject for f in other.parietal.facts if "عاصم" in f.subject]


@pytest.mark.asyncio
async def test_الجملةُ_الاسمية_بموصوفٍ_معرَّف_لا_تُقرأ_إضافة() -> None:
    """الحارسُ المقابل: «الحوت حيوان ثديي» موضوعُها «الحوت» كما كانت."""
    child = await newborn(heritage=True)
    await child.hear("الحوت حيوان ثديي", AT)
    assert child.parietal.lookup("الحوت", "جنس") is not None
