"""————— قراءة نصّ الـPDF من الصفر —————

بلا مكتبة، كما بُني كلُّ شيء في هذا الدماغ. وفكُّ الضغط وحده يأتي من `zlib`
لأنه في بايثون أصلاً، ولا معنى لكتابة zlib بيدٍ حين تكون في كل تثبيتٍ نسخةٌ
مُحسَّنة منه.

———— وحدودُه تُقال قبل مزاياه ————

الـPDF ليس صيغة نصّ: هو **أوامرُ طباعة**. الملف يقول «ضع هذا الرمز في هذا
الموضع بهذا الخطّ»، ولا يقول «هذه كلمة». فاستخراجُ النصّ منه استنتاجٌ لا قراءة،
ويسقط في ثلاث حالاتٍ شائعة — والعربية أسوأ ما يقع فيها:

 ١) **ملفٌّ مصوَّر** (صفحاتٌ ممسوحة ضوئياً): لا نصَّ فيه أصلاً، بل صورة. وهذا
    الملف لا يقرؤه؛ بل تُستخرَج صورُ صفحاته (`page_images` أدناه) لتمرّ على
    عينه فيقرأ حروفَها (`letters.py`). وما عجز عن فكّه يُقال.
 ٢) **خطٌّ مُضمَّن بترميزٍ خاص** بلا خريطة `ToUnicode`: الرموز في الملف أرقامُ
    أشكالٍ في الخطّ لا حروفاً، فتخرج حروفاً مبعثرة. وهذا شائعٌ جداً في الملفات
    العربية.
 ٣) **العربية المتّصلة**: بعض المولِّدات تكتب الأشكال المتّصلة (ـعـ، ـع) بدل
    الحروف الأصلية، فتخرج كلماتٌ لا يعرفها معجمُه. ويُعالَج ما شاع منها بردّ
    الأشكال إلى أصولها أدناه.

فالقاعدة الحاكمة هنا: **يُقال العجز ولا يُبتلَع الملف صامتاً**. صفحةٌ لا تُقرأ
تُحسب وتُعرَض، ونتيجةٌ فارغة تقول لماذا فرغت. وأسوأ ما يمكن أن يفعله هذا الملف
أن يُخرج ركاماً من الحروف فيبدو أنه قرأ.
"""

from __future__ import annotations

import re
import unicodedata
import zlib
from dataclasses import dataclass

import numpy as np


@dataclass(slots=True)
class PdfText:
    """ما خرج من الملف، ولماذا لم يخرج أكثر."""

    text: str
    #: كم صفحةً وُجدت
    pages: int
    #: وكم منها أخرجت نصّاً
    pages_with_text: int
    #: سببُ العجز بالعربية إن كان الناتج فارغاً أو ضئيلاً
    warning_ar: str | None


def _bytes_to_latin(data: bytes) -> str:
    return data.decode("latin-1")


def _inflate(data: bytes) -> bytes | None:
    """فكُّ ضغط `FlateDecode`. ويُرجِع None لما لا يُفكّ."""
    for wbits in (15, -15):
        try:
            return zlib.decompress(data, wbits)
        except zlib.error:
            continue
    # ملفٌّ مبتور: يُفكّ ما أمكن منه بدل أن يُطرَح كلُّه
    try:
        obj = zlib.decompressobj()
        out = obj.decompress(data)
        return out or None
    except zlib.error:
        return None


# ————— الأشكال المتّصلة —————
#
# بعض المولِّدات تكتب صورة الحرف في موضعه (أوّلية، وسطى، نهائية) بدل الحرف
# نفسه، فتخرج كلمةٌ لا يعرفها المعجم. والمدى FE70–FEFF هو مدى هذه الأشكال في
# يونيكود، وردُّها إلى أصولها تحويلٌ معياريّ.

#: وتُحذف علامات التشكيل المنفصلة التي خلّفها الفكّ — إلا علامات المدّة والهمزة
#: (0653–0655): النفكّ نفسه يُفكّك ؤ/ئ/أ/إ/آ تفكيكاً قانونياً إلى حرفٍ أصليّ
#: وإحدى هذه العلامات حتى في نصٍّ مُرمَّز سليماً — لا الأشكال المتّصلة وحدها —
#: فكان حذفها مع بقية التشكيل يُفقد الهمزة من كل ملفٍّ يُقرأ: «سؤال» تصير
#: «سوال». فتبقى لتُعاد بها الحروف الأصلية بإعادة التركيب (NFC) بعد الحذف.
_STRIP_MARKS = re.compile("[ؐ-ًؚ-ْٖ-ٰٟۖ-ۭ]")


def unshape(text: str) -> str:
    # NFKD يفكّ الأشكال إلى حروفها الأصلية، ويفكّ اللام-ألف إلى حرفين.
    normalized = unicodedata.normalize("NFKD", text)
    stripped = _STRIP_MARKS.sub("", normalized)
    return unicodedata.normalize("NFC", stripped)


# ————— قراءة السلاسل من مجرى المحتوى —————
#
# أوامر النصّ في الـPDF ثلاثة تهمّنا: `Tj` تطبع سلسلة، و`TJ` تطبع مصفوفةً من
# سلاسل وأرقامِ تباعد، و`'`/`"` تطبعان بعد سطرٍ جديد. وما عداها أوامرُ رسمٍ لا
# نصّ فيها.

#: السلسلة بين قوسين، والهروب `\(` و`\)` و`\\` يمنع القوس من إنهائها.
#: والسلسلة الستّ عشرية بين `<` و`>` تُقرأ رموزاً من محرفين أو أربعة.
_TEXT_OP = re.compile(
    r"(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]*>)\s*(?:TJ|Tj|'|\")"
    r"|\[((?:[^\]\\]|\\.)*)\]\s*TJ"
    r"|(T\*|Td|TD|ET)",
    re.DOTALL,
)

_PARTS = re.compile(r"(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]*>)|(-?\d+(?:\.\d+)?)", re.DOTALL)


def _text_from_content(content: str) -> str:
    out: list[str] = []
    for match in _TEXT_OP.finditer(content):
        if match.group(3):
            out.append("\n")
            continue
        single = match.group(1)
        if single:
            out.append(_decode_string(single))
            continue
        array = match.group(2)
        if array:
            for part in _PARTS.finditer(array):
                if part.group(1):
                    out.append(_decode_string(part.group(1)))
                # تباعدٌ سالبٌ كبير يعني فراغاً بين كلمتين. والعتبة عُرفية في كل
                # قارئ — دونها تلتصق الكلمات، وفوقها تتقطّع.
                elif part.group(2) and float(part.group(2)) < -140:
                    out.append(" ")
    return "".join(out)


_ESCAPES = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "b": "\b",
    "f": "\f",
    "(": "(",
    ")": ")",
    "\\": "\\",
}

_WHITESPACE = re.compile(r"\s+")


def _decode_string(token: str) -> str:
    if token.startswith("<"):
        raw = _WHITESPACE.sub("", token[1:-1])
        # رقمٌ فرديٌّ من الأرقام السداسية عشرية يُكمَّل بصفرٍ لاحقٍ كما ينص معيار
        # PDF؛ وبلا هذا يسقط آخر بايت صامتاً من كل سلسلة بعدد بايتات فردي
        hex_text = raw + "0" if len(raw) % 2 == 1 else raw
        # الرموز الستّ عشرية غالباً UTF-16BE في الملفات التي تحمل خريطة يونيكود،
        # وهي وحدها التي تُخرج عربيةً صحيحة.
        # بايتٌ واحد لا زوج له (خطٌّ أحاديّ البايت غالباً) لا يصلح لهذه القراءة
        # زوجاً زوجاً، فيُقرأ مباشرة بدل أن يُطرَح كاملاً بلا أثر
        if len(hex_text) < 4:
            return chr(int(hex_text, 16)) if len(hex_text) == 2 else ""
        # فكُّ UTF-16BE لا `chr` لكلّ أربعة: `<D83DDE00>` زوجٌ بديلٌ واحد (وجهٌ ضاحك)، و`chr`
        # كان يُخرجه نصفين يتيمين يرمي بهما `encode("utf-8")` — وطريقُ حفظ الدماغ يمرّ به.
        # فالزوجُ الكامل يُجمَع حرفاً، ونصفُه الوحيد (خطٌّ بأرقام أشكالٍ لا حروف) يصير U+FFFD.
        # والبايتان الأخيران من عددٍ لا يقسم أربعةً يُسقَطان كما كانا.
        whole = len(hex_text) - len(hex_text) % 4
        return bytes.fromhex(hex_text[:whole]).decode("utf-16-be", errors="replace")

    body = token[1:-1]
    out_chars: list[str] = []
    i = 0
    while i < len(body):
        ch = body[i]
        if ch != "\\":
            out_chars.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(body):
            break
        nxt = body[i]
        if nxt in _ESCAPES:
            out_chars.append(_ESCAPES[nxt])
            i += 1
            continue
        if "0" <= nxt <= "7":
            octal = nxt
            i += 1
            while len(octal) < 3 and i < len(body) and "0" <= body[i] <= "7":
                octal += body[i]
                i += 1
            out_chars.append(chr(int(octal, 8)))
            continue
        out_chars.append(nxt)
        i += 1
    return "".join(out_chars)


# ————— الملف كلُّه —————

_ARABIC = re.compile("[؀-ۿ]")
_OBJECT = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", re.DOTALL)
_IS_PAGE = re.compile(rb"/Type\s*/Page\b")
_SKIP_STREAM = re.compile(rb"/Subtype\s*/Image|/Type\s*/Font|/FontFile")
_HAS_FILTER = re.compile(rb"/Filter")
_IS_FLATE = re.compile(rb"FlateDecode")


def looks_arabic(text: str) -> bool:
    """أيبدو هذا نصّاً عربياً مقروءاً؟ به يُعرَف أن الاستخراج نجح أو خرج ركاماً."""
    arabic = len(_ARABIC.findall(text))
    dense = len(re.sub(r"\s", "", text))
    return arabic >= 20 and arabic / max(1, dense) > 0.3


def read_pdf(data: bytes) -> PdfText:
    """يستخرج نصّ الملف.

    ولا يرمي استثناءً على ملفٍّ لا يُقرأ: يُرجِع نصّاً فارغاً وسبباً بالعربية —
    لأن الأب يقرأ السبب، ولا يقرأ استثناءً.
    """
    if not data.startswith(b"%PDF"):
        return PdfText("", 0, 0, "هذا الملف ليس PDF.")

    # لا يُقرأ جدول المراجع (`xref`): كثيرٌ من الملفات جداولُها معطوبة أو
    # مضغوطة، وقارئٌ يعتمد عليها يسقط على ملفاتٍ تفتحها كلُّ البرامج. فتُمسَح
    # الأجسام مسحاً مباشراً — أبطأ وأصلب.
    streams: list[tuple[bytes, bytes]] = []
    pages = 0

    for match in _OBJECT.finditer(data):
        body = match.group(3) or b""
        if _IS_PAGE.search(body):
            pages += 1
        stream_at = body.find(b"stream")
        if stream_at < 0:
            continue
        dict_part = body[:stream_at]
        # بعد `stream` سطرٌ جديد قد يكون \r\n أو \n وحده
        start = match.start() + match.group(0).find(b"stream") + len(b"stream")
        if start < len(data) and data[start : start + 1] == b"\r":
            start += 1
        if start < len(data) and data[start : start + 1] == b"\n":
            start += 1
        end_at = data.find(b"endstream", start)
        if end_at < 0:
            continue
        streams.append((dict_part, data[start:end_at]))

    pieces: list[str] = []
    pages_with_text = 0
    compressed_unread = 0

    for dict_part, body in streams:
        # الصور والخطوط تُتجاوز: لا نصَّ فيها، وفكُّها إهدارُ وقتٍ على جوال
        if _SKIP_STREAM.search(dict_part):
            continue
        payload: bytes | None = body
        if _HAS_FILTER.search(dict_part):
            if _IS_FLATE.search(dict_part):
                payload = _inflate(body)
                if payload is None:
                    compressed_unread += 1
                    continue
            else:
                # مرشّحاتٌ أخرى (LZW، JBIG2، DCT…) لا تُفكّ هنا، وتُحسب ولا تُبتلَع
                compressed_unread += 1
                continue
        piece = _text_from_content(_bytes_to_latin(payload))
        if piece.strip():
            pages_with_text += 1
            pieces.append(piece + "\n")

    # `pages_with_text` يعدّ مجاري المحتوى لا الصفحات — وصفحةٌ واحدة قد تحمل
    # أكثر من مجرى. فلا يُقال إنها أكثر ممّا في الملف: هذا حدٌّ أعلى صادق، لا
    # عدّ دقيقٌ لكل صفحة (القارئ لا يربط مجرى بصفحته أصلاً).
    if pages > 0:
        pages_with_text = min(pages_with_text, pages)

    text = unshape("".join(pieces))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    warning_ar: str | None = None
    if not text:
        if compressed_unread > 0:
            warning_ar = "الملف مضغوطٌ بطريقةٍ لا أفكّها، أو صفحاته صور. جرّب أن تنسخ النصّ وتلصقه."
        elif pages > 0:
            warning_ar = "صفحاتُ الملف صورٌ لا نصّ فيها — لا أستطيع قراءتها. انسخ النصّ والصقه."
        else:
            warning_ar = "لم أجد في الملف نصّاً أقرؤه."
    elif not looks_arabic(text):
        warning_ar = (
            "قرأتُ الملف لكن ما خرج ليس عربيةً مفهومة — غالباً خطُّه مضمَّنٌ "
            "بترميزٍ خاص. راجع ما فهمتُه قبل أن تحفظه، أو الصق النصّ بدل الملف."
        )

    return PdfText(text=text, pages=pages, pages_with_text=pages_with_text, warning_ar=warning_ar)


# ————— صفحاتٌ يراها لا نصٌّ يُستخرَج —————
#
# الملفُّ الممسوح ضوئياً لا نصَّ فيه: كلُّ صفحةٍ **صورةٌ** واحدة. وهذه الدالّة لا تفكّ
# الصورة (يفكّها المتصفّح، كما في `eyes.py`)، بل تُخرجها من الملف كما هي، لتمرّ
# على شبكيته وقشرته فيقرأ حروفَها بعينه (`letters.py`، `scan.py`).
#
# ولا تُخرج إلا ما يفكّه المتصفّح فكّاً مأموناً:
#   • `DCTDecode` (JPEG): يُسلَّم بايتاته كما هي.
#   • `FlateDecode` بألوان الرماديّ أو RGB: يُغلَّف بغلاف PNG (IDAT هو نفسُه
#     مجرى zlib الذي في الملف إن كان بمرشّح PNG، وإلا يُضاف له بايتُ المرشّح).
# وما عدا ذلك (CCITT، JBIG2 — وهما الأشيعُ في الممسوحات الأبيض والأسود —
# وJPX، وألوانٌ مفهرسة) **يُعَدّ ويُقال**، ولا يُتظاهَر بأنه قُرئ.

_IMAGE = re.compile(rb"/Subtype\s*/Image")
#: `\b` قبل النظرة السالبة لازمة: بلاها يتراجع `\d+` عن آخر رقم فتفشل النظرةُ على «12 0 R»
#: وتنجح على «1» — فيُقرأ المجرى بايتاً وتضيع الصفحة (وُجد بتدقيق 2026-09-23).
_LENGTH = re.compile(rb"/Length\s+(\d+)\b(?!\s+\d+\s+R)")
_LENGTH_REF = re.compile(rb"/Length\s+(\d+)\s+(\d+)\s+R")
_FILTERS = re.compile(rb"/Filter\s*(\[[^\]]*\]|/\w+)")
_NAMES = re.compile(rb"/(\w+)")
_INT = {
    name: re.compile(rb"/" + name.encode() + rb"\s+(\d+)")
    for name in ("Width", "Height", "BitsPerComponent", "Predictor", "Colors", "Columns")
}
_COLORSPACE = re.compile(rb"/ColorSpace\s*/(\w+)")
_DECODE_INVERTED = re.compile(rb"/Decode\s*\[\s*1\s+0(?:\s+1\s+0){0,2}\s*\]")

#: أصغرُ ضلعٍ لصورةٍ تُعدّ صفحةً — شعاراتٌ وأختامٌ أصغر من هذا لا تُقرأ سطوراً
MIN_PAGE_SIDE = 300


@dataclass(slots=True)
class PageImage:
    #: `image/jpeg` أو `image/png` — ما يفكّه المتصفّح
    mime: str
    data: bytes
    width: int
    height: int


@dataclass(slots=True)
class PageImages:
    images: list[PageImage]
    #: صورُ صفحاتٍ وُجدت ولا تُفكّ هنا، بأسمائها (`CCITTFaxDecode`…) — تُقال للأب
    unsupported: list[str]


def _png(width: int, height: int, depth: int, color: int, idat: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            len(body).to_bytes(4, "big")
            + kind
            + body
            + (zlib.crc32(kind + body) & 0xFFFFFFFF).to_bytes(4, "big")
        )

    header = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([depth, color, 0, 0, 0])
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _stream_end(data: bytes, head: bytes, start: int) -> int:
    """نهايةُ مجرى الصورة: بطوله المعلَن — مباشراً أو بمرجعٍ إلى جسمٍ يحمله (`/Length 12 0 R`، وهو
    ما يكتبه كثيرٌ من الماسحات لأنها تعرف الطولَ بعد الكتابة) — وإلا فأوّلُ `endstream` بعده.

    ويُقبَل الطولُ إن تلاه `endstream` حقاً (بعد سطرٍ جديد اختياري)؛ وإلا فهو طولٌ لا يصدُق
    (جسمٌ أُعيد تعريفُه في تحديثٍ لاحق، أو ملفٌّ معطوب) فيُترَك إلى البحث عن `endstream`.
    """
    length: int | None = None
    direct = _LENGTH.search(head)
    if direct:
        length = int(direct.group(1))
    elif ref := _LENGTH_REF.search(head):
        target = re.search(
            rb"(?<!\d)" + ref.group(1) + rb"\s+" + ref.group(2) + rb"\s+obj\s*(\d+)\s*endobj", data
        )
        if target:
            length = int(target.group(1))
    if length is not None:
        end = start + length
        if data[end : end + 32].lstrip(b"\r\n \t\f\0").startswith(b"endstream"):
            return end
    return data.find(b"endstream", start)


def page_images(data: bytes) -> PageImages:
    """صورُ صفحات الملف بترتيب ورودها فيه (وهو ترتيبُ الصفحات في الممسوحات عادةً)."""
    found: list[PageImage] = []
    unsupported: list[str] = []

    for match in _OBJECT.finditer(data):
        body = match.group(3) or b""
        stream_at = body.find(b"stream")
        if stream_at < 0:
            continue
        head = body[:stream_at]
        if not _IMAGE.search(head):
            continue
        ints = {k: (int(m.group(1)) if (m := rx.search(head)) else 0) for k, rx in _INT.items()}
        width, height = ints["Width"], ints["Height"]
        if min(width, height) < MIN_PAGE_SIDE:
            continue

        start = match.start() + match.group(0).find(b"stream") + len(b"stream")
        if data[start : start + 2] == b"\r\n":
            start += 2
        elif data[start : start + 1] in (b"\n", b"\r"):
            start += 1
        end = _stream_end(data, head, start)
        if end < start or end > len(data):
            continue
        raw = data[start:end]

        filters_match = _FILTERS.search(head)
        filters = (
            [f.decode() for f in _NAMES.findall(filters_match.group(1))] if filters_match else []
        )
        image = _wrap_image(head, raw, width, height, ints, filters)
        if image is None:
            unsupported.append(filters[0] if filters else "غير مضغوط")
        else:
            found.append(image)
    return PageImages(found, unsupported)


def _wrap_image(
    head: bytes, raw: bytes, width: int, height: int, ints: dict[str, int], filters: list[str]
) -> PageImage | None:
    if filters == ["DCTDecode"] and raw.startswith(b"\xff\xd8"):
        return PageImage("image/jpeg", raw, width, height)

    if filters not in (["FlateDecode"], []):
        return None
    space = _COLORSPACE.search(head)
    name = space.group(1) if space else b""
    if name in (b"DeviceGray", b"CalGray"):
        colors, color_type = 1, 0
    elif name in (b"DeviceRGB", b"CalRGB"):
        colors, color_type = 3, 2
    else:
        return None  # مفهرسٌ أو CMYK أو مساحةٌ بمرجع غير مباشر
    depth = ints["BitsPerComponent"] or 8
    if depth not in ((1, 2, 4, 8) if colors == 1 else (8,)):
        return None
    inverted = bool(_DECODE_INVERTED.search(head))

    if filters == ["FlateDecode"] and ints["Predictor"] >= 10:
        # الصفوفُ فيها بايتُ مرشّحٍ PNG أصلاً: يصحّ مجرى zlib كما هو، بشرط تطابق الشكل
        if ints["Columns"] != width or (ints["Colors"] or 1) != colors or inverted:
            return None
        return PageImage("image/png", _png(width, height, depth, color_type, raw), width, height)

    plain = _inflate(raw) if filters else raw
    if plain is None:
        return None
    row = (width * colors * depth + 7) // 8
    if len(plain) < row * height:
        return None
    # بايتُ المرشّح ٠ («بلا مرشّح») أمام كلّ صفّ، والحبرُ المعكوس (`/Decode [1 0]`) يُقلَب
    rows = np.zeros((height, row + 1), np.uint8)
    rows[:, 1:] = np.frombuffer(plain, np.uint8, row * height).reshape(height, row)
    if inverted:
        rows[:, 1:] ^= 0xFF
    idat = zlib.compress(rows.tobytes(), 1)
    return PageImage("image/png", _png(width, height, depth, color_type, idat), width, height)