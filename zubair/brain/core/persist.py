"""————— الحفظ: طفل لا يُحفظ دماغه ينسى أباه —————

الدماغ لا يعرف الملفات ولا قاعدة بيانات، يعرف عقد `StoragePort` فقط. لذلك يعمل
نفسه داخل تطبيق الجوال وداخل الاختبارات بلا تغيير سطر.

وطبقتان لا ثلاث: ملفٌّ على تخزين التطبيق الخاص — وهو موضع دماغ ينمو، ولا حدّ
له إلا حدّ الجهاز — ثم الذاكرة كحلٍّ أخير **مُعلَن**. والطبقة الأخيرة تعني
نسياناً بعد الإغلاق، ولذلك تُصرّح بحالها في `describe_ar` كي يأخذ الأب نسخة
احتياطية ولا يُفاجأ.

وكتابةُ الدماغ **ذرّية**: يُكتب إلى ملفٍّ مؤقّت ثم يُستبدَل به الأصل في خطوةٍ
واحدة لا تنقسم. والسبب أن التطبيق يحفظ بعد كل درس، وجوالٌ يُقفل فجأةً في منتصف
كتابةٍ عادية يترك ملفاً نصفه دماغٌ ونصفه لا شيء — أي يمحو ما تعلّمه كلَّه.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Protocol

#: اسم مجلّد زبير حين لا يكون داخل تطبيق أندرويد
DIR_NAME = ".zubair"


class DescribedStorage(Protocol):
    """مِنفذ تخزين يقول أين يحفظ — والوصف يُعرَض للأب."""

    @property
    def describe_ar(self) -> str: ...

    async def read(self, key: str) -> str | None: ...

    async def write(self, key: str, value: str) -> None: ...

    async def remove(self, key: str) -> None: ...


class MemoryStorage:
    """تخزين في الذاكرة — للاختبارات، ولحالة فشل كل شيء على الجهاز."""

    __slots__ = ("_map",)

    def __init__(self) -> None:
        self._map: dict[str, str] = {}

    @property
    def describe_ar(self) -> str:
        return "محفوظ في الذاكرة المؤقتة فقط — سيُنسى بعد الإغلاق"

    async def read(self, key: str) -> str | None:
        return self._map.get(key)

    async def write(self, key: str, value: str) -> None:
        self._map[key] = value

    async def remove(self, key: str) -> None:
        self._map.pop(key, None)


class FileStorage:
    """تخزين على الجهاز، بكتابةٍ ذرّية وسقوطٍ مُعلَن إلى الذاكرة."""

    __slots__ = ("_diverted", "_fallback", "_root", "_unreadable")

    def __init__(self, root: Path) -> None:
        self._root = root
        self._fallback = MemoryStorage()
        # نظير `diverted` في المحرّك الأول: مفتاحٌ فشلت كتابته الأخيرة (امتلأ
        # القرص مثلاً) يُقرأ من الذاكرة لا من الملف القديم. بلا هذا التتبّع
        # تنجح القراءة على نسخةٍ قديمة صامتةً، فيبدو الحفظ سليماً وكلُّ درسٍ بعد
        # الامتلاء يضيع عند إغلاق التطبيق بلا أي إنذار.
        self._diverted: set[str] = set()
        # ومفتاحٌ **موجودٌ تعذّرت قراءتُه** (لا غائب): يُقرأ `None` كالغائب كي لا تسقط الجلسة، فكان أوّلُ حفظٍ يكتب
        # فوقه — وعند الفتح يعني ذلك وليداً يُكتب فوق دماغ الأب لخطأ قراءةٍ عابر. فيُزاح الملفُّ جانباً قبل الكتابة.
        self._unreadable: set[str] = set()

    @property
    def describe_ar(self) -> str:
        return f"محفوظ على جهازك ({self._root}) — لا يخرج منه شيء"

    @property
    def root(self) -> Path:
        return self._root

    def _path(self, key: str) -> Path:
        # المفتاح يصير اسم ملفّ: كل ما ليس حرفاً أو رقماً أو نقطة يُستبدل، فلا
        # يخرج مفتاحٌ خبيث من المجلّد إلى غيره
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in key)
        return self._root / f"{safe}.json"

    def _read_sync(self, key: str) -> str | None:
        try:
            return self._path(key).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            self._unreadable.add(key)
            return None

    def _write_sync(self, key: str, value: str) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        target = self._path(key)
        if key in self._unreadable and target.exists():
            # ما لم يُقرأ لا يُكتب فوقه: يُزاح باسمٍ يحمل وقتَه. وإن تعذّرت الإزاحةُ نفسُها رُفعت فتُحوَّل الكتابةُ إلى
            # الذاكرة (`write`) ويبقى الأصلُ على القرص كما هو.
            target.rename(target.with_name(f"{target.stem}.unreadable-{time.time_ns()}{target.suffix}"))
        self._unreadable.discard(key)
        # ملفٌّ مؤقّت في المجلّد نفسه: الاستبدال لا يكون ذرّياً عبر أنظمة ملفات
        handle, temp_name = tempfile.mkstemp(dir=self._root, suffix=".tmp")
        temp = Path(temp_name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(value)
                file.flush()
                # إلى القرص فعلاً لا إلى ذاكرة النظام: جوالٌ يُقفل فجأةً لا
                # ينتظر أن يُفرِغ النظامُ حاجزه
                os.fsync(file.fileno())
            os.replace(temp, target)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise

    def _remove_sync(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    async def read(self, key: str) -> str | None:
        if key in self._diverted:
            return await self._fallback.read(key)
        return await asyncio.to_thread(self._read_sync, key)

    async def write(self, key: str, value: str) -> None:
        try:
            await asyncio.to_thread(self._write_sync, key, value)
            self._diverted.discard(key)
        except OSError:
            # امتلأ القرص أو مُنعت الكتابة: نُبقي الدماغ في الذاكرة فلا تنهار
            # الجلسة الحالية — ويُعلَن ذلك في `quota_hint`
            self._diverted.add(key)
            await self._fallback.write(key, value)

    async def remove(self, key: str) -> None:
        was_diverted = key in self._diverted
        self._diverted.discard(key)
        try:
            await asyncio.to_thread(self._remove_sync, key)
        except OSError:
            await self._fallback.remove(key)
            return
        # القيمة الحقيقية قد تكون في الذاكرة وحدها؛ حذفٌ ناجحٌ من القرص (لأن
        # المفتاح لم يكن فيه أصلاً) لا يعني أن شيئاً حُذف فعلاً
        if was_diverted:
            await self._fallback.remove(key)

    @property
    def diverted(self) -> frozenset[str]:
        """المفاتيح التي لم تُكتب على القرص — يقرؤها الأب في تقرير الحجم."""
        return frozenset(self._diverted)


def android_files_dir() -> Path | None:
    """مجلّد التطبيق الخاص على أندرويد، إن كنّا داخله.

    وهو تخزينٌ لا يراه تطبيقٌ آخر ولا يخرج من الجهاز — وهذا شرط المشروع: دماغ
    زبير لا يُرسَل إلى أحد.
    """
    try:
        from com.chaquo.python import Python  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        context = Python.getPlatform().getApplication()
        return Path(str(context.getFilesDir().getAbsolutePath()))
    except Exception:
        return None


def android_external_files_dir() -> Path | None:
    """مجلّد التطبيق على التخزين العام (`Android/data/<الحزمة>/files`)، إن كنّا داخله.

    وهو **خاصٌّ بالتطبيق** كذلك: لا يقرؤه تطبيقٌ آخر، ولا يحتاج إذنَ تخزين، ويستطيع
    `adb push` أن يكتب فيه دون جذر. وله ما ليس للمجلّد الداخلي: اتّساعٌ لملفٍّ
    بحجم غيغابايت (ويكيبيديا) لا يُزاحم ذاكرة الدماغ. وثمنُه أنه يُمسَح مع
    إزالة التثبيت — و`adb install -r` لا يمسحه.
    """
    try:
        from com.chaquo.python import Python  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        context = Python.getPlatform().getApplication()
        folder = context.getExternalFilesDir(None)
        return Path(str(folder.getAbsolutePath())) if folder is not None else None
    except Exception:
        return None


def device_storage(root: Path | None = None) -> DescribedStorage:
    """تخزين على الجهاز مع سقوط متدرّج معلن."""
    base = root
    if base is None:
        base = android_files_dir()
    if base is None:
        base = Path.home() / DIR_NAME
    try:
        base.mkdir(parents=True, exist_ok=True)
        probe = base / ".probe"
        probe.write_text("1", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return MemoryStorage()
    return FileStorage(base)


async def quota_hint(storage: DescribedStorage | None = None) -> tuple[int | None, str]:
    """حجم ما يشغله زبير على الجهاز — دماغ ينمو على جوال محدود يجب أن يُقاس.

    يعيد (البايتات، عبارةٌ عربية تُعرَض للأب).
    """
    if not isinstance(storage, FileStorage):
        return None, "محفوظ في الذاكرة المؤقتة — لا حجم يُقاس على القرص"
    try:
        used = await asyncio.to_thread(
            lambda: sum(f.stat().st_size for f in storage.root.glob("*.json") if f.is_file())
        )
        free = await asyncio.to_thread(lambda: shutil.disk_usage(storage.root).free)
    except OSError:
        return None, "تعذّر قياس الحجم"

    mb = used / (1024 * 1024)
    note = f"يشغل {mb:.2f} ميغابايت، ويبقى {free / (1024 * 1024 * 1024):.1f} غيغابايت"
    if storage.diverted:
        note += " — وتحذير: آخر حفظٍ لم يصل القرص، فالدرس الأخير في الذاكرة وحدها"
    return used, note
