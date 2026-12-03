"""————— اختبار أيقونة زبير —————

الأيقونة مولَّدة بترميز PNG مكتوب بيدنا، فلا يكفي أن يُنتج السكربت ملفاً: قد
يُنتج بايتات لا يقبلها أندرويد فلا يصير التطبيق تطبيقاً بل صفحةً في متصفّح.
فيُفكّ الملف هنا قطعةً قطعةً ويُتحقّق من CRC كما يفعل المتصفّح نفسه.

ومصدر الأيقونة اليوم صورةٌ محفوظة (`assets/icon-source.png`) لا رسمٌ إجرائي
كما كانت «البذرة تنبت» سابقاً — فما كان يختبر شكل البذرة هنا صار يختبر
التصغيرَ والتركيبَ (`_resize`/`_matte`) والفكّ (`decode_png`) بدلاً منه، على
بتمابٍ اصطناعية لا تعتمد محتوى الصورة الفعلي، وعلى الصورة المصدر نفسها حيث
يلزم التحقّق من أنها موجودة وسليمة.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import pytest

from zubair.tools.icons import (
    BACKGROUND,
    OUTPUTS,
    SIGNATURE,
    SOURCE,
    Bitmap,
    _matte,
    _resize,
    crc32,
    decode_png,
    encode_png,
    generate_icons,
)


@dataclass(slots=True)
class Chunk:
    kind: str
    data: bytes
    crc_valid: bool


@dataclass(slots=True)
class Parsed:
    width: int
    height: int
    chunks: list[Chunk]


def parse_png(png: bytes) -> Parsed:
    """يفكّ ملف PNG إلى قطعه ويتحقّق من CRC كل قطعة — كما يفعل قارئ المتصفّح."""
    for i, expected in enumerate(SIGNATURE):
        assert png[i] == expected, f"بايت التوقيع {i}"

    chunks: list[Chunk] = []
    offset = len(SIGNATURE)
    width = height = 0

    while offset < len(png):
        length = int.from_bytes(png[offset : offset + 4], "big")
        kind = png[offset + 4 : offset + 8].decode("ascii")
        data = png[offset + 8 : offset + 8 + length]
        declared = int.from_bytes(png[offset + 8 + length : offset + 12 + length], "big")
        # الـCRC يُحسب على نوع القطعة وبياناتها معاً لا على البيانات وحدها
        computed = crc32(png[offset + 4 : offset + 8 + length])
        chunks.append(Chunk(kind, data, declared == computed))
        if kind == "IHDR":
            width = int.from_bytes(data[0:4], "big")
            height = int.from_bytes(data[4:8], "big")
        offset += 12 + length

    return Parsed(width, height, chunks)


@pytest.fixture(scope="module")
def master() -> Bitmap:
    """تُفكّ مرّةً واحدة للملف كلّه: الفكّ والتصغير بايثونٌ خالص، وتكرار فكّ
    نفس الملف في كل اختبار كلفةٌ بلا فائدة."""
    return decode_png(SOURCE.read_bytes())


def _sample_bitmap(size: int) -> Bitmap:
    """بتمابٌ اصطناعي بتدرّجٍ وشفافيةٍ متغيّرين — يمرّن Paeth على حالاته كلّها
    (حافّة أولى بلا جارٍ، وسطٌ بجيرانٍ ثلاثة)، لا يعتمد محتوى الصورة الفعلي."""
    pixels = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            i = (y * size + x) * 4
            pixels[i] = (x * 255) // max(size - 1, 1)
            pixels[i + 1] = (y * 255) // max(size - 1, 1)
            pixels[i + 2] = ((x + y) * 255) // max(2 * (size - 1), 1)
            pixels[i + 3] = 255 if (x + y) % 7 else 40
    return Bitmap(size, size, pixels)


def test_CRC32_يطابق_القيم_المرجعية_المعروفة() -> None:
    # قيم منشورة في مواصفة zlib، فلو انحرف جدولنا انكشف هنا لا في جوال الأب
    assert crc32(b"") == 0x00000000
    assert crc32(b"a") == 0xE8B7BE43
    assert crc32(b"abc") == 0x352441C2
    assert crc32(b"123456789") == 0xCBF43926


def test_الملف_المولَّد_PNG_صحيح_البنية_قطعةً_قطعةً() -> None:
    parsed = parse_png(encode_png(_sample_bitmap(192)))

    assert parsed.width == 192, "العرض في IHDR"
    assert parsed.height == 192, "والارتفاع"

    kinds = [c.kind for c in parsed.chunks]
    assert kinds[0] == "IHDR", "IHDR أولاً كما تفرض المواصفة"
    assert kinds[-1] == "IEND", "وIEND آخراً"
    assert "IDAT" in kinds, "وفيه بيانات صورة"

    for piece in parsed.chunks:
        assert piece.crc_valid, f"CRC القطعة {piece.kind} صحيح"

    ihdr = parsed.chunks[0].data
    assert ihdr[8] == 8, "ثمانية بتات لكل قناة"
    assert ihdr[9] == 6, "ونوع اللون RGBA"
    assert ihdr[10] == 0, "وضغط deflate — الوحيد المسموح"
    assert ihdr[12] == 0, "وبلا تشابك"


def test_بيانات_الصورة_تُفكّ_إلى_أسطر_كاملة_ببايت_مرشّح_Paeth() -> None:
    size = 64
    parsed = parse_png(encode_png(_sample_bitmap(size)))

    merged = b"".join(c.data for c in parsed.chunks if c.kind == "IDAT")
    raw = zlib.decompress(merged)
    stride = 1 + size * 4
    assert len(raw) == size * stride, "طول البيانات الخام = أسطر × (١ + عرض × ٤)"
    for y in range(size):
        assert raw[y * stride] == 4, f"بايت مرشّح السطر {y} هو Paeth (٤) — انظر صدر icons.py"


def test_الترميز_والفكّ_متعاكسان() -> None:
    """`decode_png(encode_png(x)) == x` — الضمانة التي يقوم عليها كل شيءٍ بعدها:
    لو اختلّ الفكّ أو الترميز هنا لانكشف قبل أن يصل إلى ملفٍّ حقيقي."""
    for size in (1, 2, 5, 64):
        original = _sample_bitmap(size)
        restored = decode_png(encode_png(original))
        assert restored.width == original.width
        assert restored.height == original.height
        assert bytes(restored.pixels) == bytes(original.pixels), f"اختلاف عند المقاس {size}"


def test_المصدر_ملفٌّ_موجود_وصورةٌ_سليمة_غير_فارغة(master: Bitmap) -> None:
    assert SOURCE.exists(), f"الصورة المصدر مفقودة: {SOURCE}"
    assert master.width >= 512 and master.height >= 512, "المصدر أصغر من أكبر مقاسٍ مطلوب في OUTPUTS"

    seen: set[tuple[int, int, int]] = set()
    opaque = 0
    for i in range(0, len(master.pixels), 4):
        seen.add((master.pixels[i], master.pixels[i + 1], master.pixels[i + 2]))
        opaque += master.pixels[i + 3] == 255
    assert len(seen) > 100, f"الصورة المصدر شبه فارغة أو بلون واحد ({len(seen)} لوناً)"
    assert opaque == master.width * master.height, "الصورة المصدر معتمة بالكامل كما يُفترض بأيقونةٍ كاملة"


def test_الأيقونة_القابلة_للقصّ_تُبقي_شكلها_داخل_المنطقة_الآمنة(master: Bitmap) -> None:
    size = 192
    full = _matte(_resize(master, size), size, transparent=False)
    safe = _matte(_resize(master, round(size * 0.72)), size, transparent=False)

    # أندرويد يقصّ الأيقونة القابلة للقصّ إلى دائرة، فما خرج عن الثمانين بالمئة
    # الوسطى يُقصّ. نقيس أن الشكل انضغط فعلاً: بكسلات خلفيةٍ في الحافّة أكثر
    # في النسخة الآمنة (لأن الهامش حول الفنّ المصغَّر هو BACKGROUND الصِّرف).
    def edge_background(bitmap: Bitmap) -> int:
        margin = int(size * 0.12)
        count = 0
        for y in range(size):
            for x in range(size):
                if not (x < margin or y < margin or x >= size - margin or y >= size - margin):
                    continue
                index = (y * size + x) * 4
                if tuple(bitmap.pixels[index : index + 3]) == BACKGROUND:
                    count += 1
        return count

    assert edge_background(safe) >= edge_background(full), (
        "النسخة الآمنة يجب أن تكشف خلفيةً صِرفة عند الحافّة أكثر من النسخة الكاملة"
    )


def test_مقدّمةُ_الأيقونة_التكيّفية_شفّافةُ_الأطراف(master: Bitmap) -> None:
    """أندرويد ٢٦ فما فوق يرسم طبقتين، فمقدّمةٌ معتمة تُظهر مربّعها داخل القصّ.

    وهذا ما تُرى به الأيقونة على جهاز الأب فعلاً: أدنى نسخةٍ يقبلها المشروع
    ٢٦، فملفّات mipmap الكاملة لا تصل إليه أصلاً.
    """
    size = 108
    bitmap = _matte(_resize(master, round(size * 0.66)), size, transparent=True)

    corner = bitmap.pixels[3]
    assert corner == 0, "الزاوية شفّافة تماماً"

    opaque = sum(1 for i in range(3, len(bitmap.pixels), 4) if bitmap.pixels[i] == 255)
    total = bitmap.width * bitmap.height
    assert 0.2 < opaque / total < 0.6, (
        f"الشكل مرسومٌ ولا يملأ اللوحة ({opaque / total:.0%} معتم)"
    )


def test_وأطرافها_خالية_فلا_تُقصّ(master: Bitmap) -> None:
    # المنطقة الآمنة ثلثا المقاس، وما خرج عنها يقصّه المُطلِق
    size = 108
    bitmap = _matte(_resize(master, round(size * 0.66)), size, transparent=True)

    margin = size // 6
    for y in range(size):
        for x in range(size):
            outside = x < margin or y < margin or x >= size - margin or y >= size - margin
            if outside:
                alpha = bitmap.pixels[(y * size + x) * 4 + 3]
                assert alpha == 0, f"شكلٌ عند ({x},{y}) خارج المنطقة الآمنة"


def test_توليد_كل_الأيقونات_ينتج_ملفات_PNG_صحيحة_لكل_مقاس(tmp_path) -> None:
    written = generate_icons(tmp_path)
    assert {w.file for w in written} == {o.file for o in OUTPUTS}, "كل مخرجٍ في OUTPUTS وُلِّد، ولا زيادة"

    for target in OUTPUTS:
        path = tmp_path / target.file
        assert path.exists(), f"لم يُكتب: {target.file}"
        parsed = parse_png(path.read_bytes())
        assert parsed.width == target.size and parsed.height == target.size, (
            f"{target.file}: المقاس {parsed.width}×{parsed.height} لا يوافق {target.size}"
        )
        assert all(c.crc_valid for c in parsed.chunks), f"{target.file}: CRC قطعةٍ فاسد"

        if target.transparent:
            bitmap = decode_png(path.read_bytes())
            corner = bitmap.pixels[3]
            assert corner == 0, f"{target.file}: مقدّمةٌ تكيّفية والزاوية ليست شفّافة"


@pytest.mark.parametrize(
    ("size", "max_kib"),
    [(48, 30), (96, 60), (144, 90), (192, 130), (512, 500)],
)
def test_الأحجام_تُولَّد_بلا_انفجار(master: Bitmap, size: int, max_kib: int) -> None:
    png = encode_png(_matte(_resize(master, size), size, transparent=False))
    assert parse_png(png).width == size
    # صورةٌ حقيقية فيها تدرّج وتوهّج أثقل من رسمٍ متّجهي مسطّح — والسقف هنا
    # واقعي لا تذكاري، يحرس انفجاراً حقيقياً لا يحاكي حجم البذرة القديمة
    assert len(png) < max_kib * 1024, f"{size}px حجمها {len(png) / 1024:.1f} كيلوبايت > {max_kib}"
    assert len(png) > 500, "وليست فارغة"
