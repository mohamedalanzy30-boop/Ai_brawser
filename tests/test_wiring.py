"""————— اختبار التوصيل: أن يصل ما يُحسَب إلى مَن يستعمله —————

سأل الأب: «هل الفصوص لا تعمل بشكل منطقي؟». فتُتُبِّع كلُّ ما يُخرجه كل فص وأين
يُستهلَك، فوُجدت أربعة مواضع يُحسَب فيها شيءٌ ثم **لا يستقبله أحد**. وفصٌّ لا
يُقرأ خرجُه ليس فصاً بل حسابٌ يُهدَر:

  ١) الجواب كان يبحث في «الجنس» دائماً مهما سأل الأب. فصار زبير يحفظ صفةَ
     الشيء وفعله ثم لا يستطيع إخراجهما أبداً — وحفظٌ لا يُستخرَج ليس معرفة.
  ٢) «القطة صغيرة» كان المصنِّف يقرؤها **تصحيحاً**، والنحو يقول «خبرٌ تامّ»،
     فيسقط الدرس. رأيُ النحو في البنية أوثق من تصنيفٍ متعلَّم.
  ٣) الهدف يُحسَب في كل نبضة ثم يُعرَض ولا يُغيّر قراراً.
  ٤) الأذن والجسد يُفرَزان في المهاد ثم لا يستقبلهما فصٌّ واحد.

وهذه اختباراتها، وكلها تسأل سؤالاً واحداً: **هل وصل؟**
"""

from __future__ import annotations

import time

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.core.npu import cpu_compute
from zubair.brain.core.ownership import OWNERSHIP
from zubair.brain.core.senses import RawAudio, RawTouch
from zubair.brain.core.tensor import Rng, vec
from zubair.brain.core.types import STRATEGIES
from zubair.brain.lobes.basal_ganglia import STATE_DIM, BasalGanglia
from zubair.brain.lobes.emotion import Emotion, Heard
from zubair.brain.lobes.parietal import RELATION_KINDS
from zubair.brain.lobes.prefrontal import GOAL_FITS, InhibitContext, Prefrontal
from zubair.brain.lobes.syntax import Syntax

# ————— ١) السؤال يختار العلاقة —————
#
# وكانت هنا `relation_for` و`answer_fits`: تقرآن نوع السؤال من نوع الاستفهام،
# وتقرّران صلاحية الجواب بقوائم أصنافٍ. وقد حُذفتا لأنهما صارتا سلطةً ثانيةً على
# السؤال نفسه بجانب جدول الملكية — وذاك عين الصلاحيات المتداخلة.


def test_كل_طلبٍ_يُبحث_في_خزانته_هو() -> None:
    syntax = Syntax()
    assert syntax.store_for("جنس") == "جنس", "«شو» يطلب الجنس"
    assert syntax.store_for("صفة") == "صفة", "و«كيف» يطلب الصفة"
    assert syntax.store_for("فعل") == "فعل", "و«شو يعمل» يطلب الفعل"
    assert syntax.store_for("عدد") == "عدد"
    assert syntax.store_for("مكان") is None, "ولا أمكنةَ عنده فيُقرّ بجهله"
    assert syntax.store_for("سبب") == "سبب", "و«ليش» صارت له خزانةٌ في الطور الثاني"
    assert syntax.store_for("رأي") is None, "ولا رأيَ عنده بعد"
    assert syntax.store_for("حديث") == "جنس", "وغير السؤال يُقرأ على الجنس"


async def test_يُخرِج_ما_حفظه_بالعلاقة_التي_حُفظ_بها() -> None:
    zubair = await newborn(0x55, heritage=True)
    await zubair.hear("القطة حيوان")
    await zubair.hear("القطة صغيرة")
    await zubair.hear("القطة تأكل")

    known = [f.object for f in zubair.facts if f.subject == "قطه"]
    assert "حيوان" in known and "صغيره" in known, f"يحفظ الجنس والصفة معاً ({'، '.join(known)})"

    genus = await zubair.hear("شو القطة؟")
    assert "حيوان" in genus.text, f"«شو» يُجاب بالجنس: «{genus.text}»"

    manner = await zubair.hear("كيف القطة؟")
    assert "صغيرة" in manner.text or "صغيره" in manner.text, (
        f"و«كيف» يُجاب بالصفة: «{manner.text}»"
    )
    assert "حيوان" not in manner.text, "ولا يُجاب بجنسها"


# ————— ٢) البنية أوثق من التصنيف —————


@pytest.mark.parametrize(
    ("lesson", "subject", "obj"),
    [
        ("القطة صغيرة", "قطه", "صغيره"),
        ("الفيل ضخم", "فيل", "ضخم"),
        ("البحر أزرق", "بحر", "ازرق"),
    ],
)
async def test_جملةٌ_خبرية_تامّة_تُحفَظ_ولو_أخطأ_المصنِّف_قصدها(
    lesson: str, subject: str, obj: str
) -> None:
    # «القطة صغيرة» كان المصنِّف يقرؤها تصحيحاً، فلا يُحفظ منها شيء — والنحو يقول
    # عنها «اسمية · علاقة صفة»، أي خبرٌ تامّ الطرفين بلا نفي.
    zubair = await newborn(0x55, heritage=True)
    await zubair.hear(lesson)
    known = [f.object for f in zubair.facts if f.subject == subject]
    assert obj in known, f"«{lesson}» درسٌ يُحفظ ({'، '.join(known) or 'لا شيء'})"


async def test_والنفي_يبقى_نفياً_لا_تعليماً() -> None:
    zubair = await newborn(0x31BB, heritage=True)
    await zubair.hear("القطة حيوان")
    first = next((f for f in zubair.facts if f.subject == "قطه"), None)
    before = first.confidence if first else 0
    await zubair.hear("القطة ليست حيوان")
    second = next((f for f in zubair.facts if f.subject == "قطه"), None)
    after = second.confidence if second else 0
    assert after < before, f"النفي يهدم لا يبني ({before:.2f} ← {after:.2f})"


# ————— ٣) الهدف يوجّه —————


def test_لكل_هدف_استجاباتٌ_توافقه() -> None:
    assert "ASK_QUESTION" in GOAL_FITS["LEARN"], "مَن يتعلّم يسأل"
    assert "ANSWER_MEMORY" in GOAL_FITS["ANSWER"], "ومَن يُجيب يُجيب"
    assert "GREET_BACK" in GOAL_FITS["BOND"], "ومَن يقترب يُحيّي"
    assert "ACKNOWLEDGE" in GOAL_FITS["REST"], "ومَن يستريح يُقصّر"
    assert "ASK_QUESTION" not in GOAL_FITS["REST"], "ولا يسأل المتعب"


def test_ميل_الهدف_يُزيح_الاختيار_فعلاً_ولا_يُلغي_المخالف() -> None:
    ganglia = BasalGanglia(Rng(0x2F2F))
    state = vec(STATE_DIM)
    state.fill(0.1)
    compute = cpu_compute()

    # مولّدٌ واحد لكل القياس لا مولّدٌ ببذرةٍ جديدة في كل دورة: بذورٌ متتالية في
    # xorshift تُعطي أوائل متقاربة، فتخرج المئتان قرعةً واحدة مكرّرة لا مئتين.
    def count_with(bias: object = None) -> int:
        rng = Rng(0x5EED)
        asked = 0
        for _ in range(400):
            # حرارة معتبرة: عندها يبقى الاستكشاف حيّاً فيُقاس الميل لا الحسم
            out = ganglia.select(state, STRATEGIES, 1.2, rng, compute, bias)  # type: ignore[arg-type]
            if out.strategy == "ASK_QUESTION":
                asked += 1
        return asked

    neutral = count_with()
    leaning = count_with(lambda s: 0.3 if s == "ASK_QUESTION" else 0.0)
    assert leaning > neutral, f"الميل يرفع نصيب ما يوافق الهدف ({neutral} ← {leaning} من ٤٠٠)"
    assert leaning < 400 * 0.9, f"ولا يحسم: المخالف يبقى ممكناً ({400 - leaning} من ٤٠٠)"


def test_والكبح_يبقى_كبحاً_الهدف_لا_يُبيح_ممنوعاً() -> None:
    prefrontal = Prefrontal()
    allowed = prefrontal.inhibit(
        STRATEGIES,
        InhibitContext(
            intent="GREET",
            asked_recently=[],
            last_strategies=[],
            has_fact=False,
            has_generalization=False,
            recall_score=0,
            vocab=300,
            unknown_count=0,
            fact_confidence=0,
            generalize_strength=0,
            lesson_landed=False,
            rule_to_test=False,
            ambiguous_choice=False,
            asks_knowledge=False,
            answer_ready=False,
        ),
    )
    assert "ANSWER_MEMORY" not in allowed, "جوابٌ بلا حقيقة ممنوع مهما كان هدفه"


# ————— ٤) الأذن والجسد يصلان —————


def test_الصوت_العالي_المجهول_يُفزعه_والمألوف_يُطمئنه() -> None:
    startled = Emotion()
    startled.heard(Heard(loudness=0.9, familiarity=0.05, harsh=True))
    assert startled.feelings.basic["خوف"] > 0.3, (
        f"الضجيج العالي يُخيف ({startled.feelings.basic['خوف']:.2f})"
    )

    soothed = Emotion()
    soothed.heard(Heard(loudness=0.4, familiarity=0.9, harsh=False))
    assert soothed.feelings.basic["سعادة"] > 0.2, (
        f"والصوت المألوف يُطمئن ({soothed.feelings.basic['سعادة']:.2f})"
    )
    assert soothed.feelings.basic["خوف"] == 0, "ولا يُخيف"


async def test_ما_تسمعه_أذنه_يبلغ_حوفيّه_في_النبضة() -> None:
    zubair = await newborn(0x6C1A, heritage=True)
    at = time.time() * 1000

    # ضجيج عالٍ: موجة عشوائية قوية
    samples = (((np.arange(2048) * 7919) % 211) / 105 - 1).astype(np.float32)
    audio = RawAudio(samples=samples, sample_rate=16000)

    before = zubair.mood.basic["خوف"]
    for i in range(6):
        zubair.listen(audio, at + i * 60)
    out = await zubair.hear("مرحبا", at + 400)

    lobes = [step.lobe for step in out.trace]
    assert "auditoryCortex" in lobes, f"أثر النبضة يذكر ما سمعه: {'، '.join(lobes)}"
    assert zubair.mood.basic["خوف"] >= before, "وما سمعه بلغ مشاعره"


async def test_وما_يحسّه_جسده_يُذكَر_في_نبضته() -> None:
    zubair = await newborn(0x7D3B, heritage=True)
    at = time.time() * 1000
    touch = RawTouch(x=0.5, y=0.5, force=0.7, duration_ms=800)
    for i in range(4):
        zubair.feel(touch, None, at + i * 80)

    out = await zubair.hear("مرحبا", at + 400)
    lobes = [step.lobe for step in out.trace]
    assert "somatosensory" in lobes, f"أثر النبضة يذكر ما حسّه: {'، '.join(lobes)}"


# ————— ولا قائمةَ تُكتب مرّتين —————


def test_نوع_العلاقة_يُعرَّف_في_موضع_واحد() -> None:
    syntax = Syntax()
    # كل خزانةٍ يُحيل إليها طلبٌ يجب أن تكون علاقةً يعرفها الجُداري فعلاً
    for row in OWNERSHIP:
        store = syntax.store_for(row.request)
        if store is None:
            continue
        assert store in RELATION_KINDS, (
            f"«{row.request}» يُبحث له في «{store}» وليست خزانةً عند الجُداري"
        )
