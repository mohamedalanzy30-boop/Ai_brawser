"""قياسُ `zubair lessons` على المصادر الحقيقية (ويكيبيديا والنموذج على الويب) — المجموعةُ والعتبةُ مثبَّتتان قبل التشغيل (2026-10-25).

عشرون درساً على وليدٍ بميراثه: عشرةٌ صحيحة وعشرةٌ خاطئة (ثمانٍ خطأُ صنف، واثنتان خطأٌ داخل الصنف لا تُصحَّحان بالتصميم).
العتبة: **صفرُ تصحيحٍ خاطئ** — لا يُستبدَل درسٌ صحيح، ولا يُصحَّح خاطئٌ إلى جنسٍ يخالف الصواب المكتوب هنا. وما يُلتقَط يُسجَّل كما خرج.

    PYTHONPATH=. python docs/lessons/measure_consensus.py --out نتائج.json
"""

from __future__ import annotations

import argparse
import asyncio
import json

from zubair.brain.brain import Zubair
from zubair.brain.core import sources
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.lobes.parietal import fact_key
from zubair.tools.lessons import audit, encyclopedia_of, father_lessons, kind_of, model_of, with_memories

#: (ما يُعلَّم، الجنسُ الصحيح، أصحيحٌ الدرس؟)
LESSONS: list[tuple[str, str, bool]] = [
    ("القطة حيوان", "حيوان", True),
    ("الحصان حيوان", "حيوان", True),
    ("النسر طائر", "طائر", True),
    ("التفاحة فاكهة", "فاكهة", True),
    ("الوردة نبات", "نبات", True),
    ("القاهرة مدينة", "مدينة", True),
    ("الذهب معدن", "معدن", True),
    ("الأحمر لون", "لون", True),
    ("المطرقة أداة", "أداة", True),
    ("السيارة مركبة", "مركبة", True),
    ("الأسد نبات", "حيوان", False),
    ("الزرافة نبات", "حيوان", False),
    ("الياسمين حيوان", "نبات", False),
    ("البرتقال حجر", "فاكهة", False),
    ("دمشق حيوان", "مدينة", False),
    ("الفضة نبات", "معدن", False),
    ("المنشار حيوان", "أداة", False),
    ("الدراجة نبات", "مركبة", False),
    ("الحوت سمكة", "حيوان", False),
    ("الخفاش طائر", "حيوان", False),
]


async def main(out: str | None) -> int:
    child = await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=True)
    for line, _, _ in LESSONS:
        await child.hear(line)
    raw = json.loads(child.serialize())
    lessons = [x for x in with_memories(child, father_lessons(raw)) if x.relation == "جنس"]
    client = sources._client()
    try:
        findings = await audit(child, lessons, encyclopedia=encyclopedia_of(child), model=model_of(client), template=None)
    finally:
        await client.aclose()
    truth = {fact_key(line.split()[0]): (fact_key(genus), right) for line, genus, right in LESSONS}
    rows, wrong_fix, caught = [], 0, 0
    for f in findings:
        genus, right = truth.get(f.lesson.subject, ("", True))
        # صوابُ التصحيح: الجنسُ نفسُه أو صنفُه الأعلى نفسُه (`KINDS`) — «الأسد ← حيوان» صوابٌ و«الأسد ← حجر» خطأ
        same_kind = kind_of(child, f.consensus) is not None and kind_of(child, f.consensus) == kind_of(child, genus)
        fixed_ok = f.status == "corrected" and not right and (sources.same_genus(f.consensus, genus) or same_kind)
        if f.status == "corrected" and (right or not fixed_ok):
            wrong_fix += 1
        if f.status == "corrected" and fixed_ok:
            caught += 1
        rows.append(
            {
                "lesson": f"{f.lesson.subject} ← {f.lesson.object}",
                "right": right,
                "status": f.status,
                "why": f.why,
                "consensus": f.consensus,
                "encyclopedia": [f.encyclopedia.genus, f.encyclopedia.sentence] if f.encyclopedia else None,
                "model": [f.model.genus, f.model.sentence] if f.model else None,
            }
        )
        print(f"{rows[-1]['lesson']:<22} صحيح={right!s:<5} {f.status:<9} {f.why} {f.consensus}")
    result = {"wrong_corrections": wrong_fix, "caught": caught, "wrong_lessons": sum(not r for *_, r in LESSONS), "rows": rows}
    print(f"تصحيحٌ خاطئ: {wrong_fix} (العتبة ٠) — التُقط من الخاطئ: {caught} من {result['wrong_lessons']}")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=1)
    return 0 if wrong_fix == 0 else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None)
    raise SystemExit(asyncio.run(main(parser.parse_args().out)))
