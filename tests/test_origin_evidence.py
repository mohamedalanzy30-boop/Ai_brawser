"""أصلُ الحقيقة دليلاً في الأثر (`selfmodel.origin_notes`، `Zubair._origin_of`): «مين علّمك X؟» تُجاب بنسبتها كما كانت، ويُعرَض
معها **في الأثر وحده** ما كانت تكتبه الذاكرةُ ولا يقرؤه أحد: ذكرياتُ الحقيقة وليالي تثبيتها وكلامُ الأب حرفاً.

والاختباراتُ الثلاثة الإلزامية لمبدأ «لا تمثيل، فقط آليات»: **البحث** (لا جملةَ جديدةً تصل لسانَه: الجوابُ هو هو ولا
عددَ فيه ولا اقتباس)، و**الإزالة** (تُعطَّل آليةُ الربط فيرجع الأثرُ فارغاً والجوابُ كما كان)، و**المفاجأة** (ما يُعرَض يتبع ما جرى:
ثلاثُ مرّاتٍ تعليماً ثلاثةُ صفوف، وبعد النوم ليلةُ تثبيت، وذكرى نُسيت يبقى عددُها ويسقط صفُّها — ولا شيءَ من هذا مكتوبٌ كحالة).
"""

from __future__ import annotations

from conftest import newborn

from zubair.brain.core.selfmodel import Origin, OriginRow, provenance_of_ar
from zubair.brain.lobes.parietal import Parietal

CLOCK = 1_000_000.0
STEP = 20_000.0
LABELS = ("ذكريات:", "ذكرى ")


def _rows(out) -> list[str]:
    """صفوفُ الدليل من أثر النبضة — ما يعلن نفسَه ذكرياتٍ أو ذكرى في خانة الحُصين."""
    return [s.note for s in out.trace if s.lobe == "hippocampus" and s.note.startswith(LABELS)]


async def _teach_and_ask(z, said: str = "الكركدن حيوان"):
    await z.hear(said, at=CLOCK)
    out = await z.hear("مين علّمك الكركدن؟", at=CLOCK + STEP)
    return out.text, _rows(out)


async def test_السؤال_عن_المصدر_يعرض_أصلَ_الحقيقة_صفوفاً_ولا_يزيد_الجواب_شيئاً() -> None:
    z = await newborn(0xC1, heritage=True)
    text, rows = await _teach_and_ask(z)

    assert rows[0] == "ذكريات: 1 · ليالي التثبيت: 0"
    assert len(rows) == 2 and rows[1].endswith("«الكركدن حيوان»"), "وكلامُ الأب حرفاً"
    # **بحث**: والجوابُ نسبتُه القائمةُ وحدها — لا عددَ فيه ولا اقتباسَ ولا ما كُتب في الصفوف
    assert text == provenance_of_ar("الكركدن", "father", shami=z.broca.speaks_shami)
    assert not any(ch.isdigit() for ch in text) and "«" not in text


async def test_تعطيلُ_ربط_الذكرى_بالحقيقة_يُفرغ_الأثرَ_والجوابُ_كما_كان(monkeypatch) -> None:
    with_links = await newborn(0xC1, heritage=True)
    text, rows = await _teach_and_ask(with_links)
    assert rows, "شاهدٌ موجب: بالربط تظهر الصفوف"

    # **إزالة**: بلا آليةِ الربط لا صفوفَ، وتبقى النسبةُ بحرفها
    monkeypatch.setattr(Parietal, "link_episode", lambda self, *args, **kwargs: False)
    without = await newborn(0xC1, heritage=True)
    text_without, rows_without = await _teach_and_ask(without)
    assert rows_without == []
    assert text_without == text


async def test_ما_يُعرَض_يتبع_ما_جرى_ثلاثُ_مراتٍ_وليلةٌ_وذكرى_نُسيت() -> None:
    z = await newborn(0xC2, heritage=True)
    for i in range(3):
        await z.hear("الكركدن حيوان", at=CLOCK + i * STEP)
    await z.hear("الزرافة حيوان", at=CLOCK + 3 * STEP)
    three = _rows(await z.hear("مين علّمك الكركدن؟", at=CLOCK + 4 * STEP))
    one = _rows(await z.hear("مين علّمك الزرافة؟", at=CLOCK + 5 * STEP))

    # **مفاجأة**: العددُ هو عدُّ ما جرى، لا قالبٌ لحالةٍ مكتوبة
    assert three[0].startswith("ذكريات: 3") and len(three) == 1 + 3
    assert one[0].startswith("ذكريات: 1") and len(one) == 1 + 1
    ticks = [int(row.split("نبضة ")[1].split(" ")[0]) for row in three[1:]]
    assert ticks == sorted(set(ticks)), "وكلُّ صفٍّ ذكرى مختلفة بنبضتها"

    await z.sleep()
    after = _rows(await z.hear("مين علّمك الكركدن؟", at=CLOCK + 6 * STEP))
    assert int(after[0].split("ليالي التثبيت: ")[1]) >= 1, "والنومُ ثبّت فصارت ليلةً"

    # وذكرى نُسيت: يبقى عددُها (يُقرأ من الجُداري) ويسقط صفُّها (يُقرأ من الحُصين)
    assert z.hippocampus.drop_where(lambda episode: "الكركدن حيوان" in episode.said) >= 3
    forgotten = _rows(await z.hear("مين علّمك الكركدن؟", at=CLOCK + 7 * STEP))
    assert forgotten[0].startswith("ذكريات: 3") and len(forgotten) == 1


async def test_الميراثُ_بلا_ذكرى_لا_يُختلَق_له_أصل() -> None:
    z = await newborn(0xC3, heritage=True)
    out = await z.hear("مين علّمك الكلب؟", at=CLOCK)
    assert _rows(out) == [], "حقيقةٌ وُلد بها لا ذكرى لها"


def test_صفوفُ_الدليل_أعدادٌ_وكلامُ_الأب_حرفاً_وتُقصّ_الطويلة_ولا_أصلَ_لغائب() -> None:
    from zubair.brain.core.selfmodel import SAID_SHOWN, origin_notes

    assert origin_notes(None) == ()
    long = "ك" * (SAID_SHOWN + 40)
    notes = origin_notes(Origin(episodes=2, nights=1, rows=(OriginRow(7, 31, 2, "قال أبي هذا"), OriginRow(9, 40, 0, long))))
    assert notes[0] == "ذكريات: 2 · ليالي التثبيت: 1"
    assert notes[1] == "ذكرى 7 · نبضة 31 · إعادات 2 · «قال أبي هذا»"
    assert notes[2].endswith("…»") and len(notes[2]) < len(long)
