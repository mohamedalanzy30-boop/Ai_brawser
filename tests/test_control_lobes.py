"""القرار والضبط: الحزام، العقد القاعدية، الجبهي، المدارية، المخيخ — وما قِيس فيها من عيوب.

قِيست بسيناريوهات حياةٍ على وليد (وحدةً ثم كاملةً)، ولكلٍّ اختبارٌ سقط على الشيفرة القديمة:

١. (كان «الحَكَم يُلحِق حكمَك بمراجعةٍ غير مراجعتك» — حُذف الحَكَمُ وسجلُّه 2026-10-13: سجلٌّ يُعرَض ولا يقرؤه قرار.)
٢. **المخيخ يبني من تصحيح المضمون قاعدةَ استبدالٍ عامّة**: صُحِّح «الفيل صغير» بـ«الفيل كبير» مرّتين فخرجت
   «الفأر صغير» (وهي حقيقةٌ يحفظها) «الفأر كبير». وقاعدتُه تستبدل داخل الكلمات (`str.replace`)،
   و«صح؟» في لواحق التنويع تقلب الخبرَ سؤالاً.
٣. **المدارية تنسى**: متوسّطُ أسلوبٍ مُدح في كل مرّةٍ يهبط من ‎+١٫٠٠ إلى ‎+٠٫١٠ لأن البسط مضمحلٌّ والمقام عدٌّ
   خام.
٤. **العقد القاعدية تُحاسَب على ما غيّرته المراجعة**: اختارت جواباً فأسقطته المراجعةُ إلى إقرار، فيُنسَب
   تصحيحُ الأب على «لا أعرف» إلى اختيارٍ لم تختره.
٥. **الأبُ ليس مصدرَ المعرفة الوحيد**: «أحياناً أعطيه معلومةً خطأ». يراجع ما علّمه من جنسٍ على الموسوعة.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import zubair.brain.brain as brain_module
from tests.conftest import newborn
from zubair.brain.core.types import Feedback
from zubair.brain.core.web import WebResult
from zubair.brain.lobes.prefrontal import Cerebellum, Orbitofrontal, Prefrontal
from zubair.web import app as webapp

T0 = 1_790_000_000_000.0


class _Clock:
    def __init__(self) -> None:
        self.t = T0

    def tick(self) -> float:
        self.t += 30_000
        return self.t


# ————— ٢) المخيخ: صياغةٌ لا مضمون —————


@pytest.mark.asyncio
async def test_تصحيحُ_المضمون_لا_يصير_قاعدةَ_استبدالٍ_تكذب_على_الذاكرة() -> None:
    clock = _Clock()
    z = await newborn(heritage=True)
    for who in ("الفيل", "الحصان", "الجمل"):
        await z.hear(f"{who} صغير", clock.tick())
        # تهدأ مشاعرُه فلا يُلحَق بالجواب لونٌ («، أنا زعلان») يغيّر طولَ الجملة بين مرّةٍ وأخرى
        z.emotion.on_sleep()
        z.emotion.on_sleep()
        out = await z.hear(f"كيف {who}؟", clock.tick())
        assert out.strategy == "ANSWER_MEMORY", out.text
        await z.judge(Feedback(verdict="correct", correction=f"{who} كبير"))

    assert z.cerebellum.save()["rules"] == [], (
        f"صار تصحيحُ المضمون قاعدةَ صياغة: {z.cerebellum.save()['rules']}"
    )
    await z.hear("الفأر صغير", clock.tick())
    z.emotion.on_sleep()
    z.emotion.on_sleep()
    out = await z.hear("كيف الفأر؟", clock.tick())
    assert "صغير" in out.text and "كبير" not in out.text, out.text


def test_قاعدة_الصياغة_تستبدل_الكلمة_كاملةً_لا_ما_في_داخل_الكلمات() -> None:
    cerebellum = Cerebellum()
    for _ in range(2):
        cerebellum.learn_from_correction("لا أعرف الجواب", "ما أعرف الجواب")
    out = cerebellum.refine("لا أعرف الفلافل")
    assert out == "ما أعرف الفلافل", out
    assert cerebellum.refine("القلا حلو") == "القلا حلو"


def test_ما_يكرّره_يُقال_كما_هو_بلا_لاحقة_تنويع() -> None:
    """كانت «برضو»/«كمان»/«مثل ما قلت»/«هيك» تُلحَق بما يكرّره ليبدو حيّاً (وقبلها «صح؟» فقلبت الخبرَ سؤالاً) —
    تنويعٌ مسرحيّ حُذف بمبدأ «لا تمثيل» (2026-10-18)."""
    cerebellum = Cerebellum()
    said = "ما بعرف شو هاد"
    assert [cerebellum.refine(said) for _ in range(6)] == [said] * 6


# ————— الحزام: يفرّق بين ما يعرفه وما لا يعرفه (قِيس فلم يُغيَّر) —————


@pytest.mark.asyncio
async def test_الحزام_أقلُّ_تعارضاً_فيما_يعرفه_منه_فيما_يجهله() -> None:
    """قِيس: تعارضٌ ٠٫١٠–٠٫١٨ لأسئلةٍ يعرف جوابها، و٠٫٢٦–٠٫٣١ لما يجهله — الترتيبُ سليم فلم يُلمَس.

    والمعايرةُ **المطلقة** (كم يقول «٨٢٪» وكم يصيب) لا يقيسها الامتحان: ورقتُه لا خطأَ فيها فكلُّ
    خاناتها «١٫٠٠»، ولا يُعرَف من ٠ خطأ كيف تُرسَم الخريطة. فهذا الاختبارُ يحرس الترتيب وحده.

    **وبعد الأساس الفصيح (2026-09-24)** يُسأل بالفصحى، ويُقارَن **المتوسّط**: قِيس أن الإقرارَ بجهل
    مجهولٍ ثالثٍ بعد مجهولَين («لا أعرف ما هذا») يستدعي سؤالَيهما شبيهاً قوياً فيهبط تعارضُه إلى
    ٠٫٢٣ — دون أعلى المعلوم (٠٫٢٣) بفرقٍ لا يُقرأ — والمتوسّطان ٠٫١٩ و٠٫٢٨.
    """
    clock = _Clock()
    z = await newborn(heritage=True)
    for lesson in ("القطة حيوان", "الفيل كبير", "التفاح فاكهة"):
        await z.hear(lesson, clock.tick())
    known = [
        (await z.hear(q, clock.tick())).confidence
        for q in ("ما القطة؟", "كيف الفيل؟", "ما التفاح؟")
    ]
    unknown = [
        (await z.hear(q, clock.tick())).confidence
        for q in ("ما الزقفوط؟", "ما الدرنبوش؟", "أين الكنكارو؟")
    ]
    assert sum(known) / len(known) > sum(unknown) / len(unknown) + 0.05, (known, unknown)
    assert max(known) > max(unknown), (known, unknown)


# ————— ٣) المدارية: متوسّطٌ صحيح —————


def test_أسلوبٌ_مُدح_دائماً_يبقى_متوسّطُه_قريباً_من_الواحد() -> None:
    orbito = Orbitofrontal()
    for _ in range(60):
        orbito.update("ACKNOWLEDGE", 1.0)
    assert orbito.expected("ACKNOWLEDGE") > 0.99, orbito.expected("ACKNOWLEDGE")

    for _ in range(60):
        orbito.update("ADMIT", -1.0)
    assert orbito.expected("ADMIT") < -0.99, orbito.expected("ADMIT")


def test_وقد_يتراجع_المتوسّطُ_بتراجع_الأحكام_الأحدث() -> None:
    orbito = Orbitofrontal()
    for _ in range(30):
        orbito.update("ANSWER_MEMORY", 1.0)
    before = orbito.expected("ANSWER_MEMORY")
    for _ in range(10):
        orbito.update("ANSWER_MEMORY", -1.0)
    assert orbito.expected("ANSWER_MEMORY") < before - 0.3


def test_لقطةٌ_حُفظت_قبل_الإصلاح_تُقرأ_صحيحةً() -> None:
    """البسطُ المضمحلّ والعدّ الخام يُحفظان كما كانا: الوزن يُحسَب من العدّ ولا يُخزَّن."""
    old = {"rewards": {"ACKNOWLEDGE": {"sum": 20.0, "count": 200}}}
    orbito = Orbitofrontal()
    orbito.load(json.loads(json.dumps(old)))
    assert orbito.expected("ACKNOWLEDGE") == pytest.approx(1.0, abs=0.01)
    orbito.load({"rewards": {"X": {"sum": 5.0, "count": 10**9}}})  # عدٌّ بلا سقفٍ من ملفٍّ فاسد
    assert -1.0 <= orbito.expected("X") <= 1.0


# ————— ٤) العقد القاعدية: لا يُنسَب إليها ما غيّرته المراجعة —————


@pytest.mark.asyncio
async def test_ما_أسقطته_المراجعةُ_إلى_إقرارٍ_لا_يُنسَب_إلى_اختيار_العقد_القاعدية(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """اختارت الجوابَ (والإقرارُ مسموحٌ معه فالقرارُ غير مفروض)، فأسقطته المراجعةُ إلى «لا أعرف»."""
    clock = _Clock()
    z = await newborn(heritage=True)

    def open_choice(self, candidates, ctx):
        return ["ANSWER_MEMORY", "ADMIT"]

    real_select = brain_module.BasalGanglia.select

    def choose_answer(self, state, allowed, temperature, rng, compute=None, bias=None):
        return real_select(self, state, ["ANSWER_MEMORY"], temperature, rng, compute, bias)

    monkeypatch.setattr(Prefrontal, "inhibit", open_choice)
    monkeypatch.setattr(brain_module.BasalGanglia, "select", choose_answer)

    out = await z.hear("شو الزقفوط؟", clock.tick())  # لا حقيقةَ له فيُقرّ رغم اختيار الجواب
    assert out.strategy == "ADMIT"
    pending = z._pending
    assert pending is not None
    assert pending.forced, "الاختيارُ غير الاختيار: لا تُحاسَب العقدُ القاعدية عليه"

    before = z.basal_ganglia._net.save()
    result = await z.judge(Feedback(verdict="correct"))
    assert result.dopamine == 0.0
    assert z.basal_ganglia._net.save() == before, "تغيّرت أوزانُها بحكمٍ على ما لم تختره"
    assert z.orbitofrontal.expected("ADMIT") == 0.0


# ————— ٥) الأبُ ليس مصدرَ المعرفة الوحيد —————

CAT_TEXT = "القطة حيوان أليف من فصيلة السنوريات، تُربّى في البيوت."


def _encyclopedia(text: str = CAT_TEXT, title: str = "القطة"):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text, f"ويكيبيديا: {title}", None, title=title)

    return fetch


async def _offline(topic: str) -> WebResult:
    return WebResult("", "", "لا اتصال", offline=True)


@pytest.mark.asyncio
async def test_درسٌ_يوافق_الموسوعة_يُقال_إنه_وافقها(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    z = await newborn()
    await z.hear("القطة حيوان", T0)
    lesson = z.take_lesson()
    assert lesson is not None
    check = await z.verify_lesson(*lesson)
    assert check is not None and check.verdict == "توافق", check
    assert "صح" in check.said


@pytest.mark.asyncio
async def test_درسٌ_تخالفه_الموسوعة_يُقال_في_وجه_الأب_ولا_يتغيّر_ما_علّمه(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    z = await newborn(heritage=True)
    await z.hear("القطة نبات", T0)
    lesson = z.take_lesson()
    assert lesson == ("قطه", "نبات")
    facts_before = z.parietal.lookup("قطه")
    assert facts_before is not None and facts_before.object == "نبات"

    check = await z.verify_lesson(*lesson)
    assert check is not None and check.verdict == "تخالف", check
    assert "نبات" in check.said, "يقول ما لم يجده"
    assert check.sentence.startswith("القطة حيوان") and check.sentence in check.said, (
        "ويُعرَض نصُّ الموسوعة نفسُه لا محمولٌ مستخرَجٌ منه (قِيس: «التفاح ← مستانس»)"
    )

    after = z.parietal.lookup("قطه")
    assert after is not None and after.object == "نبات" and after.confidence == facts_before.confidence, (
        "المراجعةُ تُقال ولا تُغيّر معرفتَه: قراءةُ التعريف تخطئ نحو ثلثها"
    )
    assert z.parietal.dispute_of("قطه") == "لا نزاع"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lesson", "text", "title"),
    [
        # قِيست على ويكيبيديا الحقيقية: المحمولُ المستخرَج أنذر دروساً صحيحة. فلا يُنذَر بها الآن —
        # ولا يُقال فيها «صح» كذلك إلا إن ورد المحمولُ في موضع التعريف (انظر الاختبار التالي)
        ("الذهب معدن", "الذهب عنصر كيميائي رمزه Au. وهو معدن ثمين أصفر اللون.", "الذهب"),
        ("الحوت حيوان", "الحوت من الثدييات البحرية الكبيرة، وهو من الحيوانات الضخمة.", "الحوت"),
        ("التفاح فاكهة", "التفاح شجرة مثمرة تعطي ثمراً هو فاكهة معروفة عالمياً.", "التفاح"),
    ],
)
async def test_درسٌ_صحيح_لا_يُنذَر_به_ولو_لم_يرد_محمولُه_في_موضع_التعريف(
    monkeypatch: pytest.MonkeyPatch, lesson: str, text: str, title: str
) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia(text, title))
    z = await newborn()
    await z.hear(lesson, T0)
    lesson_pair = z.take_lesson()
    assert lesson_pair is not None
    check = await z.verify_lesson(*lesson_pair)
    assert check is None or check.verdict == "توافق", check


@pytest.mark.asyncio
async def test_محمولُ_الأب_في_موضع_التعريف_يُقال_صحيحاً(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "الفيل هو حيوان ثديي ضخم من فصيلة الفيليات."
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia(text, "الفيل"))
    z = await newborn(heritage=True)
    await z.hear("الفيل حيوان", T0)
    check = await z.verify_lesson(*z.take_lesson())
    assert check is not None and check.verdict == "توافق" and "صح" in check.said


@pytest.mark.asyncio
async def test_محمولُ_الأب_مفعولاً_به_في_المقدّمة_لا_يُقال_له_صح(monkeypatch: pytest.MonkeyPatch) -> None:
    """قِيس على S25 الحقيقي: «الفيل نبات» أُقِرّت «صح» لأن مقدّمة الفيل تقول «يتغذّى على النباتات» —
    والقاعدةُ القديمة تقبل كلَّ كلمةٍ تبدأ بمحمول الأب. الإقرارُ الكاذب يُثبّت خطأ الأب."""
    text = "الفيل هو حيوان ثديي ضخم يتغذى على النباتات والأشجار والفواكه."
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia(text, "الفيل"))
    z = await newborn(heritage=True)
    await z.hear("الفيل نبات", T0)
    check = await z.verify_lesson(*z.take_lesson())
    assert check is not None and check.verdict == "تخالف", check
    assert "صح" not in check.said, check.said


@pytest.mark.asyncio
async def test_والتنبيهُ_لا_يعرض_حفظاً_ولا_يمسّ_ما_علّمه_الأب(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    z = await newborn(heritage=True)
    await z.hear("القطة نبات", T0)
    check = await z.verify_lesson(*z.take_lesson())
    assert check is not None and check.verdict == "تخالف"
    assert not hasattr(check, "search"), "لا حفظَ يُعرَض: قراءةُ التعريف تخطئ، والقرارُ لأبيه"
    kept = z.parietal.lookup("قطه")
    assert kept is not None and kept.taught_by == "أبوه" and kept.object == "نبات"


@pytest.mark.asyncio
async def test_وتصحيحُ_الأب_نفسُه_يُراجَع(monkeypatch: pytest.MonkeyPatch) -> None:
    """صحّح أبوه جوابَه بـ«القطة نبات» — وهو الذي أخطأ لا ابنُه."""
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    clock = _Clock()
    z = await newborn(heritage=True)
    await z.hear("القطة حيوان", clock.tick())
    await z.hear("شو القطة؟", clock.tick())
    z.take_lesson()  # درسُ التعليم الأول لا يعنينا هنا
    await z.judge(Feedback(verdict="correct", correction="القطة نبات"))
    lesson = z.take_lesson()
    assert lesson == ("قطه", "نبات"), lesson
    check = await z.verify_lesson(*lesson)
    assert check is not None and check.verdict == "تخالف"


@pytest.mark.asyncio
async def test_ولا_يقول_شيئاً_حيث_لا_يُقال_صدقاً_شيء(monkeypatch: pytest.MonkeyPatch) -> None:
    # بابُه على الشبكة مغلق: لا يُسأل أحد
    calls: list[str] = []

    async def spy(topic: str) -> WebResult:
        calls.append(topic)
        return await _encyclopedia()(topic)

    monkeypatch.setattr(brain_module, "fetch_topic", spy)
    z = await newborn(heritage=True)
    await z.be_curious(False)
    await z.hear("القطة نبات", T0)
    assert await z.verify_lesson(*z.take_lesson()) is None
    assert calls == [], "أُغلق بابُه فذهب إلى الشبكة"

    # وشبكةٌ ساقطة: يسكت ويُترك الموضوع لدرسٍ لاحق
    await z.be_curious(True)
    monkeypatch.setattr(brain_module, "fetch_topic", _offline)
    await z.hear("القطة نبات", T0 + 1000)
    assert await z.verify_lesson(*z.take_lesson()) is None
    monkeypatch.setattr(brain_module, "fetch_topic", spy)
    await z.hear("القطة نبات", T0 + 2000)
    retried = await z.verify_lesson(*z.take_lesson())
    assert retried is not None, "سقوطُ الشبكة لا يُحرق الموضوع"

    # ولا يُسأل موضوعٌ مرّتين في الجلسة
    await z.hear("القطة نبات", T0 + 3000)
    assert await z.verify_lesson(*z.take_lesson()) is None
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_ما_ليس_جنساً_لا_يُراجَع(monkeypatch: pytest.MonkeyPatch) -> None:
    """«القطة صغيرة» صفةٌ: تعريفُ صدر المقالة لا يقولها، فلا يُختلَق تحقُّقٌ لما لا يملكه."""
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    z = await newborn()
    await z.hear("القطة صغيرة", T0)
    assert z.take_lesson() is None


@pytest.mark.asyncio
async def test_والواجهة_تكتب_ما_وجد_ولا_تُسقط_الحوار(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _encyclopedia())
    session = SimpleNamespace(turns=[], lookup=None)
    monkeypatch.setattr(webapp, "STATE", SimpleNamespace(session=session))

    z = await newborn(heritage=True)
    await z.hear("القطة نبات", T0)
    await webapp._verify_lesson(z)
    assert [t.role for t in session.turns] == ["child"]
    assert "القطة حيوان أليف" in session.turns[0].text
    assert session.lookup is None, "ولا تفتح بطاقة حفظ"

    # وموافقةٌ لا تفتح بطاقة حفظٍ ولا تُبقي شيئاً معروضاً
    session.turns.clear()
    session.lookup = None
    z2 = await newborn()
    await z2.hear("القطة حيوان", T0)
    await webapp._verify_lesson(z2)
    assert len(session.turns) == 1 and session.lookup is None

    # وشبكةٌ تعطب بخللٍ غير متوقَّع لا تُسقط الحوار
    async def broken(topic: str) -> WebResult:
        raise RuntimeError("عطب")

    monkeypatch.setattr(brain_module, "fetch_topic", broken)
    session.turns.clear()
    z3 = await newborn(heritage=True)
    await z3.hear("القطة نبات", T0)
    await webapp._verify_lesson(z3)
    assert session.turns == []
