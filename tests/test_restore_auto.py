"""استرجاعُ النسخة الأسبوعية التلقائية من الشاشة: `/api/restore/auto`.

كانت `_maybe_auto_backup` تكتب نسخةً كلَّ أسبوع وتحتفظ بثلاث، ولا يصل إليها الأبُ من الواجهة (لا مسارَ ولا زرّ) — فلا
يفيد أسبوعٌ من النسخ إن لم يُستطَع استرجاعُها. وكلُّ استرجاعٍ يستبدل الدماغَ الحاضر كلَّه، فيُحفَظ الحاضرُ قبله
(`BEFORE_RESTORE_KEY`) ويظهر في القائمة نفسها ليُتراجَع عن استرجاعٍ خاطئ.

يجري في عمليةٍ مستقلة بمنزلٍ معزول: التخزينُ الحقيقيُّ للدماغ لا يُمسّ.
"""

from __future__ import annotations

import functools
import json
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SCRIPT = textwrap.dedent(
    """
    import json, os, re, sys, tempfile, time
    from urllib.parse import urlencode

    home = tempfile.mkdtemp(prefix="zubair-restore-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    from zubair import android_boot
    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    assert android_boot.is_ready(), android_boot.failure()
    from zubair.web.app import STATE

    def post(path, fields=None):
        body = urlencode(fields or {}).encode()
        status, _h, payload = android_boot.request(
            "POST", android_boot.ORIGIN + path, "application/x-www-form-urlencoded", body)
        return status, json.loads(bytes(payload))

    def growth_html():
        status, _h, payload = android_boot.request("GET", android_boot.ORIGIN + "/?tab=growth")
        assert status == 200
        return bytes(payload).decode("utf-8")

    def knows():
        fact = STATE.child.parietal.lookup("الكنكارو")
        return None if fact is None else fact.object

    out = {}
    page = growth_html()
    dates = re.findall(r'data-restore-auto="([^"]+)"', page)
    out["listed_at_boot"] = dates                    # نسخةُ أوّل فتحٍ موجودة
    today = dates[0]

    post("/api/say", {"text": "الكنكارو حيوان"})
    out["knows_before"] = knows()

    # استرجاعٌ من النسخة التلقائية: دماغُ أوّل الفتح لا يعرف الكنكارو (والزرافةُ صارت في الأساس الفصيح)
    status, reply = post("/api/restore/auto", {"date": today})
    out["restore_status"] = status
    out["knows_after_restore"] = knows()
    out["turns_cleared"] = len(STATE.session.turns)
    after = growth_html()
    out["listed_after"] = re.findall(r'data-restore-auto="([^"]+)"', after)

    # والتراجعُ عن الاسترجاع: «ما قبل آخر استرجاع» يُعيد ما كان
    status, reply = post("/api/restore/auto", {"date": "before"})
    out["knows_after_undo"] = knows()
    out["listed_after_undo"] = re.findall(r'data-restore-auto="([^"]+)"', growth_html())

    # وما ليس في القائمة يُردّ، ولا يُمَسّ الدماغ
    status, reply = post("/api/restore/auto", {"date": "2001-01-01"})
    out["bad_date"] = [status, reply.get("bad"), knows()]
    status, reply = post("/api/restore/auto", {"date": "../../etc/passwd"})
    out["path_date"] = [status, reply.get("bad"), knows()]
    status, reply = post("/api/restore/auto", {})
    out["empty_date"] = [status, reply.get("bad")]

    # وقاموسُ التواريخ التالف لا يُسقط اللوحة
    import asyncio
    asyncio.run_coroutine_threadsafe(STATE.storage.write("auto_backup_dates", "{تالف"), android_boot._loop).result(10)
    page = growth_html()
    out["corrupt_dates_lists_only_before"] = re.findall(r'data-restore-auto="([^"]+)"', page)

    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
)


@functools.cache
def _run() -> dict:
    done = subprocess.run(
        [sys.executable, "-c", _SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    return json.loads(line[len("RESULT") :])


def test_النسخ_التلقائية_تظهر_في_تبويب_نموّه_ويُسترجَع_منها() -> None:
    out = _run()
    assert len(out["listed_at_boot"]) == 1, "نسخةُ أوّل فتحٍ تلقائية موجودة وتظهر"
    assert out["knows_before"] == "حيوان"
    assert out["restore_status"] == 200
    assert out["knows_after_restore"] is None, "الاسترجاعُ أعاد دماغَ أوّل الفتح"
    assert out["turns_cleared"] == 0, "والحوارُ الظاهر طُوي كما في الاسترجاع اليدوي"


def test_كلّ_استرجاعٍ_يحفظ_الحاضر_قبله_ويُتراجَع_عنه() -> None:
    out = _run()
    assert "before" in out["listed_after"], "نسخةُ ما قبل الاسترجاع تظهر في القائمة"
    assert out["knows_after_undo"] == "حيوان", "والتراجعُ يُعيد ما كان قبل الاسترجاع"
    assert "before" in out["listed_after_undo"], "ولا تُمحى بالتراجع (يُحفَظ ما قبله فيصير التراجعُ قابلاً للتراجع)"


def test_ما_ليس_في_القائمة_يُردّ_ولا_يُمسّ_الدماغ() -> None:
    out = _run()
    for key in ("bad_date", "path_date"):
        status, bad, knows = out[key]
        assert status == 200 and bad is True and knows == "حيوان", (key, out[key])
    assert out["empty_date"][1] is True


def test_سجلّ_تواريخ_تالف_لا_يُسقط_اللوحة() -> None:
    out = _run()
    assert out["corrupt_dates_lists_only_before"] == ["before"]
