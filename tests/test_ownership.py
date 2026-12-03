"""————— اختبار جدول الملكية وقوانينه الثلاثة —————

أربعةٌ من أعطاب الامتحان كانت عطباً واحداً: جوابٌ صحيح عن سؤالٍ لم يُطرح. فهذه
الاختبارات تمتحن العلاج في موضعه — الجدول نفسه — ثم تمتحنه في زبير كاملاً، لأن
جدولاً صحيحاً غير موصولٍ لا ينفع.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from conftest import newborn

from zubair.brain.core.ownership import (
    ALWAYS_ALLOWED,
    OWNERSHIP,
    instinct_may_speak,
    type_fits,
    void_answer,
    void_is_final,
)
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import TickOutput
from zubair.brain.lobes.syntax import Syntax

CLOCK = 1_700_000_000_000
SEEDS = (0x5EED, 0x1379, 0x2B17)

GREETING = re.compile("هلا|أهلا|مرحبا|اشتقتلك")
EVASION = re.compile("ما وصلني|ما عندي معلومة|ما بعرف شو")


async def after_teaching(seed: int, lessons: Sequence[str], ask: str) -> TickOutput:
    zubair = await newborn(seed, heritage=True)
    clock = float(CLOCK)
    for line in lessons:
        await zubair.hear(line, clock)
        clock += 45_000
    return await zubair.hear(ask, clock)


# ————— الجدول نفسه —————


def test_لكل_طلبٍ_مالكٌ_واحد_لا_اثنان() -> None:
    seen: set[str] = set()
    for row in OWNERSHIP:
        assert row.request not in seen, f"طلبٌ مكرّر في الجدول: {row.request}"
        seen.add(row.request)


def test_ولا_فصَّ_يملك_ويُدلي_بالدليل_في_الصفّ_نفسه() -> None:
    # من يملك الحكم لا يُعدّ شاهداً على نفسه: خلطُهما هو عين الصلاحيات المتداخلة
    # التي جاء الجدول ليفكّها.
    for row in OWNERSHIP:
        if row.owner is None:
            continue
        assert row.owner not in row.evidence, f"«{row.request}»: {row.owner} مالكٌ وشاهدٌ معاً"


def test_وكل_طلبٍ_يقول_ماذا_يقول_حين_لا_يملك() -> None:
    for row in OWNERSHIP:
        assert row.void_ar.strip(), f"«{row.request}» بلا عبارةِ فراغ"


# ————— القانون الثاني: النوع —————


def test_قانون_النوع_يردّ_الجنس_في_وجه_سؤالٍ_عن_المكان() -> None:
    assert type_fits("مكان", "جنس") is False
    assert type_fits("فعل", "جنس") is False
    assert type_fits("صفة", "جنس") is False
    assert type_fits("جنس", "جنس") is True


def test_ولا_يردّ_إقراراً_بجهلٍ_في_وجه_أي_طلب() -> None:
    for row in OWNERSHIP:
        for kind in ALWAYS_ALLOWED:
            assert type_fits(row.request, kind), (
                f"«{row.request}» ردّ «{kind}» — ومنعُه من الإقرار يدفعه إلى الاختلاق"
            )


def test_ووسم_الجواب_خزانتُه_لا_حروفُه() -> None:
    syntax = Syntax()
    # «مدينة» جوابُ جنسٍ حين تخرج من خزانة الأجناس، وإن كان لفظها لفظَ مكان.
    # وقد جُرّب قياسُها بلفظها فسقط «شو دمشق؟ ← مدينة» — وهو صواب.
    assert syntax.answer_kind("مدينه", "جنس") == "جنس"
    assert syntax.answer_kind("سريع", "صفة") == "صفة"
    assert syntax.answer_kind("يطير", "فعل") == "فعل"


# ————— القانون الأول: الفراغ —————


def test_لا_خزانةَ_عنده_للمكان_ولا_للزمان_ولا_للأشخاص() -> None:
    syntax = Syntax()
    for request in ("مكان", "زمان", "شخص", "رأي", "اختيار", "حال"):
        assert syntax.store_for(request) is None, f"«{request}» وُجدت له خزانة"
        assert void_is_final(request), f"«{request}» فراغُه غير نهائي"


def test_والسببُ_خرج_من_هذه_القائمة_في_الطور_الثاني() -> None:
    """«سبب» كان بلا خزانة، فصارت له.

    ويُثبَّت هنا صريحاً لا ليُحتفى بالتوسيع، بل لأن الحدّ حين يُزال يجب أن
    يُزال في موضعٍ واحد معلوم: لو بقي هذا الاختبار يقول «لا خزانة» لصار حارساً
    يمنع بناءً قائماً.
    """
    syntax = Syntax()
    assert syntax.store_for("سبب") == "سبب", "فُتحت له خزانة"
    # والفراغُ يبقى نهائياً: فتحُ الخزانة لا يُبيح لغير مالكها أن يملأها
    assert void_is_final("سبب"), "وفراغُها نهائيٌّ كما كان"


def test_وجوابُ_الفراغ_بلسان_الطلب_لا_بلسانٍ_عام() -> None:
    assert "وين" in void_answer("مكان")
    assert "إيمتى" in void_answer("زمان")
    assert "ليش" in void_answer("سبب")
    assert void_answer("مكان") != void_answer("فعل")


def test_ولا_خزانةَ_للغد_ولا_للأمس_وفراغُهما_مختلفٌ() -> None:
    """فراغٌ نهائي بطبيعته لا بنقصٍ يُسَدّ لاحقاً — كالمكان والزمان والأشخاص،
    لكن بلسانٍ يخصّه: الغد لم يحدث، والأمس لا سجلّ له منفصلاً عن اليوم.
    """
    syntax = Syntax()
    for request in ("مستقبل", "أمس"):
        assert syntax.store_for(request) is None, f"«{request}» وُجدت له خزانة"
        assert void_is_final(request), f"«{request}» فراغُه غير نهائي"
    assert "ما صار" in void_answer("مستقبل")
    assert "قبل اليوم" in void_answer("أمس")
    assert void_answer("مستقبل") != void_answer("أمس")


# ————— القانون الثالث: الغريزة —————


def test_الغريزة_لا_تتكلّم_ما_دام_ثمّة_طلب() -> None:
    for request in ("جنس", "صفة", "فعل", "مكان", "عدد", "تصديق"):
        assert instinct_may_speak(request) is False, f"«{request}» سُمح فيه للغريزة"
    assert instinct_may_speak("تحية") is True
    assert instinct_may_speak("حديث") is True


# ————— استخراج الطلب: مالكٌ واحد —————


def test_النحو_يفرّق_شو_من_شو_يعمل() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x11))

    def of(text: str) -> str:
        percept = lexicon.perceive(text, False)
        return syntax.request(percept, syntax.parse(percept))

    assert of("شو الفسطاق؟") == "جنس"
    assert of("شو يعمل الفسطاق؟") == "فعل"
    assert of("وين الفسطاق؟") == "مكان"
    assert of("كيف الفسطاق؟") == "صفة"
    assert of("كيفك؟") == "حال"
    assert of("ليش الفسطاق كبير؟") == "سبب"
    assert of("مرحبا") == "تحية"


def test_والغد_يتقدّم_على_الجلسة_والأمس_ليس_جلسةً_ثانية() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x11))

    def of(text: str) -> str:
        percept = lexicon.perceive(text, False)
        return syntax.request(percept, syntax.parse(percept))

    assert of("شو رح نحكي بكرا؟") == "مستقبل"
    assert of("شو صار امبارح؟") == "أمس"
    # وظاهرُها جلسةٌ («قلتلي»)، لكن «بكرا» تكشف أن لا معنى للسؤال بعد
    assert of("شو قلتلي بكرا؟") == "مستقبل"
    # ويبقى «جلسة» كما كان لِما لا غدَ فيه ولا أمس
    assert of("شو قلتلك قبل شوي؟") == "جلسة"


# ————— وأخيراً: في زبير كاملاً —————
# جدولٌ صحيح غير موصولٍ لا ينفع، وهذه الأربعة هي أعطاب الامتحان بعينها.


async def test_وين_لا_يُجاب_بجنسٍ() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الكنكارو حيوان"], "وين الكنكارو؟")
        assert "حيوان" not in out.text, f"قال «{out.text}»"
        assert "وين" in out.text or "أين" in out.text, f"لم يُقرّ بلسان الطلب: «{out.text}»"


async def test_شو_يعمل_لا_يُجاب_بجنسٍ() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الفسطاق مرنجل"], "شو يعمل الفسطاق؟")
        assert "مرنجل" not in out.text, f"قال «{out.text}»"


async def test_كيفك_تُجيبها_الجزيرة_لا_خزانةُ_الحقائق() -> None:
    """وجوابُها فراغُها المحايد لا عبارةٌ عن حاله (مبدأ «لا تمثيل»، 2026-10-18) — ولا تهرّبٌ عن العالم («ما وصلني شي عن هيك»)."""
    for seed in SEEDS:
        out = await after_teaching(seed, [], "كيفك؟")
        assert out.text in {void_answer("حال", shami=True), void_answer("حال", shami=False)}, out.text
        assert not EVASION.search(out.text), f"قال «{out.text}»"


async def test_ولا_تحيةَ_في_وجه_سؤال() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["المرنجل أداة"], "شو المرنجل؟")
        assert not GREETING.search(out.text), f"قال «{out.text}»"


async def test_بكرا_لا_يُجاب_من_جلسته_ولا_يُخترَع_له_جواب() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الفسطاق مرنجل"], "شو رح نحكي بكرا؟")
        assert "ما صار" in out.text or "لم يحدث" in out.text, f"لم يُقرّ بلسان «مستقبل»: «{out.text}»"
        assert "مرنجل" not in out.text and "فسطاق" not in out.text, (
            f"خلط جلستَه الحاضرة بسؤالٍ عن غدٍ لم يحدث: «{out.text}»"
        )


async def test_امبارح_لا_يُخلَط_بجلسة_اليوم() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الفسطاق مرنجل"], "شو صار امبارح؟")
        assert "قبل اليوم" in out.text, f"لم يُقرّ بلسان «أمس»: «{out.text}»"
        assert "فسطاق" not in out.text, (
            f"أجاب من جلسة اليوم عن سؤالٍ عن الأمس: «{out.text}»"
        )
