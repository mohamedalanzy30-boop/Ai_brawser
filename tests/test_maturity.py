"""————— اختبار الشابّ —————

طلب الأب خمسة: يتعلّم بسرعة، يتذكّر أطول، لا تشتّت، لا هلوسة، ولا قواعد
أطفال. ثم طلب حذف أسس الطفولة نفسها لا كبحَها، فحُذف سُلّم الأطوار كلُّه
والثغثغة معه.

فلم يبقَ «مرحلة» تُختبر، بل **طبعٌ واحد**: يقول ما يعرف كما يعرفه، ويسكت
عمّا لا يعرف، ولا يقصّ جواباً لأن سنّه لا تسمح.
"""

from __future__ import annotations

import re
from dataclasses import fields

from conftest import newborn

from zubair.brain.core.heritage import HERITAGE_FACTS
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import DIMS, MAX_SENTENCE_WORDS, Feedback
from zubair.brain.lobes.emotion import Emotion, Judged
from zubair.brain.lobes.parietal import Parietal
from zubair.brain.lobes.syntax import Syntax

CHILDISH = (
    re.compile(r"^[بمدتنلكج][اوي]{1,2}$"),
    re.compile("صح؟$"),
    re.compile("صحيح؟$"),
    re.compile("علّمني، بدي أعرف"),
    re.compile("ما بعرف شو هذا"),
)
INVENTED_COLOR = re.compile("أخضر|أصفر|أسود")
GREETING_ASK = re.compile("يعني مرحبا|عن مرحبا|يعني كيفك|يعني أحسنت|عن شكرا")
ADMISSION = re.compile(r"ما عندي|ما بعرف|لا أعرف|لا أملك|ما وصلني|\?|؟")


# ————— أنه صار شاباً —————


async def test_يبدأ_بمعرفةٍ_معتبرة_لا_من_الصفر() -> None:
    zubair = await newborn(0x55, heritage=True)
    m = zubair.metrics
    assert m.vocab >= 650, f"مفرداته ({m.vocab} كلمة)"
    assert m.facts >= 450, f"ومعرفته ({m.facts} حقيقة)"


async def test_ولا_طورَ_في_أرقامه() -> None:
    zubair = await newborn(0x55, heritage=True)
    numbers = {f.name for f in fields(zubair.metrics)}
    assert "stage" not in numbers, "لا مرحلة تُعرَض"
    assert "to_next_stage" not in numbers, "ولا «كم يحتاج ليكبر»"
    assert "vocab" in numbers and "facts" in numbers, "بل ما يعرفه"


def test_ولا_يجهل_أكثر_ممّا_يعرف_ميراثه_أكثر_من_صنفٍ_واحد() -> None:
    kinds = {row[2] if len(row) > 2 else "جنس" for row in HERITAGE_FACTS}
    assert {"جنس", "صفة", "فعل"} <= kinds, (
        f"يرث أجناساً وصفاتٍ وأفعالاً ({'، '.join(sorted(kinds))})"
    )


# ————— لا قواعد أطفال —————


async def test_لا_يثغثغ_ولا_يستأذن_ولا_يستجدي() -> None:
    turns = [
        "مرحبا",
        "البحر أزرق",
        "شو البحر؟",
        "كيف البحر؟",
        "الكوانتم علم",
        "شو الكوانتم؟",
        "أحسنت",
        "شو الشيء الذي لا أعرفه؟",
    ]
    for seed in (0x55, 0x2277, 0x4B1C):
        zubair = await newborn(seed, heritage=True)
        for turn in turns:
            out = await zubair.hear(turn)
            assert out.strategy != "BABBLE", f"الشابّ لا يثغثغ: «{out.text}»"
            for pattern in CHILDISH:
                assert not pattern.search(out.text), f"عبارةُ طفلٍ في كلام شابّ: «{out.text}»"


def test_ولا_يُعلن_شعوره_في_أي_دور() -> None:
    """كان يُعلنه إذا غلبه (لونُ الكلام) — وحُذف بمبدأ «لا تمثيل» (2026-10-18): يحمل شعوره أرقاماً تعمل ولا يقوله."""
    strong = Emotion()
    strong.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.9))
    dominant = strong.feelings.dominant
    assert dominant is not None and dominant.intensity > 0.4, "شعوره قائمٌ غالب"
    assert not hasattr(strong, "color_ar"), "ولا مخرجَ له إلى الكلام"


async def test_ويردّ_التحيّة_تحيّةً_لا_سؤالاً() -> None:
    for seed in (0x55, 0x2277, 0x4B1C, 0x9911):
        zubair = await newborn(seed, heritage=True)
        out = await zubair.hear("مرحبا")
        assert out.strategy == "GREET_BACK" or re.search("مرحب|أهل|هلا|سلام", out.text), (
            f"«مرحبا» تُردّ بتحيّة لا بـ«{out.text}»"
        )


# ————— يتعلّم بسرعة —————


async def test_درسٌ_واحد_على_شيء_لم_يسمعه_قط_يكفي() -> None:
    lessons = [
        ("الكوانتم علم", "شو الكوانتم؟", "علم"),
        ("الزنبق نبات", "شو الزنبق؟", "نبات"),
        ("البوصلة أداة", "شو البوصلة؟", "أداة"),
        ("الأوزون غاز", "شو الأوزون؟", "غاز"),
    ]
    right = 0
    for seed in (0x55, 0x2277):
        zubair = await newborn(seed, heritage=True)
        for lesson, question, answer in lessons:
            await zubair.hear(lesson)
            out = await zubair.hear(question)
            if answer in out.text:
                right += 1
    total = len(lessons) * 2
    assert right >= total - 1, f"يجيب عن كل ما عُلّمه مرّة ({right}/{total})"


def test_وكلمةُ_أبيه_تعلو_الموروث_من_أول_مرة() -> None:
    parietal = Parietal()
    parietal.learn_fact("قطه", "وديعه", 0, "الميراث", "صفة")
    parietal.learn_fact("قطه", "شرسه", 1, "أبوه", "صفة")
    known = parietal.lookup("قطه", "صفة")
    assert known is not None and known.object == "شرسه", (
        "ما قاله أبوه أولى مما ورِثه من محيطه"
    )
    assert known.taught_by == "أبوه"

    # ولا ينقلب الموروثُ بموروث: النزاع بينهما على حاله
    other = Parietal()
    other.learn_fact("قطه", "وديعه", 0, "الميراث", "صفة")
    other.learn_fact("قطه", "شرسه", 1, "الميراث", "صفة")
    still = other.lookup("قطه", "صفة")
    assert still is not None and still.object == "وديعه", "والموروث لا يهدم موروثاً من مرة"


async def test_ولا_يمحو_الصفةُ_الجنسَ_ولو_لم_تكن_في_قائمة_الصفات() -> None:
    # «شرسة» ليست في قائمة الصفات المكتوبة، فكانت تُقرأ جنساً فتمحو «حيوان».
    # والجُداري يصحّحها بما تعلّمه: «شرسة» لم تكن جنساً لشيء قط، و«حيوان» جنسٌ
    # لعشرات — فالأولى صفة. تصحيحٌ يتحسّن بالتعلّم لا يجمد على قائمة.
    zubair = await newborn(0x55, heritage=True)
    await zubair.hear("القطة شرسة")
    known = [f.object for f in zubair.facts if f.subject == "قطه"]
    assert "حيوان" in known, f"جنسها باقٍ ({'، '.join(known)})"
    assert "شرسه" in known, "وصفتها الجديدة معه"

    genus = await zubair.hear("شو القطة؟")
    assert "حيوان" in genus.text, f"«شو» يُجاب بالجنس: «{genus.text}»"
    manner = await zubair.hear("كيف القطة؟")
    assert "شرسة" in manner.text or "شرسه" in manner.text, (
        f"و«كيف» بالصفة الجديدة: «{manner.text}»"
    )


# ————— يتذكّر أطول —————


def test_ذاكرته_العاملة_وذاكرته_العرضية_اتّسعتا() -> None:
    assert DIMS.working_memory >= 12, f"يُمسك خيط الحديث ({DIMS.working_memory} دوراً)"
    # وسعةُ الذكريات هبطت من ١٦٣٨٤ إلى ٨١٩٢ **عن قياس**: الذكرى ٥٣٠ بايتاً على
    # الجهاز، والتطبيق يحفظ الدماغ كاملاً بعد كل درس. وما ضاع في السعة رُدّ في
    # الحماية: ما حكمتَ عليه وما رسخ بالتثبيت لا يُنسى مهما امتلأ الحُصين.
    assert DIMS.episodes >= 8192, f"ولا ينسى أوائل ما عُلّم ({DIMS.episodes} ذكرى)"


async def test_ويبني_على_أدوارٍ_متتابعة_بلا_أن_يفقد_الموضوع() -> None:
    zubair = await newborn(0x6F6F, heritage=True)
    await zubair.hear("المريخ كوكب")
    await zubair.hear("أحمر")
    await zubair.hear("بعيد")

    known = [f.object for f in zubair.facts if f.subject == "مريخ"]
    assert "كوكب" in known, f"جنسه محفوظ ({'، '.join(known)})"
    assert len(known) >= 2, "وما بُني عليه في الأدوار التالية معه"


# ————— لا هلوسة —————


async def test_لا_يجزم_بما_ثقتُه_فيه_ضعيفة() -> None:
    zubair = await newborn(0x31BB, heritage=True)
    await zubair.hear("الزنبق نبات")
    # تصحيحات متتالية تهبط بالثقة تحت حدّ الجزم
    for _ in range(3):
        await zubair.hear("شو الزنبق؟")
        await zubair.judge(Feedback(verdict="correct"))
    out = await zubair.hear("شو الزنبق؟")
    assert "نبات" not in out.text, f"لا يجزم بما هُدمت ثقته فيه: «{out.text}»"


async def test_ولا_يخمّن_على_شبهٍ_ضعيف() -> None:
    # التخمين على شبه الحروف هو منبع الهلوسة الوحيد تقريباً في هذا الدماغ:
    # ينقل محمول شيءٍ إلى شيءٍ يشبهه في حروفه لا في معناه.
    zubair = await newborn(0x4B1C, heritage=True)
    for word in ("الزقفوط", "المرنجل", "الخبنتر", "الفسطاق", "الدرنبوش"):
        out = await zubair.hear(f"شو {word}؟")
        assert out.strategy != "ANSWER_MEMORY", f"لا يجزم عن شيء لم يسمعه قط: «{out.text}»"


async def test_ولا_يقول_ما_يناقض_ما_يعرف() -> None:
    zubair = await newborn(0x55, heritage=True)
    await zubair.hear("البحر أزرق")
    for _ in range(6):
        out = await zubair.hear("كيف البحر؟")
        assert not INVENTED_COLOR.search(out.text), f"جوابٌ مختلق: «{out.text}»"


# ————— لا تشتيت —————


async def test_لا_يتأرجح_في_السؤال_نفسه_جوابٌ_ثابت_لا_قرعة() -> None:
    zubair = await newborn(0x2277, heritage=True)
    await zubair.hear("الكوانتم علم")
    strategies: set[str] = set()
    answered = 0
    for _ in range(10):
        out = await zubair.hear("شو الكوانتم؟")
        if "علم" in out.text:
            answered += 1
        strategies.add(out.strategy)
    assert answered >= 9, f"يجيب في كل مرة لا في بعضها ({answered}/10)"
    assert len(strategies) <= 2, f"ولا يتنقّل بين الاستجابات ({'، '.join(strategies)})"


async def test_ولا_يسأل_عن_تحيّة_أبيه_ولا_عن_أداة_سؤاله() -> None:
    for seed in (0x55, 0x2277):
        zubair = await newborn(seed, heritage=True)
        for turn in ("مرحبا", "كيفك", "أهلا", "أحسنت", "شكرا"):
            out = await zubair.hear(turn)
            assert not GREETING_ASK.search(out.text), (
                f"تحيّتك ليست شيئاً يُسأل عنه: «{out.text}»"
            )


def test_وجملته_تامّة_بحدٍّ_واحد_لا_بسُلَّم() -> None:
    assert MAX_SENTENCE_WORDS >= 20, f"يقول ما يعرف كاملاً ({MAX_SENTENCE_WORDS} كلمة)"


# ————— وأنه بقي صادقاً —————


async def test_لا_يزال_يُقرّ_بجهله_فيما_لا_يعرف() -> None:
    zubair = await newborn(0x55, heritage=True)
    out = await zubair.hear("شو الزقفوط؟")
    assert ADMISSION.search(out.text), f"يُقرّ بحدّ معرفته: «{out.text}»"


async def test_ولا_ينسب_إلى_أبيه_ما_لم_يُعلّمه() -> None:
    """ولا لاحقةَ مصدرٍ في كلامه أصلاً — حُذفت بطلب الأب. والفصلُ في الأرقام."""
    zubair = await newborn(0x4E4E, heritage=True)
    before = zubair.metrics.facts_from_father
    for _ in range(10):
        out = await zubair.hear("شو البحر؟")
        assert "علّمتني" not in out.text, f"لاحقةٌ لا داعي لها: «{out.text}»"
    assert zubair.metrics.facts_from_father == before
    await zubair.hear("الزنبق نبات")
    assert zubair.metrics.facts_from_father == before + 1, "وما علّمه إياه يُحسب له"


def test_واسمٌ_يبدأ_بحرف_مضارعة_لا_يُقرأ_فعلاً() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x33))
    for noun in ("نبات", "نهار", "يوم", "تراب", "ارض", "انسان"):
        assert syntax.classify(noun).pos != "فعل", f"«{noun}» اسمٌ لا فعل"
    # والفعل يبقى فعلاً
    assert syntax.parse(lexicon.perceive("الولد يكتب", True)).relation == "فعل"
