"""زاحفُه: أكثرُ من موقع، بأدب — `robots.txt` يُطاع، ومهلةٌ لكل موقع، ولا خروجَ من المواقع التي بدأ منها.

لا شبكةَ حقيقية هنا: كلُّ موقعٍ عميلٌ مصطنَع يعرف صفحاته.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from tests.conftest import newborn
from zubair.brain.core.crawl import Crawler, canonical, crawl, parse_page

ROBOTS_OPEN = "User-agent: *\nDisallow: /w/\n"


def _page(title: str, body: str, links: tuple[str, ...] = ()) -> str:
    anchors = "".join(f'<a href="{href}">رابط</a>' for href in links)
    return (
        f"<html><head><title>{title} - موقع</title><script>var x = 'لا يُقرأ هذا أبداً ولا يدخل النص';</script></head>"
        f'<body><h1 id="firstHeading">{title}</h1><div id="mw-content-text"><p>{body}</p>{anchors}</div></body></html>'
    )


def _site(pages: dict[str, str], robots: str | None = ROBOTS_OPEN, robots_status: int = 200):
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        assert "Zubair" in request.headers["user-agent"], "يعرّف نفسه"
        if request.url.path == "/robots.txt":
            if robots is None:
                return httpx.Response(robots_status, text="")
            return httpx.Response(robots_status, text=robots)
        html = {canonical(url): body for url, body in pages.items()}.get(str(request.url))
        if html is None:
            return httpx.Response(404, text="")
        return httpx.Response(200, text=html, headers={"content-type": "text/html; charset=utf-8"})

    return handler, asked


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


LONG = "الزقفوط هو حيوان صغير يعيش في الغابات الكثيفة ويأكل الحشرات والثمار الناضجة."


def test_الصفحة_تُفكّ_عنواناً_وفقراتٍ_وروابطَ_في_الموقع_نفسه() -> None:
    html = _page(
        "زقفوط",
        LONG,
        (
            "/درنبوش",
            "https://other.example/x",
            "/w/index.php?title=x&action=edit",
            "/خاص:بحث",
            "/صورة.jpg",
            "#مرجع",
        ),
    )
    page = parse_page("https://site.example/زقفوط", html)
    assert page.title == "زقفوط"
    assert page.text.startswith("الزقفوط هو حيوان") and "var x" not in page.text
    assert page.links == (canonical("https://site.example/درنبوش"),), page.links


async def test_يزحف_عرضاً_في_الموقع_ولا_يعيد_صفحةً_ولا_يتجاوز_السقف() -> None:
    root = "https://site.example"
    pages = {
        f"{root}/أ": _page("أ", LONG, ("/ب", "/ج", "/أ")),
        f"{root}/ب": _page("ب", LONG, ("/أ", "/د")),
        f"{root}/ج": _page("ج", LONG),
        f"{root}/د": _page("د", LONG),
    }
    handler, asked = _site(pages)
    async with _client(handler) as client:
        found = await crawl([f"{root}/أ"], max_pages=3, client=client, delay=0)
    assert [p.title for p in found] == ["أ", "ب", "ج"]
    assert asked.count(f"{root}/robots.txt") == 1, "ملفُّ robots يُقرأ مرّةً لكل موقع"
    assert canonical(f"{root}/د") not in asked


async def test_ما_يمنعه_robots_لا_يُفتح() -> None:
    root = "https://site.example"
    pages = {f"{root}/أ": _page("أ", LONG, ("/سري/ب",)), f"{root}/سري/ب": _page("ب", LONG)}
    handler, asked = _site(pages, robots="User-agent: *\nDisallow: /سري/\n")
    async with _client(handler) as client:
        found = await crawl([f"{root}/أ"], max_pages=5, client=client, delay=0)
    assert [p.title for p in found] == ["أ"]
    assert canonical(f"{root}/سري/ب") not in asked


@pytest.mark.parametrize(("status", "opened"), [(404, True), (403, False), (500, False)])
async def test_وملفٌّ_غائبٌ_إذن_ومعطوبٌ_امتناع(status: int, opened: bool) -> None:
    root = "https://site.example"
    handler, _ = _site({f"{root}/أ": _page("أ", LONG)}, robots=None, robots_status=status)
    async with _client(handler) as client:
        found = await crawl([f"{root}/أ"], client=client, delay=0)
    assert bool(found) is opened


async def test_ويتمهّل_بين_طلبين_على_الموقع_الواحد() -> None:
    root = "https://site.example"
    pages = {f"{root}/أ": _page("أ", LONG, ("/ب",)), f"{root}/ب": _page("ب", LONG)}
    handler, _ = _site(pages)
    now = [0.0]
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    async with _client(handler) as client:
        crawler = Crawler(client, delay=2.0, clock=lambda: now[0], sleep=sleep)
        await crawler.crawl([f"{root}/أ"], max_pages=2)
    assert waits and all(abs(w - 2.0) < 1e-9 for w in waits), waits
    assert len(waits) == 2, "بين robots والصفحة الأولى، وبين الأولى والثانية"


async def test_ويقرأ_ما_زحف_إليه_فيحفظ_ويجوع() -> None:
    root = "https://site.example"
    text = f"{LONG} ويعيش قرب الدرنبوش والحلزوم في الوديان."
    pages = {
        f"{root}/زقفوط": _page("زقفوط", text, ("/كلب",)),
        f"{root}/كلب": _page("كلب", "الكلب هو نبات أليف يعيش في البيوت مع الناس منذ زمن بعيد جداً."),
    }
    handler, _ = _site(pages)
    async with _client(handler) as client:
        found = await crawl([f"{root}/زقفوط"], client=client, delay=0)
    z = await newborn(heritage=True)
    report = await z.crawl_read(found)
    assert report.pages == ("زقفوط", "كلب")
    # ما زحف إليه وحده ينتظر في مكتبته حتى يُذكر (المرحلة ٤)، ثم يُوحَّد بوسم المقروء
    assert z.parietal.lookup("زقفوط") is None and z.library.staged_for("زقفوط"), report
    await z.hear("شو الزقفوط؟")
    kept = z.parietal.lookup("زقفوط")
    assert kept is not None and kept.taught_by == "المقروء", (report, kept)
    assert len(report.kept) == 1 and report.offered == 1, "والكلبُ يعرفه بميراثه فلا يُكتب فوقه ما قرأه"
    assert all(r.fact.taught_by != "المقروء" for r in z.parietal.lookup_all("كلب"))
    assert report.noted >= 1 and "غابات" in z.appetite.seen, "وما جهله من ألفاظها صار فجوة"
