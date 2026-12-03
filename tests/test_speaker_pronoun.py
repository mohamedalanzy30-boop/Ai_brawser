"""ما يقوله الأب عن نفسه أو عن زبير بضمير المتكلم/المخاطَب حالٌ لا حقيقةُ عالم.

أصلُه قياسٌ على دماغٍ حقيقي: «انا تعبان» حفظت `انا ← تعبان` بمصدر «أبوه»، و«وانا مبسوط» حفظت
`وانا ← مبسوط`. وهذه سلسلةٌ أعمّ من «وانا كمان» (`tests/test_additive.py`): بنيةُ الجملة خبرٌ
تامّ (ضمير ← وصف) فتمرّ بوّابةَ التعليم البنيوي، وهي حالٌ عابرة عن **المتكلم** لا معرفةٌ عن
العالم. وسابقتُها في الكود نفسه `reports_feeling` («أنا حزين» لا تُحفَظ معرفةً دائمة).

والاستثناء: التعريفُ بالنفس («أنا باسل») تعليمُ اسمٍ لا حالٌ — يبقى.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair

AT = 1_780_000_000_000.0


def _by_father(child: Zubair) -> set[tuple[str, str]]:
    return {(f.subject, f.object) for f in child.parietal.facts if f.taught_by == "أبوه"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "sentence",
    (
        "انا تعبان", "وانا تعبان", "انا جعان", "انت ذكي", "وانت تعبان", "نحن جاهزون",
        # قِيست كذلك: كلُّها كانت تُحفَظ `انا ← …` حقيقةً مزيّفة عن الضمير
        # و«انا اسمي باسل» خرجت من هنا (2026-10-25): هي تعريفٌ بالاسم كـ«اسمي باسل» — `tests/test_arabic_repairs.py`
        "انا باسل", "انا بحب القطط",
    ),
)
async def test_حالُ_المتكلم_أو_المخاطَب_لا_تُحفَظ_حقيقةً(sentence: str) -> None:
    child = await newborn(heritage=True)
    before = _by_father(child)
    await child.hear(sentence, AT)
    added = _by_father(child) - before
    assert not added, f"«{sentence}» حُفظ منها: {sorted(added)}"


@pytest.mark.asyncio
async def test_التعريف_بالنفس_بالصيغ_المدعومة_يبقى_يعمل() -> None:
    """الاستثناء: «اسمي باسل» ليست ضميراً موضوعاً، فتبقى تعليمَ اسمٍ ويُجاب سؤالُه.
    و«أنا باسل أبوك» تعريفٌ (`_introduction`) وحارسُها `tests/test_names.py`."""
    child = await newborn(heritage=True)
    await child.hear("اسمي باسل", AT)
    answer = await child.hear("شو اسمي؟", AT + 20_000)
    assert "باسل" in answer.text, answer.text


@pytest.mark.asyncio
async def test_الضابط_جملةُ_تعليم_عن_العالم_لا_تتأثر() -> None:
    child = await newborn(heritage=True)
    before = _by_father(child)
    await child.hear("القطة تعبانة", AT)
    assert ("قطه", "تعبانه") in _by_father(child) - before
