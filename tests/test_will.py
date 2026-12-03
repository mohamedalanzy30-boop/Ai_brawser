"""إرادتُه: هو من يتكلّم ويفكّر ويتصرّف — ويتعلّم ذلك بالتعزيز لا بجدول (`core/will.py`).

طلبُ صاحب المشروع: «هو من يتكلّم ويفكّر ويتصرّف، مو بس أرسل له يرسل لي جواب — خلّيه نفس الإنسان»، ومعه قاعدةُ
الالتزام: «إن قدرتَ تستعمل تعلّم الآلة فاستعمله». وهذا الملفُّ يحرس أن الاختيار **متعلَّم**: من يُجاب حين يبادر يبادر
أكثر، ومن يُتجاهَل أو يُصَدّ يكفّ — وأن الأدبَ الذي لا يُتعلَّم (لا يقاطع، ولا يُلحّ قبل أن يُجاب) قائمٌ.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import newborn
from zubair.brain.core import will as will_module
from zubair.brain.core.will import (
    ALONE,
    ASK,
    IGNORED_AFTER_S,
    NEAR,
    REST,
    SHARE,
    SLEEP_ACT,
    STUDY,
    TALKING,
    THINK,
    Choice,
    Will,
)
from zubair.motivation.drives import SOCIAL

MINUTE = 60_000.0


def _situation(will: Will, now: float, where: str = NEAR, *, news: bool = True):
    if news and not will.news:
        will.note_news("خبرٌ")
    return will.sense(now, where=where, hunger=0.2, lessons_since_sleep=0, can_study=False)


def _share_rate(will: Will, now: float, trials: int = 200) -> float:
    situation = _situation(will, now)
    chosen = sum(1 for _ in range(trials) if will.engine.choose(situation.state, will.options(situation)) == SHARE)
    return chosen / trials


def _train(will: Will, *, replied: bool, rounds: int = 60, valence: float = 0.0) -> float:
    """يبادر كلَّ جولةٍ بما يختار: إن اختار المشاركة أُجيب (أو تُجوهل)، وإلا مضى الزمن."""
    now = MINUTE
    for _ in range(rounds):
        now += 20 * MINUTE
        situation = _situation(will, now)
        choice = will.choose(situation)
        if choice.action == SHARE:
            will.spoke(choice, "عرفتُ شيئاً", now)
            if replied:
                will.heard(now + MINUTE, valence)
            else:
                will.expire(now + IGNORED_AFTER_S * 1000 + 1)
        else:
            will.learn(choice, will_module.Outcome())
    return now


def test_من_يُجاب_حين_يبادر_يبادر_أكثر() -> None:
    answered = Will(seed=7)
    now = _train(answered, replied=True)
    ignored = Will(seed=7)
    later = _train(ignored, replied=False)
    assert _share_rate(answered, now) > 0.5, "أُجيب كلَّ مرّةٍ فصارت المبادرةُ أرجحَ أفعاله"
    assert _share_rate(ignored, later) < _share_rate(answered, now) - 0.3, "وتُجوهل فكفّ"


def test_ومن_يُجاب_دائماً_لا_يسأل_كلَّ_دقيقة() -> None:
    """قِيس قبل كلفة المبادرة: أُجيب كلَّ مرّةٍ فسأل ٨٥ مرّةً في ساعتين — والردُّ كان يُكافأ بقدرٍ ثابتٍ مهما شبع من
    الحديث. والآن مكافأتُه خفضُ حاجته إلى الحديث ناقصاً كلفةَ المبادرة: يبادر حين يستوحش."""
    will = Will(seed=21)
    now = MINUTE
    spoke = 0
    for i in range(120):
        now += MINUTE
        will.note_question(f"سؤالٌ رقم {i}")
        situation = will.sense(now, where=NEAR, hunger=0.2, lessons_since_sleep=0, can_study=False)
        choice = will.choose(situation)
        if choice.action == ASK:
            spoke += 1
            will.spoke(choice, will.next_question() or "", now)
            will.heard(now + 20_000, 0.0)
        else:
            will.learn(choice, will_module.Outcome())
    assert 0 < spoke <= 24, f"بادر {spoke} مرّة في ساعتين"


def test_ولا_يعيد_سؤالاً_سأله() -> None:
    will = Will()
    will.note_question("ما الكائن؟")
    assert will.next_question() == "ما الكائن؟"
    will.note_question("ما الكائن؟")
    assert not will.questions, "سُئل فلا يُعاد"


def test_والصدُّ_بوسمٍ_سالب_يُعلّمه_أن_يكفّ() -> None:
    rebuffed = Will(seed=11)
    now = _train(rebuffed, replied=True, valence=-1.0)
    welcomed = Will(seed=11)
    later = _train(welcomed, replied=True, valence=0.5)
    assert _share_rate(rebuffed, now) < _share_rate(welcomed, later)


def test_لا_يقاطع_ولا_يُلحّ_قبل_أن_يُجاب() -> None:
    will = Will(seed=3)
    will.note_news("خبرٌ")
    will.note_question("ما الكائن؟")
    talking = will.sense(MINUTE, where=TALKING, hunger=0.5, lessons_since_sleep=0, can_study=True)
    assert SHARE not in will.options(talking) and ASK not in will.options(talking), "ومحدِّثُه يكتب لا يُقاطَع"
    assert STUDY not in will.options(talking), "ولا يمسك الشبكةَ والحديثُ جارٍ"
    near = will.sense(2 * MINUTE, where=NEAR, hunger=0.5, lessons_since_sleep=0, can_study=True)
    assert {SHARE, ASK} <= set(will.options(near))
    will.spoke(will.choose(near), "عرفتُ شيئاً", 2 * MINUTE)
    again = will.sense(3 * MINUTE, where=NEAR, hunger=0.5, lessons_since_sleep=0, can_study=True)
    assert SHARE not in will.options(again) and ASK not in will.options(again), "ولا يبادر ثانيةً قبل أن يُجاب"


def test_ولا_ينام_ومحدِّثُه_معه_ولا_يتعلّم_من_الشبكة_قبل_مهلتها() -> None:
    will = Will(seed=5)
    tired = will.sense(MINUTE, where=NEAR, hunger=0.1, lessons_since_sleep=40, can_study=True)
    assert SLEEP_ACT not in will.options(tired)
    alone = will.sense(2 * MINUTE, where=ALONE, hunger=0.1, lessons_since_sleep=40, can_study=True)
    assert SLEEP_ACT in will.options(alone) and STUDY in will.options(alone)
    will.studied(2 * MINUTE)
    soon = will.sense(3 * MINUTE, where=ALONE, hunger=0.1, lessons_since_sleep=40, can_study=True)
    assert STUDY not in will.options(soon), "والبطاريةُ تُحسَب: تعلّمٌ من الشبكة كلَّ عشر دقائق على الأكثر"


def test_الوحدة_تُنمّي_حاجته_إلى_الحديث_والحديث_يُشبعها() -> None:
    will = Will(seed=1)
    will.sense(0.0 + 1, where=ALONE, hunger=0.0, lessons_since_sleep=0, can_study=False)
    before = will.needs()[SOCIAL]
    will.sense(20 * MINUTE, where=ALONE, hunger=0.0, lessons_since_sleep=0, can_study=False)
    lonely = will.needs()[SOCIAL]
    assert lonely > before + 0.3
    will.heard(21 * MINUTE, 0.0)
    assert will.needs()[SOCIAL] < lonely


def test_وأفعاله_متاحةٌ_دائماً_التفكيرُ_والاستراحة() -> None:
    will = Will(seed=2)
    situation = will.sense(MINUTE, where=TALKING, hunger=0.0, lessons_since_sleep=0, can_study=False)
    assert set(will.options(situation)) == {THINK, REST}


def test_الإرادة_تُحفَظ_وتُستعاد_ويحتمل_الفاسد() -> None:
    will = Will(seed=9)
    _train(will, replied=True, rounds=20)
    will.note_question("ما الكائن؟")
    again = Will()
    again.load(json.loads(json.dumps(will.save(), ensure_ascii=False)))
    assert list(again.questions) == list(will.questions)
    assert again.needs() == pytest.approx(will.needs())
    state = _situation(will, 10_000 * MINUTE).state
    assert again.engine.scores(state, [SHARE, REST]) == pytest.approx(will.engine.scores(state, [SHARE, REST]))
    for bad in (None, "نص", {"version": 99}, {"version": 1, "engine": "x", "news": 5, "deeds": [1, {"text": 3}]}):
        Will().load(bad)


# ————— في الدماغ —————


def _choice(z, now: float, action: str, *, where: str = NEAR, can_study: bool = False) -> Choice:
    """فعلٌ بعينه في حاله الحاضرة — ليُختبَر ما يفعله الفعلُ لا ما يختاره."""
    situation = z.will.sense(now, where=where, hunger=z.hunger, lessons_since_sleep=0, can_study=can_study)
    return Choice(situation.state, action, z.will.options(situation), None)


async def test_يفكّر_ولا_يغيّر_معرفته_ويخرج_بسؤال() -> None:
    z = await newborn(0xA1, heritage=True)
    await z.hear("الكنكارو حيوان")
    facts = len(z.parietal.facts)
    event = await z.will_act(_choice(z, 10 * MINUTE, THINK, where=ALONE), 10 * MINUTE)
    assert event.action == THINK and event.thought
    assert event.said is None, "التفكيرُ لا يُقال لمحدِّثه"
    assert len(z.parietal.facts) == facts, "والتفكيرُ لا يُعلّمه حقيقة"
    assert z.will.questions, "وخرج منه بما يسأل عنه"


async def test_يبادر_بسؤاله_ثم_يُحسَب_ردُّ_محدِّثه() -> None:
    z = await newborn(0xA2, heritage=True)
    z.will.note_question("ما الكائن؟")
    event = await z.will_act(_choice(z, 10 * MINUTE, ASK), 10 * MINUTE)
    assert event.said == "ما الكائن؟" and z.will.awaiting is not None
    await z.hear("الكائن شيء حي", 11 * MINUTE)
    assert z.will.awaiting is None, "أُجيب فحُسب ردُّه لإرادته"


async def test_يشارك_ما_تعلّمه_وحده() -> None:
    z = await newborn(0xA3, heritage=True)

    async def study() -> int:
        await z.absorb([_read_fact("الزقفوط", "قارب")])
        return 1

    event = await z.will_act(_choice(z, 10 * MINUTE, STUDY, where=ALONE, can_study=True), 10 * MINUTE, study=study)
    assert event.action == STUDY and z.will.news, "ما حفظه وحده صار خبراً يُقال"
    shared = await z.will_act(_choice(z, 30 * MINUTE, SHARE), 30 * MINUTE)
    assert shared.said and "زقفوط" in shared.said and "قارب" in shared.said, shared.said
    assert z.parietal.lookup("الزقفوط") is not None, "وما شاركه رآه أبوه فدخل معرفتَه من رفّ الانتظار"


async def test_الحياة_تمضي_وحدها_وتُحفَظ() -> None:
    from zubair.brain.brain import Zubair
    from zubair.brain.core.persist import MemoryStorage

    store = MemoryStorage()
    z = await newborn(0xA4, storage=store, heritage=True)
    now = MINUTE
    seen = set()
    for _ in range(12):
        now += 5 * MINUTE
        # ولا شبكةَ في الاختبار: التعلّمُ من الويب مُطفأ هنا، ويُختبَر بمضيفٍ مصطنَع فوق
        event = await z.live(now, where=ALONE, can_study=False)
        seen.add(event.action)
    assert seen, "اختار أفعالاً بنفسه"
    assert STUDY not in seen and SHARE not in seen, "لا تعلّمَ بلا إذنٍ به، ولا خبرَ بلا تعلّم"
    assert seen <= {THINK, REST, SLEEP_ACT, ASK}, seen
    # والتفكيرُ والاستراحةُ يُكتبان كلَّ عشر دقائق لا كلَّ نبضة (`WILL_FLUSH_S`): والمضيفُ يكتب ما بقي عند الإغلاق
    await z.flush()
    again = await Zubair.create(storage=store, seed=0xA4, heritage=True)
    assert len(again.will.deeds) == len(z.will.deeds)


def _read_fact(subject: str, obj: str):
    from zubair.brain.exam.frontier import _as_read

    return _as_read(subject, obj)


# ————— نظامُ حاجاتٍ واحد (2026-10-13): الوطاءُ نافذةٌ على حاجات الإرادة، والكورتيزولُ توتّرُها —————


def test_الوطاءُ_والإرادةُ_يقرآن_تعباً_واحداً_وفضولاً_واحداً() -> None:
    """كانا نظامَي حاجات: الوطاءُ يحسب التعبَ دروساً/٢٠ والإرادةُ دروساً/٤٠ من الحال نفسها."""
    from zubair.brain.lobes.limbic import HUNGER_LIFT, DriveInput, Hypothalamus
    from zubair.motivation.drives import CURIOSITY, SLEEP

    will = Will(seed=3)
    hypothalamus = Hypothalamus()
    data = DriveInput(
        unknown_count=0, repeated_input=False, away_ms=0, lessons_since_sleep=10, known_vocab=50, hunger=0.9
    )
    intero = hypothalamus.update(data, will.engine.drives)
    situation = will.sense(1.0, where=ALONE, hunger=0.9, lessons_since_sleep=10, can_study=False)
    drives = will.engine.drives
    assert intero.fatigue == situation.fatigue == drives.need(SLEEP) == pytest.approx(10 / will_module.SLEEP_AFTER_LESSONS)
    assert drives.need(CURIOSITY) == pytest.approx(0.9)
    assert intero.curiosity >= 0.0 and HUNGER_LIFT * drives.need(CURIOSITY) > 0.15, "وأرضيّةُ فضوله من حاجة الإرادة نفسها"


def test_كربُ_جسده_يرفع_توتّرَ_إرادته_ولا_يخفضه() -> None:
    """نظاما التوتّر واحد: كورتيزولُ جهازه العصبي فوق قاعدته توتّرٌ لإرادته (`will.cortisol_stress`)."""
    from zubair.motivation.drives import STRESS

    will = Will(seed=4)
    will.sense(1.0, where=ALONE, hunger=0.2, lessons_since_sleep=0, can_study=False, cortisol_ug=12.0)
    assert will.engine.drives.need(STRESS) == 0.0, "عند القاعدة لا توتّر"
    will.sense(2.0, where=ALONE, hunger=0.2, lessons_since_sleep=0, can_study=False, cortisol_ug=18.0)
    assert will.engine.drives.need(STRESS) == pytest.approx(0.5)
    will.engine.drives.threat(0.9)
    high = will.engine.drives.need(STRESS)
    will.sense(3.0, where=ALONE, hunger=0.2, lessons_since_sleep=0, can_study=False, cortisol_ug=12.0)
    assert will.engine.drives.need(STRESS) == pytest.approx(high, abs=0.01), "والكورتيزولُ الهادئ لا يمحو توتّراً قائماً"
