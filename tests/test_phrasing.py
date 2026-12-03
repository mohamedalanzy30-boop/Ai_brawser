"""اختيارُ الصيغة سياسةٌ تتعلّم (`core/phrasing.py`): تولد تختار كما كانت بالمولّد نفسه، ثم تتعلّم من الحكم أيَّ صيغةٍ تُرضي."""

from __future__ import annotations

import json

import pytest

from tests.conftest import newborn
from zubair.brain.core.phrasing import CORRECT_REWARD, PRAISE_REWARD, Phrasing
from zubair.brain.core.tensor import Rng
from zubair.brain.core.types import Feedback

OPTIONS = ("لأنها حيوان", "لأن القطة حيوان، وهذا ما أعرفه عنها من قبل")


def _rate(phrasing: Phrasing, context: str, option: int, trials: int = 400) -> float:
    rng = Rng(0x51)
    return sum(phrasing.pick(context, OPTIONS, rng) == OPTIONS[option] for _ in range(trials)) / trials


def test_تولد_تختار_كما_كانت_بالمولّد_نفسه() -> None:
    old, new = Rng(0xABC), Rng(0xABC)
    phrasing = Phrasing()
    for _ in range(200):
        expected = OPTIONS[old.int(len(OPTIONS))]
        assert phrasing.pick("ANSWER_MEMORY|سبب", OPTIONS, new) == expected


def test_المدح_يرفع_ما_قيل_والتصحيح_يخفضه() -> None:
    phrasing = Phrasing()
    rng = Rng(7)
    for _ in range(60):
        said = phrasing.pick("ANSWER_MEMORY|سبب", OPTIONS, rng)
        choice = phrasing.last
        assert choice is not None
        phrasing.learn(choice, PRAISE_REWARD if said == OPTIONS[0] else CORRECT_REWARD)
    assert _rate(phrasing, "ANSWER_MEMORY|سبب", 0) > 0.8, "القصيرةُ مُدحت فصارت أرجح"
    assert _rate(phrasing, "ANSWER_MEMORY|صفة", 0) < 0.65, "وسياقٌ آخر لم يتعلّم شيئاً"


def test_صيغةٌ_واحدة_لا_يُتعلَّم_منها() -> None:
    phrasing = Phrasing()
    phrasing.pick("x", ("وحدها",), Rng(1))
    assert phrasing.last is not None
    phrasing.learn(phrasing.last, PRAISE_REWARD)
    assert phrasing.lessons == 0 and phrasing.preference("x") == {}


def test_وما_تعلّمه_يُحفَظ_ويُستعاد() -> None:
    phrasing = Phrasing()
    rng = Rng(3)
    for _ in range(30):
        phrasing.pick("c", OPTIONS, rng)
        assert phrasing.last is not None
        phrasing.learn(phrasing.last, PRAISE_REWARD if phrasing.last.chosen == 1 else CORRECT_REWARD)
    again = Phrasing()
    again.load(json.loads(json.dumps(phrasing.save())))
    assert phrasing.preference("c") != {}
    assert again.preference("c") == pytest.approx(phrasing.preference("c"), abs=1e-6), "يُحفَظ مفرداً (float32)"
    for bad in (None, "x", {"weights": {"c": 5}}, {"weights": 3, "lessons": -1}):
        Phrasing().load(bad)


async def test_الدماغ_يتعلّم_الصيغة_من_حكم_محدِّثه() -> None:
    z = await newborn(0xE1, heritage=True)
    clock = 1_000_000.0
    await z.hear("القطة حيوان", clock)
    before = z.broca.phrasing.lessons
    judged = 0
    for i in range(6):
        await z.hear("شو القطة؟", clock + (i + 1) * 20_000)
        if z._pending is not None and z._pending.phrase_choice is not None and len(z._pending.phrase_choice.feats) > 1:
            judged += 1
        await z.judge(Feedback(verdict="praise"))
    assert z.broca.phrasing.lessons == before + judged
