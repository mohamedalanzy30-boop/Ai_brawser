"""————— zubair corpus: مدوّنة ويكيبيديا العربية محلياً —————

أداةُ حاسوبٍ بحتة، لا تمسّ أندرويد ولا `brain/` في مسار التشغيل: تأخذ مخرَج
WikiExtractor (مجلّدات `AA/wiki_00`... كلُّ سطرٍ JSON فيه `title` و`text`) وتبنيها
فهرساً واحداً مضغوطاً — SQLite بمفتاحٍ هو نفس `library.key_of` (بلا «ال»)، والنصّ
مضغوطٌ بـzstd بقاموسٍ مدرَّب على عيّنة من المدوّنة نفسها.

وقِيس قبل الاختيار لا خُمِّن: على عيّنة حقيقية من هذه المدوّنة (١٧٥١ مقالة)،
zlib أعطى ٣٫٢x، وbz2 ٣٫٨٥x، وlzma حوالي ٣٫٣x (عبء الكتلة الصغيرة يأكل ميزته)،
وzstd بقاموس ١١٠ كيلوبايت ٤٫٦٣x، وبقاموس ٤٠٠ كيلوبايت ٥٫٢٩x — وهو الأقوى، وفكّ
ضغطه دون المللي ثانية للمقالة فلا يُحسّ عند الاستعلام. المستوى ٢٢ لم يزد على ١٩
شيئاً على هذه البيانات فلا داعي للأبطأ.

والنصّ يُحفَظ بعد `web.clean()` تماماً كما يُحفَظ من الشبكة الحيّة — فمن يقرأ من
هنا لاحقاً (`fetch_local`) يحصل على نفس شكل `WebResult` الذي يُنتجه `fetch_topic`،
بلا تفريقٍ في المعالجة بين المصدرين.

**هذا الملف لا يُدخل شيئاً في مسار `look_up`/`forage` بعد** — بناءٌ وقياسٌ فقط،
حتى يُحسم أين يدخل هذا المصدر معرفة زبير (شبكةً أولاً أم محلياً أولاً أم أداة
منفصلة)، كما تنصّ قاعدة المشروع: لا يُوسَّع الرعي بلا قياس.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from ..brain.core.library import key_of
from ..brain.core.local_corpus import read_article
from ..brain.core.local_corpus import stats as _stats
from ..brain.core.web import MIN_USEFUL_CHARS, WebResult, clean, lead_definition

try:
    import zstandard as zstd
except ImportError:  # pragma: no cover — يُثبَّت بـ `pip install -e .[corpus]`
    zstd = None  # type: ignore[assignment]

#: حجم القاموس المدرَّب بالبايت — قِيس فأعطى أفضل نسبة في هذا المدى (انظر الصدر)
DICT_SIZE = 400_000

#: مستوى الضغط — ١٩ يبلغ سقف هذه البيانات، و٢٢ لا يزيد عليه شيئاً
COMPRESSION_LEVEL = 19

#: كم مقالةً تُؤخذ عيّنةً لتدريب القاموس قبل الفهرسة الكاملة
SAMPLE_FOR_DICT = 5000

#: كم صفّاً بين كل commit — معاملةٌ واحدة ضخمة أسرع من commit لكل صفّ
BATCH = 2000


@dataclass(slots=True)
class BuildStats:
    articles: int
    skipped_short: int
    duplicates: int
    raw_bytes: int
    compressed_bytes: int
    elapsed_seconds: float

    @property
    def ratio(self) -> float:
        return self.raw_bytes / self.compressed_bytes if self.compressed_bytes else 0.0


def _iter_articles(src: Path):
    """يمشي على كل ملفات WikiExtractor (`<AA>/wiki_NN`) سطراً سطراً، عنواناً ونصّاً."""
    shards = sorted(src.glob("*/wiki_*"))
    if not shards:
        raise RuntimeError(f"لم أجد ملفات wiki_* تحت {src} — أهو مسار WikiExtractor صحيح؟")
    for shard in shards:
        with shard.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                title = obj.get("title")
                text = obj.get("text")
                if isinstance(title, str) and isinstance(text, str) and title.strip() and text.strip():
                    yield title.strip(), text


def _train_dictionary(src: Path, sample_size: int) -> zstd.ZstdCompressionDict:
    sample: list[bytes] = []
    for _, text in _iter_articles(src):
        cleaned = clean(text)
        if len(cleaned) < MIN_USEFUL_CHARS:
            continue
        sample.append(cleaned.encode("utf-8"))
        if len(sample) >= sample_size:
            break
    if not sample:
        raise RuntimeError(f"لم أجد أي مقالة صالحة للتدريب تحت {src}")
    return zstd.train_dictionary(DICT_SIZE, sample)


def build(src: Path, out: Path, *, progress_every: int = 50_000) -> BuildStats:
    """يبني الفهرس كاملاً: يمرّ على المدوّنة مرّةً لتدريب القاموس، ومرّةً للفهرسة."""
    if zstd is None:
        raise RuntimeError("zstandard غير مثبَّتة: pip install -e .[corpus]")

    started = time.time()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    print(f"يدرَّب القاموس على عيّنة {SAMPLE_FOR_DICT} مقالة...")
    dict_data = _train_dictionary(src, SAMPLE_FOR_DICT)
    compressor = zstd.ZstdCompressor(level=COMPRESSION_LEVEL, dict_data=dict_data)

    conn = sqlite3.connect(out)
    conn.isolation_level = None  # تحكّمٌ صريح بالمعاملة: `BEGIN` أدناه لا معاملةٌ ضمنية تصطدم به
    try:
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        conn.execute(
            "CREATE TABLE articles ("
            "key TEXT PRIMARY KEY, title TEXT NOT NULL, text BLOB NOT NULL, raw_len INTEGER NOT NULL"
            ")"
        )
        conn.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v BLOB NOT NULL)")
        conn.execute("INSERT INTO meta (k, v) VALUES ('dict', ?)", (dict_data.as_bytes(),))
        conn.execute("INSERT INTO meta (k, v) VALUES ('source', ?)", (str(src).encode("utf-8"),))

        seen: dict[str, tuple[int, int]] = {}  # key -> (raw_len, compressed_len) المخزَّنان فعلاً
        articles = 0
        skipped_short = 0
        duplicates = 0
        raw_bytes = 0
        compressed_bytes = 0

        conn.execute("BEGIN")
        print("يبني الفهرس الكامل...")
        for title, text in _iter_articles(src):
            cleaned = clean(text)
            if len(cleaned) < MIN_USEFUL_CHARS:
                skipped_short += 1
                continue
            key = key_of(title)
            if not key:
                skipped_short += 1
                continue
            encoded = cleaned.encode("utf-8")
            prev = seen.get(key)
            is_new_row = prev is None
            if prev is not None:
                duplicates += 1
                prev_len, prev_compressed = prev
                if prev_len >= len(encoded):
                    continue  # ما سبق أطول أو يساويه — يبقى هو
                raw_bytes -= prev_len  # يُستبدَل لا يُضاف
                compressed_bytes -= prev_compressed  # نفسه: الصفّ يُستبدَل لا يُضاف صفٌّ جديد
            compressed = compressor.compress(encoded)
            conn.execute(
                "INSERT OR REPLACE INTO articles (key, title, text, raw_len) VALUES (?, ?, ?, ?)",
                (key, title, compressed, len(encoded)),
            )
            seen[key] = (len(encoded), len(compressed))
            raw_bytes += len(encoded)
            compressed_bytes += len(compressed)
            if is_new_row:
                articles += 1  # لا يُعَدّ الاستبدال: الصفّ نفسه، لا صفٌّ إضافي

            if articles % progress_every == 0:
                elapsed = time.time() - started
                print(f"  {articles:>9,} مقالة — {elapsed:6.0f} ثانية")

        conn.execute("CREATE INDEX idx_articles_key ON articles(key)")
        conn.execute("INSERT INTO meta (k, v) VALUES ('count', ?)", (str(articles).encode("utf-8"),))
        conn.commit()
    finally:
        conn.close()

    return BuildStats(
        articles=articles,
        skipped_short=skipped_short,
        duplicates=duplicates,
        raw_bytes=raw_bytes,
        compressed_bytes=compressed_bytes,
        elapsed_seconds=time.time() - started,
    )


# ————— الاستعلام: للاختبار والقياس، لا مسلكاً في `look_up` بعد —————


def fetch_local(topic: str, db: Path) -> WebResult:
    """يبحث عن الموضوع في الفهرس المحلي، ويعيد `WebResult` بنفس شكل `fetch_topic`.

    والاستعلامُ نفسه في `brain/core/local_corpus.py` الآن — يستعمله هذا وأداةُ
    التعلّم الحيّة معاً (`web.fetch_topic`)، فلا يُكتب مرّتين. هذه الدالّة
    تُلبسه شكل `WebResult` وحده، لرسائل CLI بالعربية.
    """
    source = f"ويكيبيديا (نسخة محلية): {topic}"
    if not db.exists():
        return WebResult("", source, "لا فهرس محلي مبنيّ بعد.")
    if zstd is None:
        return WebResult("", source, "zstandard غير مثبَّتة: pip install -e .[corpus]")

    article = read_article(topic, db)
    if article is None:
        return WebResult("", source, f"لم أجد «{topic}» في المدوّنة المحلية.")

    return WebResult(
        article.text,
        f"ويكيبيديا (نسخة محلية): {article.title}",
        None,
        title=article.title,
        definition=lead_definition(article.title, article.text),
    )


def stats(db: Path) -> str:
    return _stats(db)


# ————— CLI —————


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="zubair corpus", description="مدوّنة ويكيبيديا محلياً")
    sub = parser.add_subparsers(dest="action", required=True)

    build_p = sub.add_parser("build", help="يبني الفهرس من مخرَج WikiExtractor")
    build_p.add_argument("--src", type=Path, required=True, help="مجلد WikiExtractor (فيه AA/, AB/...)")
    build_p.add_argument("--out", type=Path, required=True, help="مسار ملفّ الفهرس (.db)")

    lookup_p = sub.add_parser("lookup", help="يبحث عن موضوع في الفهرس المحلي — للاختبار")
    lookup_p.add_argument("topic", help="الموضوع كما يُكتب في التطبيق")
    lookup_p.add_argument("--db", type=Path, required=True)

    stats_p = sub.add_parser("stats", help="إحصاءُ الفهرس")
    stats_p.add_argument("--db", type=Path, required=True)

    args = parser.parse_args(argv)

    if args.action == "build":
        result = build(args.src, args.out)
        print()
        print("———— تقرير البناء ————")
        print(f"مقالات مفهرسة: {result.articles:,}")
        print(f"قصيرةٌ استُبعدت: {result.skipped_short:,}")
        print(f"مفاتيح متكرّرة: {result.duplicates:,}")
        print(f"الخام: {result.raw_bytes / 1024 / 1024:.1f} MB")
        print(f"المضغوط: {result.compressed_bytes / 1024 / 1024:.1f} MB (نسبة {result.ratio:.2f}x)")
        print(f"الزمن: {result.elapsed_seconds / 60:.1f} دقيقة")
        return 0

    if args.action == "lookup":
        found = fetch_local(args.topic, args.db)
        print(f"المصدر: {found.source}")
        if found.warning:
            print(f"تحذير: {found.warning}")
        if found.text:
            print(f"النصّ ({len(found.text)} حرف): {found.text[:300]}...")
        if found.definition:
            print(f"التعريف: {found.definition.subject} ← {found.definition.object}")
        return 0 if found.text else 1

    if args.action == "stats":
        print(stats(args.db))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
