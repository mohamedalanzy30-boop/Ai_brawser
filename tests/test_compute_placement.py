"""أين يُحسَب ماذا: قراراتٌ **قِيست** لا قُدِّرت، وحارسُها هنا.

ما قِيس (الحاسوب، وسيطُ عدّة مئاتٍ من التشغيلات):

* **البحث في الذاكرة** (بُعد ٦٤): على المعالج نحو ٠٫١٥ms عند أقصى ما يتّسع له الحُصين (٨١٩٢)، بينما **تجهيزُ
  الإرسال إلى المسرّع وحده** (حشوٌ + بايتات) ١–٤ms عند ٥٠٠٠–٢٠٠٠٠ ذكرى. فالمعالجُ العصبي أبطأ بأضعافٍ عند كل
  حجمٍ يبلغه هذا الدماغ — وكانت العتبةُ ٢٥٦ فيُرسَل كلُّ بحثٍ إليه.
* **مصفوفات الفصوص** ٢–٤ µs، والنبضةُ كلُّها ٢٫٤ms وأثقلُ فصٍّ فيها ٠٫١٦ms: لا فصَّ يستحقّ مسرّعاً.
* **نموذج التضمين** (١٣٥ ميغابايت): عملياتُه ٤٨ `DynamicQuantizeLinear` + ٤٨ `MatMulInteger` بأشكالٍ ديناميكية —
  وهذه لا يصرّفها HTP، فيقع على المعالج، و‎٨–٢٥ms‎ للجملة (خيطٌ واحد) ← تضمينُ ٤٥٦ موضوعاً ٤–١٢ ثانيةً (أضعافُها
  على الجوال) **في كل إقلاع** ما لم يُخبَّأ على القرص.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.core import embed as embed_module
from zubair.brain.core import npu
from zubair.brain.core.embed import CACHE_TAG, EMBED_DIM, FLUSH_EVERY, Embedder
from zubair.brain.core.npu import ACCEL_MIN_KEYS, HexagonAccelerator
from zubair.brain.core.types import DIMS

T0 = 1_790_000_000_000.0


# ————— البحث: المعالجُ ما لم يربح المسرّع —————


class FakeRecallBridge:
    """جسرُ Hexagon مزيَّف يعدّ ما يُطلَب منه ويحسب الضربَ صحيحاً."""

    def __init__(self, fail: bool = False) -> None:
        self.prepared = 0
        self.runs = 0
        self.fail = fail

    def prepare(self, model: bytes, rows: int, dim: int) -> None:
        self.prepared += 1
        self._rows, self._dim = rows, dim

    def run(self, keys: bytes, query: bytes) -> bytes:
        self.runs += 1
        if self.fail:
            raise RuntimeError("سقط الجسر")
        k = np.frombuffer(keys, dtype="<f4").reshape(self._rows, self._dim)
        q = np.frombuffer(query, dtype="<f4")
        return (k @ q).astype("<f4").tobytes()

    def details(self) -> str:
        return "مزيَّف"

    def release(self) -> None:
        pass


def _keys(count: int, dim: int = 8) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(3)
    return rng.standard_normal(count * dim).astype(np.float32), rng.standard_normal(dim).astype(np.float32)


def test_العتبةُ_فوق_سعة_الحُصين_فلا_يُرسَل_بحثٌ_يبلغه_هذا_الدماغ() -> None:
    """قِيس: ٠٫١٥ms على المعالج عند ٨١٩٢ مقابل ١–٤ms لتجهيز الإرسال وحده — فالعصبيُّ خاسرٌ عند كل حجمٍ ممكن."""
    assert DIMS.episodes < ACCEL_MIN_KEYS, (ACCEL_MIN_KEYS, DIMS.episodes)


@pytest.mark.asyncio
async def test_بحثٌ_تحت_العتبة_لا_يعبر_الجسر_ويُسمّى_معالجاً() -> None:
    bridge = FakeRecallBridge()
    accel = HexagonAccelerator(bridge)
    keys, query = _keys(DIMS.episodes)
    scores = await accel.similarities(query, keys, DIMS.episodes, 8)
    assert (bridge.prepared, bridge.runs) == (0, 0), "لا شيء عبر الجسر"
    assert np.allclose(scores, keys.reshape(-1, 8) @ query, atol=1e-5)
    assert accel.unit_for(DIMS.episodes) == "cpu"


@pytest.mark.asyncio
async def test_وفوق_العتبة_يعبر_الجسر_ويُسمّى_عصبياً_وبالنتيجة_نفسها(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(npu, "ACCEL_MIN_KEYS", 64)
    bridge = FakeRecallBridge()
    accel = HexagonAccelerator(bridge)
    keys, query = _keys(100)
    scores = await accel.similarities(query, keys, 100, 8)
    assert bridge.runs == 1
    assert np.allclose(scores, keys.reshape(-1, 8) @ query, atol=1e-5)
    assert accel.unit_for(100) == "npu"
    assert accel.unit_for(10) == "cpu", "وما تحت العتبة معالجٌ ولو كان الجسرُ حيّاً"


@pytest.mark.asyncio
async def test_وسقوطُ_الجسر_يُسمّى_معالجاً_ولا_يُسقط_النتيجة(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(npu, "ACCEL_MIN_KEYS", 64)
    accel = HexagonAccelerator(FakeRecallBridge(fail=True))
    keys, query = _keys(100)
    scores = await accel.similarities(query, keys, 100, 8)
    assert np.allclose(scores, keys.reshape(-1, 8) @ query, atol=1e-5), "النتيجةُ سليمةٌ من المعالج"
    assert accel.unit_for(100) == "cpu", "ما ليس NPU لا يُسمّى NPU"


@pytest.mark.asyncio
async def test_أثرُ_الحُصين_يقول_أين_جرى_البحث_فعلاً() -> None:
    bridge = FakeRecallBridge()
    from zubair.brain.brain import Zubair
    from zubair.brain.core.persist import MemoryStorage

    z = await Zubair.create(
        storage=MemoryStorage(), seed=1, fresh=True, heritage=False, accelerator=HexagonAccelerator(bridge)
    )
    out = await z.hear("القطة حيوان", T0)
    step = next(s for s in out.trace if s.lobe == "hippocampus")
    assert step.where == "cpu", f"كان يقول «{step.where}» لبحثٍ لم يغادر المعالج"
    assert bridge.runs == 0


class FakeBridgeClass(FakeRecallBridge):
    """صنفُ الجسر كما يعيده `jclass`: وفحصُه (`available()`) يبني جلسةَ QNN — فيُعدّ."""

    def __init__(self, ok: bool = True) -> None:
        super().__init__()
        self.probes = 0
        self.ok = ok

    def available(self) -> bool:
        self.probes += 1
        return self.ok


@pytest.mark.asyncio
async def test_جسرُ_Hexagon_لا_يُفحَص_عند_الإقلاع_بل_أوّلَ_ما_يبلغ_بحثٌ_العتبة(monkeypatch: pytest.MonkeyPatch) -> None:
    """كانت `available()` تبني جلسةَ QNN في كل فتحٍ للتطبيق ولا بحثَ يبلغ العتبة (2026-10-13)."""
    bridge = FakeBridgeClass()
    accel = npu.LazyHexagon(bridge)
    assert bridge.probes == 0, "لا فحصَ عند الإنشاء"
    assert accel.unit == "cpu" and "لا يُفحَص" in accel.describe_ar, "ولا يُسمّى عصبياً ما لم يُفحَص"
    keys, query = _keys(DIMS.episodes)
    scores = await accel.similarities(query, keys, DIMS.episodes, 8)
    assert np.allclose(scores, keys.reshape(-1, 8) @ query, atol=1e-5)
    assert bridge.probes == 0, "ولا عند بحثٍ تحت العتبة"

    monkeypatch.setattr(npu, "ACCEL_MIN_KEYS", 64)
    keys, query = _keys(100)
    scores = await accel.similarities(query, keys, 100, 8)
    await accel.similarities(query, keys, 100, 8)
    assert bridge.probes == 1, "يُفحَص مرّةً واحدة حين يبلغ بحثٌ العتبة"
    assert bridge.runs == 2 and accel.unit == "npu" and accel.unit_for(100) == "npu"
    assert np.allclose(scores, keys.reshape(-1, 8) @ query, atol=1e-5)

    absent = FakeBridgeClass(ok=False)
    none = npu.LazyHexagon(absent)
    await none.similarities(query, keys, 100, 8)
    await none.similarities(query, keys, 100, 8)
    assert absent.probes == 1 and absent.runs == 0 and none.unit == "cpu", "جسرٌ لا يتاح يُفحَص مرّةً ثم يُترَك"


def test_وصفُ_المسرّع_لا_يدّعي_أنه_يفكّر_عليه_وأكثرُ_الحساب_على_المعالج() -> None:
    text = HexagonAccelerator(FakeRecallBridge()).describe_ar
    assert "يفكّر على المعالج العصبي" not in text, text
    assert "المعالج العادي" in text, text


# ————— التضمين: يُحسَب مرّةً ويبقى على القرص —————


class FakeEmbedBridge:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, text: str) -> bytes:
        self.calls.append(text)
        seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "little")
        vector = np.random.default_rng(seed).standard_normal(EMBED_DIM).astype("<f4")
        return (vector / np.linalg.norm(vector)).tobytes()

    def details(self) -> str:
        return "مزيَّف"


@pytest.mark.asyncio
async def test_المتجهاتُ_تبقى_بعد_الإغلاق_فلا_تُعاد_في_الإقلاع_التالي(tmp_path: Path) -> None:
    path = tmp_path / "embed-cache.npz"
    first_bridge = FakeEmbedBridge()
    first = Embedder(first_bridge, path)
    words = [f"موضوع{i}" for i in range(5)]
    vectors = [await first.embed(w, cache_key=w) for w in words]
    await first.flush()
    assert len(first_bridge.calls) == 5 and path.is_file()

    second_bridge = FakeEmbedBridge()
    second = Embedder(second_bridge, path)
    again = [await second.embed(w, cache_key=w) for w in words]
    assert second_bridge.calls == [], f"أُعيد حسابُ {len(second_bridge.calls)} متجهاً كان محفوظاً"
    for a, b in zip(vectors, again, strict=True):
        assert a is not None and b is not None and np.array_equal(a, b)


@pytest.mark.asyncio
async def test_يُكتَب_تلقائياً_كلَّ_دفعة_دون_انتظار_الإغلاق(tmp_path: Path) -> None:
    path = tmp_path / "embed-cache.npz"
    e = Embedder(FakeEmbedBridge(), path)
    for i in range(FLUSH_EVERY - 1):
        await e.embed(f"ك{i}")
    assert not path.exists(), "لم تكتمل الدفعة"
    await e.embed("الأخير")
    assert path.is_file(), "اكتملت الدفعةُ فكُتب"


@pytest.mark.asyncio
async def test_ملفٌّ_فاسد_أو_من_نموذجٍ_آخر_يُهمَل_ويُعاد_الحساب(tmp_path: Path) -> None:
    path = tmp_path / "embed-cache.npz"
    path.write_bytes("ليس npz".encode())
    bridge = FakeEmbedBridge()
    assert await Embedder(bridge, path).embed("قطة") is not None
    assert bridge.calls == ["قطة"], "الفاسدُ لا يُسقط الحساب"

    # نموذجٌ آخر: متجهاتُه لا تُقارَن بمتجهات هذا
    np.savez(
        path, tag=np.array("نموذج-قديم"), keys=np.array(["قطة"]), vectors=np.zeros((1, EMBED_DIM), np.float32)
    )
    other = FakeEmbedBridge()
    got = await Embedder(other, path).embed("قطة")
    assert other.calls == ["قطة"] and got is not None and float(np.abs(got).sum()) > 0


@pytest.mark.asyncio
async def test_والنسيانُ_يُكتَب_فلا_يعود_المتجه_القديم_من_القرص(tmp_path: Path) -> None:
    path = tmp_path / "embed-cache.npz"
    e = Embedder(FakeEmbedBridge(), path)
    await e.embed("قطة")
    await e.flush()
    e.forget("قطة")
    await e.flush()
    bridge = FakeEmbedBridge()
    await Embedder(bridge, path).embed("قطة")
    assert bridge.calls == ["قطة"], "عاد من القرص متجهٌ نُسي"


@pytest.mark.asyncio
async def test_بلا_مجلّد_يبقى_الخبّاء_ذاكريّاً_كما_كان() -> None:
    bridge = FakeEmbedBridge()
    e = Embedder(bridge)
    await e.embed("قطة")
    await e.embed("قطة")
    await e.flush()
    assert bridge.calls == ["قطة"]


def test_هويةُ_النموذج_مكتوبةٌ_في_الملف(tmp_path: Path) -> None:
    """رفعُها عند تبديل النموذج هو ما يمنع مقارنة متجهاتِ نموذجٍ بنموذجٍ آخر."""
    path = tmp_path / "c.npz"
    e = Embedder(FakeEmbedBridge(), path)
    e._cache["س"] = np.ones(EMBED_DIM, np.float32)
    e._pending = 1
    e._write()
    with np.load(path, allow_pickle=False) as data:
        assert str(data["tag"]) == CACHE_TAG
    assert embed_module.CACHE_FILE.endswith(".npz"), "لا يدخل `*.json` فلا يُحسَب في حجم الدماغ"


# ————— التزامن: جلسةٌ واحدة لا يدخلها نداءان معاً —————
#
# سؤالٌ بنيويّ لا سؤال أداء: أثمّة قفلٌ صريحٌ يمنع تداخل نداءين على جلسة المسرّع، أم أن كلَّ الاستدعاءات كانت
# تسلسليّةً بالصدفة؟ الجوابُ: القفلُ موجودٌ في بايثون (`asyncio.Lock` في `HexagonAccelerator` وفي `Embedder`) **ولم يُختبَر
# قطّ بتزاحمٍ فعليّ**، وفحصُ العتاد الأوّل لم يكن أحاديَّ التنفيذ (جلستا فحصٍ معاً لو تزاحم نداءان أوّلان). وجسرا Kotlin
# لا حمايةَ فيهما إلا من بايثون — فأُضيف `@Synchronized` دفاعاً ثانياً (يُحقَّق بالبناء لا هنا).


class _Overlap:
    """يعدّ أكبرَ عددٍ من النداءات كانت داخل الجسر في اللحظة نفسها."""

    def __init__(self) -> None:
        import threading

        self._lock = threading.Lock()
        self._inside = 0
        self.max_inside = 0

    def __enter__(self) -> None:
        with self._lock:
            self._inside += 1
            self.max_inside = max(self.max_inside, self._inside)

    def __exit__(self, *exc: object) -> None:
        with self._lock:
            self._inside -= 1


@pytest.mark.asyncio
async def test_ثمانية_نداءاتٍ_متزامنة_على_جلسة_Hexagon_لا_يتداخل_منها_اثنان(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import time

    monkeypatch.setattr(npu, "ACCEL_MIN_KEYS", 64)
    overlap = _Overlap()

    class Slow(FakeRecallBridge):
        def prepare(self, model: bytes, rows: int, dim: int) -> None:
            with overlap:
                time.sleep(0.01)
                super().prepare(model, rows, dim)

        def run(self, keys: bytes, query: bytes) -> bytes:
            with overlap:
                time.sleep(0.01)
                return super().run(keys, query)

    accel = HexagonAccelerator(Slow())
    keys, query = _keys(100)
    results = await asyncio.gather(*(accel.similarities(query, keys, 100, 8) for _ in range(8)))
    assert overlap.max_inside == 1, f"تداخل {overlap.max_inside} نداءاتٍ على الجلسة نفسها"
    expected = keys.reshape(-1, 8) @ query
    assert all(np.allclose(r, expected, atol=1e-5) for r in results)


@pytest.mark.asyncio
async def test_ستّةُ_تضمينات_متزامنة_لا_يتداخل_منها_اثنان_وكلُّ_مفتاحٍ_يُحسَب_مرّة() -> None:
    import asyncio
    import time

    overlap = _Overlap()

    class Slow(FakeEmbedBridge):
        def embed(self, text: str) -> bytes:
            with overlap:
                time.sleep(0.01)
                return super().embed(text)

    bridge = Slow()
    e = Embedder(bridge)
    words = ["أ", "ب", "ج", "أ", "ب", "ج"]
    await asyncio.gather(*(e.embed(w, cache_key=w) for w in words))
    assert overlap.max_inside == 1
    assert sorted(bridge.calls) == ["أ", "ب", "ج"], bridge.calls


@pytest.mark.asyncio
async def test_فحصُ_العتاد_يجري_مرّةً_واحدة_مهما_تزاحم_النداءُ_الأول(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import time

    calls: list[int] = []

    def slow_choose():
        calls.append(1)
        time.sleep(0.05)
        return npu.CpuAccelerator("اختبار")

    monkeypatch.setattr(npu, "_choose", slow_choose)
    npu.reset_accelerator()
    try:
        found = await asyncio.gather(*(npu.best_accelerator() for _ in range(6)))
    finally:
        npu.reset_accelerator()
    assert len(calls) == 1, f"بُني الفحصُ {len(calls)} مرّاتٍ معاً (جلساتُ HTP للفحص تتزاحم)"
    assert all(a is found[0] for a in found)


@pytest.mark.asyncio
async def test_وفتحُ_جسر_التضمين_يجري_مرّةً_واحدة_مهما_تزاحم_النداءُ_الأول(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import time

    calls: list[int] = []

    def slow_bridge():
        calls.append(1)
        time.sleep(0.05)
        return FakeEmbedBridge()

    monkeypatch.setattr(embed_module, "_android_bridge", slow_bridge)
    embed_module.reset_embedder()
    try:
        found = await asyncio.gather(*(embed_module.best_embedder() for _ in range(6)))
    finally:
        embed_module.reset_embedder()
    assert len(calls) == 1, f"فُتح الجسرُ {len(calls)} مرّاتٍ (جلساتُ ١٣٥ ميغابايت تُبنى معاً)"
    assert found[0] is not None and all(e is found[0] for e in found)


@pytest.mark.asyncio
async def test_الرسم_لا_يُعاد_بناؤه_في_كل_بحث(monkeypatch: pytest.MonkeyPatch) -> None:
    """قِيس على S25 الحقيقي: كلُّ بحثٍ عصبيّ ٣١٠ms والبناءُ الأول ٣١٠ms — أي أن الرسم كان يُبنى في كل مرّة (شرطُ إعادة البناء
    يصدُق بفارق التقريب `ceil` وحده). فمن عدد ذكرياتٍ ثابت ينبغي أن يُبنى الرسمُ مرّةً واحدة."""
    monkeypatch.setattr(npu, "ACCEL_MIN_KEYS", 64)
    bridge = FakeRecallBridge()
    accel = HexagonAccelerator(bridge)
    for count in (100, 100, 100, 100, 101, 99):
        keys, query = _keys(count)
        await accel.similarities(query, keys, count, 8)
    assert bridge.prepared == 1, f"بُني الرسمُ {bridge.prepared} مرّات لعددٍ شبه ثابت"
    assert bridge.runs == 6

    keys, query = _keys(400)  # نمت الذكرياتُ فوق رأس الرسم: يُعاد بناؤه
    await accel.similarities(query, keys, 400, 8)
    assert bridge.prepared == 2

def test_قياس_المسرّع_خارج_الجهاز_يقول_لا_جسر_ولا_يرمي() -> None:
    from zubair.tools import accel_bench

    text = accel_bench.run()
    assert "لا جسر" in text, text
