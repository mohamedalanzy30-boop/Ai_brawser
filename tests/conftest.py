"""أدواتٌ يشترك فيها الاختبار كلُّه.

وقاعدةٌ واحدة تحكمها: **دماغٌ جديد لكل اختبار**. اختبارٌ يرث دماغَ اختبارٍ قبله
يقيس تسريباً لا سلوكاً — وهو ما تجنّبه الامتحان المجمَّد بالبناء نفسه.
"""

from __future__ import annotations

import os
import time

import pytest

# ونبضُ حياته (`web/app.py:_life_loop`) موقوفٌ في الاختبارات كلِّها: تطبيقٌ يُقلع في اختبارٍ يعيش دقائق، وحياتُه
# تختار كلَّ دقيقةٍ أن تنام أو تتعلّم من الشبكة — فيتبدّل الدماغُ تحت اختبارٍ آخر. والنبضةُ نفسُها تُختبَر مباشرةً
# (`tests/test_life_web.py`). ويُضبط هنا عند الاستيراد لا في مثبّتٍ لكل اختبار: الحلقةُ تعمل بين الاختبارات أيضاً.
os.environ.setdefault("ZUBAIR_LIFE", "off")

from zubair.brain.brain import Zubair
from zubair.brain.core.persist import DescribedStorage, MemoryStorage


async def newborn(
    seed: int = 0xABC123, *, storage: DescribedStorage | None = None, heritage: bool = False
) -> Zubair:
    """وليدٌ نظيف: لا دماغ محفوظ يُقرأ، ولا ميراث إلا إن طُلب.

    وترك الميراث افتراضاً هو ما يجعل الاختبار يقيس **تعلّماً** لا ما وُلد به.
    """
    return await Zubair.create(
        storage=storage if storage is not None else MemoryStorage(),
        seed=seed,
        fresh=True,
        heritage=heritage,
    )


def saved_heritage_version(zubair: Zubair) -> int:
    """رقمُ نسخة الميراث كما يُكتب في لقطة الدماغ (`lobes.meta.heritage_version`) — صفرٌ لمن لم يرث."""
    return zubair._snapshot()["lobes"]["meta"]["heritage_version"]


@pytest.fixture(autouse=True)
def _wikipedia_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """لا مصدرَ إضافيّاً ولا زحفَ ولا نموذجاً على الويب في الاختبارات إلا لمن طلبه صراحةً.

    المصادرُ الإضافية (`core/sources.py`) والزاحف (`core/crawl.py`) تذهب إلى الشبكة الحقيقية حين
    لا تجد ويكيبيديا شيئاً — واختبارٌ يستبدل ويكيبيديا بدالّةٍ لا تجد كان سيسأل «المعرفة» والنموذجَ
    حقاً، فيتعلّق نجاحُه بشبكة اليوم. فتُطفأ هنا، ويُشعلها اختبارُها بنفسه بعميلٍ مصطنَع.
    """
    monkeypatch.setenv("ZUBAIR_SOURCES", "wikipedia")


@pytest.fixture
def store() -> MemoryStorage:
    """تخزينٌ في الذاكرة: يُغلَق التطبيق ويُفتَح على نفسه في اختبارٍ واحد."""
    return MemoryStorage()


@pytest.fixture(scope="module")
def awake() -> None:
    """يُوقظ التطبيق كما يُقلع على الجوال (`android_boot`) وينتظر جاهزيّته، مرّةً لكل ملفّ اختبار.

    وتعثّرُ الإقلاع يُسقط الاختبارَ فوراً بسببه لا بعد مهلة المئة والعشرين ثانية. والاستيرادُ داخل الدالة: لا يُحمَّل
    التطبيقُ كلُّه عند جمع الاختبارات التي لا توقظه.
    """
    from zubair import android_boot

    android_boot.start()
    deadline = time.monotonic() + 120
    while not android_boot.is_ready() and time.monotonic() < deadline:
        if android_boot.failure():
            pytest.fail(f"تعثّر الإقلاع: {android_boot.failure()}")
        time.sleep(0.05)
    assert android_boot.is_ready(), "استيقظ خلال المهلة"
