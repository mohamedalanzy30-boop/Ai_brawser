"""«التثبيت» وسمٌ قديم كتبه النومُ فوق «أبوه» على دروس الأب — يُقرأ عند الفتح «أبوه» (2026-10-16، `Parietal.load`).

قِيس على دماغ الأب أن حقائقه الـ٢٦ بهذا الوسم دروسُه كلُّها: لكلٍّ ذكرى تعليمٍ بالطرفين نفسيهما، ولا واحدةَ في الميراث.
فكان يقول «ما بعرف مين علّمني» عن درسٍ علّمه أبوه بيده.
"""

from __future__ import annotations

from tests.conftest import newborn
from zubair.brain.lobes.parietal import LEGACY_CONSOLIDATION_SOURCE, Parietal


def _state(**overrides: object) -> dict:
    fact = {
        "subject": "ياقوت", "object": "حجر", "relation": "جنس", "confidence": 0.8,
        "taught_by": LEGACY_CONSOLIDATION_SOURCE, "last_seen_tick": 3,
    }
    fact.update(overrides)
    return {"facts": [fact], "denied": [], "orders": {}}


def test_الوسمُ_القديم_يُقرأ_أبوه_في_الغالب_والبديل() -> None:
    parietal = Parietal()
    parietal.load(_state(alt_object="معدن", alt_confidence=0.6, alt_taught_by=LEGACY_CONSOLIDATION_SOURCE))
    (record,) = parietal.memory_records()
    assert record.main.taught_by == "أبوه"
    assert record.alt is not None and record.alt.taught_by == "أبوه"


def test_وما_سواه_يبقى_كما_حُفظ() -> None:
    for source in ("الميراث", "المقروء", "أبوه"):
        parietal = Parietal()
        parietal.load(_state(taught_by=source))
        assert parietal.memory_records()[0].main.taught_by == source


async def test_يقول_إن_أباه_علّمه_ما_حمل_الوسمَ_القديم() -> None:
    z = await newborn(0x57, heritage=True)
    state = z.parietal.save()
    state["facts"].append({
        "subject": "ياقوت", "object": "حجر", "relation": "جنس", "confidence": 0.8,
        "taught_by": LEGACY_CONSOLIDATION_SOURCE, "last_seen_tick": 1,
    })
    z.parietal.load(state)
    out = await z.hear("مين علّمك الياقوت؟")
    # والشاهدُ السالب مقيس: بلا الترحيل يقول الوليدُ «لا أعرف من علّمني الياقوت» (فصيحاً — فلا يكفي أن يُنفى «ما بعرف»)
    assert "أبي" in out.text or "بابا" in out.text, out.text
    assert "أعرف" not in out.text and "بعرف" not in out.text, out.text
