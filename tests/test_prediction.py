"""المرحلة ٥ — التنبّؤ وخطأ التنبّؤ: يتوقّع نوعَ ردّك ويتعلّم منه، والجِدّةُ مفاجأةٌ لا عدّ (2026-10-17).

قِيس قبلها على نسخة دماغ الأب: من ٨٥ ردّاً على جوابٍ منه وصلت نواةَ المتكأ إشارةٌ من ١٢ (الحكمُ الصريح وحده)، ولا متنبّئ؛ وألفاظٌ
معروفة في تركيبٍ جديد جِدّتُها صفر كالمكرّر حرفاً.
"""

from __future__ import annotations

import dataclasses
import json

from tests.conftest import newborn
from zubair.brain.brain import Zubair
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.lobes.anticipation import (
    IGNORE_AFTER_MS,
    IMPLICIT_RATE,
    REPLY_KINDS,
    ReplyContext,
    ReplyForecaster,
    features,
    read_reply,
)
from zubair.brain.lobes.hippocampus import Entorhinal

CLOCK = 1.7e12
STEP = 60_000.0


def _ctx(**changes) -> ReplyContext:
    base = ReplyContext(
        topic="قطه", asserted="حيوان", request="جنس", relation="جنس", strategy="ANSWER_MEMORY",
        asked=True, next_topic=None, next_request="جنس", taught=None, tokens=frozenset(), gap_ms=STEP,
    )
    return base._replace(**changes)


# ————— قراءةُ الردّ كما وصفها الأب —————


def test_إعادةُ_السؤال_تصحيحٌ_ضعيف_والبناءُ_على_الجواب_مدحٌ_ضعيف() -> None:
    assert read_reply(_ctx(next_topic="قطه", next_request="جنس")).kind == "إعادة"
    assert read_reply(_ctx(next_topic="حيوان")).kind == "متابعة", "سأل عمّا أجاب به"
    assert read_reply(_ctx(next_topic="قطه", next_request="فعل")).kind == "متابعة", "تابع الموضوعَ بسؤالٍ آخر"
    assert read_reply(_ctx(next_topic="قمر")).kind == "سؤال"


def test_وتصويبُ_المعلومة_في_الكلام_تصحيحٌ_ضعيف_ومثلُها_موافقة() -> None:
    assert read_reply(_ctx(asked=False, taught=("قطه", "جنس", "نبات"))).kind == "تصويب"
    assert read_reply(_ctx(asked=False, taught=("قطه", "جنس", "حيوان"))).kind == "متابعة"
    assert read_reply(_ctx(asked=False, taught=("قمر", "صفه", "منير"))).kind == "تجاهل", "انتقل إلى غيره"


def test_والسكوتُ_تجاهل_ولا_حكمَ_على_ما_بعد_سؤاله() -> None:
    assert read_reply(_ctx(gap_ms=IGNORE_AFTER_MS + 1, next_topic="قطه")).kind == "تجاهل"
    assert read_reply(_ctx(strategy="ASK_QUESTION", next_topic="قطه")) is None
    assert read_reply(_ctx(request="مُلتبس", next_topic="قطه")) is None


# ————— المتنبّئ يتعلّم —————


def test_المتنبّئ_يولد_بلا_رأي_ويتعلّم_ما_يتكرّر_ويقلّ_تفاجؤه() -> None:
    f = ReplyForecaster()
    x = features("ADMIT", "admission", None, True, True)
    assert all(abs(p - 1 / len(REPLY_KINDS)) < 1e-6 for p in f.forecast(x).probs), "الوليد لا يدّعي توقّعاً"
    first = f.learn(x, "إعادة")
    for _ in range(10):
        last = f.learn(x, "إعادة")
    assert f.forecast(x).kind == "إعادة" and last < first
    other = features("ANSWER_MEMORY", "answer", "يقين", True, True)
    assert f.forecast(other).of("إعادة") < f.forecast(x).of("إعادة"), "ولا يعمّم ما تعلّمه على حالٍ أخرى بالقدر نفسه"
    again = ReplyForecaster()
    again.load(json.loads(json.dumps(f.save())))
    assert again.forecast(x).probs == f.forecast(x).probs and again.lesson_count == f.lesson_count


# ————— في الدماغ: ردّك الضمنيّ يصل نواةَ المتكأ بمعدّلٍ أقلّ —————


async def _asked(seed: int, question: str) -> tuple[Zubair, float]:
    z = await newborn(seed, heritage=True)
    await z.hear(question, at=CLOCK)
    return z, CLOCK + STEP


async def test_الردُّ_الضمنيُّ_يُقرأ_ويصل_نواةَ_المتكأ() -> None:
    z, at = await _asked(0x91, "شو القطة؟")
    lessons = z.nucleus_accumbens.lesson_count
    await z.hear("شو الحيوان؟", at=at)
    observed = z.last_reply_observed
    assert observed is not None and observed.kind == "متابعة" and observed.reached_accumbens, observed
    assert z.nucleus_accumbens.lesson_count == lessons + 1, "قبلها كان الجوابُ المعلَّق يُكتَب فوقه بلا أثر"


async def test_والضمنيُّ_بثلث_معدّل_الصريح_لا_بمثله() -> None:
    explicit, at = await _asked(0x92, "وين الكرفنطس؟")
    implicit, _ = await _asked(0x92, "وين الكرفنطس؟")
    context = explicit.nucleus_accumbens.context(
        explicit._pending.predicted_valence, explicit._pending.conflict_level, explicit._pending.forced,
        explicit._pending.strategy,
    )
    before = explicit.nucleus_accumbens.predict(context)
    assert before == implicit.nucleus_accumbens.predict(context), "شرطُ الاختبار: دماغان متطابقان"
    await explicit.judge_from_reply("لا غلط")
    await implicit.hear("الكرفنطس وين بيعيش؟", at=at)
    assert implicit.last_reply_observed is not None and implicit.last_reply_observed.kind == "إعادة"
    moved_explicit = explicit.nucleus_accumbens.predict(context) - before
    moved_implicit = implicit.nucleus_accumbens.predict(context) - before
    assert moved_explicit < 0 and moved_implicit < 0
    assert abs(moved_implicit / moved_explicit - IMPLICIT_RATE) < 0.02, (moved_implicit, moved_explicit)


async def test_وما_فُرض_لا_تتعلّم_منه_العقد_وما_اختير_تتعلّم() -> None:
    z, _ = await _asked(0x93, "شو القطة؟")
    pending = z._pending
    assert pending.forced, "شرطُ الاختبار: القانونُ فرض الجواب"
    before = json.dumps(z.basal_ganglia.save(), sort_keys=True)
    observed = z._learn_from_reply(pending, "إعادة", "اختبار")
    assert not observed.reached_ganglia and json.dumps(z.basal_ganglia.save(), sort_keys=True) == before
    chosen = dataclasses.replace(pending, forced=False, observed=False)
    observed = z._learn_from_reply(chosen, "إعادة", "اختبار")
    assert observed.reached_ganglia and json.dumps(z.basal_ganglia.save(), sort_keys=True) != before


async def test_الشكرُ_يُقرأ_بلا_مكافأة_ولا_يُعلَّم_مرّتين_بعده_حكم() -> None:
    z, at = await _asked(0x94, "شو التفاحة؟")
    lessons = z.nucleus_accumbens.lesson_count
    seen = z.anticipation.lesson_count
    assert await z.thanked("شكرا", at=at) is not None
    assert z.last_reply_observed is not None and z.last_reply_observed.kind == "شكر"
    assert z.nucleus_accumbens.lesson_count == lessons, "الشكرُ ليس حكماً على الجودة"
    assert z.anticipation.lesson_count == seen + 1
    await z.judge_from_reply("أحسنت")
    assert z.nucleus_accumbens.lesson_count == lessons + 1, "والحكمُ بعده يصل كما كان"
    assert z.anticipation.lesson_count == seen + 1, "والمتنبّئ لا يتعلّم الجوابَ الواحد مرّتين"


async def test_يُقال_توقُّعه_وخطؤه_في_الأثر_ويُحفَظ_متنبّئه() -> None:
    z, at = await _asked(0x95, "شو القطة؟")
    out = await z.hear("شو الحيوان؟", at=at)
    notes = " ".join(step.note for step in out.trace)
    assert "يتوقّع ردَّك" in notes and "توقّع ردّك «متابعة»" in notes, notes
    again = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert again._restore(json.loads(z.serialize()))
    assert again.anticipation.lesson_count == z.anticipation.lesson_count >= 1


# ————— الجِدّةُ مفاجأة —————


def test_المكرّرُ_تهبط_جِدّتُه_والتركيبُ_الجديد_جديدٌ_وإن_عُرفت_ألفاظه() -> None:
    e = Entorhinal()
    for sentence in (["قطه", "حيوان", "صغير"], ["فيل", "حيوان", "كبير"], ["شمس", "حاره", "جدا"]):
        e.record(sentence, "TEACH_FACT")
    repeats = []
    for _ in range(3):
        repeats.append(e.novelty(["قطه", "حيوان", "صغير"]))
        e.record(["قطه", "حيوان", "صغير"], "TEACH_FACT")
    assert repeats[0] > repeats[1] > repeats[2], repeats
    combined = e.novelty(["شمس", "كبير", "جدا", "حيوان"])
    assert combined > repeats[-1] + 0.3, ("قِيس قبلها: صفر — ألفاظُها كلُّها مسموعة", combined)
    assert e.novelty(["زقنبوط", "يدرمش"]) == 1.0


def test_والقصدُ_المتوقَّع_أقلُّ_جِدّةً_من_غير_المتوقَّع() -> None:
    e = Entorhinal()
    for _ in range(12):
        e.record(["مرحبا"], "GREET")
        e.record(["شو", "قطه"], "ASK")
    e.record(["مرحبا"], "GREET")
    assert e.novelty(["شو", "قطه"], "ASK") < e.novelty(["شو", "قطه"], "PRAISE")
    assert e.expectation().intent == "ASK"


async def test_دماغٌ_قبل_المرحلة_تُبنى_أزواجُه_من_ذكرياته_ولا_تُعدّ_كلماتُه_مرّتين() -> None:
    z = await newborn(0x96, heritage=True)
    for i, line in enumerate(("القطة حيوان", "الفيل كبير", "شو القطة؟")):
        await z.hear(line, at=CLOCK + i * STEP)
    state = json.loads(z.serialize())
    entorhinal = state["lobes"]["entorhinal"]
    del entorhinal["pairs"], entorhinal["intents"], entorhinal["last_intent"]
    again = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=False)
    assert again._restore(state)
    assert again.entorhinal.has_sequences, "تُبنى من الحُصين"
    assert again.entorhinal.save()["seen"] == entorhinal["seen"], "والكلماتُ عُدّت من قبل"
