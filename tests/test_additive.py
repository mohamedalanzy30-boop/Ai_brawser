"""«وانا كمان» ليست حقيقة: أدواتُ الإضافة حروفٌ لا طرفٌ في علاقة.

أصلُ هذا الملف رسالةٌ حقيقية على جوال الأب: كتب «وانا كمان» (يعني «وأنا أيضاً») فحفظ زبيرُ
حقيقةً `وانا ← كمان` بمصدر «أبوه». وقِيس أنها ليست حالةً منفردة: «انا كمان» و«وانت كمان» و«وهو
كمان» و«انا برضو» و«وانا ايضا» كلُّها تُحفَظ، بل «القطة كمان حيوان» حفظت `قطه ← كمان` بدل
`قطه ← حيوان` — لأن `_bind_sides` يأخذ أول كلمتَي معنى، و«كمان» لم تكن في قائمة الحروف
المغلقة `PARTICLES` فعُدّت معنىً.

وهذا **لا يُصلح** سلسلةً أعمّ لم تُعالَج: ضميرُ المتكلم موضوعاً («وانا مبسوط»، «انا تعبان»)
يُحفَظ حقيقةً عن «انا». وهو بندٌ مستقلّ.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair

ADDITIVE_SENTENCES = ("وانا كمان", "انا كمان", "وانت كمان", "وهو كمان", "انا برضو", "وانا ايضا")


def _facts(child: Zubair) -> set[tuple[str, str, str]]:
    return {(f.subject, f.object, f.taught_by) for f in child.parietal.facts}


@pytest.mark.asyncio
@pytest.mark.parametrize("sentence", ADDITIVE_SENTENCES)
async def test_أنا_كمان_لا_تُحفَظ_حقيقةً(sentence: str) -> None:
    child = await newborn(heritage=True)
    before = _facts(child)
    await child.hear(sentence, 1_780_000_000_000.0)
    added = _facts(child) - before
    assert not added, f"«{sentence}» حُفظ منها: {sorted(added)}"


@pytest.mark.asyncio
@pytest.mark.parametrize("sentence", ("القطة كمان حيوان", "القطة حيوان كمان", "القطة حيوان وكمان"))
async def test_كمان_داخل_جملة_تعليمٍ_لا_تُغيّر_ما_يُحفَظ(sentence: str) -> None:
    child = await newborn(heritage=True)
    before = _facts(child)
    await child.hear(sentence, 1_780_000_000_000.0)
    added = {(s, o) for s, o, by in _facts(child) - before if by == "أبوه"}
    assert ("قطه", "حيوان") in added, f"«{sentence}» حُفظ منها: {sorted(added)}"
    assert not any(o in ("كمان", "وكمان") for _, o in added), sorted(added)


@pytest.mark.asyncio
async def test_الضابط_جملةُ_التعليم_العادية_تُحفَظ_كما_كانت() -> None:
    child = await newborn(heritage=True)
    before = _facts(child)
    await child.hear("القطة حيوان", 1_780_000_000_000.0)
    added = {(s, o) for s, o, by in _facts(child) - before if by == "أبوه"}
    assert ("قطه", "حيوان") in added, sorted(added)
