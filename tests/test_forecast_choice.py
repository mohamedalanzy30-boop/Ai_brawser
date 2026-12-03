"""توقُّعُ ردّك يدخل الاختيار بكسبٍ يولد صفراً (البند ١ من المرحلة ٣، 2026-10-24).

كان المتنبّئ (`lobes/anticipation.py`) يتوقّع ردَّك بعد أن يختار، فيُعرَض ولا يمسّ قراراً. فصار يتخيّل ردَّك على كلّ
مسموحٍ قبل الاختيار، وميزةُ كلٍّ تُضاف إلى قيمة العقد القاعدية بكسبٍ متعلَّم. والاختباراتُ الثلاثة للمبدأ: **الإزالة** (بلا كسبٍ أو بلا
متنبّئٍ متعلِّم لا ميل، والوليدُ كما كان)، و**الاعتماد** (الموقفُ نفسُه بتوقّعٍ معكوس يُعكَس فيه الاختيار)، و**البحث** (لا جملةَ تُقال —
سطرٌ في الأثر وحده، ويحرسه `test_no_acting.py`).
"""

from __future__ import annotations

import json
import math

from tests.conftest import newborn
from zubair.brain.lobes.anticipation import (
    IMPLICIT_RATE,
    LEAN_CAP,
    ReplyForecaster,
    expected_reward,
    features,
)
from zubair.brain.lobes.basal_ganglia import BasalGanglia

CLOCK = 1.7e12
#: سؤالٌ عن لفظٍ مخترع: الاختيارُ فيه مفتوحٌ بين أن يسأل وأن يُقرّ (قِيس على وليدٍ بميراثه: `['ASK_QUESTION', 'ADMIT']`)
OPEN_QUESTION = "شو الكرفنطس؟"
ASK_X = features("ASK_QUESTION", "question", None, False, True)
ADMIT_X = features("ADMIT", "admission", None, False, True)


# ————— المتنبّئ: ميزةٌ مركَّزة وكسبٌ يولد صفراً —————


def test_المتنبّئ_الوليد_لا_ميزةَ_عنده_ولا_كسب() -> None:
    f = ReplyForecaster()
    assert f.advantages({"ASK_QUESTION": ASK_X, "ADMIT": ADMIT_X}) == {}, "أوزانٌ صفرية: الأنواعُ سواء"
    assert f.gain == 0.0 and f.lean(0.7) == 0.0


def _trained(favored: str = "ASK_QUESTION", times: int = 30) -> ReplyForecaster:
    f = ReplyForecaster()
    good, bad = (ASK_X, ADMIT_X) if favored == "ASK_QUESTION" else (ADMIT_X, ASK_X)
    for _ in range(times):
        f.learn(good, "مدح")
        f.learn(bad, "تصحيح")
    return f


def test_الميزةُ_مركَّزة_وتتبع_المكافأةَ_المتوقَّعة() -> None:
    f = _trained()
    adv = f.advantages({"ASK_QUESTION": ASK_X, "ADMIT": ADMIT_X})
    assert adv["ASK_QUESTION"] > 0.5 > -0.5 > adv["ADMIT"], adv
    assert abs(sum(adv.values())) < 1e-9, "مركَّزة: لا ترفع المسموحاتِ كلَّها معاً"
    assert expected_reward(f.forecast(ASK_X)) > expected_reward(f.forecast(ADMIT_X))
    assert f.advantages({"ADMIT": ADMIT_X}) == {}, "ومسموحٌ واحد لا يُفاضَل"


def test_الكسبُ_يكبر_بما_يصدق_ويصغر_بما_يكذب_ولا_ينزل_تحت_الصفر() -> None:
    f = ReplyForecaster()
    for _ in range(200):
        f.learn_gain(0.5, 0.5)  # الميزةُ تتنبّأ بما فات العقد كلِّه
    assert 0.9 < f.gain <= LEAN_CAP, f.gain
    for _ in range(200):
        f.learn_gain(0.5, -0.5)  # والآن تكذب
    assert f.gain == 0.0, "لا يُقلَب توقّعٌ كاذب سلاحاً عكسياً"
    for _ in range(500):
        f.learn_gain(1.0, 3.0)
    assert f.gain == LEAN_CAP, "سقفٌ معلَن"
    assert f.learn_gain(None, 1.0) == f.gain and f.learn_gain(math.nan, 1.0) == f.gain


def test_الكسبُ_يُحفَظ_ودماغٌ_قبله_يُفتح_بكسبٍ_صفر() -> None:
    f = _trained()
    for _ in range(50):
        f.learn_gain(1.0, 1.0)
    again = ReplyForecaster()
    again.load(json.loads(json.dumps(f.save())))
    assert again.gain == f.gain > 0
    old = f.save()
    del old["gain"]
    before = ReplyForecaster()
    before.load(old)
    assert before.gain == 0.0 and before.lesson_count == f.lesson_count


# ————— في الدماغ —————


def _spy_leans() -> tuple[list[dict[str, float]], object]:
    leans: list[dict[str, float]] = []
    select = BasalGanglia.select

    def spy(self, state, allowed, temperature, rng, compute=None, bias=None):
        leans.append({s: bias(s) if bias is not None else 0.0 for s in allowed})
        return select(self, state, allowed, temperature, rng, compute, bias)

    BasalGanglia.select = spy
    return leans, select


async def _answer(forecaster: ReplyForecaster | None, seed: int = 0x91) -> tuple[str, dict[str, float], object]:
    z = await newborn(seed, heritage=True)
    if forecaster is not None:
        z.anticipation.load(forecaster.save())
    leans, select = _spy_leans()
    try:
        await z.hear(OPEN_QUESTION, at=CLOCK)
    finally:
        BasalGanglia.select = select
    assert z._pending is not None and not z._pending.forced, "شرطُ الاختبار: الاختيارُ مفتوح"
    return z._pending.strategy, leans[0], z


async def test_الوليدُ_يختار_كما_كان_والمتنبّئ_المتعلِّم_بلا_كسبٍ_لا_يميل() -> None:
    born, born_leans, _ = await _answer(None)
    learned, learned_leans, z = await _answer(_trained())
    assert born_leans == learned_leans, ("بلا كسبٍ لا ميلَ فوق ميل الهدف", born_leans, learned_leans)
    assert learned == born
    assert z._pending.lean_adv is not None and z._pending.lean_adv != 0, "والميزةُ تُحسَب ليتعلّم منها الكسب"


async def test_الموقفُ_نفسُه_بتوقّعٍ_معكوس_يُعكَس_فيه_الاختيار() -> None:
    chosen = {}
    for favored in ("ASK_QUESTION", "ADMIT"):
        f = _trained(favored)
        for _ in range(100):
            f.learn_gain(1.0, 1.0)
        strategy, leans, _ = await _answer(f)
        other = "ADMIT" if favored == "ASK_QUESTION" else "ASK_QUESTION"
        assert leans[favored] > leans[other], leans
        chosen[favored] = strategy
    assert chosen == {"ASK_QUESTION": "ASK_QUESTION", "ADMIT": "ADMIT"}, chosen


async def test_الكسبُ_يتعلّم_من_حكمك_على_ما_اختاره() -> None:
    _, _, corrected = await _answer(_trained())
    assert corrected._pending.strategy == "ADMIT" and corrected._pending.lean_adv < 0, "توقّع أن يُصحَّح إقرارُه"
    await corrected.judge_from_reply("لا غلط")
    assert corrected.anticipation.gain > 0, "صدق توقّعُه فيما فات العقد: يكبر الكسب"
    _, _, praised = await _answer(_trained())
    await praised.judge_from_reply("أحسنت")
    assert praised.anticipation.gain == 0.0, "وكذب توقّعُه: يبقى صفراً"


async def test_وردُّك_الضمنيُّ_يعلّم_الكسبَ_بثلث_معدّل_حكمك() -> None:
    _, _, explicit = await _answer(_trained())
    _, _, implicit = await _answer(_trained())
    await explicit.judge_from_reply("لا غلط")
    implicit._learn_from_reply(implicit._pending, "إعادة", "اختبار")
    assert 0 < implicit.anticipation.gain < explicit.anticipation.gain
    ratio = implicit.anticipation.gain / explicit.anticipation.gain
    assert abs(ratio - IMPLICIT_RATE) < 0.01, ratio
