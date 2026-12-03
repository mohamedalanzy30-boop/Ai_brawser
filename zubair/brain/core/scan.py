"""————— صفحةٌ أمام عينه: من بكسلات الورق إلى نصّها —————

`letters.py` يقرأ **سطراً** ارتفاعُه ٣٢ بكسلاً. وهذا الملف يُوصل الصفحةَ إليه:
يفصل الحبرَ عن الورق، ويقطّع الصفحةَ أسطراً، ويقيس حجمَ الخطّ، ثم يُقرئ كلَّ سطرٍ
لعينه ويجمع ما قرأ.

——— ما يفترضه، ولا يتظاهر بغيره ———

  • **صفحةٌ قائمة**: ميلٌ حتى ٣° يُقوَّم (`deskew`)، وما فوقه أو صفحةٌ مقلوبةٌ أو
    مدوَّرةٌ ٩٠° لا تُقرأ.
  • **عمودٌ واحد**: الأسطرُ تُقصّ بعرض الصفحة. صفحةٌ بعمودين تُقرأ سطراً بسطر
    عبر العمودين، فيختلط ترتيبُها — وهذا عيبٌ معروفٌ لا يُخفى.
  • **حبرٌ داكنٌ على ورقٍ فاتح**.

——— الحجم ———

كلُّ ما تدرّبت عليه الشبكةُ سطورٌ وسيطُ ارتفاعِ حبرها ٢٤ بكسلاً. فيُقاس وسيطُ
ارتفاع أسطر هذه الصفحة، وتُصغَّر كلُّها بنسبةٍ واحدة: لا لكل سطرٍ نسبتُه، لأن
سطراً بلا نقاطٍ ولا ذيولٍ أقصرُ من جاره، وتكبيرُه على حدة يشوّه نسبةَ حروفه.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import letters as L

WEIGHTS = Path(__file__).resolve().parent.parent / "data" / "letters.npz"

#: أدنى عددِ أسطرٍ يُوثَق بوسيطها لتقدير الحجم؛ دونه يُقال إن الصفحة لا تُقرأ بثقة
_MIN_LINES_FOR_SCALE = 2

#: أرقُّ شريطِ حبرٍ يُعَدّ سطرَ كتابة. ما دونه **خطٌّ** — مسطرةُ دفترٍ أو حدُّ جدول — لا حروف: حرفٌ ارتفاعُه دون ثماني
#: بكسلات لا يُقرأ أصلاً. وكان يُعدّ سطراً فيصير الوسيطُ بكسلاً واحداً والمقياسُ `BAND / 1` = ٢٤ ضعفاً على عرض
#: الصفحة كلِّها: قِيس ١٤٣٧ ميغابايت لصفحةٍ مسطَّرة ٣٠٠×٤٥٠، و١١ غيغابايت لصفحةٍ ١٠٠٠×١٤٠٠ (2026-09-23). وبه لا يتجاوز
#: التكبيرُ `BAND / MIN_BAND_PX` = ثلاثة أضعاف.
MIN_BAND_PX = 8

#: وأعرضُ شريطٍ يُصنَع من سطر: صفحةٌ عريضةٌ جداً بكتابةٍ دقيقة تُصغَّر إليه بدل أن تُبنى لها مصفوفاتٌ بمئات الميغابايتات.
MAX_STRIP_W = 6000


@lru_cache(maxsize=1)
def default_net() -> L.LetterNet | None:
    """الأوزان المشحونة، أو `None` إن لم تكن — وحينها لا عينَ تقرأ، ويُقال ذلك."""
    return L.LetterNet.load(WEIGHTS) if WEIGHTS.is_file() else None


@dataclass(slots=True)
class PageReading:
    """ما قرأته العينُ من صفحة."""

    lines: list[str] = field(default_factory=list)
    confidences: list[float] = field(default_factory=list)
    #: لماذا لم يخرج شيء أو خرج قليلاً، بالعربية — فارغةٌ إن سارت الأمور
    warning_ar: str | None = None

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def confidence(self) -> float:
        """متوسّطُ ثقة الأسطر مرجَّحاً بطولها: سطرٌ طويلٌ قُرئ أثقلُ من كلمةٍ واحدة."""
        weights = [max(1, len(t)) for t in self.lines]
        if not weights:
            return 0.0
        return float(np.average(self.confidences, weights=weights))


def ink_of(gray: np.ndarray) -> np.ndarray:
    """حبرٌ (١) وورقٌ (٠) من مستويات الرماديّ (٢٥٥=أبيض).

    الورقُ هو المستوى الغالب على الصفحة (المئين ٩٠)، لا الأبيضُ المطلق: ورقٌ
    مصفرّ أو مسحٌ داكن يبقى ورقاً. ومقياسُ الحبر من المئين الأول إلى الورق.
    """
    g = gray.astype(np.float32)
    paper = float(np.percentile(g, 90))
    darkest = float(np.percentile(g, 1))
    span = max(60.0, paper - darkest)
    return np.clip((paper - g) / span, 0.0, 1.0)


#: أقصى ميلٍ يُقوَّم بالدرجات، وخطوةُ البحث. ورقٌ أميلُ من هذا مسحٌ خاطئ لا يُنقَذ.
_MAX_SKEW = 3.0
_SKEW_STEP = 0.25


def _shear(img: np.ndarray, shifts: np.ndarray) -> np.ndarray:
    """يزيح كلَّ عمودٍ رأسياً بمقداره (موجبٌ ← لأسفل) ويملأ الفراغ بالورق."""
    h = img.shape[0]
    rows = np.arange(h)[:, None] - shifts[None, :]
    ok = (rows >= 0) & (rows < h)
    return np.where(ok, np.take_along_axis(img, np.clip(rows, 0, h - 1), axis=0), 0.0)


def deskew(ink: np.ndarray) -> np.ndarray:
    """يقوّم ميلَ الورق الخفيف بحيث تعود الأسطرُ أفقية.

    وطريقتُه أقدمُ خدعةٍ في هذا الباب وأصدقُها: مسقطُ الحبر الأفقي لأسطرٍ **أفقية** أحدُّ ما
    يكون (صفوفٌ ممتلئةٌ وصفوفٌ فارغة)، ولأسطرٍ مائلةٍ متداخلٌ باهت. فيُجرَّب كلُّ ميلٍ
    ضمن ±٣° ويُؤخذ ما يعظّم مجموعَ مربّعات المسقط. وقياسٌ: ميلُ ١٫٢° على صفحةٍ عرضُها
    ١٠٠٠ بكسلٍ يزيح السطرَ ٢١ بكسلاً — أي ارتفاعَه — فتتمزّق الأسطرُ ويفشل القارئُ كلُّه.

    ولا يُطبَّق إلا إن تحسّن المسقطُ فعلاً (٣٪ على الأقل): صفحةٌ مستقيمةٌ لا تُمَسّ.
    """
    small = (ink[::3, ::3] > 0.35).astype(np.float32)
    w = small.shape[1]
    xs = np.arange(w, dtype=np.float32) - w / 2

    def score(deg: float) -> float:
        shift = np.round(np.tan(np.radians(deg)) * xs).astype(int)
        return float((_shear(small, shift).sum(axis=1) ** 2).sum())

    angles = np.arange(-_MAX_SKEW, _MAX_SKEW + 1e-6, _SKEW_STEP)
    scores = np.array([score(a) for a in angles])
    best = float(angles[int(scores.argmax())])
    if best == 0.0 or scores.max() < 1.03 * score(0.0):
        return ink
    full_xs = np.arange(ink.shape[1], dtype=np.float32) - ink.shape[1] / 2
    return _shear(ink, np.round(np.tan(np.radians(best)) * full_xs).astype(int)).astype(np.float32)


def line_bands(ink: np.ndarray) -> list[tuple[int, int]]:
    """صفوفُ كلِّ سطرٍ: (أوّلُ صفٍّ فيه حبر، وآخرُه) — من مسقط الحبر الأفقي.

    والعتبةُ نسبةٌ من عرض الصفحة لا عددٌ ثابت: غبارُ الورق بضعُ بكسلات، والسطرُ
    عشراتُ البكسلات في كل صفّ يمرّ بحروفه.
    """
    mask = ink > 0.35
    profile = mask.sum(axis=1)
    threshold = max(2.0, 0.004 * ink.shape[1])
    rows = profile >= threshold
    bands: list[tuple[int, int]] = []
    start = None
    for y, on in enumerate(rows):
        if on and start is None:
            start = y
        elif not on and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, len(rows) - 1))
    # شظايا أدنى من ربع الوسيط (نقطةٌ سقطت وحدها بين سطرين) لا تُعدّ سطراً
    if len(bands) >= 3:
        heights = np.array([b - a + 1 for a, b in bands])
        median = float(np.median(heights))
        bands = [b for b, h in zip(bands, heights, strict=True) if h >= 0.25 * median]
    return bands


def read_page(net: L.LetterNet, gray: np.ndarray, batch: int = 16) -> PageReading:
    """يقرأ صفحةً واحدة (رماديٌّ uint8) ويُرجع أسطرَها وثقتَها."""
    out = PageReading()
    ink = deskew(ink_of(gray))
    bands = line_bands(ink)
    if len(bands) < _MIN_LINES_FOR_SCALE:
        out.warning_ar = "ما وجدتُ في الصفحة أسطراً أقرؤها — فارغةٌ أو صورةٌ لا كلام فيها."
        return out

    heights = np.array([b - a + 1 for a, b in bands], np.float32)
    # الخطوطُ ليست أسطراً: لا تدخل الوسيطَ ولا تُقرأ (`MIN_BAND_PX`)
    written = heights >= MIN_BAND_PX
    if not written.any():
        out.warning_ar = "ما في الصفحة إلا خطوطٌ أرقّ من حرف — ورقٌ مسطَّر أو جدولٌ بلا كتابة، أو مسحٌ بدقّةٍ منخفضة."
        return out
    wide = np.array([(ink[a : b + 1] > 0.35).any(axis=0).sum() > 0.15 * ink.shape[1] for a, b in bands])
    pool = heights[wide & written] if (wide & written).any() else heights[written]
    median = float(np.median(pool))
    scale = min(L.BAND / median, MAX_STRIP_W / max(1, ink.shape[1]))

    strips: list[tuple[int, np.ndarray]] = []
    margin = max(1, round(0.3 * median))
    for i, (a, b) in enumerate(bands):
        if not written[i]:
            continue
        crop = ink[max(0, a - margin) : min(ink.shape[0], b + margin + 1)]
        strip = L.fit_line(crop, scale)
        if strip is not None:
            strips.append((i, strip))

    order = sorted(range(len(strips)), key=lambda k: strips[k][1].shape[1])
    results: dict[int, tuple[str, float]] = {}
    for s in range(0, len(order), batch):
        group = order[s : s + batch]
        widths = np.array([strips[k][1].shape[1] for k in group])
        x = np.zeros((len(group), L.LINE_H, int(widths.max())), np.float32)
        for row, k in enumerate(group):
            x[row, :, : widths[row]] = strips[k][1]
        logits = net.forward(x, widths)
        for row, k in enumerate(group):
            t = net.steps_for(int(widths[row]))
            z = logits[row, :t] - logits[row, :t].max(axis=1, keepdims=True)
            probs = np.exp(z)
            probs /= probs.sum(axis=1, keepdims=True)
            best = probs.argmax(axis=1)
            picked = probs.max(axis=1)[best != L.BLANK]
            results[k] = (
                L.visual(L.decode_greedy(best)),  # من ترتيب الصورة إلى ترتيب القراءة
                float(picked.mean()) if picked.size else 0.0,
            )

    for k in range(len(strips)):
        text, conf = results[k]
        if text.strip():
            out.lines.append(text)
            out.confidences.append(conf)
    if not out.lines:
        out.warning_ar = "رأيتُ أسطراً لكنّي ما قرأتُ منها حرفاً."
    return out


__all__ = ["PageReading", "default_net", "ink_of", "line_bands", "read_page"]
