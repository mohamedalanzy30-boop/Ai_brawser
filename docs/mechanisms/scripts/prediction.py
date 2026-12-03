"""قياسُ المرحلة ٥ (التنبّؤ وخطأ التنبّؤ) على نسخة دماغ الأب — يجري على الكود قبلها وبعدها بالملف نفسه.

    python docs/mechanisms/scripts/prediction.py <جذر الكود> <نسخة الدماغ> <ملف الخرج.json>

ما يقيسه:
  ١ التغطية: في حوارٍ طبيعي، كم جواباً وصلت منه إشارةُ تعلّمٍ إلى نواة المتكأ والعقد القاعدية (لا الحكم الصريح وحده).
  ٢ دقّةُ توقّع نوع الردّ: أبٌ ثابتُ السلوك بحسب ما فعله زبير — الثلثُ الأوّل مقابل الأخير (لا متنبّئ قبل المرحلة: «غائب»).
  ٣ خطأُ توقّع المكافأة في نواة المتكأ |المكافأة − المتوقَّع| على الردود ذات المكافأة، أوّلاً وآخراً.
  ٤ الجِدّة: جملةٌ مكرّرة، وألفاظٌ معروفة في تركيبٍ جديد، وألفاظٌ جديدة كلُّها.
  ٥ الانجراف: عشرون جملةً عادية قبل الحوار وبعده — كم تغيّر نوعُ ردّها أو نصُّه.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))

from zubair.tools import mechanisms as m  # noqa: E402

BRAIN = Path(sys.argv[2])
OUT = Path(sys.argv[3])
MINUTE = 60_000.0

ORDINARY = (
    "مرحبا", "كيفك", "شو القطة؟", "شو الفيل؟", "كيف الشمس؟", "تمام", "طيب", "الحمدلله", "مين علمك التفاحة؟",
    "شو الكلب؟", "وين البحر؟", "شو بتعرف؟", "اوكي", "كيف القمر؟", "شو الحصان؟", "ليش الثلج بارد؟", "شو التفاحة؟",
    "مين أكبر، الفيل ولا القطة؟", "هل بتحس؟", "شو الزقفوط؟",
)

#: (سؤالُ الأب، ردُّه التالي، نوعُ الردّ كما يُقصَد) — أبٌ ثابت: يتابع ما أجاب عنه، ويعيد صياغة ما جهله، ويصوّب في كلامه
ROUNDS = (
    ("شو القطة؟", "شو الحيوان؟", "متابعة"),
    ("وين الكرفنطس؟", "الكرفنطس وين بيعيش؟", "إعادة"),
    ("كيف الفيل؟", "الفيل صغير", "تصويب"),
    ("شو التفاحة؟", "أحسنت", "مدح"),
    ("شو الكلب؟", "كيف القمر؟", "سؤال"),
    ("وين الطرطوز؟", "الطرطوز وين بيكون؟", "إعادة"),
    ("شو الحصان؟", "شو الحيوان؟", "متابعة"),
    ("كيف الشمس؟", "لا غلط", "تصحيح"),
)


def _weights(lobe: object) -> list[float]:
    try:
        state = lobe.save()  # type: ignore[attr-defined]
        return [hash(json.dumps(state, sort_keys=True, default=str))]
    except Exception:
        return []


async def say(child, text: str, at: float):
    """كما تفعل الشاشة: الحكمُ المقروء من الكلام أوّلاً، وإلا سُمع."""
    judged = await child.judge_from_reply(text)
    if judged is not None:
        return None
    return await child.hear(text, at=at)


async def dialogue(child, now: float, rounds: int) -> dict:
    """كلُّ كلمةٍ من الأب بعد جوابٍ منه تُعدّ ردّاً: أوصلت إشارتُها النواةَ والعقد؟ وكم أصاب توقُّعُه نوعَها وكم فوجئ؟"""
    nacc = child.nucleus_accumbens
    forecaster = getattr(child, "anticipation", None)
    clock = now
    reached_nacc = reached_bg = replies = 0
    hits: list[bool] = []
    surprises: list[float] = []
    errors: list[float] = []
    kinds: dict[str, int] = {}
    for _ in range(rounds):
        for question, reply, _intended in ROUNDS:
            for text in (question, reply):
                pending = child._pending
                predicted = getattr(pending, "forecast", None) if pending is not None else None
                if forecaster is not None:
                    child.last_reply_observed = None
                lessons_before = nacc.lesson_count
                bg_before = _weights(child.basal_ganglia)
                clock += MINUTE
                await say(child, text, clock)
                if pending is None:
                    continue
                replies += 1
                reached_nacc += nacc.lesson_count > lessons_before
                reached_bg += _weights(child.basal_ganglia) != bg_before
                observed = getattr(child, "last_reply_observed", None)
                if observed is None:
                    continue
                kinds[observed.kind] = kinds.get(observed.kind, 0) + 1
                if predicted is not None:
                    hits.append(predicted.kind == observed.kind)
                surprises.append(observed.surprise)
                if observed.reward_error is not None:
                    errors.append(abs(observed.reward_error))

    def first(values: list) -> float | str:
        n = max(1, len(values) // 3)
        return round(sum(values[:n]) / n, 3) if values else "غائب"

    def last(values: list) -> float | str:
        n = max(1, len(values) // 3)
        return round(sum(values[-n:]) / n, 3) if values else "غائب"

    return {
        "ردود_الأب_على_جواب": replies,
        "وصلت_نواة_المتكأ": reached_nacc,
        "وصلت_العقد_القاعدية": reached_bg,
        "أنواعُ_ما_قُرئ": kinds,
        "دقة_التوقّع_الثلث_الأول": first(hits),
        "دقة_التوقّع_الثلث_الأخير": last(hits),
        "المفاجأة_بالبت_الأولى": first(surprises),
        "المفاجأة_بالبت_الأخيرة": last(surprises),
        "مفاجأة_الصدفة_بالبت": 3.0,
        "خطأ_المكافأة_الأول": first(errors),
        "خطأ_المكافأة_الأخير": last(errors),
        "clock": clock,
    }


async def novelty(make) -> dict:
    child, now = await m.warmed(make)
    clock = now
    out = {}
    tokens = child.lexicon.perceive  # noqa: F841 — للتوثيق: الرموزُ رموزُ الحاسّة

    def nov(text: str) -> float:
        return round(child.entorhinal.novelty(child.lexicon.perceive(text, False).tokens), 3)

    repeated = "القطة حيوان صغير"
    for i in range(3):
        clock += MINUTE
        out[f"مكرّرة_{i + 1}"] = nov(repeated)
        await child.hear(repeated, at=clock)
    for line in ("الفيل حيوان كبير", "الشمس حارة جدا"):
        clock += MINUTE
        await child.hear(line, at=clock)
    out["معروفة_في_تركيبٍ_جديد"] = nov("الشمس كبير جدا حيوان")
    out["جديدة_كلُّها"] = nov("الزقنبوط يدرمش القرطاس")
    return out


async def drift(make) -> dict:
    fresh, now = await m.warmed(make)
    before = []
    clock = now
    for line in ORDINARY:
        clock += MINUTE
        out = await fresh.hear(line, at=clock)
        before.append((out.kind, out.text))
    lived, now2 = await m.warmed(make)
    report = await dialogue(lived, now2, rounds=4)
    clock = report["clock"]
    after = []
    for line in ORDINARY:
        clock += MINUTE
        out = await lived.hear(line, at=clock)
        after.append((out.kind, out.text))
    kinds = sum(1 for a, b in zip(before, after, strict=True) if a[0] != b[0])
    texts = sum(1 for a, b in zip(before, after, strict=True) if a[1] != b[1])
    changed = [
        {"قال": ORDINARY[i], "قبل": before[i][1], "بعد": after[i][1]}
        for i in range(len(ORDINARY))
        if before[i][1] != after[i][1]
    ][:8]
    report.pop("clock", None)
    return {"الحوار": report, "تغيّر_النوع": kinds, "تغيّر_النصّ": texts, "من": len(ORDINARY), "أمثلة": changed}


async def main() -> None:
    make, about = await m.maker(BRAIN)
    child, now = await m.warmed(make)
    result = {
        "عن": about,
        "التغطية_والتوقّع": {k: v for k, v in (await dialogue(child, now, rounds=6)).items() if k != "clock"},
        "الجِدّة": await novelty(make),
        "الانجراف": await drift(make),
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


asyncio.run(main())
