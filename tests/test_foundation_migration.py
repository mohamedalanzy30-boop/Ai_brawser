"""دماغٌ ورث الأساسَ القديم: يُبدَّل أساسُه بالفصيح بنسخةٍ قبله، ولا يُمسّ ما علّمه أبوه أو قرأه.

طلبُ صاحب المشروع (2026-09-24): «صفّر أساسه التعليمي وخلّ تعليمه عربياً فصيحاً»، واختار «امسح الموروث
منه بنسخة». وهذا الملفُّ يحرس الثلاث: النسخةَ قبل أن يُمسّ شيء، وسقوطَ ما وُسم «الميراث» وحده، وأن
الأساس الجديد لا يُكتب فوق ما علّمه غيرُه — ثم ألّا يُعاد ذلك في كل فتح.
"""

from __future__ import annotations

import json

from tests.conftest import newborn, saved_heritage_version
from zubair.brain.brain import HERITAGE_BACKUP_KEY, Zubair
from zubair.brain.core.heritage import HERITAGE_SOURCE, HERITAGE_SUPPLEMENT_VERSION, HERITAGE_VERSION
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.reading import READ_SOURCE
from zubair.brain.lobes.parietal import Parietal

FATHER = "أبوه"
SEED = 0xF05


async def _old_brain(store: MemoryStorage) -> None:
    """دماغٌ محفوظ كما يكون على جوالٍ ورث الأساس الشاميّ القديم ثم عاش."""
    z = await newborn(SEED, storage=store)
    z.parietal.learn_fact("بندورة", "خضار", 0, HERITAGE_SOURCE)
    z.parietal.learn_fact("متة", "مشروب", 0, HERITAGE_SOURCE)
    z.parietal.learn_fact("قطة", "حيوان", 12, FATHER)
    z.parietal.learn_fact("تفاحة", "طعام", 13, FATHER)
    z.parietal.learn_fact("زرافة", "حيوان", 14, READ_SOURCE)
    z._heritage_version = 2
    z._heritage_supplement = 2
    await z.save()


async def test_يُبدَّل_الموروث_وحده_بنسخةٍ_قبله() -> None:
    store = MemoryStorage()
    await _old_brain(store)
    z = await Zubair.create(storage=store, seed=SEED, heritage=True)

    backup = await store.read(HERITAGE_BACKUP_KEY)
    assert backup is not None and "بندور" in backup, "النسخةُ كُتبت قبل أن يُسقَط شيء"
    json.loads(backup)

    assert z.parietal.lookup("بندورة") is None and z.parietal.lookup("متة") is None
    cat = z.parietal.lookup("قطة")
    assert cat is not None and cat.taught_by == FATHER
    read = z.parietal.lookup("زرافة")
    assert read is not None and read.taught_by == READ_SOURCE
    apple = z.parietal.lookup("تفاحة")
    assert apple is not None and apple.object == "طعام" and apple.taught_by == FATHER, (
        "والأساسُ الجديد لا يُكتب فوق ما علّمه أبوه ولو قال غيره"
    )
    dog = z.parietal.lookup("كلب")
    assert dog is not None and dog.taught_by == HERITAGE_SOURCE, "وورث الأساسَ الفصيح"
    assert saved_heritage_version(z) == HERITAGE_VERSION
    assert z._heritage_supplement == HERITAGE_SUPPLEMENT_VERSION


async def test_ولا_يُعاد_في_كل_فتح() -> None:
    store = MemoryStorage()
    await _old_brain(store)
    await Zubair.create(storage=store, seed=SEED, heritage=True)
    await store.write(HERITAGE_BACKUP_KEY, "علامة")
    again = await Zubair.create(storage=store, seed=SEED, heritage=True)
    assert await store.read(HERITAGE_BACKUP_KEY) == "علامة", "ما بُدِّل مرّةً لا يُبدَّل ثانيةً"
    assert again.parietal.lookup("قطة") is not None


async def test_والوليد_يرث_بلا_نسخة() -> None:
    store = MemoryStorage()
    z = await newborn(SEED, storage=store, heritage=True)
    assert await store.read(HERITAGE_BACKUP_KEY) is None
    assert z.parietal.lookup("كلب") is not None


def test_إسقاط_مصدرٍ_يُبقي_ما_علّمه_غيرُه_في_السجلّ_نفسه() -> None:
    p = Parietal()
    p.learn_fact("حوت", "سمكة", 0, FATHER)
    p.learn_fact("حوت", "ثديي", 0, HERITAGE_SOURCE)
    p.learn_fact("نسر", "طائر", 0, HERITAGE_SOURCE)
    assert p.forget_source(HERITAGE_SOURCE) == 2, "البديلُ الموروث تحت حقيقة الأب، والنسر"
    whale = p.lookup("حوت")
    assert whale is not None and whale.taught_by == FATHER and p.dispute_of("حوت") == "لا نزاع"
    assert p.lookup("نسر") is None
    assert all(f.taught_by != HERITAGE_SOURCE for f in p.facts)
