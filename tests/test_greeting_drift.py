"""التحيةُ لا يمنعها انزياحُ المصنِّف المتعلَّم: النحوُ قاطعٌ فيها.

أصلُ هذا الملف قياسٌ على نسخةٍ من دماغ الجوال الحقيقي (٢٨٨ نبضة، ٦ نومات): «مرحبا» كان
يُجاب بـ«شو بدك نحكي اليوم؟» (`ASK_QUESTION`) لا بتحية. والسبب مقيس لا مظنون: النحو
يقول «تحية» (`Syntax.request`) وجدولُ الملكية يُسند التحيةَ إلى الحوفي، لكنّ المُثبِّط
الجبهي كان يحذف `GREET_BACK` ما لم يكن `intent == "GREET"` — وهذا القصدُ يُعطيه
المصنِّفُ **المتعلَّم**، وقد انزاح عند دماغ الجوال إلى `ASK` (وحرارةُ اختياره ٠٫٠٨ مقابل
٠٫٣١ عند المولود). فتحيةٌ مملوكةٌ نحوياً مُنعت بسبب ما تعلّمه رأسُ التصنيف.

والدرسُ في جدول الملكية نفسه: «الجبهي يتعلّم ويُرجّح، والقانونُ لا يُرجَّح».
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from conftest import newborn

from zubair.brain.lobes.basal_ganglia import BasalGanglia
from zubair.brain.lobes.temporal import TemporalLobe

GREETINGS = ("مرحبا", "هلا", "أهلا", "السلام عليكم", "صباح الخير")


def _drift(monkeypatch: pytest.MonkeyPatch, intent: str) -> None:
    """مصنِّفٌ متعلَّمٌ انزاح: يقرأ كلَّ شيء `intent` مهما قيل — ما حدث لدماغ الجوال.

    على الصنف لا على الكائن: `TemporalLobe` بـ`__slots__`. ويُرجَّع بعد الاختبار.
    """
    original = TemporalLobe.understand

    def understand(self, *args, **kwargs):
        return replace(original(self, *args, **kwargs), intent=intent)

    monkeypatch.setattr(TemporalLobe, "understand", understand)


@pytest.mark.asyncio
@pytest.mark.parametrize("greeting", GREETINGS)
async def test_تحيةٌ_يُردّ_عليها_ولو_انزاح_المصنّف_إلى_سؤال(
    greeting: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    child = await newborn(heritage=True)
    _drift(monkeypatch, "ASK")
    out = await child.hear(greeting, 1_780_000_000_000.0)
    assert out.strategy == "GREET_BACK", (
        f"«{greeting}» ← {out.strategy}: «{out.text}» (قصده المتعلَّم {out.intent})"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("intent", ("ASK", "TEACH_FACT", "CHITCHAT", "UNKNOWN", "PRAISE"))
@pytest.mark.parametrize("greeting", GREETINGS)
async def test_وترجيحُ_العُقد_القاعدية_لا_يُسقط_ردّ_التحية(
    greeting: str, intent: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """قِيس على دماغ الجوال بعد تدريبٍ بمنهج كلّه «س ص» ممدوح: انزاح قصدُ التحيات إلى `TEACH_FACT`
    فصار «السلام عليكم» يُجاب بـ`ACKNOWLEDGE` («واضح برضو»). والقانونُ لا يُرجَّح: طلبُ التحية يقطع
    فيه النحو، فردُّها هو المشروع الوحيد أياً كان ما تعلّمته العقدُ القاعدية."""
    child = await newborn(heritage=True)
    _drift(monkeypatch, intent)
    original = BasalGanglia.select

    def prefers_acknowledge(self, state, allowed, temperature, rng, compute=None, bias=None):
        # منحازةٌ إلى الإقرار بالتلقّي انحيازاً لا يُغالَب — ما فعله التدريبُ بدماغ الجوال
        return original(
            self, state, allowed, 0.0, rng, compute, lambda s: 100.0 if s == "ACKNOWLEDGE" else 0.0
        )

    monkeypatch.setattr(BasalGanglia, "select", prefers_acknowledge)
    out = await child.hear(greeting, 1_780_000_000_000.0)
    assert out.strategy == "GREET_BACK", (
        f"«{greeting}» (قصدٌ منزاح {intent}) ← {out.strategy}: «{out.text}»"
    )


@pytest.mark.asyncio
async def test_الضابط_من_سُئل_لا_يردّ_تحية_ولو_انزاح_المصنّف_إلى_تحية(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """الإصلاحُ يمشي في اتجاهٍ واحد: النحوُ يقول «تحية» فتُباح. لا العكس."""
    child = await newborn(heritage=True)
    _drift(monkeypatch, "GREET")
    out = await child.hear("شو القطة؟", 1_780_000_000_000.0)
    assert out.strategy != "GREET_BACK", f"سؤالٌ رُدّ عليه بتحية: «{out.text}»"
