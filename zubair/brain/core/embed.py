"""————— جسرُ التضمين الدلاليّ —————

فهمُ زبير للسؤال كان مطابقةً حرفيةً بحتة (`Parietal.fact_key`) أو تعميماً على
تشابهٍ إملائيّ (`Parietal.generalize`، ثلاثيّات حروف). لا أحدهما يفهم أن
«الذكاء الاصطناعي» و«ذكاء اصطناعي» مفهومٌ واحد — مطابقُ الحروف يفرّق بينهما،
والتشابهُ الإملائي لا يقارن عبارتين أصلاً.

هذا الملف يفتح مصدراً ثالثاً: متجهُ معنى حقيقي (٧٦٨ بُعداً) من نموذج تضمينٍ
صغيرٍ مدرَّبٍ مسبقاً، يُنفَّذ **على الجوال فقط** عبر جسر Kotlin
(`android/app/src/main/java/com/zubair/embed/TextEmbedder.kt`) — بايثون لا يرى
هذا النموذج من نفسه، تماماً كما لا يرى Hexagon من نفسه في `npu.py`، ولنفس
السبب: لا عجلة onnxruntime لأندرويد، فالتنفيذ الفعلي في Kotlin وبايثون يُرسل
النصّ ويستلم المتجه.

——— حدّان مقصودان ———

١) **لا مسار ثانٍ.** خارج تطبيق أندرويد — أداة اختبارٍ على الحاسوب مثلاً —
   لا تضمين دلاليّ عنده، و`best_embedder()` تعيد `None` صراحةً. هذا الدماغ
   مبنيٌّ لجوالٍ واحد، وما شُغِّل خارجه يُعلن ذلك ولا يبحث عن بديل — نفس مبدأ
   `npu.py` حرفياً.

٢) **لا شيء يُحفَظ في لقطة الدماغ.** متجهاتُ مواضيع الحقائق **تُشتقّ لا
   تُخزَّن** — نفس مبدأ الجوع في `hunger.py`. لو حُفظت (٧٦٨ × ٤ بايت = ٣ كيلوبايت
   لكل حقيقة، أثقل من الذكرى الواحدة في الحُصين بأكثر من خمس مرّات) لضخّمت
   لقطة دماغٍ يُحفَظ بعد كل درس. فتُحسَب عند الحاجة وتُخبَّأ في الذاكرة (`_cache`)
   **وفي ملفٍّ منفصلٍ عن لقطته** (`CACHE_FILE`) — لا في اللقطة. وكانت تُخبَّأ في الذاكرة وحدها وتضيع مع
   كل إغلاق، فتُعاد كلُّها (نحو ٤٥٦ متجهاً بنموذجٍ من ١٣٥ ميغابايت) عند أول موضوعٍ مجهولٍ في كل جلسة —
   وذاك حسابٌ ثقيلٌ يُدفَع كلَّ مرّةٍ ولا يزيد شيئاً. والملفُّ مشتقٌّ يُعاد بناؤه إن ضاع أو تغيّر النموذج.
"""

from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from .persist import android_files_dir
from .tensor import Vec, cosine

#: بُعد متجه هذا النموذج بعينه — يطابق `EMBED_DIM` في `TextEmbedder.kt`
EMBED_DIM = 768

#: الصنف الذي يحمل جسر التضمين في تطبيق أندرويد
BRIDGE_CLASS = "com.zubair.embed.TextEmbedder"


def _android_bridge() -> Any | None:
    """يفتح جسر Kotlin إن كنّا داخل تطبيق أندرويد وكان التضمين متاحاً فعلاً."""
    try:
        from java import jclass  # type: ignore[import-not-found]
    except ImportError:
        return None  # لسنا داخل Chaquopy — أي لسنا على الجوال
    try:
        bridge = jclass(BRIDGE_CLASS)
        return bridge if bool(bridge.available()) else None
    except Exception:
        return None


#: ملفُّ الخبّاء على القرص — بجوار دماغه لكن **خارج لقطته** (`*.npz` لا `*.json`، فلا يدخل حجمَ الدماغ
#: ولا نسخَه الاحتياطية). متجهاتٌ **تُشتقّ** من نصّها لا معرفة: إن ضاع الملف عادت تُحسَب.
CACHE_FILE = "embed-cache.npz"

#: هويةُ النموذج الذي حُسبت به المتجهات. **يُرفَع عند تبديل النموذج** وإلا قُورنت متجهاتُ نموذجٍ بمتجهات آخر
#: فأُعطي جوابٌ بلا معنى. (النموذجُ حالياً int8 ديناميكيّ من `distiluse-base-multilingual-cased-v2`.)
CACHE_TAG = "distiluse-base-multilingual-cased-v2/int8-dynamic/768"

#: أقصى ما يُحفَظ (٣ ك لكل متجه ← ١٢ ميغابايت). فوقه يسقط الأقدم.
CACHE_MAX = 4096

#: كم متجهاً جديداً يُجمَع قبل أن يُكتَب الملف، وأقصى مهلةٍ بين كتابتين إن وُجد جديد
FLUSH_EVERY = 16
FLUSH_AFTER_S = 60.0


class Embedder:
    """تضمينٌ دلاليّ حقيقي على الجوال، بخبّاءٍ في الذاكرة **وعلى القرص**.

    والخبّاء بمفتاح الحقيقة (نصّ منمَّط) لا بالجملة الخام: نفس الموضوع يُسأل
    عنه مراراً في جلسةٍ واحدة، وإعادة حسابه في كل مرّة تكلفة عبورٍ لا داعي لها.

    **وعلى القرص لأن الخبّاء الذاكريّ يضيع مع كل إغلاق**، وأولُ نبضةٍ فيها موضوعٌ مجهول تُضمِّن كلَّ ما يعرفه
    (`_semantic_synonym` تمرّ على كل موضوعٍ معروف: ٤٥٦ عند وليدٍ بميراثه، أكثر عند دماغٍ عاش) بنموذجٍ من
    ١٣٥ ميغابايت: قِيس على الحاسوب ‎٨–٢٥ms‎ للجملة (خيطٌ واحد)، فنحو ٤–١٢ ثانيةً على أسرع معالج و**أضعافُها على
    الجوال** — كلَّ مرّة يُفتَح فيها التطبيق، والأبُ ينتظر جوابَه. صار يُحسَب مرّةً ويبقى.
    """

    __slots__ = ("_bridge", "_cache", "_cache_file", "_last_flush", "_loaded", "_lock", "_pending")

    def __init__(self, bridge: Any, cache_file: Path | None = None) -> None:
        self._bridge = bridge
        self._lock = asyncio.Lock()
        self._cache: dict[str, Vec] = {}
        self._cache_file = cache_file
        self._loaded = False
        #: كم متجهاً جديداً لم يُكتَب بعد
        self._pending = 0
        self._last_flush = time.monotonic()

    def _load(self) -> None:
        """يقرأ خبّاءَ القرص مرّةً واحدة. ملفٌّ فاسد أو من نموذجٍ آخر يُهمَل بلا ضجيج — يُعاد حسابه."""
        if self._loaded:
            return
        self._loaded = True
        path = self._cache_file
        if path is None or not path.is_file():
            return
        try:
            with np.load(path, allow_pickle=False) as data:
                if str(data["tag"]) != CACHE_TAG:
                    return
                keys = [str(k) for k in data["keys"]]
                vectors = np.asarray(data["vectors"], dtype=np.float32)
            if vectors.ndim != 2 or vectors.shape != (len(keys), EMBED_DIM) or not np.isfinite(vectors).all():
                return
            for key, row in zip(keys, vectors, strict=True):
                self._cache[key] = row.copy()
        except Exception:
            self._cache.clear()

    def _write(self) -> None:
        path = self._cache_file
        if path is None:
            return
        items = list(self._cache.items())[-CACHE_MAX:]
        if not items:
            # نُسي كلُّ ما فيه: يبقى الملفُّ القديم وحده كاذباً — يُزال
            path.unlink(missing_ok=True)
            return
        temp = path.with_name(path.stem + ".tmp.npz")
        try:
            np.savez(
                temp,
                tag=np.array(CACHE_TAG),
                keys=np.array([k for k, _ in items], dtype=str),
                vectors=np.stack([v for _, v in items]).astype(np.float32),
            )
            # استبدالٌ ذرّي: انقطاعٌ في منتصف الكتابة لا يترك ملفاً ناقصاً يُقرأ بعده
            temp.replace(path)
        except Exception:
            temp.unlink(missing_ok=True)

    async def flush(self) -> None:
        """يكتب ما لم يُكتَب — يُنادى حين يُغلَق التطبيق، وتلقائياً كلَّ `FLUSH_EVERY` جديداً."""
        if self._cache_file is None or self._pending == 0:
            return
        self._pending = 0
        self._last_flush = time.monotonic()
        await asyncio.to_thread(self._write)

    async def embed(self, text: str, *, cache_key: str | None = None) -> Vec | None:
        """متجهُ معنى النصّ، أو `None` إن تعثّر الجسر — لا استثناء يصعد أبداً.

        وتعثّر جسرٍ واحد لا يجوز أن يُسقط نبضةً كاملة، فكلُّ عطبٍ هنا معلومٌ
        ومُمسَك، كما في `HexagonAccelerator.similarities`.
        """
        key = cache_key if cache_key is not None else text
        if not self._loaded:
            await asyncio.to_thread(self._load)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        async with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached
            try:
                raw = await asyncio.to_thread(self._bridge.embed, text)
                out = np.frombuffer(bytes(raw), dtype="<f4")
                if out.size != EMBED_DIM:
                    return None
                vector = np.asarray(out, dtype=np.float32).copy()
            except Exception:
                return None
            self._cache[key] = vector
            self._pending += 1
        if self._pending >= FLUSH_EVERY or (
            self._pending and time.monotonic() - self._last_flush >= FLUSH_AFTER_S
        ):
            await self.flush()
        return vector

    def forget(self, cache_key: str) -> None:
        """يُنسي متجهاً مخبَّأً — لمن غيّر نصّ موضوعه (حقيقةٌ عُدِّلت مثلاً)."""
        if self._cache.pop(cache_key, None) is not None:
            self._pending += 1  # يُكتَب غيابُه فلا يعود من القرص

    @property
    def details(self) -> str:
        try:
            return str(self._bridge.details())
        except Exception:
            return "تعثّر الاستعلام عن الجسر"


_probe_lock = threading.Lock()
_probed: Embedder | None = None
_probed_absent = False


def _probe_once() -> Embedder | None:
    """يفتح الجسر **مرّةً واحدة** مهما تزاحم النداء — الفحصُ كلُّه تحت القفل.

    `TextEmbedder.available()` تبني جلسةً بنموذجٍ من ١٣٥ ميغابايت: نداءان أوّلان متزامنان كانا يبنيان
    جلستين معاً (وتُرمى إحداهما). فالبناءُ الواحد شرطٌ لا حظّ.
    """
    global _probed, _probed_absent
    with _probe_lock:
        if _probed is not None or _probed_absent:
            return _probed
        bridge = _android_bridge()
        if bridge is None:
            _probed_absent = True
            return None
        folder = android_files_dir()
        _probed = Embedder(bridge, folder / CACHE_FILE if folder is not None else None)
        return _probed

async def best_embedder() -> Embedder | None:
    """جسرُ التضمين إن كنّا في الجوال وتوفّر فعلاً، وإلا `None` صراحةً.

    والحراسة لازمة: عتادٌ وأصولٌ قد تغيب (لم يُبنَ نموذج `embed-model` مثلاً)،
    وغيابُها لا يجوز أن يُسقط دماغ زبير — فقط يُسقط هذا المصدر الثالث للفهم،
    ويبقى المطابقُ الدقيق والتعميمُ الإملائي كما كانا.
    """
    if _probed is not None:
        return _probed
    if _probed_absent:
        return None
    return await asyncio.to_thread(_probe_once)


def reset_embedder() -> None:
    """يُنسي الاختيار المحفوظ — للاختبارات وحدها."""
    global _probed, _probed_absent
    with _probe_lock:
        _probed = None
        _probed_absent = False


__all__ = [
    "BRIDGE_CLASS",
    "CACHE_FILE",
    "CACHE_TAG",
    "EMBED_DIM",
    "Embedder",
    "best_embedder",
    "cosine",
    "reset_embedder",
]
