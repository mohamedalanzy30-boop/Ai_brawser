"""————— الفهرس المحلي: مصدرٌ ثالث اختياري لمعرفة زبير —————

كان `zubair/tools/corpus.py` يبني فهرساً محلياً من مدوّنة ويكيبيديا العربية
(`zstd` + SQLite) **بلا أي صلة بمسار `look_up`/`forage` الحيّ** — أداةُ بناءٍ
وقياسٍ فقط، بقصدٍ صريح حتى يُحسم أين يدخل هذا المصدر معرفةَ زبير.

هذا الملف هو ذلك الحسم: استعلامُ القراءة الخامّ وحده، بلا معرفةٍ بشكل
`WebResult` (ذاك في `web.py`، ويستورد منه `tools/corpus.py` أصلاً بناءً —
فلو استورد هذا الملف `WebResult` من `web.py` واستوردَ `web.py` من هذا الملف
عاد الاستيرادُ دائرةً). فالحلّ عدمُ رسم الدائرة: هذا الملف يعرف `library.py`
وحدها، و`web.py` يستورده وحده (اتّجاهٌ واحد)، و`tools/corpus.py` يستورده
أيضاً بدل إعادة كتابة نفس الاستعلام (`fetch_local` كانت مكرَّرة حرفياً قبل
هذا الترحيل).

——— صفرٌ تامّ حتى يضعه الأب بيده ———

١) **رأيٌ محضٌ حتى يُفعَّل**: `db_path()` تعيد `None` فوراً ولا شيء غيرها يُلمَس ما لم
   يُضبَط متغيّر البيئة `ZUBAIR_CORPUS_DB` على مسارٍ قائم (الحاسوب)، أو **يوضَع
   الملفُّ `corpus.db` في مجلّد التطبيق الخاص على الجوال** (`adb push`، انظر
   `android/README.md`). لا مسار شخصيّ مكتوبٌ هنا، ولا مكانٌ ثانٍ يُخمَّن —
   تماماً كما `best_embedder()` في `embed.py` لا تخمّن جسراً.

٢) **`zstandard` اختياريةٌ على الحاسوب** (`pyproject.toml`
   `[project.optional-dependencies].corpus`)، ومثبَّتةٌ في تطبيق أندرويد
   (`build.gradle`، عجلةُ Chaquopy 0.22.0). فإن غابت يعود الاستيرادُ `None` بلا
   رمي، وتُعامَل كغيابِ فهرس — نفس مبدأ `npu.py`.

——— ومتى يُسأل قبل الشبكة ———

الافتراضيُّ الشبكةُ أوّلاً والفهرسُ سدٌّ بعدها. إلّا على الجوال إن وُضع الملف: فهو
أوّلاً (`prefer_local`)، وقد قِيس بـ`zubair grazing` قبل جعله كذلك.
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .library import key_of
from .persist import android_external_files_dir

try:
    import zstandard as zstd
except ImportError:  # لم تُثبَّت — الحال الافتراضية على كل منصّة إلا أداة البناء
    zstd = None  # type: ignore[assignment]

#: اسمُ متغيّر البيئة الذي يضبط مسار الفهرس المحلي — لا مسار شخصيّ مكتوبٌ هنا
ENV_VAR = "ZUBAIR_CORPUS_DB"


def available() -> bool:
    """أتُثبَّت `zstandard`؟ — بلا هذا لا فائدة من فتح أي فهرس أصلاً."""
    return zstd is not None


#: اسمُ الملف الذي يضعه الأب في مجلّد التطبيق على الجوال (`adb push`)
ANDROID_FILE = "corpus.db"

#: متغيّرُ البيئة الذي يجعل الفهرسَ أوّلَ ما يُسأل لا آخرَه
FIRST_VAR = "ZUBAIR_CORPUS_FIRST"


def _android_path() -> Path | None:
    """الفهرسُ حيث يضعه الأب على الجوال، إن كنّا على الجوال ووُجد هناك فعلاً.

    لا يُخمَّن مكانٌ آخر: مجلّدٌ واحد بلا ضبط، وموضعُه معلَنٌ في `android/README.md`.
    """
    folder = android_external_files_dir()
    if folder is None:
        return None
    path = folder / ANDROID_FILE
    return path if path.is_file() else None


def db_path() -> Path | None:
    """مسارُ الفهرس المحلي إن ضُبط ووُجد فعلاً، وإلا `None` صراحةً — بلا تخمين.

    المتغيّرُ أوّلاً (الحاسوب، والأب الذي يريد مساراً غير المعتاد)، ثم الموضعُ
    المعلَن على الجوال. وكلاهما غيابٌ تامّ حتى يضعه أحدٌ بيده.
    """
    raw = os.environ.get(ENV_VAR)
    if raw:
        path = Path(raw)
        return path if path.is_file() else None
    return _android_path()


def prefer_local() -> bool:
    """أيُسأل الفهرسُ قبل الشبكة؟

    الافتراضيُّ على الحاسوب أن الشبكة أوّلاً (أحدثُ وأدقّ عنواناً) والفهرسُ سدٌّ
    بعدها. وعلى الجوال، إن وضع الأبُ الملفَّ في مجلّد التطبيق بيده، فالفهرسُ
    أوّلاً: هو وضعه ليتعلّم منه بلا اتصال، فلا مهلةَ اثنتي عشرة ثانيةً لكلّ
    موضوعٍ ولا اعتمادَ على شبكة. وقد قِيس: `zubair grazing` بعشرين موضوعاً على
    ثلاثة أدمغة، الفهرسُ أوّلاً ٣٦ حقيقة والشبكةُ ٣٩، أحدَ عشر موضوعاً منها
    بالحقيقة نفسها، والامتحانُ ١٧٤/١٧٤ والاختلاقُ صفرٌ في الحالتين.

    وضبطُ المتغيّر صراحةً يعلو الافتراضين: `0` يعيد الشبكةَ أوّلاً حتى على
    الجوال، و`1` يجعل الفهرسَ أوّلاً على الحاسوب.
    """
    raw = os.environ.get(FIRST_VAR, "").strip().lower()
    if raw:
        return raw in ("1", "true", "yes")
    # لا ضبطَ للمسار (`ZUBAIR_CORPUS_DB`) ووُجد الملفُّ حيث يضعه الأب على الجوال
    return not os.environ.get(ENV_VAR) and _android_path() is not None


def _open_read_only(db: Path) -> sqlite3.Connection:
    """يفتح الفهرسَ للقراءة وحدها — والمسارُ **مُرمَّزٌ** في الرابط لا ملصوقٌ فيه كما هو.

    كان الرابطُ `f"file:{db}?mode=ro"`: ومجلّدٌ في اسمه «#» يقطعه SQLite عندها (بدايةُ جزءٍ لا مسار)، فيسقط
    `mode=ro` ويُفتَح مسارٌ مقصوصٌ للكتابة ويُخلَق ملفٌّ فارغٌ شاردٌ باسمه؛ و«%41» يُفكّ «A» فيُفتَح مجلّدٌ آخر.
    و`as_uri()` يرمّز المسافةَ و«#» و«%» والعربية، وSQLite يفكّها (`tests/test_audit_knowledge.py`).
    و`absolute()` لا `resolve()`: لا تُتبَع الوصلاتُ الرمزية، فيُفتَح المسارُ الذي أُعطي بعينه (على الجوال كما على الحاسوب).
    """
    return sqlite3.connect(db.absolute().as_uri() + "?mode=ro", uri=True)


@dataclass(slots=True)
class LocalArticle:
    #: عنوان المقالة كما وُجد في الفهرس — قد يخالف ما كتبه السائل
    title: str
    #: النصّ بعد فكّ الضغط، منظَّفٌ سلفاً وقت البناء (`web.clean()`)
    text: str


def read_article(topic: str, db: Path) -> LocalArticle | None:
    """يبحث عن الموضوع في الفهرس المحلي، أو `None` إن غاب الفهرسُ أو المقالة.

    و`key_of` وحدها تُطبِّع الموضوع — تنزع «ال» من كل كلمةٍ في العبارة، كما
    فعلت وقت البناء (`tools/corpus.py`)، فلا حاجة لتجربة صورٍ عدّة كما يفعل
    `web._candidates` مع عنوان ويكيبيديا الحرفيّ.
    """
    if zstd is None:
        return None

    key = key_of(topic.strip())
    conn = _open_read_only(db)
    try:
        dict_row = conn.execute("SELECT v FROM meta WHERE k = 'dict'").fetchone()
        row = conn.execute("SELECT title, text FROM articles WHERE key = ?", (key,)).fetchone()
    finally:
        conn.close()

    if row is None or dict_row is None:
        return None

    title, compressed = row
    dict_data = zstd.ZstdCompressionDict(dict_row[0])
    decompressor = zstd.ZstdDecompressor(dict_data=dict_data)
    text = decompressor.decompress(compressed).decode("utf-8")
    return LocalArticle(title=title, text=text)


#: أقصرُ مقالةٍ (بالحروف الخام) تُعدّ «بارزة» — قِيس على الفهرس الحقيقي (١٫٢٩ مليون مقالة): ٦٠٠٠ حرفٍ فأكثر بعنوانٍ من كلمةٍ
#: واحدة = نحو ٩٦٠٠ مقالة، أي مفاهيمُ وبلدانٌ ومدنٌ وأعلامٌ راسخة لا صفحاتُ توضيحٍ ولا مقالاتٌ يتيمة. ومسحُها ٣ ثوانٍ على الحاسوب.
NOTABLE_MIN_LEN = 6000

_ARABIC_TITLE = re.compile(r"^[ء-يٱ]{3,}$")


def notable_topics(db: Path, *, min_len: int = NOTABLE_MIN_LEN) -> list[tuple[str, str]]:
    """مواضيعُ بارزةٌ في الفهرس: (مفتاحٌ، عنوان) بعنوانٍ عربيٍّ من كلمةٍ واحدة، **الأطولُ مقالةً أولاً**.

    وهي مصدرُ «المنهج» الذي يرعى منه زبيرٌ حين لا تبقى له فجوةٌ تقوده (طلب الأب 2026-09-21: «احذف نظام الشبع وخلّه يتعلّم أكثر»):
    فجواتُه وحدها تنفد (قِيس على الجوال: ٢٨ فجوةً باقيةً كلُّها ألفاظُ كلامٍ لا مواضيع)، والفهرسُ لا ينفد. والطولُ مقياسُ رسوخ المفهوم
    لا جودةَ الجملة الأولى — فتبقى المقروءاتُ «بظنّي» ولا تنازع ما علّمه الأبُ ولا ما ورثه.
    """
    conn = _open_read_only(db)
    try:
        rows = conn.execute(
            "SELECT key, title FROM articles WHERE raw_len >= ? AND instr(key, ' ') = 0 ORDER BY raw_len DESC",
            (min_len,),
        ).fetchall()
    finally:
        conn.close()
    return [(key, title) for key, title in rows if _ARABIC_TITLE.match(title)]


def stats(db: Path) -> str:
    """وصفٌ موجزٌ للفهرس — عدد المقالات وحجمه، لأمر `zubair corpus stats`."""
    if not db.exists():
        return f"لا فهرس عند {db}"
    conn = _open_read_only(db)
    try:
        (count,) = conn.execute("SELECT COUNT(*) FROM articles").fetchone()
        (raw,) = conn.execute("SELECT COALESCE(SUM(raw_len), 0) FROM articles").fetchone()
    finally:
        conn.close()
    on_disk = db.stat().st_size
    ratio = raw / on_disk if on_disk else 0.0
    return (
        f"{count:,} مقالة — نصٌّ خام {raw / 1024 / 1024:.1f} MB، "
        f"على القرص {on_disk / 1024 / 1024:.1f} MB (نسبة {ratio:.2f}x)"
    )


__all__ = [
    "ANDROID_FILE",
    "ENV_VAR",
    "FIRST_VAR",
    "LocalArticle",
    "available",
    "db_path",
    "prefer_local",
    "read_article",
    "stats",
]
