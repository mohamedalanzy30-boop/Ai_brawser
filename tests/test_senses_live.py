"""الفصوص الستة الحسّية والغريزية، بمدخلاتٍ حقيقية عبر `Zubair` كاملاً — لا فصٌّ وحده.

جذع الدماغ، المهاد، القشرة البصرية، القشرة السمعية، القشرة الحسية الجسدية،
القشرة تحت الصدغية. كلّ اختبارٍ هنا يمرّ بالأبواب العامة (`hear`/`see`/`look_at`/
`listen`/`feel`) التي يستدعيها التطبيق، لا بمُنشئ الفصّ نفسه.

وآخرُ اختباراتها يشغّل مدخل الجوال الحقيقي (`android_boot.request`) في عمليةٍ
مستقلة بمنزلٍ معزول — فلا يمسّ دماغَ الأب المحفوظ ولا يلوّث حالة `STATE` العامة
لبقية الاختبارات.

وما يصل من الجوال: `listen` و`feel` توصلهما `Senses.kt` عبر `android_boot.sense_audio` و
`sense_body` (اختبارُهما في `test_android_senses.py`)، و`look_at` تصله صورُ المقالات
عبر `/api/see`. وما لا يصل: **الكاميرا** — لا صلاحيةَ ولا كودَ، فالبصرُ الحيّ (`see` على
إطاراتٍ متتابعة) يُقاس هنا بالبابِ العام وحده. انظر `android/README.md`.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

from conftest import newborn
from test_perception import blank, circle, diagonals, noise, silence, square, tone
from test_spiking import faint_scene

from zubair.brain.core.senses import RawBody, RawTouch
from zubair.brain.lobes.auditory_cortex import FAMILIAR_AFTER

T0 = 1_700_000_000_000.0
ROOT = Path(__file__).resolve().parent.parent


# ————— جذع الدماغ: الغريزة واليقظة —————


async def test_الجذع_يخمّن_القصد_غريزياً_قبل_أي_تعلّم():
    z = await newborn(0x5E1F)

    def reflex(text: str):
        return z.brainstem.reflex_intent(z.lexicon.perceive(text, False))

    assert reflex("شو هذا؟").intent == "ASK"
    assert reflex("مرحبا").intent == "GREET"
    assert reflex("أحسنت").intent == "PRAISE"
    assert reflex("لا، هذا غلط").intent == "CORRECT"
    # سؤالٌ بعلامته أقوى من سؤالٍ بلا علامة
    assert reflex("شو هذا؟").strength > reflex("شو هذا").strength
    # والصمت لا قصد فيه
    silent = reflex("")
    assert (silent.intent, silent.strength) == ("UNKNOWN", 0.0)


async def test_يقظة_الجذع_تنزل_مع_الكلام_الرتيب_وتعود_بعودة_الأب():
    z = await newborn(0x5E1F)
    assert z.brainstem.arousal == 1.0
    clock = T0
    for i in range(40):
        await z.hear(f"كلام عادي {i}", clock)
        clock += 20_000
    assert z.brainstem.arousal < 0.3  # ناعس: ٤٠ رسالة رتيبة
    await z.hear("عدت", clock + 50 * 60_000)
    assert z.brainstem.arousal > 0.9  # عودة الأب توقظه


# ————— القشرة البصرية —————


async def test_البصرية_تفرّق_الفارغ_من_ذي_الشكل_والمظلم_من_الفارغ():
    z = await newborn(0x5E1F)
    empty, disc, tilted = z.see(blank()), z.see(circle()), z.see(diagonals())
    dark = z.see(blank(color=(0, 0, 0)))
    assert empty.salience < 1e-6 and not empty.dark  # لا بروز (يبقى ضجيجُ عائمٍ ~1e-9)
    assert disc.salience > 0.2 and not disc.dark
    assert tilted.salience > disc.salience  # المائل أبرز من الدائرة
    assert dark.dark  # ظلمةٌ لا فراغ


async def test_البصرية_تحسّ_بالحركة_بين_إطارين_لا_في_الأول_ولا_في_الثابت():
    z = await newborn(0x5E1F)
    first = z.see(circle(40, 48), T0)
    moving = z.see(circle(56, 48), T0 + 50)
    still = z.see(circle(56, 48), T0 + 100)
    assert first.motion == 0.0
    assert moving.motion > 0.1
    assert still.motion == 0.0


# ————— القشرة تحت الصدغية —————


async def test_تحت_الصدغية_لا_تعرف_قبل_التعلّم_ثم_تعرف_الشيء_مزاحاً_وباهتاً():
    z = await newborn(0x5E1F)
    assert z.see(circle()).recognized is None
    look = z.look_at("تفاحة", circle(), T0)
    assert look.learned and look.knew is None and look.known_count == 1

    same = z.see(circle(), T0 + 100).recognized
    moved = z.see(circle(58, 44), T0 + 200).recognized
    paler = z.see(circle(48, 48, 26, (200, 90, 80)), T0 + 300).recognized
    assert same and same.name == "تفاحة" and same.similarity > 0.95
    assert moved and moved.name == "تفاحة"
    assert paler and paler.name == "تفاحة"
    # شكلٌ غريبٌ عنها لا يُسمّى تفاحة
    assert z.see(diagonals(), T0 + 400).recognized is None


async def test_تحت_الصدغية_تفرّق_شكلين_سُمّيا_ولا_تتعلّم_من_العتمة():
    z = await newborn(0x5E1F)
    z.look_at("تفاحة", circle(), T0)
    z.look_at("مربع", square(), T0 + 100)
    seen_square, seen_circle = z.see(square(), T0 + 200), z.see(circle(), T0 + 300)
    assert seen_square.recognized and seen_square.recognized.name == "مربع"
    assert seen_circle.recognized and seen_circle.recognized.name == "تفاحة"

    dark = z.look_at("لا شيء", blank(color=(0, 0, 0)), T0 + 400)
    assert dark.dark and not dark.learned
    assert z.look_at("لا شيء", blank(), T0 + 500).learned is False  # مسطّحٌ كذلك


# ————— القشرة السمعية —————


async def test_السمعية_تصنّف_الصمت_والصوت_والضجيج_وتقدّر_النبرة():
    z = await newborn(0x5E1F)
    quiet = z.listen(silence(), T0)
    voice = z.listen(tone(150), T0 + 100)
    hiss = z.listen(noise(), T0 + 200)
    assert (quiet.kind, quiet.loudness) == ("صمت", 0.0)
    assert voice.kind == "صوت بشري" and voice.pitch_hz is not None
    assert abs(voice.pitch_hz - 150) < 15
    assert hiss.kind == "ضجيج" and hiss.pitch_hz is None


async def test_السمعية_تألف_النبرة_المكرّرة_وتنكر_الغريبة():
    z = await newborn(0x5E1F)
    for i in range(FAMILIAR_AFTER):
        z.listen(tone(150), T0 + i * 200)
    father, stranger = z.listen(tone(150), T0 + 5000), z.listen(tone(320), T0 + 5200)
    assert father.familiarity > 0.9
    assert stranger.familiarity < 0.2


# ————— القشرة الحسية الجسدية —————


async def test_الجسدية_تفرّق_النقرة_والضغط_والمسح_ولكلٍّ_قيمةٌ_فطرية():
    z = await newborn(0x5E1F)
    still = RawBody(accel=(0, 0, 9.81), lux=200)
    tap = z.feel(RawTouch(0.5, 0.5, 0.3, 80), still)
    press = z.feel(RawTouch(0.5, 0.5, 0.6, 900), still)
    stroke = z.feel(RawTouch(0.8, 0.5, 0.3, 120), still)
    none = z.feel(None, still)
    assert (tap.kind, press.kind, stroke.kind, none.kind) == ("نقرة", "ضغط", "مسح", "لا لمس")
    assert press.intensity > tap.intensity
    assert stroke.valence > press.valence > 0  # المسح أحبّ إليه، والكلّ موجب
    assert none.valence == 0.0


async def test_الجسدية_تخيفه_الهزّة_العنيفة_لا_اللمسة_اللطيفة():
    z = await newborn(0x5E1F)
    z.feel(RawTouch(0.4, 0.5, 0.2, 100), RawBody(accel=(0, 0, 9.81), lux=300))
    fear_after_gentle = z.mood.basic["خوف"]
    result = None
    for i in range(8):
        sign = 1 if i % 2 == 0 else -1
        result = z.feel(None, RawBody(accel=(18 * sign, 14 * sign, 9.81), lux=300))
    assert fear_after_gentle == 0.0
    assert result is not None and result.valence < -0.5
    assert z.mood.basic["خوف"] > 0.3


# ————— المهاد —————


async def test_المهاد_يحجب_الومضة_العابرة_ويمرّر_النظر_المُلحّ_ويحجبه_عن_الناعس():
    def reached(out) -> bool:
        return any(step.lobe == "inferotemporal" for step in out.trace)

    # ومضةٌ خافتة واحدة: تتسرّب قبل أن تعبر
    z = await newborn(0x4B1C)
    z.see(faint_scene(), T0)
    assert not reached(await z.hear("شو هذا؟", T0 + 20))

    # ١٦ إطاراً خافتاً متتابعاً: يتراكم البروز حتى يعبر
    z = await newborn(0x4B1C)
    for i in range(16):
        z.see(faint_scene(), T0 + i * 50)
    out = await z.hear("شو هذا؟", T0 + 850)
    assert reached(out)
    assert any(s.lobe == "thalamus" and "ما يراه" in s.note for s in out.trace)

    # وهو ناعس (يقظته ٠٫٢): العتبة أعلى فلا يعبر النظرُ نفسه
    z = await newborn(0x4B1C)
    for i in range(60):
        await z.hear(f"كلام عادي {i}", T0 + i * 5000)
    assert z.brainstem.arousal < 0.3
    for i in range(16):
        z.see(faint_scene(), T0 + 400_000 + i * 50)
    assert not reached(await z.hear("شو هذا؟", T0 + 400_850))


async def test_المنظر_الواضح_يعبر_المهاد_من_أول_إطار_فيُربط_باسمٍ_يُقال():
    z = await newborn(0x11AA)
    z.see(circle(), T0)
    await z.hear("هذه تفاحة", T0 + 30)
    assert z.metrics.objects_seen == 1


async def test_ما_يراه_ليلاً_لا_يُربَط_باسم():
    z = await newborn(0x11AA)
    z.see(blank(color=(0, 0, 0)), T0)
    await z.hear("هذه تفاحة", T0 + 30)
    assert z.metrics.objects_seen == 0


# ————— مسار الجوال الحقيقي —————

# يُشغَّل في عمليةٍ مستقلة: `android_boot` يحمل حالةً عامة (خيطاً وحلقةً)، ومنزلٌ معزول
# يمنع أي مساسٍ بدماغ الأب المحفوظ في `~/.zubair`.
_PHONE_SCRIPT = textwrap.dedent(
    """
    import base64, json, os, sys, tempfile, time
    from urllib.parse import urlencode

    home = tempfile.mkdtemp(prefix="zubair-phone-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    sys.path.insert(0, {tests!r})
    from test_perception import blank, circle
    from zubair import android_boot

    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.1)

    def post(path, fields):
        body = urlencode(fields).encode()
        status, _h, payload = android_boot.request(
            "POST", android_boot.ORIGIN + path, "application/x-www-form-urlencoded", body)
        return status, json.loads(bytes(payload))

    def pixels(frame, name):
        return {{"name": name, "width": frame.width, "height": frame.height,
                 "pixels": base64.b64encode(bytes(frame.rgba)).decode("ascii")}}

    from zubair.web.app import STATE
    out = {{"ready": android_boot.is_ready(), "failure": android_boot.failure()}}
    out["say"] = [post("/api/say", {{"text": t}})[0] for t in ("شو هذا؟", "مرحبا", "أحسنت")]
    out["see"] = post("/api/see", pixels(circle(), "تفاحة"))[0]
    out["see_dark"] = post("/api/see", pixels(blank(color=(0, 0, 0)), "عتمة"))[0]
    bad = post("/api/see", {{"name": "x", "width": 4, "height": 4,
                            "pixels": base64.b64encode(b"123").decode()}})
    out["see_bad"] = [bad[0], "ما وصلني منظرٌ صحيح" in json.dumps(bad[1], ensure_ascii=False)]
    child = STATE.require()
    seen = child.see(circle(50, 46)).recognized
    out["knows"] = seen.name if seen else None
    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
)


def test_مسار_الجوال_يوصل_الكلام_والنظر_إلى_الفصوص_ويردّ_الفاسد():
    script = _PHONE_SCRIPT.format(tests=str(ROOT / "tests"))
    done = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=240,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    out = json.loads(line[len("RESULT") :])
    assert out["ready"] is True and out["failure"] == ""
    assert out["say"] == [200, 200, 200]
    assert out["see"] == 200 and out["see_dark"] == 200
    assert out["see_bad"] == [200, True]  # يُردّ بجملةٍ للأب لا برمز عطب
    assert out["knows"] == "تفاحة"  # ما رآه عبر /api/see استقرّ في دماغ التطبيق الحيّ
