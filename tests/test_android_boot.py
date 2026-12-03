"""————— اختبار الجسر الذي يقوم مقام الخادم على الجوال —————

`android_boot` هو نقطةُ الالتقاء الوحيدة بين Kotlin وبايثون. ولا نستطيع أن
نختبر Kotlin هنا، لكنّ **النصف البايثوني يُختبر كاملاً**: أن يستيقظ الدماغ،
وأن يخدم الصفحة والأنماط، وأن يمرّر طلباً بجسدٍ متعدّد الأجزاء، وألّا يستيقظ
مرّتين إن أُعيد استدعاؤه.

وآخرُ اختبارٍ هنا هو الذي كان غائباً يوم سقط التطبيق على الجوال:

    PermissionError: [Errno 1] Operation not permitted  …  socket.__init__

فالجسر كان خادم uvicorn على `127.0.0.1`، وأندرويد يمنع إنشاء المقبس نفسه.
والاختبارات كانت تمرّ كلُّها على الحاسوب لأن الحاسوب يسمح بالمقابس — فما كان
العطبُ في الشيفرة وحدها، بل في أن **المقياس كان أرخى من الجهاز**.

فصار المنعُ نفسه اختباراً: تُشغَّل الدورةُ كاملةً في عمليةٍ يُمنع فيها الربطُ
والاستماع على عناوين الشبكة، فإن مرّت فلا شيء يستمع — منعاً لا ظنّاً.
"""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import textwrap

from zubair import android_boot


def _get(path: str) -> tuple[int, dict[str, str], bytes]:
    status, headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}{path}")
    return status, json.loads(headers), body


def test_قبل_الإقلاع_لا_يزعم_استعداداً() -> None:
    # يُشغَّل قبل الحاجز: الوحدة تستيقظ مرّةً واحدة، والترتيب هنا مقصود
    if not android_boot.is_ready():
        status, _, body = _get("/")
        assert status == 503, "يقول إنه لم يستيقظ بدل أن يرمي"
        assert "زبير" in body.decode("utf-8"), "ويقولها بالعربية"


def test_يخدم_صفحة_زبير_بلا_خادم(awake: None) -> None:
    status, headers, body = _get("/")
    assert status == 200
    assert "text/html" in headers["content-type"]
    page = body.decode("utf-8")
    assert "زبير" in page, "صفحةُ زبير لا صفحةٌ فارغة"
    assert "/static/bridge.js" in page, "والجسر مُحمَّلٌ قبل المنطق"


def test_ويخدم_الملفات_الساكنة(awake: None) -> None:
    """`StaticFiles` مُركَّبة داخل التطبيق، وهي أكثرُ ما يتعثّر بلا خادمٍ حقيقي."""
    status, _, body = _get("/static/app.js")
    assert status == 200
    assert b"fetch" in body, "app.js نفسه لا صفحةُ خطأ"

    status, _, body = _get("/static/bridge.js")
    assert status == 200
    assert b"ZubairBridge" in body


def test_ويمرّر_طلباً_بجسدٍ_متعدّد_الأجزاء(awake: None) -> None:
    """الجسدُ هو ما لا يستطيع `shouldInterceptRequest` حملَه — فمسارُه هذا.

    والصيغةُ نفسها التي يبنيها المتصفّح من `FormData`.
    """
    boundary = "----zubair"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="text"\r\n\r\n'
        "الشمس كبيرة\r\n"
        f"--{boundary}--\r\n"
    ).encode()

    status, headers, payload = android_boot.request(
        "POST",
        f"{android_boot.ORIGIN}/api/say",
        f"multipart/form-data; boundary={boundary}",
        body,
    )
    assert status == 200, payload.decode("utf-8", "replace")
    assert "application/json" in json.loads(headers)["content-type"]
    assert json.loads(payload), "جوابٌ فيه شيء"


def test_ويقبل_جسداً_كما_يُسلّمه_Chaquopy_لا_كما_يُسلّمه_الاختبار(awake: None) -> None:
    """————— الحارسُ الذي كشفه الجهازُ ولم يكشفه الحاسوب —————

    Chaquopy لا يُسلّم `byte[]` كائنَ `bytes` بل مصفوفةً جافيةً تُشبه القائمة،
    وبايتُها **موقَّع**. وhttpx كان يبني لها مجرىً متزامناً على عميلٍ غيرِ
    متزامن فيرمي — وكانت الشاشة تقول «لم يستجب الخادم» بلا سبب.

    فيُمرَّر هنا ما يُشبه ما يُمرّره الحدُّ: أعدادٌ لا بايتات، وفيها السالب.
    """
    body = (
        "--x\r\n"
        'Content-Disposition: form-data; name="text"\r\n\r\n'
        "الشمس كبيرة\r\n"
        "--x--\r\n"
    ).encode()
    # بايتُ جافا موقَّع: ما تجاوز ١٢٧ يجيء سالباً — والعربية كلُّها فوق ١٢٧
    java_style = [b - 256 if b > 127 else b for b in body]
    assert any(b < 0 for b in java_style), "الحالة المقصودة حاضرة فعلاً"

    status, headers, payload = android_boot.request(
        "POST",
        f"{android_boot.ORIGIN}/api/say",
        "multipart/form-data; boundary=x",
        java_style,  # type: ignore[arg-type]
    )
    assert status == 200, payload.decode("utf-8", "replace")
    assert "application/json" in json.loads(headers)["content-type"]


def test_وبترميز_base64_كما_تناديه_جافاسكربت(awake: None) -> None:
    status, _, payload = android_boot.request_b64("GET", f"{android_boot.ORIGIN}/")
    assert status == 200
    assert "زبير" in base64.b64decode(payload).decode("utf-8")


def test_ولا_يستيقظ_مرّتين(awake: None) -> None:
    """تدويرُ الشاشة يُعيد بناء النشاط — ودماغٌ ثانٍ يعني أباً واحداً وطفلين."""
    before = android_boot._thread
    android_boot.start()
    assert android_boot._thread is before, "الخيط هو هو — لا دماغَ ثانٍ"


def test_ولا_يفتح_منفذاً_ولا_يجرّ_خادماً() -> None:
    """الحارسُ الذي كان غائباً يوم سقط التطبيق على الجوال.

    تُشغَّل الدورةُ كاملةً في عمليةٍ يرمي فيها `bind` و`listen` على عناوين
    الشبكة. فإن مرّت، فلا شيء يستمع — لا ظنّاً بل منعاً.

    ———— ولمَ لم يُمنَع إنشاءُ المقبس نفسه، وهو موضعُ السقوط الأصلي ————

    لأن ذلك يمنع `asyncio` من العمل **على ويندوز وحده**: حلقتُه تبني أنبوبها
    الداخلي بـ`socket.socketpair()`، وويندوز ينفّذها على AF_INET بالمراوغة.
    وعلى أندرويد ولينكس تُنفَّذ على AF_UNIX، وهو غيرُ محكومٍ بإذن الإنترنت
    أصلاً. فمنعُ الإنشاء هنا يقيس ويندوز لا الجوال.

    والمقيس هو المقصود: العطبُ كان خادماً يفتح منفذاً، والحارسُ أن لا منفذ
    يُفتح ولا `uvicorn` تُستورَد في هذا المسار.

    وعمليةٌ منفصلة لا ترقيعٌ هنا: المنعُ يجب أن يسبق أوّل استيراد، وuvicorn
    مستوردةٌ في هذه العملية أصلاً من اختباراتٍ أخرى.
    """
    script = textwrap.dedent(
        """
        import socket, sys, time

        NETWORK = {socket.AF_INET, socket.AF_INET6}

        def is_self_pipe():
            # أنبوبُ `asyncio` الداخلي وحده يُستثنى، ويُعرَف بموضعه لا بنيّته:
            # إطارٌ داخل `socket.py` اسمُه `socketpair`. وكلُّ ربطٍ سواه — أيّاً
            # كان مصدره — يُمنع.
            frame = sys._getframe()
            while frame is not None:
                name = frame.f_code.co_name
                if name in ("socketpair", "_fallback_socketpair"):
                    if frame.f_code.co_filename.replace("\\\\", "/").endswith("/socket.py"):
                        return True
                frame = frame.f_back
            return False

        def refuse(name):
            original = getattr(socket.socket, name)
            def guard(self, *a, **k):
                if self.family in NETWORK and not is_self_pipe():
                    raise PermissionError(1, "%s على الشبكة ممنوع هنا" % name)
                return original(self, *a, **k)
            setattr(socket.socket, name, guard)

        refuse("bind")
        refuse("listen")

        from zubair import android_boot

        android_boot.start()
        deadline = time.monotonic() + 180
        while not android_boot.is_ready() and time.monotonic() < deadline:
            if android_boot.failure():
                sys.exit("تعثّر: " + android_boot.failure())
            time.sleep(0.05)
        if not android_boot.is_ready():
            sys.exit("ما استيقظ")

        status, _, body = android_boot.request("GET", android_boot.ORIGIN + "/")
        if status != 200:
            sys.exit("الحال %s: %s" % (status, body[:400].decode("utf-8", "replace")))
        if "زبير" not in body.decode("utf-8"):
            sys.exit("صفحةٌ بلا زبير")
        if "uvicorn" in sys.modules:
            sys.exit("جرّ الجسرُ uvicorn — وهي خادمٌ لا مكان له هنا")
        print("مرّت بلا منفذ")
        """
    )
    done = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, f"{done.stdout}\n{done.stderr}"
    assert "مرّت بلا منفذ" in done.stdout

