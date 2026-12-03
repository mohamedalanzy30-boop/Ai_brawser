"""تصنيفُ الكلمة شبكاتٌ تتعلّم (`core/word_net.py`): تولد تحسب السلاسلَ القديمة، ثم تتعلّم ممّا يسمع.

والسلاسلُ القديمة (`_part_of_speech` و`_gender_of` و`_number_of` قبل 2026-09-24) منقولةٌ هنا مواصفةً تُقاس عليها
الشبكاتُ الثلاث على **كلِّ** تركيبٍ لإشاراتها. ثم يُحرَس التعلّمُ: الجنسُ من المطابقة، والعددُ من العدّ، والقسمُ من
الدرس — وأن شاهدين لا يقلبان كلمة وثلاثةً تقلبها، وأن ما يُتعلَّم عن كلمةٍ لا يمسّ غيرها، وأنه يُحفَظ.
"""

from __future__ import annotations

import itertools
import json

import numpy as np
import pytest

from tests.conftest import newborn
from zubair.brain.core.word_net import (
    GENDER_OUTPUTS,
    GENDER_SIGNALS,
    NUMBER_OUTPUTS,
    NUMBER_SIGNALS,
    POS_OUTPUTS,
    POS_SIGNALS,
    WordNets,
)
from zubair.brain.lobes.syntax import Syntax

# ————— المواصفة: السلاسلُ القديمة بإشاراتها —————


def _old_pos(s: dict[str, bool]) -> str:
    if s["تعريف"] or s["اسم_معروف"]:
        return "اسم"
    if s["فعل_معروف"]:
        return "فعل"
    if s["صفة_معروفة"] or s["لفظ_عدد"] or s["تاء_مربوطة"] or s["جمع_سالم"] or s["ميم_تاء"]:
        return "اسم"
    if s["مضارع"] or s["مضارع_شامي"] or s["ماض"]:
        return "فعل"
    return "مجهول"


def _old_gender(s: dict[str, bool]) -> str:
    if s["مؤنث_بالاستعمال"] or s["هاء_تأنيث"] or s["لاحقة_تأنيث"] or s["تاء_جمع"]:
        return "مؤنث"
    return "مذكر"


def _old_number(s: dict[str, bool]) -> str:
    if s["جمع_تكسير"]:
        return "جمع"
    if s["مفرد_شبيه"]:
        return "مفرد"
    if s["مثنى"]:
        return "مثنى"
    if s["جمع"] or s["ضمير_جمع"]:
        return "جمع"
    if s["ين_ملتبسة"]:
        return "مجهول"
    return "مفرد"


@pytest.mark.parametrize(
    ("name", "signals", "outputs", "old"),
    [
        ("pos", POS_SIGNALS, POS_OUTPUTS, _old_pos),
        ("gender", GENDER_SIGNALS, GENDER_OUTPUTS, _old_gender),
        ("number", NUMBER_SIGNALS, NUMBER_OUTPUTS, _old_number),
    ],
)
def test_تولد_تحسب_السلاسل_القديمة_على_كل_تركيب(name: str, signals, outputs, old) -> None:
    net = getattr(WordNets(), name)
    fire, first_layer, out = net.layers()
    k, f, r = len(net.rules), len(signals), len(outputs)
    x = np.array(list(itertools.product((0.0, 1.0), repeat=f)), dtype=np.float32)
    fired = np.maximum(x @ fire.w.reshape(f, k) + fire.b, 0)
    first = np.maximum(fired @ first_layer.w.reshape(k, k) + first_layer.b, 0)
    got = (first @ out.w.reshape(k, r) + out.b).argmax(axis=1)
    assert np.all(first.sum(axis=1) == 1), "تطلق قاعدةٌ واحدة لا أكثر"
    for row, choice in zip(x, got, strict=True):
        spec = dict(zip(signals, (bool(v) for v in row), strict=True))
        assert outputs[choice] == old(spec), spec


@pytest.mark.parametrize(
    ("word", "pos", "gender", "number"),
    [
        ("القطه", "اسم", "مؤنث", "مفرد"),  # مطبَّعةً كما تصل من المعجم: التاءُ المربوطة هاء
        ("الولد", "اسم", "مذكر", "مفرد"),
        ("يطير", "فعل", "مجهول", "مفرد"),
        ("معلمات", "اسم", "مؤنث", "جمع"),
        ("ليمون", "اسم", "مذكر", "مفرد"),
        ("بيروح", "فعل", "مجهول", "مفرد"),
    ],
)
def test_والكلماتُ_تُصنَّف_كما_كانت(word: str, pos: str, gender: str, number: str) -> None:
    form = Syntax().classify(word)
    assert (form.pos, form.gender, form.number) == (pos, gender, number), form


def test_شاهدان_لا_يقلبان_كلمة_وثلاثةٌ_متّفقة_تقلبها() -> None:
    syntax = Syntax()
    assert syntax.classify("زقفوط").gender == "مذكر"
    for _ in range(2):
        syntax.learn_word("زقفوط", gender="مؤنث")
    assert syntax.classify("زقفوط").gender == "مذكر", "لحنٌ عابرٌ أو شاهدان لا يُعلّمان"
    syntax.learn_word("زقفوط", gender="مؤنث")
    assert syntax.classify("زقفوط").gender == "مؤنث"
    assert syntax.classify("الزقفوط").gender == "مؤنث", "والجذعُ واحدٌ مع أداة التعريف"


def test_وما_يُتعلَّم_عن_كلمةٍ_لا_يمسّ_غيرها() -> None:
    syntax = Syntax()
    words = ["الولد", "القمر", "الكتاب", "البيت", "القلم", "ليمون", "حصان", "يطير", "قطط", "معلمات"]
    before = {w: syntax.classify(w) for w in words}
    for _ in range(4):
        syntax.learn_word("زقفوط", pos="فعل", gender="مؤنث", number="جمع")
    assert {w: syntax.classify(w) for w in words} == before


def test_وما_تعلّمه_يُحفَظ_ويُستعاد() -> None:
    syntax = Syntax()
    for _ in range(3):
        syntax.learn_word("زقفوط", gender="مؤنث", number="جمع")
    again = Syntax()
    again.load(json.loads(json.dumps(syntax.save(), ensure_ascii=False)))
    form = again.classify("زقفوط")
    assert (form.gender, form.number) == ("مؤنث", "جمع")
    for bad in (None, {"word_nets": 3}, {"word_nets": {"pos": {"signature": 1}}}):
        Syntax().load(bad)


# ————— في الدماغ: من الكلام نفسه —————

CLOCK = 1_000_000.0


async def test_يتعلّم_الجنس_من_المطابقة_فيطابق_بعدها() -> None:
    z = await newborn(0xD1, heritage=True)
    assert z.syntax.classify("الزقفوط").gender == "مذكر"
    t = CLOCK
    notes: list[str] = []
    # ثلاثُ جملٍ مختلفة — والمكرَّرةُ شاهدٌ واحد
    for said in ("الزقفوط كبيرة", "الزقفوط جميلة", "الزقفوط صغيرة"):
        out = await z.hear(said, t)
        notes += [step.note for step in out.trace]
        t += 20_000
    assert z.syntax.classify("الزقفوط").gender == "مؤنث"
    assert any("مؤنّثة" in note for note in notes), notes


async def test_ويتعلّم_العدد_من_العدّ() -> None:
    z = await newborn(0xD2, heritage=True)
    assert z.syntax.classify("زقافيط").number == "مفرد"
    for i, said in enumerate(("عندي خمس زقافيط", "عندي ثلاث زقافيط", "عندي سبع زقافيط")):
        await z.hear(said, CLOCK + i * 20_000)
    assert z.syntax.classify("زقافيط").number == "جمع"


async def test_والمكرَّرُ_والمقدَّرُ_ليسا_شاهدين() -> None:
    """قِيس: «الكلب حيوان» ثم «صغيرة» ثلاثاً فصار الكلبُ مؤنّثاً — المقدَّرُ ليس شاهداً، والمكرَّرُ شاهدٌ واحد."""
    z = await newborn(0xD3, heritage=True)
    await z.hear("الكلب حيوان", CLOCK)
    for i in range(3):
        await z.hear("صغيرة", CLOCK + (i + 1) * 20_000)
    for i in range(3):
        await z.hear("الزقفوط كبيرة", CLOCK + (i + 5) * 20_000)
    assert z.syntax.classify("الكلب").gender == "مذكر"
    assert z.syntax.classify("الزقفوط").gender == "مذكر", "جملةٌ واحدةٌ مكرَّرة شاهدٌ واحد"
