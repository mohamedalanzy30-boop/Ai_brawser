"""————— ما قد يُفقد الأبَ دماغَ ابنه أو التطبيقَ كلَّه: الإقلاع، والاسترجاع، وذاكرةُ العين —————

زحفٌ على الكود (2026-09-23) وجد أبواباً تُسقط هذا كلَّه بمدخلٍ واحدٍ معطوب، وأُعيد إنتاجُ كلٍّ منها قبل أن يُصلَح:

  • سجلُّ تواريخ النسخ التلقائية بقيمةٍ غير نصّية (`[null]`) يرمي `TypeError` في `lifespan` — **فلا يقلع التطبيق
    أبداً**، لأن السجلّ لا يُصلَح.
  • ملفُّ نسخةٍ معطوب يغيّر الدماغ الحيّ حقلاً حقلاً قبل أن يُرفَض («الملف لا يصلح» وقد تغيّر `born_at`)، وآخرُ يُسقط
    الخادم بـ500 بعد أن صفّر أرقامه — وأوّلُ رسالةٍ بعده تكتب الخليطَ على القرص.
  • دماغٌ محفوظٌ لا يُقرأ عند الفتح (إصدارٌ أحدث من تثبيتٍ أقدم، أو ملفٌّ تالف) يُستبدَل به وليدٌ **ويُكتب فوقه**.
  • `NaN` واحدةٌ في الشهيّة أو المكتبة تُسقط الاستعادةَ في منتصفها.
  • صفحةٌ مسطَّرة تُكبَّر أسطرُها الرقيقة ٢٤ ضعفاً فتأكل غيغابايتات (١٤٣٧ ميغابايت لصفحةٍ ٣٠٠×٤٥٠).
"""

from __future__ import annotations

import functools
import gzip
import json
import math
import subprocess
import sys
import textwrap
import tracemalloc
from pathlib import Path

import numpy as np
import pytest
from conftest import newborn

from zubair.brain.brain import STORAGE_KEY, Zubair
from zubair.brain.core.hunger import Appetite
from zubair.brain.core.library import Library
from zubair.brain.core.persist import FileStorage, MemoryStorage

ROOT = Path(__file__).resolve().parent.parent


# ————— ١. سجلُّ النسخ التلقائية لا يمنع الإقلاع —————


@pytest.mark.parametrize("record", ["[null]", '["غلط"]', "[123]", '{"a": 1}', '["2026-09-01", null]'])
async def test_سجلٌّ_معطوب_لا_يُسقط_النسخة_التلقائية(record: str) -> None:
    from zubair.web.app import AUTO_BACKUP_DATES_KEY, _auto_backups, _maybe_auto_backup

    storage = MemoryStorage()
    await storage.write(AUTO_BACKUP_DATES_KEY, record)
    child = await newborn(0x7, storage=storage)
    await _maybe_auto_backup(storage, child)
    dates = json.loads(await storage.read(AUTO_BACKUP_DATES_KEY) or "[]")
    assert dates and all(isinstance(d, str) for d in dates), dates
    assert await _auto_backups(storage), "النسخةُ الجديدة لا تظهر في القائمة"


# ————— ٢. الاسترجاعُ ذرّيّ: يُطبَّق كلُّه أو لا شيء —————


def _broken_backups(good: dict) -> list[tuple[str, dict]]:
    def edited(**top: object) -> dict:
        state = json.loads(json.dumps(good))
        state.update(top)
        return state

    no_meta = json.loads(json.dumps(good))
    no_meta["lobes"]["meta"] = []
    no_parietal = json.loads(json.dumps(good))
    del no_parietal["lobes"]["parietal"]
    return [
        ("ticks نصّ", edited(ticks="x", born_at=222)),
        ("verdicts عدد", edited(verdicts=5, born_at=333)),
        ("meta قائمة", no_meta),
        ("خزائن فارغة", edited(lobes={}, born_at=444)),
        ("بلا جُداري", no_parietal),
        ("إصدارٌ أحدث", edited(version=good["version"] + 1, born_at=555)),
    ]


@pytest.mark.parametrize("case", range(6))
async def test_نسخةٌ_معطوبة_لا_تمسّ_الدماغ_الحيّ(case: int) -> None:
    z = await newborn(0x7, heritage=True)
    await z.hear("الزرافة حيوان", at=1_000_000)
    good = json.loads(z.serialize())
    label, broken = _broken_backups(good)[case]
    before = z.serialize()
    with pytest.raises(ValueError):
        await z.adopt(json.dumps(broken))
    unchanged = z.serialize() == before  # لا يُقارَن نصّان بالميغابايت داخل assert: يحسب pytest فرقَهما دقائق
    assert unchanged, f"«{label}» غيّر الدماغ الحيّ ثم رُفض"


async def test_فصٌّ_يتعثّر_في_منتصف_الاسترجاع_يُرجع_الدماغَ_كما_كان(monkeypatch: pytest.MonkeyPatch) -> None:
    """الإرجاعُ شبكةُ أمانٍ لفصٍّ يرمي (والعهدُ ألّا يرمي). ويُرجِع كلَّ ما في اللقطة — **لا حقلاً اختيارياً غاب عنها**:
    الفصُّ يُبقي حالَه حين يغيب مفتاحُه (بذلك يُقرأ دماغٌ قديم)، فـ`baseline` اللوزة الذي لم يكن في لقطة الوليد يبقى من
    النسخة المرفوضة. فالمقيسُ هنا ما يُعرَف به الدماغ: معرفتُه وكلماتُه وذكرياتُه وأرقامُه — لا يتسرّب منها شيء."""
    z = await newborn(0x7, heritage=True)
    donor = await newborn(0x9, heritage=True)
    await donor.hear("الزرافة حيوان", at=1_000_000)
    await donor.hear("الخبنتر نبات", at=1_001_000)

    def identity(child: Zubair) -> tuple[object, ...]:
        return (
            sorted((f.subject, f.object, f.confidence, f.taught_by) for f in child.facts),
            child.lexicon.size,
            len(child.hippocampus.all),
            child.ticks,
            child.lessons,
            child._born_at,
        )

    before = identity(z)

    def boom(self: object, state: object) -> None:
        raise RuntimeError("فصٌّ تعثّر")

    monkeypatch.setattr(type(z.insula), "load", boom)
    with pytest.raises(ValueError):
        await z.adopt(donor.serialize())
    monkeypatch.undo()
    assert identity(z) == before
    assert z.parietal.lookup("الخبنتر") is None


async def test_الاسترجاعُ_يُسقط_الحكمَ_المعلَّق_على_دماغٍ_غاب() -> None:
    """أبٌ سأل ثم استرجع نسخةً: «أحسنت» بعدها كانت تكتب في الدماغ المسترجَع حقيقةً من جوابٍ لم يعد على الشاشة."""
    z = await newborn(0x7, heritage=True)
    backup = z.serialize()
    await z.hear("الياقوت حجر", at=1_000_000)
    await z.hear("شو الياقوت؟", at=1_001_000)
    await z.adopt(backup)
    assert await z.judge_from_reply("أحسنت") is None
    assert z.parietal.lookup("الياقوت") is None


# ————— ٣. دماغٌ لا يُقرأ عند الفتح لا يُكتب فوقه —————


@pytest.mark.parametrize("stored", ["future", "garbage"])
async def test_دماغٌ_لا_يُقرأ_يُحفظ_جانباً_قبل_أن_يُكتب_فوقه(stored: str) -> None:
    from zubair.brain.brain import UNREADABLE_KEY

    storage = MemoryStorage()
    donor = await newborn(0x9, heritage=True)
    await donor.hear("الزرافة حيوان", at=1_000_000)
    state = json.loads(donor.serialize())
    if stored == "future":
        state["version"] += 1  # تثبيتٌ أقدم فوق أحدث
        raw = json.dumps(state, ensure_ascii=False)
    else:
        raw = donor.serialize()[:-500]  # ملفٌّ مبتور
    await storage.write(STORAGE_KEY, raw)

    child = await Zubair.create(storage=storage, seed=0x7, fresh=False, heritage=True)
    await child.save()
    kept = await storage.read(UNREADABLE_KEY) == raw
    assert kept, "ما لم يُقرأ ضاع"

    from zubair.web.app import _auto_backups

    assert "unreadable" in {row["key"] for row in await _auto_backups(storage)}


async def test_ودماغٌ_سليم_لا_يُحفظ_جانباً() -> None:
    from zubair.brain.brain import UNREADABLE_KEY

    storage = MemoryStorage()
    donor = await newborn(0x9, heritage=True, storage=storage)
    await donor.hear("الزرافة حيوان", at=1_000_000)
    await donor.save()
    reopened = await Zubair.create(storage=storage, seed=0x9, fresh=False, heritage=True)
    assert reopened.parietal.lookup("الزرافة") is not None
    assert await storage.read(UNREADABLE_KEY) is None


def test_ملفٌّ_تعذّرت_قراءتُه_يُزاح_ولا_يُكتب_فوقه(tmp_path: Path) -> None:
    """خطأُ قراءةٍ عابر (لا غياب) كان يُقرأ «لا دماغ» فيُكتب فوقه وليد. هنا يُحاكى بمجلّدٍ في موضع الملف."""
    import asyncio

    storage = FileStorage(tmp_path)
    blocker = tmp_path / f"{STORAGE_KEY}.json"
    blocker.mkdir()
    (blocker / "inside").write_text("ما كان محفوظاً", encoding="utf-8")

    async def run() -> str | None:
        assert await storage.read(STORAGE_KEY) is None
        await storage.write(STORAGE_KEY, "{}")
        return await storage.read(STORAGE_KEY)

    assert asyncio.run(run()) == "{}"
    moved = [p for p in tmp_path.iterdir() if p.name.startswith(f"{STORAGE_KEY}.unreadable")]
    assert moved and (moved[0] / "inside").read_text(encoding="utf-8") == "ما كان محفوظاً"


# ————— ٤. قيمةٌ غيرُ منتهية لا تُسقط الاستعادة —————


def test_NaN_في_الشهية_لا_تُسقطها() -> None:
    appetite = Appetite()
    appetite.load(
        {"meals": math.nan, "facts_alone": math.inf, "last_meal_at": math.nan, "seen": [["قطه", "جمله", math.nan]]}
    )
    assert appetite.meals == 0 and appetite.facts_alone == 0
    assert math.isfinite(appetite.last_meal_at)


def test_NaN_في_المكتبة_لا_تُسقطها() -> None:
    library = Library()
    library.load({"articles": [{"topic": "قطه", "text": "القطة حيوان", "facts": math.nan, "at": math.inf}]})
    assert len(library.save()["articles"]) == 1


async def test_دماغٌ_فيه_NaN_يُسترجَع_كلُّه() -> None:
    z = await newborn(0x7, heritage=True)
    await z.hear("الزرافة حيوان", at=1_000_000)
    state = json.loads(z.serialize())
    state["lobes"]["appetite"]["meals"] = math.nan
    other = await newborn(0x9, heritage=True)
    await other.adopt(json.dumps(state))
    assert other.parietal.lookup("الزرافة") is not None


# ————— ٥. العينُ لا تأكل الذاكرة —————


def _ruled(h: int, w: int) -> np.ndarray:
    page = np.full((h, w), 255, np.uint8)
    page[::40] = 0
    return page


def test_صفحةٌ_مسطَّرة_تُرفَض_بلا_غيغابايتات() -> None:
    from zubair.brain.core import scan

    net = scan.default_net()
    if net is None:
        pytest.skip("أوزانُ الحروف غير مشحونة")
    tracemalloc.start()
    reading = scan.read_page(net, _ruled(300, 450))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert not reading.lines and reading.warning_ar
    assert peak < 64 * 2**20, f"ذروة {peak / 2**20:.0f} ميغابايت (كانت ١٤٣٧ قبل الإصلاح)"


# ————— ٦. ومسارُ الخادم: بكسلاتٌ مبتورة ونسخةٌ معطوبة تُردّ ولا تُسقطه —————

_SCRIPT = textwrap.dedent(
    """
    import gzip, json, os, sys, tempfile, time
    from urllib.parse import urlencode

    home = tempfile.mkdtemp(prefix="zubair-safety-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    from pathlib import Path
    store = Path(home) / ".zubair"
    store.mkdir(parents=True, exist_ok=True)
    (store / "auto_backup_dates.json").write_text("[null]", encoding="utf-8")

    from zubair import android_boot
    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    out = {"ready": android_boot.is_ready(), "failure": (android_boot.failure() or "")[:300]}
    if out["ready"]:
        from zubair.web.app import STATE
        boundary = "zubairboundary"
        def upload(path, name, data, fields=()):
            parts = []
            for key, value in fields:
                parts.append(f'--{boundary}\\r\\nContent-Disposition: form-data; name="{key}"\\r\\n\\r\\n{value}\\r\\n'.encode())
            parts.append(f'--{boundary}\\r\\nContent-Disposition: form-data; name="{name}"; filename="x"\\r\\n'
                         f'Content-Type: application/octet-stream\\r\\n\\r\\n'.encode() + data + b"\\r\\n")
            parts.append(f"--{boundary}--\\r\\n".encode())
            status, _h, payload = android_boot.request(
                "POST", android_boot.ORIGIN + path, f"multipart/form-data; boundary={boundary}", b"".join(parts))
            return status
        born = STATE.child._born_at
        broken = json.loads(STATE.child.serialize())
        broken["verdicts"] = 5
        broken["born_at"] = 222
        out["restore_status"] = upload("/api/restore", "file", json.dumps(broken).encode())
        out["born_kept"] = STATE.child._born_at == born
    print("RESULT" + json.dumps(out), flush=True)
    os._exit(0)
    """
)


@functools.cache
def _app_run() -> dict:
    proc = subprocess.run(
        [sys.executable, "-c", _SCRIPT], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300
    )
    line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT")), None)
    assert line is not None, proc.stderr[-2000:]
    return json.loads(line[len("RESULT"):])


def test_التطبيقُ_يقلع_مع_سجلِّ_نسخٍ_معطوب() -> None:
    result = _app_run()
    assert result["ready"], result["failure"]


def test_نسخةٌ_معطوبة_تُردّ_ولا_تُسقط_الخادم_ولا_تمسّ_الدماغ() -> None:
    result = _app_run()
    assert result["restore_status"] == 200
    assert result["born_kept"]


def test_بكسلاتٌ_مبتورة_لا_تُسقط_مسارَ_العين() -> None:
    """`gzip.decompress` على مبتور يرمي `EOFError` (لا `OSError`) فكان الخادم يردّ ٥٠٠."""
    from zubair.web.app import _decode_pixels

    whole = gzip.compress(bytes(100 * 50))
    assert _decode_pixels(whole, 100, 50) is not None
    assert _decode_pixels(whole[: len(whole) // 2], 100, 50) is None
    assert _decode_pixels(gzip.compress(bytes(10_000_000)), 100, 50) is None, "قنبلةُ ضغطٍ تُفَكّ كلُّها"
