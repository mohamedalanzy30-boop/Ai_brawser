"""الفصوص التي كانت معادلاتٍ بأوزانٍ كتبها المصمّم فصارت شبكاتٍ تتعلّم.

وقاعدةُ كلٍّ منها واحدة، وهي ما يحرسه هذا الملف:

١. **تولد على أوزان المصمّم بعينها**: الوليد يحسب ما كان يُحسَب حرفاً بحرف،
   فلا يتغيّر الامتحان ولا الجبهة بمجرّد التحويل.
٢. **ثم تتعلّم فعلاً**: حكمُ الأب يحرّك أوزانها في الاتجاه الصحيح — وإلا كانت
   ديكوراً يحمل اسم الشبكة.
٣. **وتُحفَظ وتُستعاد**، ودماغٌ حُفظ قبلها يُقرأ بلا عطب.
"""

from __future__ import annotations

import json
import math

import numpy as np
from conftest import newborn

from zubair.brain.core.tensor import vec
from zubair.brain.core.types import STRATEGIES, Feedback
from zubair.brain.lobes.limbic import CONFLICT_PRIOR, Cingulate, ConflictInput, NucleusAccumbens
from zubair.brain.lobes.prefrontal import Orbitofrontal

# ————— الحزام الحوفي: تنبّؤٌ مُتعلَّم بالخطأ —————


def _data(entropy_probs: list[float], recall: float, fact: float, valence: float) -> ConflictInput:
    return ConflictInput(
        intent_probs=np.array(entropy_probs, dtype=np.float32),
        recall_score=recall,
        fact_confidence=fact,
        valence=valence,
    )


def test_الحزام_يولد_على_مجموع_المصمّم_بعينه() -> None:
    cingulate = Cingulate()
    data = _data([0.7, 0.1, 0.1, 0.1], recall=0.4, fact=0.6, valence=-0.5)
    x = Cingulate.signals(data)
    designed = sum(w * float(s) for w, s in zip(CONFLICT_PRIOR, x, strict=True))
    got = cingulate.conflict(data)
    assert abs(got.level - designed) < 1e-6, f"الوليد يحسب ما كان يُحسَب: {got.level} مقابل {designed}"
    assert got.signals is not None and got.signals.size == len(CONFLICT_PRIOR)


def test_الحزام_يتعلّم_من_التصحيح_أن_يشكّ_ومن_المدح_أن_يثق() -> None:
    doubtful = Cingulate()
    trusting = Cingulate()
    data = _data([0.4, 0.3, 0.2, 0.1], recall=0.3, fact=0.5, valence=0.0)
    before = doubtful.conflict(data).level
    signals = Cingulate.signals(data)
    for _ in range(40):
        doubtful.learn(signals, -1.0)
        trusting.learn(signals, +1.0)
    assert doubtful.conflict(data).level > before + 0.1, "تصحيحٌ متكرّر يرفع تعارضه في مثل هذا الموضع"
    assert trusting.conflict(data).level < before - 0.1, "ومدحٌ متكرّر يخفضه"
    assert doubtful.lesson_count == 40


def test_الحزام_يتعلّم_أيّ_شكوكه_يصدق() -> None:
    """أبٌ لا يصحّح إلا حين يكون الوسم سالباً: فيعلو وزنُ الوسم على وزن الاستدعاء."""
    cingulate = Cingulate()
    rng = np.random.default_rng(7)
    for _ in range(400):
        unfamiliar = float(rng.random())
        negative = float(rng.random())
        signals = vec(4)
        signals[1] = unfamiliar
        signals[3] = negative
        cingulate.learn(signals, -1.0 if negative > 0.5 else 1.0)
    w = cingulate.weights
    assert w[3] > CONFLICT_PRIOR[3] + 0.2, f"الوسم صار نذيراً صادقاً: {w}"
    assert w[3] > w[1], f"وفاق الاستدعاءَ الذي لا يُنذر بشيء: {w}"
    assert all(x >= 0 for x in w), "ولا وزنَ سالباً: لا شكَّ يُنقِص التعارض"


def test_الحزام_لا_يتعلّم_من_إشارات_غائبة_أو_عطبة() -> None:
    cingulate = Cingulate()
    bad = vec(4)
    bad[0] = math.nan
    for signals in (None, vec(3), bad):
        assert cingulate.learn(signals, -1.0) == 0.0
    assert cingulate.learn(vec(4), math.nan) == 0.0
    assert cingulate.lesson_count == 0
    assert cingulate.weights == tuple(float(np.float32(w)) for w in CONFLICT_PRIOR)


def test_الحزام_يحفظ_ما_تعلّمه_ويقرأ_دماغاً_قبله() -> None:
    cingulate = Cingulate()
    data = _data([0.25, 0.25, 0.25, 0.25], recall=0.2, fact=0.1, valence=-0.3)
    for _ in range(25):
        cingulate.learn(Cingulate.signals(data), -1.0)

    restored = Cingulate()
    restored.load(json.loads(json.dumps(cingulate.save())))
    assert abs(restored.conflict(data).level - cingulate.conflict(data).level) < 1e-6
    assert restored.lesson_count == 25

    old = Cingulate()
    old.load({"peak": 0.4})
    assert old.weights == Cingulate().weights, "دماغٌ حُفظ قبل الشبكة يبدأ من أوزان المصمّم"


async def test_حكم_الأب_يصل_الحزام() -> None:
    z = await newborn(0xC1A6)
    await z.hear("القطة حيوان")
    await z.hear("شو القطة؟")
    before = z.cingulate.lesson_count
    await z.judge(Feedback(verdict="correct"))
    assert z.cingulate.lesson_count == before + 1, "التصحيح درسٌ لحزامه"


# ————— نواة المتكأ: ناقدٌ يتعلّم ما يُتوقَّع —————


def test_الناقد_يولد_متوقّعاً_وسم_اللوزة_بعينه() -> None:
    nacc = NucleusAccumbens()
    for valence in (-0.8, -0.2, 0.0, 0.35, 0.9):
        for strategy in ("ANSWER_MEMORY", "ADMIT", "GREET_BACK"):
            context = NucleusAccumbens.context(valence, 0.6, False, strategy)
            assert abs(nacc.predict(context) - valence) < 1e-6, "توقّعُ الوليد وسمُ اللوزة وحده"


def test_الناقد_يتعلّم_ما_يُتوقَّع_لكل_فعل() -> None:
    """أبٌ يمدح الجواب من الذاكرة ويصحّح الإقرار بالجهل: فيتباعد توقّعاهما وتصغر مفاجأتُه بهما."""
    nacc = NucleusAccumbens()
    answer = NucleusAccumbens.context(0.0, 0.3, False, "ANSWER_MEMORY")
    admit = NucleusAccumbens.context(0.0, 0.3, False, "ADMIT")
    surprise_before = abs(nacc.rpe(1.0, nacc.predict(answer)))
    for _ in range(40):
        nacc.learn(answer, 1.0)
        nacc.learn(admit, -1.0)
    assert nacc.predict(answer) > 0.5, nacc.predict(answer)
    assert nacc.predict(admit) < -0.5, nacc.predict(admit)
    assert abs(nacc.rpe(1.0, nacc.predict(answer))) < surprise_before - 0.4, "المدحُ المعتاد لا يفاجئه"
    assert abs(nacc.rpe(1.0, nacc.predict(admit))) > 1.4, "ومدحُ ما اعتاد تصحيحه يفاجئه"
    assert nacc.lesson_count == 80


def test_الناقد_يحفظ_ويقرأ_دماغاً_قبله() -> None:
    nacc = NucleusAccumbens()
    context = NucleusAccumbens.context(0.2, 0.5, True, "ACKNOWLEDGE")
    for _ in range(15):
        nacc.learn(context, -1.0)
    restored = NucleusAccumbens()
    restored.load(json.loads(json.dumps(nacc.save())))
    assert abs(restored.predict(context) - nacc.predict(context)) < 1e-6
    assert restored.lesson_count == 15

    old = NucleusAccumbens()
    old.load({"baseline": 0.4, "count": 12})
    assert abs(old.predict(context) - 0.2) < 1e-6, "دماغٌ قبل الناقد يتوقّع وسمَ اللوزة"

    for bad in (None, "نص", 5, [], {"critic": "عطب"}):
        NucleusAccumbens().load(bad)
    assert NucleusAccumbens().learn(vec(2), 1.0) == 0.0, "دخلٌ بغير بُعده لا يُتعلَّم منه"


async def test_حكم_الأب_يصل_الناقد() -> None:
    z = await newborn(0xACC1)
    await z.hear("القطة حيوان")
    await z.hear("شو القطة؟")
    before = z.nucleus_accumbens.lesson_count
    await z.judge(Feedback(verdict="praise"))
    assert z.nucleus_accumbens.lesson_count == before + 1


# ————— المدارية الجبهية: قيمةُ الأسلوب في كل قصد —————


def test_المدارية_تولد_بلا_رأي() -> None:
    orbito = Orbitofrontal()
    for strategy in STRATEGIES:
        assert orbito.expected(strategy) == 0.0
        assert orbito.expected(strategy, "ASK") == 0.0


def test_المدارية_تتعلّم_أن_قيمة_الأسلوب_تتبع_القصد() -> None:
    """الإقرارُ بالجهل يُمدَح حين يُسأل عمّا لم يُعلَّم، ويُصحَّح حين يُعلَّم فيردّ «لا أعرف»."""
    orbito = Orbitofrontal()
    for _ in range(80):
        orbito.update("ADMIT", 1.0, "ASK")
        orbito.update("ADMIT", -1.0, "TEACH_FACT")
    assert orbito.expected("ADMIT", "ASK") > 0.6, orbito.expected("ADMIT", "ASK")
    assert orbito.expected("ADMIT", "TEACH_FACT") < -0.6, orbito.expected("ADMIT", "TEACH_FACT")
    assert abs(orbito.expected("ADMIT")) < 0.5, "وقيمتُه عبر القصود كلّها بينهما"
    assert orbito.lesson_count == 160


def test_المدارية_تحفظ_ما_تعلّمته() -> None:
    orbito = Orbitofrontal()
    for _ in range(20):
        orbito.update("ANSWER_MEMORY", 1.0, "ASK")
    restored = Orbitofrontal()
    restored.load(json.loads(json.dumps(orbito.save())))
    assert abs(restored.expected("ANSWER_MEMORY", "ASK") - orbito.expected("ANSWER_MEMORY", "ASK")) < 1e-6
    assert restored.lesson_count == 20


async def test_حكم_الأب_يصل_المدارية_بقصده() -> None:
    """«شو الزرافة؟» ولا يعرفها: الإقرارُ بجهله اختيارٌ لا فرض (والمفروضُ لا يُكافأ ولا يُعاقَب)."""
    z = await newborn(0x0F01)
    await z.hear("القطة حيوان")
    await z.hear("شو الزرافة؟")
    pending = z._pending
    assert pending is not None and not pending.forced, "اختيارٌ حرّ لا مفروض"
    before = z.orbitofrontal.lesson_count
    await z.judge(Feedback(verdict="praise"))
    assert z.orbitofrontal.lesson_count == before + 1
    assert z.orbitofrontal.expected(pending.strategy, pending.intent) > 0
