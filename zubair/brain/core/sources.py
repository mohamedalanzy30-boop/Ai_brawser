"""————— مصادرُه: أكثرُ من موسوعة، ونموذجٌ على الويب بلا تسجيل (2026-09-24) —————

طلبُ صاحب المشروع: «خلّيه يعتمد على نفسه في المعلومات — يزحف على أكثر من موقع،
ويستعمل نماذج على الويب بلا تسجيل دخول إن قدر». فصار لبحثه بعد ويكيبيديا طبقتان
وشاهد:

 ١) **موسوعاتٌ أخرى** بواجهة MediaWiki نفسها — «المعرفة» (marefa.org) أوّلها:
    ملخّصُ صدر المقالة بلا مفتاح، ويُستخرَج تعريفُه بـ`lead_definition` نفسِها فلا
    قارئَ ثانياً يخطئ على طريقته. وملفُّ `robots.txt` عندهم يمنع `/api/` و`/w/`
    ويترك `api.php` مفتوحاً — قُرئ قبل أن يُكتب سطر.
 ٢) **نموذجٌ لغويّ على الويب بلا تسجيل** (text.pollinations.ai): يُسأل عن **الكلمة
    وحدها** — لا عن جملةٍ من الحوار ولا عن شيءٍ يخصّ صاحبه — ويُطلب منه جملةُ تعريفٍ
    واحدة تُقرأ بالقارئ نفسه. وقِيس يوم بُني (2026-09-24، تسعةُ أسئلة): أجاب عن نصفها
    في ٨–١٦ ثانية («الغواصة ← سفينة»، «الياقوت ← حجر»، «الزرافة ← حيوان»)، وأسقط
    الباقي بـ٥٠٢ أو بالمهلة، وأدخل في جملةٍ تفصيلاً خاطئاً («رقبة حادة»). فهو **آخرُ
    ملجأ، وشاهدٌ ثانٍ — لا مرجع**.
 ٣) **الشاهد**: تعريفٌ وجده في موسوعة يُعرَض على النموذج، وتعريفٌ قاله النموذج لا
    شاهدَ له. فإن قال المصدرُ الآخر **الجنسَ نفسه** صار التعريف «مشهوداً»
    (`corroborate`) — وهو وحده ما يُجيز أن يُحفَظ جنسٌ خارج القائمة المغلقة بلا أن
    يراه أحد (`Zubair._plausible_definition`). والموسوعتان لا تشهد إحداهما للأخرى:
    «المعرفة» تنقل عن ويكيبيديا كثيراً، فاتفاقُهما قد يكون نسخاً لا تصديقاً. الشاهدُ
    مصدرٌ من **نوعٍ آخر**.

وكلُّ ذلك يُطفأ بمتغيّر البيئة `ZUBAIR_SOURCES=wikipedia` — والاختباراتُ تطفئه
افتراضاً (`tests/conftest.py`) فلا يلمس اختبارٌ شبكةً حقيقية — والنموذجُ وحده
بـ`ZUBAIR_WEB_MODEL=off`.

وكلُّه بايثون خالص فوق httpx: يعمل داخل Chaquopy على أندرويد كما يعمل على الحاسوب.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote

import httpx

from .web import (
    MIN_USEFUL_CHARS,
    TIMEOUT_SECONDS,
    USER_AGENT,
    WebResult,
    candidates,
    clean,
    fits_search,
    genus_key,
    lead_definition,
)

ENV_SOURCES = "ZUBAIR_SOURCES"
ENV_MODEL = "ZUBAIR_WEB_MODEL"

#: نوعا المصدر: الشاهدُ يجب أن يكون من غير نوع ما شهد له
ENCYCLOPEDIA = "موسوعة"
MODEL = "نموذج"


def extra_sources_enabled() -> bool:
    """أتُسأل مصادرُ غير ويكيبيديا؟ الأصلُ نعم؛ و`ZUBAIR_SOURCES=wikipedia` يعيده إليها وحدها."""
    return os.environ.get(ENV_SOURCES, "all").strip().lower() not in {"wikipedia", "off", "0", "none"}


#: هل نحن في دراسةٍ ذاتية (رعيٌ أو منهجٌ أو زحف)؟ — به يُفتَح النموذجُ على الويب افتراضاً (انظر `model_enabled`).
#: ContextVar لا علَمٌ عام: لكل مهمّةٍ (طلبُ الأب، حلقةُ الحياة) سياقُها، فلا يتسرّب فتحُ الدراسة إلى كلام الأب.
_STUDY: contextvars.ContextVar[bool] = contextvars.ContextVar("zubair_self_study", default=False)


@contextlib.contextmanager
def self_study() -> Iterator[None]:
    """داخل هذا السياق يعمل النموذجُ على الويب افتراضاً — مواضيعُ الدراسة الذاتية لا مواضيعُ كلام الأب."""
    token = _STUDY.set(True)
    try:
        yield
    finally:
        _STUDY.reset(token)


def model_enabled() -> bool:
    """أيُسأل النموذجُ على الويب؟

    `ZUBAIR_WEB_MODEL=on` دائماً، و`off` أبداً. **وبلا ضبطٍ (الأصل): في الدراسة الذاتية وحدها** (`self_study`) — فكلمةٌ كتبها
    الأبُ لا تذهب إلى طرفٍ ثالثٍ بنموذجه (يُرسَل الموضوعُ في عنوان الطلب: `ask_model`). وكلُّ مدخلٍ جديدٍ مغلقٌ حتى يُفتَح له.
    ويتبع المصادرَ الإضافية: `ZUBAIR_SOURCES=wikipedia` يُطفئه معها.
    """
    if not extra_sources_enabled():
        return False
    setting = os.environ.get(ENV_MODEL, "").strip().lower()
    if setting in {"off", "0", "no", "false"}:
        return False
    if setting in {"on", "1", "yes", "true", "always"}:
        return True
    return _STUDY.get()


# ————— الموسوعات: MediaWiki بلا مفتاح —————


@dataclass(frozen=True, slots=True)
class Encyclopedia:
    #: الاسم الذي يُقال للمستعمل: «من المعرفة»
    label: str
    #: نقطةُ `api.php` — والمسارُ مسموحٌ في `robots.txt` عندهم
    api: str


ENCYCLOPEDIAS: tuple[Encyclopedia, ...] = (Encyclopedia("المعرفة", "https://www.marefa.org/api.php"),)

_HEADERS = {"Accept": "application/json; charset=utf-8", "User-Agent": USER_AGENT}


async def _extract(client: httpx.AsyncClient, site: Encyclopedia, title: str) -> WebResult | None:
    """صدرُ مقالةٍ بعنوانها الحرفيّ (بعد التحويلات)، أو None إن لم تكن."""
    response = await client.get(
        site.api,
        headers=_HEADERS,
        params={
            "action": "query",
            "prop": "extracts",
            "exintro": "1",
            "explaintext": "1",
            "redirects": "1",
            "titles": title,
            "format": "json",
            "formatversion": "2",
        },
    )
    if not response.is_success:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    pages = (data.get("query") or {}).get("pages") or [] if isinstance(data, dict) else []
    page = pages[0] if pages and isinstance(pages[0], dict) else {}
    if not page or page.get("missing"):
        return None
    raw = page.get("extract")
    text = clean(raw if isinstance(raw, str) else "")
    if len(text) < MIN_USEFUL_CHARS:
        return None
    found = page.get("title") if isinstance(page.get("title"), str) else title
    return WebResult(
        text,
        f"{site.label}: {found}",
        None,
        title=found,
        definition=lead_definition(found, text),
    )


async def _search(client: httpx.AsyncClient, site: Encyclopedia, query: str) -> str | None:
    response = await client.get(
        site.api,
        headers=_HEADERS,
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": "1",
            "format": "json",
            "formatversion": "2",
        },
    )
    if not response.is_success:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    hits = (data.get("query") or {}).get("search") or [] if isinstance(data, dict) else []
    if not hits or not isinstance(hits[0], dict):
        return None
    found = hits[0].get("title")
    return found if isinstance(found, str) and found.strip() else None


async def encyclopedia_summary(client: httpx.AsyncClient, site: Encyclopedia, topic: str) -> WebResult | None:
    """صدرُ مقالة الموضوع في هذه الموسوعة — بالصور نفسها التي تُجرَّب في ويكيبيديا،
    ثم بأقرب عنوانٍ يجده بحثُها إن صلح جواباً (`fits_search`)."""
    for attempt in candidates(topic):
        got = await _extract(client, site, attempt)
        if got is not None:
            return got
    closest = await _search(client, site, topic)
    if closest and fits_search(topic, closest):
        return await _extract(client, site, closest)
    return None


# ————— النموذج على الويب: بلا تسجيل، وبلا شيءٍ يخصّ صاحبه —————

MODEL_URL = "https://text.pollinations.ai/"
MODEL_LABEL = "نموذج ويب"
#: قِيس ٨–١٦ ثانية لما أجاب؛ وما جاوز العشرين لم يُجب قط
MODEL_TIMEOUT_SECONDS = 20.0
#: جوابُ تعريفٍ واحد لا يطول: ما جاوز هذا ثرثرةٌ أو صفحةُ خطأ
MODEL_MAX_CHARS = 400
#: لا يُرسَل إلى النموذج إلا موضوعٌ قصير — كلمةٌ أو عبارة، لا جملةٌ من الحوار
MODEL_MAX_TOPIC = 40

_ARABIC = re.compile(r"[ء-ي]")


def model_prompt(topic: str) -> str:
    return (
        f"عرّف «{topic}» بجملة خبرية واحدة قصيرة بالعربية الفصحى تبدأ بكلمة «{topic}» "
        "ثم «هو» أو «هي» ثم جنسه العام. لا تكتب غير الجملة."
    )


async def ask_model(client: httpx.AsyncClient, topic: str) -> WebResult | None:
    """جملةُ تعريفٍ من النموذج على الويب، مقروءةً بالقارئ نفسه — أو None.

    وكلُّ عطبٍ يُبتلَع هنا بقصد: النموذجُ آخرُ ملجأ، وسقوطُه (وهو كثير) يعني أن
    يُقال «ما لقيت» كما كان يُقال قبله، لا أن يسقط البحثُ كلُّه.
    """
    got, _ = await _model_answer(client, topic)
    return got


async def _model_answer(client: httpx.AsyncClient, topic: str) -> tuple[WebResult | None, bool]:
    """ما قاله النموذج، ومعه: أجاب أصلاً؟ (مهلةٌ أو ٥٠٢ أو انقطاعٌ = لم يُجب) — به يُحسَب حضورُه."""
    topic = topic.strip()
    if not topic or len(topic) > MODEL_MAX_TOPIC or not _ARABIC.search(topic):
        return None, True
    try:
        response = await client.get(
            MODEL_URL + quote(model_prompt(topic), safe=""),
            headers={"User-Agent": USER_AGENT},
            timeout=MODEL_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError:
        return None, False
    if not response.is_success:
        return None, False
    if "html" in response.headers.get("content-type", ""):
        return None, True
    text = clean(response.text).strip()
    if not text or len(text) > MODEL_MAX_CHARS or "<" in text or not _ARABIC.search(text):
        return None, True
    definition = lead_definition(topic, text)
    if definition is None:
        return None, True
    return (
        WebResult(
            text,
            f"{MODEL_LABEL}: {topic}",
            None,
            title=topic,
            definition=definition,
            kind=MODEL,
        ),
        True,
    )


# ————— الطبقتان بعد ويكيبيديا —————


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=True)


async def fallback(topic: str, client: httpx.AsyncClient | None = None) -> WebResult | None:
    """ما لم تجده ويكيبيديا: الموسوعاتُ الأخرى بالترتيب، ثم النموذج. أو None.

    وكلُّ استثناءٍ شبكيّ يُمسَك لكل مصدرٍ على حدة: سقوطُ واحدٍ لا يمنع الذي بعده.
    """
    if not extra_sources_enabled():
        return None
    own = client is None
    active = client if client is not None else _client()
    try:
        for site in ENCYCLOPEDIAS:
            try:
                got = await encyclopedia_summary(active, site, topic)
            except httpx.HTTPError:
                got = None
            if got is not None:
                return got
        return await ask_model(active, topic) if model_enabled() else None
    finally:
        if own:
            await active.aclose()


@dataclass(frozen=True, slots=True)
class Testimony:
    """ما قاله شاهدٌ سُئل: أجاب أم سقط، ثم وافق أم خالف — أو `None` إن لم يقل جنساً يُقارَن، أو قاله ولا يُعرَف أيوافق."""

    witness: str
    answered: bool
    agreed: bool | None
    #: الجنسُ الذي قاله الشاهد، وعلاقتُه بجنس المصدر (`relate_genera`) — بهما يُقاس ما كان التعارضُ اللفظيُّ يخلطه
    genus: str = ""
    relation: GenusRelation | None = None


def _testimony(
    label: str, got: WebResult | BaseException | None, genus: str, answered: bool, relate: Relate
) -> Testimony:
    if isinstance(got, BaseException):
        return Testimony(label, answered=False, agreed=None)
    if got is None or got.definition is None or not genus_key(got.definition.object):
        return Testimony(label, answered=answered, agreed=None)
    theirs = got.definition.object
    relation = relate(genus, theirs)
    agreed = True if relation in AGREEING else False if relation == "incompatible" else None
    return Testimony(label, answered=True, agreed=agreed, genus=theirs, relation=relation)


async def corroborate(
    topic: str,
    genus: str,
    kind: str,
    client: httpx.AsyncClient | None = None,
    testimonies: list[Testimony] | None = None,
    relate: Relate | None = None,
) -> tuple[str, ...]:
    """من يشهد أن جنس «topic» هو «genus» من غير نوع المصدر الذي قاله؟

    ما قاله النموذج يُعرَض على الموسوعات. وما قالته موسوعةٌ **لا شاهدَ له**: كان يُعرَض على النموذج، فموافقةُ نموذجٍ
    واحد تُجيز حفظَ جنسٍ خارج القائمة بلا رؤية أحد، وهلوستُه تُنقص صدقَ الموسوعة — فحُذف (جرد الوهم خ١، 2026-11-03).
    ويُعاد اسمُ كلِّ شاهدٍ وافق — وفراغٌ إن لم يوافق أحد أو لم يُجب.
    ومن مرّر `testimonies` أُلحق بها حكمُ كلِّ شاهدٍ سُئل — وافق أو خالف أو سكت أو سقط —
    فيحسب منها صدقَ المصادر وحضورَها (`core/credibility.py`).

    و«وافق» = الجنسُ نفسُه أو جنسٌ أعلى أو أدنى منه فيما يعرفه (`relate`، يمرّره الدماغ من جُداريّه)،
    و«خالف» = جنسان يعرفهما متنافيان. ومن لم يمرّر `relate` لا يُخالَف عنده أحد: لا يُحكم بتنافٍ بلا معرفة.
    """
    if not extra_sources_enabled() or not genus_key(genus):
        return ()
    relate = relate or lexical_relation
    own = client is None
    active = client if client is not None else _client()
    heard: list[Testimony] = []
    try:
        if kind == MODEL:
            results = await asyncio.gather(
                *(encyclopedia_summary(active, site, topic) for site in ENCYCLOPEDIAS),
                return_exceptions=True,
            )
            heard.extend(
                _testimony(site.label, got, genus, True, relate)
                for site, got in zip(ENCYCLOPEDIAS, results, strict=True)
            )
    finally:
        if own:
            await active.aclose()
    if testimonies is not None:
        testimonies.extend(heard)
    return tuple(v.witness for v in heard if v.agreed)


def same_genus(a: str, b: str) -> bool:
    """«النجم» و«نجم» و«نجمه» جنسٌ واحد: يُقارَن المفتاحُ بلا «ال» وبلا تاءٍ مربوطة."""
    ka, kb = genus_key(a), genus_key(b)
    return bool(ka) and bool(kb) and ka.rstrip("ه") == kb.rstrip("ه")


# ————— أيتنافى جنسان؟ (2026-10-16) —————
#
# كان «التعارض» لفظيّاً: «حيوان» و«ثدييات» لفظان مختلفان فهما متنازعان، والنزاعُ نصفُ خطأٍ على الطرفين. وقِيس على عيّنةٍ
# من دماغ الأب (`docs/mechanisms-phase0.md`) أن أكثرَ «التعارضات» صورُ جنسٍ واحد أو جنسٌ وأعلاه. فالتنافي الآن يُثبَت ولا يُفترض:
# جنسان **يعرفهما كلاهما** وليس أحدُهما أعلى من الآخر فيما يعرف. وما لا يعرفه لا يُحسب لأحدٍ ولا عليه.

type GenusRelation = Literal["same", "related", "incompatible", "unknown"]
type Relate = Callable[[str, str], GenusRelation]
#: ما يُعدّ موافقةً يصدَّق بها الطرفان
AGREEING: frozenset[str] = frozenset({"same", "related"})


def genus_forms(word: str) -> frozenset[str]:
    """صورُ الجنس الواحد: مفتاحُه بلا تاءٍ مربوطة، ومفردُه إن كان جمعاً سالماً («الحيوانات» ← «حيوان»)."""
    key = genus_key(word)
    if not key:
        return frozenset()
    forms = {key.rstrip("ه")}
    if key.endswith("ات") and len(key) >= 5:
        forms.add(key[:-2].rstrip("ه"))
    elif key.endswith(("ون", "ين")) and len(key) >= 5:
        forms.add(key[:-2])
    return frozenset(f for f in forms if f)


def relate_genera(
    a: str,
    b: str,
    ancestors: Callable[[str], frozenset[str]],
    known: Callable[[str], bool],
) -> GenusRelation:
    """علاقةُ جنسين: نفسُه، أو أحدُهما أعلى من الآخر فيما يعرف، أو متنافيان (يعرفهما ولا صلة)، أو لا يُدرى.

    `ancestors(x)`: صورُ ما فوق `x` في سلسلة «جنس» عنده. و`known(x)`: أيعرف `x` جنساً (موضوعاً له جنس أو جنساً لشيء)."""
    fa, fb = genus_forms(a), genus_forms(b)
    if not fa or not fb:
        return "unknown"
    if fa & fb:
        return "same"
    if fb & ancestors(a) or fa & ancestors(b):
        return "related"
    if known(a) and known(b):
        return "incompatible"
    return "unknown"


def lexical_relation(a: str, b: str) -> GenusRelation:
    """بلا جُداري: الجنسُ نفسُه أو لا يُدرى — لا تنافيَ بلا معرفة."""
    fa, fb = genus_forms(a), genus_forms(b)
    return "same" if fa and fb and fa & fb else "unknown"


def origin_of(source: str) -> str:
    """اسمُ المصدر من تسميته: «المعرفة: زرافة» ← «المعرفة»."""
    return source.split(":", 1)[0].strip()
