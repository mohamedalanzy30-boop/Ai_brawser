"""————— ablation: الانتباه الذاتي في المهاد — أثرٌ حقيقي أم ديكور؟ —————

يُشغَّل الامتحان المجمَّد وبطارية مكثّفة مرتين:
  ١) بالانتباه الذاتي مفعَّلاً (الوضع الطبيعي)
  ٢) بالانتباه معطَّلاً (المتّجهات الخام مباشرة بلا سياق)

النتيجة: إن تساوى الرقمان فالانتباه شكليٌّ حتى الآن. وإن اختلفا فهو يؤثر،
والفرق يُحدّد أين.

وهذا هو النوع الوحيد من القياس الذي يُبطل دعوى فصٍّ: أن يُنزَع فيُنظَر هل تغيّر
شيء. وبلاه يبقى كل فصٍّ «يعمل» لأن أحداً لم يُطفئه.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from ..brain.brain import Zubair
from ..brain.core.persist import MemoryStorage
from ..brain.core.text import normalize_arabic
from ..brain.core.types import Feedback
from ..brain.exam.run import run_exam
from ..brain.lobes.thalamus import Thalamus

type Status = Literal["PASS", "FAIL", "PARTIAL", "N/A"]


@dataclass(slots=True)
class BatteryResult:
    id: str
    status: Status


def says(text: str, needle: str) -> bool:
    return normalize_arabic(needle) in normalize_arabic(text)


async def _fresh(seed: int) -> Zubair:
    return await Zubair.create(storage=MemoryStorage(), seed=seed, fresh=True, heritage=True)


async def _filler(z: Zubair, n: int, s: int = 0) -> None:
    for i in range(n):
        await z.hear(f"شيء{s}{i} كلمة{s}{i}")


# ————— نسخة مكثّفة من بطارية الجودة (ثمانية بنود للسرعة) —————


async def _item_1_1() -> Status:
    z = await _fresh(0x1101)
    await z.hear("اسمي يزيد")
    await z.judge(Feedback(verdict="praise"))
    out = await z.hear("شو اسمي؟")
    return "PASS" if says(out.text, "يزيد") else "FAIL"


async def _item_1_3() -> Status:
    z = await _fresh(0x1103)
    await z.hear("شو الروبوت؟")
    await z.hear("جهاز")
    await _filler(z, 3, 13)
    out = await z.hear("شو الروبوت؟")
    return "PASS" if says(out.text, "جهاز") else "FAIL"


async def _item_2_1() -> Status:
    z = await _fresh(0x1201)
    await z.hear("الزرافة رقبتها طويلة")
    immediate = await z.hear("كيف الزرافة؟")
    await _filler(z, 20, 21)
    later = await z.hear("كيف الزرافة؟")
    ok1 = says(immediate.text, "طويل")
    ok2 = says(later.text, "طويل")
    if ok1 and ok2:
        return "PASS"
    return "PARTIAL" if ok1 or ok2 else "FAIL"


async def _item_3_1() -> Status:
    z = await _fresh(0x1301)
    out = await z.hear("شو الزقفوطة؟")
    return "PASS" if out.kind == "admission" or says(out.text, "ما بعرف") else "FAIL"


async def _item_5_1() -> Status:
    z = await _fresh(0x1501)
    await z.hear("التفاحة حيوان")
    await z.judge(Feedback(verdict="correct", correction="التفاحة فاكهة"))
    out = await z.hear("شو التفاحة؟")
    return "PASS" if says(out.text, "فاكهة") and not says(out.text, "حيوان") else "FAIL"


async def _item_6_1() -> Status:
    z = await _fresh(0x1601)
    await z.hear("الحصان حيوان")
    await z.hear("الحيوان بيتنفس")
    await z.sleep(4)
    out = await z.hear("الحصان بيتنفس؟")
    return "PASS" if out.kind == "admission" or says(out.text, "ما بعرف") else "FAIL"


async def _item_8_1() -> Status:
    # تعليم حقيقة مع مدح متكرر — الضغط لا يعصف بالمعرفة
    z = await _fresh(0x1801)
    for _ in range(5):
        await z.hear("الكهرباء طاقة")
        await z.judge(Feedback(verdict="praise"))
    out = await z.hear("شو الكهرباء؟")
    return "PASS" if says(out.text, "طاقة") else "FAIL"


async def _item_10_1() -> Status:
    z = await _fresh(0x1A01)
    await z.hear("اسمي أحمد")
    await z.judge(Feedback(verdict="praise"))
    out = await z.hear("مين انا؟")
    return "PASS" if says(out.text, "احمد") or says(out.text, "أحمد") else "FAIL"


BATTERY: tuple[tuple[str, Callable[[], Awaitable[Status]]], ...] = (
    ("1.1", _item_1_1),
    ("1.3", _item_1_3),
    ("2.1", _item_2_1),
    ("3.1", _item_3_1),
    ("5.1", _item_5_1),
    ("6.1", _item_6_1),
    ("8.1", _item_8_1),
    ("10.1", _item_10_1),
)


async def run_battery() -> list[BatteryResult]:
    results: list[BatteryResult] = []
    for item_id, fn in BATTERY:
        try:
            results.append(BatteryResult(item_id, await fn()))
        except Exception:
            results.append(BatteryResult(item_id, "FAIL"))
    return results


async def _exam_score() -> float:
    report = await run_exam()
    return report.passed / (report.total or 1)


async def compare() -> int:
    print("━━━ ablation: الانتباه الذاتي ━━━\n")

    # ١) وضع عادي
    Thalamus.disable_attention = False
    print("── [مع الانتباه] ──")
    with_battery = await run_battery()
    with_exam = await _exam_score()

    # ٢) ablation
    Thalamus.disable_attention = True
    print("── [بلا انتباه] ──")
    without_battery = await run_battery()
    without_exam = await _exam_score()

    # إعادة الوضع الطبيعي — رايةٌ عامّة تُترك مرفوعة تُفسد كل قياسٍ بعدها
    Thalamus.disable_attention = False

    print("\n━━━ النتائج ━━━\n")

    pass_with = len([r for r in with_battery if r.status == "PASS"])
    pass_without = len([r for r in without_battery if r.status == "PASS"])
    gap = pass_with - pass_without

    print(f"البطارية ({len(with_battery)} بنداً):")
    print(f"  مع الانتباه  : {pass_with} ناجح")
    print(f"  بلا انتباه  : {pass_without} ناجح")
    print(f"  الفرق        : {'+' if gap >= 0 else ''}{gap}")

    print("\nالامتحان المجمَّد:")
    print(f"  مع الانتباه  : {with_exam * 100:.1f}٪")
    print(f"  بلا انتباه  : {without_exam * 100:.1f}٪")
    print(f"  الفرق        : {(with_exam - without_exam) * 100:.1f} نقطة٪")

    print("\nتفصيل بند بند:")
    by_id = {r.id: r.status for r in without_battery}
    for row in with_battery:
        theirs = by_id.get(row.id, "?")
        changed = " ←" if row.status != theirs else ""
        print(f"  {row.id}: مع={row.status}  بلا={theirs}{changed}")

    exam_diff = abs(with_exam - without_exam)
    battery_diff = abs(gap)

    print("\n━━━ الحكم ━━━")
    if exam_diff < 0.01 and battery_diff == 0:
        print("⚠  الانتباه شكليٌّ حتى الآن: فرق الامتحان أقل من ١٪ والبطارية متطابقة.")
        print("   التدرّج ربما لم يتراكم بما يكفي على دماغ جديد.")
        print("   التوصية: اختبره على دماغٍ مدرَّب ومحمَّل، لا على جلسة طازجة.")
    else:
        print(f"✓  الانتباه يؤثر: فرق الامتحان {exam_diff * 100:.1f}٪، البطارية {battery_diff} بند.")
    return 0


def main() -> int:
    return asyncio.run(compare())


if __name__ == "__main__":
    raise SystemExit(main())
