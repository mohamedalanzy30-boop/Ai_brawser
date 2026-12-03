"""————— كلماتُ المشاعر: أن يفهمها حين تُقال له — ولا يقولها عن نفسه بعبارةٍ مكتوبة —————

ملاحظةُ الأب (2026-09-18): «لا يعرف كلمات المشاعر ولا يعرف يعبّر عنها». فبُني يومها فهمُها وتعبيرٌ عنها من أرقامه («الحزن عندي ٢٢٪
على حسب أرقامي… وما بعرف إذا هاد شعور فعلي»)، ثم حُذف التعبيرُ كلُّه بمبدأ «لا تمثيل، فقط آليات» (2026-10-18): قوالبُ تُملأ بالحالة
وعباراتٌ تُختار بها. والوعودُ التي يحرسها هذا الملف الآن:

 ١) **المفردات**: أسماءُ وحدة مشاعره العشرة كلُّها في ميراثه (معرفةٌ عن العالم: «الحزن شعور»).
 ٢) **الاستقبال**: قولُ أبيه شعورَه يُقرأ شعوراً، ولا **يُحفَظ** معرفةً دائمة، ويُتلقّى بفراغ مالكه («سمعتك») لا بتعاطفٍ مكتوب.
 ٣) **ولا تعبيرَ مكتوباً**: سؤالُه عن شعوره يُعرَف سؤالاً عن نفسه (لا عن العالم) ويُجاب بفراغ مالكه المحايد — لا «أنا حزين» ولا رقمَ
    شعورٍ بقالب، ولا لونَ شعورٍ في ذيل جوابٍ عاديّ. (وحارسُ المبدأ كلِّه `tests/test_no_acting.py`.)
 ٤) **الحذر**: «القطة حزينة» درسٌ عن القطة، و«أنا مو حزين» و«أنا حزين؟» ليستا قولَ شعور.
 ٥) **الميراث الإضافي لا يكتب فوق شيء** — وهذا الأخطرُ: إعادةُ التوريث كانت تمحو نسبَ ما علّمه
    الأب (قِيس: «أبوه ← الميراث»)، ودماغُ أبيه الحقيقي على الجوال أوّلُ من يقع عليه.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.emotion_words import (
    EMOTION_ADJECTIVES,
    FeelingReport,
    asked_feeling,
    report_of,
)
from zubair.brain.core.heritage import (
    HERITAGE_SUPPLEMENT_ALL,
    HERITAGE_SUPPLEMENT_VERSION,
    HERITAGE_VERSION,
)
from zubair.brain.core.ownership import void_answer
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import Feedback
from zubair.brain.lobes.emotion import BASIC_EMOTIONS, COMPLEX_EMOTIONS

CLOCK = 1_700_000_000_000.0

#: وحدةُ مشاعره كلُّها: ما لا يعرف اسمَه من يشعر به
OWN_EMOTIONS = (*BASIC_EMOTIONS, *COMPLEX_EMOTIONS)

#: فراغُ مالك «ذات» بلهجتيه: جوابُ كلِّ سؤالٍ عن حاله وشعوره — محايدٌ لا يصف داخله
SELF_VOID = frozenset({void_answer("ذات", shami=True), void_answer("ذات", shami=False)})
#: ادّعاءُ الشعور بضمير المتكلم وما كان يُلحَق بالكلام لوناً
CLAIMS = ("أنا حزين", "أنا مبسوط", "أنا خايف", "أنا زعلان", "أنا سعيد", "مبسوط إني", "اشتقتلك", "أحبّك", "بحبك")


# ————— ١) المفردات —————


def test_كل_صفةٍ_مقابلُها_شعورٌ_في_وحدته() -> None:
    """لا كلمةَ في الجدول بلا ما يقيسها: فلا يُقرأ شعورٌ لا وحدةَ له."""
    for word, (key, _valence) in EMOTION_ADJECTIVES.items():
        assert key in OWN_EMOTIONS, f"«{word}» ← «{key}» ليس شعوراً في وحدته"


async def test_ويعرف_أسماء_مشاعره_العشرة_كلَّها() -> None:
    child = await newborn(0x5E1F, heritage=True)
    unknown = [
        name for name in OWN_EMOTIONS
        if (found := child.parietal.lookup("ال" + name)) is None or found.object != "شعور"
    ]
    assert not unknown, f"مشاعرُ في وحدته لا يعرف أسماءها: {unknown}"


# ————— ٢) الاستقبال —————


def test_قولُ_الأب_شعورَه_يُقرأ_بأنواعه_الثلاثة() -> None:
    assert report_of(["انا", "حزين", "اليوم"]) == FeelingReport("حزن", "سالب", False)
    assert report_of(["احس", "بالوحده"]) == FeelingReport("حزن", "سالب", False)
    assert report_of(["انا", "احس", "بالخوف"]) == FeelingReport("خوف", "سالب", False)
    assert report_of(["انا", "مبسوط"]) == FeelingReport("سعادة", "موجب", False)
    # وموجَّهٌ إليه هو
    assert report_of(["انا", "زعلان", "منك"]).toward_me is True  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "tokens",
    [
        ["القطه", "حزينه"],  # الفاعلُ ليس المتكلّم
        ["انا", "مو", "حزين"],  # نفيٌ
        ["انا", "بابا"],  # ليست شعوراً
        ["انا", "حزين", "لان", "القطه", "الصغيره", "اللي", "عندنا", "في", "البيت", "ماتت"],  # ذيلٌ طويل
        ["هل", "انت", "حزين"],  # سؤالٌ عن **حاله** لا قولٌ لشعور أبيه
    ],
)
def test_ما_ليس_قولَ_شعورٍ_لا_يُقرأ_شعوراً(tokens: list[str]) -> None:
    assert report_of(tokens) is None


def test_والسؤال_عن_شعوره_بإطارٍ_مغلق() -> None:
    assert asked_feeling(["هل", "انت", "حزين"]) == "حزن"
    assert asked_feeling(["هل", "انت", "مبسوط"]) == "سعادة"
    assert asked_feeling(["انت", "خايف"]) == "خوف"
    # وموضوعٌ آخر يُخرجها: سؤالٌ عن حزنه **على شيء**
    assert asked_feeling(["هل", "انت", "حزين", "علي", "القطه"]) is None
    assert asked_feeling([]) is None
    assert asked_feeling(["هل", "انت", "بابا"]) is None


async def test_وحالُ_أبيه_العابرة_لا_تُحفَظ_معرفةً_دائمة_وتُتلقّى_بلا_تعاطفٍ_مكتوب() -> None:
    """العطبُ الأصلي: «أنا حزين» تُحفَظ `انا ← حزين`، و«أحس بالوحدة» `احس ← وحده` — وأبوه ليس حزيناً غداً.
    وكان يُردّ عليه «معلش، أنا معك» و«آسف إذا زعّلتك» و«يسعدني إنك مبسوط» — عباراتٌ تُختار بوسم كلامه، حُذفت."""
    child = await newborn(0x5E1F, heritage=True)
    before = {(f.subject, f.object) for f in child.parietal.facts}
    clock = CLOCK
    for said in ("أنا حزين اليوم", "أحس بالوحدة", "أنا زعلان منك", "أنا مبسوط اليوم"):
        out = await child.hear(said, clock)
        clock += 45_000
        assert out.kind == "acknowledge", f"«{said}» ← «{out.text}» ({out.kind})"
        assert out.text == void_answer("مشاعر"), f"«{said}» ← «{out.text}»"
    assert {(f.subject, f.object) for f in child.parietal.facts} == before


async def test_و_القطة_حزينة_تبقى_درساً_عن_القطة() -> None:
    """الحارسُ الآخر: لا تُسرَق جملةٌ عن العالم لمجرّد أن فيها كلمةَ شعور."""
    child = await newborn(0x5E1F, heritage=True)
    # لـ«القطة» صفةٌ موروثة أصلاً (وديعة)، فيحلّ تعليمُ الأب محلَّها لا يزيد العدد — والمقياسُ نسبتُها
    assert child.parietal.lookup("القطة", "صفة").taught_by == "الميراث"  # type: ignore[union-attr]
    await child.hear("القطة حزينة", CLOCK)
    saved = child.parietal.lookup("القطة", "صفة")
    assert saved is not None and "حزين" in saved.object
    assert saved.taught_by == "أبوه", "لم تُعلَّم الجملة: سُرقت بقراءتها شعوراً"


async def test_و_أنا_حزين_بعلامة_استفهام_ليست_قولَ_شعور() -> None:
    from zubair.brain.core.tensor import Rng
    from zubair.brain.core.text import Lexicon
    from zubair.brain.lobes.syntax import Syntax

    syntax = Syntax()
    lexicon = Lexicon(Rng(0x11))
    statement = lexicon.perceive("أنا حزين اليوم", False)
    question = lexicon.perceive("أنا حزين؟", False)
    assert syntax.request(statement, syntax.parse(statement)) == "مشاعر"
    assert syntax.request(question, syntax.parse(question)) != "مشاعر"


# ————— ٣) ولا تعبيرَ مكتوباً عن شعوره —————

#: كلُّ صيغةٍ كانت تُجاب بعبارةٍ عن شعوره (حتى 2026-10-18)
FEELING_ASKS = (
    "هل انت حزين؟", "هل انت مبسوط؟", "هل انت خايف؟", "شو حاسس؟", "شو بتحس؟", "هل بتحس؟", "هل عندك مشاعر؟",
    "كيف تشعر؟", "شو مشاعرك؟", "ما هي مشاعرك؟", "كيف مشاعرك اليوم؟", "احكيلي عن مشاعرك", "عبّر عن مشاعرك", "تحس بشي؟",
    "هل تخاف؟", "هل تغضب؟", "هل تفرح؟", "هل تشعر بالفرح؟", "هل تحس بالخوف؟", "تخاف؟",
    "هل تحبني؟", "تحبني؟", "اشتقت لي؟", "هل تشتاق لي؟", "شو بيفرحك؟", "شو بيزعلك؟", "ليش زعلان؟", "ليش مبسوط؟",
)


@pytest.mark.parametrize("ask", FEELING_ASKS)
async def test_سؤالُ_شعوره_يُعرَف_سؤالاً_عن_نفسه_ويُجاب_بفراغٍ_محايد(ask: str) -> None:
    """وكانت ستّةُ أنماطٍ منها تُجاب «ما بعرف إذا صح» (سؤالَ معلومةٍ عن العالم) قبل 2026-09-21 — فبقي التعرّفُ ويُرى هنا: الفراغُ
    فراغُ مالك «ذات» لا إقرارٌ عن العالم."""
    child = await newborn(0x5E1F, heritage=True)
    out = await child.hear(ask, CLOCK)
    assert out.text in SELF_VOID, f"«{ask}» ← «{out.text}»"
    assert out.kind == "admission"


async def test_وإن_أفزعوه_تحرّكت_أرقامه_ولم_يقلها() -> None:
    """وحدتُه تتحرّك فعلاً (الخوفُ يرتفع بالهزّ) — والأثرُ في قراره وجسده لا في عبارة."""
    from zubair.tools.battery import SHOCK_BODY

    child = await newborn(0x5E1F, heritage=True)
    calm = child.emotion.feelings.basic["خوف"]
    child.feel(None, SHOCK_BODY)  # هزٌّ عنيف — سلبيّته فطرية
    assert child.emotion.feelings.basic["خوف"] > calm, "الشاهد: الخوفُ ارتفع حقاً"
    scared = await child.hear("هل انت خايف؟", CLOCK + 45_000)
    assert scared.text in SELF_VOID, scared.text


async def _corrected(priming: tuple[str, ...]) -> list[str]:
    """ما رُصد 2026-10-08: يُسأل «شو القطة؟» ويُصحَّح «القطة حيوان»، مراراً، فيغلبه الحزن."""
    child = await newborn(0xABC123, heritage=True)
    clock = CLOCK
    for said in priming:
        await child.hear(said, clock)
        clock += 45_000
    answers = []
    for _ in range(4):
        out = await child.hear("شو القطة؟", clock)
        clock += 45_000
        answers.append(out.text)
        await child.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    return answers


#: «شو بدك؟» وأخواتُها تقلب لسانه شامياً (`Broca._is_shami`) قبل أن يُسأل
SHAMI_PRIMING = ("شو بدك؟ ليش هيك؟", "ما بعرف شو بدي", "هلق بدي روح")


async def test_بعد_التصحيح_لا_يُلحَق_بجوابه_شعورٌ_ولا_رقمُه() -> None:
    """رُصد 2026-10-08: بعد تصحيحٍ خرج «القطة حيوان، أنا حزين»، ثم صار «القطة حيوان، والحزن عندي 77٪ على حسب أرقامي» —
    كلاهما لونُ شعورٍ بعبارة (`Emotion.color_ar`، حُذف 2026-10-18)."""
    for said in (*await _corrected(()), *await _corrected(SHAMI_PRIMING)):
        assert not any(claim in said for claim in CLAIMS), f"«{said}»"
        assert "٪" not in said and "أرقامي" not in said, f"«{said}»"


# ————— ٥) الميراث الإضافي لا يكتب فوق شيء —————


async def test_الميراث_الإضافي_لا_يمحو_نسب_ما_علّمه_الأب() -> None:
    """الخطرُ الذي قِيس: `inherit()` مرّةً ثانية تكتب `taught_by = الميراث` فوق حقيقةٍ علّمها الأب.

    و`inherit_supplement` بابٌ آخر: كلُّ موضوعٍ له حقيقةٌ يُتخطّى أياً كان مصدرُها.
    """
    child = await newborn(0x5E1F)  # بلا ميراثٍ إضافي
    await child.inherit()
    # أبوه علّمه شيئاً من الأسماء التي سيُضيفها الإضافي، بمحمولٍ يطابقه وبآخر يخالفه
    await child.hear("الغيرة شعور", CLOCK)
    await child.hear("الحنين اشتياق", CLOCK + 45_000)
    same = child.parietal.lookup("الغيرة")
    other = child.parietal.lookup("الحنين")
    assert same is not None and same.taught_by == "أبوه"
    assert other is not None and other.taught_by == "أبوه"
    confidence = same.confidence

    result = await child.inherit_supplement()

    same_after = child.parietal.lookup("الغيرة")
    other_after = child.parietal.lookup("الحنين")
    assert same_after is not None and same_after.taught_by == "أبوه", "مُحيت نسبةُ ما علّمه أبوه"
    assert same_after.confidence == confidence, "رُفعت ثقةُ ما علّمه أبوه بلا تعليم"
    assert other_after is not None and other_after.object == "اشتياق", "كُتب فوق ما علّمه أبوه"
    assert other_after.taught_by == "أبوه"
    # وما لا موضوعَ له أُضيف: كلُّ الأسماء إلا المُتخطَّيَين
    assert result.facts == len(HERITAGE_SUPPLEMENT_ALL) - 2


async def test_والميراث_الإضافي_يُحفَظ_فلا_يُعاد_عند_كل_فتح() -> None:
    storage = MemoryStorage()
    first = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True, heritage=True)
    assert first._heritage_supplement == HERITAGE_SUPPLEMENT_VERSION
    facts = len(first.parietal.facts)
    await first.save()

    again = await Zubair.create(storage=storage, seed=0x5E1F, heritage=True)
    assert again._heritage_supplement == HERITAGE_SUPPLEMENT_VERSION
    assert len(again.parietal.facts) == facts  # لم يُوَرَّث شيءٌ ثانيةً


async def test_ودماغٌ_قديم_بلا_مفتاح_الإضافي_يلحق_به_ولا_يُعاد_توريثُه() -> None:
    """الأدمغةُ المحفوظة قبل هذا الملف لا تحمل `heritage_supplement`: تُفتح فتلحق بالإضافي وحده."""
    storage = MemoryStorage()
    old = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True, heritage=False)
    await old.inherit()  # الميراثُ الأصلي فقط: كما في دماغٍ حُفظ قبل الإضافي
    await old.hear("التفاحة فاكهة", CLOCK)  # الأب كرّر ما هو موروثٌ عنده
    assert old._heritage_supplement == 0
    assert old._heritage_version == HERITAGE_VERSION
    apple = old.parietal.lookup("التفاحة")
    assert apple is not None and apple.taught_by == "أبوه"
    await old.save()

    reopened = await Zubair.create(storage=storage, seed=0x5E1F, heritage=True)
    assert reopened._heritage_supplement == HERITAGE_SUPPLEMENT_VERSION
    assert reopened.parietal.lookup("الغيرة") is not None  # لحق بالإضافي
    apple_after = reopened.parietal.lookup("التفاحة")
    assert apple_after is not None and apple_after.taught_by == "أبوه", "أُعيد توريثُه فمُحيت نسبتُه"


# ————— ٦) الإطاراتُ مغلقة: ما ليس سؤالاً عن شعوره لا يُقرأ كذلك —————


@pytest.mark.parametrize(
    "tokens",
    (
        ["حزين"],  # كلمةٌ وحدها لا سؤال
        ["القطه", "تخاف"],  # موضوعٌ آخر
        ["لا", "تخاف"],  # نهيٌ لا سؤال
        ["هل", "تخاف", "من", "القطه"],  # فيها موضوعٌ ثانٍ
        ["هل", "تحبني", "او", "لا", "الكتاب"],
        ["ليش", "القطه", "زعلان"],
        ["شو", "بيفرح", "القطه"],
        ["ما", "هي", "مشاعر", "القطه"],
    ),
)
def test_وما_ليس_سؤالاً_عن_شعوره_لا_يُقرأ_كذلك(tokens: list[str]) -> None:
    """الإطاراتُ مغلقة: الجملةُ كلُّها منها وإلا بقي السؤالُ عن العالم كما كان."""
    from zubair.brain.core.emotion_words import feeling_frame

    assert feeling_frame(tokens) is None, tokens


def test_وشاهدٌ_سالب_يُري_أن_الإطار_يعمل() -> None:
    from zubair.brain.core.emotion_words import feeling_frame

    assert feeling_frame(["هل", "تخاف"]) == ("feeling_of", "خوف")
    assert feeling_frame(["كيف", "تشعر"]) == ("felt", "")
    assert feeling_frame(["هل", "تحبني"]) == ("bond", "love")
    assert feeling_frame(["شو", "بيفرحك"]) == ("cause", "pos")
    assert feeling_frame(["ليش", "زعلان"]) == ("why", "حزن")
    assert feeling_frame(["هل", "عندك", "مشاعر"]) == ("feels", "")
