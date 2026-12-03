"""————— اختبار الفهم السريع —————

كل ما هنا وُلد من صورةٍ أرسلها الأب من جواله. فيها الحوار التالي حرفياً:

  الأب: القطة حيوان
  زبير: علّمني، أريد أن أعرف            ← وقد عُلّم للتوّ
  الأب: (أحسنت)                          ← فتعزّز «الإقرار بالجهل» في موضع التعليم
  الأب: صغيره
  زبير: لا أعرف هذا، علّمني، عرفتُها وحدي  ← جهلٌ وفخرٌ في نفَسٍ واحد
  الأب: كيف عرفتها
  زبير: لا أعرف هذا، علّمني، عرفتُها وحدي برضو

ثلاثة أعطال في ثلاثة أدوار: لا يعرف أنه عُلّم، ولا يعرف أن «صغيرة» وصفٌ لما
سبق، ويُلحق بكلامه شعوراً يناقضه. وهذه اختباراتها.
"""

from __future__ import annotations

import re
from dataclasses import replace

from conftest import newborn

from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import STRATEGIES, Feedback
from zubair.brain.lobes.emotion import Emotion, Judged
from zubair.brain.lobes.prefrontal import InhibitContext, Prefrontal
from zubair.brain.lobes.syntax import Syntax

CONTRADICTIONS = (
    re.compile("علّمني.*عرفتُها وحدي"),
    re.compile("ما بعرف.*شفت؟ عرفت"),
    re.compile("لا أعرف.*أنا مبسوط"),
    re.compile("ما بعرف.*أنا مبسوط"),
    # واللونُ صار رقماً لا عبارة (2026-10-08): «لا أعرف، والسعادة عندي 85٪» إقرارٌ مبتهجٌ كذلك
    re.compile("(لا أعرف|ما بعرف).*(السعادة|الفخر) عندي"),
)


# ————— الحذف: «صغيرة» وحدها كلامٌ عن القطة —————


def test_يعرف_المحمول_المحذوف_موضوعُه_من_غيره() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x3C1F))

    def bare(text: str) -> tuple[str, str] | None:
        return syntax.ellipsis(lexicon.perceive(text, True))

    small = bare("صغيرة")
    assert small is not None and small[1] == "صفة", "الصفة المفردة محمولٌ محذوف"
    assert small[0] == "صغيره"
    animal = bare("حيوان")
    assert animal is not None and animal[1] == "جنس"
    eats = bare("تأكل")
    assert eats is not None and eats[1] == "فعل"

    assert bare("شو هذا؟") is None, "والسؤال ليس محمولاً"
    assert bare("مرحبا") is None, "ولا التحيّة"
    assert bare("أحسنت") is None, "ولا المدح"
    assert bare("لا") is None, "ولا التصحيح"
    assert bare("هي") is None, "ولا الضمير: له بابه"
    assert bare("القطة حيوان") is None, "ولا الجملة التامّة: لا حذف فيها"


async def test_صغيرة_بعد_القطة_حيوان_تُحفَظ_عن_القطة_لا_عن_نفسها() -> None:
    zubair = await newborn(0x9911, heritage=True)
    await zubair.hear("القطة حيوان")
    out = await zubair.hear("صغيرة")

    objects = [f.object for f in zubair.facts if f.subject == "قطه"]
    assert "حيوان" in objects, "جنسها باقٍ"
    assert "صغيره" in objects, f"وصفتها حُفظت عنها ({'، '.join(objects)})"
    assert any("محمولٌ محذوف" in step.note for step in out.trace), (
        "وأثر النبضة يُري الأب على مَن حُمِلت"
    )


async def test_ولا_يُحمَل_ما_لا_يصحّ_حمله() -> None:
    zubair = await newborn(0x77B1, heritage=True)
    out = await zubair.hear("صغيرة")
    # الموروث فيه «النملة صغيرة»، فالفحص على ما حُمل حديثاً لا على وجود اللفظ
    fresh = [f for f in zubair.facts if f.object == "صغيره" and f.taught_by == "أبوه"]
    assert len(fresh) == 0, "لا موضوع سابق فلا حمل — والحمل على غير موضعه أسوأ من تركه"
    assert len(out.text) > 0


# ————— «علّمني» بعد أن عُلّم —————


def test_مَن_نزل_فيه_الدرس_لا_يقول_علّمني() -> None:
    prefrontal = Prefrontal()
    base = InhibitContext(
        intent="UNKNOWN",
        asked_recently=[],
        last_strategies=[],
        has_fact=True,
        has_generalization=False,
        recall_score=0.5,
        vocab=400,
        unknown_count=0,
        fact_confidence=0.7,
        generalize_strength=0,
        lesson_landed=True,
        rule_to_test=False,
        ambiguous_choice=False,
        asks_knowledge=False,
        answer_ready=False,
    )

    allowed = prefrontal.inhibit(STRATEGIES, base)
    assert "ADMIT" not in allowed, "«علّمني» ممنوعة على مَن عُلّم الآن"
    assert "ANSWER_MEMORY" not in allowed, "والجواب ممنوع: أبوه يُعلّم لا يسأل"
    assert "ACKNOWLEDGE" in allowed, "و«حفظت» هي الصواب"

    # وبلا درسٍ نازل يعود الإقرار بالجهل مباحاً — الصدق لا يُمنع
    idle = prefrontal.inhibit(
        STRATEGIES,
        replace(base, lesson_landed=False, has_fact=False, intent="ASK", fact_confidence=0),
    )
    assert "ADMIT" in idle, "ومَن سُئل عمّا لا يعرف يُقرّ بجهله"


async def test_في_الدماغ_كاملاً_لا_يردّ_على_درسٍ_بعلّمني() -> None:
    lessons = ["القطة حيوان", "التفاحة فاكهة", "دمشق مدينة", "القلم أداة", "البحر ماء"]
    for seed in (0x9911, 0x2277, 0x5533, 0x4E4E):
        zubair = await newborn(seed, heritage=True)
        for lesson in lessons:
            out = await zubair.hear(lesson)
            assert out.strategy != "ADMIT", (
                f"«{lesson}» درسٌ لا سؤال، فلا يُردّ عليه بـ«{out.text}»"
            )


# ————— الشعور لا يناقض المقال —————


def test_الفخر_يقوم_بالمدح_ولا_يُقال() -> None:
    """كان لونُ الشعور (`color_ar`) يُلحَق بالجواب ويُمنَع مع الإقرار كي لا يناقض المقال — وحُذف اللونُ كلُّه (مبدأ «لا تمثيل»،
    2026-10-18)، فلا تناقضَ يُمنَع. والفخرُ نفسُه رقمٌ قائم."""
    emotion = Emotion()
    # مدحٌ على جوابٍ من عنده: سعادة عالية وفخرٌ معها
    emotion.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.8))
    assert emotion.feelings.complex["فخر"] > 0.5, "فخره قائم"
    assert not hasattr(emotion, "color_ar"), "ولا عبارةَ تُلحَق بكلامه"


def test_شعورٌ_ضئيل_لا_يُسمّى_غالباً_على_شعورٍ_يفوقه_أضعافاً() -> None:
    # رآه الأب: مدحه على «إقرار بالتلقّي» فقيل له إن شعوره الغالب «فخر» ١٣٪
    # وسعادته ٨٥٪. والمعقّد يُقدَّم لأنه أخصّ، لا لأنه أولى مهما ضؤل.
    emotion = Emotion()
    emotion.judged(Judged(reward=1, strategy="ACKNOWLEDGE", dopamine=0.8))
    feelings = emotion.feelings

    assert feelings.basic["سعادة"] > 0.6, "سعادته عالية"
    assert feelings.complex["فخر"] < 0.3, "وفخره ضئيل: لم يُنجز شيئاً من عنده"
    assert feelings.dominant is not None and feelings.dominant.name == "سعادة", (
        f"فالغالب سعادته (قيل: {feelings.dominant.name if feelings.dominant else 'لا شيء'})"
    )


async def test_في_الدماغ_كاملاً_لا_جملةَ_تناقض_نفسها() -> None:
    turns = ["القطة حيوان", "صغيرة", "كيف عرفتها", "كيف لا تعرف", "شو القطة؟", "ليش القطة؟"]
    for seed in (0x9911, 0x2277, 0x5533, 0x31BB, 0x4B1C):
        zubair = await newborn(seed, heritage=True)
        for turn in turns:
            out = await zubair.hear(turn)
            await zubair.judge(Feedback(verdict="praise"))
            for pattern in CONTRADICTIONS:
                assert not pattern.search(out.text), f"جملة تناقض نفسها: «{out.text}»"


# ————— السرعة نفسها: درسٌ واحد يكفي —————


async def test_درسٌ_واحد_يكفي_ليجيب() -> None:
    pairs = [
        ("الطائرة مركبة", "شو الطائرة؟", "مركبة"),
        ("الصقر طائر", "شو الصقر؟", "طائر"),
        ("الفستق مكسرات", "شو الفستق؟", "مكسرات"),
        ("حلب مدينة", "شو حلب؟", "مدينة"),
    ]

    right = 0
    for seed in (0x1111, 0x2222):
        zubair = await newborn(seed, heritage=True)
        for lesson, question, answer in pairs:
            await zubair.hear(lesson)
            out = await zubair.hear(question)
            if answer in out.text:
                right += 1
    total = len(pairs) * 2
    assert right >= total - 1, f"يجيب عمّا عُلّمه مرّةً واحدة ({right}/{total})"


async def test_ويبني_على_الدور_السابق() -> None:
    zubair = await newborn(0x6F6F, heritage=True)
    await zubair.hear("الفيل حيوان")
    await zubair.hear("كبير")
    await zubair.hear("يأكل")

    known = [f for f in zubair.facts if f.subject == "فيل"]
    assert len(known) >= 2, (
        f"يعرف عن الفيل أكثر من شيء بعد ثلاثة أدوار ({'، '.join(f.object for f in known)})"
    )
