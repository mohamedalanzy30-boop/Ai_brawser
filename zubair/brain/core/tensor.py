"""————— الرياضيات العارية —————

كل ما يحتاجه دماغ زبير من حساب مبني هنا بيدنا: لا PyTorch ولا TensorFlow ولا
أي مكتبة تعلّم آلي. numpy هنا ليست مكتبة تعلّم: هي مصفوفة float32 وحدها — نظير
`Float32Array` بعينه — وكلُّ طبقةٍ وكلُّ انتشارٍ خلفي مكتوبٌ في هذا المشروع.

والحساب كلّه على float32 لا float64: لأن الحالة تُحفَظ بهذه الدقّة، ولأن
الدماغ كان يعمل على جوال فبقيت أبعادُه صغيرةً بقصد.
"""

from __future__ import annotations

import base64
import math
from typing import Literal

import numpy as np

# متّجهٌ من float32 — نظير Float32Array
type Vec = np.ndarray
# مصفوفة مسطّحة بترتيب الصفوف: (rows × cols)
type Mat = np.ndarray

Activation = Literal["none", "tanh", "sigmoid", "relu"]

_U32 = 0xFFFFFFFF


def vec(n: int) -> Vec:
    """متّجهٌ صفريٌّ بطول n."""
    return np.zeros(max(0, int(n)), dtype=np.float32)


class Rng:
    """مُولّد أعداد عشوائية ببذرة ثابتة (xorshift128).

    نحتاج ثباتاً لا عشوائية حقيقية: دماغ يبدأ من نفس البذرة يمكن اختباره، ولو
    استعملنا `random` العام صار كل تشغيل نتيجة مختلفة ولا يُثبَت شيء.

    والحساب هنا على أنماط بتّات ٣٢ بت بعينها كما في المحرّك الأصلي — لأن دماغاً
    مُرحَّلاً يجب أن يبدأ من حيث بدأ الأول، لا من عشوائيةٍ أخرى تشبهه.
    """

    __slots__ = ("_s0", "_s1", "_s2", "_s3")

    def __init__(self, seed: int = 0x5EED1234) -> None:
        seed &= _U32
        # نشر البذرة على أربع كلمات، وإلا بدأت الأولى بأنماط ضعيفة
        self._s0 = (seed | 1) & _U32
        self._s1 = ((seed ^ 0x9E3779B9) | 1) & _U32
        self._s2 = ((seed ^ 0x85EBCA6B) | 1) & _U32
        self._s3 = ((seed ^ 0xC2B2AE35) | 1) & _U32
        for _ in range(12):
            self.next()

    def next(self) -> float:
        t = self._s3
        s = self._s0
        self._s3 = self._s2
        self._s2 = self._s1
        self._s1 = s
        t ^= (t << 11) & _U32
        t ^= t >> 8
        self._s0 = (t ^ s ^ (s >> 19)) & _U32
        return self._s0 / 0x100000000

    def uniform(self, lo: float, hi: float) -> float:
        return lo + (hi - lo) * self.next()

    def gauss(self) -> float:
        """توزيع طبيعي بطريقة Box–Muller — لتهيئة الأوزان."""
        u = self.next()
        if u < 1e-12:
            u = 1e-12  # اللوغاريتم لا يقبل الصفر
        return math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * self.next())

    def int(self, max_exclusive: int) -> int:
        return min(max_exclusive - 1, int(self.next() * max_exclusive))


# ————— جبر خطّي —————


def matvec(out: Vec, x: Vec, w: Mat, in_dim: int, out_dim: int) -> Vec:
    """y = x · W حيث W شكلها (in_dim × out_dim) مسطّحةً بترتيب الصفوف."""
    np.matmul(x[:in_dim], w[: in_dim * out_dim].reshape(in_dim, out_dim), out=out[:out_dim])
    return out


def matvec_transposed(out: Vec, dy: Vec, w: Mat, in_dim: int, out_dim: int) -> Vec:
    """الخطأ راجعاً إلى المدخل: dx = dy · Wᵀ — نصف الانتشار الخلفي."""
    np.matmul(w[: in_dim * out_dim].reshape(in_dim, out_dim), dy[:out_dim], out=out[:in_dim])
    return out


def scale_into(target: Vec, k: float) -> Vec:
    target *= np.float32(k)
    return target



def norm(a: Vec) -> float:
    return float(math.sqrt(max(0.0, float(np.dot(a, a)))))


def cosine(a: Vec, b: Vec) -> float:
    """تشابه جيبي — مقياس القرب بين معنى وآخر في ذاكرة زبير."""
    na = norm(a)
    nb = norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b)) / (na * nb)


def normalized(a: Vec) -> Vec:
    n = norm(a)
    if n == 0:
        return a.copy()
    return scale_into(a.copy(), 1 / n)


def clamp(x: float, lo: float, hi: float) -> float:
    """قصر قيمة في مجال، مع حراسة من NaN.

    والحراسة ليست زيادة احتياط: كل مقارنة مع NaN تعطي False، فتنزلق القيمة من
    الشرطين معاً وتُعاد كما هي. دالةٌ اسمها clamp تُخرج NaN تُبطل غرضها وتُسلّم
    العطب إلى كل من بعدها.
    """
    if not math.isfinite(x):
        return hi if x == math.inf else lo
    # وبعد الحراسة صارت x منتهيةً يقيناً، فـmin/max آمنتان هنا ولا تسرّبان NaN
    return max(lo, min(x, hi))


# ————— دوال التنشيط —————


def tanh_into(v: Vec) -> Vec:
    np.tanh(v, out=v)
    return v


def d_tanh_from_output(y: Vec, dy: Vec) -> Vec:
    """مشتق tanh من خرجه: ١ − y². أرخص من إعادة الحساب من المدخل."""
    dy *= np.float32(1) - y * y
    return dy


def sigmoid_into(v: Vec) -> Vec:
    # تفريع يمنع طغيان exp عند القيم الكبيرة سلباً
    pos = v >= 0
    v[pos] = 1 / (1 + np.exp(-v[pos]))
    e = np.exp(v[~pos])
    v[~pos] = e / (1 + e)
    return v


def d_sigmoid_from_output(y: Vec, dy: Vec) -> Vec:
    dy *= y * (np.float32(1) - y)
    return dy


def relu_into(v: Vec) -> Vec:
    np.maximum(v, np.float32(0), out=v)
    return v


def d_relu_from_output(y: Vec, dy: Vec) -> Vec:
    dy[y <= 0] = 0
    return dy


def softmax(v: Vec, temperature: float = 1.0) -> Vec:
    """softmax بحرارة: العالية تجعل زبير يجرّب، والمنخفضة تجعله يلتزم بما يعرف."""
    t = max(temperature, 1e-6)
    if v.size == 0:
        return vec(0)
    scaled = v.astype(np.float32) / np.float32(t)
    # الطرح من القمة قبل exp يمنع الطغيان — بلا هذا يظهر NaN في المنطقيات الكبيرة
    out = np.exp(scaled - scaled.max(), dtype=np.float32)
    total = float(out.sum())
    if total == 0:
        out.fill(1 / max(1, v.size))
        return out
    out /= np.float32(total)
    return out


def argmax(v) -> int:
    if len(v) == 0:
        return 0
    return int(np.argmax(np.asarray(v, dtype=np.float32)))


def sample_categorical(probs: Vec, rng: Rng) -> int:
    """اختيار موزون بالاحتمالات — قلب الاستكشاف في العُقد القاعدية."""
    threshold = rng.next()
    cumulative = 0.0
    for i in range(probs.size):
        cumulative += float(probs[i])
        if threshold <= cumulative:
            return i
    return probs.size - 1


def normalized_entropy(probs: Vec) -> float:
    """إنتروبيا شانون مقسومة على أقصاها: صفر يقين تام، وواحد جهل تام.

    زبير يستخدمها ليعرف أنه لا يعرف — وهي شرط السؤال.
    """
    if probs.size <= 1:
        return 0.0
    p = probs[probs > 1e-9].astype(np.float64)
    if p.size == 0:
        return 0.0
    h = float(-(p * np.log(p)).sum())
    return clamp(h / math.log(probs.size), 0, 1)


# ————— ضغطُ المتّجهات للحفظ —————
#
# أوزانُ الدماغ ومتّجهاته أرقامٌ ثنائية، وكانت تُكتب نصّاً عشرياً كامل الدقّة:
# كلُّ عدد يشغل نحو عشرين حرفاً وهو في الذاكرة أربعة بايتات. والتطبيق يحفظ بعد
# كل درس — فحجمُ الملف كلفةٌ تُدفع في كل جملة، لا مرّةً عند الإغلاق.
#
# فتُكتب البايتات كما هي بترميز base64. ولا خسارة في الدقّة: المصدر float32
# والمكتوب float32 بعينه.


def pack_vec(values) -> str:
    """يكتب متّجهاً بايتاتٍ مضغوطة."""
    floats = np.asarray(values, dtype="<f4")
    return base64.b64encode(floats.tobytes()).decode("ascii")


def unpack_vec(packed: object, length: int) -> Vec:
    """ويقرؤها. ويُرجِع متّجهاً بالطول المطلوب مهما كان المكتوب معطوباً."""
    out = vec(length)
    if not isinstance(packed, str) or not packed:
        return out
    try:
        raw = base64.b64decode(packed, validate=True)
        floats = np.frombuffer(raw[: len(raw) - len(raw) % 4], dtype="<f4")
        n = min(out.size, floats.size)
        out[:n] = floats[:n]
    except Exception:
        pass
    return out


def read_vec(saved: object, length: int) -> Vec:
    """ويقبل الصورتين: المضغوطة، ومصفوفةَ الأرقام في الأدمغة المحفوظة قبل الضغط."""
    if isinstance(saved, (list, tuple)):
        out = vec(length)
        for i in range(min(out.size, len(saved))):
            v = saved[i]
            out[i] = v if isinstance(v, (int, float)) and math.isfinite(v) else 0
        return out
    return unpack_vec(saved, length)


def checked_vec(saved: object, length: int) -> Vec | None:
    """يقرأ متّجهاً محفوظاً **ويتحقّق منه**: الطول صحيح وكلُّ قيمةٍ منتهية.

    والتحقّق لازمٌ لا احتراس: وزنٌ واحد NaN في بوابة المهاد يُغلقها على كل كلمة
    إلى الأبد. والفحص **بعد** الفكّ لا قبله — لأن الحارس الذي يقرأ الصورة
    القديمة يصير مانعاً حين تتغيّر الصورة.
    """
    size = max(0, int(length))
    if isinstance(saved, (list, tuple)):
        if len(saved) != size:
            return None
        out = vec(size)
        for i in range(size):
            v = saved[i]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                return None
            out[i] = v
        return out
    if not isinstance(saved, str) or not saved:
        return None
    # وفكٌّ صارم لا متساهل: نصٌّ ليس base64 يجب أن يُردّ لا أن يصير متّجهاً
    # صفرياً يبدو سليماً.
    try:
        raw = base64.b64decode(saved, validate=True)
    except Exception:
        return None
    if len(raw) != size * 4:
        return None
    floats = np.frombuffer(raw, dtype="<f4")
    if not bool(np.isfinite(floats).all()):
        return None
    return floats.astype(np.float32, copy=True)


__all__ = [
    "Activation",
    "Mat",
    "Rng",
    "Vec",
    "argmax",
    "checked_vec",
    "clamp",
    "cosine",
    "d_relu_from_output",
    "d_sigmoid_from_output",
    "d_tanh_from_output",
    "matvec",
    "matvec_transposed",
    "norm",
    "normalized",
    "normalized_entropy",
    "pack_vec",
    "read_vec",
    "relu_into",
    "sample_categorical",
    "scale_into",
    "sigmoid_into",
    "softmax",
    "tanh_into",
    "unpack_vec",
    "vec",
]
