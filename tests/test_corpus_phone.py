"""ويكيبيديا على الجوال: أين يُوضَع الفهرس، ومتى يُسأل قبل الشبكة.

الفهرسُ ملفٌّ واحد (`corpus.db`) يضعه الأب في مجلّد التطبيق بـ`adb push`. وما يُحرَس
هنا: أنه صفرٌ تامّ حتى يوضَع، وأنّ المتغيّر يعلو الموضعَ المعلَن، وأنّ «الفهرسُ
أوّلاً» **لا يكون إلا بضبطٍ صريح** — الافتراضيُّ الشبكةُ أوّلاً كما كان.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_local_corpus import _build_db, needs_zstd

from zubair.brain.core import local_corpus
from zubair.brain.core import web as web_module
from zubair.brain.core.web import WebResult, fetch_topic

pytestmark = needs_zstd  # `_build_db` تحتاج `zstandard` — انظر `test_local_corpus.py`

_TEXT = "الزقفوط نباتٌ خياليٌّ للاختبار وحده، وطولُه يتجاوز أدنى ما يُقبَل." * 2


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(local_corpus.ENV_VAR, raising=False)
    monkeypatch.delenv(local_corpus.FIRST_VAR, raising=False)


def _on_phone(monkeypatch: pytest.MonkeyPatch, folder: Path | None) -> None:
    monkeypatch.setattr(local_corpus, "android_external_files_dir", lambda: folder)


# ————— أين الفهرس —————


def test_على_الحاسوب_بلا_متغيّر_لا_فهرس(monkeypatch: pytest.MonkeyPatch) -> None:
    _on_phone(monkeypatch, None)
    assert local_corpus.db_path() is None


def test_على_الجوال_يُوجَد_في_مجلّد_التطبيق(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db = tmp_path / local_corpus.ANDROID_FILE
    _build_db(db, {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, tmp_path)
    assert local_corpus.db_path() == db


def test_على_الجوال_بلا_ملفٍّ_لا_فهرس(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _on_phone(monkeypatch, tmp_path)
    assert local_corpus.db_path() is None


def test_المتغيّر_يعلو_الموضع_المعلَن(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    phone = tmp_path / "phone"
    other = tmp_path / "other"
    phone.mkdir()
    other.mkdir()
    _build_db(phone / local_corpus.ANDROID_FILE, {"الزقفوط": ("زقفوط", _TEXT)})
    _build_db(other / "x.db", {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, phone)
    monkeypatch.setenv(local_corpus.ENV_VAR, str(other / "x.db"))
    assert local_corpus.db_path() == other / "x.db"


def test_متغيّرٌ_يشير_إلى_غير_موجود_لا_يسقط_إلى_الموضع_المعلَن(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ضبطٌ صريحٌ خاطئ يُقال غياباً، لا يُستبدَل بصمتٍ بملفٍّ آخر."""
    _build_db(tmp_path / local_corpus.ANDROID_FILE, {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, tmp_path)
    monkeypatch.setenv(local_corpus.ENV_VAR, str(tmp_path / "لا-يوجد.db"))
    assert local_corpus.db_path() is None


# ————— متى يُسأل أوّلاً —————


def test_الافتراضيّ_على_الحاسوب_الشبكة_أوّلاً(monkeypatch: pytest.MonkeyPatch) -> None:
    _on_phone(monkeypatch, None)
    assert local_corpus.prefer_local() is False


def test_على_الحاسوب_ولو_ضُبط_مسارُ_الفهرس_تبقى_الشبكة_أوّلاً(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, None)
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    assert local_corpus.prefer_local() is False


def test_على_الجوال_الفهرس_أوّلاً_حين_يضع_الأب_الملف(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _build_db(tmp_path / local_corpus.ANDROID_FILE, {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, tmp_path)
    assert local_corpus.prefer_local() is True


def test_على_الجوال_بلا_ملفٍّ_الشبكة_أوّلاً(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _on_phone(monkeypatch, tmp_path)
    assert local_corpus.prefer_local() is False


def test_ضبطٌ_صريحٌ_يعلو_الافتراض_على_الجوال(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _build_db(tmp_path / local_corpus.ANDROID_FILE, {"الزقفوط": ("زقفوط", _TEXT)})
    _on_phone(monkeypatch, tmp_path)
    monkeypatch.setenv(local_corpus.FIRST_VAR, "0")
    assert local_corpus.prefer_local() is False


@pytest.mark.parametrize(("value", "expected"), [("1", True), ("true", True), ("YES", True), ("0", False), ("", False)])
def test_الفهرس_أوّلاً_بضبطٍ_صريح_وحده(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: bool
) -> None:
    monkeypatch.setenv(local_corpus.FIRST_VAR, value)
    assert local_corpus.prefer_local() is expected


async def test_الفهرس_أوّلاً_لا_يلمس_الشبكة_حين_يجد(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"الزقفوط": ("زقفوط", _TEXT)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setenv(local_corpus.FIRST_VAR, "1")

    async def never(*_a: object, **_k: object) -> None:
        raise AssertionError("لا يجوز أن تُطلَب الشبكةُ والفهرس عنده المقالة")

    monkeypatch.setattr(web_module, "_summary", never)
    monkeypatch.setattr(web_module, "_closest_title", never)

    result = await fetch_topic("الزقفوط")
    assert result.text == _TEXT
    assert "نسخة محلية" in result.source


async def test_الفهرس_أوّلاً_ثم_الشبكة_حين_يغيب_الموضوع(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"الزقفوط": ("زقفوط", _TEXT)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))
    monkeypatch.setenv(local_corpus.FIRST_VAR, "1")

    async def from_network(*_a: object, **_k: object) -> WebResult:
        return WebResult("نصٌّ من الشبكة الحيّة عن موضوعٍ ليس في الفهرس.", "ويكيبيديا: شمس", None, title="شمس")

    monkeypatch.setattr(web_module, "_summary", from_network)

    result = await fetch_topic("الشمس")
    assert result.source == "ويكيبيديا: شمس"


async def test_بلا_ضبط_الفهرس_أوّلاً_تبقى_الشبكة_أوّلاً(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db = tmp_path / "corpus.db"
    _build_db(db, {"الشمس": ("شمس", "نصٌّ محلّي — لا يجوز أن يظهر." * 4)})
    monkeypatch.setenv(local_corpus.ENV_VAR, str(db))

    async def from_network(*_a: object, **_k: object) -> WebResult:
        return WebResult("نصٌّ من الشبكة الحيّة، أحدث من الفهرس المحلي.", "ويكيبيديا: شمس", None, title="شمس")

    monkeypatch.setattr(web_module, "_summary", from_network)
    result = await fetch_topic("الشمس")
    assert "الشبكة الحيّة" in result.text
