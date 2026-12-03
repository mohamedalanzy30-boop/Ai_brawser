"""————— اختبار الانتباه الذاتي ولدونة العين —————

كلاهما يسهل ادّعاؤه ويصعب إثباته، فالمقياس هنا واحد في الاثنين: **أن يفعل الفصُّ
ما يستحيل بدونه**.

 الانتباه الذاتي: أن تُوزَن الكلمة الواحدة وزنين مختلفين بحسب جارتها. وهذا محالٌ
 على بوابةٍ تنظر إلى الكلمة وحدها، لأن مدخلها في الجملتين واحد بعينه.

 لدونة العين: أن يفقد الميلَ الذي لم يره. وهذا محالٌ على نوىً ثابتة.
"""

from __future__ import annotations

import json
import math

import numpy as np

from zubair.brain.core.attention import HEAD_DIM, SelfAttention
from zubair.brain.core.npu import cpu_compute
from zubair.brain.core.senses import RawFrame, transduce_vision
from zubair.brain.core.tensor import Rng, vec
from zubair.brain.core.text import Lexicon, Percept
from zubair.brain.core.types import DIMS, Interoception
from zubair.brain.lobes.thalamus import Thalamus
from zubair.brain.lobes.visual_cortex import ORIENTATIONS, VisualCortex

compute = cpu_compute()
INTERO = Interoception(
    arousal=1, fatigue=0, curiosity=0.3, familiarity=0.4, boredom=0, confidence=0.4
)


# ————— الانتباه وحده —————


def test_يبدأ_محايداً() -> None:
    attention = SelfAttention(DIMS.word, Rng(0x11))
    a = vec(DIMS.word)
    a[0] = 1
    a[5] = -0.5
    b = vec(DIMS.word)
    b[3] = 0.7

    out = attention.forward([a, b])
    assert len(out) == 2
    assert bool((np.abs(out[0] - a) < 1e-6).all()), (
        "الكلمة تخرج كما دخلت: سياقٌ عشوائي قبل التعلّم إفسادٌ لا إثراء"
    )


def test_أوزان_الانتباه_احتمالات() -> None:
    attention = SelfAttention(DIMS.word, Rng(0x22))
    tokens = [vec(DIMS.word), vec(DIMS.word), vec(DIMS.word)]
    tokens[0][1] = 0.9
    tokens[1][2] = -0.4
    tokens[2][7] = 0.3
    attention.forward(tokens)

    attention_map = attention.map
    assert len(attention_map) == 3, "صفٌّ لكل كلمة"
    for row in attention_map:
        assert len(row) == 3, "وكل كلمة تنظر إلى كل كلمة"
        for value in row:
            assert value >= 0 and math.isfinite(value), f"وزنٌ موجب ({value})"
        assert abs(sum(row) - 1) < 1e-5, f"مجموعها واحد ({sum(row)})"


def test_مشتقّه_صحيح_خطوة_واحدة_تُنقص_الخسارة() -> None:
    # فحصٌ للاشتقاق نفسه لا للسلوك: هدفٌ ثابت، وخسارة تربيعية، وخطوة واحدة.
    # لو كان مشتقّ softmax مقلوب الإشارة لارتفعت الخسارة بدل أن تهبط.
    attention = SelfAttention(DIMS.word, Rng(0x33))
    tokens = [vec(DIMS.word), vec(DIMS.word)]
    tokens[0][0] = 1
    tokens[1][1] = 1
    target = vec(DIMS.word)
    target[2] = 0.5

    def loss_of() -> float:
        out = attention.forward(tokens)
        return float(((out[0] - target) ** 2).sum())

    before = loss_of()
    for _ in range(20):
        out = attention.forward(tokens)
        grad = [vec(DIMS.word), vec(DIMS.word)]
        grad[0][:] = 2 * (out[0] - target)
        attention.backward(grad)
        attention.step(0.05)
    after = loss_of()
    assert after < before, f"الخسارة تهبط ({before:.4f} ← {after:.4f})"


def test_لا_ينهار_على_جملة_فارغة_ولا_على_متجهات_شاذّة() -> None:
    attention = SelfAttention(DIMS.word, Rng(0x44))
    assert attention.forward([]) == []
    attention.backward([])

    bad = vec(DIMS.word)
    bad[0] = math.nan
    bad[1] = math.inf
    out = attention.forward([bad, vec(DIMS.word)])
    assert bool(np.isfinite(out[0]).all()), "خرجٌ منتهٍ"


def test_يُحفظ_ويُستعاد_ويرفض_حالةً_بأبعاد_أخرى() -> None:
    attention = SelfAttention(DIMS.word, Rng(0x55))
    tokens = [vec(DIMS.word), vec(DIMS.word)]
    tokens[0][4] = 1
    tokens[1][9] = -1
    for _ in range(10):
        out = attention.forward(tokens)
        attention.backward([out[0], out[1]])
        attention.step(0.05)
    saved = json.loads(json.dumps(attention.save()))
    assert saved["head"] == HEAD_DIM

    restored = SelfAttention(DIMS.word, Rng(0x99))
    restored.load(saved)
    mine = attention.forward(tokens)
    theirs = restored.forward(tokens)
    assert bool((np.abs(mine[0] - theirs[0]) < 1e-6).all())

    other = SelfAttention(16, Rng(0x99))
    other.load(saved)  # أبعادٌ مختلفة: تُرفض بصمت ولا تُسقط الفص
    assert len(other.forward([vec(16)])) == 1


# ————— في المهاد: ما كان محالاً قبله —————


def test_الكلمة_الواحدة_تُوزَن_وزنين_بحسب_جارتها() -> None:
    lexicon = Lexicon(Rng(0x1234))
    thalamus = Thalamus(Rng(0x7A1A))

    question = lexicon.perceive("شو القطة", True)  # «القطة» هنا لبّ السؤال
    statement = lexicon.perceive("القطة حيوان", True)  # وهنا مجرّد موضوع

    def weight_in(percept: Percept, index: int) -> float:
        return thalamus.gate(percept, INTERO, compute).weights[index]

    before = abs(weight_in(question, 1) - weight_in(statement, 0))
    assert before < 1e-6, "قبل التعليم الوزنان سواء: مدخل البوابة عن «القطة» واحدٌ"

    # يُمدح على الأولى ويُصحَّح في الثانية: إشارة متعارضة عن الكلمة نفسها
    for _ in range(60):
        thalamus.gate(question, INTERO, compute)
        thalamus.reinforce(1)
        thalamus.gate(statement, INTERO, compute)
        thalamus.reinforce(-1)

    in_question = weight_in(question, 1)
    in_statement = weight_in(statement, 0)
    assert in_question - in_statement > 0.5, (
        f"فرّق بينهما بالسياق ({in_question:.3f} في السؤال مقابل {in_statement:.3f} في الخبر)"
    )


def test_خريطة_الانتباه_تُعرَض_مَن_نظر_إلى_مَن() -> None:
    lexicon = Lexicon(Rng(0x88))
    thalamus = Thalamus(Rng(0x7A1A))
    thalamus.gate(lexicon.perceive("شو القطة", True), INTERO, compute)

    attention_map = thalamus.attention_map
    assert len(attention_map) == 2
    assert all(len(row) == 2 for row in attention_map)


# ————— لدونة العين: الفترة الحرجة —————


def stripes(horizontal: bool, phase: int = 0) -> RawFrame:
    size = 96
    along = np.arange(size)
    band = ((along + phase) // 4) % 2 == 0
    line = np.where(band, 230, 25).astype(np.uint8)
    plane = np.tile(line[:, None], (1, size)) if horizontal else np.tile(line[None, :], (size, 1))
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = plane
    rgba[:, :, 1] = plane
    rgba[:, :, 2] = plane
    rgba[:, :, 3] = 255
    return RawFrame(width=size, height=size, rgba=rgba.reshape(-1))


POOL = 3


def orientation_energy(cortex: VisualCortex, frame: RawFrame) -> list[float]:
    percept = cortex.see(transduce_vision(frame))
    return [
        float(np.abs(percept.features[o * POOL * POOL : (o + 1) * POOL * POOL]).sum())
        for o in range(ORIENTATIONS)
    ]


def test_عينه_تفرّق_الاتجاهات_أصلاً() -> None:
    # «طاقة الميول» كانت تُجمَّع بإشارتها، فيُلغي موجبُ استجابة غابور سالبَها في
    # المنطقة الواحدة، فتخرج الطاقة صفراً مهما كان المشهد. أي أن زبير كان يملك
    # مرشّحات اتجاه صحيحة ولا يفرّق بها اتجاهاً.
    eye = VisualCortex()
    on_horizontal = orientation_energy(eye, stripes(True, 3))
    on_vertical = orientation_energy(eye, stripes(False, 3))

    best_h = on_horizontal.index(max(on_horizontal))
    best_v = on_vertical.index(max(on_vertical))
    assert best_h != best_v, (
        f"الخطوط الأفقية تُثير ميلاً غير الذي تُثيره العمودية ({best_h} مقابل {best_v})"
    )
    assert max(on_horizontal) > 1, "وللطاقة قيمة معتبرة لا صفر"


def test_ما_لم_يره_لا_يراه_الميل_المهمَل_يضمر() -> None:
    probe = stripes(True, 3)

    newborn_eye = VisualCortex()
    fresh = orientation_energy(newborn_eye, probe)

    reared = VisualCortex()
    for i in range(600):
        reared.see(transduce_vision(stripes(True, i % 8)))
    grown = orientation_energy(reared, probe)

    # الميل الأقوى على هذا المشهد هو المُدرَّب، والمائلان لم يُريا شيئاً قط
    trained = fresh.index(max(fresh))
    idle = [o for o in range(ORIENTATIONS) if o != trained]
    idle_fresh = sum(fresh[o] for o in idle) / len(idle)
    idle_grown = sum(grown[o] for o in idle) / len(idle)

    before = fresh[trained] / max(1e-6, idle_fresh)
    after = grown[trained] / max(1e-6, idle_grown)
    assert after > before * 1.5, (
        f"حدّة انتقائه للميل الذي رآه تضاعفت ({before:.1f} ← {after:.1f})"
    )


def test_الفترة_الحرجة_تنغلق() -> None:
    early = VisualCortex()
    for i in range(800):
        early.see(transduce_vision(stripes(True, i % 8)))
    snapshot = orientation_energy(early, stripes(True, 3))

    # ثم يُعرَض عليه العكس مثلَ ما رأى أولاً — ولا ينقلب لأن لدونته خفتت
    for i in range(800):
        early.see(transduce_vision(stripes(False, i % 8)))
    after = orientation_energy(early, stripes(True, 3))

    assert after.index(max(after)) == snapshot.index(max(snapshot)), (
        "أقوى ميوله على مشهده الأول باقٍ هو هو"
    )


def test_نواه_تُحفظ_وتُستعاد_وحالةٌ_عطبة_لا_تُعميه() -> None:
    eye = VisualCortex()
    for i in range(200):
        eye.see(transduce_vision(stripes(True, i % 8)))
    saved = json.loads(json.dumps(eye.save()))
    assert len(saved["kernels"]) == ORIENTATIONS

    restored = VisualCortex()
    restored.load(saved)
    mine = orientation_energy(eye, stripes(True, 1))
    theirs = orientation_energy(restored, stripes(True, 1))
    assert abs(mine[0] - theirs[0]) < 1e-3, "يرى بما تشكّلت به عينه قبل الإغلاق"

    broken = VisualCortex()
    broken.load({"glances": 5, "kernels": [[1, 2], None, "x", None]})
    still = orientation_energy(broken, stripes(True, 1))
    assert all(math.isfinite(v) for v in still), "ونواةٌ عطبة تُترك مولودةً لا عمياء"
