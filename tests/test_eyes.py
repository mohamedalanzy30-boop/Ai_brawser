"""————— أن تصل الصورة إلى عينه من الشبكة لا من الكاميرا —————

`test_seeing.py` أثبت أن الحاسّتين موصولتان حين يُشير الأب بالكاميرا ويسمّي.
وهذا يُثبت الطريق الآخر: صورةٌ تجيء من الشبكة ومعها اسمُها، فتدخل الشبكيةَ
والقشرةَ البصرية والقشرةَ تحت الصدغية — ويُعرَف الشكلُ بعدها.

ولا شبكةَ في هذا الملف: البكسلات تُبنى بيدنا. ما يُقاس هنا هو **الأنبوب** —
من بايتاتٍ فكّها المتصفّح إلى اسمٍ مقرونٍ بشكل — لا خدمةٌ خارجية قد تسقط اليوم
وتقوم غداً فتُكذّب ورقةَ الاختبار بلا ذنبٍ من الشيفرة.
"""

from __future__ import annotations

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.brain import MIN_LOOK_SALIENCE
from zubair.brain.core.eyes import (
    ALLOWED_TYPES,
    FRAME_PIXELS,
    ArticleEyes,
    Picture,
    frame_from_rgba,
)
from zubair.brain.core.senses import RawFrame
from zubair.brain.core.web import _thumbnail

Rgb = tuple[int, int, int]


# ————— رابطُ الصورة يُقرأ من ردّ الموسوعة نفسه —————


def test_رابط_الصورة_يُقرأ_من_الردّ_ولا_يُخمَّن() -> None:
    reply = {
        "title": "قط",
        "extract": "القط حيوان أليف",
        "thumbnail": {"source": "https://thumb.wikimedia.org/a/b/330px-cat.jpg"},
        "originalimage": {"source": "https://upload.wikimedia.org/a/b/cat.jpg"},
    }
    got = _thumbnail(reply)
    assert got == "https://thumb.wikimedia.org/a/b/330px-cat.jpg", "المقصوصةُ لا الأصل"

    assert _thumbnail({"title": "عدل"}) is None, "ومقالةٌ بلا صورةٍ لا تُخترَع لها"
    assert _thumbnail({"thumbnail": {}}) is None
    assert _thumbnail({"thumbnail": {"source": 7}}) is None, "وما ليس نصّاً يُردّ"
    assert _thumbnail({"thumbnail": {"source": "http://x/a.jpg"}}) is None, "ولا http عاري"
    assert _thumbnail("لا قاموس") is None


# ————— مشاهد تُبنى بيدنا، كما في `test_seeing.py` —————


def _canvas(size: int = 64, background: Rgb = (24, 24, 28)) -> np.ndarray:
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    for channel in range(3):
        rgba[:, :, channel] = background[channel]
    rgba[:, :, 3] = 255
    return rgba


def _bytes_of(rgba: np.ndarray) -> bytes:
    """ما يرسله المتصفّح: بكسلاتٌ خامٌ مسطّحة بعد أن فكّ هو الترميز."""
    return rgba.reshape(-1).tobytes()


def _disc(color: Rgb, radius: int = 20, size: int = 64) -> np.ndarray:
    rgba = _canvas(size)
    ys, xs = np.ogrid[:size, :size]
    mask = (xs - size // 2) ** 2 + (ys - size // 2) ** 2 <= radius * radius
    for channel in range(3):
        rgba[:, :, channel][mask] = color[channel]
    return rgba


def _stripes(color: Rgb, size: int = 64) -> np.ndarray:
    rgba = _canvas(size)
    ys, xs = np.ogrid[:size, :size]
    mask = (xs + ys) % 8 < 3
    for channel in range(3):
        rgba[:, :, channel][mask] = color[channel]
    return rgba


def _flat(value: int = 200, size: int = 64) -> np.ndarray:
    """صورةٌ مسطّحة بلا حدّ واحد: أسوأ ما يمكن أن يُحفَظ نموذجاً."""
    return _canvas(size, (value, value, value))


# ————— بناء الإطار: ما يصل من الواجهة يُصدَّق بقدر ما يُقاس —————


def test_البكسلات_تصير_إطاراً_ويُرَدّ_ما_ليس_صورة() -> None:
    pixels = _disc((235, 60, 50))
    frame = frame_from_rgba(64, 64, _bytes_of(pixels))
    assert isinstance(frame, RawFrame), "بكسلاتٌ صحيحةٌ تصير إطاراً"
    assert frame.width == 64 and frame.height == 64
    assert frame.rgba.size == 64 * 64 * 4

    assert frame_from_rgba(64, 64, b"\x00" * 10) is None, "طولٌ لا يطابق المقاس يُردّ"
    assert frame_from_rgba(0, 64, b"") is None, "ومقاسٌ صفريّ يُردّ"
    assert frame_from_rgba(-4, 8, b"\x00" * 128) is None, "ومقاسٌ سالب يُردّ"
    assert frame_from_rgba(4096, 4096, b"") is None, "ومقاسٌ لا شبكيةَ تحتمله يُردّ"


def test_الصورة_تقول_صفتها_فلا_يُخلَط_رسمٌ_بصورة() -> None:
    real = Picture(data=b"x", mime="image/jpeg", origin="ويكيبيديا: قط", drawn=False)
    drawn = Picture(data=b"x", mime="image/jpeg", origin="مولَّدة من وصف: قط", drawn=True)
    assert real.kind_ar == "صورة"
    assert drawn.kind_ar == "رسم", "المولَّدة تُسمّى رسماً — لا تُقدَّم على أنها الأصل"
    assert "image/svg+xml" not in ALLOWED_TYPES, "لا SVG: ملفُّ نصٍّ قد يحمل سكربتاً"
    assert ArticleEyes.name, "ولكلِّ مصدرٍ اسمٌ يُكتب في سجلّه"
    assert FRAME_PIXELS == 64, "ونظيرُه `RETINA_PIXELS` في app.js — الرقمان مقترنان"


# ————— النظرة التي تُسمّى: الطريق كاملاً —————


async def test_ينظر_إلى_شكلٍ_يُسمّى_له_فيعرفه_بعدها() -> None:
    zubair = await newborn(0xA11CE)
    ball = frame_from_rgba(64, 64, _bytes_of(_disc((235, 60, 50))))
    assert ball is not None

    assert zubair.see(ball).recognized is None, "وليدٌ لا يسمّي ما يراه"

    looked = zubair.look_at("كرة", ball)
    assert looked.learned is True, f"المنظر بارزٌ فدخل ({looked.salience:.2f})"
    assert looked.knew is None, "ولم يكن يعرفه قبل أن يُسمّى له"
    assert looked.known_count == 1, "فصار عنده اسمٌ مرئيٌّ واحد"

    seen = zubair.see(ball)
    assert seen.recognized is not None, "ويعرفه بعينه بعدها"
    assert seen.recognized.name == "كرة"


async def test_ولا_يسمّي_بذلك_الاسم_شكلاً_آخر() -> None:
    zubair = await newborn(0xB0B)
    ball = frame_from_rgba(64, 64, _bytes_of(_disc((235, 60, 50))))
    fence = frame_from_rgba(64, 64, _bytes_of(_stripes((240, 240, 120))))
    assert ball is not None and fence is not None

    zubair.look_at("كرة", ball)
    other = zubair.see(fence).recognized
    assert other is None or other.name != "كرة", "شكلٌ مختلفٌ لا يُسمّى باسم ما حُفظ"


async def test_المنظر_المسطّح_لا_يُتعلَّم_منه_ولا_يُدَّعى_أنه_تُعلِّم() -> None:
    zubair = await newborn(0xC0FFEE)
    flat = frame_from_rgba(64, 64, _bytes_of(_flat()))
    assert flat is not None

    looked = zubair.look_at("عدل", flat)
    assert looked.salience < MIN_LOOK_SALIENCE, f"مسطّحٌ بلا حدّ ({looked.salience:.3f})"
    assert looked.learned is False, "فلا يدخل قشرتَه"
    assert looked.known_count == 0, "ولا يُحسَب له اسمٌ مرئيّ لم يقع"


# ————— حارسُ عطبٍ وقع فعلاً: صورةٌ مخزَّنةٌ باسمِ غيرها —————


async def test_لا_تُسلَّم_صورةٌ_لاسمٍ_ليس_هو_ما_يُقرأ_الآن() -> None:
    """رابطٌ واحدٌ لكل مقالة كان يجعل المتصفّح يُعيد صورةَ ما قبلها من مخزنه.

    وقد وقع: بُحث عن «أسد» بعد «قط»، فأُعيدت صورةُ القطط، ودخلت بكسلاتُها
    قشرتَه باسم «أسد» — فصار التشابهُ بين نموذجَي «قط» و«أسد» في دماغه
    ١٫٠٠٠٠ بالقياس. أي أن عطبَ تخزينٍ في المتصفّح صار معرفةً كاذبةً في الطفل.

    فالاسمُ صار في الرابط، ويُقابَل بما في الجلسة: ما لا يُطابق لا يُخدَم.
    """
    from starlette.requests import Request

    from zubair.web import app as webapp

    reading = webapp.STATE.session.reading
    before = (reading.image, reading.image_name, reading.picture)
    reading.image = "https://thumb.wikimedia.org/a/b/cat.jpg"
    reading.image_name = "قط"
    reading.picture = None

    async def ask(query: str) -> int:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/see/picture",
            "query_string": query.encode("utf-8"),
            "headers": [],
        }
        return (await webapp.see_picture(Request(scope))).status_code

    try:
        assert await ask("of=أسد") == 404, "اسمٌ غيرُ الذي يُقرأ لا يُخدَم"
        assert await ask("") == 404, "وبلا اسمٍ لا يُخدَم"
        # والمقالةُ نفسُها لا تُختبَر هنا: جلبُها يمسّ الشبكة، وقد قِيس
        # الطريقُ كلُّه في المتصفّح. المقصودُ هنا الرفضُ وحده.
        assert reading.picture is None, "ولم تُجلَب صورةٌ في أيٍّ من الحالين"
    finally:
        reading.image, reading.image_name, reading.picture = before


async def test_وصورةٌ_جُلبت_ثم_تبدّلت_المقالةُ_أثناء_جلبها_لا_تُحفَظ_باسم_الجديدة(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """الجلبُ ثوانٍ على الشبكة بلا قفل، وفيها بحث الأبُ عن «أسد» بعد «قط» (`_show` يُبدّل الاسمَ ويُفرغ الصورة).

    وكان ما رجع يُكتب في الجلسة كيفما كان: صورةُ القطط تُحفَظ صورةً للمقالة الحاضرة («أسد»)، فيُخدَم منها طلبُ «أسد» —
    وبكسلاتُها تمضي إلى قشرته باسم «أسد»: العطبُ نفسُه الذي حرسه الاختبارُ قبل هذا، من بابٍ آخر.
    """
    from urllib.parse import urlencode

    from starlette.requests import Request

    from zubair.brain.core.eyes import Picture
    from zubair.web import app as webapp

    reading = webapp.STATE.session.reading
    before = (reading.image, reading.image_name, reading.picture)
    cat = Picture(data=b"cat-pixels", mime="image/jpeg", origin="ويكيبيديا: قط", drawn=False)
    lion = Picture(data=b"lion-pixels", mime="image/jpeg", origin="ويكيبيديا: أسد", drawn=False)
    fetched: list[str] = []

    class SlowEyes:
        async def picture(self, word: str, hint: str | None = None) -> Picture | None:
            fetched.append(word)
            if word == "قط":
                # وأثناء الجلب بحث الأبُ عن «أسد» — كما يفعل `_show`
                reading.image, reading.image_name, reading.picture = "https://thumb/lion.jpg", "أسد", None
                return cat
            return lion

    monkeypatch.setattr(webapp, "ArticleEyes", SlowEyes)
    reading.image, reading.image_name, reading.picture = "https://thumb/cat.jpg", "قط", None

    async def ask(name: str):
        # والاسمُ مُرمَّزٌ كما يرمّزه المتصفّح: Starlette تقرأ سلسلةَ الاستعلام الخامّ بـlatin-1
        scope = {"type": "http", "method": "GET", "path": "/api/see/picture",
                 "query_string": urlencode({"of": name}).encode("ascii"), "headers": []}  # fmt: skip
        return await webapp.see_picture(Request(scope))

    try:
        stale = await ask("قط")
        assert stale.status_code == 404, "صورةُ مقالةٍ لم تعد تُقرأ لا تُسلَّم"
        assert reading.picture is None, "ولا تُحفَظ صورةً للمقالة الجديدة"
        fresh = await ask("أسد")
        assert fresh.status_code == 200 and fresh.body == b"lion-pixels", "وطلبُ «أسد» يجلب صورةَ الأسد لا القطط"
        assert fetched == ["قط", "أسد"]
    finally:
        reading.image, reading.image_name, reading.picture = before


async def test_نظرةٌ_ثانيةٌ_للشيء_نفسه_تثبيتٌ_لا_اسمٌ_جديد() -> None:
    zubair = await newborn(0xD00D)
    ball = frame_from_rgba(64, 64, _bytes_of(_disc((235, 60, 50))))
    wider = frame_from_rgba(64, 64, _bytes_of(_disc((235, 60, 50), radius=24)))
    assert ball is not None and wider is not None

    zubair.look_at("كرة", ball)
    again = zubair.look_at("كرة", wider)
    assert again.knew == "كرة", "عرفها قبل أن تُسمّى ثانيةً — فهذه تثبيتٌ"
    assert again.known_count == 1, "ولا يُضاف اسمٌ ثانٍ لشيءٍ واحد"
