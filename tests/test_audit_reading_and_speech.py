"""————— مراجعة ٢٣ سبتمبر، البند الرابع فما بعده: ما بقي رقعةً لم تُختبَر حتى 2026-10-08 —————

كلُّ اختبارٍ هنا يسقط على الشيفرة قبل الرقعة (`docs/audit-2026-09-23-wip.patch`) ويمرّ بعدها — قِيس بإرجاع الرقعة.
ومعظمُها بمسار الأب نفسه (`hear` ثم `judge`/`judge_from_reply`) لا بدالّةٍ داخلية، فالحارسُ هو ما يراه الأب.
"""

from __future__ import annotations

import pytest
from conftest import newborn
from test_perception import circle

from zubair.brain.core.hunger import Appetite, note_reading
from zubair.brain.core.reading import ReadFact
from zubair.brain.core.text import is_wonder, tokenize
from zubair.brain.core.types import Feedback
from zubair.brain.lobes import parietal as P
from zubair.brain.lobes import syntax as S

T0 = 1_700_000_000_000.0
SEEDS = (0xABC123, 0x1379, 0x5EED)


def _facts(z, subject: str) -> dict[str, str]:
    """ما يحفظه عن موضوعٍ في كلِّ خزانة (الغالب)."""
    return {rel: f.object for rel in P.RELATION_KINDS if (f := z.parietal.lookup(subject, rel)) is not None}


# ————— الجُداري —————


def test_هياكل_التفضيل_هي_ما_يُخرجه_التطبيع() -> None:
    """«أعلى/أغلى/أبطأ» تُقرأ ترتيباً: هيكلُها بعد التطبيع في قوائم التفضيل."""
    for word, table in (("أعلى", P.ASCENDING_COMPARATIVES), ("أغلى", P.ASCENDING_COMPARATIVES), ("أبطأ", P.DESCENDING_COMPARATIVES)):
        skeleton = S.skeleton_of(tokenize(word)[0])
        assert skeleton in table, f"{word} ← {skeleton}"


async def test_الجبل_أعلى_من_البيت_يُفاضَل_بها() -> None:
    z = await newborn()
    await z.hear("الجبل أعلى من البيت", T0)
    out = await z.hear("مين أعلى، الجبل ولا البيت؟", T0 + 45_000)
    assert "الجبل" in out.text and "أفاضل" not in out.text, out.text


def test_كتابٌ_يوافق_الأب_لا_يأخذ_الحقيقة_منه() -> None:
    p = P.Parietal()
    p.learn_fact("خبنتر", "نبات", 1, "أبوه", "جنس")
    before = p.lookup("خبنتر", "جنس")
    assert before is not None
    confidence = before.confidence
    p.learn_fact("خبنتر", "نبات", 2, P.READ_MARK, "جنس")
    after = p.lookup("خبنتر", "جنس")
    assert after is not None and after.taught_by == "أبوه", "مصدرُ الأب يبقى"
    assert after.confidence == confidence, "ولا يشتري التكرارُ من كتابٍ رتبةً"


def test_مصدر_البديل_يُحفَظ_ويُستعاد() -> None:
    p = P.Parietal()
    p.learn_fact("خبنتر", "حيوان", 1, "أبوه", "جنس")
    p.learn_fact("خبنتر", "نبات", 2, P.READ_MARK, "جنس")
    again = P.Parietal()
    again.load(p.save())
    assert again.holds("خبنتر", "نبات", "جنس", P.READ_MARK), "البديلُ مقروءٌ بعد إعادة الفتح لا «أبوه»"
    assert not again.holds("خبنتر", "نبات", "جنس", "أبوه")


async def test_قراءةُ_ما_في_الميراث_تأكيدٌ_لا_تنزيل() -> None:
    """«الحديد معدن» في أساسه الفصيح: قراءتُها كانت تكتب «المقروء» فوق «الميراث» فيقولها «أتوقّع» بعد أن كان يقولها يقيناً —
    وكانت اختباراتُ القراءة نفسُها تمرّ بهذا العيب (صفحتُها صارت ممّا يعرفه بعد 2026-09-24)."""
    z = await newborn(0x5EED, heritage=True)
    learned, _ = await z.absorb(z.study("الحديد معدن.").understood, encountered=True)
    assert learned == 0, "تأكيدٌ لا حفظ"
    out = await z.hear("شو الحديد؟", T0)
    assert out.rank == "يقين" and "معدن" in out.text, (out.text, out.rank)


def test_أجناس_التضمين_غير_الموثوقة_تُقارَن_بمفاتيحها() -> None:
    for genus in P.SEMANTIC_UNRELIABLE_GENERA:
        assert P.fact_key(genus) in P.SEMANTIC_UNRELIABLE_KEYS, genus


async def test_الحقائق_الموروثة_المكرَّرة_لا_تُعزَّز_بتكرارها(monkeypatch: pytest.MonkeyPatch) -> None:
    """الميراثُ الثاني أعاد ١٠٢ حقيقةً من الأول بنصّها فبلغت ٠٫٧٤ والمفردةُ ٠٫٦. والأساسُ الفصيح اليوم بلا مكرَّر،
    فيُحقَن مكرَّرٌ ليُرى الحارس."""
    import zubair.brain.brain as B

    monkeypatch.setattr(B, "HERITAGE_FACTS", (("الخبنتر", "نبات"), ("الخبنتر", "نبات"), ("الزقفوط", "حيوان")))
    z = await newborn()
    await z.inherit()
    twice, once = z.parietal.lookup("خبنتر", "جنس"), z.parietal.lookup("زقفوط", "جنس")
    assert once is not None and twice is not None
    assert twice.confidence == pytest.approx(once.confidence), (twice.confidence, once.confidence)


# ————— ما يُكتب باسم الأب —————


@pytest.mark.parametrize("said", ["اليوم انا تعبان", "بدي انام", "ابغي اكل"])
async def test_حالُ_المتكلم_لا_يُحفَظ_حقيقةً_أينما_وقع_ضميرُه(said: str) -> None:
    z = await newborn()
    before = len(z.parietal.facts)
    await z.hear(said, T0)
    assert len(z.parietal.facts) == before, (said, z.parietal.facts[before:])


async def test_النفيُ_المؤكَّد_يهدم_ولو_ظنّه_المصنِّف_مدحاً(monkeypatch: pytest.MonkeyPatch) -> None:
    """قِيس 2026-09-23 أنّ المصنِّف المتعلَّم وسم «القطة مو نبات ابدا» مدحاً في بذرة، وبوابةُ النفي كانت تستثني المدحَ
    بتصنيفه. والمصنِّفُ تغيّر منذئذٍ فلا تُعاد البذرة — فيُفرَض الانزياحُ (كما في `test_greeting_drift`)."""
    from dataclasses import replace

    from zubair.brain.lobes.temporal import TemporalLobe

    z = await newborn()
    await z.hear("القطة نبات", T0)
    original = TemporalLobe.understand
    monkeypatch.setattr(
        TemporalLobe, "understand", lambda self, *a, **k: replace(original(self, *a, **k), intent="PRAISE")
    )
    await z.hear("القطة مو نبات ابدا", T0 + 45_000)
    kept = z.parietal.lookup("قطه", "جنس")
    # النفيُ يُكذّب ولا يمحو (٠٫٦ ← ٠٫٢٤): يبقى أثرُه ليُسأل عنه، لكنه دون ما يُجاب به
    assert kept is None or kept.object != "نبات" or kept.confidence < 0.5, kept


async def test_ما_بعد_سؤال_التوضيح_جوابٌ_لا_حكم() -> None:
    z = await newborn(heritage=True)
    out = await z.hear("كيف بتعمل هالشي؟", T0)
    assert z._pending is not None and z._pending.request == "مُلتبس", (out.text, z._pending)
    assert await z.judge_from_reply("لا، قصدي القطة") is None


async def test_تصحيحُ_ما_رآه_يُعلّم_العينَ_الاسمَ_وحده_ولا_يكتب_جنساً() -> None:
    z = await newborn(0x5E1F)
    z.look_at("تفاحة", circle(), T0)
    z.see(circle(), T0 + 100)
    out = await z.hear("شو هاد؟", T0 + 200)
    assert z._pending is not None and z._pending.named_from_sight == "تفاحة", out.text
    await z.judge(Feedback(verdict="correct", correction="هذه كرة"))
    assert "كرة" in z.inferotemporal.names, z.inferotemporal.names
    assert not any(" " in name for name in z.inferotemporal.names), "لا اسمَ «هذه كرة» في عينه"
    assert z.parietal.lookup("هذه", "جنس") is None, "ما رآه لا يُكتب في الجُداري باسم «هذه»"


async def test_تصحيحٌ_لا_يُحفَظ_منه_شيء_لا_يُعدّ_درساً() -> None:
    z = await newborn(heritage=True)
    await z.hear("وين الكنكارو؟", T0)
    lessons = z._lessons
    await z.judge(Feedback(verdict="correct", correction="الكنكارو بأستراليا"))
    assert z._lessons == lessons


async def test_الجواب_المركَّب_لا_يُسقطه_نزاعُ_جنس_موضوعه() -> None:
    """«الياقوت حيوان» ثم «الياقوت نبات»: نزاعُ جنسٍ قائم — فكان «شو تعلمت اليوم؟» يُجاب «لم نتحدّث في شيء» لأن الجوابَ
    المركَّب كان يُقاس بنزاع جنس موضوعه (قِيس 2026-10-08 على الشيفرة قبل الرقعة)."""
    z = await newborn(heritage=True)
    await z.hear("الياقوت حيوان", T0)
    await z.hear("الياقوت نبات", T0 + 45_000)
    assert z.parietal.dispute_of("ياقوت", "جنس") == "قائم"
    out = await z.hear("شو تعلمت اليوم؟", T0 + 90_000)
    assert "ياقوت" in out.text, out.text


async def test_ما_يُحفَظ_من_القراءة_يُعدّ_بما_حُفظ_فعلاً() -> None:
    z = await newborn()
    await z.hear("الخبنتر نبات", T0)
    read = ReadFact(
        subject="خبنتر",
        object="نبات",
        relation="جنس",
        sentence="الخبنتر نبات صحراوي.",
        state="مؤكِّد",
        known="نبات",
        known_from="أبوه",
        accepted=True,
    )
    learned, _ = await z.absorb([read], encountered=True)
    assert learned == 0, "يعرفه من أبيه: لا يُقال «حفظتها» ولم يتغيّر شيء"
    fact = z.parietal.lookup("خبنتر", "جنس")
    assert fact is not None and fact.taught_by == "أبوه"


async def test_بلا_شبكة_لا_يجد_القطار_في_مقالة_القط(monkeypatch: pytest.MonkeyPatch) -> None:
    """ما يبحث عنه وحده يُسأل عنه بعنوانه في مكتبته: «قطار» بلا شبكةٍ كانت تجد مقالة «قط» فيقول «لقيت: قط حيوان»."""
    import zubair.brain.brain as brain_module
    from zubair.brain.core.library import Article
    from zubair.brain.core.web import WebResult

    async def offline(topic: str) -> WebResult:
        return WebResult("", "", "لا اتصال", offline=True)

    monkeypatch.setattr(brain_module, "fetch_topic", offline)
    z = await newborn()
    z.library.remember(
        Article(topic="قط", title="قط", source="ويكيبيديا: قط", text="القط حيوان أليف من السنوريات.", facts=0, at=T0)
    )
    found = await z.look_up("قطار")
    assert found.fact is None, (found.said, found.fact)


async def test_ما_لم_يُحفَظ_لا_يُقال_حفظتها(monkeypatch: pytest.MonkeyPatch) -> None:
    import zubair.brain.brain as brain_module
    from zubair.brain.core.web import WebResult

    async def encyclopedia(topic: str) -> WebResult:
        return WebResult("الخبنتر نبات صحراوي ينمو في الرمال.", "ويكيبيديا: الخبنتر", None, title="الخبنتر")

    monkeypatch.setattr(brain_module, "fetch_topic", encyclopedia)
    z = await newborn()
    await z.hear("الخبنتر نبات", T0)
    found = await z.look_up("الخبنتر")
    assert found.fact is not None, found.said
    said = await z.learn(found, approved=True)
    assert "ما حفظت" in said or "لم أحفظ" in said, said
    fact = z.parietal.lookup("خبنتر", "جنس")
    assert fact is not None and fact.taught_by == "أبوه"


# ————— النحو —————


def test_مؤنثات_فعلاء_صفات() -> None:
    for word in ("حمراء", "زرقاء", "صفراء", "خضراء"):
        assert S.is_adjective(tokenize(word)[0]), word


async def test_الزقفوطة_حمراء_صفةٌ_لا_جنس() -> None:
    z = await newborn()
    await z.hear("الزقفوطة حمراء", T0)
    assert z.parietal.lookup("زقفوطه", "جنس") is None, _facts(z, "زقفوطه")


def test_لا_تُؤنَّث_صفةُ_ما_لم_يُتيقَّن_تأنيثُه() -> None:
    assert S.agree_with("هواء", "بارد", "الهواء") == "بارد"
    assert S.subject_pronoun("هواء", "الهواء") == "ه"
    assert S.agree_with("قطه", "كبير", "القطة") == "كبيره", "والمؤنثُ بتائه يُؤنَّث كما كان"


@pytest.mark.parametrize("verb", ["بعرف", "بحب", "منعرف", "بشوف"])
async def test_فعلُ_المتكلم_بعد_درسٍ_ليس_خبراً_عن_موضوعه(verb: str) -> None:
    z = await newborn()
    await z.hear("الزقفوط حيوان", T0)
    await z.hear(verb, T0 + 45_000)
    assert verb not in _facts(z, "زقفوط").values(), _facts(z, "زقفوط")


async def test_مين_علّمك_هيك_ليس_سؤالاً_عن_كلمة_هيك() -> None:
    z = await newborn(heritage=True)
    out = await z.hear("مين علّمك هيك؟", T0)
    assert "هيك أصلاً" not in out.text and "هيك اصلا" not in out.text, out.text


# ————— شكلُ الكلمة —————


def test_آية_اسمٌ_لا_إيه_المصرية() -> None:
    assert "شو" not in tokenize("اسمها آية"), tokenize("اسمها آية")
    assert "شو" in tokenize("ايه القطة دي؟"), "والمصريةُ تبقى سؤالاً"


def test_ما_اعرف_الجواب_نفيٌ_لا_تعجّب() -> None:
    assert not is_wonder(tokenize("ما اعرف الجواب"), "ما اعرف الجواب")
    assert is_wonder(tokenize("ما احلى القمر"), "ما احلى القمر"), "والتعجّبُ يبقى تعجّباً"


# ————— الجوع —————


async def test_التشكيل_لا_يقطع_الكلمة_فجوتين() -> None:
    z = await newborn()
    appetite = Appetite(permitted=True)
    taken = note_reading(z, appetite, "زار المكتبَة العامة في المساء.")
    assert "مكتب" not in taken, taken
