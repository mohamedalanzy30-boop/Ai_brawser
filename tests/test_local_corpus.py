"""————— اختبار الفهرس المحلي: بوّابةٌ صفرية حتى تُفعَّل، وسدٌّ حين تُفعَّل —————

مصدرٌ ثالث اختياري لمعرفة زبير (`zubair/brain/core/local_corpus.py`)، مربوطٌ
الآن بمسار `fetch_topic` الحيّ لا أداة بناءٍ منعزلة كما كان — انظر
`_local_fallback` في `zubair/brain/core/web.py`. وأهمّ ما يُحرَس هنا: أنه صفرٌ
تام بلا متغيّر البيئة `ZUBAIR_CORPUS_DB`، تماماً كغياب جسر Hexagon أو التضمين
الدلاليّ خارج الجوال (`npu.py`/`embed.py`) — ولا يُقدَّم على الشبكة الحيّة بل
يُلجأ إليه بعدها.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pytest
from conftest import newborn

from zubair.brain.core import local_corpus
from zubair.brain.core import web as web_module
from zubair.brain.core.forage import Gap, _bite
from zubair.brain.core.hunger import Appetite
from zubair.brain.core.library import key_of
from zubair.brain.core.web import MIN_USEFUL_CHARS, _local_fallback, fetch_topic

# `zstandard` إضافةٌ اختيارية (`corpus` في pyproject.toml): كانت تُستورَد هنا بلا حراسة فيسقط **جمعُ** الاختبارات
# كلِّها في بيئةٍ لا تحملها (`.venv312`) بدل أن يُتخطّى هذا الملف — وحارسُ عدد الاختبارات في README يجمع بالمفسّر نفسه
# فسقط معه. فالاستيرادُ يُحرَس والاختباراتُ **تبقى مجموعةً** (فيثبت العدد بين البيئتين) وتُتخطّى بعلّةٍ مكتوبة.
try:
    import zstandard as zstd
except ImportError:
    zstd = None

needs_zstd = pytest.mark.skipif(zstd is None, reason="zstandard غير مثبّتة — `pip install -e .[corpus]`")
pytestmark = needs_zstd

_DICT = (
    zstd.ZstdCompressionDict(b"dummy dictionary content padding " * 4, dict_type=zstd.DICT_TYPE_RAWCONTENT)
    if zstd is not None
    else None
)


def _build_db(path: Path, entries: dict[str, tuple[str, str]]) -> None:
    """فهرسٌ صغيرٌ بنفس مخطّط `tools/corpus.py`: `entries` مفتاحُها العنوانُ
    الخام، وقيمتُها (العنوان المخزَّن، النصّ).
    """
    compressor = zstd.ZstdCompressor(dict_data=_DICT)
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE articles (key TEXT PRIMARY KEY, title TEXT NOT NULL, "
            "text BLOB NOT NULL, raw_len INTEGER NOT NULL)"
        )
        conn.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v BLOB NOT NULL)")
        conn.execute("INSERT INTO meta (k, v) VALUES ('dict', ?)", (_DICT.as_bytes(),))
        for raw_title, (title, text) in entries.items():
            encoded = text.encode("utf-8")
            conn.execute(
                "INSERT INTO articles (key, title, text, raw_len) VALUES (?, ?, ?, ?)",
                (key_of(raw_title), title, compressor.compress(encoded), len(encoded)),
            )
        conn.commit()
    finally:
        conn.close()


# ————— db_path: بوّابةٌ صفرية —————


def test_بلا_متغيّر_بيئة_لا_فهرس_يُلمَس(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(local_corpus.ENV_VAR, raising=False)
    assert local_corpus.db_path() is None


def test_مسارٌ_غير_موجود_يُعامَل_كغياب(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(local_corpus.ENV_VAR, str(tmp_path / "لا-يوجد.db"))
    assert local_corpus.db_path() is None


def test_مسارٌ_قائم_يُقرأ(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"القطة": ("قطة", "القطة حيوانٌ أليف من الثدييات.")})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    assert local_corpus.db_path() == db


# ————— read_article —————


def test_القراءة_تجد_المقالة_بمفتاح_key_of(tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    text = "القطة حيوانٌ أليف من الثدييات آكلات اللحوم." * 2
    _build_db(db, {"القطة": ("قطة", text)})
    article = local_corpus.read_article("القطه", db)  # صورةٌ مختلفة إملائياً، نفس المفتاح بعد التطبيع
    assert article is not None
    assert article.title == "قطة"
    assert article.text == text


def test_موضوعٌ_غائبٌ_عن_الفهرس_يعيد_None(tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"القطة": ("قطة", "نصٌّ ما")})
    assert local_corpus.read_article("زقفوط", db) is None


def test_ولا_شيء_دون_zstandard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"القطة": ("قطة", "نصٌّ ما")})
    monkeypatch.setattr(local_corpus, "zstd", None)
    assert local_corpus.available() is False
    assert local_corpus.read_article("القطة", db) is None


# ————— _local_fallback في web.py —————


def test_بلا_متغيّر_بيئة_السدّ_لا_يردّ_شيئاً(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(local_corpus.ENV_VAR, raising=False)
    assert _local_fallback("أي موضوع") is None


def test_السدّ_يقرأ_من_الفهرس_حين_يُضبَط(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    text = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2
    assert len(text) >= MIN_USEFUL_CHARS
    _build_db(db, {"الزقفوط": ("زقفوط", text)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))

    result = _local_fallback("الزقفوط")
    assert result is not None
    assert result.text == text
    assert result.source == "ويكيبيديا (نسخة محلية): زقفوط"


# ————— الدمج في fetch_topic: بعد الشبكة لا بدلاً منها —————


async def _network_offline(*_args: object, **_kwargs: object) -> None:
    raise httpx.ConnectError("لا اتصال — محاكاة اختبار")


async def _network_found_nothing(*_args: object, **_kwargs: object) -> None:
    return None


async def test_الشبكةُ_تُقدَّم_على_الفهرس_المحلي(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """موضوعٌ تجده الشبكةُ يُقدَّم على ما في الفهرس المحلي ولو كان موجوداً فيه أيضاً."""
    db = tmp_path / "corpus.db"
    _build_db(db, {"الشمس": ("شمس", "نصٌّ محلّي قديم — لا يجوز أن يظهر.")})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))

    async def from_network(*_args: object, **_kwargs: object):
        from zubair.brain.core.web import WebResult

        return WebResult("نصٌّ من الشبكة الحيّة، أحدث وأدقّ من الفهرس المحلي.", "ويكيبيديا: شمس", None, title="شمس")

    monkeypatch.setattr(web_module, "_summary", from_network)
    result = await fetch_topic("الشمس")
    assert "الشبكة الحيّة" in result.text
    assert result.source == "ويكيبيديا: شمس"


async def test_الفهرس_المحلي_يسدّ_حين_تعجز_الشبكة_عن_الإيجاد(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    text = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2
    _build_db(db, {"الزقفوط": ("زقفوط", text)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setattr(web_module, "_summary", _network_found_nothing)
    monkeypatch.setattr(web_module, "_closest_title", _network_found_nothing)

    result = await fetch_topic("الزقفوط")
    assert result.text == text
    assert "نسخة محلية" in result.source


async def test_الفهرس_المحلي_يسدّ_حين_تسقط_الشبكة_كلّياً(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    text = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2
    _build_db(db, {"الزقفوط": ("زقفوط", text)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setattr(web_module, "_summary", _network_offline)

    result = await fetch_topic("الزقفوط")
    assert result.text == text
    assert "نسخة محلية" in result.source
    assert result.offline is False  # وُجد فعلاً، فلا يُقال «بلا شبكة» عن جوابٍ حاضر


async def test_وبلا_فهرسٍ_محلي_يبقى_السلوك_القديم_بلا_كسر(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(local_corpus.ENV_VAR, raising=False)
    monkeypatch.setattr(web_module, "_summary", _network_offline)

    result = await fetch_topic("موضوعٌ لا وجود له")
    assert result.text == ""
    assert result.offline is True


# ————— والرعي وحده: نفس الطريق بلا كودٍ إضافي —————
#
# `forage._bite` تستدعي `Zubair.look_up` بعينها (`Forager` بروتوكولها)، و`look_up`
# هي التي تستدعي `fetch_topic` عبر `web_search`. فما يسدّه الفهرسُ المحلي هناك
# يسدّه في الرعي معه — بلا وصلةٍ ثانية يجب أن تُبنى ولا قياسٍ يخصّها وحدها،
# طالما الطريق واحد. وهذا الاختبار يثبّت ذلك بالرعي الحقيقي لا بالتتبّع النظري.


async def test_الرعي_نفسه_يسدّ_من_الفهرس_المحلي_حين_تسقط_الشبكة(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    text = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2
    _build_db(db, {"الزقفوط": ("زقفوط", text)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setattr(web_module, "_summary", _network_offline)

    zubair = await newborn(heritage=False)
    appetite = Appetite()
    gap = Gap(word="زقفوط", shown="الزقفوط", why="اختبار", weight=1.0)

    bite = await _bite(zubair, appetite, gap, allowed=True, now=0.0)

    assert bite.fact is not None, f"لم يجد شيئاً رغم وجوده في الفهرس المحلي: {bite.said}"
    assert bite.kept, "وُجد ولم يُحفَظ رغم الإذن"
    # وما رعاه وحده ينتظر في مكتبته حتى يُصادَف (المرحلة ٤)، ثم يدخل معرفتَه حين يُسأل عنه
    assert zubair.library.staged_for("زقفوط"), "لم يُحفَظ على رفّ مكتبته بعد الرعي"
    await zubair.hear("شو الزقفوط؟")
    assert zubair.parietal.lookup("زقفوط") is not None, "لم تدخل معرفته حين صادفه"


async def test_وبلا_إذنٍ_يُعرَض_ما_وجده_الفهرسُ_ولا_يُحفَظ(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    text = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2
    _build_db(db, {"الزقفوط": ("زقفوط", text)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setattr(web_module, "_summary", _network_offline)

    zubair = await newborn(heritage=False)
    appetite = Appetite()
    gap = Gap(word="زقفوط", shown="الزقفوط", why="اختبار", weight=1.0)

    bite = await _bite(zubair, appetite, gap, allowed=False, now=0.0)

    assert bite.fact is not None, "وجده الفهرسُ المحلي رغم عدم الإذن — العرضُ لا يحتاج إذناً"
    assert not bite.kept, "لا يُحفَظ بلا إذنٍ قائم، ولو من الفهرس المحلي"
    assert zubair.parietal.lookup("زقفوط") is None, "لم تدخل معرفته بلا إذن"
