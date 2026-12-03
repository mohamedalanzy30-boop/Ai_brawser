"""————— اختبار النسخ الاحتياطي التلقائي: سدُّ فجوة النسيان —————

زرّ «نزّل نسخة» يبقى يدوياً كما هو؛ هذا سدٌّ إضافي صامت: نسخةٌ داخل تخزين
الدماغ نفسه عند كل فتحٍ للتطبيق، إن مرّ أسبوعٌ على آخر واحدة، بلا تدخّل الأب
ولا نافذة تنزيل. والأهمّ هنا: أنه لا يتكرّر يومياً، ولا يُبقي أكثر من عددٍ
محدود من النسخ، ولا ينهار على سجلّ تواريخ تالف.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from conftest import newborn

import zubair.web.app as app_module
from zubair.brain.core.persist import MemoryStorage
from zubair.web.app import (
    AUTO_BACKUP_DATES_KEY,
    AUTO_BACKUP_EVERY_DAYS,
    AUTO_BACKUP_KEEP,
    AUTO_BACKUP_KEY_PREFIX,
    _maybe_auto_backup,
)


async def _dates(storage: MemoryStorage) -> list[str]:
    raw = await storage.read(AUTO_BACKUP_DATES_KEY)
    return json.loads(raw) if raw else []


def _freeze(monkeypatch: pytest.MonkeyPatch, year: int, month: int, day: int) -> None:
    """يُثبّت `datetime.now()` في `app.py` على تاريخٍ بعينه — لا ساعة الجهاز الحقيقية."""
    frozen = datetime(year, month, day, tzinfo=UTC)

    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:
            return frozen

    monkeypatch.setattr(app_module, "datetime", _FrozenDatetime)


async def test_أوّل_فتحٍ_يكتب_نسخة() -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)

    await _maybe_auto_backup(storage, zubair)

    dates = await _dates(storage)
    assert len(dates) == 1, f"نسخةٌ واحدة أُنشئت: {dates}"
    saved = await storage.read(f"{AUTO_BACKUP_KEY_PREFIX}{dates[0]}")
    assert saved is not None, "النسخة نفسها موجودةٌ في التخزين لا في السجلّ وحده"
    assert json.loads(saved), "وقابلةٌ للقراءة كلقطة دماغٍ صالحة"


async def test_فتحان_في_نفس_اليوم_لا_يُكرّران_النسخة() -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)

    await _maybe_auto_backup(storage, zubair)
    await _maybe_auto_backup(storage, zubair)

    assert len(await _dates(storage)) == 1, "فتحٌ ثانٍ في نفس اليوم لا يزيد نسخة"


async def test_ولا_قبل_مرور_أسبوع(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)
    await storage.write(AUTO_BACKUP_DATES_KEY, json.dumps(["2026-01-01"]))

    _freeze(monkeypatch, 2026, 1, 1 + AUTO_BACKUP_EVERY_DAYS - 1)
    await _maybe_auto_backup(storage, zubair)

    assert await _dates(storage) == ["2026-01-01"], "دون أسبوعٍ كامل لا نسخة جديدة"


async def test_وبعد_أسبوعٍ_كامل_تُكتَب_نسخةٌ_ثانية(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)
    await storage.write(AUTO_BACKUP_DATES_KEY, json.dumps(["2026-01-01"]))

    _freeze(monkeypatch, 2026, 1, 1 + AUTO_BACKUP_EVERY_DAYS)
    await _maybe_auto_backup(storage, zubair)

    dates = await _dates(storage)
    assert dates == ["2026-01-01", "2026-01-08"], f"نسخةٌ ثانية بعد أسبوع: {dates}"
    assert await storage.read(f"{AUTO_BACKUP_KEY_PREFIX}2026-01-08") is not None


async def test_لا_تُستبقى_أكثر_من_الحدّ(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)

    day = 1
    for _ in range(AUTO_BACKUP_KEEP + 2):
        _freeze(monkeypatch, 2026, 1, day)
        await _maybe_auto_backup(storage, zubair)
        day += AUTO_BACKUP_EVERY_DAYS

    dates = await _dates(storage)
    assert len(dates) == AUTO_BACKUP_KEEP, f"أكثر من الحدّ المسموح: {dates}"
    # والأقدم حُذف فعلياً من التخزين لا من السجلّ وحده
    oldest_removed = f"{AUTO_BACKUP_KEY_PREFIX}2026-01-01"
    assert await storage.read(oldest_removed) is None, "الأقدم لم يُحذَف من التخزين"


async def test_سجلٌّ_تالف_لا_يُسقِط_النسخ_التلقائية() -> None:
    storage = MemoryStorage()
    zubair = await newborn(heritage=True)
    await storage.write(AUTO_BACKUP_DATES_KEY, "هذا ليس JSON صالحاً")

    await _maybe_auto_backup(storage, zubair)

    dates = await _dates(storage)
    assert len(dates) == 1, "سجلٌّ تالف يُقرَأ كغيابٍ لا كعطلٍ يُسقط الميزة"
