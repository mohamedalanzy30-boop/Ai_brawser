"""————— عينُه تقرأ الحروف: من بكسلات السطر إلى نصّه —————

`eyes.py` يُدخل الصورةَ عينَه فيقرن شكلَها **باسمها**؛ وهذا الملف يعلّمه شيئاً
آخر: أن يقرأ **حروفَ** صفحةٍ مطبوعة. شبكيةُ ٣٢×٣٢ لا تصلح لذلك (الحرفُ العربي
أدقُّ منها)، فللقراءة شبكيةٌ من نوعٍ آخر: **شريطُ سطرٍ ارتفاعُه ٣٢ بكسلاً**،
يمرّ عليه من اليمين إلى اليسار كما تمرّ عينُ قارئٍ على سطر.

——— لماذا شبكةٌ تقرأ السطرَ كلَّه لا الحرفَ وحده ———

العربيةُ المطبوعة متّصلة: لا فاصلَ بين الحروف يُقصّ عنده الحرف. وكلُّ محاولةٍ
لقصّ الحرف قبل قراءته تُخطئ عند أوّل ضيقِ نوعٍ من الخطّ. فلا يُقصّ شيء: تُقدَّم
للشبكة أعمدةُ السطر متتابعةً، فتُخرج **في كل موضعٍ** احتمالَ حرفٍ أو «لا حرف»،
ويُجمَع الناتج بقاعدة CTC (Graves 2006): تكرارٌ متتالٍ يُطوى، والفراغ يُحذَف.
والشبكة لا تُخبَر أين يقع كلُّ حرفٍ في الصورة أبداً — تُخبَر بالنصّ وحده،
فتتعلّم المحاذاةَ بنفسها. وهذا هو الفرق بين قارئٍ وبين مُطابِق قوالب.

——— وكلُّه بأيدينا ———

لا مكتبةَ تعلّمٍ هنا: الالتفافُ الزمني والانتشار الخلفي ومُحسِّن Adam وCTC بأنواعها
مشتقّةٌ ومكتوبةٌ بـnumpy وحده، كسائر ما في `brain/`. وهذا الملف يحمل التمريرَ
الأمامي نفسَه للتدريب وللقراءة على الجوال — فلا نسختين تفترقان.

——— ما يُدَّعى وما لا يُدَّعى ———

الأوزان مدرَّبةٌ **مسبقاً** على سطورٍ مولَّدةٍ من نصوص ويكيبيديا بخطوطٍ حاسوبية
(انظر `zubair/tools/letters_train.py`)؛ فهي ميراثٌ كالمفردات الموروثة، لا شيءٌ
تعلّمه من أبيه. ودقّتُها المقيسة مكتوبةٌ في صدر أداة التدريب لا هنا: رقمٌ يُكتب
حيث يُعاد قياسُه.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

# ————— الحروف —————
#
# ما يُقرأ: حروفُ العربية بأشكالها المستقلّة (أ إ آ ؤ ئ ء ى ة أصنافٌ لا زخارف)،
# وفراغٌ بين الكلمات، وأرقامٌ لاتينية، وعلاماتُ الترقيم الشائعة. وما عداه (تشكيل،
# فارسية، أرقامٌ هندية…) لا يُقرأ ولا يُدَّعى قراءتُه: يُطبَّع النصّ قبل التدريب
# فيسقط ما لا يمكن الحكم فيه، ولا يُعلَّم الشبكةُ شيئاً لم تُرَ صورتُه.

LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهويأإآؤئءىة"
DIGITS = "0123456789"
MARKS = ".،؛:؟!()-«»"
CHARS = LETTERS + " " + DIGITS + MARKS

#: الفئة ٠ هي «لا حرف» (الفراغ في CTC)، وبعدها الحروف بترتيب `CHARS`
BLANK = 0
CLASSES = len(CHARS) + 1
_INDEX = {ch: i + 1 for i, ch in enumerate(CHARS)}

_DIACRITICS = {chr(c) for c in (*range(0x064B, 0x0653), 0x0670, 0x0640)}
_BIDI_MARKS = {chr(0x200F), chr(0x200E)}
_FOLD = {
    "ک": "ك",
    "ی": "ي",
    "ې": "ي",
    "ھ": "ه",
    "ﻻ": "لا",
}
_INDIC = {ord(a): str(i) for i, a in enumerate("٠١٢٣٤٥٦٧٨٩")}


def clean(text: str) -> str | None:
    """يُطبّع سطراً إلى ما يُقرأ، أو `None` إن حمل ما لا يُقرأ.

    ولا يُصلَح ما لا يُقرأ بحذفه صامتاً: سطرٌ فيه لاتينيةٌ أو رمزٌ غريب يسقط كلُّه،
    كي لا تُقرَن صورةُ حرفٍ بنصٍّ ليس فيه.
    """
    text = text.translate(_INDIC)
    out: list[str] = []
    for ch in text:
        if ch in _DIACRITICS:
            continue
        ch = _FOLD.get(ch, ch)
        if ch in _BIDI_MARKS:
            continue
        if ch.isspace():
            ch = " "
        if ch and ch not in _INDEX:
            return None
        out.append(ch)
    line = "".join(out).strip()
    while "  " in line:
        line = line.replace("  ", " ")
    return line or None


def encode(text: str) -> list[int]:
    return [_INDEX[ch] for ch in text]


# ————— ترتيبُ الكتابة وترتيبُ الصورة —————
#
# النصُّ العربي يُخزَّن **بترتيب القراءة** (أوّلُ حرفٍ هو الأيمنُ على الورق)، والشبكةُ تمسح
# الصورةَ من اليسار إلى اليمين. وCTC يشترط أن يوافق ترتيبُ المسح ترتيبَ التسمية (محاذاةٌ
# رتيبة) — فمن سمّاها بترتيب القراءة عكس ما تراه الشبكة، فلا تنجح المحاذاةُ أبداً وتلجأ
# الشبكةُ إلى حفظ الأسطر: قِيس ذلك (خسارةٌ ٠٫٠٠٩ على ٦٤ سطراً، وCER التحقّق ٠٫٧٧ على ٣٠
# ألفاً، وهضبةٌ عند ٢٫٩ في ثلاثة معماريّات) وأُهدرت به ساعات.
#
# فالتسميةُ **بترتيب الصورة**: تُقلَب السلسلة كلُّها، ثم تُعاد الأرقامُ (وما يصلها بنقطةٍ أو
# نقطتين رأسيّتين، كـ«3.5» و«10:30») إلى ترتيبها لأنها تُكتب من اليسار إلى اليمين حتى
# داخل النصّ العربي، ثم تُبدَّل الأقواسُ المتناظرة لأنّ ما يُرسَم في الصورة هو شكلُها
# المعكوس. والعمليةُ **عودية** (تطبيقُها مرّتين يُرجع الأصل)، فهي نفسُها للذهاب والإياب.

_MIRROR = str.maketrans("()«»", ")(»«")
_NUMBER = re.compile(r"[0-9]+(?:[.:][0-9]+)*")


def visual(text: str) -> str:
    """نصٌّ بترتيب القراءة ← نصٌّ بترتيب الصورة، والعكس (عوديّة)."""
    return _NUMBER.sub(lambda m: m.group()[::-1], text[::-1]).translate(_MIRROR)


def decode_greedy(classes: np.ndarray) -> str:
    """أوضحُ فكٍّ لـCTC: أرجحُ حرفٍ في كل موضع، ثم يُطوى المكرَّر ويُحذَف الفراغ."""
    out: list[str] = []
    previous = BLANK
    for c in classes.tolist():
        if c != previous and c != BLANK:
            out.append(CHARS[c - 1])
        previous = c
    return "".join(out)


# ————— شريطُ السطر —————
#
# ارتفاعٌ ثابتٌ ٣٢، وعرضٌ يتبع النصّ. والحجمُ يُضبَط بمقياسٍ واحدٍ للصفحة كلِّها
# (وسيطُ ارتفاع أسطرها ← ٢٤ بكسلاً) لا بمقياسٍ لكل سطر: سطرٌ بلا نقاطٍ ولا
# ذيولٍ أقصرُ من جاره، ولو ضُبط كلٌّ على حدة لكبّرتْه الواجهةُ فتشوّهت نسبتُه.

LINE_H = 32
BAND = 24.0
_PAD_COLS = 3


def area_resize(img: np.ndarray, h: int, w: int) -> np.ndarray:
    """تصغيرٌ بمتوسّط المساحة — كما تفعل العينُ حين يبتعد الورق.

    وهو تحويلٌ خطّيٌّ فاصلٌ (صفوفٌ ثم أعمدة)، تُبنى مصفوفتاه من تداخل الخلايا
    الجديدة بالقديمة، فيصحّ للتكبير والتصغير معاً بلا حالاتٍ خاصّة.
    """

    def weights(new: int, old: int) -> np.ndarray:
        edges = np.linspace(0.0, old, new + 1)
        lo, hi = edges[:-1, None], edges[1:, None]
        cells = np.arange(old, dtype=np.float64)[None, :]
        overlap = np.clip(np.minimum(hi, cells + 1) - np.maximum(lo, cells), 0.0, None)
        return (overlap / overlap.sum(axis=1, keepdims=True)).astype(np.float32)

    src = img.astype(np.float32, copy=False)
    if src.shape[0] != h:
        src = weights(h, src.shape[0]) @ src
    if src.shape[1] != w:
        src = src @ weights(w, src.shape[1]).T
    return src


def fit_line(ink: np.ndarray, scale: float) -> np.ndarray | None:
    """يحوّل سطراً (حبرٌ=١، ورقٌ=٠) إلى شريطٍ ارتفاعُه ٣٢ — أو `None` إن خلا من حبر.

    يُصغَّر بمقياس الصفحة، ثم يُقصّ الفراغ عن جوانبه، ويوضَع وسطُ حبره في وسط
    الشريط. وما زاد عن الشريط ارتفاعاً يُصغَّر إليه بدل أن يُقصّ: قصُّ نصف حرفٍ
    يُعلّم الشبكةَ حرفاً لم يكن.
    """
    h, w = ink.shape
    nh, nw = max(1, round(h * scale)), max(1, round(w * scale))
    small = area_resize(ink, nh, nw)
    rows = np.flatnonzero(small.max(axis=1) > 0.2)
    cols = np.flatnonzero(small.max(axis=0) > 0.2)
    if rows.size == 0 or cols.size == 0:
        return None
    band = small[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    if band.shape[0] > LINE_H - 2:
        ratio = (LINE_H - 2) / band.shape[0]
        band = area_resize(band, LINE_H - 2, max(1, round(band.shape[1] * ratio)))
    canvas = np.zeros((LINE_H, band.shape[1] + 2 * _PAD_COLS), np.float32)
    top = (LINE_H - band.shape[0]) // 2
    canvas[top : top + band.shape[0], _PAD_COLS : _PAD_COLS + band.shape[1]] = band
    return canvas


# ————— الشبكة —————
#
# التفافان ثنائيّا البعد (٣×٣، مع تجميعٍ أقصى) ثم ثلاثُ طبقاتٍ التفافيةٍ **زمنيةٍ** بفجواتٍ
# متّسعة (١، ٢، ٤) وصلاتٍ متبقّية.
#
# والالتفافُ الأوّل هو ما يجعل الشبكةَ تتعلّم في زمنٍ معقول: أوزانُه **مشتركةٌ في
# الاتجاهين**، فما تعلّمتْه عن انحناءة الباء في موضعٍ تعرفه في كلّ موضعٍ وارتفاع.
# وكانت الطبقةُ الأولى متّصلةً كاملةً على ارتفاع السطر (٣٢×٨ بكسلاً) بلا مشاركة،
# فعليها أن تتعلّم كلَّ حرفٍ مرّةً لكل ارتفاعٍ ممكن — وقد ثبتت الخسارةُ عندها قرب ٣٫٠
# لكل حرف (تنبّؤٌ بتوزيع الحروف دون النظر إلى الصورة) أكثر من ١٠٠٠ خطوة، مع أنّها
# حفظت ٦٤ سطراً في ٤٠٠. فالعلّةُ كانت في كفاءة العيّنة لا في القدرة.
#
# ثم كلُّ موضعٍ أفقيٍّ يرى ٤×٤ فأكثر بكسلاً، وبالطبقات الزمنية نحو ستّة حروفٍ حوله:
# ما يكفي ليعرف الحرفَ من جيرانه (شكلُ الباء في أوّل الكلمة غيرُه في آخرها). ولا
# ذاكرةَ متكرّرة: الانتشارُ الخلفيّ كلُّه مصفوفاتٌ مكدّسة تُحسَب دفعةً واحدة.

STRIDE = 2  # التجميعُ الأفقيّ الكلّي: موضعٌ في المخرج لكل عمودين من الصورة
CHANNELS1 = 8
CHANNELS2 = 16
FEATURES = (LINE_H // 4) * CHANNELS2  # ارتفاعٌ بعد التجميع × قنوات = ١٢٨
WIDTH = 128
TAPS = 5
DILATIONS = (1, 2, 4)


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0)


# تطبيعُ الطبقة (Ba 2016): كلُّ موضعٍ يُطبَّع عبر قنواته إلى متوسّطٍ صفرٍ وتباينٍ واحد ثم
# يُقاس ويُزاح بمتعلَّمَين. يُسرّع التعلّمَ في الطبقات الزمنية.
_EPS = 1e-5


def _ln_forward(x: np.ndarray, gain: np.ndarray, bias: np.ndarray) -> tuple[np.ndarray, tuple]:
    mean = x.mean(axis=-1, keepdims=True)
    inv = 1.0 / np.sqrt(x.var(axis=-1, keepdims=True) + _EPS)
    normal = (x - mean) * inv
    return normal * gain + bias, (normal, inv)


def _ln_backward(dy: np.ndarray, cache: tuple, gain: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    normal, inv = cache
    d_normal = dy * gain
    dx = inv * (
        d_normal
        - d_normal.mean(axis=-1, keepdims=True)
        - normal * (d_normal * normal).mean(axis=-1, keepdims=True)
    )
    return dx, (dy * normal).sum(axis=(0, 1)), dy.sum(axis=(0, 1))


# ——— الالتفاف ثنائيّ البعد: تخطيطُ القنوات في الآخر (دفعة، ارتفاع، عرض، قناة) ———


def _im2col(x: np.ndarray) -> np.ndarray:
    """كلُّ بكسلٍ وجيرانُه الثمانية صفّاً واحداً: (دفعة×ارتفاع×عرض، قناة×٩)."""
    b, h, w, c = x.shape
    padded = np.pad(x, ((0, 0), (1, 1), (1, 1), (0, 0)))
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(1, 2))
    return np.ascontiguousarray(windows).reshape(b * h * w, c * 9)


def _col2im(dcols: np.ndarray, shape: tuple[int, int, int, int]) -> np.ndarray:
    """عكسُ `_im2col`: يجمع تدرّجَ كلِّ نافذةٍ في مواضع بكسلاتها."""
    b, h, w, c = shape
    d = dcols.reshape(b, h, w, c, 3, 3)
    out = np.zeros((b, h + 2, w + 2, c), dcols.dtype)
    for dy in range(3):
        for dx in range(3):
            out[:, dy : dy + h, dx : dx + w, :] += d[:, :, :, :, dy, dx]
    return out[:, 1:-1, 1:-1, :]


def _pool(x: np.ndarray, ph: int, pw: int) -> tuple[np.ndarray, np.ndarray]:
    """تجميعٌ أقصى؛ ويُرجع أوزانَ التدرّج (يتقاسمه المتعادلون بالتساوي)."""
    b, h, w, c = x.shape
    blocks = x.reshape(b, h // ph, ph, w // pw, pw, c)
    top = blocks.max(axis=(2, 4), keepdims=True)
    hit = blocks == top
    weights = hit / hit.sum(axis=(2, 4), keepdims=True)
    return top.reshape(b, h // ph, w // pw, c), weights


def _unpool(dy: np.ndarray, weights: np.ndarray, shape: tuple[int, int, int, int]) -> np.ndarray:
    b, h, w, c = shape
    _, hp, _, wp, _, _ = weights.shape
    return (dy.reshape(b, hp, 1, wp, 1, c) * weights).reshape(b, h, w, c)


@dataclass(slots=True)
class _Block:
    cols: np.ndarray
    ln: tuple
    normed: np.ndarray


@dataclass(slots=True)
class _Cache:
    cols_c1: np.ndarray
    z1: np.ndarray
    pool1: np.ndarray
    mask_px: np.ndarray
    p1: np.ndarray
    cols_c2: np.ndarray
    z2: np.ndarray
    pool2: np.ndarray
    feats: np.ndarray
    ln1: tuple
    normed1: np.ndarray
    mask: np.ndarray
    blocks: list[_Block]
    top: np.ndarray


class LetterNet:
    """شبكةُ قراءة السطر: (دفعة، ٣٢، عرض) ← (دفعة، مواضع، فئات)."""

    def __init__(self, seed: int = 7) -> None:
        rng = np.random.default_rng(seed)

        def he(rows: int, cols: int) -> np.ndarray:
            return (rng.standard_normal((rows, cols)) * np.sqrt(2.0 / rows)).astype(np.float32)

        self.params: dict[str, np.ndarray] = {
            "K1": he(9, CHANNELS1),
            "c1": np.zeros(CHANNELS1, np.float32),
            "K2": he(CHANNELS1 * 9, CHANNELS2),
            "c2": np.zeros(CHANNELS2, np.float32),
            "W1": he(FEATURES, WIDTH),
            "b1": np.zeros(WIDTH, np.float32),
            "g1": np.ones(WIDTH, np.float32),
            "e1": np.zeros(WIDTH, np.float32),
            "Wo": (rng.standard_normal((WIDTH, CLASSES)) * 0.05).astype(np.float32),
            "bo": np.zeros(CLASSES, np.float32),
        }
        for i in range(len(DILATIONS)):
            self.params[f"W{i + 2}"] = he(TAPS * WIDTH, WIDTH) * 0.5
            self.params[f"b{i + 2}"] = np.zeros(WIDTH, np.float32)
            self.params[f"g{i + 2}"] = np.ones(WIDTH, np.float32)
            self.params[f"e{i + 2}"] = np.zeros(WIDTH, np.float32)
        self._cache: _Cache | None = None

    # ——— أطوال ———

    @staticmethod
    def steps_for(width: int) -> int:
        """عددُ مواضع المخرج لسطرٍ عرضُه `width` بكسلاً."""
        return -(-width // STRIDE)

    # ——— التمرير الأمامي ———

    def forward(self, x: np.ndarray, widths: np.ndarray | None = None) -> np.ndarray:
        """`x`: (دفعة، ٣٢، عرض) حبرٌ في [٠،١]. و`widths` عرضُ كل سطرٍ الحقيقي.

        سطورُ الدفعة تُحشى بالفراغ إلى أعرضها؛ وما بعد نهاية السطر يُصفَّر بعد
        كل طبقة، فلا يتسرّب من حشوٍ إلى نصٍّ. والقراءةُ بسطرٍ واحدٍ لا تحتاج قناعاً.
        """
        p = self.params
        b, _, w = x.shape
        t = self.steps_for(w)
        even = t * STRIDE
        image = np.pad(x, ((0, 0), (0, 0), (0, even - w)))[..., None]

        if widths is None:
            mask = np.ones((b, t, 1), np.float32)
            mask_px = np.ones((b, 1, even, 1), np.float32)
        else:
            valid = np.array([self.steps_for(int(v)) for v in widths])
            mask = (np.arange(t)[None, :] < valid[:, None]).astype(np.float32)[:, :, None]
            mask_px = (np.arange(even)[None, :] < np.asarray(widths)[:, None]).astype(np.float32)
            mask_px = mask_px[:, None, :, None]
        mask_half = mask[:, None, :, :]

        cols_c1 = _im2col(image)
        z1 = (cols_c1 @ p["K1"] + p["c1"]).reshape(b, LINE_H, even, CHANNELS1)
        a1 = _relu(z1) * mask_px
        p1, pool1 = _pool(a1, 2, 2)  # (دفعة، ١٦، مواضع، ٨)
        cols_c2 = _im2col(p1)
        z2 = (cols_c2 @ p["K2"] + p["c2"]).reshape(b, LINE_H // 2, t, CHANNELS2)
        a2 = _relu(z2) * mask_half
        p2, pool2 = _pool(a2, 2, 1)  # (دفعة، ٨، مواضع، ١٦)
        feats = np.ascontiguousarray(p2.transpose(0, 2, 1, 3)).reshape(b, t, FEATURES)

        normed1, ln1 = _ln_forward(feats @ p["W1"] + p["b1"], p["g1"], p["e1"])
        h = _relu(normed1) * mask
        blocks: list[_Block] = []
        for i, d in enumerate(DILATIONS):
            cols = _unfold(h, d)
            normed, ln = _ln_forward(cols @ p[f"W{i + 2}"] + p[f"b{i + 2}"], p[f"g{i + 2}"], p[f"e{i + 2}"])
            blocks.append(_Block(cols, ln, normed))
            h = (_relu(normed) + h) * mask
        logits = h @ p["Wo"] + p["bo"]
        self._cache = _Cache(
            cols_c1, z1, pool1, mask_px, p1, cols_c2, z2, pool2, feats, ln1, normed1, mask, blocks, h
        )
        return logits

    # ——— التمرير الخلفي ———

    def backward(self, dlogits: np.ndarray) -> dict[str, np.ndarray]:
        c = self._cache
        assert c is not None, "backward بلا forward"
        p = self.params
        g: dict[str, np.ndarray] = {}
        b, t = dlogits.shape[:2]

        g["Wo"] = c.top.reshape(-1, WIDTH).T @ dlogits.reshape(-1, CLASSES)
        g["bo"] = dlogits.sum(axis=(0, 1))
        dh = (dlogits @ p["Wo"].T) * c.mask

        for i in reversed(range(len(DILATIONS))):
            d = DILATIONS[i]
            blk = c.blocks[i]
            dout = dh
            dnormed = dout * (blk.normed > 0) * c.mask
            dpre, g[f"g{i + 2}"], g[f"e{i + 2}"] = _ln_backward(dnormed, blk.ln, p[f"g{i + 2}"])
            dpre = dpre * c.mask
            g[f"W{i + 2}"] = blk.cols.reshape(-1, TAPS * WIDTH).T @ dpre.reshape(-1, WIDTH)
            g[f"b{i + 2}"] = dpre.sum(axis=(0, 1))
            dcols = dpre @ p[f"W{i + 2}"].T
            dh = (dout + _fold(dcols, d, t)) * c.mask

        dnormed1 = dh * (c.normed1 > 0) * c.mask
        da1, g["g1"], g["e1"] = _ln_backward(dnormed1, c.ln1, p["g1"])
        da1 = da1 * c.mask
        g["W1"] = c.feats.reshape(-1, FEATURES).T @ da1.reshape(-1, WIDTH)
        g["b1"] = da1.sum(axis=(0, 1))

        dfeats = (da1 @ p["W1"].T).reshape(b, t, LINE_H // 4, CHANNELS2).transpose(0, 2, 1, 3)
        da2 = _unpool(dfeats, c.pool2, (b, LINE_H // 2, t, CHANNELS2))
        dz2 = da2 * (c.z2 > 0) * c.mask[:, None, :, :]
        flat2 = dz2.reshape(-1, CHANNELS2)
        g["K2"] = c.cols_c2.T @ flat2
        g["c2"] = flat2.sum(axis=0)
        dp1 = _col2im(flat2 @ p["K2"].T, c.p1.shape)

        da1c = _unpool(dp1, c.pool1, c.z1.shape)
        dz1 = da1c * (c.z1 > 0) * c.mask_px
        flat1 = dz1.reshape(-1, CHANNELS1)
        g["K1"] = c.cols_c1.T @ flat1
        g["c1"] = flat1.sum(axis=0)
        return g

    # ——— حفظٌ وقراءة ———

    def save(self, path: Path, meta: dict[str, Any] | None = None) -> None:
        extras = {f"meta_{k}": np.asarray(v) for k, v in (meta or {}).items()}
        np.savez_compressed(path, **self.params, **extras)

    @classmethod
    def load(cls, path: Path) -> LetterNet:
        net = cls()
        with np.load(path) as z:
            for name in net.params:
                net.params[name] = z[name].astype(np.float32)
        return net
    # (والقراءةُ نفسُها في `scan.read_page`: دفعاتٌ من الأسطر — كانت هنا نسخةٌ لسطرٍ واحد لا يناديها أحد، حُذفت 2026-10-13)


def _unfold(h: np.ndarray, dilation: int) -> np.ndarray:
    """يكدّس `TAPS` نسخٍ مزاحةٍ من (دفعة، مواضع، قناة) ← (دفعة، مواضع، TAPS×قناة)."""
    t = h.shape[1]
    reach = (TAPS // 2) * dilation
    hp = np.pad(h, ((0, 0), (reach, reach), (0, 0)))
    return np.concatenate([hp[:, i * dilation : i * dilation + t] for i in range(TAPS)], axis=2)


def _fold(dcols: np.ndarray, dilation: int, t: int) -> np.ndarray:
    """عكسُ `_unfold`: يجمع تدرّجَ كل نسخةٍ مزاحةٍ في موضعها الأصلي."""
    b = dcols.shape[0]
    reach = (TAPS // 2) * dilation
    out = np.zeros((b, t + 2 * reach, WIDTH), dcols.dtype)
    for i in range(TAPS):
        out[:, i * dilation : i * dilation + t] += dcols[:, :, i * WIDTH : (i + 1) * WIDTH]
    return out[:, reach : reach + t]


# ————— CTC —————

_NEG = np.float32(-1e30)


def _logsumexp3(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    return np.logaddexp(np.logaddexp(a, b), c)


def ctc_loss_grad(
    logits: np.ndarray, steps: np.ndarray, labels: list[list[int]]
) -> tuple[float, np.ndarray, int]:
    """خسارةُ CTC وتدرّجُها بالنسبة للمخرجات — الأمامُ والخلفُ في فضاء اللوغاريتم.

    تُرجع: (مجموعُ خسارة الدفعة، التدرّج، عددُ الحروف)، والقسمةُ على عدد الحروف
    يتولّاها المدرِّب — فيصير حجمُ الخطوة مستقلّاً عن طول السطور.
    """
    b, t, c = logits.shape
    z = logits - logits.max(axis=2, keepdims=True)
    logp = z - np.log(np.exp(z).sum(axis=2, keepdims=True))

    lens = np.array([len(x) for x in labels])
    s_max = 2 * int(lens.max()) + 1
    ext = np.zeros((b, s_max), np.int64)
    for i, lab in enumerate(labels):
        ext[i, 1 : 2 * len(lab) : 2] = lab
    s_len = 2 * lens + 1
    valid = np.arange(s_max)[None, :] < s_len[:, None]

    skip = np.zeros((b, s_max), bool)
    skip[:, 2:] = (ext[:, 2:] != BLANK) & (ext[:, 2:] != ext[:, :-2])

    emit = np.take_along_axis(logp, ext[:, None, :].repeat(t, axis=1), axis=2)
    emit = np.where(valid[:, None, :], emit, _NEG)

    def shift(a: np.ndarray, k: int) -> np.ndarray:
        out = np.full_like(a, _NEG)
        out[:, k:] = a[:, :-k]
        return out

    alpha = np.full((t, b, s_max), _NEG, np.float32)
    alpha[0, :, 0] = emit[:, 0, 0]
    alpha[0, :, 1] = np.where(s_len > 1, emit[:, 0, 1], _NEG)
    for i in range(1, t):
        prev = alpha[i - 1]
        s2 = np.where(skip, shift(prev, 2), _NEG)
        alpha[i] = _logsumexp3(prev, shift(prev, 1), s2) + emit[:, i, :]
        alpha[i] = np.maximum(alpha[i], _NEG)

    beta = np.full((t, b, s_max), _NEG, np.float32)
    last = steps - 1
    ar = np.arange(b)
    beta[last, ar, s_len - 1] = emit[ar, last, s_len - 1]
    beta[last, ar, np.maximum(s_len - 2, 0)] = np.where(
        s_len > 1, emit[ar, last, np.maximum(s_len - 2, 0)], _NEG
    )

    def shift_left(a: np.ndarray, k: int) -> np.ndarray:
        out = np.full_like(a, _NEG)
        out[:, :-k] = a[:, k:]
        return out

    skip_next = np.zeros((b, s_max), bool)
    skip_next[:, :-2] = skip[:, 2:]
    for i in range(t - 2, -1, -1):
        nxt = beta[i + 1] + 0.0
        # الحالاتُ التي يقع عندها آخرُ خطوةٍ صحيحة تُثبَّت ولا يُطغى عليها
        # ما بعد نهاية السطر (وهو −∞ أصلاً، إذ لا يُكتب فيه شيء).
        s2 = np.where(skip_next, shift_left(nxt, 2), _NEG)
        cand = _logsumexp3(nxt, shift_left(nxt, 1), s2) + emit[:, i, :]
        live = (i < last)[:, None]
        beta[i] = np.where(live, np.maximum(cand, _NEG), beta[i])

    end = np.logaddexp(
        alpha[last, ar, s_len - 1],
        np.where(s_len > 1, alpha[last, ar, np.maximum(s_len - 2, 0)], _NEG),
    )
    gamma = (alpha + beta - emit.transpose(1, 0, 2)) - end[None, :, None]
    gamma = np.where(np.isfinite(gamma) & (gamma > -1e20), gamma, _NEG)
    occupancy = np.exp(gamma).transpose(1, 0, 2)  # (ب، ز، حالة)

    onehot = np.zeros((b, s_max, c), np.float32)
    np.put_along_axis(onehot, ext[:, :, None], np.where(valid, 1.0, 0.0)[:, :, None], axis=2)
    posterior = np.einsum("bts,bsc->btc", occupancy.astype(np.float32), onehot)

    probs = np.exp(logp)
    grad = probs - posterior
    in_range = (np.arange(t)[None, :] < steps[:, None])[:, :, None]
    grad = np.where(in_range, grad, 0.0).astype(np.float32)
    return float(-end.sum()), grad, int(lens.sum())


__all__ = [
    "BAND",
    "BLANK",
    "CHARS",
    "CLASSES",
    "LINE_H",
    "LetterNet",
    "area_resize",
    "clean",
    "ctc_loss_grad",
    "decode_greedy",
    "encode",
    "fit_line",
]
