"""————— zubair teach —————

محاكاة أبٍ يعلّم زبير منهجاً كبيراً دفعة واحدة، بنفس المسار الذي يمرّ به أيّ
درسٍ حقيقي: `hear()` ثم `judge()` — لا اختصار الميراث في `heritage.py` ولا
تمريرة `study()`. فكلّ ما يتعلّمه هنا يُحسب «تعليم أب» في سجل نموّه، ويُميَّز
رقمياً عمّا وُرِث وعمّا قُرئ (انظر `Zubair.metrics`).

وقد سقط هنا شيءٌ كان في النسخة الأصلية: كانت تُخرج ملفاً على الأب أن يُنزّله من
المتصفّح ثم يستعيده فيه يدوياً، لأن دماغ زبير كان يسكن تخزين المتصفّح ولا يبلغه
سكربت. أمّا الآن فالدماغ ملفٌّ على الجهاز نفسه، فيُعلَّم في مكانه:

  zubair teach              يُعلّم الدماغ الساكن على الجهاز ويحفظه فيه
  zubair teach --dry        يُعلّم نسخةً في الذاكرة ويطبع التقرير بلا حفظ
  zubair teach --out X.json يكتب نسخةً إلى ملفٍ بدل الحفظ في مكانه
"""

from __future__ import annotations

import argparse
import asyncio
import time
from dataclasses import dataclass
from pathlib import Path

from ..brain.brain import Zubair
from ..brain.core.persist import MemoryStorage, device_storage
from ..brain.core.text import normalize_arabic
from ..brain.core.types import Feedback
from .curriculum import CURRICULUM, ask

SLEEP_EVERY = 25


def says(said: str, predicate: str) -> bool:
    """يحتوي جوابه المحمول المُعلَّم؟ مقارنةٌ على الصورة المطبَّعة كما يفعل الامتحان."""
    return normalize_arabic(predicate) in normalize_arabic(said)


@dataclass(slots=True)
class CategoryTally:
    taught: int = 0
    asked_right: int = 0
    asked_total: int = 0


async def teach(
    *, dry: bool = False, out: Path | None = None, root: Path | None = None
) -> int:
    in_place = not dry and out is None
    storage = device_storage(root) if in_place else MemoryStorage()
    # `fresh` كاذبةٌ في مكانه: نريد الدماغ الذي عاش، لا وليداً يمحوه
    child = await Zubair.create(storage=storage, fresh=not in_place, heritage=True)

    if in_place:
        print(f"يُعلَّم الدماغ الساكن في: {storage.describe()}")
    else:
        print("نسخةٌ في الذاكرة — لا يُمَسّ دماغ زبير الحقيقي.")

    before = child.metrics
    by_category: dict[str, CategoryTally] = {}

    clock = time.time() * 1000
    for taught, item in enumerate(CURRICULUM, 1):
        tally = by_category.setdefault(item.category, CategoryTally())

        # ١. التعليم: جملة خبرية، ثم مدحٌ يثبّتها — كما يفعل أبٌ حقيقي في درسه
        await child.hear(f"{item.subject} {item.predicate}", clock)
        clock += 20_000
        await child.judge(Feedback(verdict="praise"))
        tally.taught += 1

        # ٢. الاستدعاء الفوري: سؤالٌ عن الشيء نفسه، فحكمٌ يصوّب أو يثبّت
        out_turn = await child.hear(ask(item), clock)
        clock += 20_000
        tally.asked_total += 1
        if says(out_turn.text, item.predicate):
            tally.asked_right += 1
            await child.judge(Feedback(verdict="praise"))
        else:
            await child.judge(
                Feedback(verdict="correct", correction=f"{item.subject} {item.predicate}")
            )

        if taught % SLEEP_EVERY == 0:
            await child.sleep(2)

    final_sleep = await child.sleep(4)
    after = child.metrics

    if in_place:
        await child.save()
    elif out is not None:
        out.write_text(child.serialize(), encoding="utf-8")

    print()
    print("———— تقرير التعليم ————")
    print(f"المفردات: {before.vocab} ← {after.vocab}")
    print(
        f"الحقائق: {before.facts} ← {after.facts}  "
        f"(من الأب الآن: {after.facts_from_father}، موروثة: {after.facts_inherited})"
    )
    print(f"دقّته في آخر عشرين جواباً: {round(after.recent_accuracy * 100)}٪")
    print()
    print("———— حسب الباب (علّم / استدعى صحيحاً من فوره) ————")
    for category, tally in by_category.items():
        rate = 0.0 if tally.asked_total == 0 else tally.asked_right / tally.asked_total
        print(
            f"  {category:<10} علّم {tally.taught:>3} — "
            f"استدعى {tally.asked_right}/{tally.asked_total} ({round(rate * 100)}٪)"
        )
    print()
    print(
        f"نومه الأخير: أعاد {final_sleep.replayed} ذكرى، "
        f"وثبّت {final_sleep.consolidated} حقيقة"
    )
    print()
    if in_place:
        print("وحُفظ في مكانه: افتح تطبيقه تجده وقد تعلّم.")
    elif out is not None:
        print(f"كُتبت نسخة دماغه إلى: {out}")
        print("لاستعادتها في تطبيقه: تبويب «نموّه» ← «استعادة نسخة» ← اختر هذا الملف.")
    else:
        print("لم يُحفَظ شيء (--dry).")

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zubair teach", description="يعلّم زبير منهجاً كاملاً")
    parser.add_argument("--dry", action="store_true", help="بلا حفظ: للتجربة والقياس")
    parser.add_argument("--out", type=Path, default=None, help="يكتب نسخةً إلى ملف بدل الحفظ")
    args = parser.parse_args(argv)
    return asyncio.run(teach(dry=args.dry, out=args.out))


if __name__ == "__main__":
    raise SystemExit(main())
