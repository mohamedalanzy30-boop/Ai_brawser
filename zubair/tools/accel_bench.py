"""أيربح المعالجُ العصبيّ على المعالج في البحث في الذاكرة؟ — قياسٌ **على الجهاز نفسه**، من طرفٍ إلى طرف.

يُشغَّل بعلامةٍ لا بأمر: `MainActivity` تبحث عن ملف `cache/bench-npu` فإن وُجد شغّلت `run()` في خيطٍ وكتبت
ناتجها في `logcat` بوسم `zubair-bench`. فلا كلفةَ في الإقلاع العادي.

ويقيس ما يدفعه الدماغ فعلاً: `CpuCompute.similarities` (numpy) مقابل `HexagonAccelerator.similarities` كما يُستدعى (حشو المصفوفة
وتحويلها بايتات + العبور إلى Kotlin ثم JNI ثم FastRPC إلى DSP والعودة). ولا يقيس الطاقة — وقتَ الجدار وحده.
"""

from __future__ import annotations

import asyncio
import statistics
import time

import numpy as np

from ..brain.core import npu
from ..brain.core.types import DIMS

SIZES = (256, 2048, 8192, 32768, 65536)


def _median_ms(samples: list[float]) -> float:
    return statistics.median(samples) * 1000


async def _measure() -> str:
    bridge = await asyncio.to_thread(npu._android_bridge)
    if bridge is None:
        return "لا جسر Hexagon هنا (خارج التطبيق أو المعالج العصبي غير متاح) — لا قياس"
    accel = npu.HexagonAccelerator(bridge)
    cpu = npu.CpuCompute()
    dim = DIMS.meaning
    rng = np.random.default_rng(1)
    lines = [f"البُعد {dim} | {accel.describe_ar}", accel.details]
    original = npu.ACCEL_MIN_KEYS
    npu.ACCEL_MIN_KEYS = 1  # يُجبَر الإرسال ليُقاس
    try:
        for n in SIZES:
            keys = rng.standard_normal(n * dim).astype(np.float32)
            query = rng.standard_normal(dim).astype(np.float32)
            cpu_times = []
            for _ in range(60):
                t = time.perf_counter()
                expected = cpu.similarities(query, keys, n, dim)
                cpu_times.append(time.perf_counter() - t)
            first = time.perf_counter()
            got = await accel.similarities(query, keys, n, dim)  # يبني الرسم ويُسخّن
            build_ms = (time.perf_counter() - first) * 1000
            npu_times = []
            for _ in range(30):
                t = time.perf_counter()
                await accel.similarities(query, keys, n, dim)
                npu_times.append(time.perf_counter() - t)
            # الدقّة: المعالجُ العصبيّ يحسب بنصف الدقّة (fp16) فلا يُطابِق الأرقامَ بالضبط — العبرةُ بترتيب الأقرب (الذي يُستدعى)
            diff = float(np.max(np.abs(np.asarray(got, dtype=np.float64) - np.asarray(expected, dtype=np.float64))))
            top_cpu = set(np.argsort(-expected)[:4].tolist())
            top_npu = set(np.argsort(-np.asarray(got))[:4].tolist())
            lines.append(
                f"n={n:>6}: المعالج {_median_ms(cpu_times):8.3f}ms | العصبي {_median_ms(npu_times):8.3f}ms"
                f" (البناء الأول {build_ms:7.1f}ms) | أكبر فرقٍ {diff:.3f} | أقربُ ٤ متطابقة {len(top_cpu & top_npu)}/4"
            )
    finally:
        npu.ACCEL_MIN_KEYS = original
    return "\n".join(lines)


def run() -> str:
    """يُنادى من Kotlin في خيطٍ منفصل — حلقةُ أحداثٍ خاصة به، لا حلقةُ الدماغ."""
    try:
        return asyncio.run(_measure())
    except Exception as error:  # قياسٌ لا يجوز أن يُسقط شيئاً
        return f"تعثّر القياس: {error!r}"
