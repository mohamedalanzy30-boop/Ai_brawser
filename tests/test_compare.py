"""————— اختبار مقارنة دماغين: أرقام نموٍّ لا انطباع —————

نسختان محفوظتان (يدوية أو تلقائية من `_maybe_auto_backup`) تُقارَنان بأرقام
النموّ وبالحقائق الجديدة بينهما. وهذا تقريرٌ يُقرأ لا اختبارٌ ينجح أو يسقط —
فأهمّ ما يُحرَس هنا أن الأرقام صحيحة وأن الحقائق الجديدة هي الجديدة فعلاً، لا
كل الحقائق معاً.
"""

from __future__ import annotations

from pathlib import Path

from conftest import newborn

from zubair.cli import main as cli_main
from zubair.tools.compare import compare, format_report, load_snapshot


async def test_الأرقام_تتحرّك_بمقدار_ما_عُلِّم_فعلاً() -> None:
    before = await newborn(heritage=False)
    await before.hear("القطة حيوان")

    after = await newborn(heritage=False)
    await after.hear("القطة حيوان")
    await after.hear("الفيل حيوان")
    await after.hear("الفيل ضخم")

    report = format_report(before, after)
    assert "الحقائق: 1 ← 3  (+2)" in report, report
    assert "الدروس: 1 ← 3  (+2)" in report, report


async def test_يسرد_الحقائق_الجديدة_فقط_لا_القديمة_معاً() -> None:
    before = await newborn(heritage=False)
    await before.hear("القطة حيوان")

    after = await newborn(heritage=False)
    await after.hear("القطة حيوان")  # موجودةٌ في الاثنين — ليست جديدة
    await after.hear("الفيل ضخم")  # جديدة

    report = format_report(before, after)
    assert "فيل" in report and "ضخم" in report, f"الحقيقة الجديدة غائبة: {report}"
    lines_about_qita = [line for line in report.splitlines() if "قطه" in line or "قطة" in line]
    assert not lines_about_qita, f"حقيقةٌ قديمة ظهرت كأنها جديدة: {lines_about_qita}"


async def test_بلا_حقائق_جديدة_يُقال_ذلك_صراحة() -> None:
    before = await newborn(heritage=False)
    await before.hear("القطة حيوان")

    after = await newborn(heritage=False)
    await after.hear("القطة حيوان")

    report = format_report(before, after)
    assert "لا حقائق جديدة" in report


async def test_تحميل_نسخة_من_ملفّ_فعلي_يستعيد_معرفتها(tmp_path: Path) -> None:
    original = await newborn(heritage=False)
    await original.hear("القطة حيوان")
    await original.hear("الفيل ضخم")

    path = tmp_path / "brain.json"
    path.write_text(original.serialize(), encoding="utf-8")

    loaded = await load_snapshot(path)
    assert loaded.metrics.facts == original.metrics.facts
    assert loaded.metrics.vocab == original.metrics.vocab


async def test_المقارنة_الكاملة_بين_ملفّين(tmp_path: Path) -> None:
    older = await newborn(heritage=False)
    await older.hear("القطة حيوان")
    old_path = tmp_path / "old.json"
    old_path.write_text(older.serialize(), encoding="utf-8")

    newer = await newborn(heritage=False)
    await newer.hear("القطة حيوان")
    await newer.hear("الفيل ضخم")
    new_path = tmp_path / "new.json"
    new_path.write_text(newer.serialize(), encoding="utf-8")

    report = await compare(old_path, new_path)
    assert "فيل" in report


def test_أمر_الطرفية_يطبع_تقريراً_ولا_ينهار(tmp_path: Path, capsys) -> None:
    import asyncio

    async def _make(path: Path, sentence: str) -> None:
        child = await newborn(heritage=False)
        await child.hear(sentence)
        path.write_text(child.serialize(), encoding="utf-8")

    old_path = tmp_path / "old.json"
    new_path = tmp_path / "new.json"
    asyncio.run(_make(old_path, "القطة حيوان"))
    asyncio.run(_make(new_path, "الفيل ضخم"))

    code = cli_main(["compare", str(old_path), str(new_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "مقارنة دماغين" in out


def test_ملفٌّ_غير_موجود_يُقال_بلطف_لا_تتبّع_عطل(tmp_path: Path, capsys) -> None:
    code = cli_main(["compare", str(tmp_path / "لا-يوجد.json"), str(tmp_path / "لا-يوجد-أيضاً.json")])
    assert code == 1
    out = capsys.readouterr().out
    assert "تعذّرت المقارنة" in out
