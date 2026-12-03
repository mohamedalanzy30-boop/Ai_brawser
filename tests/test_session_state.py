"""ما يبقى من حالِ الجلسة بعد أن يقتل الجوالُ العمليةَ ويُعيد فتحها — وما يبقى عابراً بحكم طبيعته.

كانت مواضيعُ الحوار الأخيرة (`_recent_topics`) ودروسُ الجلسة (`_session_learned`) تضيعان مع كل إعادة تشغيل، فأبٌ
يقول «القطة حيوان» ثم يُغلق التطبيق ويفتحه ويقول «هي صغيرة» يسمع ابنُه ضميراً بلا مرجع. والجرد مكتوب في
`Zubair._read_recent_topics`: ما يُحفَظ (المواضيع، بعمرٍ محدود)، وما يُشتقّ (درسُ الجلسة)، وما يبقى عابراً (الحكم
المعلَّق والبحثُ المكرَّر ونبضةُ الدرس والحواسّ).
"""

from __future__ import annotations

import json

import pytest

import zubair.brain.brain as brain_module
from zubair.brain.brain import RECENT_TOPICS_TTL_MS, Zubair
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.types import STORAGE_KEY


async def _reopen(storage: MemoryStorage, seed: int = 0x5E1F) -> Zubair:
    """تطبيقٌ أُعيد فتحُه: دماغٌ جديد من المخزن نفسه، بلا ميراثٍ يُعاد."""
    return await Zubair.create(storage=storage, seed=seed)


async def _teach(storage: MemoryStorage, lines: list[str]) -> Zubair:
    child = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True)
    for line in lines:
        await child.hear(line)
    await child.save()
    return child


async def test_الضمير_بعد_إعادة_الفتح_يعود_على_آخر_موضوعٍ_كلّمه_عنه() -> None:
    storage = MemoryStorage()
    await _teach(storage, ["القطة حيوان"])

    reopened = await _reopen(storage)
    assert [t.stem for t in reopened._recent_topics] == ["قطه"]
    await reopened.hear("هي صغيرة")
    fact = reopened.parietal.lookup("قطه", "صفة")
    assert fact is not None and fact.object.startswith("صغير"), "«هي» حُمِلت على القطة لا على فراغ"


async def test_والموضوع_القديم_لا_يُحمَل_عليه_ضميرُ_اليوم_التالي(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = MemoryStorage()
    await _teach(storage, ["القطة حيوان"])

    real = brain_module._wall_ms
    monkeypatch.setattr(brain_module, "_wall_ms", lambda: real() + RECENT_TOPICS_TTL_MS + 60_000)
    later = await _reopen(storage)
    assert later._recent_topics == [], "بعد نصف ساعةٍ وزيادة: لا مرجعَ لـ«هي»"


async def test_دروس_الجلسة_تُشتقّ_من_ذكرياته_وتنتهي_بالنوم() -> None:
    storage = MemoryStorage()
    await _teach(storage, ["القطة حيوان", "الفيل كبير", "شو القطة؟"])

    reopened = await _reopen(storage)
    assert reopened._session_learned == ["قطه", "فيل"], "ما تعلّمه اليوم بترتيبه، ولا يدخله السؤال"

    await reopened.sleep(1)
    assert reopened._session_learned == []
    again = await _reopen(storage)
    assert again._session_learned == [], "والجلسةُ المطوية لا تعود بعد إعادة الفتح"


async def test_الحكم_المعلّق_والبحث_المكرَّر_يبقيان_عابرَين() -> None:
    storage = MemoryStorage()
    child = await _teach(storage, ["شو القطة؟"])
    assert child._pending is not None, "الجواب المعلَّق قائمٌ قبل الإغلاق"

    reopened = await _reopen(storage)
    assert reopened._pending is None
    assert reopened._looked_up == [] and reopened._verified == []
    assert reopened._lesson is None and reopened._wonder is None


async def test_دماغٌ_محفوظ_قبل_هذا_المفتاح_يُفتح_ولا_يفقد_شيئاً() -> None:
    storage = MemoryStorage()
    child = await _teach(storage, ["القطة حيوان"])
    snapshot = json.loads(child.serialize())
    snapshot["lobes"]["meta"].pop("recent_topics")
    old = MemoryStorage()
    await old.write(STORAGE_KEY, json.dumps(snapshot, ensure_ascii=False))
    reopened = await _reopen(old)
    assert reopened._recent_topics == []
    assert reopened.parietal.lookup("قطه") is not None, "وما تعلّمه باقٍ"


@pytest.mark.parametrize(
    "junk",
    [None, "نص", 7, [None], [{"stem": ""}], [{"stem": "قطه", "gender": "؟؟"}], [{"gender": "مؤنث"}], {"stem": "قطه"}],
)
async def test_ومواضيع_تالفة_تُهمَل_ولا_تُسقط_الفتح(junk: object) -> None:
    storage = MemoryStorage()
    child = await _teach(storage, ["القطة حيوان"])
    snapshot = json.loads(child.serialize())
    snapshot["lobes"]["meta"]["recent_topics"] = junk
    broken = MemoryStorage()
    await broken.write(STORAGE_KEY, json.dumps(snapshot, ensure_ascii=False))
    reopened = await _reopen(broken)
    assert reopened._recent_topics == []
    assert reopened.parietal.lookup("قطه") is not None
