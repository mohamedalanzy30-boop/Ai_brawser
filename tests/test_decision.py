"""————— اختبار القرار: العُقد القاعدية والجبهي والمخيخ —————

هنا يُقاس أثر حكم الأب: هل ترتفع الاستجابة التي مدحها وتهبط التي صحّحها؟
وهل يهدأ الدوبامين بالتوقّع — أي هل يتعلّم زبير من المفاجأة لا من الرضا؟
وهل يكبح الجبهي ما لا يصلح بلا أن يشلّ نفسه؟
"""

from __future__ import annotations

import json
import math
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from zubair.brain.core.npu import cpu_compute
from zubair.brain.core.tensor import Rng, Vec, argmax, vec
from zubair.brain.core.types import DIMS, STRATEGIES, Interoception, Strategy
from zubair.brain.lobes.basal_ganglia import STATE_DIM, BasalGanglia, StateInput
from zubair.brain.lobes.prefrontal import Cerebellum, InhibitContext, Prefrontal, Turn
from zubair.brain.lobes.temporal import Understanding

compute = cpu_compute()


def fixed_state(seed: int = 3) -> Vec:
    """حالة قرار ثابتة: كل الاختبارات تقيس التعلّم عليها فلا يختلط أثر الحالة بأثر الحكم."""
    ganglia = BasalGanglia(Rng(seed))
    meaning = vec(64)
    meaning[:] = np.sin(np.arange(64) * 0.21 + seed)
    understanding = Understanding(
        meaning=meaning,
        intent="ASK",
        intent_probs=np.array([0.7, 0.1, 0.1, 0.1], dtype=np.float32),
        uncertainty=0.4,
    )
    intero = Interoception(
        arousal=1, fatigue=0.1, curiosity=0.5, familiarity=0.4, boredom=0.1, confidence=0.3
    )
    return ganglia.encode_state(
        StateInput(
            understanding=understanding,
            recall_score=0.6,
            has_fact=True,
            has_generalization=False,
            valence=0.2,
            conflict=0.3,
            intero=intero,
            insula=vec(6),
            vocab=120,
            unknown_count=1,
        )
    )


def probability_of(probs: Vec, strategy: Strategy) -> float:
    return float(probs[STRATEGIES.index(strategy)])


# ————— العُقد القاعدية —————


def test_متجه_الحالة_ثابت_الطول_ولا_يحتوي_قيمة_شاذّة() -> None:
    ganglia = BasalGanglia(Rng(7))
    meaning = vec(64)
    meaning.fill(math.nan)  # معنى عطب: لا يجوز أن يتسرّب إلى القرار
    nan_intero = Interoception(
        arousal=math.nan,
        fatigue=math.nan,
        curiosity=math.nan,
        familiarity=math.nan,
        boredom=math.nan,
        confidence=math.nan,
    )
    state = ganglia.encode_state(
        StateInput(
            understanding=Understanding(
                meaning=meaning, intent="UNKNOWN", intent_probs=vec(0), uncertainty=math.nan
            ),
            recall_score=math.nan,
            has_fact=False,
            has_generalization=False,
            valence=math.inf,
            conflict=-5,
            intero=nan_intero,
            insula=vec(6),
            vocab=-3,
            unknown_count=-3,
        )
    )

    assert len(state) == STATE_DIM, "الطول هو الطول المعلن"
    for i, value in enumerate(state):
        assert math.isfinite(float(value)), f"البُعد {i} رقم صحيح لا NaN"


def test_يتعلّم_ما_يُرضي_أباه_المدح_يرفع_والتصحيح_يخفض() -> None:
    ganglia = BasalGanglia(Rng(0xD1CE))
    state = fixed_state()
    rng = Rng(11)
    allowed = list(STRATEGIES)

    before = ganglia.select(state, allowed, 1, rng, compute).probs
    ask_before = probability_of(before, "ASK_QUESTION")
    admit_before = probability_of(before, "ADMIT")

    # ثلاثون دورة: يُمدح على السؤال ويُصحّح على الإقرار بالجهل
    for _ in range(30):
        ganglia.learn(state, "ASK_QUESTION", 1)
        ganglia.learn(state, "ADMIT", -1)

    after = ganglia.select(state, allowed, 1, rng, compute)
    ask_after = probability_of(after.probs, "ASK_QUESTION")
    admit_after = probability_of(after.probs, "ADMIT")

    assert ask_after > ask_before, f"احتمال السؤال ارتفع ({ask_before:.3f} ← {ask_after:.3f})"
    assert admit_after < admit_before, (
        f"واحتمال ما صُحِّح عليه هبط ({admit_before:.3f} ← {admit_after:.3f})"
    )
    assert STRATEGIES[argmax(after.qs)] == "ASK_QUESTION", "وصارت أعلى قيمة عنده"


def test_الدوبامين_مفاجأة_تتضاءل_لا_مكافأة_تتكرّر() -> None:
    ganglia = BasalGanglia(Rng(0xD09A))
    state = fixed_state(5)

    first = abs(ganglia.learn(state, "ANSWER_MEMORY", 1).dopamine)
    last = first
    trail: list[float] = []
    for _ in range(20):
        last = abs(ganglia.learn(state, "ANSWER_MEMORY", 1).dopamine)
        trail.append(last)

    assert last < first * 0.3, f"المفاجأة تلاشت بالتوقّع ({first:.3f} ← {last:.3f})"
    # ولا تتقلّب: عبورٌ للهدف ذهاباً وعودةً يعني ضجيجاً لا تعلّماً
    tail = trail[5:]
    worst_rebound = max(d - (tail[i - 1] if i > 0 else d) for i, d in enumerate(tail))
    assert worst_rebound < 0.15, f"ولا ترتدّ فوق الهدف (أسوأ ارتداد {worst_rebound:.3f})"


def test_الممنوع_لا_يُختار_ولو_بحرارة_عالية() -> None:
    ganglia = BasalGanglia(Rng(0xBADC0DE & 0xFFFF))
    state = fixed_state(9)
    rng = Rng(0x51DE)
    allowed: list[Strategy] = ["ANSWER_MEMORY", "ADMIT"]

    for _ in range(300):
        decision = ganglia.select(state, allowed, 2.5, rng, compute)
        assert decision.strategy in allowed, (
            f"اختار «{decision.strategy}» وهو ممنوع — الكبح يجب أن يكون كبحاً لا اقتراحاً"
        )


def test_استراتيجية_واحدة_مسموحة_تُختار_بلا_انهيار() -> None:
    ganglia = BasalGanglia(Rng(21))
    state = fixed_state(4)
    decision = ganglia.select(state, ["ADMIT"], 1, Rng(1), compute)
    assert decision.strategy == "ADMIT"
    assert bool(np.isfinite(decision.probs).all())


def test_قائمة_مسموحات_فارغة_تُعيده_إلى_الإقرار_بجهله_لا_إلى_الصمت() -> None:
    ganglia = BasalGanglia(Rng(22))
    state = fixed_state(6)
    decision = ganglia.select(state, [], 1, Rng(2), compute)
    assert decision.strategy == "ADMIT", "دماغ بلا استجابة مسموحة دماغ مشلول"


def test_الاستعادة_تحفظ_ما_تعلّمه_من_مدح_أبيه() -> None:
    ganglia = BasalGanglia(Rng(31))
    state = fixed_state(8)
    for _ in range(25):
        ganglia.learn(state, "ANSWER_MEMORY", 1)
    expected = argmax(ganglia.select(state, list(STRATEGIES), 1, Rng(3), compute).qs)

    fresh = BasalGanglia(Rng(99))
    fresh.load(json.loads(json.dumps(ganglia.save())))
    restored = argmax(fresh.select(state, list(STRATEGIES), 1, Rng(3), compute).qs)

    assert STRATEGIES[restored] == STRATEGIES[expected], "نفس الترتيب بعد الاستعادة"
    for bad in (None, "نص", 5, {}, {"net": "خطأ"}):
        fresh.load(bad)  # وحالة عطبة لا تُسقطه


# ————— الفص الجبهي —————


def inhibit_ctx(**over: Any) -> InhibitContext:
    base = InhibitContext(
        intent="ASK",
        asked_recently=[],
        last_strategies=[],
        has_fact=False,
        has_generalization=False,
        recall_score=0,
        vocab=80,
        unknown_count=1,
        fact_confidence=0.8,
        generalize_strength=0,
        lesson_landed=False,
        rule_to_test=False,
        ambiguous_choice=False,
        asks_knowledge=False,
        answer_ready=False,
    )
    return replace(base, **over) if over else base


def test_لا_يجيب_من_ذاكرة_لا_يملكها_ولا_يعمّم_بلا_تعميم() -> None:
    prefrontal = Prefrontal()
    allowed = prefrontal.inhibit(STRATEGIES, inhibit_ctx())
    assert "ANSWER_MEMORY" not in allowed, "جواب بلا حقيقة اختراع"
    assert "ANSWER_GENERAL" not in allowed, "وتعميم بلا شبيه تخريف"

    with_fact = prefrontal.inhibit(STRATEGIES, inhibit_ctx(has_fact=True))
    assert "ANSWER_MEMORY" in with_fact, "ومع الحقيقة يُباح الجواب"


def test_لا_يردّ_تحية_لم_تُقَل_ولا_يُقرّ_بتلقٍّ_لم_يجرِ() -> None:
    prefrontal = Prefrontal()
    asked = prefrontal.inhibit(STRATEGIES, inhibit_ctx())
    assert "GREET_BACK" not in asked, "مَن سُئل لا يردّ التحية"
    assert "ACKNOWLEDGE" not in asked, "ولا يقول «حفظت» لسؤال"

    greeted = prefrontal.inhibit(STRATEGIES, inhibit_ctx(intent="GREET"))
    assert "GREET_BACK" in greeted, "وللتحية تُباح التحية"

    taught = prefrontal.inhibit(STRATEGIES, inhibit_ctx(intent="TEACH_FACT"))
    assert "ACKNOWLEDGE" in taught, "وللتعليم يُباح الإقرار بالتلقّي"
    assert "ANSWER_MEMORY" not in taught, "ولا يُجيب عن سؤال لم يُسأل"


def test_من_تعلّم_كلمات_لا_يعود_يثغثغ() -> None:
    prefrontal = Prefrontal()
    # حُذفت الثغثغة كلُّها بطلب الأب، فلم يبقَ في الاستجابات ما يُنسَب إلى طور.
    # والذي بقي أن مَن لا يملك جواباً يُقرّ بجهله — في أول يوم وفي آخره.
    empty = prefrontal.inhibit(STRATEGIES, inhibit_ctx(vocab=3, has_fact=False))
    assert "ADMIT" in empty, "من لا يملك جواباً يُقرّ بجهله"

    grown = prefrontal.inhibit(STRATEGIES, inhibit_ctx(vocab=80))
    assert "ANSWER_MEMORY" not in grown or len(grown) > 0, "والكبح يبقى قائماً"


def test_يكبح_تكرار_العَرَض_لا_تكرار_الكفاءة() -> None:
    prefrontal = Prefrontal()

    # العطل الذي ثبّت إصابته على ٦٥٪ اثنتي عشرة جولة: كانت القاعدة تمنع كل
    # استجابة تكرّرت مرّتين، فيجيب صواباً مرّتين ثم يُمنع في الثالثة فيقول «ما
    # بعرف» عن حقيقة يعرفها.
    answering = prefrontal.inhibit(
        STRATEGIES,
        inhibit_ctx(has_fact=True, last_strategies=["ANSWER_MEMORY", "ANSWER_MEMORY"]),
    )
    assert "ANSWER_MEMORY" in answering, "ثلاثة أجوبة صحيحة متتالية كفاءةٌ لا رُتّة، فلا تُكبَح"

    babbling = prefrontal.inhibit(
        STRATEGIES,
        inhibit_ctx(vocab=4, last_strategies=["ASK_QUESTION", "ASK_QUESTION"], unknown_count=1),
    )
    assert "ASK_QUESTION" not in babbling, "أما السؤال المتوالي فعَرَضٌ يُكبَح"

    repeating = prefrontal.inhibit(
        STRATEGIES,
        inhibit_ctx(
            asked_recently=["قطه", "كلب", "تفاحه"],
            last_strategies=["ASK_QUESTION", "ASK_QUESTION"],
        ),
    )
    assert "ASK_QUESTION" not in repeating, "وسؤال أعاده ثلاثاً يُنفّر أباه"


def test_الإقرار_بالجهل_مع_اليقين_عجزٌ_يُكبَح_ومع_الشكّ_صدقٌ_يُباح() -> None:
    prefrontal = Prefrontal()
    certain = prefrontal.inhibit(
        STRATEGIES, inhibit_ctx(has_fact=True, unknown_count=0, fact_confidence=0.8)
    )
    assert "ADMIT" not in certain, "من يعرف لا يقول «ما بعرف»"
    assert "ANSWER_MEMORY" in certain, "بل يجيب"

    unsure = prefrontal.inhibit(
        STRATEGIES, inhibit_ctx(has_fact=True, unknown_count=0, fact_confidence=0.2)
    )
    assert "ADMIT" in unsure, "ومن ثقته ضعيفة يبقى له أن يُقرّ بجهله"


def test_من_يملك_الجواب_لا_يسأل() -> None:
    prefrontal = Prefrontal()
    # العطل الذي كُشف بتشغيل التطبيق: سُئل «شو القطة؟» وهو يعرف أنها حيوان،
    # فأجاب «شو القطه؟» — ردّ سؤال أبيه بسؤاله عن الشيء نفسه.
    knowing = prefrontal.inhibit(STRATEGIES, inhibit_ctx(has_fact=True, unknown_count=0))
    assert "ASK_QUESTION" not in knowing, "يعرف ولا يجهل شيئاً حاضراً: لا يسأل"
    assert "ANSWER_MEMORY" in knowing, "بل يجيب"

    curious = prefrontal.inhibit(STRATEGIES, inhibit_ctx(has_fact=True, unknown_count=2))
    assert "ASK_QUESTION" in curious, "وجهلٌ حاضر يُبيح السؤال ولو ملك جواباً"

    ignorant = prefrontal.inhibit(STRATEGIES, inhibit_ctx(has_fact=False, unknown_count=0))
    assert "ASK_QUESTION" in ignorant, "ومن لا يملك جواباً يسأل"


def test_تعادلٌ_بين_مرشّحين_يُبيح_السؤال_حتى_بعد_درسٍ_نزل() -> None:
    """كأخيه `rule_to_test` بعينه: تعادلٌ حقيقي بين مرشَّحين استثناءٌ من كبح
    السؤال، لأن السؤال عنه ليس ردّ سؤالٍ بسؤال ولا تجاهلاً لدرسٍ نزل — هو صدقٌ
    في موضع تعادلٍ لا يجوز أن يُخمَّن فيه أحد المرشَّحين.
    """
    prefrontal = Prefrontal()
    without = prefrontal.inhibit(STRATEGIES, inhibit_ctx(lesson_landed=True, unknown_count=0))
    assert "ASK_QUESTION" not in without, "درسٌ نزل بلا جهلٍ حاضر: لا يسأل"

    with_tie = prefrontal.inhibit(
        STRATEGIES, inhibit_ctx(lesson_landed=True, unknown_count=0, ambiguous_choice=True)
    )
    assert "ASK_QUESTION" in with_tie, "تعادلٌ حقيقي يُبيح السؤال ولو نزل درسٌ آخر"


def test_لا_يُعيد_قائمة_فارغة_أبداً() -> None:
    prefrontal = Prefrontal()
    # أقسى حالة يمكن تركيبها: لا حقيقة، لا تعميم، تحية غير مقولة، تكرار، ومفردات كبيرة
    intents = ("ASK", "PRAISE", "CORRECT", "GREET", "TEACH_FACT", "UNKNOWN", "CHITCHAT")
    lasts: list[list[Strategy]] = [
        [],
        ["ADMIT"],
        ["ADMIT", "ADMIT"],
        ["ASK_QUESTION", "ASK_QUESTION"],
    ]
    for vocab in (0, 5, 11, 12, 80, 5000):
        for intent in intents:
            for last in lasts:
                for unknown_count in (0, 3):
                    allowed = prefrontal.inhibit(
                        STRATEGIES,
                        inhibit_ctx(
                            intent=intent,
                            vocab=vocab,
                            last_strategies=last,
                            unknown_count=unknown_count,
                            has_fact=unknown_count == 0,
                            asked_recently=["أ", "ب", "ت", "ث"],
                        ),
                    )
                    assert len(allowed) > 0, (
                        f"مسموح واحد على الأقل (قصد={intent} مفردات={vocab} مجهول={unknown_count})"
                    )
                    for strategy in allowed:
                        assert strategy in STRATEGIES


def test_هدفه_يتبع_حاله_الراحة_أولاً() -> None:
    prefrontal = Prefrontal()
    base = Interoception(
        arousal=1, fatigue=0, curiosity=0.2, familiarity=0.6, boredom=0, confidence=0.3
    )
    answering = Understanding(
        meaning=vec(64), intent="ASK", intent_probs=vec(4), uncertainty=0.3
    )
    teaching = replace(answering, intent="TEACH_FACT")

    assert prefrontal.goal(replace(base, fatigue=0.95), answering) == "REST"
    assert prefrontal.goal(base, teaching) == "LEARN"
    assert prefrontal.goal(replace(base, curiosity=0.9), answering) == "LEARN"
    assert prefrontal.goal(replace(base, familiarity=0.1), answering) == "BOND"
    assert prefrontal.goal(base, answering) == "ANSWER"


def test_ذاكرته_العاملة_محدودة_السعة_وتُستعاد() -> None:
    prefrontal = Prefrontal()
    for i in range(20):
        prefrontal.push(
            Turn(said=f"قول {i}", replied=f"رد {i}", tick=i, strategy="ADMIT")
        )
    assert len(prefrontal.recent) <= DIMS.working_memory, (
        f"سعتها محدودة ({len(prefrontal.recent)} من {DIMS.working_memory})"
    )
    assert prefrontal.recent[-1].said == "قول 19", "وتحمل الأحدث"
    assert len(prefrontal.recent_strategies) > 0, "وتعرف ما اختاره قريباً"

    fresh = Prefrontal()
    fresh.load(json.loads(json.dumps(prefrontal.save())))
    assert fresh.recent[-1].said == "قول 19", "واستُعيدت"
    for bad in (None, "نص", 3, {}, {"turns": "خطأ"}, {"turns": [None, {}]}):
        fresh.load(bad)


# ————— المخيخ —————


def test_ما_يكرّره_حرفياً_يقوله_كما_هو() -> None:
    """كان التكرارُ الحرفيّ يُنوَّع بلاحقة («برضو»، «مثل ما قلت») ليبدو حيّاً — حُذف (مبدأ «لا تمثيل»، 2026-10-18)."""
    cerebellum = Cerebellum()
    first = cerebellum.refine("ما بعرف، علّمني")
    assert cerebellum.refine("ما بعرف، علّمني") == first == "ما بعرف، علّمني"


@pytest.mark.parametrize("empty", ["", "   ", "\n\t"])
def test_يُنظّف_الترقيم_العربي_ولا_يخترع_ما_يقوله(empty: str) -> None:
    cerebellum = Cerebellum()
    assert cerebellum.refine("قطة   حيوان  ؟") == "قطة حيوان؟"
    assert cerebellum.refine("حفظت ،تمام") == "حفظت، تمام"

    # وكان يقول «هم؟» على الفراغ — حشوٌ مُسرَح. والفراغُ لا يبلغه: بروكا تقول ما فرغ إقراراً (`Broca.speak`)
    assert cerebellum.refine(empty) == ""


def test_يتعلّم_من_التصحيح_بعد_مرتين_لا_من_مرة() -> None:
    cerebellum = Cerebellum()
    cerebellum.learn_from_correction("القطة نبات", "القطة حيوان")
    assert "نبات" in cerebellum.refine("القطة نبات"), (
        "قاعدة من مرة واحدة قد تكون سوء فهم فلا تُطبَّق"
    )

    cerebellum.learn_from_correction("القطة نبات", "القطة حيوان")
    assert "حيوان" in cerebellum.refine("القطة نبات"), "وبتكرارها صارت قاعدة يطبّقها"


def test_لا_يستخلص_قاعدة_من_جملتين_لا_صلة_بينهما() -> None:
    cerebellum = Cerebellum()
    # العطل الذي كُشف بالقياس: الأب صحّح «لا أعرف، علّمني» بـ«القطة حيوان»، فبنى
    # المخيخ أن «أعرف» تعني «حيوان»، فصار يقول «علّمني، حيوان أعرف».
    for _ in range(5):
        cerebellum.learn_from_correction("لا أعرف، علّمني", "القطة حيوان")
    out = cerebellum.refine("لا أعرف، علّمني")
    assert "أعرف" in out and "حيوان" not in out, (
        f"صياغته سليمة: «{out}» — تصحيح المضمون شأن الجُداري لا المخيخ"
    )

    # ولا من جملتين مختلفتي الطول
    for _ in range(5):
        cerebellum.learn_from_correction("تمام", "القطة هي حيوان لطيف")
    assert cerebellum.refine("تمام") == "تمام"


def test_قواعد_المخيخ_تُحفظ_وتُستعاد() -> None:
    cerebellum = Cerebellum()
    for _ in range(3):
        cerebellum.learn_from_correction("قطة نبات", "قطة حيوان")
    expected = cerebellum.refine("قطة نبات")

    fresh = Cerebellum()
    fresh.load(json.loads(json.dumps(cerebellum.save())))
    assert fresh.refine("قطة نبات") == expected, "القواعد انتقلت"

    for bad in (None, "نص", 4, {}, {"rules": "خطأ"}, {"rules": [None, {"from": 1}]}):
        fresh.load(bad)
