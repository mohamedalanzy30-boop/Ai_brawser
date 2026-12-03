"""وصلُ السمع واللمس بالجوال: `android_boot.sense_audio` و`android_boot.sense_body`.

هذان النداءان هما ما يستدعيه `Senses.kt` من خيوطه. تُختبَر هنا كما يناديهما
Kotlin — بأرقامٍ وبايتات، وبلا انتظار جواب — في عمليةٍ مستقلة بمنزلٍ معزول،
لأن `android_boot` يحمل حالةً عامة (خيطاً وحلقةً) ولا يُلوَّث بها غيرُه من الاختبارات.

وما لا يُختبَر هنا: `Senses.kt` نفسُه (ميكروفونٌ ومقياس تسارعٍ حقيقيان) — لا يجري
إلا على جهاز. انظر `android/README.md`.
"""

from __future__ import annotations

import functools
import json
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SCRIPT = textwrap.dedent(
    """
    import asyncio, base64, json, os, sys, tempfile, time
    import numpy as np

    home = tempfile.mkdtemp(prefix="zubair-senses-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home

    from zubair import android_boot

    out = {}

    def pcm(hz, amp, n=2048, rate=16000):
        t = np.arange(n) / rate
        wave = np.sin(2*np.pi*hz*t) + 0.5*np.sin(4*np.pi*hz*t) + 0.25*np.sin(6*np.pi*hz*t)
        return (np.clip(amp * wave / 1.75, -1, 1) * 32767).astype("<i2").tobytes()

    def b64(raw):
        return base64.b64encode(raw).decode("ascii")

    # قبل الإقلاع: يُردّ ولا يرمي
    out["before_boot"] = [android_boot.sense_audio(16000.0, pcm(150, 0.1)),
                          android_boot.sense_body(False, 0, 0, 0, 0, 0, 0, 9.81, -1)]

    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    out["ready"] = android_boot.is_ready()

    from zubair.web.app import STATE
    child = STATE.child

    def settle(check, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if check():
                return True
            time.sleep(0.02)
        return False

    # سمع: كلامٌ بمستوى ميكروفونٍ حقيقي
    out["hear_accepted"] = android_boot.sense_audio(16000.0, b64(pcm(180, 0.1)))  # كما يرسله Kotlin
    out["hear_arrived"] = settle(lambda: child._last_hearing is not None)
    heard = child._last_hearing.percept if child._last_hearing else None
    out["hear"] = [heard.kind, round(heard.pitch_hz)] if heard and heard.pitch_hz else [heard and heard.kind, None]

    # صمتُ غرفةٍ (ضجيج ميكروفون ٠٫٠٠٣) لا يُسمّى صوتاً
    child._last_hearing = None
    rng = np.random.default_rng(3)
    room = (rng.normal(0, 0.003, 2048) * 32767).astype("<i2").tobytes()
    android_boot.sense_audio(16000.0, room)
    settle(lambda: child._last_hearing is not None)
    out["room"] = child._last_hearing.percept.kind if child._last_hearing else None

    # لمس: نقرةٌ ثم إصبعٌ يمسح، بتسارعٍ ساكن (خطّيّ: صفرٌ في x وy، و٩٫٨١ في z)
    def feel_state():
        b = child._last_body
        return None if b is None else [b.percept.kind, round(b.percept.innate_valence, 2)]

    android_boot.sense_body(True, 0.5, 0.5, 0.3, 40, 0, 0, 9.81, 200)
    settle(lambda: child._last_body is not None)
    out["tap"] = feel_state()
    time.sleep(0.05)
    android_boot.sense_body(True, 0.5, 0.75, 0.3, 140, 0, 0, 9.81, 200)  # تحرّك ٠٫٢٥
    settle(lambda: child._last_body.percept.kind == "مسح")
    out["stroke"] = feel_state()
    android_boot.sense_body(False, 0, 0, 0, 0, 0, 0, 9.81, 200)
    settle(lambda: child._last_body.percept.kind == "لا لمس")
    out["released"] = feel_state()

    # جهازٌ يُحمَل ساكناً لا يفزعه، ويُهَزّ فيفزعه
    fear_before = child.mood.basic["خوف"]
    for i in range(8):
        sign = 1 if i % 2 == 0 else -1
        android_boot.sense_body(False, 0, 0, 0, 0, 18 * sign, 14 * sign, 9.81 + 3 * sign, 300)
        time.sleep(0.03)
    settle(lambda: child.mood.basic["خوف"] > fear_before)
    out["fear"] = [round(fear_before, 2), round(child.mood.basic["خوف"], 2)]

    # فاسدٌ يُردّ: عدّ فرديّ، ومعدّلٌ سخيف، وNaN، ونصّ، وbase64 فاسد
    out["bad"] = [
        android_boot.sense_audio(16000.0, b"\\x01\\x02\\x03"),
        android_boot.sense_audio(0.0, pcm(150, 0.1)),
        android_boot.sense_audio(16000.0, b""),
        android_boot.sense_audio("x", pcm(150, 0.1)),
        android_boot.sense_audio(16000.0, "###ليس base64###"),
        android_boot.sense_body(True, float("nan"), 0, 0, 0, 0, 0, 9.81, 1),
        android_boot.sense_body(True, "a", 0, 0, 0, 0, 0, 9.81, 1),
    ]

    # والدماغُ منشغلٌ: يُقبل النداءُ ثم يُهمَل العمل، ولا يُصَفّ ولا يُعطِّل
    child._last_hearing = None

    async def hold():
        async with STATE.lock:
            await asyncio.sleep(0.6)

    held = asyncio.run_coroutine_threadsafe(hold(), android_boot._loop)
    time.sleep(0.15)
    out["busy_accepted"] = android_boot.sense_audio(16000.0, b64(pcm(180, 0.1)))
    held.result(5)
    time.sleep(0.2)
    out["busy_processed"] = child._last_hearing is not None
    out["pending_after"] = android_boot._sense_pending

    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
)


@functools.cache
def _run() -> dict:
    done = subprocess.run(
        [sys.executable, "-c", _SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=240,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    return json.loads(line[len("RESULT") :])


def test_حواسه_تصل_الفصوص_كما_يناديها_Kotlin() -> None:
    out = _run()

    # قبل أن يستيقظ: يُردّ ولا يرمي
    assert out["before_boot"] == [False, False]
    assert out["ready"] is True

    # السمع: كلامٌ بنبرة ١٨٠ يُسمّى صوتاً بشرياً ويُقدَّر نبرُه، وصمتُ الغرفة صمت
    assert out["hear_accepted"] is True and out["hear_arrived"] is True
    assert out["hear"][0] == "صوت بشري" and abs(out["hear"][1] - 180) < 15
    assert out["room"] == "صمت"

    # اللمس: أول لمسةٍ نقرة (لا حركة بعد)، والإصبع الذي يتحرّك مسحٌ، والرفعُ لا لمس
    assert out["tap"][0] == "نقرة" and out["tap"][1] > 0
    assert out["stroke"][0] == "مسح" and out["stroke"][1] > out["tap"][1]
    assert out["released"] == ["لا لمس", 0.0]

    # والهزّةُ العنيفة تخيفه، وجهازٌ ساكنٌ لا يفعل
    fear_before, fear_after = out["fear"]
    assert fear_before == 0.0 and fear_after > 0.3

    # وفاسدُ الإدخال يُردّ كلُّه
    assert out["bad"] == [False] * 7


def test_ودماغٌ_منشغل_يُهمِل_الحسّ_ولا_يُكدِّس_طابوراً() -> None:
    out = _run()
    assert out["busy_accepted"] is True  # قُبل النداء…
    assert out["busy_processed"] is False  # …وأُهمل العمل: الأذنُ لا تسمع الأمس
    assert out["pending_after"] == 0  # ولا يبقى شيءٌ معلَّق
