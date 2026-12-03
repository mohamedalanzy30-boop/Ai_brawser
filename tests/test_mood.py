"""مزاجه: يتراكم بما شعر به وبأحكام أبيه، ويتلاشى بالوقت الجداري، ويُهدَّأ بالنوم ويُحفَظ — **ولا يُقال بعبارة**.

وكان له جوابٌ عن «كيفك؟» من قوائم (`Insula.how_am_i`): «منيح، الحمدلله»، «تعبان شوي»، «مبسوط»، «مضايق شوي»، «لأنك صحّحتلي…»،
«غبت عني ٣ أيام» — تُختار بعتباتٍ على الأرقام. حُذف كلُّه بمبدأ «لا تمثيل، فقط آليات» (2026-10-18): قوائمُ عباراتٍ تُختار بالحالة.
والمزاجُ نفسُه قانونٌ رقميّ باقٍ، يعمل في الأثر وفي «دماغه»، وهذا الملف يحرسه.
"""

from __future__ import annotations

import json
import math

from tests.conftest import newborn
from zubair.brain.core.ownership import void_answer
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import Feedback
from zubair.brain.lobes.emotion import Feelings
from zubair.brain.lobes.limbic import (
    MOOD_HALF_LIFE_MS,
    Insula,
    Mood,
)

#: لحظةٌ واقعية بالمللي ثانية: الوقت في المزاج جدارٌ حقيقيّ لا عدّاد نبضات
T0 = 1_780_000_000_000.0
HOUR = 60 * 60 * 1000.0

#: فراغُ مالك «حال» بلهجتيه — جوابُ «كيفك؟» المحايد
STATE_VOID = frozenset({void_answer("حال", shami=True), void_answer("حال", shami=False)})


def _feelings(joy: float = 0.0, sad: float = 0.0) -> Feelings:
    basic = {"سعادة": joy, "حزن": sad, "خوف": 0.0, "غضب": 0.0, "اشمئزاز": 0.0, "مفاجأة": 0.0}
    complex_ = {"فخر": 0.0, "ذنب": 0.0, "غيرة": 0.0, "حنين": 0.0}
    return Feelings(basic=basic, complex=complex_, dominant=None)


# ————— المزاج يتراكم —————


def test_المزاج_يتراكم_بنبضاتٍ_لا_يقفز_بنبضةٍ_واحدة() -> None:
    mood = Mood()
    mood.observe(T0, _feelings(joy=0.8))
    assert 0 < mood.valence < 0.15, f"نبضةٌ واحدة تحرّكه خطوةً صغيرة: {mood.valence}"

    for i in range(1, 25):
        mood.observe(T0 + i * 1000, _feelings(joy=0.8))
    assert mood.valence > 0.6, f"ومن استمرّ سعيداً تراكم مزاجُه: {mood.valence}"
    assert mood.valence <= 0.8, "ولا يتجاوز ما يشعر به فعلاً"


def test_المزاج_يتلاشى_بالوقت_الحقيقي_لا_بعدد_النبضات() -> None:
    mood = Mood()
    for i in range(30):
        mood.observe(T0 + i * 1000, _feelings(joy=0.8))
    settled = mood.valence

    # نبضةٌ هادئة بعد نصف عمرٍ كامل: لا شعور يُبقيه، والوقت يأخذ نصفه
    mood.observe(T0 + 30_000 + MOOD_HALF_LIFE_MS, _feelings())
    assert mood.valence < settled * 0.55, f"{mood.valence} من {settled}"

    # ونبضاتٌ كثيرة في ثانيةٍ واحدة لا تُفنيه: الزمن جداريّ
    quick = Mood()
    for i in range(30):
        quick.observe(T0 + i * 1000, _feelings(joy=0.8))
    before = quick.valence
    quick.observe(T0 + 31_000, _feelings())
    assert quick.valence > before * 0.8


def test_النوم_يهدّئ_المزاج_ولا_يمحوه() -> None:
    mood = Mood()
    for i in range(30):
        mood.observe(T0 + i * 1000, _feelings(joy=0.8))
    before = mood.valence
    mood.on_sleep()
    assert 0 < mood.valence < before
    assert abs(mood.valence - before / 2) < 1e-9


def test_حكمٌ_جديد_يُضعف_السبب_المعاكس() -> None:
    mood = Mood()
    for _ in range(4):
        mood.verdict(T0, +1.0)
    praised = mood.praised
    assert praised > 0.6

    mood.verdict(T0, -1.0)
    assert mood.praised < praised, "من صُحِّح الآن لا يُنسَب مزاجه إلى رضا قديم"
    assert mood.corrected > 0


def test_المزاج_يتحمّل_مدخلاً_عطباً_ولا_يخرج_رقماً_غير_محدود() -> None:
    mood = Mood()
    mood.observe(math.nan, _feelings(joy=math.inf), away_ms=math.inf)
    mood.verdict(math.nan, math.nan)
    for value in (mood.valence, mood.praised, mood.corrected, mood.gap_ms):
        assert math.isfinite(value)
    assert mood.gap_told, "وغيابٌ لا نهائي ليس قياساً: وليدٌ لم يرَ أباه لا يشتاق"


# ————— الحفظ —————


def test_المزاج_يُحفَظ_ويُستعاد_ودماغٌ_قديم_بلا_مزاجٍ_يُفتح_محايداً() -> None:
    insula = Insula()
    for i in range(20):
        insula.mood.observe(T0 + i * 1000, _feelings(joy=0.7))
    insula.mood.verdict(T0, +1.0)

    fresh = Insula()
    fresh.load(json.loads(json.dumps(insula.save())))
    assert abs(fresh.mood.valence - insula.mood.valence) < 1e-9
    assert abs(fresh.mood.praised - insula.mood.praised) < 1e-9

    # دماغٌ محفوظ قبل المزاج، وفيه سجلُّ شكوى وعدّادُ عباراتٍ محذوفة: يُفتح محايداً ولا ينكسر
    old = Insula()
    old.load({"said": ["تعبت"], "asked": 7})
    assert old.mood.valence == 0
    assert "asked" not in old.save(), "عدّادُ عبارات «كيفك؟» المحذوفة لا يُكتب ثانيةً"


# ————— في الدماغ كلّه: أحكامُ أبيه تحرّك مزاجه، و«كيفك؟» لا تُجاب بعبارة —————


async def test_من_رضي_عنه_أبوه_مراراً_ارتفع_مزاجه_ولم_يقله() -> None:
    child = await newborn()
    for _ in range(5):
        await child.hear("شو الفيل؟")
        await child.judge(Feedback(verdict="praise"))
    assert child.insula.mood.valence > 0.25 and child.insula.mood.praised > 0.5, "الشاهد: المزاجُ تحرّك حقاً"

    out = await child.hear("كيفك؟")
    assert out.text in STATE_VOID, out.text


async def test_من_صحّحه_أبوه_مراراً_انخفض_مزاجه_ولم_يقله() -> None:
    child = await newborn()
    for _ in range(6):
        await child.hear("شو الفيل؟")
        await child.judge(Feedback(verdict="correct", correction="حيوان"))
    assert child.insula.mood.corrected > 0.5, "الشاهد: سببُ انزعاجه مسجَّل"

    said = [(await child.hear(ask)).text for ask in ("كيفك؟", "كيفك", "كيف حالك؟")]
    assert all(text in STATE_VOID for text in said), said


async def test_جوابه_عن_حاله_لا_يقرّ_بجهلٍ_عن_العالم() -> None:
    """حارس `ans-10` من طرفٍ آخر: «كيفك؟» سؤالٌ عن نفسه لا عن العالم، فلا يُجاب «ما وصلني شي عن هيك» — يُجاب بفراغ مالكه."""
    child = await newborn()
    for text in ("كيفك؟", "كيفك", "كيف حالك؟"):
        out = await child.hear(text)
        for banned in ("ما بعرف", "ما وصلني", "ما عندي معلومة"):
            assert banned not in out.text, (text, out.text)


async def test_المزاج_يبقى_بعد_إغلاق_التطبيق_وفتحه() -> None:
    store = MemoryStorage()
    child = await newborn(storage=store)
    for _ in range(5):
        await child.hear("شو الفيل؟")
        await child.judge(Feedback(verdict="praise"))
    before = child.insula.mood.valence
    assert before > 0.25
    await child.save()

    from zubair.brain.brain import Zubair

    reopened = await Zubair.create(storage=store, seed=0xABC123)
    assert abs(reopened.insula.mood.valence - before) < 1e-6
    assert reopened.insula.mood.praised > 0.5
