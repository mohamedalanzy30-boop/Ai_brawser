"""————— زاحفُه: يقرأ أكثر من موقعٍ بنفسه، وبأدب (2026-09-24) —————

طلبُ صاحب المشروع: «يعتمد على نفسه في المعلومات، مثل الزحف على أكثر من موقع».
فالبحثُ (`web.py`/`sources.py`) يجيب عن كلمةٍ يعرف أنه يجهلها؛ والزاحفُ يفتح صفحاتٍ لم
يطلبها أحد، ويتبع روابطها في الموقع نفسه، فيقرأ ما فيها — ومنه يتعلّم **ما لم يكن يعرف
أنه يجهله**: تعريفُ صدر كل صفحةٍ يمرّ بمرشِّح الحفظ نفسِه (`Zubair.autonomous_accepts`)،
وألفاظُها التي لا يعرفها تصير فجواتٍ يجوع إليها (`hunger.note_reading`).

والأدبُ فيه شرطٌ لا زينة:

 * **`robots.txt` يُقرأ قبل أوّل صفحة من كل موقع** ويُطاع (`urllib.robotparser` من المكتبة
   القياسية). وموقعٌ لا يُقرأ ملفُّه لعطبٍ عنده (٥xx أو انقطاع) لا يُزحَف عليه — والأصلُ
   في الشكّ الامتناع. أمّا ملفٌّ غير موجود (٤٠٤) فإذنٌ بالعُرف المعروف.
 * **مهلةٌ بين طلبين على الموقع الواحد** (`DELAY_SECONDS`)، وسقفٌ لعدد الصفحات في كل زحفة
   ولحجم الصفحة الواحدة: جوالٌ على بطاريته لا يُنزّل موقعاً كاملاً.
 * **لا يخرج من المواقع التي بدأ منها**، ولا يتبع رابطاً فيه استعلامٌ (`?` — صفحاتُ تحرير
   وبحثٍ وفهارس) ولا صفحةً خاصّة (`خاص:`، `ملف:`، `Special:` …).
 * **وعميلُه يعرّف نفسه** بالترويسة نفسها التي تُرسَل إلى ويكيبيديا (`web.USER_AGENT`).

والصفحةُ تُفكّ بـBeautifulSoup على محلّل المكتبة القياسية (`html.parser`) — بايثون خالص،
فيعمل داخل Chaquopy على أندرويد بلا عجلةٍ أصلية (قِيس: `py3-none-any`، بلا ملفّ `.so`).
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from urllib.parse import unquote, urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .web import TIMEOUT_SECONDS, USER_AGENT, clean

#: مواقعُ يبدأ منها إن لم يُعطَ غيرُها: موسوعةٌ عربية وموقعُ مقالاتٍ عربي — وكلاهما يأذن
#: `robots.txt` عنده بصفحات المقالات (قُرئ 2026-09-24).
DEFAULT_SEEDS: tuple[str, ...] = (
    "https://www.marefa.org/%D8%AD%D9%8A%D9%88%D8%A7%D9%86",  # «حيوان»: صفحةٌ كثيرةُ الروابط إلى مقالات
    "https://mawdoo3.com/",
)

#: ثانيتان بين طلبين على الموقع الواحد
DELAY_SECONDS = 2.0

#: أكثرُ ما يُفتح في زحفةٍ واحدة
MAX_PAGES = 5

#: أكبرُ صفحةٍ تُقرأ: صفحةُ «زرافة» في المعرفة ١٨٠ ك.ب.
MAX_BYTES = 1_500_000

#: فقرةٌ دون هذا الطول عنوانٌ أو تعليقٌ أو زرّ، لا كلام
PARAGRAPH_MIN = 40

#: أكثرُ ما يُحمَل من نصّ الصفحة إلى القارئ
MAX_TEXT = 6000

_ARABIC = re.compile(r"[ء-ي]")

#: صفحاتٌ ليست مقالات: خاصّةٌ وملفّاتٌ ونقاشاتٌ وتصنيفات — بالعربية والإنكليزية
_NOT_ARTICLE = re.compile(
    r"(^|/)(خاص|ملف|نقاش|مستخدم|قالب|ميدياويكي|مساعدة|بوابة|Special|File|Talk|User|Template|Help|Category):",
    re.IGNORECASE,
)

#: ما يُحذف من الصفحة قبل القراءة: شيفرةٌ وتنقّلٌ وحواشٍ
_NOISE = ("script", "style", "noscript", "nav", "header", "footer", "aside", "form", "table", "sup")

#: أين يكون نصُّ المقالة، بالترتيب: MediaWiki، ثم وسومُ HTML الدلالية
_MAIN = ("#mw-content-text", "article", "main", "#content", "body")


@dataclass(slots=True)
class Page:
    url: str
    title: str
    #: فقراتُ الصفحة العربية، متّصلةً بنقطة
    text: str
    #: روابطُها إلى صفحاتٍ في الموقع نفسه — ما يُزحَف إليه بعدها
    links: tuple[str, ...] = ()


@dataclass(slots=True)
class _Host:
    robots: RobotFileParser | None
    #: أيُزحَف عليه أصلاً؟ لا، إن تعذّرت قراءةُ `robots.txt` لعطبٍ عندهم
    open: bool
    last_at: float = field(default=-1e9)


def _host(url: str) -> str:
    return urlparse(url).netloc.lower()


def canonical(url: str) -> str:
    """صورةٌ واحدة للرابط: الحروفُ العربية في المسار مرمَّزةً كما يرسلها العميل.

    فالرابطُ نفسه يصل مرّةً «/زرافة» من صفحةٍ ومرّةً «/%D8%B2…» من ردّ الخادم، ولولا
    صورةٌ واحدة لفُتحت الصفحةُ مرّتين ولم يعرف أنه زارها.
    """
    try:
        return str(httpx.URL(url))
    except (httpx.InvalidURL, ValueError):
        return url


def _title(soup: BeautifulSoup) -> str:
    heading = soup.select_one("#firstHeading") or soup.find("h1")
    if heading is not None:
        text = heading.get_text(" ", strip=True)
        if text:
            return text
    raw = soup.title.get_text(" ", strip=True) if soup.title else ""
    # «زرافة - المعرفة» ← «زرافة»
    return re.split(r"\s+[-–|]\s+", raw)[0].strip()


def _followable(base: str, href: str) -> str | None:
    """رابطٌ مطلَق في الموقع نفسه يصلح أن يُزحَف إليه، أو None."""
    url, _ = urldefrag(urljoin(base, href))
    url = canonical(url)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != _host(base):
        return None
    if parsed.query or not parsed.path or parsed.path == "/":
        return None
    path = unquote(parsed.path)
    if _NOT_ARTICLE.search(path) or path.startswith(("/w/", "/api", "/index.php")):
        return None
    if re.search(r"\.(jpe?g|png|gif|svg|webp|pdf|zip|mp4|mp3|css|js)$", path, re.IGNORECASE):
        return None
    return url


def parse_page(url: str, html: str) -> Page:
    """صفحةُ HTML ← عنوانٌ وفقراتٌ عربية وروابطُ في الموقع نفسه."""
    url = canonical(url)
    soup = BeautifulSoup(html, "html.parser")
    title = _title(soup)
    main = next((node for selector in _MAIN if (node := soup.select_one(selector)) is not None), soup)
    links: list[str] = []
    seen: set[str] = set()
    for anchor in main.find_all("a", href=True):
        target = _followable(url, str(anchor["href"]))
        if target is not None and target not in seen and target != url:
            seen.add(target)
            links.append(target)
    for tag in main.find_all(_NOISE):
        tag.decompose()
    paragraphs: list[str] = []
    total = 0
    for node in main.find_all("p"):
        text = clean(node.get_text(" ", strip=True))
        if len(text) < PARAGRAPH_MIN or not _ARABIC.search(text):
            continue
        paragraphs.append(text.rstrip(".") + ".")
        total += len(text)
        if total >= MAX_TEXT:
            break
    return Page(url=url, title=title, text=" ".join(paragraphs)[:MAX_TEXT], links=tuple(links))


class Crawler:
    """زاحفٌ مؤدّب: `robots.txt` يُطاع، ومهلةٌ لكل موقع، وسقفٌ للصفحات والحجم."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        delay: float = DELAY_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._delay = max(0.0, float(delay))
        self._clock = clock
        self._sleep = sleep
        self._hosts: dict[str, _Host] = {}

    async def _wait(self, host: _Host) -> None:
        gap = self._delay - (self._clock() - host.last_at)
        if gap > 0:
            await self._sleep(gap)
        host.last_at = self._clock()

    async def _robots(self, url: str) -> _Host:
        name = _host(url)
        known = self._hosts.get(name)
        if known is not None:
            return known
        parsed = urlparse(url)
        entry = _Host(robots=None, open=False)
        self._hosts[name] = entry
        try:
            await self._wait(entry)
            response = await self._client.get(
                f"{parsed.scheme}://{parsed.netloc}/robots.txt", headers={"User-Agent": USER_AGENT}
            )
        except httpx.HTTPError:
            return entry
        if response.status_code in (401, 403):
            return entry
        if 400 <= response.status_code < 500:
            entry.open = True
            return entry
        if not response.is_success:
            return entry
        robots = RobotFileParser()
        robots.parse(response.text.splitlines())
        entry.robots = robots
        entry.open = True
        return entry

    async def allowed(self, url: str) -> bool:
        """أيأذن الموقعُ بهذه الصفحة لعميله؟"""
        host = await self._robots(url)
        if not host.open:
            return False
        return host.robots is None or host.robots.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str) -> Page | None:
        """صفحةٌ واحدة مقروءة، أو None إن مُنعت أو خابت أو لم تكن HTML."""
        if not await self.allowed(url):
            return None
        host = self._hosts[_host(url)]
        try:
            await self._wait(host)
            response = await self._client.get(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        except httpx.HTTPError:
            return None
        if not response.is_success or "html" not in response.headers.get("content-type", ""):
            return None
        if len(response.content) > MAX_BYTES:
            return None
        return parse_page(canonical(str(response.url)), response.text)

    async def crawl(self, seeds: Sequence[str], *, max_pages: int = MAX_PAGES) -> list[Page]:
        """يزحف من البذور، عرضاً قبل عمق، في مواقعها وحدها — حتى `max_pages` صفحةً فيها كلام."""
        queue = [canonical(url) for url in seeds if urlparse(url).scheme in ("http", "https")]
        visited: set[str] = set()
        pages: list[Page] = []
        while queue and len(pages) < max(0, int(max_pages)):
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            page = await self.fetch(url)
            if page is None:
                continue
            if page.text:
                pages.append(page)
            queue.extend(link for link in page.links if link not in visited)
        return pages


async def crawl(
    seeds: Sequence[str] = DEFAULT_SEEDS,
    *,
    max_pages: int = MAX_PAGES,
    client: httpx.AsyncClient | None = None,
    delay: float = DELAY_SECONDS,
) -> list[Page]:
    """زحفةٌ واحدة بعميلٍ يُفتح لها ويُغلق بعدها (أو بالعميل المُعطى)."""
    if client is not None:
        return await Crawler(client, delay=delay).crawl(seeds, max_pages=max_pages)
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=True) as own:
        return await Crawler(own, delay=delay).crawl(seeds, max_pages=max_pages)
