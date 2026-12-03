"""التعلّم التلقائي من ويكيبيديا — طلبُ الأب (2026-09-20): «اجعل التعلّم تلقائياً لأنه يفشل».

كان ما يجده زبير بنفسه لا يُحفَظ إلا بضغطة «احفظ». صار يُحفَظ بلا ضغطة، **ويقف عند أبيه في ثلاثة مواضع** لا تُتجاوَز:
ما خالف ما علّمه، وما يعرفه أصلاً (الحفظُ يكتب «المقروء» فوق «أبوه»)، وسقفُ الجلسة. وبابُه على الشبكة هو إذنُه.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

import zubair.brain.brain as brain_module
from tests.conftest import newborn
from zubair.brain.core.web import WebResult
from zubair.web import app as webapp

T0 = 1_790_000_000_000.0


def _article(text_of):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text_of(topic), f"ويكيبيديا: {topic}", None, title=topic)

    return fetch


ANIMALS = _article(lambda topic: f"{topic} هو حيوان أليف صغير يعيش في البيوت.")


@pytest.mark.asyncio
async def test_يحفظ_ما_وجده_بنفسه_بلا_ضغطة_بوسم_المقروء(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    z = await newborn(heritage=True)
    found = await z.look_up("الزقفوط")
    assert found.fact is not None, found.said
    text = await z.auto_learn(found, encountered=True)
    assert text is not None and "حفظ" in text, text
    kept = z.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "المقروء", kept


@pytest.mark.asyncio
async def test_وبابُه_على_الشبكة_مغلقاً_لا_يحفظ_شيئاً(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    z = await newborn(heritage=True)
    await z.be_curious(False)
    found = await z.look_up("الزقفوط")
    assert await z.auto_learn(found) is None
    assert z.parietal.lookup("زقفوط") is None


@pytest.mark.asyncio
async def test_ما_خالف_ما_علّمه_أبوه_لا_يُحفَظ_ويبقى_للأب_بالزرّ(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    z = await newborn(heritage=True)
    await z.hear("الزقفوط نبات", T0)
    found = await z.look_up("الزقفوط")
    assert found.fact is not None, found.said
    assert await z.auto_learn(found) is None, "موضوعٌ عند أبيه فيه حقيقة: يُعرَض عليه ولا يُحفَظ"
    kept = z.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "أبوه" and kept.object == "نبات"


@pytest.mark.asyncio
async def test_ما_يعرفه_أصلاً_لا_يُعاد_حفظُه_فلا_يُنسَب_كلامُ_أبيه_إلى_كتاب(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    z = await newborn(heritage=True)
    await z.hear("الزقفوط حيوان", T0)
    found = await z.look_up("الزقفوط")
    assert found.fact is not None, found.said
    assert await z.auto_learn(found) is None
    kept = z.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "أبوه", "كلامُ الأب بقي كلامَه"


@pytest.mark.asyncio
async def test_سقفُ_الجلسة_يوقف_الحفظ_التلقائي(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    monkeypatch.setattr(brain_module, "AUTO_LEARN_CAP", 2)
    z = await newborn(heritage=True)
    saved = []
    for word in ("الزقفوط", "الدرنبوش", "الكركديه"):
        found = await z.look_up(word)
        saved.append(await z.auto_learn(found, encountered=True))
    assert [s is not None for s in saved] == [True, True, False], saved


@pytest.mark.asyncio
async def test_مسار_البحث_يحفظ_ولا_يترك_زرّاً_معلّقاً_ولا_يُسقط_الحوار(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", ANIMALS)
    child = await newborn(heritage=True)
    session = SimpleNamespace(turns=[], lookup=None)
    state = SimpleNamespace(session=session, lock=asyncio.Lock(), require=lambda: child)
    monkeypatch.setattr(webapp, "STATE", state)

    async def field(request, name, default=""):
        return "الزقفوط"

    async def reply(tab, toast=None, bad=False, **kw):
        return SimpleNamespace(toast=toast, bad=bad)

    monkeypatch.setattr(webapp, "_field", field)
    monkeypatch.setattr(webapp, "_reply", reply)

    result = await webapp.say_lookup(None)
    assert session.lookup is None, "لا زرّ معلَّق: حُفظ"
    assert len(session.turns) == 2 and "حفظ" in session.turns[1].text, [t.text for t in session.turns]
    assert result.toast and "بنفسه" in result.toast
    kept = child.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "المقروء"

    # وما خالف أباه يبقى معروضاً عليه بالزرّ كما كان
    other = await newborn(heritage=True)
    await other.hear("الزقفوط نبات", T0)
    session2 = SimpleNamespace(turns=[], lookup=None)
    monkeypatch.setattr(webapp, "STATE", SimpleNamespace(session=session2, lock=asyncio.Lock(), require=lambda: other))
    await webapp.say_lookup(None)
    assert session2.lookup is not None and session2.lookup.fact is not None, "المخالفُ يُعرَض على الأب"
    assert other.parietal.lookup("زقفوط").taught_by == "أبوه"

@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("sentence", "why"),
    [
        ("{t} هو Au ثمين معروف.", "حرفٌ لاتيني ليس معرفة"),
        ("{t} هو 404 رمز خطأ معروف.", "رقمٌ ليس جنساً"),
        ("{t} هو مستانس أليف صغير يعيش في البيوت.", "صفةٌ لا يعرفها جنساً"),
        ("{t} هو اسم شائع يطلق على ثدييات بحرية مختلفة.", "«شائع» ليس جنساً (الحوت ← شائع)"),
        ("{t} والمؤنث ناقة وهو مؤنث كبير الحجم.", "«مؤنث» ليس جنساً (الجمل ← مؤنث)"),
        ("{t} أحد الأشياء التي يتغذى عليها كل حيوان في الغابة الكبيرة.", "الجنسُ خارج موضع التعريف"),
    ],
)
async def test_لا_يحفظ_بلا_رؤية_ما_لا_يبدو_تعريفاً_موثوقاً(
    monkeypatch: pytest.MonkeyPatch, sentence: str, why: str
) -> None:
    """قال الأب: انتبه من فهم معلوماتٍ أو أكوادٍ خطأ. فما لا تجتمع فيه شروطُ الجودة يُعرَض على أبيه بالزرّ ولا يُحفَظ."""
    monkeypatch.setattr(brain_module, "fetch_topic", _article(lambda topic: sentence.format(t=topic)))
    z = await newborn(heritage=True)
    found = await z.look_up("الزقفوط")
    if found.fact is None:  # لم يفهم النحوُ الجملةَ أصلاً: لا شيء يُحفَظ كذلك
        assert z.parietal.lookup("زقفوط") is None
        return
    assert await z.auto_learn(found) is None, why
    assert z.parietal.lookup("زقفوط") is None, why

@pytest.mark.asyncio
@pytest.mark.parametrize("genus", ["جهاز", "آلة", "حشرة", "سفينة", "حجر"])
async def test_ويحفظ_الأجناس_الحقيقية_من_القائمة_المغلقة(monkeypatch: pytest.MonkeyPatch, genus: str) -> None:
    """قِيست على ويكيبيديا: «الحاسوب ← آلة»، «الفراشة ← حشرة»، «الياقوت ← حجر»، «الغواصة ← سفينة» صحيحة — ولا تُترَك للزرّ."""
    monkeypatch.setattr(brain_module, "fetch_topic", _article(lambda topic: f"{topic} هو {genus} معروف يستعمله الناس كثيراً."))
    z = await newborn(heritage=True)
    found = await z.look_up("الزقفوط")
    assert found.fact is not None, found.said
    assert await z.auto_learn(found, encountered=True) is not None
    kept = z.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "المقروء"
