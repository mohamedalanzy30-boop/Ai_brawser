"""————— اختبار نموذجه الذاتي: ما يقوله عن نفسه يطابق ما فيه —————

والوعدُ الذي يحرسه هذا الملف ثلاثة، لا واحد:

 ١) **الصدق**: كل رقمٍ يقوله عن نفسه هو رقمُ دماغه لحظةَ السؤال — مجموعُ
    مصادر معرفته يساوي معرفتَه كلَّها، ويرتفع إن تعلّم.
 ٢) **الامتناع في موضعه**: سُئل هل يشعر فلا يجزم بنعم ولا بلا — ولا عبارةَ مكتوبةً عن وعيه (كانت «ما بعرف إذا بحس…»،
    حُذفت بمبدأ «لا تمثيل»، 2026-10-18): يُقال فراغُ مالك «ذات» المحايد.
 ٣) **القراءة لا الكتابة**: أن يصف نفسه لا يغيّر منه شيئاً — وهذا درسُ
    `self_judge` الذي كسر بندين من الامتحان لأن ذكرى دخلت الحُصين.
"""

from __future__ import annotations

from conftest import newborn

from zubair.brain.core.hunger import Gap, HungerReport
from zubair.brain.core.ownership import void_answer
from zubair.brain.core.selfmodel import (
    NAMED_GAPS,
    SelfReport,
    about_me_ar,
    answer_ar,
    knows_ar,
    lacks_ar,
    provenance_ar,
    provenance_of_ar,
    report_of,
)
from zubair.brain.core.types import GrowthMetrics

CLOCK = 1_700_000_000_000.0
LESSONS = ("القطة حيوان", "الشمس نجم", "حلب مدينة")


def report(**over: object) -> SelfReport:
    """تقريرٌ صنعته اليد: كل حقلٍ يُحدَّد ولا يُستنتَج."""
    base: dict[str, object] = {
        "facts": 0, "from_father": 0, "inherited": 0, "read": 0,
        "gaps": 0, "wanted": (), "hunger": 0.0, "permitted": False,
        "facts_alone": 0, "lessons": 0, "sleeps": 0, "unit": "cpu",
    }
    base.update(over)
    return SelfReport(**base)  # type: ignore[arg-type]


# ————— ١) الصدق —————


async def test_مجموع_مصادر_معرفته_يساوي_معرفته_كلها() -> None:
    child = await newborn(0x5E1F)
    clock = CLOCK
    for line in LESSONS:
        await child.hear(line, clock)
        clock += 45_000
    mine = child.self_report()
    assert mine.facts > 0
    assert mine.from_father + mine.inherited + mine.read == mine.facts


async def test_وما_يقوله_يرتفع_بما_تعلّمه() -> None:
    child = await newborn(0x5E1F)
    before = child.self_report().facts
    await child.hear("الوردة زهرة", CLOCK)
    assert child.self_report().facts > before


async def test_والوليد_يقرّ_بأنه_لا_يعرف_شيئاً() -> None:
    child = await newborn(0x5E1F)
    mine = child.self_report()
    assert mine.facts == 0
    assert "ما بعرف شي" in knows_ar(mine, shami=True)
    assert "لا أعرف شيئاً" in knows_ar(mine, shami=False)


def test_والأجزاء_الصفرية_لا_تُقال() -> None:
    only_father = knows_ar(report(facts=4, from_father=4), shami=True)
    assert "4" in only_father
    assert "ورثت" not in only_father and "قريت" not in only_father


def test_وما_قرأه_وحده_يُقال_إنه_لا_يجزم_به() -> None:
    said = provenance_ar(report(facts=5, from_father=2, read=3), shami=True)
    assert "يقين" in said  # ما علّمه أبوه
    assert "ما بجزم" in said  # ما قرأه وحده: ظنٌّ لا يقين


def test_وأشدّ_ما_يشتهي_يُسمّى_والباقي_يُذكَر_عدداً() -> None:
    wanted = ("حيوان", "نجم", "مدينة", "فاكهة", "زهرة")
    said = lacks_ar(report(gaps=9, wanted=wanted[:NAMED_GAPS]), shami=True)
    assert "9" in said
    assert all(word in said for word in wanted[:NAMED_GAPS])
    assert all(word not in said for word in wanted[NAMED_GAPS:])


def test_ولا_فجوة_تُقال_حيث_لا_فجوة() -> None:
    said = lacks_ar(report(gaps=0), shami=True)
    assert "ما في كلمة" in said


def test_والتقرير_يُركَّب_من_أرقام_الدماغ_بلا_زيادة() -> None:
    metrics = GrowthMetrics(
        ticks=10, lessons=6, vocab=30, facts=9, facts_inherited=2, facts_from_father=4,
        facts_read=3, objects_seen=0, episodes=0, episodes_protected=0,
        questions_asked=1, recent_accuracy=0.5, previous_accuracy=0.4, sleeps=2,
    )
    hunger = HungerReport(
        value=0.7, open=12,
        wants=tuple(Gap(w, w, "x", 1.0) for w in ("أ", "ب", "ج", "د")),
        permitted=True, facts_alone=3, said="",
    )
    mine = report_of(metrics, hunger, "npu")
    assert (mine.facts, mine.from_father, mine.inherited, mine.read) == (9, 4, 2, 3)
    assert (mine.gaps, mine.hunger, mine.permitted, mine.facts_alone) == (12, 0.7, True, 3)
    assert mine.wanted == ("أ", "ب", "ج")  # NAMED_GAPS لا أكثر
    assert (mine.lessons, mine.sleeps, mine.unit) == (6, 2, "npu")


# ————— ٢) الامتناع في موضعه —————


def test_وسُئل_عن_شعوره_فلا_جوابَ_مكتوباً_له() -> None:
    """كلُّ أنواع السؤال عن شعوره بلا جوابٍ هنا (None): يقول مالكُها فراغَه — لا نفيٌ ولا إثباتٌ ولا تساؤلٌ مكتوب."""
    for kind in ("feels", "felt", "feeling_of", "bond", "cause", "why"):
        for shami in (True, False):
            assert answer_ar(report(facts=3, from_father=3), kind, shami=shami) is None, kind  # type: ignore[arg-type]


def test_والجواب_الجامع_يجمع_ما_يعرف_وما_يجهل_لا_ما_يشعر() -> None:
    said = about_me_ar(report(facts=3, from_father=3, gaps=2, wanted=("حيوان",)), shami=True)
    assert "بعرف 3" in said and "حيوان" in said
    assert "بحس" not in said


# ————— في زبير كاملاً: من السؤال إلى الجواب —————
#
# وحدةٌ صحيحة غير موصولة لا تنفع (درسُ جدول الملكية). فهذه تسأله بالمسار الحقيقي.


async def taught_child(seed: int = 0x5E1F):
    child = await newborn(seed)
    clock = CLOCK
    for line in LESSONS:
        await child.hear(line, clock)
        clock += 45_000
    return child, clock


async def test_سؤاله_عن_معرفته_يُجاب_من_عدّه_لا_من_خزانة() -> None:
    child, clock = await taught_child()
    out = await child.hear("شو بتعرف؟", clock)
    assert out.kind == "answer" and out.rank == "يقين"
    assert f"{child.self_report().facts}" in out.text
    assert "ما بعرف شو هاد" not in out.text  # جوابُ سؤالٍ لم يُطرح


async def test_ومن_علّمه_يُقال_ولا_يُسأل_عن_شخصٍ_ثالث() -> None:
    child, clock = await taught_child()
    out = await child.hear("مين علمك؟", clock)
    assert "بابا علّمني" in out.text or "أبي علّمني" in out.text
    assert "ما بعرف مين" not in out.text


async def test_وهل_يشعر_فراغٌ_محايد_لا_يُوسَم_بيقين() -> None:
    child, clock = await taught_child()
    for ask in ("هل بتحس؟", "هل انت واعي؟"):
        out = await child.hear(ask, clock)
        clock += 45_000
        assert out.kind == "admission", f"«{ask}» لم يُقَل إقراراً: {out.kind}"
        assert out.rank != "يقين", f"وُسم إقرارُ «{ask}» بيقين"
        assert out.text in {void_answer("ذات", shami=True), void_answer("ذات", shami=False)}, out.text
        for claim in ("اي بحس", "ما بحس", "أنا مبسوط", "أنا واعي", "لا أشعر"):
            assert claim not in out.text, f"ادّعى «{claim}»"


async def test_وحدثني_عن_نفسك_لا_يُعلّمه_حقيقةً_مختلقة() -> None:
    """عطبٌ وُجد بالقياس: بنيتُها «حدثني ← نفسك» فحُفظت درساً وهي طلب."""
    child, clock = await taught_child()
    before = {(f.subject, f.object) for f in child.parietal.facts}
    out = await child.hear("حدثني عن نفسك", clock)
    assert "بعرف" in out.text or "أعرف" in out.text
    assert {(f.subject, f.object) for f in child.parietal.facts} == before


async def test_وسؤالٌ_عن_القطة_لا_تسرقه_قاعدة_الذات() -> None:
    """«بتعرف» لفظٌ في الجملتين. الإطارُ المغلق هو ما يفصل بينهما."""
    child, clock = await taught_child()
    for ask in ("شو بتعرف عن القطة؟", "بتعرف القطة؟"):
        out = await child.hear(ask, clock)
        clock += 45_000
        assert "ياهن بابا" not in out.text, f"«{ask}» أُجيب بسرد مصادر معرفته: «{out.text}»"


def test_النحو_يقرأ_سؤاله_عن_نفسه_بإطارٍ_مغلق() -> None:
    from zubair.brain.lobes.syntax import Syntax

    syntax = Syntax()
    kinds = {
        ("شو", "بتعرف"): "knows",
        ("هل", "بتحس"): "feels",
        ("هل", "انت", "واعي"): "feels",
        ("مين", "علمك"): "taught",
        ("حدثني", "عن", "نفسك"): "about",
        # وللمشاعر الأسبقية: «تعرف» فيها لا تجعلها عدّاً
        ("هل", "تعرف", "بتحس"): "feels",
    }
    for tokens, expected in kinds.items():
        assert syntax.self_kind(tokens) == expected, tokens
    # وأيُّ كلمةٍ خارج الإطار تُخرجها من الباب: سؤالٌ عن العالم لا عنه
    for tokens in (("شو", "بتعرف", "عن", "القطه"), ("مين", "علمك", "القطه", "حيوان"), ("شو", "الفسطاق")):
        assert syntax.self_kind(tokens) is None, tokens


# ————— «شو ما بتعرف؟» و«كم شي بتعرف؟» و«مين علّمك الزقفوط؟» —————
#
# ثلاثةٌ كانت تُقرأ ملتبسةً وعدداً وشخصاً، فيُجاب عن سؤالٍ لم يُطرح وجوابُ السؤال الحقيقي
# في دماغه جاهز. وبقيت حراسُها: إطارٌ مغلق لا يسرق سؤالاً عن العالم.


def test_النحو_يقرأ_الثلاثة_الجديدة_ولا_يسرق_سؤالاً_عن_العالم() -> None:
    from zubair.brain.lobes.syntax import Syntax

    syntax = Syntax()
    assert syntax.self_kind(("شو", "ما", "بتعرف")) == "lacks"
    assert syntax.self_kind(("كم", "شي", "بتعرف")) == "knows"
    assert syntax.self_kind(("كم", "بتعرف")) == "knows"
    assert syntax.self_kind(("مين", "علمك", "الزقفوط")) == "taught_of"
    assert syntax.self_subject(("مين", "علمك", "الزقفوط")) == "الزقفوط"

    for tokens in (
        ("ما", "بتعرف"),  # قد تكون تقريراً لا سؤالاً
        ("ما", "بتحس"),
        ("شو", "ما", "بتحس"),  # «ما» مع الشعور ليست سؤالاً عمّا يجهله
        ("كم", "شي"),  # بلا علامة: سؤالٌ عن العالم
        ("كم", "قطه", "عندي"),
        ("شو", "ما", "بتعرف", "عن", "القطه"),
        ("مين", "علمك", "بكرا"),  # غدٌ: فراغُه نهائيّ ولا مصدرَ له
        ("مين", "علمك", "امبارح"),
        ("مين", "علمك", "القطه", "حيوان"),  # كلمتان لا كلمة
    ):
        assert syntax.self_kind(tokens) is None, tokens
        if "علمك" in tokens:
            assert syntax.self_subject(tokens) is None, tokens


async def test_ما_يجهله_يُقال_بأسماء_فجواته() -> None:
    child, clock = await taught_child()
    out = await child.hear("شو ما بتعرف؟", clock)
    assert out.kind == "answer"
    assert "ما بعرف شو هي" in out.text or "لا أعرف ما هو" in out.text
    # وما يجهله حقاً: علّموه «حيوان» ولم يعرف ما الحيوان
    assert "حيوان" in out.text


async def test_وكم_يعرف_يُعدّ_من_عدّه_لا_من_خزانة() -> None:
    child, clock = await taught_child()
    out = await child.hear("كم شي بتعرف؟", clock)
    assert f"{child.self_report().facts}" in out.text
    assert "ما بعرف كم" not in out.text


async def test_ومن_علّمه_حقيقةً_بعينها_يُقال_من_مصدرها() -> None:
    child, clock = await taught_child()
    out = await child.hear("مين علمك القطة؟", clock)
    assert ("بابا علّمني" in out.text or "أبي علّمني" in out.text) and "القطة" in out.text
    # وما لا يعرفه لا يختلق له معلّماً
    out = await child.hear("مين علمك الفسطاق؟", clock + 45_000)
    assert ("ما بعرف" in out.text or "لا أعرف" in out.text) and "أصلاً" in out.text
    assert "بابا علّمني" not in out.text and "أبي علّمني" not in out.text


async def test_ومن_ورث_شيئاً_لا_يقول_إن_أباه_علّمه() -> None:
    """الميراثُ والمقروءُ ليسا كلامَ الأب: الفصلُ بينهما عهدُ المشروع كلُّه."""
    from zubair.brain.core.reading import READ_SOURCE
    from zubair.brain.exam.frontier import _as_read

    child = await newborn(0x5E1F, heritage=True)
    out = await child.hear("مين علمك التفاحة؟", CLOCK)
    assert "الميراث" in out.text and "بابا علّمني" not in out.text and "أبي علّمني" not in out.text

    # `encountered`: ما رآه الأبُ يدخل معرفته (وما قرأه وحده ينتظر في مكتبته — `test_representation.py`)
    await child.absorb([_as_read("الزقفوط", "نبات")], encountered=True)
    stored = child.parietal.lookup("الزقفوط")
    assert stored is not None and stored.taught_by == READ_SOURCE
    out = await child.hear("مين علمك الزقفوط؟", CLOCK + 45_000)
    assert ("قريته" in out.text or "قرأتُه" in out.text) and "بابا علّمني" not in out.text


def test_جملة_المصدر_لكل_مصدر_بلهجتين() -> None:
    for shami in (True, False):
        assert "علّمني" in provenance_of_ar("القطة", "father", shami=shami)
        assert "الميراث" in provenance_of_ar("التفاحة", "heritage", shami=shami)
        assert "قر" in provenance_of_ar("الزقفوط", "read", shami=shami)
        # ومن لا يعرف الموضوع لا يقول إن أحداً علّمه
        unknown = provenance_of_ar("الفسطاق", None, shami=shami)
        assert "أصلاً" in unknown and "علّمني" not in unknown
        # ومصدرٌ لا يُصنَّف يُقرّ بجهله بمن علّمه ولا يُنسَب إلى الأب
        other = provenance_of_ar("س", "other", shami=shami)
        assert "علّمني" in other and ("ما بعرف" in other or "لا أعرف" in other)


# ————— ٣) القراءة لا الكتابة —————


async def test_أن_يصف_نفسه_لا_يغيّر_منه_شيئاً() -> None:
    child = await newborn(0x5E1F)
    clock = CLOCK
    for line in LESSONS:
        await child.hear(line, clock)
        clock += 45_000

    def state() -> tuple[object, ...]:
        return (
            child.ticks,
            len(child.parietal.facts),
            child.hippocampus.count,
            child.appetite.save(),
            child.hunger,
        )

    before = state()
    for _ in range(3):
        child.self_report()
    assert state() == before
