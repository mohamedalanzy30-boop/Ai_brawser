"""————— الحواسّ: الالتقاط والتحويل العصبي —————

الخطوتان الأولى والثانية من الإدراك.

١) الالتقاط: العين تلتقط موجات الضوء، والأذن اهتزازات الهواء، والجلد الضغط.
   وفي جوالك: الكاميرا والميكروفون والشاشة ومقياس التسارع.

٢) التحويل (Transduction): الدماغ لا يفهم الضوء ولا الصوت في صورتهما الخام.
   فالمستقبلات الحسية تحوّلها إلى إشارات كهربائية — وهنا نحوّل البكسلات
   والموجات إلى أرقام في المدى نفسه الذي تفهمه بقية الفصوص.

والقاعدة الحاكمة في هذا الملف: **لا تفسير هنا**. التحويل ينقل ولا يفهم، كما أن
العصب البصري ينقل ولا يرى. التفسير شأن القشرة المختصّة في الفصوص.

وحدّان يجب أن يُقالا: الجوال لا يملك مستقبلات كيميائية، فلا شمّ ولا ذوق —
حاسّتان من الخمس تبقيان غائبتين ولا بديل لهما يُزعَم. والأذن هنا تسمع الصوت لا
الكلام: علوّه ونبرته وإيقاعه، لا حروفه.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

import numpy as np

from .tensor import Vec, clamp, vec


@dataclass(frozen=True, slots=True)
class SenseDims:
    #: شبكية مصغّرة: ٣٢×٣٢ خلية. العين البشرية أدقّ بملايين المرات، لكن هذا
    #: القدر يكفي لتمييز شكل ولون على جوال بلا أن تتجمّد الواجهة.
    retina: int = 32
    #: عدد نطاقات القوقعة: كل نطاق خلايا شعرية تستجيب لمدى تردّدي واحد
    cochlea: int = 24
    #: أبعاد الحسّ الجسدي: موضع اللمس وضغطه ومدّته، والحركة، والضوء المحيط
    body: int = 8


SENSE_DIMS: Final = SenseDims()


# ————— ما يصل من الحواسّ خاماً —————


@dataclass(slots=True)
class RawFrame:
    """إطار من الكاميرا: أربع قنوات لكل بكسل."""

    width: int
    height: int
    rgba: np.ndarray


@dataclass(slots=True)
class RawAudio:
    """مقطع من الميكروفون: عيّنات في [-1,1] ومعدّل أخذها."""

    sample_rate: float
    samples: np.ndarray


@dataclass(slots=True)
class RawTouch:
    """لمسة على الشاشة: الموضع معياريٌّ في [0,1] كي لا يتغيّر المعنى بحجم الشاشة."""

    x: float
    y: float
    #: ضغط الإصبع إن أخبر به الجهاز، وإلا فمساحة التلامس تقوم مقامه
    force: float
    #: مدّة الملامسة بالميلي ثانية
    duration_ms: float


@dataclass(slots=True)
class RawBody:
    """حركة الجهاز وضوء محيطه."""

    #: تسارع الجهاز في المحاور الثلاثة (م/ث²)
    accel: tuple[float, float, float]
    #: ضوء محيط بالـlux إن توفّر المستقبل
    lux: float | None


# ————— ما يخرج بعد التحويل —————


@dataclass(slots=True)
class RetinaSignal:
    """إشارة الشبكية: ثلاث قنوات مفصولة كما تفصلها الشبكية الحقيقية.

    الشبكية لا تُرسل «صورة ملوّنة» إلى الدماغ، بل ترسل تضادّات: خلايا تستجيب
    للأحمر ضدّ الأخضر، وأخرى للأزرق ضدّ الأصفر، وأخرى للسطوع وحده. هذا هو «تضادّ
    الألوان»، وهو سبب أنك لا ترى أحمر مُخضِرّاً أبداً. نحاكيه لأنه يجعل التمييز
    بين شيئين مختلفي اللون أقوى بكثير من قنوات RGB خاماً.
    """

    size: int
    #: السطوع: من الخلايا المستجيبة للضوء بلا لون (كالعصيّات)
    luminance: Vec
    #: أحمر ضدّ أخضر: موجب أحمر، سالب أخضر
    red_green: Vec
    #: أزرق ضدّ أصفر
    blue_yellow: Vec


@dataclass(slots=True)
class CochlearSignal:
    """إشارة القوقعة: طاقة كل نطاق تردّدي، وعلوّ الصوت، وحدّة بدايته."""

    #: طاقة النطاقات مرتّبة من الأدنى تردّداً إلى الأعلى
    bands: Vec
    #: علوّ الصوت الكلي (جذر متوسط المربّعات، مُسوّى)
    loudness: float
    #: تردّد الأساس المقدَّر إن كان الصوت نغميّاً، وإلا None
    pitch_hz: float | None


@dataclass(slots=True)
class BodySignal:
    """إشارة الجسد: متجه واحد بترتيب معلن ثابت."""

    values: Vec
    #: أهناك لمسة الآن؟
    touched: bool
    #: مقدار الحركة: الجهاز ساكن أم يُهَزّ
    motion: float = 0.0


# ————— تحويل الضوء —————


def transduce_vision(frame: RawFrame, size: int = SENSE_DIMS.retina) -> RetinaSignal:
    """يحوّل إطار الكاميرا إلى إشارة شبكية.

    التصغير بالمتوسّط لا بالقفز: أخذ بكسل واحد من كل منطقة يُدخل ضجيجاً عالي
    التردّد يُربك كشف الحدود بعده، والمتوسّط هو ما تفعله الخلايا العقدية فعلاً إذ
    تجمع من عدة مستقبلات.
    """
    luminance = vec(size * size)
    red_green = vec(size * size)
    blue_yellow = vec(size * size)

    rgba = np.asarray(frame.rgba)
    if frame.width <= 0 or frame.height <= 0 or rgba.size < 4:
        return RetinaSignal(size, luminance, red_green, blue_yellow)

    # مخزنٌ أقصر ممّا يُعلنه الطول والعرض: يُكمَّل بأصفار لا يُرمى. وهذا ليس
    # تساهلاً بل موافقةٌ لما يجري فعلاً على الجوال — إطارٌ مبتور يصل من الكاميرا
    # في أول لقطة أو عند تدوير الشاشة، ودماغٌ يسقط على إطارٍ ناقص لا يرى شيئاً.
    needed = frame.height * frame.width * 4
    if rgba.size < needed:
        rgba = np.concatenate((rgba, np.zeros(needed - rgba.size, dtype=rgba.dtype)))
    pixels = rgba[:needed].reshape(frame.height, frame.width, 4).astype(np.float64)
    cell_w = frame.width / size
    cell_h = frame.height / size

    for gy in range(size):
        y0 = int(gy * cell_h)
        y1 = min(frame.height, max(y0 + 1, int((gy + 1) * cell_h)))
        if y0 >= frame.height:
            continue
        for gx in range(size):
            x0 = int(gx * cell_w)
            x1 = min(frame.width, max(x0 + 1, int((gx + 1) * cell_w)))
            if x0 >= frame.width:
                continue
            block = pixels[y0:y1, x0:x1, :3]
            n = block.shape[0] * block.shape[1]
            if n == 0:
                continue
            r, g, b = (block.reshape(-1, 3).sum(axis=0) / (n * 255)).tolist()

            index = gy * size + gx
            # أوزان السطوع ليست متساوية: العين أحسّ للأخضر منها للأزرق بكثير،
            # وهذه الأوزان (0.299/0.587/0.114) هي المقيسة على الحسّ البشري.
            luminance[index] = 0.299 * r + 0.587 * g + 0.114 * b
            red_green[index] = r - g
            blue_yellow[index] = b - (r + g) * 0.5

    return RetinaSignal(size, luminance, red_green, blue_yellow)


# ————— تحويل الصوت —————


def fft(real: np.ndarray, imag: np.ndarray) -> None:
    """تحويل فورييه المنفصل بطريقة كولي–توكي (radix-2)، مكتوب بيدنا.

    لماذا نحتاجه: القوقعة في أذنك محلّل تردّدات فيزيائي — غشاؤها القاعدي يهتزّ
    عند مواضع مختلفة بترددات مختلفة، فتُخرج للدماغ «طاقة كل تردّد» لا الموجة
    الخام. فلا مفرّ من تحليل تردّدي إن أردنا أذناً لا ميكروفوناً.

    ومكتوبٌ بيدنا لا مستدعىً من مكتبة: القاعدة في هذا المشروع أن ما يفعله دماغ
    زبير يُرى في كوده.

    يعمل في مكانه على مصفوفتي الحقيقي والتخيّلي، وطول المدخل يجب أن يكون قوّة
    للعدد اثنين.
    """
    n = real.size
    if n <= 1 or (n & (n - 1)) != 0:
        return

    # إعادة ترتيب البتات المعكوسة: بها يصير التحويل في مكانه بلا ذاكرة إضافية
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            real[i], real[j] = real[j], real[i]
            imag[i], imag[j] = imag[j], imag[i]

    length = 2
    while length <= n:
        angle = (-2 * math.pi) / length
        w_r = math.cos(angle)
        w_i = math.sin(angle)
        half = length // 2
        for i in range(0, n, length):
            cur_r = 1.0
            cur_i = 0.0
            for k in range(half):
                a_r = float(real[i + k])
                a_i = float(imag[i + k])
                b_r = float(real[i + k + half])
                b_i = float(imag[i + k + half])
                t_r = b_r * cur_r - b_i * cur_i
                t_i = b_r * cur_i + b_i * cur_r
                real[i + k] = a_r + t_r
                imag[i + k] = a_i + t_i
                real[i + k + half] = a_r - t_r
                imag[i + k + half] = a_i - t_i
                next_r = cur_r * w_r - cur_i * w_i
                cur_i = cur_r * w_i + cur_i * w_r
                cur_r = next_r
        length <<= 1


def _floor_pow2(n: int) -> int:
    """أكبر قوّة للعدد اثنين لا تتجاوز n — لأن التحويل يشترطها."""
    p = 1
    while p * 2 <= n:
        p *= 2
    return p


def _mel_bands(count: int, sample_rate: float, fft_size: int) -> list[int]:
    """حدود نطاقات القوقعة على مقياس mel.

    التوزيع ليس متساوياً بقصد: أذنك تفرّق بين ٢٠٠ و٣٠٠ هرتز بسهولة، ولا تكاد
    تفرّق بين ٨٠٠٠ و٨١٠٠. فالنطاقات المنخفضة ضيّقة والعالية واسعة، وهذا ما يصفه
    مقياس mel، وهو مقيس على الحسّ البشري لا مُقدَّر.
    """

    def to_mel(hz: float) -> float:
        return 2595 * math.log10(1 + hz / 700)

    def from_mel(mel: float) -> float:
        return 700 * (10 ** (mel / 2595) - 1)

    low_hz = 60.0  # دون هذا ضجيج المبنى لا صوت
    high_hz = min(8000.0, sample_rate / 2)
    low_mel = to_mel(low_hz)
    high_mel = to_mel(high_hz)

    edges: list[int] = []
    for i in range(count + 1):
        mel = low_mel + ((high_mel - low_mel) * i) / count
        hz = from_mel(mel)
        edges.append(int(min(fft_size / 2 - 1, _round_half_up(hz * fft_size / sample_rate))))
    return edges


def _round_half_up(x: float) -> int:
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def transduce_audio(audio: RawAudio, band_count: int = SENSE_DIMS.cochlea) -> CochlearSignal:
    """يحوّل مقطعاً صوتياً إلى إشارة قوقعة: طاقة النطاقات وعلوّ الصوت ونغمته."""
    bands = vec(band_count)
    samples = np.asarray(audio.samples, dtype=np.float32)
    if samples.size < 32 or not audio.sample_rate > 0:
        return CochlearSignal(bands, 0.0, None)

    # علوّ الصوت: جذر متوسط المربّعات — وهو ما يقابل الإحساس بالعلوّ لا القمة
    rms = math.sqrt(float((samples.astype(np.float64) ** 2).sum()) / samples.size)

    size = _floor_pow2(min(samples.size, 2048))
    # نافذة هان قبل التحويل: قطع المقطع فجأةً يُدخل ترددات كاذبة لا وجود لها في
    # الصوت (انفلات طيفي)، فتُسمَع حدودُ المقطع نفسها كصوت.
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(size, dtype=np.float64) / (size - 1))
    real = (samples[:size].astype(np.float64) * window).astype(np.float64)
    imag = np.zeros(size, dtype=np.float64)
    fft(real, imag)

    edges = _mel_bands(band_count, audio.sample_rate, size)
    power = real * real + imag * imag
    for band in range(band_count):
        start = edges[band] if band < len(edges) else 0
        end = max(start + 1, edges[band + 1] if band + 1 < len(edges) else start + 1)
        energy = float(power[start:end].sum())
        # لوغاريتم الطاقة لا الطاقة: الإحساس بالعلوّ لوغاريتمي (ولذلك يُقاس
        # بالديسيبل)، وبلا اللوغاريتم يُغطّي نطاقٌ واحد قويّ على البقية كلها.
        bands[band] = clamp(math.log10(1 + energy / (end - start)) / 3, 0, 1)

    return CochlearSignal(
        bands=bands,
        loudness=clamp(rms * 4, 0, 1),
        pitch_hz=_estimate_pitch(samples, audio.sample_rate),
    )


def _estimate_pitch(samples: np.ndarray, sample_rate: float) -> float | None:
    """تقدير تردّد الأساس بالارتباط الذاتي.

    الطريقة: نُزيح الموجة على نفسها ونبحث عن الإزاحة التي تُعيد أكبر تشابه — تلك
    هي دورة الموجة. أبسط من استخراج النغمة من الطيف وأمتن على الأصوات البشرية،
    وتُعيد None للصوت غير النغمي (تصفيق، ضجيج) لأنه لا نغمة له تُقدَّر.
    """
    # مدى الصوت البشري: ٦٥–٤٠٠ هرتز يغطّي الرجال والنساء والأطفال
    min_lag = int(sample_rate / 400)
    max_lag = int(sample_rate / 65)
    if samples.size < max_lag * 2 or min_lag < 1:
        return None

    wave = samples.astype(np.float64)
    zero_lag_energy = float((wave[:max_lag] ** 2).sum())
    if zero_lag_energy < 1e-6:
        return None

    scores = np.zeros(max_lag + 1, dtype=np.float64)
    for lag in range(min_lag, max_lag + 1):
        m = min(max_lag, wave.size - lag)
        if m <= 0:
            continue
        scores[lag] = float(np.dot(wave[:m], wave[lag : lag + m]))
    best_score = float(scores[min_lag : max_lag + 1].max())

    # عتبة الثقة: ارتباط أدنى من نصف طاقة الإزاحة الصفرية ليس نغمة بل مصادفة
    if best_score < zero_lag_energy * 0.5:
        return None

    # رفض التوافقيّة الدنيا — وهذا إصلاح عطل حقيقي كُشف بالقياس.
    #
    # الموجة الدورية تتشابه مع نفسها عند دورتها وعند مضاعفاتها كلها بالقدر نفسه
    # تقريباً. فأخذُ أعلى ارتباط يقع في فخّ الأوكتاف الأدنى: قِسته على نغمة ٢٢٠
    # هرتز، فسجّلت الإزاحة ٢١٨ (ثلاث دورات) ١٣٫٥٨ والإزاحة ٧٣ (دورة واحدة)
    # ١٣٫٥٨ نفسها، ففازت الأولى بفارق لا يُذكر فصار الصوت ٧٣ هرتز — أغلظ ثلاث
    # مرات مما هو، فيسمع زبير صوت أبيه صوت رجل آخر.
    #
    # والدورة الحقيقية هي **أصغر** إزاحة تبلغ القمة، لأن ما بعدها مضاعفاتها.
    tolerance = best_score * 0.95
    for lag in range(min_lag, max_lag + 1):
        if scores[lag] >= tolerance:
            return sample_rate / lag
    return None


# ————— تحويل اللمس والحركة —————


def transduce_body(touch: RawTouch | None, body: RawBody | None) -> BodySignal:
    values = vec(SENSE_DIMS.body)

    if touch is not None:
        values[0] = clamp(touch.x, 0, 1)
        values[1] = clamp(touch.y, 0, 1)
        values[2] = clamp(touch.force, 0, 1)
        # مدّة الملامسة تُسوّى بثانية واحدة: اللمسة القصيرة نقرة والطويلة ضغط
        values[3] = clamp(touch.duration_ms / 1000, 0, 1)

    motion = 0.0
    if body is not None:
        # التسارع يُقسم على تسارع الجاذبية (٩٫٨١) فيصير الرقم بلا وحدة
        # ومفهوماً: واحدٌ يعني هزّة بقوّة الجاذبية. ونطرح الجاذبية من محور z لأن
        # جهازاً ساكناً يقرأ ٩٫٨ فيه دائماً، ولو تُركت لظنّ زبير نفسه في هزّة دائمة.
        values[4] = clamp(body.accel[0] / 9.81, -1, 1)
        values[5] = clamp(body.accel[1] / 9.81, -1, 1)
        values[6] = clamp((body.accel[2] - 9.81) / 9.81, -1, 1)
        motion = clamp(math.hypot(float(values[4]), float(values[5]), float(values[6])), 0, 1)
        # الضوء لوغاريتمي كالسمع: الفرق بين غرفة مظلمة ومضاءة أهمّ من الفرق بين
        # مضاءة وشمس ساطعة
        values[7] = (
            0.5 if body.lux is None else clamp(math.log10(1 + max(0.0, body.lux)) / 4, 0, 1)
        )
    else:
        values[7] = 0.5  # لا مستقبل ضوء: منتصف المدى بدل صفر يعني ظلاماً كاذباً

    return BodySignal(values=values, touched=touch is not None, motion=motion)
