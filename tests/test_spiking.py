"""————— اختبار الخلايا النبضية —————

الخلية النبضية أسهل ما يُزوَّر في مشروع كهذا: يكفي أن تقارن رقماً بعتبة وتسمّي
النتيجة «نبضة». والفرق الحقيقي بين النبضي والمعدّلي **زمني**، ولذلك أكثر ما يُختبر
هنا هو ما لا يستطيعه المقارِن بعتبة بحال:

  ١) أن يتراكم الخافت المُلحّ حتى يعبر  (تكامل)
  ٢) وألّا يتراكم الخافت المتباعد أبداً  (تسريب)
  ٣) وألّا يعبر القويّ أسرع من حدٍّ مهما اشتدّ  (جموح)

والثلاثة تُقاس بالميلي ثانية الحقيقية لا بعدد الاستدعاءات.
"""

from __future__ import annotations

import json
import math

import numpy as np
from conftest import newborn

from zubair.brain.core.senses import RawFrame
from zubair.brain.core.spiking import LIF_DEFAULTS, LifLayer, LifNeuron
from zubair.brain.core.types import Interoception
from zubair.brain.lobes.thalamus import MODALITIES, StreamSalience, Thalamus

T0 = 1_700_000_000_000


def awake(**over: float) -> Interoception:
    values = {
        "arousal": 1, "fatigue": 0, "curiosity": 0.3,
        "familiarity": 0.4, "boredom": 0, "confidence": 0.4,
    }
    values.update(over)
    return Interoception(**values)


# ————— الخلية وحدها —————


def test_لا_تُطلق_دون_الحدّ_وتُطلق_عنده() -> None:
    cell = LifNeuron()
    assert cell.charge(0.05, T0) is False, "شحنة دون العتبة لا تُطلق"
    assert cell.spike_count == 0

    loud = LifNeuron()
    assert loud.charge(0.5, T0) is True, "وشحنة فوقها تُطلق فوراً"
    assert loud.spike_count == 1
    assert loud.potential == LIF_DEFAULTS.reset, "وتعود إلى راحتها بعد الإطلاق"


def test_التكامل_الخافت_المُلحّ_يعبر() -> None:
    cell = LifNeuron()
    faint = 0.025  # أقلّ من ثلث العتبة
    fired_at = -1

    for i in range(12):
        if cell.charge(faint, T0 + i * 50) and fired_at < 0:
            fired_at = i

    assert fired_at > 0, f"عبر بعد تراكم (عند النبض رقم {fired_at})"
    assert fired_at >= 2, "ولم يعبر من أول نبضة: لو عبر لما كان تراكماً"
    assert cell.spike_count >= 1


def test_التسريب_الشحنات_نفسها_متباعدةً_لا_تتراكم() -> None:
    cell = LifNeuron()
    faint = 0.025

    # نفس العدد ونفس الشدّة، والفارق الوحيد أن بينها عشر ثوانٍ
    for i in range(12):
        cell.charge(faint, T0 + i * 10_000)

    assert cell.spike_count == 0, (
        "ما تسرّب لا يتراكم — وهذا ما يفرّق الخلية النبضية من المقارِن بعتبة"
    )
    assert cell.potential < 0.03, f"ولا يبقى في جهدها إلا آخر شحنة ({cell.potential:.4f})"


def test_الجموح_مؤثّر_ثابت_لا_يُغرق_القشرة() -> None:
    cell = LifNeuron()
    spikes = 0
    # ثانية كاملة من دخل أقصى، عشرون مرة في الثانية
    for i in range(20):
        if cell.charge(1, T0 + i * 50):
            spikes += 1

    ceiling = 1000 / LIF_DEFAULTS.refractory_ms
    assert spikes <= ceiling, (
        f"التردّد له سقف ({spikes} نبضة في الثانية، والسقف {ceiling:.1f})"
    )
    assert spikes >= 4, "ومع ذلك يمرّ بمعدّل معتبر"


def test_ترميز_التردّد_الأقوى_ينبض_أكثر() -> None:
    strong = LifNeuron()
    weak = LifNeuron()
    for i in range(20):
        strong.charge(1, T0 + i * 50)
        weak.charge(0.02, T0 + i * 50)
    end = T0 + 1000
    fast = strong.rate_hz(end, 1000)
    slow = weak.rate_hz(end, 1000)

    assert fast > slow, f"القويّ أعلى تردّداً ({fast:.1f} مقابل {slow:.1f} هرتز)"
    assert slow > 0, "والضعيف يصل أيضاً، لكن أبطأ"


def test_رفع_العتبة_إغلاقٌ_من_فوق() -> None:
    cell = LifNeuron()
    cell.set_threshold(0.9)
    assert cell.charge(0.5, T0) is False, "نصف الشدّة لا يعبر عتبةً مرفوعة"

    cell.set_threshold(0.08)
    assert cell.charge(0.5, T0 + 5000) is True, "وتُفتح فيعبر ما كان يُردّ"


def test_الطبقة_النبضية_تُخرج_أصفاراً_وآحاداً_لا_كسوراً() -> None:
    layer = LifLayer(4)
    layer.charge(0, 0.9, T0)
    layer.charge(2, 0.01, T0)
    out = layer.spikes(T0, 5000)

    assert len(out) == 4
    for value in out:
        assert value in (0, 1), f"صفرٌ أو واحد ({value})"
    assert out[0] == 1, "القويّة أطلقت"
    assert out[2] == 0, "والضعيفة لا"


def test_لا_تنهار_على_لحظات_أو_شحنات_شاذّة() -> None:
    cell = LifNeuron()
    cell.charge(math.nan, T0)
    cell.charge(-5, T0 + 10)
    cell.charge(math.inf, math.nan)
    cell.charge(0.5, T0 - 99999)
    assert math.isfinite(cell.potential), f"جهدٌ منتهٍ ({cell.potential})"
    assert cell.potential >= 0


def test_جهدها_وسجلّ_إطلاقها_يُحفظان_ويُستعادان() -> None:
    cell = LifNeuron()
    for i in range(6):
        cell.charge(0.05, T0 + i * 40)
    saved = json.loads(json.dumps(cell.save()))

    restored = LifNeuron()
    restored.load(saved)
    assert restored.spike_count == cell.spike_count
    assert abs(restored.potential - cell.potential) < 1e-9

    broken = LifNeuron()
    broken.load({"v": math.nan, "recent": "x"})
    assert math.isfinite(broken.potential), "وحالة عطبة تُترك ولا تُسقط الخلية"


# ————— في المهاد —————


def test_المهاد_يُمرّر_ما_ألحّ_ويردّ_ما_ومض() -> None:
    streams = StreamSalience(vision=0.03, hearing=None)

    insistent = Thalamus()
    for i in range(14):
        insistent.excite("vision", 0.03, T0 + i * 50)
    passed_insistent = insistent.relay(streams, awake(), 1, T0 + 700).passed["vision"]

    fleeting = Thalamus()
    for i in range(14):
        fleeting.excite("vision", 0.03, T0 + i * 10_000)
    passed_fleeting = fleeting.relay(streams, awake(), 1, T0 + 140_000).passed["vision"]

    assert passed_insistent is True, "المنظر الخافت الدائم يبلغ قشرته"
    assert passed_fleeting is False, "والخافت الوامض لا يبلغها ولو تكرّر أربع عشرة مرة"


# (حُذف 2026-10-13 «كلامك يمرّ من أول كلمة»: خليّةُ الكلام كانت تمرّ دائماً ولا يقرأ مرورَها أحد — حُذفت مع خليّة الجسد.)


def test_النعاس_يرفع_العتبة_والإلحاح_يخترقها() -> None:
    drowsy = awake(arousal=0.15)
    thalamus = Thalamus()

    # العتبة تُضبَط في النبضة وتسري على ما بعدها، فتُقرأ نتيجتها في النبضة
    # التالية — كما أن انتباهك الآن يحكم ما يصلك بعد لحظة لا ما وصلك قبلها.
    thalamus.relay(StreamSalience(), drowsy, 0.15, T0)

    thalamus.excite("vision", 0.2, T0 + 100)
    once = thalamus.relay(StreamSalience(vision=0.2), drowsy, 0.15, T0 + 150)
    assert once.passed["vision"] is False, "ومضةٌ واحدة لا توقظه"

    for i in range(10):
        thalamus.excite("vision", 0.2, T0 + 200 + i * 40)
    kept = thalamus.relay(StreamSalience(vision=0.2), drowsy, 0.15, T0 + 650)
    assert kept.passed["vision"] is True, "وإلحاحُها يوقظه"


def test_حالة_الخلايا_تُحفظ_مع_المهاد() -> None:
    thalamus = Thalamus()
    for i in range(5):
        thalamus.excite("vision", 0.03, T0 + i * 50)
    saved = json.loads(json.dumps(thalamus.save()))
    assert len(saved["cells"]) == len(MODALITIES), "خلية لكل مجرى"

    restored = Thalamus()
    restored.load(saved)
    restored.excite("vision", 0.03, T0 + 250)
    decision = restored.relay(StreamSalience(vision=0.03), awake(), 1, T0 + 300)
    assert decision.passed["vision"] is True, "يكمل التراكم من حيث وقف قبل الإغلاق"

    # ودماغ محفوظ قديم بلا خلايا يُقرأ ولا يُرفض
    old = {k: v for k, v in saved.items() if k != "cells"}
    legacy = Thalamus()
    legacy.load(old)
    assert legacy.relay(StreamSalience(), awake(), 1, T0).passed == {"vision": False, "hearing": False}

    # ودماغٌ حُفظ بأربع خلايا (البصر والسمع والجسد والكلام، قبل 2026-10-13): يُقرأ منه الأوّلان بموضعهما
    four = dict(saved, cells=[*saved["cells"], saved["cells"][1], saved["cells"][1]])
    migrated = Thalamus()
    migrated.load(four)
    migrated.excite("vision", 0.03, T0 + 250)
    assert migrated.relay(StreamSalience(vision=0.03), awake(), 1, T0 + 300).passed["vision"] is True, (
        "خليّةُ البصر تكمل تراكمها من دماغٍ بأربع خلايا"
    )


# ————— في الدماغ كاملاً —————


def faint_scene() -> RawFrame:
    size = 96
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = 22
    rgba[:, :, 1] = 22
    rgba[:, :, 2] = 26
    rgba[:, :, 3] = 255
    # بقعة صغيرة أفتح قليلاً من الخلفية: بروزها نحو ٠٫٠١ — عُشر العتبة
    rgba[46:51, 46:51, 0] = 40
    rgba[46:51, 46:51, 1] = 40
    rgba[46:51, 46:51, 2] = 46
    return RawFrame(width=size, height=size, rgba=rgba.reshape(-1))


async def test_ما_يومض_أمام_عينه_لا_يصل_وعيه_وما_يدوم_يصل() -> None:
    glimpse = await newborn(0x4B1C)
    glimpse.see(faint_scene(), T0)
    brief = await glimpse.hear("شو هذا؟", T0 + 20)
    saw_brief = any(step.lobe == "inferotemporal" for step in brief.trace)
    assert saw_brief is False, "ومضةٌ خافتة لا تبلغ قشرته فلا يُعالجها أصلاً"

    stared = await newborn(0x4B1C)
    for i in range(16):
        stared.see(faint_scene(), T0 + i * 50)
    long = await stared.hear("شو هذا؟", T0 + 850)
    saw_long = any(step.lobe == "inferotemporal" for step in long.trace)
    assert saw_long is True, "ونصف ثانية من النظر إليها يُبلغها"


# (حُذف 2026-10-13 «أثر النبضة يُري الأب تردّد نبض حواسّه»: التردّدُ كان سطرَ أثرٍ لا يقرؤه قرار — حُذف من المهاد.)


async def test_المنظر_الواضح_يمرّ_من_أول_إطار() -> None:
    zubair = await newborn(0x11AA)
    size = 96
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = 22
    rgba[:, :, 1] = 22
    rgba[:, :, 2] = 26
    rgba[:, :, 3] = 255
    ys, xs = np.mgrid[0:size, 0:size]
    disc = (xs - 48) ** 2 + (ys - 48) ** 2 <= 576
    rgba[disc, 0] = 235
    rgba[disc, 1] = 60
    rgba[disc, 2] = 50
    apple = RawFrame(width=size, height=size, rgba=rgba.reshape(-1))

    zubair.see(apple, T0)
    await zubair.hear("هذه تفاحة", T0 + 30)
    assert zubair.metrics.objects_seen == 1, "إطارٌ واحد بارز يكفي ليربط الشكل بالاسم"
