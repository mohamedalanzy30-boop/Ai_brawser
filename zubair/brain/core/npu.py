"""————— العتاد: أين يفكّر زبير فعلاً —————

طُلب أن يعمل دماغه على المعالج العصبي في S25 Ultra لا على المعالج العادي.
خمسُ حقائق يجب أن يعبّر عنها الكود بصدق، لا أن يخفيها:

١. الـNPU محرّك استنتاج لا محرّك تعلّم. ينفّذ رسماً ثابتاً من عمليات مكمَّمة
   ولا يُجري انتشاراً خلفياً. فدماغ يتعلّم لا يمكن أن يكون كله عليه — وهذه
   حدود العتاد لا حدود البناء.
٢. مصفوفات زبير صغيرة (٦٤×٦٤). كلفة إرسال مصفوفة بهذا الصغر إلى المعالج
   العصبي أكبر من كلفة حسابها محلياً، فلا ربح في تمريرها إليه. الزعم بغير
   ذلك زعم باطل.
٣. العملية الوحيدة **المرشَّحة** له هي البحث في الذاكرة: معنى واحد يُقارَن بآلاف
   الذكريات في عملية واحدة. ولذلك هي وحدها تمرّ من هنا — **وبشرطٍ مقيس** (`ACCEL_MIN_KEYS`): قِيس أن
   البحث في أقصى ما يتّسع له الحُصين يكلّف ٠٫١٥ms على المعالج، وتجهيزُ إرساله وحده أضعافُ ذلك. فلا يُرسَل
   إلا ما يربح، وحيث لا يربح يبقى على المعالج ويقول ذلك (`unit_for`).
٤. **بايثون لا يرى Hexagon من نفسه.** لا عجلة onnxruntime لأندرويد، ومزوّد
   QNN لا يُستدعى إلا من C++/Java. فالطريق الوحيد الصادق أن يمرّ البحث عبر
   جسرٍ إلى Kotlin (`android/app/src/main/java/com/zubair/npu/HexagonRecall.kt`)
   يستدعي QNN بنفسه، وبايثون
   يُرسل المفاتيح ويستلم الدرجات. وهذا ما يفعله `HexagonAccelerator`.
٥. ولا مسار ثانٍ: هذا الدماغ مبنيٌّ لجوالٍ واحد. فما شُغِّل خارج التطبيق —
   في اختبارٍ مثلاً — فكّر على المعالج العادي وقال ذلك، ولا يُبحَث له عن
   مسرّعٍ في عتادٍ ليس عتادَه.

وحيثما سقط الحساب إلى المعالج العادي أُعلن ذلك صريحاً في `describe_ar`
و`details`، ولا يُسمّى المعالج العادي معالجاً عصبياً بحال.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from typing import TYPE_CHECKING, Any

import numpy as np

from .tensor import Activation, Vec, matvec, relu_into, sigmoid_into, tanh_into, vec

if TYPE_CHECKING:
    from .types import Accelerator, ComputePort, ComputeUnit

#: أدنى عدد ذكريات يستحقّ إرسال البحث إلى المسرّع — **مقيسٌ على الجهاز نفسه** (S25 Ultra، HTP v79 يعمل فعلاً).
#:
#: كان ٢٥٦، فيُرسَل كلُّ بحثٍ إلى Hexagon. وقِيس من طرفٍ إلى طرف (`zubair/tools/accel_bench.py`، بعد إصلاح بناء الرسم في كل بحث):
#:
#:      الذكريات    المعالج (numpy)    العصبي (حشو + JNI + FastRPC)
#:          256          ٠٫٠١٣ms            ١٫١ms
#:         ٢٠٤٨          ٠٫١١ms             ٢٫٠ms
#:         ٨١٩٢ (السعة)  ٠٫٣٥ms             ٧٫١ms
#:        ٣٢٧٦٨          ٠٫٧٧ms            ٣١٫٧ms
#:        ٦٥٥٣٦          ١٫٤٠ms            ٧٥٫١ms      (والبناءُ الأول ٢٥٠–١٧٥٠ms)
#:
#: أي أن العصبيَّ **أبطأ بثمانيةٍ إلى أربعةٍ وخمسين ضعفاً عند كل حجمٍ قِيس** — والفرقُ يتّسع مع الحجم لأن البحثَ مقيَّدٌ بنقل
#: المفاتيح لا بالحساب (ضربُ مصفوفةٍ بمتجه: ٢٠ نانوثانية للمفتاح على المعالج). ودقّتُه نصفُ دقّة (أكبر فرق ٠٫٠٢، وأقربُ أربعٍ
#: متطابقةٌ في كل الأحجام). فلا حجمَ يبلغه هذا الدماغ يربح فيه. **ولو رُبحت المفاتيحُ في الرسم نفسه** (أوزانٌ مقيمةٌ على HTP لا
#: تُنقَل كل بحث) لتغيّر الحساب — وهذا بناءٌ آخر لم يُجرَّب، ولا يستحقّه بحثُ ٨١٩٢ ذكرى في ٠٫٣٥ms.
ACCEL_MIN_KEYS = 1_000_000

#: لا يُعاد بناء الرسم إلا إذا تغيّر عدد الذكريات بهذه النسبة: بناء الرسم أغلى
#: من تنفيذه بمراتب، فإعادته في كل نبضة تُبطل الفائدة كلها.
REBUILD_RATIO = 1.35

#: الصنف الذي يحمل جسرَ Hexagon في تطبيق أندرويد
BRIDGE_CLASS = "com.zubair.npu.HexagonRecall"


class CpuCompute:
    """نواتنا على المعالج العادي — لا تسريع مزعوم."""

    __slots__ = ("_scratch",)

    def __init__(self) -> None:
        self._scratch: dict[int, Vec] = {}

    @property
    def unit(self) -> ComputeUnit:
        return "cpu"

    @property
    def describe_ar(self) -> str:
        return "يفكّر على معالج جهازك العادي"

    def _buffer(self, n: int) -> Vec:
        existing = self._scratch.get(n)
        if existing is None:
            existing = vec(n)
            self._scratch[n] = existing
        return existing

    def dense(
        self,
        x: Vec,
        w: Vec,
        b: Vec | None,
        in_dim: int,
        out_dim: int,
        activation: Activation = "none",
    ) -> Vec:
        out = self._buffer(out_dim)
        matvec(out, x, w, in_dim, out_dim)
        if b is not None:
            out += b[:out_dim]
        match activation:
            case "tanh":
                tanh_into(out)
            case "sigmoid":
                sigmoid_into(out)
            case "relu":
                relu_into(out)
            case _:
                pass
        return out

    def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        """المفاتيح والاستفهام يصلان مُسوَّيي الطول من الحُصين، فالتشابه الجيبي
        يساوي الضرب الداخلي مباشرة بلا قسمة في كل مقارنة. هذا ما يجعل البحث في
        آلاف الذكريات ممكناً على جهازٍ متواضع.
        """
        if count <= 0:
            return vec(0)
        block = keys[: count * dim].reshape(count, dim)
        return np.asarray(block @ query[:dim], dtype=np.float32)


def cpu_compute() -> ComputePort:
    return CpuCompute()


class CpuAccelerator:
    """مسرّع على المعالج العادي — ويقول عن نفسه الحقيقة."""

    __slots__ = ("_compute", "_reason")

    def __init__(self, reason: str) -> None:
        self._compute = CpuCompute()
        self._reason = reason

    @property
    def unit(self) -> ComputeUnit:
        return "cpu"

    @property
    def describe_ar(self) -> str:
        return "يفكّر على معالج جهازك العادي — لا معالج عصبي متاح"

    @property
    def details(self) -> str:
        return self._reason

    async def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        return self._compute.similarities(query, keys, count, dim)

    def unit_for(self, count: int) -> ComputeUnit:
        return "cpu"

    def dispose(self) -> None:
        pass


# ————— أولاً: Hexagon على الجوال عبر جسر Kotlin —————


class HexagonAccelerator:
    """البحث في الذاكرة على معالج S25 Ultra العصبي.

    بايثون هنا لا يحسب شيئاً: يُسطّح المفاتيح ويُسلّمها إلى `HexagonRecall`
    في Kotlin، وذاك يُنفّذ الضرب على مزوّد QNN فوق نواة HTP ويُعيد الدرجات.
    وكلفةُ العبور
    مدفوعةٌ مرّةً واحدة لكل بحث، وهي أرخص من مقارنة آلاف الذكريات في بايثون.

    والاستدعاء مُسلسَل: نبضةٌ وتثبيتٌ في الخلفية قد يلتقيان على الجسر نفسه.
    """

    __slots__ = (
        "_bridge",
        "_broken",
        "_dispatched",
        "_fallback",
        "_fell_back",
        "_graph_dim",
        "_graph_keys",
        "_lock",
        "_ready",
        "_rebuilds",
    )

    def __init__(self, bridge: Any) -> None:
        self._bridge = bridge
        self._fallback = CpuCompute()
        self._dispatched = 0
        self._fell_back = 0
        self._graph_keys = 0
        self._graph_dim = 0
        self._rebuilds = 0
        self._ready = False
        #: سقط آخرُ إرسالٍ إلى المعالج العادي؟ — به يصدُق `unit_for`
        self._broken = False
        self._lock = asyncio.Lock()

    @property
    def unit(self) -> ComputeUnit:
        return "npu"

    @property
    def describe_ar(self) -> str:
        # ولا يقول «يفكّر على المعالج العصبي» وأكثرُ البحث يجري على المعالج: قِيس أن العصبي أبطأ عند كل حجمٍ
        # يبلغه الحُصين (`ACCEL_MIN_KEYS`). يقول ما هو متاحٌ وما يُستعمَل فعلاً.
        return "المعالج العصبي في جوالك (Hexagon) متاح — ويُرسَل إليه ما يربح بإرساله وحده، وباقي الحساب على المعالج العادي"

    @property
    def details(self) -> str:
        try:
            backend = str(self._bridge.details())
        except Exception:
            backend = "QNN/HTP"
        tail = f"، وسقط {self._fell_back} مرة إلى المعالج العادي" if self._fell_back else ""
        return (
            f"{backend} — بُني الرسم {self._rebuilds} مرة، "
            f"ونُفِّذ {self._dispatched} بحثاً على الجسر{tail}. "
            f"يُرسَل إليه البحثُ فوق {ACCEL_MIN_KEYS} ذكرى فقط (تحتها المعالجُ أسرعُ وأقلّ طاقةً — قِيس)؛ "
            "وباقي الحساب محلي لأن مصفوفاته أصغر من أن تربح بالإرسال."
        )

    def unit_for(self, count: int) -> ComputeUnit:
        """أين يجري بحثٌ في `count` ذكرى **فعلاً**: «npu» لا يُقال إلا لما يعبر الجسر.

        وكان أثرُ الحُصين يقول «npu» لكل بحثٍ ولو رجع إلى المعالج تحت `ACCEL_MIN_KEYS` — والمبدأ هنا أن
        ما ليس NPU لا يُسمّى NPU. ويقول «cpu» كذلك بعد سقوطٍ من الجسر لا يزال أثرُه في العدّاد.
        """
        return "npu" if count >= ACCEL_MIN_KEYS and not self._broken else "cpu"

    def _prepare(self, rows: int, dim: int) -> None:
        """يُسلّم الرسمَ إلى Kotlin فيُصرّفه على HTP مرّةً ويحتفظ بالجلسة."""
        self._bridge.prepare(_matmul_model(rows, dim), rows, dim)
        self._ready = True

    def _run(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        # الحشو أصفار: الرسم مقاسٌ على `_graph_keys`، والصفوف الزائدة تُعطي
        # تشابهاً صفرياً ثم تُقصّ عند القراءة
        padded = np.zeros(self._graph_keys * dim, dtype="<f4")
        padded[: count * dim] = keys[: count * dim]
        # بايتات لا مصفوفات كائنات: هذا الشكل الوحيد الذي يعبر بين بايثون وjava
        # بلا نسخٍ عنصراً عنصراً، والفرق محسوس حين تكون الذكريات آلافاً.
        scores = self._bridge.run(
            padded.tobytes(), np.asarray(query[:dim], dtype="<f4").tobytes()
        )
        out = np.frombuffer(bytes(scores), dtype="<f4")
        if out.size < count:
            raise ValueError("الجسر أعاد درجاتٍ أقلّ من الذكريات")
        return np.asarray(out[:count], dtype=np.float32).copy()

    async def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        # ذكريات قليلة: العبور أغلى من الحساب، فلا يُرسَل شيء
        if count < ACCEL_MIN_KEYS:
            return self._fallback.similarities(query, keys, count, dim)
        async with self._lock:
            try:
                needs_rebuild = (
                    not self._ready
                    or dim != self._graph_dim
                    or count > self._graph_keys
                    # يُعاد البناءُ إن **انكمشت** الذكرياتُ عن الرسم بأكثر من مربّع النسبة — لا عند أدنى فرق: الرسمُ يُبنى
                    # على `ceil(count × النسبة)`، فكان الشرطُ القديم (`count × النسبة < مقاس الرسم`) يصدُق بعد كل بناءٍ بفارق
                    # التقريب وحده، فيُعاد بناؤه **في كل بحث** (قِيس على S25: ٣١٠ms لكل بحثٍ كلُّها بناء، لا حساب)
                    or count * REBUILD_RATIO * REBUILD_RATIO < self._graph_keys
                )
                if needs_rebuild:
                    self._graph_keys = max(ACCEL_MIN_KEYS, int(np.ceil(count * REBUILD_RATIO)))
                    self._graph_dim = dim
                    await asyncio.to_thread(self._prepare, self._graph_keys, dim)
                    self._rebuilds += 1
                out = await asyncio.to_thread(self._run, query, keys, count, dim)
                self._dispatched += 1
                self._broken = False
                return out
            except Exception:
                self._fell_back += 1
                self._broken = True
                self._ready = False
                return self._fallback.similarities(query, keys, count, dim)

    def dispose(self) -> None:
        # جسرٌ ميت لا يُطلَق: التطبيق يُغلَق على أي حال، ورميُ استثناءٍ هنا يمنع
        # ما بعده من التنظيف.
        with contextlib.suppress(Exception):
            self._bridge.release()


class LazyHexagon:
    """جسرُ Hexagon **لا يُفحَص عند الإقلاع** (2026-10-13): `HexagonRecall.available()` تبني جلسةَ QNN للفحص، وكانت تُبنى
    في كل فتحٍ للتطبيق — ولا بحثَ يبلغ `ACCEL_MIN_KEYS` في دماغٍ سعتُه ٨١٩٢ ذكرى، فالجلسةُ تُبنى لتُرمى. فيُفحَص هنا أوّلَ ما
    يبلغ بحثٌ العتبة، وحتى ذلك الحين يقول ما هو: المعالجُ العادي — لا «npu» لم يُفحَص.

    والمسارُ كلُّه باقٍ بقرار صاحب المشروع (لا يُحذَف): `HexagonAccelerator` كما هو، يُنادى من هنا بعد الفحص.
    """

    __slots__ = ("_class", "_fallback", "_hexagon", "_lock", "_probed")

    def __init__(self, bridge_class: Any) -> None:
        self._class = bridge_class
        self._fallback = CpuCompute()
        self._hexagon: HexagonAccelerator | None = None
        self._probed = False
        self._lock = asyncio.Lock()

    @property
    def unit(self) -> ComputeUnit:
        return self._hexagon.unit if self._hexagon is not None else "cpu"

    @property
    def describe_ar(self) -> str:
        if self._hexagon is not None:
            return self._hexagon.describe_ar
        if self._probed:
            return "يفكّر على معالج جهازك العادي — لا معالج عصبي متاح"
        return "يفكّر على معالج جهازك العادي — والمعالجُ العصبي (Hexagon) لا يُفحَص حتى يُحتاج إليه"

    @property
    def details(self) -> str:
        if self._hexagon is not None:
            return self._hexagon.details
        if self._probed:
            return "فُحص جسرُ Hexagon فلم يتح — والحسابُ كلُّه على المعالج العادي"
        return (
            f"لم يُفحَص جسرُ Hexagon: لا يُرسَل إليه بحثٌ تحت {ACCEL_MIN_KEYS} ذكرى، "
            "والفحصُ نفسُه يبني جلسةَ QNN فلا تُبنى عند الإقلاع"
        )

    def unit_for(self, count: int) -> ComputeUnit:
        return self._hexagon.unit_for(count) if self._hexagon is not None else "cpu"

    def _available(self) -> bool:
        try:
            return bool(self._class.available())
        except Exception:
            return False

    async def similarities(self, query: Vec, keys: Vec, count: int, dim: int) -> Vec:
        if count < ACCEL_MIN_KEYS or (self._probed and self._hexagon is None):
            return self._fallback.similarities(query, keys, count, dim)
        async with self._lock:
            if not self._probed:
                self._probed = True
                if await asyncio.to_thread(self._available):
                    self._hexagon = HexagonAccelerator(self._class)
        if self._hexagon is None:
            return self._fallback.similarities(query, keys, count, dim)
        return await self._hexagon.similarities(query, keys, count, dim)

    def dispose(self) -> None:
        if self._hexagon is not None:
            self._hexagon.dispose()


def _android_bridge() -> Any | None:
    """صنفُ جسر Kotlin إن كنّا داخل تطبيق أندرويد — **بلا فحص** (`available()` تبني جلسةَ QNN؛ يفحصها `LazyHexagon`)."""
    try:
        from java import jclass  # type: ignore[import-not-found]
    except ImportError:
        return None  # لسنا داخل Chaquopy — أي لسنا على الجوال
    try:
        return jclass(BRIDGE_CLASS)
    except Exception:
        return None


# ————— رسم البحث —————
#
# ونكتبه بروتوبفاً بأيدينا ولا نستدعي حزمة `onnx`. والسبب ليس استعراضاً: تلك
# الحزمة لا تعمل داخل Chaquopy، فلو بُني الرسم بها لعمل على الحاسوب وحده وسقط
# على الجوال — وهو موضعُه الأول. والرسمُ عقدةٌ واحدة، فكتابتُه أرخص من حَمْل
# مكتبةٍ كاملة لأجلها.


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field_bytes(field: int, payload: bytes) -> bytes:
    return _varint(field << 3 | 2) + _varint(len(payload)) + payload


def _field_varint(field: int, value: int) -> bytes:
    return _varint(field << 3) + _varint(value)


def _value_info(name: str, dims: tuple[int, ...]) -> bytes:
    """ValueInfoProto لِمُعامِلٍ من float32 بأبعادٍ ثابتة.

    وثباتُ الأبعاد شرطُ QNN لا اختيار: المعالج العصبي يُصرّف رسماً مقاساً،
    والأبعاد المتغيّرة تُخرجه إلى المعالج العادي بلا أن يقول أحد.
    """
    shape = b"".join(_field_bytes(1, _field_varint(1, d)) for d in dims)
    tensor = _field_varint(1, 1) + _field_bytes(2, shape)  # elem_type = FLOAT
    return _field_bytes(1, name.encode()) + _field_bytes(2, _field_bytes(1, tensor))


def _matmul_model(rows: int, dim: int) -> bytes:
    """رسمٌ واحد: scores = keys(rows×dim) · query(dim×1).

    ولا عملية غيره: كلُّ ما عدا البحث أصغر من أن يربح بالإرسال.
    """
    node = (
        _field_bytes(1, b"keys")
        + _field_bytes(1, b"query")
        + _field_bytes(2, b"scores")
        + _field_bytes(3, b"recall")
        + _field_bytes(4, b"MatMul")
    )
    graph = (
        _field_bytes(1, node)
        + _field_bytes(2, b"zubair_recall")
        + _field_bytes(11, _value_info("keys", (rows, dim)))
        + _field_bytes(11, _value_info("query", (dim, 1)))
        + _field_bytes(12, _value_info("scores", (rows, 1)))
    )
    return (
        _field_varint(1, 9)  # ir_version
        + _field_bytes(2, b"zubair")  # producer_name
        + _field_bytes(7, graph)
        + _field_bytes(8, _field_varint(2, 17))  # opset: النطاق الافتراضي، نسخة ١٧
    )

# ————— الاختيار —————

_probe_lock = threading.Lock()
_probed: Accelerator | None = None


def _choose() -> Accelerator:
    bridge = _android_bridge()
    if bridge is not None:
        return LazyHexagon(bridge)
    # ولا مسار ثانٍ: هذا الدماغ مبنيٌّ لجوالٍ واحد. فحيثما شُغِّل خارج التطبيق
    # — في اختبارٍ مثلاً — يفكّر على المعالج العادي ويقول ذلك، ولا يُبحَث له عن
    # مسرّعٍ في عتادٍ ليس عتادَه.
    return CpuAccelerator(
        "خارج تطبيق أندرويد: لا جسر Hexagon — والحساب على المعالج العادي"
    )


def _probe_once() -> Accelerator:
    """يفحص العتاد **مرّةً واحدةً** مهما تزاحم النداء: الفحصُ كلُّه تحت القفل لا التعيينُ وحده.

    وكان يُفحَص خارج القفل ثم يُعيَّن تحته: نداءان أوّلان متزامنان يبني كلٌّ منهما جلسةَ HTP للفحص
    (`HexagonRecall.available()`)، فتُبنى جلستان معاً ويُرمى أحدُ الجسرين — وهذا بعينه التزاحمُ على HTP
    الذي يُخشى. لم يقع لأن النداء الأول واحدٌ في الإقلاع، لكنّ ذلك تسلسلٌ بالصدفة لا بالبناء.
    """
    global _probed
    with _probe_lock:
        if _probed is None:
            _probed = _choose()
        return _probed

async def best_accelerator() -> Accelerator:
    """جسرُ Hexagon إن كنّا في الجوال، وإلا فالمعالج العادي مُعلَناً.

    والحراسة لازمة: عتادٌ يتفاوت، وسقوطُه لا يجوز أن يُسقط دماغ زبير. والسقوط
    معلن دائماً.
    """
    if _probed is not None:
        return _probed
    return await asyncio.to_thread(_probe_once)


def reset_accelerator() -> None:
    """يُنسي الاختيارَ المحفوظ — للاختبارات وحدها."""
    global _probed
    with _probe_lock:
        if _probed is not None:
            _probed.dispose()
        _probed = None
