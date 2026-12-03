"""————— اختبار الإدراك: أيرى ويسمع ويحسّ فعلاً؟ —————

الحواسّ لا تُختبر بأنها تُخرج أرقاماً، بل بأن أرقامها **تفرّق**: منظران
مختلفان يجب أن يتباعدا، ونفس المنظر من زاوية أخرى يجب أن يتقارب. وبلا هذين
الشرطين لا يتعلّم زبير اسم شيء أبداً مهما أُريه.

الصور والأصوات هنا مولَّدة في الاختبار نفسه: لا ملف ولا كاميرا، فيبقى
الاختبار قابلاً للتشغيل في بايثون العاري وقابلاً للإعادة بنفس النتيجة.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

import numpy as np
import pytest

from zubair.brain.core.senses import (
    SENSE_DIMS,
    RawAudio,
    RawBody,
    RawFrame,
    RawTouch,
    fft,
    transduce_audio,
    transduce_body,
    transduce_vision,
)
from zubair.brain.core.tensor import cosine
from zubair.brain.lobes.auditory_cortex import FAMILIAR_AFTER, HEARING_FEATURES, AuditoryCortex
from zubair.brain.lobes.inferotemporal import Inferotemporal
from zubair.brain.lobes.somatosensory import Somatosensory
from zubair.brain.lobes.visual_cortex import VISION_FEATURES, VisualCortex

Rgb = tuple[int, int, int]
ARABIC = re.compile("[؀-ۿ]")


# ————— مشاهد مولَّدة —————


def blank(width: int = 96, height: int = 96, color: Rgb = (20, 20, 24)) -> RawFrame:
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[:, :, 0] = color[0]
    rgba[:, :, 1] = color[1]
    rgba[:, :, 2] = color[2]
    rgba[:, :, 3] = 255
    return RawFrame(width=width, height=height, rgba=rgba.reshape(-1))


def _plane(frame: RawFrame) -> np.ndarray:
    return frame.rgba.reshape(frame.height, frame.width, 4)


def circle(
    cx: int = 48,
    cy: int = 48,
    r: int = 26,
    color: Rgb = (235, 70, 60),
    frame: RawFrame | None = None,
) -> RawFrame:
    """دائرة: شكل بلا ميول مستقيمة، وتناظرها تامّ."""
    frame = blank() if frame is None else frame
    view = _plane(frame)
    ys, xs = np.ogrid[: frame.height, : frame.width]
    mask = (xs - cx) ** 2 + (ys - cy) ** 2 <= r * r
    for channel in range(3):
        view[:, :, channel][mask] = color[channel]
    return frame


def square(
    cx: int = 48,
    cy: int = 48,
    half: int = 24,
    color: Rgb = (60, 110, 235),
    frame: RawFrame | None = None,
) -> RawFrame:
    """مربّع: ميول أفقية ورأسية قويّة، ولا ميول مائلة."""
    frame = blank() if frame is None else frame
    view = _plane(frame)
    y0, y1 = max(0, cy - half), min(frame.height - 1, cy + half)
    x0, x1 = max(0, cx - half), min(frame.width - 1, cx + half)
    for channel in range(3):
        view[y0 : y1 + 1, x0 : x1 + 1, channel] = color[channel]
    return frame


def diagonals(frame: RawFrame | None = None, color: Rgb = (240, 240, 120)) -> RawFrame:
    """خطوط مائلة: ميول مائلة وحدها — به يُختبر كشف الاتجاه صراحةً."""
    frame = blank() if frame is None else frame
    view = _plane(frame)
    ys, xs = np.ogrid[: frame.height, : frame.width]
    mask = (xs + ys) % 8 < 3
    for channel in range(3):
        view[:, :, channel][mask] = color[channel]
    return frame


# ————— أصوات مولَّدة —————


def tone(hz: float, sample_rate: float = 16000, ms: float = 128, amplitude: float = 0.5) -> RawAudio:
    n = int(sample_rate * ms / 1000)
    t = np.arange(n) / sample_rate
    # توافقيّتان مع الأساس: صوت بشري ليس جيباً نقياً بل نغمة بتوافقيّاتها
    wave = (
        np.sin(2 * np.pi * hz * t)
        + 0.5 * np.sin(4 * np.pi * hz * t)
        + 0.25 * np.sin(6 * np.pi * hz * t)
    )
    return RawAudio(sample_rate=sample_rate, samples=(amplitude * wave / 1.75).astype(np.float32))


def silence(sample_rate: float = 16000, ms: float = 128) -> RawAudio:
    return RawAudio(
        sample_rate=sample_rate, samples=np.zeros(int(sample_rate * ms / 1000), dtype=np.float32)
    )


def noise(sample_rate: float = 16000, ms: float = 128, amplitude: float = 0.4) -> RawAudio:
    n = int(sample_rate * ms / 1000)
    # ضجيج بمولّد ثابت البذرة: لا عشوائية كي يُعاد الاختبار بنفس النتيجة
    samples = np.empty(n, dtype=np.float32)
    seed = 12345
    for i in range(n):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        samples[i] = ((seed / 0x7FFFFFFF) * 2 - 1) * amplitude
    return RawAudio(sample_rate=sample_rate, samples=samples)


# ————— التحويل العصبي —————


def test_تحويل_فورييه_يجد_التردّد_الذي_وُضع_فيه() -> None:
    size = 256
    bin_index = 16  # نضع جيباً بتردّد يقابل هذا الحدّ بالضبط
    real = np.sin(2 * np.pi * bin_index * np.arange(size) / size).astype(np.float32)
    imag = np.zeros(size, dtype=np.float32)
    fft(real, imag)

    magnitudes = np.hypot(real[1 : size // 2], imag[1 : size // 2])
    peak_bin = int(np.argmax(magnitudes)) + 1
    assert peak_bin == bin_index, f"القمة عند الحدّ {bin_index} لا {peak_bin}"


def test_الشبكية_تفصل_الألوان_تضادّاً_لا_قنوات_خاماً() -> None:
    red = transduce_vision(circle(48, 48, 30, (240, 40, 40)))
    green = transduce_vision(circle(48, 48, 30, (40, 240, 40)))

    red_mean = float(red.red_green.mean())
    green_mean = float(green.red_green.mean())

    assert red_mean > 0.1, f"الأحمر موجب في قناة أحمر-أخضر ({red_mean:.3f})"
    assert green_mean < -0.1, f"والأخضر سالب فيها ({green_mean:.3f})"
    assert red.size == SENSE_DIMS.retina


def test_القوقعة_تضع_الطاقة_في_النطاق_الصحيح() -> None:
    low = transduce_audio(tone(120))
    high = transduce_audio(tone(3000))

    low_band = int(np.argmax(low.bands[1:])) + 1
    high_band = int(np.argmax(high.bands[1:])) + 1
    assert low_band < high_band, f"الصوت الغليظ في نطاق أدنى من الحادّ ({low_band} < {high_band})"
    assert len(low.bands) == SENSE_DIMS.cochlea


@pytest.mark.parametrize("hz", [110, 220, 330])
def test_تقدير_النبرة_يُصيب_النغمة(hz: int) -> None:
    heard = transduce_audio(tone(hz))
    assert heard.pitch_hz is not None, f"{hz} هرتز نغمة تُقدَّر"
    error = abs(heard.pitch_hz - hz) / hz
    assert error < 0.08, f"النبرة المقدَّرة {heard.pitch_hz:.0f} والحقيقية {hz}"


def test_ويسكت_عن_الضجيج() -> None:
    assert transduce_audio(silence()).pitch_hz is None, "الصمت لا نبرة له"
    assert transduce_audio(noise()).pitch_hz is None, "والضجيج ليس نغمة"


def test_التحويل_لا_ينهار_على_مدخلات_فارغة_أو_شاذّة() -> None:
    empty_frame = RawFrame(width=0, height=0, rgba=np.zeros(0, dtype=np.uint8))
    retina = transduce_vision(empty_frame)
    assert len(retina.luminance) == SENSE_DIMS.retina**2
    assert bool(np.isfinite(retina.luminance).all())

    empty_audio = transduce_audio(RawAudio(sample_rate=0, samples=np.zeros(0, dtype=np.float32)))
    assert empty_audio.loudness == 0
    assert bool(np.isfinite(empty_audio.bands).all())

    body = transduce_body(None, None)
    assert body.touched is False
    assert bool(np.isfinite(body.values).all())


# ————— القشرة البصرية —————


def test_القشرة_البصرية_تفرّق_الشكل_عن_الشكل() -> None:
    cortex = VisualCortex()
    as_circle = cortex.see(transduce_vision(circle())).features.copy()
    as_square = cortex.see(transduce_vision(square())).features.copy()
    as_diagonals = cortex.see(transduce_vision(diagonals())).features.copy()

    assert len(as_circle) == VISION_FEATURES
    circle_vs_square = cosine(as_circle, as_square)
    circle_vs_diagonals = cosine(as_circle, as_diagonals)
    assert circle_vs_square < 0.95, f"الدائرة والمربّع يتباعدان ({circle_vs_square:.3f})"
    assert circle_vs_diagonals < 0.9, f"والدائرة والخطوط أبعد ({circle_vs_diagonals:.3f})"


def test_نفس_الشيء_من_موضع_آخر_يبقى_هو() -> None:
    cortex = VisualCortex()
    middle = cortex.see(transduce_vision(circle(48, 48, 26))).features.copy()
    shifted = cortex.see(transduce_vision(circle(56, 44, 26))).features.copy()
    smaller = cortex.see(transduce_vision(circle(48, 48, 21))).features.copy()
    other = cortex.see(transduce_vision(square())).features.copy()

    same_shifted = cosine(middle, shifted)
    same_smaller = cosine(middle, smaller)
    different = cosine(middle, other)

    assert same_shifted > different, (
        f"الدائرة المُزاحة أقرب إلى الدائرة من المربّع ({same_shifted:.3f} > {different:.3f})"
    )
    assert same_smaller > different, f"والدائرة الأصغر كذلك ({same_smaller:.3f} > {different:.3f})"


def test_يرى_الحركة_ويعرف_الظلمة() -> None:
    cortex = VisualCortex()
    cortex.see(transduce_vision(circle(30, 48)))
    moved = cortex.see(transduce_vision(circle(70, 48)))
    assert moved.motion > 0.01, f"رأى الحركة ({moved.motion:.3f})"

    still = cortex.see(transduce_vision(circle(70, 48)))
    assert still.motion < moved.motion, "والسكون أقلّ حركة"

    dark = cortex.see(transduce_vision(blank(64, 64, (2, 2, 3))))
    assert dark.dark is True, "ويعرف أن كفّاً على الكاميرا ظلمة"
    assert dark.salience < 0.3, "والمنظر الفارغ لا يستحقّ انتباهاً"


def test_البروز_يرتفع_بما_في_المنظر_من_حدود() -> None:
    cortex = VisualCortex()
    empty = cortex.see(transduce_vision(blank(64, 64, (120, 120, 120))))
    busy = cortex.see(transduce_vision(diagonals()))
    assert busy.salience > empty.salience, (
        f"المنظر المزدحم أبرز ({busy.salience:.3f} > {empty.salience:.3f})"
    )


# ————— القشرة السمعية —————


def test_القشرة_السمعية_تصنّف_الصوت_بلا_أن_تزعم_فهم_الكلام() -> None:
    cortex = AuditoryCortex()
    assert cortex.listen(transduce_audio(silence())).kind == "صمت"

    voice = cortex.listen(transduce_audio(tone(180)))
    assert voice.kind == "صوت بشري", "النغمة الخشنة صوت بشري"
    assert voice.pitch_hz is not None and abs(voice.pitch_hz - 180) < 20
    assert len(voice.features) == HEARING_FEATURES

    hiss = cortex.listen(transduce_audio(noise()))
    assert hiss.kind in ("ضجيج", "طرق"), f"الضجيج ليس صوتاً بشرياً ({hiss.kind})"


def test_كشف_البداية_يلتفت_إلى_صوت_يبدأ_لا_إلى_صوت_قائم() -> None:
    cortex = AuditoryCortex()
    cortex.listen(transduce_audio(silence()))
    startled = cortex.listen(transduce_audio(tone(200, 16000, 128, 0.9)))
    settled = cortex.listen(transduce_audio(tone(200, 16000, 128, 0.9)))

    assert startled.salience > settled.salience, (
        f"بداية الصوت أبرز من استمراره ({startled.salience:.3f} > {settled.salience:.3f})"
    )


def test_يعرف_صوتك_من_صوت_غريب_بنبرته() -> None:
    cortex = AuditoryCortex()
    # نبرة أبيه: يسمعها مراراً فتصير مألوفة
    for _ in range(FAMILIAR_AFTER):
        cortex.listen(transduce_audio(tone(150)))
    assert cortex.save()["familiar_pitch"] is not None

    father = cortex.familiarity(150)
    stranger = cortex.familiarity(320)
    assert father > stranger, f"نبرة أبيه أعرف ({father:.2f} > {stranger:.2f})"
    assert father > 0.8, "ويعرفها معرفةً واثقة"
    assert cortex.familiarity(None) == 0, "وصوتٌ بلا نبرة لا يُعرَف"


def test_أوّل_صوتٍ_يسمعه_ليس_مألوفاً_بعد() -> None:
    """كان أوّلُ صوتٍ يصير «المألوفَ» فوراً (نبرتُه هي المتوسّط الوحيد)، فيُطمئنه غريبٌ يتكلّم أولاً."""
    cortex = AuditoryCortex()
    cortex.listen(transduce_audio(tone(150)))
    assert cortex.familiarity(150) < 0.1
    seen = []
    for _ in range(FAMILIAR_AFTER):
        cortex.listen(transduce_audio(tone(150)))
        seen.append(cortex.familiarity(150))
    assert seen == sorted(seen), "ورسوخُ المألوف يزيد بالتكرار ولا يهبط"
    assert seen[-1] > 0.8
    # ودماغٌ محفوظٌ قبل حقل «نغمي» يُقرأ بما سمعه: لا يفقد مألوفَه
    state = cortex.save()
    state.pop("tonal")
    restored = AuditoryCortex()
    restored.load(state)
    assert restored.familiarity(150) > 0.8


# ————— القشرة الحسية الجسدية —————


def test_يفرّق_النقرة_من_الضغط_من_المسح() -> None:
    cortex = Somatosensory()
    still = RawBody(accel=(0, 0, 9.81), lux=200)

    tap = cortex.feel(
        transduce_body(RawTouch(x=0.5, y=0.5, force=0.3, duration_ms=80), still)
    )
    assert tap.kind == "نقرة"

    press = cortex.feel(
        transduce_body(RawTouch(x=0.5, y=0.5, force=0.6, duration_ms=900), still)
    )
    assert press.kind == "ضغط"

    swipe = cortex.feel(
        transduce_body(RawTouch(x=0.8, y=0.5, force=0.3, duration_ms=120), still)
    )
    assert swipe.kind == "مسح", "الانتقال يجعلها مسحاً لا نقرة"

    assert cortex.feel(transduce_body(None, still)).kind == "لا لمس"


def test_الهزّ_أذى_واللمس_اللطيف_خير() -> None:
    cortex = Somatosensory()
    gentle = cortex.feel(
        transduce_body(
            RawTouch(x=0.4, y=0.5, force=0.2, duration_ms=100),
            RawBody(accel=(0, 0, 9.81), lux=300),
        )
    )
    assert gentle.innate_valence > 0, f"اللمس اللطيف موجب ({gentle.innate_valence:.2f})"

    shaken = gentle
    for i in range(8):
        sign = 1 if i % 2 == 0 else -1
        shaken = cortex.feel(
            transduce_body(None, RawBody(accel=(18 * sign, 14 * sign, 9.81), lux=300))
        )
    assert shaken.innate_valence < 0, f"والهزّ العنيف سالب ({shaken.innate_valence:.2f})"
    assert cortex.shake_count > 0, "ويُحصى عليه"


def test_يعرف_الظلمة_من_كفّ_على_الجهاز() -> None:
    cortex = Somatosensory()
    bright = cortex.feel(transduce_body(None, RawBody(accel=(0, 0, 9.81), lux=5000)))
    dark = cortex.feel(transduce_body(None, RawBody(accel=(0, 0, 9.81), lux=0)))
    darkness = SENSE_DIMS.body + 3
    assert dark.features[darkness] > bright.features[darkness], "الظلمة محسوسة"


# ————— التعرّف: أن يعرف الشيء بعينه —————


def test_يتعلّم_اسم_شيء_من_عرضة_واحدة_ثم_يعرفه() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()

    apple = cortex.see(transduce_vision(circle(48, 48, 26, (235, 60, 50)))).features
    memory.teach("تفاحة", apple, 1)

    again = cortex.see(transduce_vision(circle(48, 48, 26, (235, 60, 50)))).features
    seen = memory.recognize(again)
    assert seen is not None, "عرفه من عرضة واحدة — كما يتعلّم الطفل"
    assert seen.name == "تفاحة"
    assert seen.confidence > 0.3, f"بثقة معتبرة ({seen.confidence:.2f})"


def test_لا_يسمّي_ما_لا_يعرف() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()
    assert memory.recognize(cortex.see(transduce_vision(circle())).features) is None, (
        "دماغٌ لم يُعلَّم شيئاً لا يسمّي شيئاً"
    )

    memory.teach(
        "تفاحة", cortex.see(transduce_vision(circle(48, 48, 26, (235, 60, 50)))).features, 1
    )
    strange = cortex.see(transduce_vision(diagonals())).features
    guess = memory.recognize(strange)
    where = f"{guess.similarity:.3f}" if guess else "سكت"
    assert guess is None or guess.similarity >= 0.82, f"منظرٌ غريب: إمّا يسكت أو يبلغ عتبته ({where})"


def test_يفرّق_شيئين_علّمته_إياهما() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()

    memory.teach(
        "تفاحة", cortex.see(transduce_vision(circle(48, 48, 26, (235, 60, 50)))).features, 1
    )
    memory.teach(
        "كتاب", cortex.see(transduce_vision(square(48, 48, 24, (60, 110, 235)))).features, 2
    )

    as_apple = memory.recognize(
        cortex.see(transduce_vision(circle(48, 48, 26, (235, 60, 50)))).features
    )
    as_book = memory.recognize(
        cortex.see(transduce_vision(square(48, 48, 24, (60, 110, 235)))).features
    )

    assert as_apple is not None and as_apple.name == "تفاحة", "يعرف التفاحة"
    assert as_book is not None and as_book.name == "كتاب", "ويعرف الكتاب"
    assert memory.known_count == 2


def test_دقّة_تعرّفه_ترتفع_بالتعليم_فوق_المصادفة() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()

    # أربعة أشياء بأشكال وألوان مختلفة، وكلٌّ يُعرَض من أربعة مواضع كما يُري الأب
    # ابنه الشيء من زوايا. المصادفة ٢٥٪، فما فوقها تعلّمٌ لا حظّ.
    objects: list[tuple[str, Callable[[int, int], RawFrame]]] = [
        ("تفاحة", lambda cx, cy: circle(cx, cy, 24, (235, 60, 50))),
        ("كتاب", lambda cx, cy: square(cx, cy, 22, (60, 110, 235))),
        ("ليمونة", lambda cx, cy: circle(cx, cy, 18, (240, 230, 70))),
        ("علبة", lambda cx, cy: square(cx, cy, 30, (90, 200, 120))),
    ]
    train_positions = [(48, 48), (40, 52), (56, 44), (48, 40)]
    test_positions = [(44, 50), (52, 46), (50, 54)]

    def measure() -> float:
        right = 0
        total = 0
        for name, draw in objects:
            for x, y in test_positions:
                total += 1
                seen = memory.recognize(cortex.see(transduce_vision(draw(x, y))).features)
                if seen is not None and seen.name == name:
                    right += 1
        return right / total

    assert measure() == 0, "قبل التعليم لا يعرف شيئاً — ولا يخمّن"

    for name, draw in objects:
        memory.teach(name, cortex.see(transduce_vision(draw(48, 48))).features, 1)
    after_one = measure()

    for x, y in train_positions:
        for name, draw in objects:
            memory.teach(name, cortex.see(transduce_vision(draw(x, y))).features, 2)
    after_many = measure()

    assert after_one > 0.25, (
        f"عرضةٌ واحدة لكل شيء تكفي لتجاوز المصادفة ({round(after_one * 100)}٪ > ٢٥٪)"
    )
    assert after_many >= after_one, (
        f"والزوايا الأكثر لا تُنقصه ({round(after_one * 100)}٪ ← {round(after_many * 100)}٪)"
    )
    assert after_many >= 0.75, f"ويبلغ ثلاثة أرباع ما يُريه ({round(after_many * 100)}٪)"


def test_التصحيح_يُضعف_الخطأ_ويبني_الصواب() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()

    def lemon() -> RawFrame:
        return circle(48, 48, 18, (240, 230, 70))

    # أبوه سمّاها خطأً ثم صحّح
    memory.teach("تفاحة", cortex.see(transduce_vision(lemon())).features, 1)
    for i in range(4):
        memory.correct(
            "تفاحة", "ليمونة", cortex.see(transduce_vision(lemon())).features, i + 2
        )

    seen = memory.recognize(cortex.see(transduce_vision(lemon())).features)
    assert seen is not None and seen.name == "ليمونة", "صار يعرفها بالاسم الصحيح"


def test_ذاكرة_الأشياء_تُحفظ_وتُستعاد() -> None:
    cortex = VisualCortex()
    memory = Inferotemporal()

    def frame() -> RawFrame:
        return circle(48, 48, 26, (235, 60, 50))

    memory.teach("تفاحة", cortex.see(transduce_vision(frame())).features, 1)
    expected = memory.recognize(cortex.see(transduce_vision(frame())).features)

    fresh = Inferotemporal()
    fresh.load(json.loads(json.dumps(memory.save())))
    restored = fresh.recognize(cortex.see(transduce_vision(frame())).features)

    assert expected is not None and restored is not None
    assert restored.name == expected.name, "يعرفه بعد إغلاق التطبيق"
    assert fresh.known_count == memory.known_count

    for bad in (None, "نص", 5, {}, {"objects": "خطأ"}, {"objects": [None, {"name": ""}]}):
        fresh.load(bad)  # وحالة عطبة لا تُسقطه


def test_الفصوص_الحسّية_كلها_تعمل_بلا_متصفّح() -> None:
    visual = VisualCortex()
    auditory = AuditoryCortex()
    somatic = Somatosensory()
    assert len(visual.see(transduce_vision(circle())).features) > 0
    assert len(auditory.listen(transduce_audio(tone(200))).features) > 0
    assert len(somatic.feel(transduce_body(None, None)).features) > 0
    for lobe in (visual, auditory, somatic):
        assert ARABIC.search(lobe.ar) and ARABIC.search(lobe.role), f"{lobe.name} معرَّف بالعربية"
