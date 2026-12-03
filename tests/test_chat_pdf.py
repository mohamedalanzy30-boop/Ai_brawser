"""————— ملفُّ PDF يُرفَق من الحوار —————

كان لرفعه زرٌّ في تبويب «يقرأ» وحده. وصار يُرفَق من شريط الحوار كسائر الكلام،
والإجازةُ تبقى في «يقرأ». وما يُختبر هنا ثلاثة عهود:

  ١) الملفُّ يظهر في مجرى الأب، ويجيبه ابنُه فيه بما جرى — لا صمت.
  ٢) **لا يُحفَظ حرفٌ بالرفع**: الحوار يعرض، والحفظ إجازةٌ في «يقرأ».
  ٣) ملفٌّ لا نصَّ فيه يبقى في الحوار ويُقال له لماذا، ولا يُساق إلى تبويبٍ فارغ.

والتطبيقُ يُركَّب هنا بلا `lifespan`: لا قرصَ يُمسّ ولا رعيٌ يبدأ، ودماغٌ جديدٌ
في الذاكرة لكل اختبار (انظر `conftest.py`).
"""

from __future__ import annotations

import gzip
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import numpy as np
import pytest
from conftest import newborn
from test_scan import _flate_gray_pdf

from zubair.web import app as web


def _pdf(*lines: str) -> bytes:
    """ملفُّ PDF أصغر ما يكون: مجرى محتوى واحدٌ بلا ضغط، وسلاسلُه UTF-16BE سداسيةً —
    وهي الصورة التي يُخرج بها القارئُ عربيةً صحيحة (انظر `_decode_string`)."""
    ops = "\n".join("<" + "".join(f"{ord(ch):04X}" for ch in line) + "> Tj T*" for line in lines)
    stream = f"BT\n{ops}\nET"
    return (
        "%PDF-1.4\n"
        "1 0 obj\n<< /Type /Page >>\nendobj\n"
        f"2 0 obj\n<< /Length {len(stream)} >>\nstream\n{stream}\nendstream\nendobj\n"
        "%%EOF\n"
    ).encode("latin-1")


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    saved = (web.STATE.child, web.STATE.storage, web.STATE.session)
    web.STATE.child = await newborn(heritage=True)
    web.STATE.session = web.Session()
    try:
        transport = httpx.ASGITransport(app=web.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://zubair") as c:
            yield c
    finally:
        web.STATE.child, web.STATE.storage, web.STATE.session = saved


async def _attach(client: httpx.AsyncClient, data: bytes, name: str = "كتاب.pdf") -> dict:
    reply = await client.post("/api/say/pdf", files={"file": (name, data, "application/pdf")})
    assert reply.status_code == 200, reply.text
    return reply.json()


async def test_مشبك_الرفع_في_الحوار_لا_في_يقرأ(client: httpx.AsyncClient) -> None:
    assert 'id="pdf-open"' in web._chat_panel()
    assert 'id="pdf-open"' not in web._read_panel(), "زرٌّ واحد لا زرّان"


async def test_ملفٌّ_فيه_نصٌّ_يظهر_في_الحوار_ويُجاز_في_يقرأ(client: httpx.AsyncClient) -> None:
    child = web.STATE.require()
    facts_before = child.metrics.facts

    data = await _attach(
        client,
        _pdf(
            "النمر حيوان مفترس.",
            "القطة حيوان أليف.",
            "حلب مدينة سورية قديمة.",
            "الشمس نجم كبير في السماء.",
        ),
        "حيوانات.pdf",
    )

    # ١) يُرى في مجرى الأب، ويجيبه ابنُه
    turns = web.STATE.session.turns
    assert turns[-2].role == "father" and "حيوانات.pdf" in turns[-2].text
    assert turns[-1].role == "child" and "«حيوانات.pdf»" in turns[-1].text

    # والإجازة في «يقرأ»: ينتقل الأبُ إليها كما في «ابحث عن…»
    assert data["goto"] == "read"
    reading = web.STATE.session.reading
    assert reading.stage == "review"
    assert reading.source is not None and reading.source.startswith("ملف PDF")
    assert 'id="facts"' in data["panel"]

    # ٢) ولا شيء حُفظ بالرفع
    assert child.metrics.facts == facts_before, "الرفعُ عرضٌ لا حفظ"


async def test_ملفٌّ_بلا_نصٍّ_يبقى_في_الحوار_ويُقال_له_لماذا(client: httpx.AsyncClient) -> None:
    # صفحةٌ بلا مجرى نصٍّ أصلاً: «صفحاتُه صورٌ» وليس «ليس PDF»
    empty = b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n%%EOF\n"

    data = await _attach(client, empty)

    assert "goto" not in data, "لا يُساق إلى «يقرأ» وليس فيه ما يُجاز"
    turns = web.STATE.session.turns
    assert turns[-2].role == "father"
    assert turns[-1].role == "child"
    assert "صور" in turns[-1].text, "يقول السببَ بالعربية"
    assert web.STATE.session.reading.stage == "idle"


FIXTURES = Path(__file__).parent / "fixtures"


async def _scan(client: httpx.AsyncClient, gray: np.ndarray, token: str, page: int = 0) -> dict:
    """ما يفعله المتصفّح بعد أن يفكّ صورةَ الصفحة: يردّ رماديَّها مضغوطاً، ومعه رمزُ ملفّها."""
    height, width = gray.shape
    reply = await client.post(
        "/api/scan/read",
        data={"page": str(page), "width": str(width), "height": str(height), "token": token},
        files={"pixels": ("page.gz", gzip.compress(gray.tobytes()), "application/gzip")},
    )
    assert reply.status_code == 200, reply.text
    return reply.json()


async def test_ملفٌّ_ممسوح_تنظر_إليه_العين_صفحةً_صفحة_ثم_يُجاز_في_يقرأ(
    client: httpx.AsyncClient,
) -> None:
    """الطريقُ كلُّه عبر الخادم: رفعٌ، فصورةُ الصفحة تخرج للمتصفّح، فرماديُّها يعود، فقراءة."""
    pdf_bytes = (FIXTURES / "page-simplified-arabic.pdf").read_bytes()
    gray = np.load(FIXTURES / "page-simplified-arabic.gray.npz")["gray"]

    start = await _attach(client, pdf_bytes, "ممسوح.pdf")
    assert start["scan"]["pages"] == 1, "يُقال للمتصفّح كم صفحةً يفكّ"
    token = start["scan"]["token"]
    assert token, "ورمزُ هذا الملفّ يُردّ مع كلّ صفحة"
    assert "goto" not in start, "لا انتقالَ قبل أن تُقرأ الصفحات"
    assert "أنظر إلى «ممسوح.pdf»" in web.STATE.session.turns[-1].text

    shown = await client.get(f"/api/scan/page?i=0&t={token}")
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"
    assert shown.content.startswith(b"\xff\xd8"), "صورةُ الصفحة تخرج كما هي ليفكّها المتصفّح"
    assert (await client.get(f"/api/scan/page?i=5&t={token}")).status_code == 404

    done = await _scan(client, gray, token)
    assert done["goto"] == "read", "اكتملت القراءةُ فينتقل الأبُ إلى «يقرأ»"
    said = web.STATE.session.turns[-1]
    assert said.role == "child" and "قارئ الحروف" in said.text, said.text
    assert "وأوّلُ سطرٍ قرأتُه: «" in said.text, "الأبُ يرى ما قرأه ليحكم بنفسه"
    assert web.STATE.session.reading.pages == [], "صورُ الصفحات تُترَك بعد القراءة"


async def test_صفحةٌ_لا_تُقرأ_بثقة_لا_يُبنى_عليها_فهم(client: httpx.AsyncClient) -> None:
    """أسوأ ما يفعله قارئٌ أن يُخرج ركاماً فيبدو أنه قرأ. صفحةٌ أشرطةٌ سوداء لا حروف."""
    gray = np.full((500, 600), 240, np.uint8)
    for top in (60, 160, 260, 360):
        gray[top : top + 40, 80:520] = 15
    pdf_bytes = _flate_gray_pdf(600, 500, gray)

    start = await _attach(client, pdf_bytes)
    assert start["scan"]["pages"] == 1
    done = await _scan(client, gray, start["scan"]["token"])

    assert "goto" not in done, "لا انتقالَ إلى «يقرأ» بلا ما يُجاز"
    assert web.STATE.session.reading.stage == "idle"
    assert "ما يُوثَق به" in web.STATE.session.turns[-1].text


async def test_ملفٌّ_ثانٍ_أثناء_قراءة_الأول_لا_تختلط_صفحاتُهما(client: httpx.AsyncClient) -> None:
    """أُرفق ملفٌّ ممسوحٌ ثانٍ والأولُ ما زال يُقرأ: حلقةُ الصفحة للأول ما زالت ترسل رماديَّ صفحاته بأرقامها.

    وكانت تُقرأ قراءاتٍ للملف الثاني: فهمُ «أشرطة.pdf» يُبنى من حروف «ممسوح.pdf» ويُعرَض للإجازة باسمه. فكلُّ صفحةٍ
    تحمل رمزَ ملفّها، وما لا يطابق الملفَّ الحاضر لا يُخدَم ولا يُقرأ.
    """
    first = await _attach(client, (FIXTURES / "page-simplified-arabic.pdf").read_bytes(), "ممسوح.pdf")
    words = np.load(FIXTURES / "page-simplified-arabic.gray.npz")["gray"]  # صفحةُ الأول: نصٌّ عربيٌّ يُقرأ بثقة
    bars = np.full((500, 600), 240, np.uint8)
    for top in (60, 160, 260, 360):
        bars[top : top + 40, 80:520] = 15
    second = await _attach(client, _flate_gray_pdf(600, 500, bars), "أشرطة.pdf")
    old, new = first["scan"].get("token", ""), second["scan"].get("token", "")

    late = await _scan(client, words, old)  # صفحةُ الأول تصل بعد أن حلّ الثاني محلَّه
    reading = web.STATE.session.reading
    assert reading.file_label == "أشرطة.pdf"
    assert reading.page_readings == [None], "صفحةُ الملف الأول قُرئت في مكان صفحة الثاني"
    assert late.get("stale") is True and "goto" not in late, late.keys()
    assert (await client.get(f"/api/scan/page?i=0&t={old}")).status_code == 404, "ولا تُخدَم صورتُها من الجديد"

    done = await _scan(client, bars, new)  # وصفحةُ الثاني نفسُها تُقرأ له
    assert "goto" not in done and "«أشرطة.pdf»" in web.STATE.session.turns[-1].text
    assert "ما يُوثَق به" in web.STATE.session.turns[-1].text, "أشرطةٌ لا حروف: لا يُبنى عليها فهم"

    # والصفحةُ تردّ الرمز وتقف عند `stale` — لا متصفّحَ هنا، فالحارسُ على الشيفرة المبنيّة (`npm run build` في static-src)
    js = (Path(web.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert "body.append('token', token)" in js and "data.stale" in js and "scanning !== token" in js


async def test_ما_ليس_PDF_يُقال_إنه_ليس_PDF(client: httpx.AsyncClient) -> None:
    await _attach(client, b"hello", "ملاحظات.pdf")

    assert web.STATE.session.turns[-1].text == "هذا الملف ليس PDF."


async def test_طلبٌ_بلا_ملف_لا_يُضيف_شيئاً_للحوار(client: httpx.AsyncClient) -> None:
    reply = await client.post("/api/say/pdf", data={"other": "x"})

    assert reply.status_code == 200
    assert reply.json()["bad"] is True
    assert web.STATE.session.turns == []
