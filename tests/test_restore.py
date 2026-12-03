"""————— حرّاس الاستعادة: ما يُفقد الدماغ صامتاً —————

أربعةُ أعطابٍ لا يظهر أثرُها في أيّ جواب: لا تُسقط التطبيق، ولا تُنقص درجةً في
ورقة، ولا يراها الأب. تعمل مرّةً عند فتح التطبيق فتغيّر الدماغ من تحت.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from zubair.brain.brain import Zubair
from zubair.brain.core.hunger import Appetite
from zubair.brain.core.net import Dense, softmax_cross_entropy_grad
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.tensor import Rng, vec
from zubair.brain.core.types import BRAIN_STATE_VERSION


@pytest.mark.parametrize("value", ["false", "no", "0", "لا", ["x"], 1, 1.0, {"a": 1}])
def test_لا_يُرفع_الإذن_إلا_بصوابٍ_صريح(value: object) -> None:
    """كان `bool(...)` يرفع الإذن بكل قيمةٍ صادقة — والنصّ «false» صادقٌ.

    وهذا العهدُ الذي يقوم عليه الرعي كلُّه: ما يدخل معرفةَ زبير بلا إذن أبيه
    ليس معرفةً بل تسلّل. فملفٌّ قديمٌ أو محرَّرٌ بيد لا يفتح البابَ صامتاً.
    """
    appetite = Appetite()
    appetite.load({"permitted": value})
    assert appetite.permitted is False, f"«{value!r}» رفعت الإذن"


def test_ويُرفع_بصوابٍ_صريح() -> None:
    appetite = Appetite()
    appetite.load({"permitted": True})
    assert appetite.permitted is True


def _first_steps(saved_steps: int) -> list[float]:
    """حجمُ أوّل ثلاث خطواتٍ بتدرّجٍ ثابت، مقسوماً على معدّل التعلّم."""
    source = Dense(4, 1, "none", Rng(1))
    state = source.save()
    state["steps"] = saved_steps
    layer = Dense(4, 1, "none", Rng(1))
    layer.load(state)

    grad = vec(1)
    grad[0] = 1.0
    ones = np.ones(4, dtype=np.float32)
    before = layer.w.copy()
    sizes = []
    for _ in range(3):
        layer.forward(ones)
        layer.backward(grad)
        layer.step(0.02)
        sizes.append(float(np.abs(layer.w - before).max() / 0.02))
        before = layer.w.copy()
    return sizes


def test_دماغٌ_استُعيد_يخطو_كما_يخطو_الوليد() -> None:
    """العزوم تُصفَّر عند الاستعادة، فوجب أن يُصفَّر عدّادُ الخطوات معها.

    وإلا قسم تصحيحُ انحياز Adam عزوماً صفرية على تصحيحٍ يناسب خطوةً ألفية،
    فتضخّمت الخطوة. قِيس قبل الإصلاح: الأولى ٣٫١٥× والخامسة ٥٫٧٨×.
    """
    newborn = _first_steps(0)
    restored = _first_steps(5000)
    for young, old in zip(newborn, restored, strict=True):
        assert old == pytest.approx(young, rel=0.02), f"خطوةٌ مضخَّمة: {old} مقابل {young}"


def test_ولا_تُقبَل_أوزانٌ_فاسدة_ولا_مبتورة() -> None:
    """نصفُ حالةٍ محمَّلة أسوأ من حالةٍ لم تُحمَّل: الأولى تبدو سليمة."""
    layer = Dense(4, 1, "none", Rng(1))
    fresh = layer.w.copy()

    layer.load({"in_dim": 4, "out_dim": 1, "w": [float("nan"), 1, 2, 3], "b": [0], "steps": 0})
    assert np.array_equal(layer.w, fresh), "قيمةٌ NaN دخلت الأوزان"

    layer.load({"in_dim": 4, "out_dim": 1, "w": [9, 9], "b": [0], "steps": 0})
    assert np.array_equal(layer.w, fresh), "كتلةٌ مبتورة حُمِّلت وبقيّتُها أصفار"


def test_وهدفٌ_خارج_المدى_يُرفَض_ولا_يُطرَح_من_غيره() -> None:
    """كانت الحراسة على القراءة وحدها: `-1` يقرأ حارساً ثم يطرح من الصنف الأخير."""
    probs = np.array([0.2, 0.3, 0.5], dtype=np.float32)
    for bad in (-1, 3, 99):
        with pytest.raises(ValueError):
            softmax_cross_entropy_grad(probs, bad, vec(3))


def test_ولا_يَنطق_بصورةٍ_ليست_له() -> None:
    """حارسا الكتابة يحرسان القراءة: الصورةُ تُطبَّع إلى مفتاحها أو تُردّ.

    كان الحفظ يشترط ذلك والاستعادة لا تشترطه. قِيس على حالةٍ مصنوعة:
    `pretty("قطه")` أعادت **«زرافة»**، وحُفظت إحدى وستّون صورةً لمفتاحٍ واحد
    والكتابةُ تقصّ إلى ثلاث.
    """
    from zubair.brain.core.text import Lexicon

    source = Lexicon()
    source.learn("قطه")
    state = source.save()
    crowd = [("زرافة", 99), *[(f"صوره{i}", 1) for i in range(60)]]
    state["surfaces"] = [("قطه", crowd)]

    lexicon = Lexicon()
    lexicon.load(state)
    assert lexicon.pretty("قطه") == "قطه", "نطق بصورةٍ لا تُطبَّع إلى مفتاحها"
    assert len(lexicon._surfaces.get("قطه", {})) <= 3

    # والصورةُ الصحيحة تمرّ كما كانت
    fair = Lexicon()
    fair.learn("قطه")
    kept = fair.save()
    kept["surfaces"] = [("قطه", [("قطة", 3)])]
    heir = Lexicon()
    heir.load(kept)
    assert heir.pretty("قطه") == "قطة"


def test_نسخةٌ_أحدث_تُرفض_ونسخةٌ_باطلة_تُرفض() -> None:
    """دماغٌ من مستقبلٍ لا يُقرأ بماضٍ، ورقمُ نسخةٍ لا معنى له يُردّ."""
    assert Zubair._migrate({"version": BRAIN_STATE_VERSION + 1}) is None
    assert Zubair._migrate({"version": 0}) is None
    assert Zubair._migrate({"version": "أول"}) is None


async def test_ومسارُ_الترقية_موجودٌ_قبل_أن_يُحتاج_إليه() -> None:
    """النسخة الحالية تمرّ بلا مرقٍّ، والاستعادة تبقى كما كانت.

    والسلسلة فارغةٌ اليوم لأن النسخة واحدة — وموضعُها معلومٌ فمن رفع النسخة
    كتب مرقّيه ولم يبحث عن مكان. وقبل هذا كان أوّلُ رفعٍ يمحو دماغ الأب.
    """
    child = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=True)
    await child.hear("القطة حيوان")
    raw = child.serialize()

    assert Zubair._migrate(json.loads(raw)) is not None

    heir = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=True)
    await heir.adopt(raw)
    assert heir.metrics.vocab > 0
