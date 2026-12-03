"""————— أيقونة زبير: صورةٌ واحدة مصدر، وكل ما حولها مكتوبٌ بيدنا —————

كانت الأيقونة رسماً إجرائياً بالكامل — بذرة تنبت، بلا صورة ولا مكتبة. صار
مصدرُها اليوم صورةً واحدة محفوظة (`assets/icon-source.png`، شعار «دماغ
وكتاب») بطلبٍ صريح من الأب: البذرة أُلغيت نهائياً من الشيفرة، لا رسمها ولا
أسماء ألوانها. لكن القاعدة التي حملتها البذرة بقيت: **لا مكتبة صور فيما
يُشحَن**. Pillow حاضرةٌ على جهاز التطوير وحده — أداةُ يدٍ استُعملت مرّةً واحدة
خارج هذا الملف لتحضير الصورة المصدر (القصّ والتصغير إلى ١٠٢٤×١٠٢٤) — ولا سطرَ
فيها يستورد صورةً جاهزة ولا مكتبةَ صورٍ وقت التوليد نفسه. كل ما يلي مكتوبٌ هنا:

  - `decode_png`  يفكّ ملف PNG قطعةً قطعة — مرآةُ `encode_png`، ويفهم الترشيح
    الخمسة كلها لأن المصدر جاء من أداةٍ أخرى لا من ترميزنا نحن.
  - `_resize`     تصغيرٌ بمتوسط الصندوق (box averaging): كل بكسلٍ خارجٍ
    متوسّط مربّعٍ من الأصل — أنعم من أقرب-جار على صورةٍ فيها تدرّج وتوهّج،
    ولا حاجة للتكبير: كل مقاساتنا أصغر من المصدر.
  - `_matte`      يضع الفنّ مصغَّراً في وسط لوحة أكبر: خلفيةً معتمة لملفّات
    mipmap العادية، أو شفّافة لمقدّمة الأيقونة التكيّفية.

ولماذا لا SVG وهو أسهل؟ لأن أندرويد يطلب PNG لأيقونة الشاشة الرئيسية، وبلا
أيقونة صحيحة لا يصير التطبيق تطبيقاً بل صفحة في متصفّح.

ولم يُستعمل `zlib.crc32` وهو في المكتبة القياسية: الجدول مكتوبٌ هنا لأن
الاختبار يفكّ الملف قطعةً قطعةً كما يفكّه المتصفّح، فيُقاس الترميز بأداةٍ
مستقلّة عمّا رمّزه. ولو كانا واحداً لَصدّق الاختبارُ نفسَه.

والترشيحُ Paeth لا صفر: البذرة كانت مسطّحة فكفاها ترشيحٌ صفري. وهذه صورةٌ فيها
تدرّج وتوهّج، فبلا Paeth يتضخّم كل ملفٍّ ضعفين إلى ثلاثة أضعاف — قِس ذلك في
`tests/test_icons.py`.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from pathlib import Path

# ————— ترميز PNG وفكّه —————

SIGNATURE = bytes((0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A))


def _crc_table() -> tuple[int, ...]:
    table: list[int] = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = 0xEDB88320 ^ (c >> 1) if c & 1 else c >> 1
        table.append(c)
    return tuple(table)


CRC_TABLE = _crc_table()


def crc32(data: bytes) -> int:
    c = 0xFFFFFFFF
    for byte in data:
        c = CRC_TABLE[(c ^ byte) & 0xFF] ^ (c >> 8)
    return (c ^ 0xFFFFFFFF) & 0xFFFFFFFF


def _u32(value: int) -> bytes:
    return value.to_bytes(4, "big")


def chunk(kind: str, data: bytes) -> bytes:
    # الـCRC يُحسب على نوع القطعة وبياناتها معاً لا على البيانات وحدها
    body = kind.encode("ascii") + data
    return _u32(len(data)) + body + _u32(crc32(body))


@dataclass(slots=True)
class Bitmap:
    width: int
    height: int
    #: أربع قنوات لكل بكسل: أحمر وأخضر وأزرق وشفافية
    pixels: bytearray


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _filter_paeth(pixels: bytes, width: int, height: int) -> bytes:
    """كل سطرٍ يُرشَّح بـPaeth: يتنبأ بكل بكسل من جاره الأيسر وأعلاه وأعلى
    يساره، ويكتب الفرق فقط — فرقٌ صغير على تدرّجٍ ناعم يضغطه zlib أفضل بكثير
    من البكسل الخام (انظر صدر الملف)."""
    bpp = 4
    stride = width * bpp
    out = bytearray()
    prev = bytes(stride)
    for y in range(height):
        row = pixels[y * stride : (y + 1) * stride]
        out.append(4)
        for x in range(stride):
            a = row[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            out.append((row[x] - _paeth_predictor(a, b, c)) & 0xFF)
        prev = row
    return bytes(out)


def encode_png(bitmap: Bitmap) -> bytes:
    width, height, pixels = bitmap.width, bitmap.height, bitmap.pixels

    ihdr = (
        _u32(width)
        + _u32(height)
        + bytes(
            (
                8,  # ثمانية بتات لكل قناة
                6,  # نوع اللون: RGBA
                0,  # الضغط: deflate — الوحيد المسموح في المواصفة
                0,  # الترشيح: قياسي
                0,  # بلا تشابك
            )
        )
    )

    raw = _filter_paeth(bytes(pixels), width, height)

    return b"".join(
        (
            SIGNATURE,
            chunk("IHDR", ihdr),
            chunk("IDAT", zlib.compress(raw, 9)),
            chunk("IEND", b""),
        )
    )


def _unfilter_row(row: bytearray, prev: bytes, filt: int, bpp: int) -> None:
    if filt == 0:
        return
    for x in range(len(row)):
        a = row[x - bpp] if x >= bpp else 0
        b = prev[x]
        c = prev[x - bpp] if x >= bpp else 0
        if filt == 1:  # Sub
            row[x] = (row[x] + a) & 0xFF
        elif filt == 2:  # Up
            row[x] = (row[x] + b) & 0xFF
        elif filt == 3:  # Average
            row[x] = (row[x] + (a + b) // 2) & 0xFF
        elif filt == 4:  # Paeth
            row[x] = (row[x] + _paeth_predictor(a, b, c)) & 0xFF
        else:
            raise ValueError(f"نوع ترشيحٍ غير معروف: {filt}")


def decode_png(data: bytes) -> Bitmap:
    """يفكّ PNG إلى Bitmap: ثماني بتاتٍ لكل قناة، RGB أو RGBA، بلا تشابك —
    وهذا يكفي أي أداة تصميمٍ تكتب PNG قياسياً. يفهم الترشيح الخمسة كلها لأن
    الأصل جاء من أداةٍ أخرى لا من `encode_png` أعلاه."""
    assert data[:8] == SIGNATURE, "ليس ملفَّ PNG"
    offset = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while offset < len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8].decode("ascii")
        body = data[offset + 8 : offset + 8 + length]
        if kind == "IHDR":
            width = int.from_bytes(body[0:4], "big")
            height = int.from_bytes(body[4:8], "big")
            bit_depth = body[8]
            color_type = body[9]
            assert body[12] == 0, "الملف مُشابَك (interlaced) وهذا الفاكّ لا يفهمه"
        elif kind == "IDAT":
            idat += body
        elif kind == "IEND":
            break
        offset += 12 + length

    assert bit_depth == 8, f"عمقٌ غير مدعوم: {bit_depth} بت"
    channels = {2: 3, 6: 4}.get(color_type)
    assert channels is not None, f"نوع لونٍ غير مدعوم: {color_type}"

    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    pixels = bytearray(width * height * 4)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        filt = raw[pos]
        pos += 1
        row = bytearray(raw[pos : pos + stride])
        pos += stride
        _unfilter_row(row, prev, filt, channels)
        for x in range(width):
            si = x * channels
            di = (y * width + x) * 4
            pixels[di : di + 3] = row[si : si + 3]
            pixels[di + 3] = row[si + 3] if channels == 4 else 255
        prev = row

    return Bitmap(width, height, pixels)


# ————— اللوحة والتصغير والتركيب —————

BACKGROUND: tuple[int, int, int] = (0x0D, 0x1B, 0x1E)  # نفس theme_color فلا يظهر إطار مختلف


def _bitmap(size: int) -> Bitmap:
    return Bitmap(width=size, height=size, pixels=bytearray(size * size * 4))


def _fill(target: Bitmap, color: tuple[int, int, int]) -> None:
    target.pixels[:] = bytes((*color, 255)) * (target.width * target.height)


def _clear(target: Bitmap) -> None:
    """خلفيةٌ شفّافة — لمقدّمة الأيقونة التكيّفية.

    وأندرويد ٢٦ فما فوق يرسم الأيقونة طبقتين: خلفيةٌ ومقدّمة، ويقصّهما بشكلٍ
    يختاره المُطلِق (دائرة، مربّع مستدير، معيّن). فلو كانت المقدّمة معتمة لظهر
    مربّعُها داخل القصّ.
    """
    target.pixels[:] = bytes(len(target.pixels))


def _resize(bitmap: Bitmap, size: int) -> Bitmap:
    """تصغيرٌ بمتوسط الصندوق: كل بكسلٍ خارجٍ متوسّط مربّعٍ من الأصل. ولا
    تكبير هنا — كل مقاساتنا أصغر من المصدر (١٠٢٤×١٠٢٤)."""
    src_w, src_h, src = bitmap.width, bitmap.height, bitmap.pixels
    assert size <= src_w and size <= src_h, "المصدر أصغر من المقاس المطلوب"

    out = bytearray(size * size * 4)
    for oy in range(size):
        y0 = oy * src_h // size
        y1 = max(y0 + 1, (oy + 1) * src_h // size)
        for ox in range(size):
            x0 = ox * src_w // size
            x1 = max(x0 + 1, (ox + 1) * src_w // size)
            r = g = b = a = count = 0
            for sy in range(y0, y1):
                row = sy * src_w * 4
                for sx in range(x0, x1):
                    i = row + sx * 4
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
                    a += src[i + 3]
                    count += 1
            di = (oy * size + ox) * 4
            out[di] = r // count
            out[di + 1] = g // count
            out[di + 2] = b // count
            out[di + 3] = a // count
    return Bitmap(size, size, out)


def _matte(art: Bitmap, size: int, transparent: bool) -> Bitmap:
    """يضع `art` في وسط لوحةٍ بمقاس `size`: خلفيةٌ معتمة أو شفّافة حسب
    الاستعمال — انظر `Output.transparent`."""
    canvas = _bitmap(size)
    if transparent:
        _clear(canvas)
    else:
        _fill(canvas, BACKGROUND)

    ox = (size - art.width) // 2
    oy = (size - art.height) // 2
    for y in range(art.height):
        srow = y * art.width * 4
        drow = ((oy + y) * size + ox) * 4
        canvas.pixels[drow : drow + art.width * 4] = art.pixels[srow : srow + art.width * 4]
    return canvas


# ————— التوليد —————


@dataclass(frozen=True, slots=True)
class Output:
    file: str
    size: int
    safe: float
    #: مقدّمةُ الأيقونة التكيّفية: خلفيتُها طبقةٌ مستقلّة فتُرسم شفّافة
    transparent: bool = False


#: أيقونات الخادم المحلّي، ثم mipmap أندرويد بكثافاتها الخمس.
#:
#: والكثافات ليست تفصيلاً: أندرويد يختار الملف بكثافة الشاشة، وS25 Ultra
#: xxxhdpi — فلو غاب ملفُّها كبّر أندرويد نسخةً أصغر فظهرت الأيقونة ضبابية.
OUTPUTS: tuple[Output, ...] = (
    Output("zubair/web/static/icon-192.png", 192, 1),
    Output("zubair/web/static/icon-512.png", 512, 1),
    # الأيقونة القابلة للقصّ: الشكل مضغوط في المنطقة الآمنة كي لا تُقصّ أطرافه
    Output("zubair/web/static/icon-maskable-512.png", 512, 0.72),
    Output("android/app/src/main/res/mipmap-mdpi/ic_launcher.png", 48, 1),
    Output("android/app/src/main/res/mipmap-hdpi/ic_launcher.png", 72, 1),
    Output("android/app/src/main/res/mipmap-xhdpi/ic_launcher.png", 96, 1),
    Output("android/app/src/main/res/mipmap-xxhdpi/ic_launcher.png", 144, 1),
    Output("android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png", 192, 1),
    # ومستديرةً أيضاً: مُطلِقات أندرويد تطلبها باسمها هذا
    Output("android/app/src/main/res/mipmap-mdpi/ic_launcher_round.png", 48, 0.72),
    Output("android/app/src/main/res/mipmap-hdpi/ic_launcher_round.png", 72, 0.72),
    Output("android/app/src/main/res/mipmap-xhdpi/ic_launcher_round.png", 96, 0.72),
    Output("android/app/src/main/res/mipmap-xxhdpi/ic_launcher_round.png", 144, 0.72),
    Output("android/app/src/main/res/mipmap-xxxhdpi/ic_launcher_round.png", 192, 0.72),
    # ————— ومقدّمةُ الأيقونة التكيّفية: هي التي تُرى فعلاً على S25 Ultra —————
    #
    # أندرويد ٢٦ فما فوق يُقدّم `mipmap-anydpi-v26/ic_launcher.xml` على كل ملفّ
    # PNG أعلاه. وأدنى نسخةٍ يقبلها هذا المشروع ٢٦ — أي أن الملفات فوق **لا
    # تُرى على جهاز الأب أصلاً**، وإنما تبقى لمُطلِقٍ قديم أو لمن يقرأ الحزمة.
    #
    # والمقاس ١٠٨dp، ومنطقتُها الآمنة ٧٢ منها — أي ثُلثاها. وما خرج عنها يُقصّ
    # بالشكل الذي يختاره المُطلِق (دائرةٌ أو مربّعٌ مستدير أو معيّن).
    Output("android/app/src/main/res/drawable-mdpi/ic_launcher_foreground.png", 108, 0.66, True),
    Output("android/app/src/main/res/drawable-hdpi/ic_launcher_foreground.png", 162, 0.66, True),
    Output("android/app/src/main/res/drawable-xhdpi/ic_launcher_foreground.png", 216, 0.66, True),
    Output("android/app/src/main/res/drawable-xxhdpi/ic_launcher_foreground.png", 324, 0.66, True),
    Output(
        "android/app/src/main/res/drawable-xxxhdpi/ic_launcher_foreground.png", 432, 0.66, True
    ),
)

#: الصورة المصدر: شعار «دماغ وكتاب»، ١٠٢٤×١٠٢٤ — أكبر من أي مقاسٍ في OUTPUTS
#: كي يصغّر `_resize` دائماً ولا يكبّر أبداً.
SOURCE = Path(__file__).resolve().parent / "assets" / "icon-source.png"


@dataclass(frozen=True, slots=True)
class Written:
    file: str
    size_bytes: int


def generate_icons(root: Path | str) -> list[Written]:
    base = Path(root)
    master = decode_png(SOURCE.read_bytes())
    written: list[Written] = []
    for target in OUTPUTS:
        art = _resize(master, round(target.size * target.safe))
        canvas = _matte(art, target.size, target.transparent)
        png = encode_png(canvas)
        path = base / target.file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
        written.append(Written(target.file, len(png)))
    return written


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    for item in generate_icons(root):
        print(f"{item.file} — {item.size_bytes / 1024:.1f} كيلوبايت")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
