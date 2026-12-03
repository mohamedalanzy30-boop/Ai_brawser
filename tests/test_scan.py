"""————— عينُه أمام صفحةٍ ممسوحة —————

أصدقُ اختبارٍ لهذه الميزة: **صفحةٌ كاملة** (رسمها المتصفّح بخطٍّ وضجيجٍ وضغطِ JPEG
كما يفعل الماسح، انظر `zubair/tools/letters_pages.py`) تمرّ على الطريق كلِّه — تقطيعُ
الأسطر، وتقديرُ الحجم، وقراءةُ الحروف — ثم يُقارَن ما قرأه بالنصّ الحقيقي حرفاً بحرف.

وصفحتان لا واحدة:
  • **Times New Roman** — خطٌّ **حُجِز** فلم تره الشبكةُ قطّ في التعليم: يقيس التعميم.
  • **Simplified Arabic** — خطّ تعليمٍ بنصٍّ جديد: يقيس القراءةَ لا الحفظ.

والحدُّ الأعلى لـCER في كلٍّ منهما مكتوبٌ بجانب اختباره **بقياسه الفعلي وهامش**، لا بأملٍ:
انحدارُ الدقّة يُكسر هنا. ومن حسّن الأوزان فليُشدِّد الحدّ ويكتب رقمَه الجديد.
"""

from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.core import pdf, scan
from zubair.tools import letters_train as T

FIXTURES = Path(__file__).parent / "fixtures"


def _flate_gray_pdf(width: int, height: int, gray: np.ndarray, extra: str = "") -> bytes:
    body = zlib.compress(gray.tobytes())
    return (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n"
        + f"2 0 obj\n<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
        f"/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode {extra}"
        f"/Length {len(body)} >>\nstream\n".encode()
        + body
        + b"\nendstream\nendobj\n%%EOF\n"
    )


# ————— استخراج صور الصفحات —————


def test_صورةُ_رماديّة_مضغوطة_تُغلَّف_PNG_يفكّه_المتصفّح() -> None:
    gray = (np.arange(400 * 320) % 251).astype(np.uint8).reshape(400, 320)
    found = pdf.page_images(_flate_gray_pdf(320, 400, gray))
    assert found.unsupported == []
    (image,) = found.images
    assert image.mime == "image/png" and (image.width, image.height) == (320, 400)
    assert image.data.startswith(b"\x89PNG\r\n\x1a\n")
    # الصفوفُ بعد فكّ IDAT: بايتُ مرشّحٍ صفرٌ ثم البكسلات — كما تقرأ كلُّ مكتبة PNG
    idat_at = image.data.index(b"IDAT")
    size = int.from_bytes(image.data[idat_at - 4 : idat_at], "big")
    rows = np.frombuffer(zlib.decompress(image.data[idat_at + 4 : idat_at + 4 + size]), np.uint8)
    rows = rows.reshape(400, 321)
    assert (rows[:, 0] == 0).all()
    assert (rows[:, 1:] == gray).all(), "البكسلاتُ بلا تغيير"


def test_حبرٌ_معكوس_في_الملف_يُقلَب_إلى_حبرٍ_داكن() -> None:
    gray = np.full((300, 300), 30, np.uint8)  # في الملف: الورقُ ٣٠ والحبر مُعرَّفٌ معكوساً
    found = pdf.page_images(_flate_gray_pdf(300, 300, gray, "/Decode [1 0] "))
    (image,) = found.images
    idat_at = image.data.index(b"IDAT")
    size = int.from_bytes(image.data[idat_at - 4 : idat_at], "big")
    rows = np.frombuffer(zlib.decompress(image.data[idat_at + 4 : idat_at + 4 + size]), np.uint8)
    assert (rows.reshape(300, 301)[:, 1:] == 255 - 30).all()


def test_ما_لا_يفكّه_المتصفّح_يُعَدّ_ويُقال_ولا_يُبتلَع() -> None:
    fax = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /XObject /Subtype /Image /Width 800 /Height 1000 "
        b"/ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /CCITTFaxDecode /Length 4 >>\n"
        b"stream\nabcd\nendstream\nendobj\n%%EOF\n"
    )
    found = pdf.page_images(fax)
    assert found.images == []
    assert found.unsupported == ["CCITTFaxDecode"]


def test_شعارٌ_صغير_ليس_صفحة() -> None:
    logo = np.zeros((64, 64), np.uint8)
    assert pdf.page_images(_flate_gray_pdf(64, 64, logo)).images == []


def test_الملف_الممسوح_يخرج_صورةً_ولا_نصَّ_فيه() -> None:
    data = (FIXTURES / "page-times-new-roman.pdf").read_bytes()
    found = pdf.page_images(data)
    assert [i.mime for i in found.images] == ["image/jpeg"]
    assert found.images[0].data.startswith(b"\xff\xd8")
    assert pdf.read_pdf(data).text == "", "الملفُّ ممسوحٌ حقاً: لا طبقةَ نصٍّ تُغني عن العين"


# ————— تقطيع الصفحة —————


def test_الأسطر_تُقطَّع_من_مسقط_الحبر_الأفقي() -> None:
    page = np.full((400, 500), 245, np.uint8)
    for top in (40, 110, 180, 250):
        page[top : top + 30, 60:440] = 20
    page[300, 100] = 0  # غبارٌ لا يُعدّ سطراً
    bands = scan.line_bands(scan.ink_of(page))
    assert [(a, b) for a, b in bands] == [(40, 69), (110, 139), (180, 209), (250, 279)]


def test_ميلُ_الورق_يُقوَّم_قبل_التقطيع_وإلا_تمزّقت_الأسطر() -> None:
    """قِيس: ميلُ ١٫٢° على صفحةٍ عرضُها ١٠٠٠ بكسلٍ يزيح السطرَ ٢١ بكسلاً — أي ارتفاعَه —
    فوجد القارئُ ٢٠ سطراً بدل ٨ وخرج بركام (CER ٤٫٠). فهذا اختبارٌ لتلك الحال بعينها."""
    # أسطرٌ متقاربة كصفحةٍ حقيقية: حبرُ كلٍّ منها ١٦ صفّاً وبينها فراغُ ١٨ — أقلُّ من إزاحة الميل
    page = np.zeros((300, 1000), np.float32)
    for top in (60, 94, 128, 162, 196):
        page[top : top + 16, 80:920] = 1.0
    tilted = scan._shear(page, np.round(np.tan(np.radians(1.2)) * (np.arange(1000) - 500)).astype(int))

    assert len(scan.line_bands(tilted)) != 5, "بلا تقويم: الأسطرُ الخمسة لا تُقطَّع سليمةً"
    straightened = scan.deskew(tilted)
    assert len(scan.line_bands(straightened)) == 5, "بعد التقويم: خمسةُ أسطرٍ كما هي"

    assert scan.deskew(page) is page, "صفحةٌ مستقيمة لا تُمَسّ"


def test_صفحةٌ_فارغة_تُقال_فارغةً() -> None:
    net = scan.default_net()
    assert net is not None
    reading = scan.read_page(net, np.full((300, 300), 250, np.uint8))
    assert reading.lines == [] and reading.warning_ar


# ————— القراءة الفعلية —————


def _page(name: str) -> tuple[np.ndarray, list[str]]:
    gray = np.load(FIXTURES / f"{name}.gray.npz")["gray"]
    truth = (FIXTURES / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    return gray, truth


def _cer(read: list[str], truth: list[str]) -> float:
    joined_read, joined_truth = " ".join(read), " ".join(truth)
    return T.edit_distance(joined_read, joined_truth) / len(joined_truth)


@pytest.mark.parametrize(
    ("name", "ceiling"),
    [
        # الخطُّ المحجوز: لم تره الشبكةُ في التعليم أبداً. المقيس ٠٫٠٠٣ (٢٠٢٦-٠٩-١٨)
        ("page-times-new-roman", 0.02),
        # خطُّ تعليمٍ بنصٍّ جديد. المقيس ٠٫٠٠٣
        ("page-simplified-arabic", 0.02),
    ],
)
def test_عينه_تقرأ_صفحةً_ممسوحة_بنسبة_خطأ_مقيسة(name: str, ceiling: float) -> None:
    net = scan.default_net()
    assert net is not None, "أوزانُ العين غير مشحونة (zubair/brain/data/letters.npz)"
    gray, truth = _page(name)

    reading = scan.read_page(net, gray)

    assert len(reading.lines) == len(truth), f"أسطرٌ {len(reading.lines)} من {len(truth)}"
    cer = _cer(reading.lines, truth)
    assert cer <= ceiling, f"CER {cer:.3f} فوق الحدّ {ceiling}"
    # المقيس ٠٫٩٥: فوق عتبة القبول في الخادم (`EYE_MIN_CONFIDENCE`) بهامش، وإلا رُدّت صفحةٌ سليمة
    assert reading.confidence >= 0.90, f"ثقةٌ ضعيفة على صفحةٍ سليمة: {reading.confidence:.3f}"
