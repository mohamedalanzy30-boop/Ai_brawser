"""————— wiki-pack: حزمةُ معرفةٍ من مدوّنة ويكيبيديا المحلية إلى دماغ زبير —————

طلب الأب (2026-09-30): تحويلُ ملفّ ويكيبيديا العربية الكامل إلى صيغةٍ يقبلها مخّ زبير. والمخّ لا يقبل إلا نسخةَ دماغٍ
كاملة (صيغة «نزّل نسخة»/الاسترجاع)، ويحفظ الحقيقةَ عن **موضوعٍ من كلمةٍ واحدة** وحده. فهذه الأداةُ ثلاثُ خطوات:

  zubair wiki-pack extract --db corpus.db --out raw/    يقرأ كلَّ موضوعٍ بارز **بطريق زبير نفسه** (`look_up` +
                                                        `curriculum_accepts`) ويكتب ما قَبِله أسطرَ JSONL مجزّأة.
  zubair wiki-pack build --raw raw/ --out pack.json     يصفّي المستخرَج بقواعدِ جودةٍ قِيست بالعين، ملفَّ JSON واحداً.
  zubair wiki-pack apply --brain in.json --pack pack.json --out out.json
                                                        يدمج الحزمة في نسخة دماغٍ (أو `fresh`) بوسم «المقروء»، ثم يتحقّق:
                                                        صفرُ تغييرٍ لما عُلِّم، وانجرافُ جملٍ عادية، وإعادةُ تحميل.

كلُّ ما تُدخله الحزمة موسومٌ **«المقروء»**: لا يبلغ اليقين، ويُقال «بظنّي»، ولا يُكتب فوق موضوعٍ يعرف عنه شيئاً (ميراثاً
أو من أبيه) — تماماً كمنهج المدوّنة على الجوال (`web/app.py:_corpus_gaps`). والحارسُ على الاختلاق هو `zubair grazing`.

القياسُ الأصلي (2026-09-30، مدوّنةٌ من ١٬٢٨٧٬٩٣١ مقالة، ٢٢٬٨٨٤ موضوعاً بارزاً بطولٍ ≥ ٢٠٠٠ حرف): ٨٬٤٨٦ حقيقةً قبلها
المرشِّح. دُمجت في نسخةٍ من دماغ الأب الحقيقي: صفرُ تغييرٍ لما علّمه، والامتحان ١٧٤/١٧٤، والجبهة ٢٠١/٢٠٤ (سقطت `rul-01`
إلى **امتناعٍ لا اختلاق**: ويكيبيديا أدخلت أسماء أماكن تنتهي بـ«ـوش» فبطلت قاعدة «كلُّ ـوش نبات»)، والاختلاق **صفر**.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import glob
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# ————— الأجناسُ الملتبسةُ بعد التطبيع، والفارغةُ التي تصف اللفظَ لا الشيء (كلُّها من عيّنةٍ قُرئت بالعين) —————
_AMBIGUOUS = {"عالم"}  # عالِم/عالَم
_HOLLOW = {"كلمه", "علامه", "اسم", "اصل", "ناس", "شيء"}  # «علامة تجارية» مبتورة، «في الأصل»، «مجموعة من الناس»…
_PREPOSITIONS = {"في", "من", "الى", "على", "عن", "مع", "حول", "ضمن", "بين", "عند", "لدى", "منذ", "خلال", "حتى"}
_KINDS = {"جنس", "نوع", "فصيله", "رتبه", "صنف", "انواع", "اجناس", "فصائل"}  # «جنس من الثدييات» → الجنسُ صحيح
_PLURAL_TO_SINGULAR = {"مدن": "مدينه"}
_PUNCT = str.maketrans(dict.fromkeys("،؛,.:()«»\"؟?!", " "))
_MARKS = str.maketrans(dict.fromkeys("ًٌٍَُِّْٰـ"))


# ————— استخراج: طريقُ زبير نفسه، موضوعاً بعد موضوع —————


def _shard(db: str, min_len: int, index: int, workers: int, out: Path) -> tuple[int, int]:
    """جزءٌ واحد من الاستخراج (عمليةٌ مستقلّة): يقرأ مواضيعَه بـ`look_up` ويكتب ما قَبِله `curriculum_accepts`.

    دماغُ العامل وليدٌ بميراثه في الذاكرة ويُرمى — لا يُحفَظ فيه شيء، فالاستخراجُ لا يغيّر أيَّ دماغ.
    """
    os.environ["ZUBAIR_CORPUS_DB"] = db
    os.environ["ZUBAIR_CORPUS_FIRST"] = "1"
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

    from ..brain.brain import Zubair
    from ..brain.core import local_corpus
    from ..brain.core.persist import MemoryStorage

    async def run() -> tuple[int, int]:
        topics = local_corpus.notable_topics(Path(db), min_len=min_len)[index::workers]
        done: set[str] = set()
        progress = out.with_suffix(".done")
        if out.exists():
            done |= {json.loads(ln)["key"] for ln in out.read_text(encoding="utf-8").splitlines() if ln.strip()}
        if progress.exists():
            done |= set(progress.read_text(encoding="utf-8").split())

        child = await Zubair.create(storage=MemoryStorage(), heritage=True, fresh=True)
        kept = seen = 0
        with out.open("a", encoding="utf-8") as sink, progress.open("a", encoding="utf-8") as mark:
            for key, title in topics:
                if key in done:
                    continue
                seen += 1
                try:
                    found = await child.look_up(title)
                except Exception:  # مقالةٌ تكسر القارئ لا توقف الجزء كلَّه
                    found = None
                if found is not None and found.fact is not None and child.curriculum_accepts(found):
                    f = found.fact
                    sink.write(json.dumps(
                        {"key": key, "title": title, "subject": f.subject, "object": f.object,
                         "relation": f.relation, "sentence": f.sentence}, ensure_ascii=False) + "\n")
                    kept += 1
                mark.write(key + "\n")
                if seen % 200 == 0:
                    sink.flush()
                    mark.flush()
        return seen, kept

    return asyncio.run(run())


def _extract(args: argparse.Namespace) -> int:
    db = str(Path(args.db).resolve())
    if not Path(db).is_file():
        print(f"لا فهرس عند {db} — ابنِه أوّلاً بـ«zubair corpus build».")
        return 1
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    workers = max(1, int(args.workers))
    started = time.time()
    parts = [out_dir / f"part{i}.jsonl" for i in range(workers)]
    print(f"يستخرج بطريق زبير من {db} على {workers} عمليات (min-len={args.min_len})…", flush=True)
    if workers == 1:
        seen, kept = _shard(db, args.min_len, 0, 1, parts[0])
        totals = [(seen, kept)]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_shard, db, args.min_len, i, workers, parts[i]) for i in range(workers)]
            totals = [f.result() for f in futures]
    seen = sum(s for s, _ in totals)
    kept = sum(k for _, k in totals)
    print(f"تمّ: {seen} موضوعاً، قُبل {kept}، في {time.time() - started:.0f}s. الأجزاء في {out_dir}")
    return 0


# ————— بناء: تصفيةٌ بقواعدِ جودة —————


def _position_ok(key: str, sentence: str, tokenize) -> bool:
    """أفي موضع الخبر؟ — لا بعد حرف جرّ (إلا «من» بعد جنس/نوع) ولا ملتصقاً بأداة («بالاسم»، «والكلمة»)."""
    words = sentence.translate(_PUNCT).split()[:10]  # موضع التعريف كما في `Zubair._plausible_definition`
    for i, word in enumerate(words):
        toks = tokenize(word)
        if not toks or _strip(toks[0]) != key:
            continue
        if toks[0] not in (key, f"ال{key}"):
            return False
        prev = (tokenize(words[i - 1]) or [""])[0] if i else ""
        if prev in _PREPOSITIONS:
            before = (tokenize(words[i - 2]) or [""])[0] if i > 1 else ""
            earlier = {(tokenize(w) or [""])[0] for w in words[: i - 1]}
            return (prev == "عن" and before == "عباره") or (prev == "من" and bool(earlier & _KINDS))
        return True
    return False


def _is_instrument(sentence: str, tokenize) -> bool:
    """«اله» في جملته مكتوبةٌ «آلة» لا «إله» — بالكلمة الخام، فالتطبيع يمحو الفرق."""
    for word in sentence.translate(_PUNCT).split()[:10]:
        toks = tokenize(word)
        if toks and _strip(toks[0]) == "اله":
            return "آل" in word.translate(_MARKS)
    return False


_strip = None  # يُضبَط في `_build` بعد استيراد الحزمة


def _build(args: argparse.Namespace) -> int:
    global _strip
    from ..brain.core.text import tokenize
    from ..brain.lobes.parietal import fact_key

    _strip = fact_key
    rows = [json.loads(ln) for p in sorted(glob.glob(str(Path(args.raw) / "part*.jsonl")))
            for ln in Path(p).read_text(encoding="utf-8").splitlines() if ln.strip()]
    dropped: collections.Counter[str] = collections.Counter()
    kept = []
    for row in rows:
        obj = row["object"]
        if obj in _AMBIGUOUS:
            dropped["ملتبس"] += 1
        elif obj == "اله" and not _is_instrument(row["sentence"], tokenize):
            dropped["إله لا آلة"] += 1
        elif obj in _HOLLOW:
            dropped["جنس فارغ"] += 1
        elif not _position_ok(obj, row["sentence"], tokenize):
            dropped["ليس في موضع الخبر"] += 1
        else:
            row["object"] = _PLURAL_TO_SINGULAR.get(obj, obj)
            row["relation"] = "جنس"
            kept.append(row)
    Path(args.out).write_text(json.dumps(kept, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"داخلٌ {len(rows)}، قُبل {len(kept)}، أُسقط {sum(dropped.values())}: {dict(dropped)}")
    print(f"الحزمة النهائية: {args.out}")
    return 0


# ————— دمج: بوسم «المقروء»، ثم تحقّق —————

_ORDINARY = (
    "القطة حيوان", "الشمس نجم", "البحر واسع", "الوردة زهرة", "الذهب معدن",
    "شو القطة؟", "مين انت؟", "ليش السما زرقا", "وين البيت", "هل القطة حيوان؟",
    "أحسنت", "برافو", "ممتاز", "شاطر", "لا غلط", "خطأ", "مش صح",
    "مرحبا", "السلام عليكم", "هلا", "صباح الخير", "اليوم الجو حلو", "تعبت من الشغل", "الحمد لله",
)


def _surface(key: str, sentence: str, tokenize, tokenize_surface) -> str | None:
    """صورةُ المفتاح كما كُتبت في الجملة («دوله» ← «دولة»)، أو None إن لم تُطابَق رمزاً برمز — فلا يتكلّم زبير بالمطبَّع."""
    toks, surfaces = tokenize(sentence), tokenize_surface(sentence)
    if len(toks) != len(surfaces):
        return None
    for tok, surface in zip(toks, surfaces, strict=True):
        if tok == key:
            plain = surface.translate(_MARKS)
            return plain if tokenize(plain) == [tok] else None
    return None


async def _merge(child, pack: list[dict]) -> tuple[int, int]:
    from ..brain.core.hunger import note_reading
    from ..brain.core.reading import ReadFact
    from ..brain.core.text import tokenize, tokenize_surface

    added = skipped = 0
    now = time.time() * 1000
    async with child.deferred_saves():
        for row in pack:
            if child.appetite.knows_of(row["key"]) or child.parietal.lookup_all(row["subject"]):
                skipped += 1
                continue
            fact = ReadFact(subject=row["subject"], object=row["object"], relation="جنس",
                            sentence=row["sentence"], state="جديد", known=None, known_from=None, accepted=True)
            said = [s for s in (_surface(row["subject"], row["sentence"], tokenize, tokenize_surface),
                                _surface(row["object"], row["sentence"], tokenize, tokenize_surface)) if s]
            if said:
                child.lexicon.perceive(" ".join(said), True)
            learned, _ = await child.absorb([fact])
            if learned:
                child.appetite.feed(row["key"], learned, now=now)
                note_reading(child, child.appetite, row["sentence"], skip={row["subject"], row["object"]})
                added += 1
    return added, skipped


def _facts(raw: str) -> dict:
    return {(f["subject"], f["relation"]): f for f in json.loads(raw)["lobes"]["parietal"]["facts"]}


def _apply(args: argparse.Namespace) -> int:
    async def run() -> int:
        from ..brain.brain import Zubair
        from ..brain.core.persist import MemoryStorage

        async def brain_from(raw: str):
            m = await Zubair.create(storage=MemoryStorage(), fresh=True)
            await m.adopt(raw)
            return m

        if args.brain == "fresh":
            raw_in = (await Zubair.create(storage=MemoryStorage(), fresh=True, heritage=True)).serialize()
        else:
            raw_in = Path(args.brain).read_text(encoding="utf-8")
        child = await brain_from(raw_in)
        raw_in = child.serialize()
        before = _facts(raw_in)

        pack = json.loads(Path(args.pack).read_text(encoding="utf-8"))
        started = time.perf_counter()
        added, skipped = await _merge(child, pack)
        raw_out = child.serialize()
        Path(args.out).write_text(raw_out, encoding="utf-8")

        after = _facts(raw_out)
        changed = [k for k, f in before.items() if after.get(k) != f]
        read_src = sum(1 for f in after.values() if f["taught_by"] == "المقروء")
        print(f"الحزمة {len(pack)}، أُضيف {added}، تُخطّي {skipped} (معروف)، في {time.perf_counter() - started:.0f}s")
        print(f"الحقائق: {len(before)} ← {len(after)} (المقروء منها {read_src})")
        print(f"حقائقُ كانت وتغيّرت: {len(changed)} {changed[:5]}")
        print(f"الدماغ: {len(raw_in.encode()) / 1e6:.2f} ← {len(raw_out.encode()) / 1e6:.2f} ميغابايت")
        reloaded = await brain_from(raw_out)
        print(f"إعادة تحميلٍ سليمة: {len(reloaded.parietal.facts)} حقيقة")

        if not args.no_probes:
            drift = 0
            for line in _ORDINARY:
                m1, m2 = await brain_from(raw_in), await brain_from(raw_out)
                a, c = (await m1.hear(line)).text, (await m2.hear(line)).text
                if a != c:
                    drift += 1
                    print(f"   جملةٌ عادية تبدّل ردُّها: {line}: «{a}» ← «{c}»")
            print(f"جملٌ عادية تبدّل ردُّها: {drift}/{len(_ORDINARY)}")
        if changed:
            print("⚠ تغيّرت حقائقُ كانت محفوظة — راجِع قبل الاسترجاع.")
            return 1
        return 0

    return asyncio.run(run())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="zubair wiki-pack", description="حزمةُ معرفةٍ من ويكيبيديا إلى دماغ زبير")
    sub = parser.add_subparsers(dest="step", required=True)

    ex = sub.add_parser("extract", help="يقرأ المواضيع البارزة بطريق زبير ويكتب المستخرَج مجزّأً")
    ex.add_argument("--db", required=True, help="فهرسُ المدوّنة (corpus.db)")
    ex.add_argument("--out", required=True, help="مجلَّدُ الأجزاء (part*.jsonl)")
    ex.add_argument("--min-len", type=int, default=2000, help="أقصرُ مقالةٍ تُقرأ (حرفاً خاماً)")
    ex.add_argument("--workers", type=int, default=6, help="كم عمليةً متوازية")

    bd = sub.add_parser("build", help="يصفّي المستخرَج بقواعد الجودة إلى حزمةٍ نهائية")
    bd.add_argument("--raw", required=True, help="مجلَّدُ الأجزاء من extract")
    bd.add_argument("--out", required=True, help="ملفُّ الحزمة النهائي (JSON)")

    ap = sub.add_parser("apply", help="يدمج الحزمة في نسخة دماغٍ بوسم «المقروء» ثم يتحقّق")
    ap.add_argument("--brain", required=True, help="نسخةُ دماغٍ (JSON) أو «fresh» لوليدٍ بميراثه")
    ap.add_argument("--pack", required=True, help="ملفُّ الحزمة من build")
    ap.add_argument("--out", required=True, help="نسخةُ الدماغ الناتجة (JSON) — تُسترجَع من «نموّه»")
    ap.add_argument("--no-probes", action="store_true", help="بلا فحص انجراف الجمل العادية (أسرع)")

    args = parser.parse_args(argv)
    if args.step == "extract":
        return _extract(args)
    if args.step == "build":
        return _build(args)
    return _apply(args)
