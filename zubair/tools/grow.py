"""————— zubair grow: جوعُه، وأن يتعلّم وحده —————

أداةٌ واحدة تُري الأب ثلاثة أشياء وتفعل واحداً:

  ما يجهله ممّا يعرف       — الفجوات التي حفرها تعليمُه له، مرتَّبةً بالأشدّ
  كم جوعه الآن             — رقمٌ يرتفع بعلمه لا بعمره
  ماذا يتعلّم وحده          — إن أذِن له، وبأيّ وسم دخلت معرفتَه

والأوامر:

  python -m zubair.tools.grow                يطبع جوعه وما يريد أن يعرفه — ولا يلمس شبكة
  python -m zubair.tools.grow --eat          يرعى الآن: يذهب فيسأل، ويعرض ما وجد
  python -m zubair.tools.grow --permit --eat  ويحفظ ما وجد بنفسه — بإذنك المسبق
  python -m zubair.tools.grow --forbid       يسحب الإذن، فيعود يعرض ولا يحفظ
  python -m zubair.tools.grow --eat --every 30   نموٌّ تلقائي: يرعى كلّما جاع، كلَّ ٣٠ دقيقة
  python -m zubair.tools.grow --forget-missed    يُنسيه ما خاب فيه، فيُعاد طلبُه

والإذنُ يُحفَظ على الجهاز فيبقى بعد الإغلاق — ومرفوعٌ افتراضاً منذ 2026-09-24 (يعتمد على
نفسه؛ انظر «يعتمد على نفسه» في CLAUDE.md)، ويُسحب بـ`--forbid`. وما يحفظه وحده يُوسَم
`المقروء` كالكتاب: لا يبلغ اليقين، ويقوله «بظنّي» حتى يُؤكَّد أو يُصحَّح.

ويُشغَّل على دماغه الساكن على هذا الجهاز — هو نفسه الذي يفتحه الأب في التطبيق،
لا نسخةً منه.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from ..brain.brain import Zubair
from ..brain.core.forage import GrazeReport, graze, keep_grazing
from ..brain.core.hunger import Appetite, counted, facts_ar
from ..brain.core.persist import device_storage

#: طولُ شريط الجوع بالمربّعات
BAR = 12


def _bar(value: float) -> str:
    filled = int(max(0.0, min(1.0, value)) * BAR + 0.5)
    return "█" * filled + "░" * (BAR - filled)


def _percent(value: float) -> int:
    return int(value * 100 + 0.5)


def _show_hunger(child: Zubair, appetite: Appetite, *, limit: int) -> int:
    """يطبع حاله ويعيد عدد فجواته المفتوحة."""
    card = child.wants(limit)

    print()
    print("———— جوعه ————")
    print(f"  {_bar(card.value)}  {_percent(card.value)}٪")
    print(f"  {card.said}")
    rounds = counted(appetite.meals, "رعيةٍ واحدة", "رعيتين", "رعيات", "رعية")
    print(
        f"  إذنُه أن يتعلّم وحده: {'مرفوع' if card.permitted else 'لم يُرفَع'}"
        f"  ·  أكل وحده: {facts_ar(appetite.facts_alone)} في {rounds}"
    )

    if card.wants:
        gaps = counted(card.open, "فجوةٌ واحدة", "فجوتان", "فجوات", "فجوة")
        print()
        print(f"———— يريد أن يعرف ({gaps}، أشدُّها) ————")
        for gap in card.wants:
            print(f"  {gap.shown:<14} — {gap.why}")
    if appetite.tried:
        print()
        print(f"———— طلبها فخاب: {'، '.join(appetite.tried[-8:])} ————")
    return card.open


def _show_graze(card: GrazeReport) -> None:
    print()
    print("———— ما رجع به ————")
    if not card.bites:
        print("  لم يخرج: لا فجوةَ يشتهيها الآن.")
    for bite in card.bites:
        head = "✓ حفِظ " if bite.kept else ("• عرَض " if bite.fact else "✗ خاب  ")
        print(f"  {head} «{bite.shown}» — {bite.why}")
        if bite.fact:
            print(f"      {bite.fact[0]} ← {bite.fact[1]}   ({bite.source})")
            if bite.sentence:
                print(f"      «{bite.sentence}»")
        if bite.warning:
            print(f"      {bite.warning}")
        print(f"      قال: {bite.said}")
    print()
    print(f"  {card.said}")
    if card.offered and not card.permitted:
        print("  ولحفظها: أعِد الأمر مع --permit، أو ارفع الإذن مرّةً واحدة فيبقى.")


async def grow(
    *,
    eat: bool = False,
    rounds: int = 3,
    permit: bool | None = None,
    every: float = 0.0,
    limit: int = 8,
    forget_missed: bool = False,
    root: Path | None = None,
) -> int:
    storage = device_storage(root)
    # دماغُه الذي عاش لا وليداً يمحوه — كما في `teach` حين يُعلَّم في مكانه
    child = await Zubair.create(storage=storage, heritage=True)
    # وشهيّتُه فيه لا إلى جانبه: حالةٌ واحدة يراها هذا الأمرُ والتطبيقُ معاً
    appetite = child.appetite

    print(f"دماغه الساكن في: {storage.describe_ar}")

    changed = False
    if permit is not None:
        appetite.permit(permit)
        changed = True
        print("رُفع الإذن: صار له أن يحفظ ما يجده وحده." if permit else "سُحب الإذن: يعرض ولا يحفظ.")
    if forget_missed:
        appetite.forget_tried()
        changed = True
        print("نسي ما خاب فيه — سيُعاد طلبُه.")
    if changed:
        await child.save()

    _show_hunger(child, appetite, limit=limit)

    if not eat:
        return 0

    if every > 0:
        return await _forever(child, appetite, every=every, rounds=rounds)

    _show_graze(await graze(child, appetite, rounds=rounds))
    return 0


async def _forever(child: Zubair, appetite: Appetite, *, every: float, rounds: int) -> int:
    """النموّ التلقائي حتى يوقفه الأب بـCtrl+C.

    وهو يعمل على حاسوبه لا على جواله: على الجوال يسكن الرعي في التطبيق نفسه.
    """
    print()
    print(f"———— نموٌّ تلقائي: يرعى كلّما جاع، كلَّ {every:g} دقيقة. أوقفه بـCtrl+C ————")
    rounds = max(1, rounds)
    try:
        async for card in keep_grazing(
            child, appetite, every_ms=every * 60 * 1000, rounds=rounds
        ):
            _show_graze(card)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print()
        print("توقّف الرعي. وما تعلّمه محفوظٌ في دماغه.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="zubair grow", description="جوعه المعرفي، وأن يتعلّم وحده"
    )
    parser.add_argument("--eat", action="store_true", help="يرعى الآن: يذهب فيسأل عمّا يجهل")
    parser.add_argument("--rounds", type=int, default=3, help="كم موضوعاً في الرعية الواحدة")
    parser.add_argument("--every", type=float, default=0.0, help="نموٌّ تلقائي كلَّ كذا دقيقة")
    parser.add_argument("--limit", type=int, default=8, help="كم فجوةً تُعرَض")
    parser.add_argument("--permit", action="store_true", help="يأذن له أن يحفظ ما يجده وحده")
    parser.add_argument("--forbid", action="store_true", help="يسحب الإذن")
    parser.add_argument(
        "--forget-missed", action="store_true", help="يُنسيه ما خاب فيه فيُعاد طلبُه"
    )
    args = parser.parse_args(argv)

    if args.permit and args.forbid:
        parser.error("لا يجتمع --permit و--forbid")
    permit = True if args.permit else (False if args.forbid else None)

    return asyncio.run(
        grow(
            eat=args.eat,
            rounds=args.rounds,
            permit=permit,
            every=args.every,
            limit=args.limit,
            forget_missed=args.forget_missed,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
