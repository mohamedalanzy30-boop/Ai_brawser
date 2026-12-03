"""مرحلة الظلّ للبند ١٢: أيُّ الشبكتين يجوز أن يُضبَط معدّلُ تعلّمها بمفاجأة الحكم (`rpe`)؟

**لا يُغيِّر هذا الملفُّ سلوكَ الدماغ بحرف**: يقيس فقط. وقد سُئل قبل أيّ سطر كسبٍ (2026-09-19): اللوزةُ تتعلّم بانحدارٍ بسيطٍ
خطوتُه تتناسب مع الخطأ أصلاً، أي `rpe` ضمنيٌّ فيها — فتضخيمُ معدّلها بـ`|rpe|` قد يعدّ المفاجأةَ مرّتين. والجوابُ من الشيفرة
قبل القياس: `Amygdala.condition` تُنتج `Δw = lr · (pred − target) · (1 − pred²) · x`، و`NucleusAccumbens.rpe = reward − pred`
حيث `pred` هي `predicted_valence` نفسُها (اللوزةُ نفسُها وقتَ النبضة) — أي **الخطأُ ذاتُه** (يفترقان بسقف الهدف ٠٫٩ وحده).
(ومنذ 2026-09-24 صار توقّعُ النواة ناقداً متعلَّماً يولد على وسم اللوزة بعينه ثم يتعلّم من الحكم، فتطابقُ الخطأين حالُ
الوليد لا دائم. وهذا الملفُّ يحسب `rpe` بنفسه من `predicted_valence` لا من النواة، فما يقيسه عن اللوزة والمهاد باقٍ كما هو.)

والقياسُ (أربعُ بذور × ٩٠ حكماً، حياةٌ مصطنَعة: اثنتا عشرة جملة بميلٍ مختلف للمدح والتصحيح، وليدٌ وميراثٌ):

| | وليد | بميراث |
|---|---|---|
| `|rpe|` ↔ `|pred − target|` (بيرسون) | ٠٫٩٩٨ | ٠٫٩٩٧ |
| `Δw` الفعلي ↔ المعادلة أعلاه | ١٫٠٠٠٠ | ١٫٠٠٠٠ |
| `|rpe|` ↔ `‖Δw‖` اللوزة (بيرسون / سبيرمان) | ٠٫٦٠ / ٠٫٧٧ | ٠٫٣٦ / ٠٫٦١ |
| `|rpe|` ↔ `‖Δw‖` المهاد (بيرسون / سبيرمان) | ٠٫١٥ / ٠٫٢٧ | ٠٫٠٨ / ٠٫٢٠ |

فلوزةُ خطوتُها **نتاجُ الخطأ نفسِه** مضروباً بعاملٍ يُنقِص (`1 − pred²` ميلُ tanh) — وما يفصل الارتباطَ عن ١ هو ذلك الميل وحدَه
(معامل `|rpe|` ↔ الميل ٠٫١–٠٫١٨) لا عاملٌ مستقلّ عن المفاجأة. وأمّا المهاد فأداتُه Adam يُعاير الخطوةَ بحجم التدرّج فيهمل المقدار
(`Thalamus.reinforce`): خطوتُه شبهُ ثابتة (متوسط ٠٫٠٦٤، انحراف ٠٫٠٦٥، ويُصفَّر حين يتشبّع وزنٌ)، وارتباطُها بـ`|rpe|` هامشيّ.

**فالنتيجةُ الملزِمة لأيّ تصميمٍ لاحق**: كسبٌ ∝ `|rpe|` على معدّل **اللوزة** يجعل خطوتَها ∝ `|rpe|²` تقريباً (مفاجأةٌ تُعَدّ مرّتين)،
فلا يُطبَّق عليها ما لم يُصمَّم تصميماً مختلفاً (معاملٍ أصغر بكثير أو تعويضِ ميل tanh لا ضرب المفاجأة)، ومرشّحُه الوحيد المنطقيّ **المهاد** —
حيث الإشارةُ مفقودةٌ فعلاً. وهذه الاختباراتُ **تحرس هذه الوقائع** لا القرار: إن تغيّرت معادلةُ اللوزة سقط أوّلُها، فيُعاد التقدير قبل أن يُبنى كسب.
"""

from __future__ import annotations

import functools
import random

import numpy as np
from conftest import newborn

from zubair.brain.core.types import Feedback
from zubair.brain.lobes.limbic import Amygdala

SENTENCES = [
    "القطة حيوان", "الفيل كبير", "شو القطة؟", "الكلب حيوان", "التفاحة فاكهة", "شو الفيل؟",
    "العصفور يطير", "الشمس كبيرة", "الحصان سريع", "شو الكلب؟", "البحر واسع", "الموز فاكهة",
]  # fmt: skip


async def _life(seed: int, judgements: int = 60) -> np.ndarray:
    """صفوفٌ (|rpe|, ‖Δw‖ اللوزة, ‖Δw‖ المهاد, |pred−target|, ‖Δw‖ المتوقَّع بالمعادلة)، لكلّ حكم."""
    rng = random.Random(seed)
    child = await newborn(seed)
    lean = {s: rng.random() for s in SENTENCES}  # ميلُ كلّ جملةٍ إلى المدح، فتتباعد توقّعاتُ اللوزة
    rows = []
    for _ in range(judgements):
        sentence = rng.choice(SENTENCES)
        await child.hear(sentence)
        pending = child._pending
        if pending is None:
            continue
        praise = rng.random() < lean[sentence]
        reward = 1.0 if praise else -1.0
        predicted = float(pending.predicted_valence)
        rpe = abs(max(-2.0, min(2.0, reward - predicted)))
        meaning = np.asarray(pending.meaning, dtype=np.float64)
        target = max(-Amygdala.TARGET_CEILING, min(Amygdala.TARGET_CEILING, reward))
        lr = 0.05 * float(child.emotion.imprint)
        now = float(child.amygdala.valence(pending.meaning))
        expected_step = lr * abs(now - target) * (1 - now**2) * float(np.linalg.norm(meaning))
        amygdala_before = np.asarray(child.amygdala._net.w, dtype=np.float64).ravel().copy()
        thalamus_before = np.asarray(child.thalamus._net.w, dtype=np.float64).ravel().copy()
        await child.judge(Feedback("praise" if praise else "correct", None, pending.tick))
        amygdala_step = float(
            np.linalg.norm(np.asarray(child.amygdala._net.w, dtype=np.float64).ravel() - amygdala_before)
        )
        thalamus_step = float(
            np.linalg.norm(np.asarray(child.thalamus._net.w, dtype=np.float64).ravel() - thalamus_before)
        )
        rows.append((rpe, amygdala_step, thalamus_step, abs(predicted - target), expected_step))
    return np.array(rows)


@functools.cache
def _rows() -> np.ndarray:
    import asyncio

    return np.vstack([asyncio.run(_life(seed)) for seed in (0x1111, 0x3333)])


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(a, b)[0, 1])


def test_مفاجأة_الحكم_هي_خطأ_اللوزة_نفسه_وخطوتها_تطابق_معادلتها() -> None:
    rows = _rows()
    rpe, amygdala_step, _thalamus, error, expected = rows.T
    assert len(rows) >= 100, "الحياةُ المصطنَعة أعطت أحكاماً كافية"
    assert _pearson(rpe, error) > 0.99, "`rpe` نواة المتكأ هي `pred − target` نفسُها (يفترقان بسقف الهدف)"
    # الخطوةُ الفعلية تطابق `lr·|pred−target|·(1−pred²)·‖x‖`: انحدارٌ بسيطٌ ∝ الخطأ، لا عاملٌ مستقلّ عنه
    assert np.allclose(amygdala_step, expected, rtol=0.02, atol=1e-9)


def test_المهاد_لا_تتبع_خطوته_المفاجأة_واللوزة_تتبعها_أكثر() -> None:
    """المهاد (Adam) شبهُ ثابت الخطوة فارتباطُه هامشيّ، واللوزة خطوتُها مقيسةٌ بالخطأ فارتباطُها أعلى.

    ولا يُدَّعى ارتباطٌ لوزيٌّ ≈ ١: ميلُ tanh يقلّل الخطوة عند التشبّع فيُبعِدها عن التناسب التام (قِيس ٠٫٣٦–٠٫٦٠)."""
    rpe, amygdala_step, thalamus_step, _error, _expected = _rows().T
    thalamus_corr = _pearson(rpe, thalamus_step)
    amygdala_corr = _pearson(rpe, amygdala_step)
    assert abs(thalamus_corr) < 0.5, thalamus_corr
    assert amygdala_corr > thalamus_corr + 0.15, (amygdala_corr, thalamus_corr)
