"""————— مدخلُ زبير من الطرفية —————

ثلاثة أوامر لا أكثر:

  zubair            يُشغّل الخادم فتُفتح واجهته على 127.0.0.1
  zubair exam       يُشغّل الامتحان المجمَّد ويطبع تقريره — حارسٌ ألّا ينحدر
  zubair frontier   يُشغّل ورقة الجبهة: ما لا يستطيعه بعد — مقياسٌ يستطيع أن يرتفع
  zubair grow       جوعه المعرفي: ما يجهله ممّا يعرف، وأن يذهب فيسدّه وحده
  zubair ownership  يطبع جدول الملكية كي يُقرأ بلا قراءة الشيفرة
  zubair teach      يعلّمه منهجاً كاملاً بمسار الدرس الحقيقي
  zubair battery    بطارية جودة تشخيصية: تصف حاله ولا تحكم عليه
  zubair ablation   تنزع الانتباه الذاتي وتقيس ما تغيّر — أثرٌ أم ديكور
  zubair compare    يقارن نسختين محفوظتين (JSON): أرقام نموٍّ وحقائق جديدة
  zubair mechanisms مقاييسُ الآليات على نسخة: النسيان والتعوّد والتعميم والاتساق والتواضع والاختلاق والزمن واللسان
  zubair icons      يولّد أيقوناته من الصورة المصدر (الخادم وmipmap أندرويد)
  zubair corpus     يبني فهرساً محلياً مضغوطاً من مدوّنة ويكيبيديا (أداة حاسوب)
  zubair wiki-pack  يحوّل مدوّنة ويكيبيديا حقائقَ يقبلها دماغ زبير: extract/build/apply (أداة حاسوب)
  zubair embed-model يبني نموذج التضمين المحلي لأصول أندرويد (أداة حاسوب)
  zubair letters-data / letters-train / letters-pages
                    تعليمُ عينه قراءة الحروف وقياسُها (أدواتُ حاسوب)

والخادم لا يستمع إلا على `127.0.0.1` بقصد: دماغ زبير لا يخرج من الجهاز، ولا
يُفتَح بابٌ إليه من الشبكة إلا بطلبٍ صريح من الأب.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys


def _serve(host: str, port: int, reload: bool) -> int:
    import uvicorn

    uvicorn.run("zubair.web.app:app", host=host, port=port, reload=reload, log_level="warning")
    return 0


def _exam(seeds: list[int] | None) -> int:
    from .brain.exam.run import SEEDS, format_report, run_exam

    report = asyncio.run(run_exam(seeds or SEEDS))
    print(format_report(report))
    # الامتحان يُخبر الصَّدفة بحاله: سقوطُ بندٍ واحد يُوقف تكاملاً مستمراً
    return 0 if report.passed == report.total else 1


def _glia(path: str, clean: bool, exam: bool) -> int:
    """مراجعةُ الدبقيّات على نسخةٍ محفوظة من دماغ (ملفُّ «نزّل دماغه») — جافّةً إلا بـ`--clean`."""
    from pathlib import Path

    from .brain.brain import Zubair
    from .brain.core.glia import review
    from .brain.core.persist import MemoryStorage

    async def go() -> int:
        raw = Path(path).read_text(encoding="utf-8")
        storage = MemoryStorage()
        child = await Zubair.create(storage=storage, fresh=True, heritage=False)
        await child.adopt(raw)
        report = await review(child, storage, clean=clean, exam=exam)
        print(f"المراجعة في {report.duration_ms:.0f} م.ث — {report.said_ar}")
        by_kind: dict[str, int] = {}
        for f in report.findings:
            by_kind[f.kind] = by_kind.get(f.kind, 0) + 1
        print("ما وُجد:", ", ".join(f"{k}: {n}" for k, n in sorted(by_kind.items())) or "لا شيء")
        for f in report.findings:
            print(f"  [{f.kind}/{f.action}] {f.where} — {f.why}")
        if report.exam is not None:
            scores = report.exam.scores()
            print("الامتحان الحيّ:", json.dumps(scores, ensure_ascii=False))
        if clean:
            out = Path(path).with_suffix(".cleaned.json")
            out.write_text(child.serialize(), encoding="utf-8")
            print(f"كُتبت النسخةُ المنظَّفة إلى: {out}")
        return 0

    return asyncio.run(go())


def _frontier(save: bool) -> int:
    from .brain.exam.frontier import format_report, run_frontier, save_baseline

    report = asyncio.run(run_frontier())
    print(format_report(report))
    if save:
        path = save_baseline(report)
        print(f"\nحُفظ خطّ الأساس إلى: {path}")
    # لا تُوقف بناءً: الجبهة تقيس ما لم يُبنَ بعد، فسقوطها هو الحال المتوقَّعة
    return 0


def _grazing(rounds: int, control: bool, sleep_after: bool, glia: bool) -> int:
    from .tools.grazing import ROUNDS
    from .tools.grazing import main as grazing_main

    return grazing_main(
        rounds if rounds > 0 else ROUNDS, control=control, sleep_after=sleep_after, glia=glia
    )


def _compare(old: str, new: str) -> int:
    from pathlib import Path

    from .tools.compare import compare as run_compare

    try:
        print(asyncio.run(run_compare(Path(old), Path(new))))
    except (OSError, ValueError) as error:
        print(f"تعذّرت المقارنة: {error}")
        return 1
    return 0


def _ownership() -> int:
    from .brain.core.ownership import format_table

    print(format_table())
    return 0


def _teach(dry: bool, out: str | None) -> int:
    from pathlib import Path

    from .tools.teach import teach

    return asyncio.run(teach(dry=dry, out=Path(out) if out else None))


def _crawl(seeds: list[str], pages: int) -> int:
    """يزحف على المواقع بدماغه الساكن على هذا الجهاز، ويقرأ ما وجد ويحفظ ما يجتاز مرشِّحه."""
    import asyncio

    from .brain.brain import Zubair
    from .brain.core.crawl import DEFAULT_SEEDS, crawl
    from .brain.core.persist import device_storage

    async def run() -> int:
        storage = device_storage()
        child = await Zubair.create(storage=storage, heritage=True)
        print(f"دماغه الساكن في: {storage.describe_ar}")
        found = await crawl(seeds or DEFAULT_SEEDS, max_pages=pages)
        for page in found:
            print(f"  قرأ: {page.title} — {page.url}")
        report = await child.crawl_read(found)
        for said in report.kept:
            print(f"  {said}")
        await child.save()
        print(report.said)
        return 0

    return asyncio.run(run())


def _converse(path: str) -> int:
    """يتعلّم أزواجَ التخاطب من ملفّ حوارات: دورٌ في كل سطر، وسطرٌ فارغ بين حوارٍ وحوار."""
    import asyncio
    from pathlib import Path

    from .brain.brain import Zubair
    from .brain.core.persist import device_storage

    text = Path(path).read_text(encoding="utf-8")
    dialogues = [[line for line in block.splitlines() if line.strip()] for block in text.split("\n\n")]

    async def run() -> int:
        storage = device_storage()
        child = await Zubair.create(storage=storage, heritage=True)
        heard = sum([await child.learn_conversation(turns) for turns in dialogues if len(turns) > 1])
        print(f"دماغه الساكن في: {storage.describe_ar}")
        print(f"سمع {heard} زوجاً من {len(dialogues)} حواراً، وصار يستعمل {child.conversation.learned_pairs} زوجاً متعلَّماً.")
        return 0

    return asyncio.run(run())


def _study(topics: int) -> int:
    """يدرس من منهج الإنترنت في أساسه بدماغه الساكن على هذا الجهاز: يبحث ويحفظ ما يجتاز مرشِّحه."""
    import asyncio

    from .brain.brain import Zubair
    from .brain.core.forage import graze
    from .brain.core.persist import device_storage

    async def run() -> int:
        storage = device_storage()
        child = await Zubair.create(storage=storage, heritage=True)
        print(f"دماغه الساكن في: {storage.describe_ar}")
        gaps = child.internet_curriculum(topics)
        if not gaps:
            print("أتمّ منهج الإنترنت في أساسه.")
            return 0
        card = await graze(child, child.appetite, rounds=len(gaps), judge=False, topics=gaps, accept=child.autonomous_accepts)
        for bite in card.bites:
            print(f"  {bite.shown}: {bite.said}" + (f" — {bite.warning}" if bite.warning else ""))
        await child.save()
        print(card.said)
        return 0

    return asyncio.run(run())


def _sources() -> int:
    """سجلُّ صدق المصادر كما حسبه دماغُه الساكن على هذا الجهاز."""
    import asyncio

    from .brain.brain import Zubair
    from .brain.core.persist import device_storage

    async def run() -> int:
        storage = device_storage()
        child = await Zubair.create(storage=storage, heritage=True)
        print(f"دماغه الساكن في: {storage.describe_ar}")
        rows = child.source_report()
        if not rows:
            print("لم يقرأ من مصدرٍ بعد.")
            return 0
        for row in rows:
            verdict = "يُؤخذ منه" if row.trusted else "لا يُؤخذ منه بلا شاهد"
            print(
                f"  {row.source}: أخذ {row.claims}، صُدِّق {row.confirmed}، نوزع {row.disputed}، "
                f"صُحِّح {row.corrected} — أخطاء {row.errors:g}، صدق {row.reliability:.0%}، "
                f"حضور {row.availability:.0%} من {row.requests} طلباً — {verdict}"
            )
        return 0

    return asyncio.run(run())


def _icons() -> int:
    from pathlib import Path

    from .tools.icons import generate_icons

    root = Path(__file__).resolve().parents[1]
    for item in generate_icons(root):
        print(f"{item.file} — {item.size_bytes / 1024:.1f} كيلوبايت")
    return 0


def main(argv: list[str] | None = None) -> int:
    # ————— `grow` يُلتقَط قبل التحليل، وهذا ليس التفافاً على argparse —————
    #
    # راياتُه ستٌّ (`--eat` و`--permit` و`--every`…) وموضعُها `tools/grow.py`
    # لأنه يُنادى منه مباشرةً أيضاً. وكتابتُها هنا ثانيةً تعني قائمتين تفترقان.
    # و`REMAINDER` لا تنفع: argparse يرفض رايةً لا يعرفها في أمرٍ فرعيّ قبل أن
    # تصل إليها — جُرِّب فسقط `zubair grow --limit 4` بـ«unrecognized arguments».
    args_in = sys.argv[1:] if argv is None else argv
    if args_in and args_in[0] == "grow":
        from .tools.grow import main as grow_main

        return grow_main(args_in[1:])

    # `world` بمنطق `grow` نفسِه: راياتُه في `world/phase1.py` لأنه يُنادى منه مباشرةً أيضاً (`python -m zubair.world.phase1`)
    if args_in and args_in[0] == "world":
        from .world.phase1 import main as world_main

        return world_main(args_in[1:])

    # `world2` (المرحلة ٢، عاملُ العالم) من `lab/` المحايدة — لا من `world/` (الذي لا يستورد الدماغ) ولا `brain/` (الذي لا يستورد العالم)
    if args_in and args_in[0] == "world2":
        from .lab.phase2 import main as world2_main

        return world2_main(args_in[1:])

    # `lessons` بمنطق `grow` نفسِه: راياتُه في `tools/lessons.py`
    if args_in and args_in[0] == "lessons":
        from .tools.lessons import main as lessons_main

        return lessons_main(args_in[1:])

    # `corpus` بنفس منطق `grow`: أمرُه الفرعيّ له `argparse` خاصّ (`build`/
    # `lookup`/`stats`) بموضعٍ ورايات مختلفة عن أوامر الجذر، فلا تُزدوَج هنا.
    if args_in and args_in[0] == "corpus":
        from .tools.corpus import main as corpus_main

        return corpus_main(args_in[1:])

    if args_in and args_in[0] == "embed-model":
        from .tools.embed_model import main as embed_model_main

        return embed_model_main(args_in[1:])

    # `wiki-pack` كـ`corpus`: أمرٌ فرعيّ له `argparse` خاصّ (extract/build/apply) برايات مختلفة، يُلتقَط قبل التحليل.
    if args_in and args_in[0] == "wiki-pack":
        from .tools.wiki_pack import main as wiki_pack_main

        return wiki_pack_main(args_in[1:])

    # عينُه على الورق: ثلاثُ أدواتٍ حاسوبيةٍ بالنمط نفسه (رايةٌ خاصّة بكلٍّ منها)
    if args_in and args_in[0] == "letters-data":
        from .tools.letters_data import main as letters_data_main

        return letters_data_main(args_in[1:])

    if args_in and args_in[0] == "letters-train":
        from .tools.letters_train import main as letters_train_main

        return letters_train_main(args_in[1:])

    if args_in and args_in[0] == "letters-pages":
        from .tools.letters_pages import main as letters_pages_main

        return letters_pages_main(args_in[1:])

    parser = argparse.ArgumentParser(
        prog="zubair", description="زبير: عقلٌ عربيٌّ يعتمد على نفسه في المعلومات ويتعلّم مما يقرأ ومما يُعلَّم"
    )
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="يُشغّل الواجهة (الافتراضي)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8017)
    serve.add_argument("--reload", action="store_true")

    exam = sub.add_parser("exam", help="الامتحان المجمَّد")
    exam.add_argument("--seeds", default="", help="بذورٌ مفصولة بفواصل، وإلا فالثابتة")

    frontier = sub.add_parser("frontier", help="ورقة الجبهة: ما لا يستطيعه بعد")
    frontier.add_argument("--save", action="store_true", help="يحفظ النتيجة خطَّ أساسٍ يُقاس عليه")

    sub.add_parser("ownership", help="يطبع جدول الملكية")

    glia = sub.add_parser("glia", help="الدبقيّات: يراجع نسخةً محفوظة من دماغ ويقول ما كان سيحجره — جافّاً إلا بـ--clean")
    glia.add_argument("--brain", required=True, help="ملفُّ الدماغ (zubair.brain.v1.json من «نزّل دماغه»)")
    glia.add_argument("--clean", action="store_true", help="ينظّف فعلاً ويكتب النسخة المنظَّفة بجانب الملف")
    glia.add_argument("--no-exam", action="store_true", help="بلا الامتحان الحيّ (أسرع)")

    teach = sub.add_parser("teach", help="يعلّمه منهجاً كاملاً")
    teach.add_argument("--dry", action="store_true", help="بلا حفظ: للتجربة والقياس")
    teach.add_argument("--out", default=None, help="يكتب نسخةً إلى ملف بدل الحفظ في مكانه")

    # ويُذكَر ليظهر في `--help`، ولا تُكتب راياتُه هنا: هي في `tools/grow.py`
    # وحدَه، والأمرُ يُلتقَط قبل التحليل — انظر صدر `main`.
    sub.add_parser("grow", help="جوعه المعرفي، وأن يتعلّم وحده")

    sub.add_parser("battery", help="بطارية الجودة التشخيصية")
    sub.add_parser("ablation", help="قياس أثر الانتباه الذاتي بنزعه")

    grazing = sub.add_parser("grazing", help="يرعى على أدمغة الورقة ثم يعيدها ويطبع الفرق")
    # وصفرٌ لا `ROUNDS`: استيرادُ الأداة هنا يجرّ الدماغَ كلَّه لأجل رقمٍ واحد،
    # وبقيّةُ الأوامر تستورد عند النداء لا عند التحليل.
    grazing.add_argument(
        "--rounds", type=int, default=0, help="كم موضوعاً يرعاه على كلِّ دماغ (٢٠ إن لم يُذكر)"
    )
    grazing.add_argument(
        "--control",
        action="store_true",
        help="شاهدٌ موجب: يُطعِم كذباً معلوماً بدل الرعي، ليُعرَف أن الورقتين تريان",
    )
    grazing.add_argument(
        "--sleep-after",
        action="store_true",
        help="ينيم القوالب بعد رعيها، فيقيس أثر التدريب المؤجَّل لا الحفظ الفوري وحده",
    )
    grazing.add_argument(
        "--glia",
        action="store_true",
        help="يُشغّل الدبقيّات على القوالب بعد الرعي (أو بعد الكذب مع --control) ثم يعيد الورقتين ثالثةً",
    )
    compare = sub.add_parser(
        "compare", help="يقارن نسختين محفوظتين: أرقام نموٍّ وحقائق جديدة"
    )
    compare.add_argument("old", help="النسخة الأقدم (ملفّ JSON)")
    compare.add_argument("new", help="النسخة الأحدث (ملفّ JSON)")
    mechanisms = sub.add_parser(
        "mechanisms", help="مقاييسُ الآليات الثمانية (النسيان، التعوّد، التعميم، الاتساق، التواضع، الاختلاق، الزمن، اللسان)"
    )
    mechanisms.add_argument("--brain", help="نسخةٌ محفوظة من دماغ (JSON) — وإلا فوليدٌ بميراثه")
    mechanisms.add_argument("--out", help="ملفُّ JSON تُكتب فيه النتائج كلُّها")

    sub.add_parser("icons", help="يولّد أيقوناته")

    study = sub.add_parser("study", help="يدرس من منهج الإنترنت في أساسه: يبحث عن مواضيعه ويحفظ ما يجتاز مرشِّحه")
    study.add_argument("--topics", type=int, default=5, help="كم موضوعاً في هذه المرّة")

    converse = sub.add_parser("converse", help="يتعلّم أزواجَ التخاطب من ملفّ حواراتٍ بشرية (دورٌ في كل سطر)")
    converse.add_argument("path", help="ملفٌّ نصّي: دورٌ في كل سطر، وسطرٌ فارغ بين الحوارات")

    crawl = sub.add_parser("crawl", help="يزحف على المواقع بنفسه ويقرأ ما وجد (robots.txt يُطاع)")
    crawl.add_argument("seeds", nargs="*", help="روابطُ يبدأ منها — وإلا فالمعرفة وموضوع")
    crawl.add_argument("--pages", type=int, default=5, help="أكثرُ ما يُفتح من صفحات")

    sub.add_parser("sources", help="سجلُّ صدق المصادر: ما أخذ من كلٍّ وأخطاؤه وحضورُه")
    sub.add_parser("world", help="تجربةُ المرحلة ١: عالمٌ ٢٠×٢٠ وجسدٌ بأربع حاجات واختباراتُها التسعة (--db --out --seeds --steps)")
    sub.add_parser("world2", help="تجربةُ المرحلة ٢: عاملُ العالم — نموذجٌ وقيمةٌ وتخطيطٌ وتقدّمُ تعلّم (--seeds --steps --db --out --jobs)")
    sub.add_parser("lessons", help="يراجع ما علّمه الأبُ على مصدرين مستقلّين ويكتب نسخةً مصحَّحة بجانب الملف (--brain --apply --drop)")

    # ويُذكَر ليظهر في `--help` فقط — رايتُه في `tools/corpus.py`، والأمرُ
    # يُلتقَط قبل التحليل كـ`grow` تماماً — انظر صدر `main`.
    sub.add_parser("corpus", help="يبني فهرساً محلياً من مدوّنة ويكيبيديا")
    sub.add_parser("wiki-pack", help="يحوّل مدوّنة ويكيبيديا حقائقَ يقبلها دماغ زبير (extract/build/apply)")
    sub.add_parser("embed-model", help="يبني نموذج التضمين المحلي لأصول أندرويد")
    sub.add_parser("letters-data", help="يولّد أسطراً عربية يرسمها المتصفّح لتعليم عينه القراءة")
    sub.add_parser("letters-train", help="يعلّم عينَه قراءة الحروف من تلك الأسطر")
    sub.add_parser("letters-pages", help="يرسم صفحة اختبارٍ ممسوحة ويلفّها في PDF")

    args = parser.parse_args(argv)

    match args.command:
        case "exam":
            seeds = [int(s, 0) for s in args.seeds.split(",") if s.strip()] or None
            return _exam(seeds)
        case "glia":
            return _glia(args.brain, args.clean, not args.no_exam)
        case "frontier":
            return _frontier(args.save)
        case "ownership":
            return _ownership()
        case "teach":
            return _teach(args.dry, args.out)
        case "battery":
            from .tools.battery import main as battery_main

            return battery_main()
        case "ablation":
            from .tools.ablation import main as ablation_main

            return ablation_main()
        case "grazing":
            return _grazing(args.rounds, args.control, args.sleep_after, args.glia)
        case "compare":
            return _compare(args.old, args.new)
        case "mechanisms":
            from .tools.mechanisms import main as mechanisms_main

            return mechanisms_main(args.brain, args.out)
        case "icons":
            return _icons()
        case "crawl":
            return _crawl(args.seeds, args.pages)
        case "converse":
            return _converse(args.path)
        case "study":
            return _study(args.topics)
        case "sources":
            return _sources()
        case _:
            host = getattr(args, "host", "127.0.0.1")
            port = getattr(args, "port", 8017)
            reload = getattr(args, "reload", False)
            print(f"زبير يستيقظ على http://{host}:{port}")
            return _serve(host, port, reload)


if __name__ == "__main__":
    sys.exit(main())
