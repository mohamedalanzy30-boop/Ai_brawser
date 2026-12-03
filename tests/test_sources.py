"""مصادرُه بعد ويكيبيديا: موسوعةٌ أخرى، ونموذجٌ على الويب بلا تسجيل، وشاهدٌ من نوعٍ آخر.

لا يلمس اختبارٌ هنا الشبكةَ الحقيقية: كلُّ طلبٍ يمرّ بعميلٍ مصطنَع (`httpx.MockTransport`)،
وما يُسأل عنه مكتوبٌ في الاختبار نفسه. والمصادرُ الإضافية مطفأةٌ افتراضاً في الاختبارات
(`conftest._wikipedia_only`)، فيُشعلها كلُّ اختبارٍ يحتاجها بنفسه.
"""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import unquote

import httpx
import pytest

import zubair.brain.brain as brain_module
from tests.conftest import newborn
from zubair.brain.core import sources
from zubair.brain.core import web as web_module
from zubair.brain.core.web import WebResult

MAREFA_GIRAFFE = {
    "query": {
        "pages": [
            {
                "pageid": 1,
                "title": "زرافة",
                "extract": "الزرافة حيوان ثديي من ذوات الحوافر، وهي أطول الحيوانات البرية الحية على الأرض.",
            }
        ]
    }
}


def _transport(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _sources_on(monkeypatch: pytest.MonkeyPatch, *, model: bool = True) -> None:
    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.setenv("ZUBAIR_WEB_MODEL", "on" if model else "off")


def _model_says(text: str, status: int = 200, content_type: str = "text/plain; charset=utf-8"):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "text.pollinations.ai":
            seen.append(unquote(request.url.path))
            return httpx.Response(status, text=text, headers={"content-type": content_type})
        return httpx.Response(404, json={})

    return handler, seen


# ————— الموسوعة الثانية —————


async def test_المعرفة_تُقرأ_بالقارئ_نفسه() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.marefa.org" and request.url.path == "/api.php"
        assert "Zubair" in request.headers["user-agent"]
        return httpx.Response(200, json=MAREFA_GIRAFFE)

    async with _transport(handler) as client:
        got = await sources.encyclopedia_summary(client, sources.ENCYCLOPEDIAS[0], "الزرافة")
    assert got is not None and got.source == "المعرفة: زرافة"
    assert got.kind == sources.ENCYCLOPEDIA
    assert got.definition is not None and got.definition.object == "حيوان", got.definition


async def test_وما_لا_تجده_بعنوانه_يُبحث_عنه_ويُوزَن() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if params.get("list") == "search":
            return httpx.Response(200, json={"query": {"search": [{"title": "زرافة"}]}})
        if params.get("titles") == "زرافة":
            return httpx.Response(200, json=MAREFA_GIRAFFE)
        return httpx.Response(200, json={"query": {"pages": [{"title": params.get("titles"), "missing": True}]}})

    async with _transport(handler) as client:
        got = await sources.encyclopedia_summary(client, sources.ENCYCLOPEDIAS[0], "زرافه")
    assert got is not None and got.title == "زرافة"


# ————— النموذج على الويب —————


async def test_النموذج_يُسأل_عن_الكلمة_وحدها_ويُقرأ_جوابه() -> None:
    handler, seen = _model_says("الغواصة هي سفينة بحرية تعمل تحت الماء.")
    async with _transport(handler) as client:
        got = await sources.ask_model(client, "الغواصة")
    assert got is not None and got.kind == sources.MODEL
    assert got.definition is not None and got.definition.object == "سفينه", got.definition
    assert len(seen) == 1 and "الغواصة" in seen[0]
    assert seen[0].strip("/") == sources.model_prompt("الغواصة"), "لا يُرسَل إلا السؤالُ عن الكلمة"


@pytest.mark.parametrize(
    ("text", "status", "content_type"),
    [
        ("<!DOCTYPE html><html>502</html>", 502, "text/html"),
        ("<!DOCTYPE html><html>ok</html>", 200, "text/html"),
        ("A submarine is a ship.", 200, "text/plain"),
        ("الغواصة " + "كلام " * 200, 200, "text/plain"),
        ("لا أعرف.", 200, "text/plain"),
    ],
)
async def test_وجوابٌ_لا_يصلح_لا_يُقرأ(text: str, status: int, content_type: str) -> None:
    handler, _ = _model_says(text, status, content_type)
    async with _transport(handler) as client:
        assert await sources.ask_model(client, "الغواصة") is None


async def test_ولا_يُرسَل_إليه_ما_ليس_موضوعاً_قصيراً() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("لم يكن يجب أن يُسأل")

    async with _transport(handler) as client:
        assert await sources.ask_model(client, "كلام طويل جداً " * 5) is None
        assert await sources.ask_model(client, "submarine") is None
        assert await sources.ask_model(client, "") is None


async def test_وسقوطه_لا_يُسقط_البحث() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("مهلة", request=request)

    async with _transport(handler) as client:
        assert await sources.ask_model(client, "الغواصة") is None


# ————— الشاهد —————


async def test_ما_قالته_موسوعةٌ_لا_يشهد_له_النموذج(monkeypatch: pytest.MonkeyPatch) -> None:
    """كان النموذجُ يشهد لجنسٍ قالته موسوعة، فموافقتُه وحدها تُجيز حفظه بلا رؤية أحد — حُذف (جرد الوهم خ١، 2026-11-03)."""
    _sources_on(monkeypatch)
    handler, seen = _model_says("الزرافة هي حيوان ذو رقبة طويلة.")
    async with _transport(handler) as client:
        agreed = await sources.corroborate("الزرافة", "الحيوان", sources.ENCYCLOPEDIA, client)
    assert agreed == ()
    assert seen == [], "لا يُسأل النموذجُ شاهداً"


async def test_وما_قاله_النموذج_تشهد_له_الموسوعة_لا_نموذجٌ_آخر(monkeypatch: pytest.MonkeyPatch) -> None:
    _sources_on(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host != "text.pollinations.ai", "النموذج لا يشهد لنفسه"
        return httpx.Response(200, json=MAREFA_GIRAFFE)

    async with _transport(handler) as client:
        assert await sources.corroborate("الزرافة", "حيوان", sources.MODEL, client) == ("المعرفة",)


async def test_والشاهد_مطفأٌ_بمتغيّر_البيئة(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("لا طلبَ والمصادرُ مطفأة")

    async with _transport(handler) as client:
        assert await sources.corroborate("الزرافة", "حيوان", sources.ENCYCLOPEDIA, client) == ()
        assert await sources.fallback("الزرافة", client) is None
    _sources_on(monkeypatch, model=False)
    async with _transport(handler) as client:
        assert await sources.corroborate("الزرافة", "حيوان", sources.ENCYCLOPEDIA, client) == ()


def test_الجنس_الواحد_بصوره() -> None:
    assert sources.same_genus("النجم", "نجم")
    assert sources.same_genus("سفينة", "السفينه")
    assert not sources.same_genus("حيوان", "نبات")
    assert not sources.same_genus("", "")
    assert sources.origin_of("المعرفة: زرافة") == "المعرفة"


# ————— ما لم تجده ويكيبيديا —————


async def test_ما_ليس_في_ويكيبيديا_يُطلَب_من_المعرفة(monkeypatch: pytest.MonkeyPatch) -> None:
    _sources_on(monkeypatch)

    async def nothing(*_args: object) -> None:
        return None

    monkeypatch.setattr(web_module, "_summary", nothing)
    monkeypatch.setattr(web_module, "_closest_title", nothing)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.marefa.org":
            return httpx.Response(200, json=MAREFA_GIRAFFE)
        raise AssertionError(f"لم يكن يجب أن يُسأل {request.url.host}")

    monkeypatch.setattr(sources, "_client", lambda: _transport(handler))
    got = await web_module.fetch_topic("الزرافة")
    assert got.text and got.source == "المعرفة: زرافة"


async def test_وما_ليس_في_موسوعة_يُسأل_عنه_النموذج(monkeypatch: pytest.MonkeyPatch) -> None:
    _sources_on(monkeypatch)

    async def nothing(*_args: object) -> None:
        return None

    monkeypatch.setattr(web_module, "_summary", nothing)
    monkeypatch.setattr(web_module, "_closest_title", nothing)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "text.pollinations.ai":
            return httpx.Response(200, text="الزقفوط هو قارب صغير.")
        return httpx.Response(200, json={"query": {"pages": [{"title": "x", "missing": True}], "search": []}})

    monkeypatch.setattr(sources, "_client", lambda: _transport(handler))
    got = await web_module.fetch_topic("الزقفوط")
    assert got.kind == sources.MODEL and got.source.startswith(sources.MODEL_LABEL)


# ————— في الدماغ: الشاهد يُجيز جنساً خارج القائمة، والنموذجُ وحده لا يُحفَظ —————


def _found(text: str, source: str, kind: str = sources.ENCYCLOPEDIA):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text.format(topic=topic), f"{source}: {topic}", None, title=topic, kind=kind)

    return fetch


async def test_جنسٌ_خارج_القائمة_يُحفَظ_بشاهد_ولا_يُحفَظ_بلاه(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _found("{topic} هو قارب صغير يستعمله الصيادون.", "المعرفة"))

    async def nobody(*_args: object, **_kwargs: object) -> tuple[str, ...]:
        return ()

    async def model_agrees(*_args: object, **_kwargs: object) -> tuple[str, ...]:
        return (sources.MODEL_LABEL,)

    monkeypatch.setattr(brain_module, "corroborate", nobody)
    lonely = await newborn(heritage=True)
    found = await lonely.look_up("الزقفوط")
    assert found.fact is not None and "من المعرفة" in found.said, found.said
    assert await lonely.auto_learn(found) is None, "قاربٌ ليس في القائمة ولا شاهدَ له"

    monkeypatch.setattr(brain_module, "corroborate", model_agrees)
    witnessed = await newborn(heritage=True)
    found = await witnessed.look_up("الزقفوط")
    assert found.agreed_by == (sources.MODEL_LABEL,) and "ووافق" in found.said, found.said
    assert await witnessed.auto_learn(found, encountered=True) is not None
    kept = witnessed.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "المقروء", kept


async def test_ما_قاله_النموذج_وحده_لا_يُحفَظ_ولو_كان_جنسه_معروفاً(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        brain_module, "fetch_topic", _found("{topic} هو حيوان صغير.", sources.MODEL_LABEL, sources.MODEL)
    )

    async def nobody(*_args: object, **_kwargs: object) -> tuple[str, ...]:
        return ()

    monkeypatch.setattr(brain_module, "corroborate", nobody)
    z = await newborn(heritage=True)
    found = await z.look_up("الزقفوط")
    assert found.fact is not None and found.kind == sources.MODEL
    assert "من نموذج ويب" in found.said, found.said
    assert not z.autonomous_accepts(found)
    assert await z.auto_learn(found) is None


# ————— النموذج على الويب: مغلقٌ افتراضاً خارج الدراسة الذاتية —————
#
# يُرسَل الموضوعُ في عنوان الطلب (`ask_model`)، وقد يكون كلمةً كتبها الأب. فبلا ضبطٍ لا يُسأل النموذجُ إلا في الرعي والمنهج
# والزحف (`sources.self_study`)، و`ZUBAIR_WEB_MODEL=on|off` يحسم في الاتجاهين.


def test_النموذج_مغلقٌ_افتراضاً_ويُفتَح_داخل_الدراسة_وحدها(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.delenv("ZUBAIR_WEB_MODEL", raising=False)
    assert not sources.model_enabled()
    with sources.self_study():
        assert sources.model_enabled()
    assert not sources.model_enabled(), "خرج من الدراسة فعاد مغلقاً"


def test_والضبطُ_الصريحُ_يحسم_في_الاتجاهين_والمصادرُ_الإضافية_تُغلقه_معها(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.setenv("ZUBAIR_WEB_MODEL", "on")
    assert sources.model_enabled()  # خارج الدراسة، بضبطٍ صريح
    monkeypatch.setenv("ZUBAIR_WEB_MODEL", "off")
    with sources.self_study():
        assert not sources.model_enabled()  # داخلها، مُطفأٌ صراحةً
    monkeypatch.setenv("ZUBAIR_WEB_MODEL", "on")
    monkeypatch.setenv("ZUBAIR_SOURCES", "wikipedia")
    assert not sources.model_enabled()


async def test_فتحُ_الدراسة_لا_يتسرّب_إلى_مهمّةٍ_بدأت_قبله(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.delenv("ZUBAIR_WEB_MODEL", raising=False)

    async def probe() -> bool:
        await asyncio.sleep(0.01)
        return sources.model_enabled()

    chat_task = asyncio.create_task(probe())  # كطلبِ أبٍ يعمل والرعيُ يجري بجانبه
    with sources.self_study():
        study_task = asyncio.create_task(probe())
        assert await study_task is True
    assert await chat_task is False


async def test_ما_يخصّ_كلامَ_الأب_لا_يصل_النموذجَ_والرعيُ_يصله(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZUBAIR_SOURCES", "all")
    monkeypatch.delenv("ZUBAIR_WEB_MODEL", raising=False)
    handler, seen = _model_says("الكرفنطس هو حيوان صغير.")
    async with _transport(handler) as client:
        assert await sources.fallback("الكرفنطس", client) is None
        assert seen == [], "سُئل النموذجُ عن كلمةٍ من كلام الأب"
        with sources.self_study():
            got = await sources.fallback("الكرفنطس", client)
    assert got is not None and got.kind == sources.MODEL
    assert len(seen) == 1 and "الكرفنطس" in seen[0]
