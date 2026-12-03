"""النومُ بين الجواب والحكم لا يُزيح نسبةَ المديح عن كلمات الجواب.

عيبٌ وُجد بالقراءة ثم بالقياس (2026-09-19، البند ١٣ من دفعة الصيانة): `Zubair.sleep` كانت تُعيد الجملَ القديمة بـ`Thalamus.gate`،
و`gate` تكتب ما يقرؤه `Thalamus.reinforce` (`_last_inputs/_last_weights/_last_context` وذاكرةَ الانتباه) — بينما `_pending`
**لا يزول بالنوم**. فمن سأل زبيراً ثم نام قبل أن يصله مديحُ أبيه رُفعت أوزانُ البوابة لكلمات **آخر ذكرى أُعيدت** لا لكلمات جوابه.

قِيس على خمس بذور (ميراثٌ + عشرة دروس + نومة + سؤال + نومٌ بثلاث دورات + «أحسنت»): مجموعُ رفع أوزان بوابة كلمات السؤال
في البذرة المستعملة هنا (0x1111): ٠٫٢٢٧ بلا نوم، و٠٫٠٩٣ بعد نومٍ بـ`gate`، و٠٫٢٢٧ **مطابقاً** بعد نومٍ بـ`peek` (والبذور الخمس
كلُّها في CLAUDE.md: نقصُ `gate` بين ١٤٪ و٥٩٪).
وأوزانُ المهاد والانتباه المحفوظة مطابقةٌ بينهما حرفاً (يفترق فقط ختمُ الوقت في خلايا النبض).
"""

from __future__ import annotations

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.core.types import Feedback
from zubair.brain.lobes.thalamus import Thalamus

LESSONS = [
    "القطة حيوان", "الفيل كبير", "الكلب حيوان", "التفاحة فاكهة", "العصفور يطير",
    "الشمس كبيرة", "الحصان سريع", "البحر واسع", "الموز فاكهة", "الأسد حيوان",
]  # fmt: skip
QUESTION = "شو القطة؟"


async def _praise_lift(*, sleep_between: bool) -> tuple[float, np.ndarray, np.ndarray]:
    """مجموعُ ما ارتفع من أوزان بوابة كلمات السؤال بعد «أحسنت»، ومدخلاتُ البوابة المحفوظة قبل النوم وبعده."""
    child = await newborn(0x1111, heritage=True)
    for line in LESSONS:
        await child.hear(line)
    await child.sleep(1)
    await child.hear(QUESTION)
    assert child._pending is not None
    percept = child.lexicon.perceive(QUESTION, False)
    before = child.thalamus.peek(percept, child.hypothalamus.state, child._compute).weights
    held = np.concatenate([x.ravel() for x in child.thalamus._last_inputs])
    if sleep_between:
        await child.sleep(3)
    kept = np.concatenate([x.ravel() for x in child.thalamus._last_inputs])
    await child.judge(Feedback("praise", None, child._pending.tick))
    after = child.thalamus.peek(percept, child.hypothalamus.state, child._compute).weights
    return float(np.sum(np.array(after) - np.array(before))), held, kept


async def test_النوم_بين_الجواب_والحكم_لا_يُغيّر_ما_يُنسَب_إليه_المديح() -> None:
    lift_direct, _, _ = await _praise_lift(sleep_between=False)
    lift_slept, held, kept = await _praise_lift(sleep_between=True)
    assert lift_direct > 0.05, "المديح يرفع أوزان كلمات جوابه أصلاً — وإلا لم يقس هذا الاختبار شيئاً"
    # مدخلاتُ البوابة (لا أوزانُها: تكاد تتساوى بين الجمل فلا تُفرِّق) هي ما يقرؤه `reinforce`
    assert kept.shape == held.shape and np.array_equal(kept, held), "مدخلاتُ آخر بوابةٍ مفتوحة لم تُدهَس بالنوم"
    assert lift_slept == pytest.approx(lift_direct, abs=1e-6)


async def test_شاهدٌ_سالب_النوم_بـgate_يُنقص_المديح(monkeypatch: pytest.MonkeyPatch) -> None:
    """السلوكُ القديم بعينه (`peek` تُستبدَل بـ`gate`) يجب أن يُسقط هذا الاختبار — وإلا كان القياسُ أعمى."""
    lift_direct, _, _ = await _praise_lift(sleep_between=False)
    monkeypatch.setattr(Thalamus, "peek", Thalamus.gate)
    lift_old, _, _ = await _praise_lift(sleep_between=True)
    # والحكمُ هو المعيار لا مقارنةُ الحالة: آخرُ ذكرى أُعيدت قد تصادف أن تكون السؤالَ نفسَه فتتطابق المدخلات
    # ويبقى الانتباهُ (وهو ما يقرؤه `reinforce` كذلك) مدهوساً — فالمقياسُ الأمين ما ارتفع من أوزان كلمات الجواب فعلاً
    assert lift_old < lift_direct - 0.03, (lift_old, lift_direct)
