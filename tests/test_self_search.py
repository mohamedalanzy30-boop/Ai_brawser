"""————— اختبار بحثه عن نفسه: أن يقف، فيسأل، ويبقى الأب بينه وبين الحفظ —————

فرقٌ واحد بين هذا الملف و`test_wikipedia.py`: هناك **الأب** يفتح الكتاب، وهنا
**زبير**. وكلُّ ما يُختبَر هنا يدور على أن هذا الفرق لم يُسقط شيئاً من قيود
القراءة الثلاثة: لا يُحفَظ بلا إذن، ولا يبلغ المحفوظُ يقينَ أبيه، ولا يُختلَق
شيءٌ حين لا يجد.

وأكثرُ بنوده يقيس **متى لا يبحث**. فالبابُ الذي يُفتَح على الشبكة من داخل نبضته
يجب أن يكون ضيّقاً: كلمةٌ وقف عندها فعلاً، لا يعرف عنها شيئاً، وليست من شأن
البيت. وما عدا ذلك صمتٌ — ولا شبكةَ تُلمَس أصلاً.

ولا شبكةَ في هذه الاختبارات كلِّها: `fetch_topic` مُستبدَلة في كلّ بندٍ يحتاجها.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.library import Article, Library
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.web import Definition, WebResult

CLOCK = 1_700_000_000_000

#: مقالةٌ عن كلمةٍ لا وجود لها، وفي متنها جملةٌ عن كلمةٍ **أخرى** بقصد: بها
#: يُقاس أنه لا يرجع إلى أبيه بجوابٍ عن شيءٍ لم يسأل عنه.
ZAQFOUT = "الزقفوط هو معدن لامع يستخرج من الجبال. والدرنبوش حجر صلب."


async def _found(topic: str) -> WebResult:
    return WebResult(
        ZAQFOUT,
        "ويكيبيديا: زقفوط",
        None,
        title="زقفوط",
        definition=Definition("زقفوط", "معدن", "الزقفوط هو معدن لامع"),
    )


async def _down(topic: str) -> WebResult:
    return WebResult("", f"ويكيبيديا: {topic}", "تعذّر الوصول إلى الويكيبيديا.", offline=True)


async def _forbidden(topic: str) -> WebResult:
    raise AssertionError(f"طلب الشبكةَ عن «{topic}» وما كان ينبغي")


def _wire(monkeypatch: pytest.MonkeyPatch, fetch) -> None:
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", fetch)


# ————— متى يقف: الشرط قبل الطلب —————


async def test_يقف_عند_كلمةٍ_يجهلها_فتصير_عنده_ما_يسأل_عنه() -> None:
    """أوّلُ الحلقة: سؤالٌ عن كلمةٍ لا يعرفها يترك أثراً يُقرأ بعد النبضة."""
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("شو الزقفوط؟")
    assert out.kind in ("admission", "question"), f"وقف؟ قال: {out.text}"
    assert zubair.wonders_about() == "الزقفوط"


async def test_وما_يعرف_عنه_شيئاً_لا_يبحث_عنه() -> None:
    """«وين القطة؟» جهلُ مكانٍ لا جهلُ كلمة — وويكيبيديا لا تعرف مكان قطّة أبيه."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("القطة حيوان")
    out = await zubair.hear("وين القطة؟")
    assert out.kind == "admission", f"أقرّ بجهله بالمكان: {out.text}"
    assert zubair.wonders_about() is None


async def test_ولا_يسأل_موسوعةً_عن_شأن_البيت() -> None:
    """«مين انا؟» موضوعُها «اسمي» — ولو ذهب بها إلى الموسوعة لجاء بأيّ شيء."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("مين انا؟")
    assert zubair.wonders_about() is None


async def test_ولا_يبحث_عن_فعلٍ_مضارع() -> None:
    """عناوينُ الموسوعة أسماء. و«شو بيعمل بابا؟» تُسقِط «بابا» فتبقى «بيعمل»."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("شو بيعمل بابا؟")
    assert zubair.wonders_about() is None


async def test_ومن_يُعلَّم_لا_يحتاج_موسوعة() -> None:
    """الدرسُ من أبيه أولى: كلمةٌ جديدة في جملةٍ خبرية تُتعلَّم منه لا من الشبكة."""
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("الدرنبوش حجر")
    assert out.kind != "admission", f"تلقّى الدرس: {out.text}"
    assert zubair.wonders_about() is None


async def test_وسؤالٌ_لصقت_أداتُه_بضميرها_يبقى_سؤالاً() -> None:
    """«ماهو الوقت» — جملةُ الأب بعينها. وكانت تُقرأ درساً فيحفظ «ماهو ← وقت».

    ويبقى بعد فصلها عطبٌ ثانٍ لولا الاحتياط: موضوعُ الكلام يجيء من النحو
    «هو» — ضميراً — والضميرُ ليس شيئاً يُسأل عنه. فيُلتمَس في سائر كلمات المعنى.
    """
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("ماهو الوقت")
    assert out.kind != "acknowledge", f"قرأها درساً: {out.text}"
    assert zubair.parietal.lookup("ماهو") is None, "حفظ حقيقةً عن أداة استفهام"
    assert zubair.wonders_about() == "الوقت"


async def test_ولا_يذهب_يسأل_الموسوعة_عن_ضمير() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("شوهي الزرافة")
    assert zubair.wonders_about() not in ("هو", "هي", "شو", "ما")


# ————— والمفتاح بيد الأب —————


async def test_فإن_أغلق_الأب_البابَ_وقف_ولم_يسأل() -> None:
    """إغلاقُه لا يُنقص ما يعرف: يعود كما كان — يقف عند ما يجهل ويسألك أنت."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.be_curious(False)
    await zubair.hear("شو الزقفوط؟")
    assert not zubair.curious
    assert zubair.wonders_about() is None

    await zubair.be_curious(True)
    await zubair.hear("شو الدرنبوش؟")
    assert zubair.wonders_about() == "الدرنبوش"


async def test_والمفتاح_يبقى_على_ما_اخترتَ_بعد_إغلاق_التطبيق(store: MemoryStorage) -> None:
    """قرارُ الأب لا حالُ جلسة: أبٌ أطفأه على بيانات جواله لا يُطفئه كل مرّة."""
    zubair = await newborn(0x5EED, storage=store)
    await zubair.be_curious(False)

    again = await Zubair.create(storage=store, seed=0x5EED, fresh=False)
    assert not again.curious, "فُتح البابُ من نفسه بعد الإغلاق"

    # ودماغٌ حُفظ قبل هذا المفتاح يبقى على الأصل: يبحث
    old = await newborn(0xBEEF)
    state = old._snapshot()
    del state["lobes"]["meta"]["curious"]
    fresh = await newborn(0xBEEF)
    assert fresh._restore(state)
    assert fresh.curious


# ————— ثم يبحث: ويعرض ولا يحفظ —————


async def test_يبحث_فيعرض_ولا_يحفظ_حرفاً_قبل_الإذن(monkeypatch: pytest.MonkeyPatch) -> None:
    """القيدُ الأوّل من قيود القراءة، وهو الذي لا يجوز أن يسقط بتغيّر من بدأ."""
    _wire(monkeypatch, _found)
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("شو الزقفوط؟")

    found = await zubair.look_up("الزقفوط")
    assert found.fact is not None, found.said
    assert (found.fact.subject, found.fact.object) == ("زقفوط", "معدن")
    assert "معدن" in found.said and "أتوقّع" in found.said
    # ولا يُقرّ بجهله مرّتين: قالها في فقاعته قبل هذه، وهذه تقول ماذا فعل ووجد
    assert "بعرف" not in found.said, f"إقرارٌ مكرّر: {found.said}"
    assert zubair.parietal.lookup("الزقفوط") is None, "لم يحفظ شيئاً بعد"
    assert zubair.library.count == 0, "ولا دخلت مكتبته"


async def test_وبإذن_الأب_يُحفَظ_بوسم_المقروء_فلا_يبلغ_يقينه(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """آخرُ الحلقة: يُسأل بعد الإذن فيجيب — و«بظنّي» لأنه قرأه ولم يسمعه منك."""
    _wire(monkeypatch, _found)
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("شو الزقفوط؟")
    found = await zubair.look_up("الزقفوط")

    said = await zubair.learn(found)
    assert "معدن" in said
    fact = zubair.parietal.lookup("الزقفوط")
    assert fact is not None and fact.taught_by == "المقروء"
    assert zubair.library.count == 1, "والمقالة تدخل مكتبته بالإذن نفسه"

    out = await zubair.hear("شو الزقفوط؟")
    assert "معدن" in out.text, f"ما استرجعه: {out.text}"
    assert out.rank == "راجح", "قرأه ولم يسمعه، فلا يبلغ اليقين"


async def test_ولا_يرجع_بجوابٍ_عن_كلمةٍ_لم_تُسأل(monkeypatch: pytest.MonkeyPatch) -> None:
    """في متن مقالة «الزقفوط» جملةٌ عن «الدرنبوش». والجوابُ عمّا سُئل لا عمّا وُجد."""
    _wire(monkeypatch, _found)
    zubair = await newborn(0x5EED, heritage=True)
    found = await zubair.look_up("الزقفوط")
    assert found.fact is not None
    assert found.fact.subject != "الدرنبوش"
    assert "درنبوش" not in found.said


async def test_وإن_سقطت_الشبكة_قال_ذلك_ولم_يختلق(monkeypatch: pytest.MonkeyPatch) -> None:
    """فراغٌ خيرٌ من ادّعاء: يقول «ما قدرت» ولا يُخرج تعريفاً من عنده."""
    _wire(monkeypatch, _down)
    zubair = await newborn(0x5EED, heritage=True)
    found = await zubair.look_up("الزقفوط")
    assert found.fact is None
    assert found.warning and "الزقفوط" in found.said
    assert zubair.parietal.lookup("الزقفوط") is None

    # وإذنٌ على لا شيء لا يحفظ لا شيء
    assert "أحفظه" in await zubair.learn(found)
    assert zubair.parietal.lookup("الزقفوط") is None


async def test_ولا_يُطلَب_عن_الكلمة_مرّتين_في_الجلسة(monkeypatch: pytest.MonkeyPatch) -> None:
    """أبٌ يعيد سؤاله ثلاثاً لا يُرسل ثلاثة طلبات ترجع بالجواب نفسه."""
    _wire(monkeypatch, _found)
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("شو الزقفوط؟")
    await zubair.look_up("الزقفوط")
    assert zubair.wonders_about() is None, "الطلبُ نفسه يُخرجها من الحسبان"

    await zubair.hear("شو الزقفوط؟")
    assert zubair.wonders_about() is None


async def test_ومكتبتُه_أوّلاً_فلا_يُجلَب_ما_جُلب(monkeypatch: pytest.MonkeyPatch) -> None:
    """ما قرأه مرّةً يُفتَح بلا شبكة — وهذا البند يسقط إن لُمست الشبكة أصلاً."""
    zubair = await newborn(0x5EED, heritage=True)
    zubair.library.remember(
        Article(
            topic="الزقفوط",
            title="زقفوط",
            source="ويكيبيديا: زقفوط",
            text=ZAQFOUT,
            facts=0,
            at=CLOCK,
        )
    )
    _wire(monkeypatch, _forbidden)
    found = await zubair.look_up("الزقفوط")
    assert found.fact is not None and found.fact.object == "معدن"
    assert "مكتبته" in found.source
    assert found.article is None, "ما جاء من مكتبته لا يُعاد إليها"


# ————— والمكتبة لا تُجيب عن غير ما سُئلت حين يسأل هو —————


def test_الاحتواء_لا_يُخرج_مقالةَ_القطّ_عن_قطار() -> None:
    """`loose=False` لمن يسأل بلا أن يرى: «قطار» تحتوي «قط»، والأب هنا لا يصحّح."""
    library = Library()
    library.remember(
        Article(topic="قط", title="قط", source="ويكيبيديا: قط", text="القط حيوان.", facts=1, at=CLOCK)
    )
    assert library.recall("قطار") is not None, "والأب حين يفتح بيده يجد الأقرب"
    assert library.recall("قطار", loose=False) is None
    assert library.recall("القط", loose=False) is not None, "والمطابقة تبقى"
