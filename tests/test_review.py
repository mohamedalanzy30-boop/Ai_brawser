"""————— اختبار المراجعة والحَكَم —————

وثلاثة شروطٍ وُضعت على هذا البناء قبل أن يُبنى، فتُختبَر واحداً واحداً:

 ١) ثقةٌ **قابلةٌ للمقارنة**، أو رتبةٌ لا رقم. وقد قِيس الرقم فلم يفصل صوابه عن
    خطئه، فخرجت رتبة — ودعوى الرتبة أن أعلاها أصوبُ من أدناها، وهي دعوى تُكذَّب
    إن كذبت.
 ٢) مراجعةٌ **ذاتُ سلطة**: ثلاثة أفعالٍ لا رابع، ومرورٌ واحد وإعادةٌ واحدة بلا
    تعاود.
 ٣) **سجلٌّ** لكل مراجعة: من قال ماذا، وبأي رتبة، وماذا فعل الأب بعدها.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace

from conftest import newborn

from zubair.brain.core.review import RANK_ORDER, Claim, ReviewInput, rank_of, review
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import Fact, TickOutput
from zubair.brain.lobes.syntax import Syntax

CLOCK = 1_700_000_000_000
SEEDS = (0x5EED, 0x1379, 0x2B17)

HEDGED = re.compile("أتوقّع|بظنّي|أظنّ")


def fact(confidence: float, taught_by: str = "أبوه") -> Fact:
    return Fact(subject="س", object="ص", confidence=confidence, taught_by=taught_by, last_seen_tick=1)


BASE = Claim(fact=fact(0.6), generalized=False, dispute="لا نزاع", seen=False, read=False)


async def after_teaching(seed: int, lessons: Sequence[str], ask: str) -> TickOutput:
    zubair = await newborn(seed, heritage=True)
    clock = float(CLOCK)
    for line in lessons:
        await zubair.hear(line, clock)
        clock += 45_000
    return await zubair.hear(ask, clock)


# ————— الرتبة —————


def test_درس_الأب_الواحد_يقين() -> None:
    assert rank_of(BASE) == "يقين"


def test_والتعميم_ضعيفٌ_مهما_بلغ_شبهُه() -> None:
    assert rank_of(replace(BASE, generalized=True)) == "ضعيف"


def test_والنزاع_القائم_يُسقط_والمنقضي_يُخفض() -> None:
    assert rank_of(replace(BASE, dispute="قائم")) == "ضعيف"
    assert rank_of(replace(BASE, dispute="انقضى")) == "راجح"


def test_وما_هدمه_تصحيح_الأب_لا_يُقال() -> None:
    assert rank_of(replace(BASE, fact=fact(0.24))) == "ضعيف"


def test_وما_لا_حقيقةَ_فيه_ضعيف() -> None:
    assert rank_of(replace(BASE, fact=None)) == "ضعيف"


def test_والرتب_مرتَّبةٌ_ترتيباً_واحداً() -> None:
    assert RANK_ORDER["يقين"] > RANK_ORDER["راجح"]
    assert RANK_ORDER["راجح"] > RANK_ORDER["ضعيف"]


# ————— المراجعة: ثلاث سلطات، مرورٌ واحد، إعادةٌ واحدة —————


def test_ما_لا_يطابق_نوع_الطلب_يُردّ_مرّةً_واحدة() -> None:
    first = review(ReviewInput(request="مكان", rank="يقين", claim=BASE, type_fits=False, is_redo=False))
    assert first.action == "أُعيدت"
    # ولا تعاود: من عاد بغير النوع بعد الردّ سقط. وبلا هذا تصير المراجعة حلقةً
    # لا حَكَماً، وتُعاد الدعوى إلى مالكها إلى ما لا نهاية.
    second = review(ReviewInput(request="مكان", rank="يقين", claim=BASE, type_fits=False, is_redo=True))
    assert second.action == "أُسقطت"


def test_اليقين_يمرّ_والراجح_يُخفَض_والضعيف_يسقط() -> None:
    def of(rank: str) -> str:
        return review(
            ReviewInput(request="جنس", rank=rank, claim=BASE, type_fits=True, is_redo=False)
        ).action

    assert of("يقين") == "أُقرّت"
    assert of("راجح") == "أُخفضت"
    assert of("ضعيف") == "أُسقطت"


def test_ولا_فعلَ_رابع() -> None:
    actions: set[str] = set()
    for rank in ("يقين", "راجح", "ضعيف"):
        for type_fits in (True, False):
            for is_redo in (True, False):
                for claim in (BASE, replace(BASE, fact=None)):
                    actions.add(
                        review(
                            ReviewInput(
                                request="جنس",
                                rank=rank,
                                claim=claim,
                                type_fits=type_fits,
                                is_redo=is_redo,
                            )
                        ).action
                    )
    assert sorted(actions) == sorted(["أُخفضت", "أُسقطت", "أُعيدت", "أُقرّت"])


# (سجلُّ المراجعة — `lobes/arbiter.py` — حُذف 2026-10-13: يُعرَض ولا يقرؤه قرار، وشبكةُ اليقين تتعلّم من الأحكام نفسها.)


# ————— المخرج الثالث: الملتبس —————


def test_النحو_يقول_لم_أحدّد_بدل_أن_يجزم() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x11))

    def of(text: str) -> str:
        percept = lexicon.perceive(text, False)
        return syntax.request(percept, syntax.parse(percept))

    # أداةُ صفةٍ مع فعل استخبار: صفةٌ أم فعل؟
    assert of("كيف بتعمل هالشي؟") == "مُلتبس"
    # إشارةٌ إلى حاضرٍ لا يراه
    assert of("شو هالحكي") == "مُلتبس"
    # شرطٌ لا استفهام
    assert of("وين ما تروح") == "مُلتبس"
    # وما بيّنَ لا يُجعل ملتبساً: الالتباس يُرصَد ولا يُوسَّع
    assert of("شو الفسطاق؟") == "جنس"
    assert of("وين الفسطاق؟") == "مكان"


async def test_جوابُ_الملتبس_سؤالٌ_لا_ترجيح() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الشفنترة أداة"], "كيف بتعمل هالشي؟")
        assert out.kind == "question", f"قال «{out.text}» بنوع {out.kind}"
        assert "أداة" not in out.text, f"رجّح تأويلاً: «{out.text}»"


# ————— ووصلُ كلِّ ذلك في زبير —————


async def test_ما_نُوزع_ثم_استقرّ_يُقال_ظنّاً_لا_جزماً() -> None:
    for seed in SEEDS:
        out = await after_teaching(
            seed,
            ["الدرنبوش فاكهة", "الدرنبوش خضار", "الدرنبوش خضار", "الدرنبوش خضار"],
            "شو الدرنبوش؟",
        )
        assert "خضار" in out.text, f"قال «{out.text}»"
        assert out.rank == "راجح", f"رتبةُ «{out.text}» كانت {out.rank}"
        assert HEDGED.search(out.text), f"جزم بما نُوزع فيه: «{out.text}»"


async def test_وما_لم_يُنازَع_يُقال_جزماً_بلا_بظنّي() -> None:
    for seed in SEEDS:
        out = await after_teaching(seed, ["الزقفوط نبات"], "شو الزقفوط؟")
        assert out.rank == "يقين"
        assert not HEDGED.search(out.text), f"تحفّظ بلا سبب: «{out.text}»"
