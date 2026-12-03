"""————— أن يتعلّم بعينه: اختبار الدماغ كاملاً لا فصّاً منه —————

ما سبق أثبت أن القشور تعمل. وهذا يُثبت ما هو أهمّ: أن تُريه شيئاً وتقول «هذه
تفاحة» فيعرفها بعدها إذا سألته «شو هذا؟» — أي أن الحاسّتين موصولتان فعلاً عبر
دورة النبضة، لا أن كل فص يعمل وحده.
"""

from __future__ import annotations

import math
import re

import numpy as np
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.senses import RawAudio, RawBody, RawFrame, RawTouch
from zubair.brain.core.types import Feedback

ARABIC = re.compile("[؀-ۿ]")
Rgb = tuple[int, int, int]


# ————— مشاهد: الأب يوجّه الكاميرا إلى شيء —————


def _blank(size: int = 96, background: Rgb = (22, 22, 26)) -> np.ndarray:
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = background[0]
    rgba[:, :, 1] = background[1]
    rgba[:, :, 2] = background[2]
    rgba[:, :, 3] = 255
    return rgba


def _frame(rgba: np.ndarray) -> RawFrame:
    return RawFrame(width=rgba.shape[1], height=rgba.shape[0], rgba=rgba.reshape(-1))


def _disc(cx: int, cy: int, r: int, color: Rgb, size: int = 96) -> RawFrame:
    rgba = _blank(size)
    ys, xs = np.ogrid[:size, :size]
    mask = (xs - cx) ** 2 + (ys - cy) ** 2 <= r * r
    for channel in range(3):
        rgba[:, :, channel][mask] = color[channel]
    return _frame(rgba)


def _box(cx: int, cy: int, half: int, color: Rgb, size: int = 96) -> RawFrame:
    rgba = _blank(size)
    y0, y1 = max(0, cy - half), min(size - 1, cy + half)
    x0, x1 = max(0, cx - half), min(size - 1, cx + half)
    for channel in range(3):
        rgba[y0 : y1 + 1, x0 : x1 + 1, channel] = color[channel]
    return _frame(rgba)


def apple(cx: int = 48, cy: int = 48) -> RawFrame:
    return _disc(cx, cy, 24, (235, 60, 50))


def book(cx: int = 48, cy: int = 48) -> RawFrame:
    return _box(cx, cy, 22, (60, 110, 235))


def lemon(cx: int = 48, cy: int = 48) -> RawFrame:
    return _disc(cx, cy, 17, (240, 230, 70))


def darkness() -> RawFrame:
    """كفٌّ على الكاميرا: أقتم من خلفية المشهد بكثير."""
    return _frame(_blank(96, (3, 3, 4)))


def stripes() -> RawFrame:
    rgba = _blank()
    ys, xs = np.ogrid[:96, :96]
    mask = (xs + ys) % 9 < 3
    for channel, value in enumerate((240, 240, 120)):
        rgba[:, :, channel][mask] = value
    return _frame(rgba)


def tone(hz: float, sample_rate: float = 16000, ms: float = 128) -> np.ndarray:
    n = int(sample_rate * ms / 1000)
    t = np.arange(n) / sample_rate
    wave = (
        np.sin(2 * np.pi * hz * t)
        + 0.5 * np.sin(4 * np.pi * hz * t)
        + 0.25 * np.sin(6 * np.pi * hz * t)
    )
    return (0.5 * wave / 1.75).astype(np.float32)


# ————— الحواسّ تصل —————


async def test_يرى_ويسمع_ويحسّ_ويعرف_أنه_لا_يعرف_ما_يراه() -> None:
    zubair = await newborn(0xFFEE)
    seen = zubair.see(apple())
    assert seen.salience > 0, f"المنظر بارز ({seen.salience:.2f})"
    assert seen.dark is False
    assert seen.recognized is None, "وليدٌ لم يُعلَّم لا يسمّي ما يراه"

    heard = zubair.listen(RawAudio(sample_rate=16000, samples=tone(160)))
    assert heard.kind == "صوت بشري", "يعرف أن هذا صوت بشري"
    assert heard.pitch_hz is not None

    felt = zubair.feel(RawTouch(x=0.5, y=0.5, force=0.3, duration_ms=90), None)
    assert felt.kind == "نقرة"
    assert felt.valence > 0, "واللمس اللطيف خير عنده"

    assert zubair.see(darkness()).dark is True, "ويعرف كفّاً على الكاميرا"


async def test_الهزّ_أذى_يُوسَم_فوراً_بلا_أن_يُكلَّم() -> None:
    zubair = await newborn(0xFFEE)
    last = 0.0
    for i in range(10):
        sign = 1 if i % 2 == 0 else -1
        last = zubair.feel(
            None, RawBody(accel=(20 * sign, 16 * sign, 9.81), lux=300)
        ).valence
    assert last < -0.2, f"الهزّ العنيف سالب ({last:.2f})"


# ————— التسمية: أهمّ اختبار في هذه المرحلة —————


async def test_تُريه_شيئاً_وتسمّيه_له_مرة_فيعرفه_بعينه() -> None:
    zubair = await newborn(0xFFEE)

    # الأب يوجّه الكاميرا إلى تفاحة ويقول «هذه تفاحة»
    zubair.see(apple())
    await zubair.hear("هذه تفاحة")
    assert zubair.metrics.objects_seen == 1, "ربط الشكل بالاسم"

    # ثم يسأله وهو يرى التفاحة نفسها
    zubair.see(apple(50, 46))
    answer = await zubair.hear("شو هذا؟")
    assert "تفاحة" in answer.text, f"أجاب من عينه لا من ذاكرة نصّية: «{answer.text}»"


async def test_يفرّق_شيئين_علّمته_إياهما_بالكاميرا() -> None:
    zubair = await newborn(0x51FF)
    zubair.see(apple())
    await zubair.hear("هذه تفاحة")
    zubair.see(book())
    await zubair.hear("هذا كتاب")
    assert zubair.metrics.objects_seen == 2

    zubair.see(apple(44, 52))
    first = await zubair.hear("شو هذا؟")
    zubair.see(book(52, 44))
    second = await zubair.hear("شو هذا؟")

    assert "تفاحة" in first.text, f"التفاحة: «{first.text}»"
    assert "كتاب" in second.text, f"والكتاب: «{second.text}»"


async def test_لا_يسمّي_ما_لم_يُعلَّم_ولا_يخترع_اسماً_لشيء_غريب() -> None:
    zubair = await newborn(0x77AC)
    zubair.see(apple())
    await zubair.hear("هذه تفاحة")

    # منظر لم يره قط: إمّا يُقرّ بجهله أو يسأل — لا يسمّيه بما عنده
    zubair.see(stripes())
    out = await zubair.hear("شو هذا؟")
    assert "تفاحة" not in out.text, f"لا يسمّي الغريب بما يعرف: «{out.text}»"


async def test_تصحيحك_يُعدّل_ما_يراه_لا_ما_يحفظه_فقط() -> None:
    zubair = await newborn(0x2B5E)

    # سمّاها أبوه خطأً «تفاحة» ثم صحّح إلى «ليمونة» أربع مرات
    zubair.see(lemon())
    await zubair.hear("هذه تفاحة")
    for round_ in range(4):
        zubair.see(lemon(48 + round_, 48))
        guess = await zubair.hear("شو هذا؟")
        if "تفاحة" in guess.text:
            judged = await zubair.judge(Feedback(verdict="correct", correction="ليمونة"))
            assert any("بعينه" in line for line in judged.learned), (
                f"يُخبر أباه أنه تعلّم بعينه: {' | '.join(judged.learned)}"
            )
        else:
            # سمّاها صحيحاً أو أقرّ بجهله: نُعلّمه الصواب مباشرةً كما يفعل الأب
            zubair.see(lemon(48 + round_, 48))
            await zubair.hear("هذه ليمونة")

    zubair.see(lemon(50, 47))
    final = await zubair.hear("شو هذا؟")
    assert "تفاحة" not in final.text, f"لم يعد يسمّيها تفاحة: «{final.text}»"


async def test_لا_يستعمل_منظراً_قديماً() -> None:
    zubair = await newborn(0x9911)
    at = 1_000_000
    zubair.see(apple(), at)
    await zubair.hear("هذه تفاحة", at + 100)

    # بعد دقيقة كاملة: المنظر ليس حاضراً وإن كان محفوظاً
    zubair.see(apple(), at + 1000)
    stale = await zubair.hear("شو هذا؟", at + 61_000)
    assert "تفاحة" not in stale.text, f"لا يسمّي ما لم يعد يراه: «{stale.text}»"


async def test_المهاد_يُغلق_الحواسّ_حين_تهبط_يقظته() -> None:
    zubair = await newborn(0x4A4A)
    # جلسة طويلة تُنزل يقظته، ثم منظر ضعيف البروز
    for _ in range(40):
        await zubair.hear("كلام عادي")
    faint = _blank()
    faint[48, 48, :3] = (40, 40, 45)
    zubair.see(_frame(faint))
    out = await zubair.hear("شو هذا؟")
    relay = next(
        (s for s in out.trace if s.lobe == "thalamus" and "انتباه" not in s.note), None
    )
    assert relay is not None, "أثر النبضة يذكر ما فعله المهاد بحواسّه"
    assert ARABIC.search(relay.note), "بالعربية كي يقرأه الأب"


async def test_ما_يعرفه_بعينه_لا_يُنسى_بعد_إغلاق_التطبيق(store: MemoryStorage) -> None:
    first = await newborn(0x1A2B, storage=store)
    first.see(apple())
    await first.hear("هذه تفاحة")
    await first.save()
    assert first.metrics.objects_seen == 1

    second = await Zubair.create(storage=store, seed=0x1A2B)
    assert second.metrics.objects_seen == 1, "ذاكرة الأشياء انتقلت"
    second.see(apple(46, 50))
    answer = await second.hear("شو هذا؟")
    assert "تفاحة" in answer.text, f"ويعرفها في الجلسة الجديدة: «{answer.text}»"


async def test_الحواسّ_لا_تُسقط_الدماغ_بمدخلات_شاذّة() -> None:
    zubair = await newborn(0x3C3C)
    junk = [
        RawFrame(width=0, height=0, rgba=np.zeros(0, dtype=np.uint8)),
        RawFrame(width=4, height=4, rgba=np.zeros(4, dtype=np.uint8)),
        RawFrame(width=-5, height=10, rgba=np.zeros(16, dtype=np.uint8)),
    ]
    for frame in junk:
        zubair.see(frame)  # إطار عطب لا يرمي
    zubair.listen(RawAudio(sample_rate=0, samples=np.zeros(0, dtype=np.float32)))
    zubair.listen(
        RawAudio(
            sample_rate=16000,
            samples=np.array([math.nan, math.inf, -math.inf], dtype=np.float32),
        )
    )
    zubair.feel(
        RawTouch(x=math.nan, y=5, force=-3, duration_ms=math.nan),
        RawBody(accel=(math.nan, 1e9, -1e9), lux=-50),
    )

    out = await zubair.hear("شو هذا؟")
    assert out.text.strip(), "ويبقى قادراً على الكلام"
    assert math.isfinite(out.confidence)


async def test_خريطة_دماغه_صارت_ثمانية_عشر_فصاً() -> None:
    zubair = await newborn(0xFFEE)
    lobes = zubair.lobes
    assert len(lobes) >= 18, f"الفصوص الحسّية أُضيفت ({len(lobes)})"
    names = [lobe.name for lobe in lobes]
    for expected in ("visualCortex", "auditoryCortex", "somatosensory", "inferotemporal"):
        assert expected in names, f"{expected} في الخريطة"
    assert len(set(names)) == len(names), "ولا فص مكرّر"
