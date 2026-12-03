"""وسمُ «التثبيت» القديم: درسُ الأب الذي محا النومُ نسبتَه يُستعاد «أبوه» عند القراءة.

كان نومُ ما قبل 2026-09-19 (`b19cca8`) يُعيد ذكريات الحُصين بـ`learn_fact(…, "التثبيت" if replays > 0 else "أبوه")`،
فبقيت في دماغ الجوال ٢٦ حقيقةً بهذا الوسم — لكلٍّ منها ذكرى تعليمٍ بطرفيها — يقول عنها «ما بعرف مين علّمني» ولا
يمتحنه فيها التمرينُ على دروس أبيه. ولا شيءَ يكتب الوسمَ اليوم، فلا يُصلَح بالنوم: يُصلَح عند الاستعادة (`Parietal.load`).
"""

from __future__ import annotations

import json

from conftest import newborn

from zubair.brain.core.glia import rehearse
from zubair.brain.core.types import FATHER_SOURCE, HERITAGE_SOURCE, READ_SOURCE
from zubair.brain.lobes.parietal import LEGACY_CONSOLIDATION_SOURCE, Parietal

CLOCK = 1_700_000_000_000.0


def _stored(subject: str, obj: str, by: str, **more: object) -> dict[str, object]:
    fact: dict[str, object] = {
        "subject": subject, "object": obj, "confidence": 0.85, "taught_by": by,
        "last_seen_tick": 100.0, "alt_object": None, "alt_confidence": 0, "relation": "جنس",
    }
    fact.update(more)
    return fact


def test_وسمُ_التثبيت_القديم_يُستعاد_درسَ_أبيه() -> None:
    parietal = Parietal()
    parietal.load({"facts": [
        _stored("باريس", "عاصمه", LEGACY_CONSOLIDATION_SOURCE),
        # بديلٌ حُفظ بلا مصدره (دماغٌ قبل `alt_taught_by`) يأخذ مصدرَ الغالب — والغالبُ صار أباه
        _stored("اكسجين", "غاز", LEGACY_CONSOLIDATION_SOURCE, alt_object="عنصر", alt_confidence=0.6),
        # وبديلٌ حُفظ بوسم التثبيت صريحاً
        _stored("هيدروجين", "غاز", READ_SOURCE, alt_object="عنصر", alt_confidence=0.6,
                alt_taught_by=LEGACY_CONSOLIDATION_SOURCE),
        # وما سواه لا يُمسّ
        _stored("تفاحه", "فاكهه", HERITAGE_SOURCE),
        _stored("مريخ", "كوكب", READ_SOURCE),
    ]})
    assert parietal.lookup("باريس").taught_by == FATHER_SOURCE
    oxygen = parietal._records[parietal.key_of("اكسجين") + "\x00جنس"]
    assert oxygen.main.taught_by == FATHER_SOURCE and oxygen.alt is not None and oxygen.alt.taught_by == FATHER_SOURCE
    hydrogen = parietal._records[parietal.key_of("هيدروجين") + "\x00جنس"]
    assert hydrogen.main.taught_by == READ_SOURCE and hydrogen.alt is not None and hydrogen.alt.taught_by == FATHER_SOURCE
    assert parietal.lookup("تفاحه").taught_by == HERITAGE_SOURCE
    assert parietal.lookup("مريخ").taught_by == READ_SOURCE
    # ويُحفَظ بعدها بمصدره الصحيح: لا يبقى الوسمُ القديم في اللقطة
    saved = json.dumps(parietal.save(), ensure_ascii=False)
    assert LEGACY_CONSOLIDATION_SOURCE not in saved


async def test_ومن_محا_النومُ_القديم_نسبتَه_يقول_إن_أباه_علّمه() -> None:
    """مسارُ الاستعادة كلُّه (`adopt`): درسٌ حقيقيٌّ من أبيه، ثم وسمُه كما كتبه النومُ القديم في اللقطة."""
    teacher = await newborn(0x7A5B)
    await teacher.hear("الزقفوط حيوان", CLOCK)
    lesson = teacher.parietal.lookup("الزقفوط")
    assert lesson is not None and lesson.taught_by == FATHER_SOURCE
    snapshot = json.loads(teacher.serialize())
    key = teacher.parietal.key_of("الزقفوط")
    marked = 0
    for fact in snapshot["lobes"]["parietal"]["facts"]:
        if fact["subject"] == key:
            fact["taught_by"] = LEGACY_CONSOLIDATION_SOURCE
            marked += 1
    assert marked == 1

    child = await newborn(0x7A5B)
    await child.adopt(json.dumps(snapshot, ensure_ascii=False))
    assert child.parietal.lookup("الزقفوط").taught_by == FATHER_SOURCE
    out = await child.hear("مين علمك الزقفوط؟", CLOCK + 45_000)
    assert "بابا علّمني" in out.text or "أبي علّمني" in out.text, out.text
    # والتمرينُ على دروس أبيه يسأله عنه — كان يُسقطه لأن مصدره ليس «أبوه»
    drill = await rehearse(child, 40)
    assert drill.asked >= 1
