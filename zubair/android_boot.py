"""————— إقلاعُ زبير داخل تطبيق أندرويد: جسرٌ بلا مقبس —————

هذا الملف هو **نقطة الالتقاء الوحيدة** بين Kotlin وبايثون. تستدعيه
`MainActivity` عند الإقلاع، فيُقلع الدماغ في خيطٍ خلفي، ثم يمرّ كلُّ طلبٍ من
WebView إلى تطبيق Starlette **في العملية نفسها** — بلا خادمٍ ولا منفذٍ ولا
مقبسٍ أصلاً.

———— ولماذا بلا مقبس: علّةٌ قاسها الجهاز لا وثيقة ————

كان هنا خادم uvicorn على `127.0.0.1`، فسقط التطبيق على الجوال سقوطاً قاطعاً:

    PermissionError: [Errno 1] Operation not permitted
      at socket.__init__ … at _free_port

وأندرويد يمنع **إنشاء المقبس نفسه** من تطبيقٍ بلا `INTERNET` — المنعُ في
النواة عند `socket()`، ولا يفرّق بين المضيف المحلّي وغيره. فالظنّ بأن
«١٢٧٫٠٫٠٫١ لا يحتاج إذناً» كان خطأً، لا تفصيلاً.

وكان أمامَ العطب طريقان: أن يُضاف الإذن ويبقى الخادم، أو أن يسقط الخادم.
فسقط الخادم — وهو الأصحّ لا الأسهل:

  • **لا شيء يستمع.** لا منفذ يُخطَف، ولا تطبيقٌ آخر على الجهاز يستطيع أن
    يتكلّم مع دماغ زبير. الخادمُ المحلّي كان مفتوحاً لكلّ عمليةٍ على الجهاز؛
    هذا ليس مفتوحاً لأحد.
  • **ولا انتظار.** كان الإقلاع يستطلع منفذاً حتى يستقبل؛ صار حدثاً واحداً.
  • **والواجهة لا تتبدّل.** التطبيق نفسه (`web/app.py`) بقوالبه ومساراته هو
    الذي يُخدَم — على الحاسوب عبر uvicorn حقيقي، وعلى الجوال عبر هذا الجسر.
    فما يُختبَر هو ما يُشحَن.

———— وإذنُ الإنترنت أُضيف مع ذلك، ويُقال لا يُخفى ————

لأن تبويب «قراءة» يجلب مقالةً من ويكيبيديا (`brain/core/web.py`). فالتطبيق
يخرج إلى الشبكة **حين يضغط الأب «ابحث»، ولا يخرج في غير ذلك**. وقد كان
المنشور قبل اليوم أن التطبيق «بلا إذن إنترنت» — وكان ذلك يكسر ميزةً مشحونة
وسقوطَ الإقلاع معاً.

———— وحدٌّ باقٍ: `uvicorn` ما زالت في التبعيات ————

لا يستعملها هذا المسار، لكنّ `zubair serve` على الحاسوب يستعملها. وهي بايثون
خالص فلا تُكلّف الحزمة امتداداً أصلياً.
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import json
import math
import threading
from collections.abc import Callable
from typing import Any

#: المضيف الوهمي الذي تراه الصفحة. لا يُحَلّ في DNS بحال: كلُّ طلبٍ إليه
#: يُعترَض في Kotlin ويُمرَّر إلى هنا. وهو `https` كي تكون الصفحة سياقاً آمناً.
HOST = "zubair.local"
ORIGIN = f"https://{HOST}"

#: أقصى ما يُنتظَر لطلبٍ واحد. دورُ نومٍ أو بحثٌ في ويكيبيديا (مهلته ١٢ ثانية)
#: قد يطولان، والبديل عن المهلة تعليقٌ صامتٌ لا يفهمه الأب.
REQUEST_TIMEOUT = 180.0

_thread: threading.Thread | None = None
_loop: asyncio.AbstractEventLoop | None = None
_client: Any = None
_lifespan: asyncio.Task[Any] | None = None
_ready = threading.Event()
_failure: str | None = None


def start() -> None:
    """يُقلع الدماغ في خيطٍ خلفي إن لم يكن مُقلَعاً.

    تُستدعى من Kotlin، وهي **آمنةٌ عند التكرار**: أندرويد يُعيد بناء النشاط
    عند تدوير الشاشة أو تغيّر الإعدادات، ودماغٌ ثانٍ يعني أباً واحداً وطفلين.
    """
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _ready.clear()
    _thread = threading.Thread(target=_run, name="zubair-brain", daemon=True)
    _thread.start()
    atexit.register(stop)


def stop() -> None:
    """يُنهي دورة الحياة بهدوء.

    ولا تُستدعى من أندرويد: العملية هناك تموت دفعةً واحدة. وموضعُها هنا
    الحاسوب — مهمّةٌ معلّقة عند الخروج تطبع تحذيراً يقرؤه القارئ عطباً وليس
    بعطب.
    """
    global _lifespan
    if _loop is None or _lifespan is None or _loop.is_closed():
        return
    task, _lifespan = _lifespan, None
    _loop.call_soon_threadsafe(task.cancel)


def is_ready() -> bool:
    """أاستيقظ الدماغ؟ تُسأل من Kotlin قبل عرض الصفحة."""
    return _ready.is_set() and _failure is None


#: أقصى ما تنتظره الخدمةُ كتابةَ ما تأجّل قبل أن تنتهي — أندرويد لا يُمهل أكثر
FLUSH_TIMEOUT = 5.0


def flush() -> bool:
    """يكتب ما تأجّل من دماغه على القرص — تناديه `LifeService.kt` قبل أن تُقتَل العملية (مهلةُ الخدمة، أو
    سحبُ التطبيق من الأخيرة، أو انتهاؤها). يعود `True` إن كان مستيقظاً وكُتب، و`False` إن لم يكن ما يُكتَب له.

    ولا يرمي بحال: عطبٌ هنا يقع في `onDestroy` حيث لا أحد يقرؤه.
    """
    if not is_ready() or _loop is None or _loop.is_closed():
        return False
    try:
        return asyncio.run_coroutine_threadsafe(_flush(), _loop).result(FLUSH_TIMEOUT)
    except BaseException:
        return False


async def _flush() -> bool:
    from .web.app import STATE, _save_life_log

    child = STATE.child
    if child is None:
        return False
    async with STATE.lock:
        await child.flush()
        await _save_life_log()
    return True


def poke() -> None:
    """تبدّل حالُ الجهاز (وُصل الشاحن، انطفأت الشاشة…): تنبض حياتُه الآن لا بعد دقيقة — انظر `web/app.py:_life_loop`."""
    if not is_ready() or _loop is None or _loop.is_closed():
        return

    def _wake() -> None:
        from .web.app import STATE

        STATE.wake.set()

    _loop.call_soon_threadsafe(_wake)


def failure() -> str:
    """علّةُ التعثّر إن تعثّر — تُعرَض للأب بدل شاشةٍ بيضاء."""
    return _failure or ""


def request(method: str, url: str, content_type: str = "", body: bytes = b"") -> list[Any]:
    """طلبٌ واحد من WebView إلى تطبيق زبير — يُستدعى من Kotlin.

    يعيد `[الحال، الترويسات JSON، الجسد بايتات]`. والترويسات نصٌّ JSON لا
    قاموساً: تحويلُ القواميس عبر حدّ Chaquopy يُكلّف بلا فائدة، والطرفان
    يقرآن JSON أصلاً.

    ولا يرمي هذا النداء بحال: عطبٌ هنا يعني شاشةً بيضاء بلا خبر، فيُصاغ
    العطبُ استجابةً ٥٠٠ يراها الأب.
    """
    if not _ready.is_set():
        return _plain(503, "زبير ما استيقظ بعد.")
    if _failure is not None:
        return _plain(503, f"زبير ما قدر يستيقظ: {_failure}")

    assert _loop is not None
    try:
        future = asyncio.run_coroutine_threadsafe(
            _dispatch(method, url, content_type, _as_bytes(body)), _loop
        )
        status, headers, payload = future.result(REQUEST_TIMEOUT)
    except TimeoutError:
        return _plain(504, "طال التفكير أكثر من ثلاث دقائق، فقُطع.")
    # ولا شيء يخرج من هنا رمياً — أيّاً كان العطب
    except BaseException as error:
        return _plain(500, f"{type(error).__name__}: {error}")
    return [status, json.dumps(headers, ensure_ascii=False), payload]


def request_b64(method: str, url: str, content_type: str = "", body_b64: str = "") -> list[Any]:
    """كسابقتها، لكنّ الجسد يجيء وينصرف بترميز base64.

    ولها موضعان: الاختبار (حيث لا حدّ Kotlin يحوّل `byte[]`)، وأيّ نداءٍ يمرّ
    بجافاسكربت — وهي لا تحمل إلا نصّاً.
    """
    raw = base64.b64decode(body_b64) if body_b64 else b""
    status, headers, payload = request(method, url, content_type, raw)
    return [status, headers, base64.b64encode(payload).decode("ascii")]


# ————— الحواسّ: ما يلتقطه أندرويد ويصل الفصوص —————
#
# `Zubair.listen` و`Zubair.feel` كانتا بلا مُستدعٍ في الإنتاج: الفصّان سليمان
# ولا شيء يوصل إليهما (`tests/test_senses_live.py` يقيسهما بالبابِ العام).
# وهذان النداءان هما ذلك الوصل: يستدعيهما `Senses.kt` من خيطه هو (خيطُ الميكروفون
# وخيطُ الحسّ الجسدي)، لا من خيط الواجهة.
#
# **ولا يُنتظَر جوابهما**: حاسّةٌ تُوقف الخيطَ الذي يلتقط بها حتى يفرغ الدماغ
# منها تفقد ما بعدها. فيُجدوَل العملُ على حلقة الدماغ ويعود النداءُ فوراً، والمعنى:
# `True` قُبل فسيُعالَج، و`False` رُدّ ولن يُعالَج — إمّا لأن الدماغ لم يستيقظ، أو
# لأن الإدخال فاسد، أو لأن الدماغ منشغلٌ عنه.
#
# والانشغالُ يُردّ ولا يُصَفّ: `STATE.lock` يُمسَك طوال النومة وطوال البحث في
# ويكيبيديا (حتى ١٢ ثانية)، ومقاطعُ صوتٍ عمرُها ثوانٍ لا تصلح للمعالجة بعد
# انتهائهما — الأذنُ لا تسمع الأمسَ. وهذا يوافق تصميمَ `Zubair._fresh` نفسِه
# (`FRESH_MS`): ما قِدم لا يُحسَب.

#: أكثرُ ما يُنتظَر من أعمال الحسّ على الحلقة. فوقه يُهمَل الوارد: خيطُ التقاطٍ
#: أسرع من الدماغ لا يُبنى له طابورٌ لا ينتهي.
MAX_PENDING_SENSES = 8

_sense_pending = 0
_sense_gate = threading.Lock()


def sense_audio(sample_rate: Any, pcm: Any) -> bool:
    """مقطعُ صوتٍ من الميكروفون: PCM 16 بتّ أحاديّ (little-endian) → `Zubair.listen`.

    والبايتاتُ لا تُخزَّن ولا تخرج: تُحوَّل إلى عيّنات في [-1,1] وتُسلَّم للقشرة
    السمعية، وما يبقى من المقطع بعدها أرقامُ قوقعتها (علوّه ونبرته) لا الصوت.

    ويجيء المقطعُ نصَّ base64 من `Senses.kt` لا `byte[]`: Chaquopy يسلّم المصفوفةَ
    الجافية عنصراً عنصراً عبر JNI (`_as_bytes` تمرّ بها بحلقة)، وذاك أربعةُ آلاف
    نداءٍ لكل مقطع بمعدّل ثمانيةٍ في الثانية — والنصُّ يعبر الحدَّ مرّةً واحدة. ويُقبَل
    الاثنان (الاختبارُ يمرّر بايتاتٍ).
    """
    import numpy as np

    from .brain.core.senses import RawAudio

    try:
        rate = float(sample_rate)
        raw = base64.b64decode(pcm, validate=True) if isinstance(pcm, str) else _as_bytes(pcm)
    except (TypeError, ValueError):  # binascii.Error فرعٌ من ValueError
        return False
    # مقطعٌ أقصر من ٣٢ عيّنة لا يقرؤه `transduce_audio` أصلاً، وأطولُ من ثانيةٍ
    # ليس ما يُرسَل هنا (١٢٨ ملّي ثانية) — فالحدّان يقطعان الفاسد لا الحقيقي.
    if not 8_000 <= rate <= 48_000 or len(raw) % 2 or not 64 <= len(raw) <= 96_000:
        return False
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    audio = RawAudio(sample_rate=rate, samples=samples)
    return _sense(lambda child: child.listen(audio))


def sense_body(
    touched: Any,
    x: Any,
    y: Any,
    force: Any,
    duration_ms: Any,
    ax: Any,
    ay: Any,
    az: Any,
    lux: Any,
) -> bool:
    """لمسةٌ على الشاشة (إن كان إصبعٌ عليها) وحركةُ الجهاز وضوءُ محيطه → `Zubair.feel`.

    التسارعُ **بلا جاذبية** في x وy، وفي z مزيداً عليه ٩٫٨١: هذا ما يفترضه
    `transduce_body` (يطرح ٩٫٨١ من z ليجعل السكونَ صفراً). وجهازٌ يُسلَّم له
    تسارعٌ بجاذبيته يقرأ الجوالَ المحمولَ عمودياً هزّةً دائمة — فيخاف زبيرُ من
    كلّ مرّةٍ يرفع الأبُ جوّاله. وتلك مسؤولية `Senses.kt` (ينادي
    `TYPE_LINEAR_ACCELERATION`).

    والضوء سالبٌ إن لم يوجد مستقبِل.
    """
    from .brain.core.senses import RawBody, RawTouch

    try:
        values = [float(v) for v in (x, y, force, duration_ms, ax, ay, az, lux)]
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(v) for v in values):
        return False
    px, py, pforce, pduration, pax, pay, paz, plux = values
    touch = RawTouch(x=px, y=py, force=pforce, duration_ms=max(0.0, pduration)) if touched else None
    body = RawBody(accel=(pax, pay, paz), lux=None if plux < 0 else plux)
    return _sense(lambda child: child.feel(touch, body))


def _sense(work: Callable[[Any], object]) -> bool:
    global _sense_pending
    if not _ready.is_set() or _failure is not None or _loop is None:
        return False
    with _sense_gate:
        if _sense_pending >= MAX_PENDING_SENSES:
            return False
        _sense_pending += 1

    async def run() -> None:
        global _sense_pending
        try:
            from .web.app import STATE

            child = STATE.child
            # `locked()` ثم `async with` بلا انتظارٍ بينهما: لا يتسلّل أحدٌ في الفجوة
            if child is None or STATE.lock.locked():
                return
            async with STATE.lock:
                work(child)
        except Exception:
            # حاسّةٌ تتعثّر لا تُسقط الحلقة: الحلقةُ حلقةُ الدماغ كلِّه
            return
        finally:
            with _sense_gate:
                _sense_pending -= 1

    coroutine = run()
    try:
        asyncio.run_coroutine_threadsafe(coroutine, _loop)
    except RuntimeError:  # حلقةٌ أُغلقت: لا شيء يُعالِج
        coroutine.close()
        with _sense_gate:
            _sense_pending -= 1
        return False
    return True


# ————— ما تحت الحدّ: خيطٌ فيه حلقةٌ واحدة تحيا ما حيي التطبيق —————


def _run() -> None:
    """الخيط الخلفي: يبني الحلقة، ويُشغّل دورة حياة التطبيق، ثم يبقى."""
    global _loop, _client, _failure
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    _loop = loop
    try:
        import httpx

        from .web.app import app

        loop.run_until_complete(_startup(loop, app))
        # ————— لماذا httpx لا كتابةُ ASGI باليد —————
        #
        # `ASGITransport` هو نفسه ما تجري عليه اختبارات Starlette كلُّها: يبني
        # النطاق، ويُطعم الجسد، ويجمع الاستجابة على أصولها. وكتابةُ ذلك باليد
        # ثلاثون سطراً تُخطئ في التفاصيل التي لا تظهر إلا على الجهاز.
        _client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=ORIGIN,
            timeout=REQUEST_TIMEOUT,
        )
    # ويُقال للأب ولا يُبتلَع
    except BaseException as error:
        _failure = f"{type(error).__name__}: {error}"
        _ready.set()
        return
    _ready.set()
    loop.run_forever()


async def _startup(loop: asyncio.AbstractEventLoop, app: Any) -> None:
    """يُشغّل `lifespan` التطبيق وينتظر تمامَه.

    و`ASGITransport` لا يُشغّل دورةَ الحياة — وفيها يُخلَق زبير نفسه
    (`Zubair.create` في `web/app.py`). فبدونها تخرج كلُّ صفحةٍ فارغة.

    والمهمّة تبقى حيّة عمداً: `lifespan` مولّدٌ يُوقَف عند `yield`، وإنهاؤه
    يعني إغلاق ما فُتح.
    """
    global _lifespan
    incoming: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    started = asyncio.Event()
    trouble: list[str] = []

    async def receive() -> dict[str, Any]:
        return await incoming.get()

    async def send(message: dict[str, Any]) -> None:
        kind = message.get("type", "")
        if kind == "lifespan.startup.complete":
            started.set()
        elif kind == "lifespan.startup.failed":
            trouble.append(str(message.get("message", "")))
            started.set()

    scope = {"type": "lifespan", "asgi": {"version": "3.0", "spec_version": "2.0"}}
    life = loop.create_task(app(scope, receive, send))
    _lifespan = life
    await incoming.put({"type": "lifespan.startup"})

    # وإن مات التطبيق قبل أن يُبلّغ، فانتظارُ العلامة انتظارٌ إلى الأبد.
    waiting = loop.create_task(started.wait())
    done, _ = await asyncio.wait({waiting, life}, return_when=asyncio.FIRST_COMPLETED)
    if waiting not in done:
        waiting.cancel()
        life.result()  # يرمي علّةَ التطبيق كما هي إن كانت
        raise RuntimeError("انتهت دورة الحياة قبل أن يستيقظ زبير")
    if trouble:
        raise RuntimeError(trouble[0] or "تعثّرت دورة حياة التطبيق")


async def _dispatch(
    method: str, url: str, content_type: str, body: bytes
) -> tuple[int, dict[str, str], bytes]:
    assert _client is not None
    headers = {"content-type": content_type} if content_type else {}
    answer = await _client.request(
        method.upper(),
        url,
        content=body or None,
        headers=headers,
    )
    return answer.status_code, dict(answer.headers), answer.content


def _as_bytes(raw: Any) -> bytes:
    """————— بايتاتٌ حقيقية مهما جاء الجسد من Kotlin —————

    Chaquopy لا يُسلّم `byte[]` كائنَ `bytes`، بل مصفوفةً جافيةً تُشبه القائمة.
    وhttpx يفحص النوع فحصاً صريحاً: ما ليس `bytes` ولا `str` يُعدّ متكرِّراً،
    فيُبنى له مجرىً **متزامن**، فيرمي العميل غيرُ المتزامن:

        RuntimeError: Attempted to send an sync request with an AsyncClient

    وهذا ما وقع على الجوال بالضبط، ولم يقع في الاختبار لأن الاختبار يُمرّر
    بايتاتٍ حقيقية. فالتحويل هنا لا عند النداء.

    وبايتُ جافا **موقَّع** (‎-128..127‎)، و`bytes()` لا تقبل السالب — فيُطوى
    السالبُ إلى ما يقابله، وهو تمثيلُ البايت نفسه لا تحويلُ قيمة.
    """
    if isinstance(raw, bytes):
        return raw
    if isinstance(raw, (bytearray, memoryview)):
        return bytes(raw)
    if raw is None:
        return b""
    try:
        return bytes(raw)
    except (TypeError, ValueError):
        return bytes(int(item) & 0xFF for item in raw)


def _plain(status: int, text: str) -> list[Any]:
    body = text.encode("utf-8")
    headers = {"content-type": "text/plain; charset=utf-8", "content-length": str(len(body))}
    return [status, json.dumps(headers, ensure_ascii=False), body]
