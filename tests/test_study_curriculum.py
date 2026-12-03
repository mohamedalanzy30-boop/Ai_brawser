"""————— منهجُ المدوّنة: ما يتعلّمه زبيرٌ حين لا تبقى له فجوة —————

طلب الأب (2026-09-21): «احذف نظام الشبع وخلّه يتعلّم أكثر». وقِيس على جواله أن الوقوف لم يكن نفادَ المدوّنة بل نفادَ **فجواته**:
حفظ حقيقةً واحدة في نحو ٥٥ جولةً ثم وقف، والفجواتُ الباقية ٢٨ لفظاً من كلام أبيه («لقد، لكل، هذه…») لا مواضيع. فصار له منهجٌ من
الفهرس نفسه (`local_corpus.notable_topics`) يرعى منه حين لا فجوةَ تقوده. وهذه الاختبارات تحرس شكلَه بفهرسٍ مصنوعٍ باليد.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from conftest import newborn

from zubair.brain.core import local_corpus
from zubair.brain.core.forage import graze
from zubair.brain.core.hunger import CORPUS_TOPIC, Gap
from zubair.web import app as webapp


def _index(path: Path, rows: list[tuple[str, str, int]]) -> Path:
    """فهرسٌ بمخطّط `tools/corpus.py` (المفتاح، العنوان، الطول الخام) — النصُّ فارغ: المنهجُ لا يقرؤه."""
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE articles (key TEXT PRIMARY KEY, title TEXT NOT NULL, text BLOB NOT NULL, raw_len INTEGER NOT NULL)"
        )
        conn.executemany("INSERT INTO articles VALUES (?, ?, x'00', ?)", rows)
        conn.commit()
    finally:
        conn.close()
    return path


def test_المواضيع_البارزة_بكلمةٍ_واحدة_عربيةٍ_وبالأطول_أولاً(tmp_path: Path) -> None:
    db = _index(
        tmp_path / "c.db",
        [
            ("سعوديه", "السعودية", 223_000),  # بارزة
            ("كوكب", "كوكب", 30_000),  # بارزة
            ("قصيره", "قصيرة", 900),  # أقصر من الحدّ
            ("مصر قديمه", "مصر القديمة", 90_000),  # كلمتان: يُترك (مفتاحُه فيه فراغ)
            ("apple", "Apple", 90_000),  # لاتينية
            ("اب", "أب", 90_000),  # حرفان
            ("عشرون20", "عشرون20", 90_000),  # فيه رقم
        ],
    )
    topics = local_corpus.notable_topics(db)
    assert topics == [("سعوديه", "السعودية"), ("كوكب", "كوكب")], topics


def _install(monkeypatch: pytest.MonkeyPatch, db: Path) -> None:
    monkeypatch.setattr(local_corpus, "db_path", lambda: db)
    monkeypatch.setattr(local_corpus, "available", lambda: True)
    webapp._reset_curriculum()


async def test_ويتخطّى_ما_يعرفه_وما_خاب_فيه_ويتقدّم_ولا_يرجع(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    child = await newborn(heritage=True)
    known = "شمس"  # في ميراثه
    assert child.parietal.lookup_all("شمس"), "الفرض: يعرف «شمس» بميراثه"
    db = _index(
        tmp_path / "c.db",
        [("قمرا", "قمرا", 90_000), ("شمس", known, 80_000), ("نيزك", "نيزك", 70_000), ("مذنب", "مذنب", 60_000)],
    )
    _install(monkeypatch, db)
    child.appetite.missed("قمرا")  # خاب فيه من قبل

    first = await webapp._corpus_gaps(child, 2)
    assert [g.word for g in first] == ["نيزك", "مذنب"], first
    assert all(g.why == CORPUS_TOPIC and isinstance(g, Gap) for g in first)
    assert await webapp._corpus_gaps(child, 2) == [], "المؤشّرُ لا يرجع: فرغ المنهج"
    webapp._reset_curriculum()


async def test_وبلا_مدوّنةٍ_لا_منهج(monkeypatch: pytest.MonkeyPatch) -> None:
    child = await newborn(heritage=True)
    monkeypatch.setattr(local_corpus, "db_path", lambda: None)
    webapp._reset_curriculum()
    assert await webapp._corpus_gaps(child, 3) == []


async def test_الجولة_تنتقل_إلى_المنهج_حين_لا_فجوة_وبلا_تدريب_أوزان(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """بلا فجوةٍ تقوده يرعى موضوعَ المنهج **بـ`judge=False`** (مكافأةُ كل لقمةٍ تُزيح سياسةَ العقد القاعدية — قِيس)، وبموضوعاتٍ لا بفجوات."""
    from types import SimpleNamespace

    child = await newborn(heritage=True)
    db = _index(tmp_path / "c.db", [("نيزك", "نيزك", 70_000)])
    _install(monkeypatch, db)
    seen: list[dict] = []

    async def fake_graze(_child, _appetite, *, rounds: int = 1, judge: bool = True, topics=None, accept=None):
        seen.append({"topics": topics, "judge": judge})
        # الأولى بلا فجوات، ثم المنهج
        return SimpleNamespace(kept=0, found=0, bites=[object()] if topics else [], said="", offline=False)

    monkeypatch.setattr(webapp, "graze", fake_graze)
    monkeypatch.setattr(webapp.STATE, "child", child)
    card = await webapp._study_round(child, local=True)
    assert len(seen) == 2 and seen[0]["topics"] is None and seen[1]["topics"], seen
    assert seen[1]["judge"] is False
    assert card.bites and seen[1]["topics"][0].word == "نيزك"
    webapp._reset_curriculum()

    # وبلا مدوّنةٍ (local=False) لا ينتقل: جولةٌ واحدة كما كان، والشبكةُ لا يُدار عليها منهجٌ
    seen.clear()
    await webapp._study_round(child, local=False)
    assert len(seen) == 1


async def test_وبلا_إنترنت_يبلغ_المنهجَ_المحلي_ولا_يقف_عند_فجوةٍ_أسقطتها_الشبكة(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """المدوّنةُ على الجهاز والشبكةُ ساقطة. فجوتُه الأولى ليست في المدوّنة فتُسأل الشبكةُ فتسقط — لقمةٌ `offline` لا تُحرَق.

    كانت الجولةُ تعود بها كما هي (فيها لقمة)، فيهدأ «يذهب بعيداً» دقيقةً ثم يعيدها، ولا يبلغ المنهجَ المحليَّ أبداً — أي أن
    التعلّمَ من ويكيبيديا الموضوعة على جواله يقف حين ينقطع الإنترنت، وهي لا تحتاجه. فالجولةُ التي لم يرجع منها بشيء تُكمَل من المنهج.
    """
    from zubair.brain.brain import SelfSearch
    from zubair.brain.core.hunger import gaps_of

    child = await newborn(heritage=True)
    child.appetite.permit(True)
    first = gaps_of(child, child.appetite, limit=1)
    assert first and first[0].word != "نيزك", "الفرض: له فجوةٌ تقوده قبل المنهج"
    db = _index(tmp_path / "c.db", [("نيزك", "نيزك", 70_000)])
    _install(monkeypatch, db)
    asked: list[str] = []

    async def offline_look_up(word: str) -> SelfSearch:
        asked.append(word)
        return SelfSearch(word=word, said="ما في إنترنت", warning="لا اتصال", offline=True)

    monkeypatch.setattr(child, "look_up", offline_look_up, raising=False)
    monkeypatch.setattr(webapp.STATE, "child", child)
    card = await webapp._study_round(child, local=True)
    assert asked[0] == first[0].shown, "الفجوةُ أوّلاً كما كانت"
    assert "نيزك" in asked, f"وقف عند الفجوة الساقطة ولم يبلغ المنهج: سأل {asked}"
    assert any(bite.why == CORPUS_TOPIC for bite in card.bites)
    assert first[0].word not in child.appetite.tried, "والفجوةُ الساقطةُ لا تُحرَق"
    webapp._reset_curriculum()


async def test_graze_يرعى_المواضيع_المعطاة_بدل_فجواته_وبالطريق_نفسه(monkeypatch: pytest.MonkeyPatch) -> None:
    """`topics` تمرّ من `_bite` نفسها: الإذنُ ووسمُ «المقروء» ومنعُ التكرار كلُّها تسري عليها."""
    child = await newborn(heritage=True)
    asked: list[str] = []

    async def fake_look_up(word: str):
        from zubair.brain.brain import SelfSearch

        asked.append(word)
        return SelfSearch(said="لا شيء", fact=None, source="", warning="لا", offline=False)

    monkeypatch.setattr(child, "look_up", fake_look_up, raising=False)
    report = await graze(child, child.appetite, rounds=1, topics=[Gap("نيزك", "نيزك", CORPUS_TOPIC, 0.3)])
    assert asked == ["نيزك"], "رعى ما أُعطي لا فجواته"
    assert len(report.bites) == 1
    assert "نيزك" in child.appetite.tried, "وما خاب فيه لا يُعاد طلبُه"


# ————— الكتابةُ المؤجَّلة: الرعيُ الطويل لا يكتب الدماغَ كلَّه سبعَ مرّاتٍ لكل موضوع —————
#
# قِيس على نسخةٍ من دماغ الجوال (60 موضوعاً بارزاً): كلُّ حفظٍ يكتب الدماغَ كلَّه (٠٫٩ ميغابايت)، والموضوعُ الواحد يُطلق نحو سبع كتاباتٍ
# (learn/absorb/shelve/keep/graze). ومع ٩٣٨٦ موضوعاً وحجمٍ يبلغ ٧ ميغابايت: عشراتُ الغيغابايتات على ذاكرة الجوال.


class _CountingStorage:
    def __init__(self) -> None:
        self.map: dict[str, str] = {}
        self.writes = 0
        self.describe_ar = "عدّاد"

    async def read(self, key: str) -> str | None:
        return self.map.get(key)

    async def write(self, key: str, value: str) -> None:
        self.writes += 1
        self.map[key] = value

    async def remove(self, key: str) -> None:
        self.map.pop(key, None)


async def test_الحفظ_المؤجَّل_لا_يكتب_ثم_يكتب_مرّةً_واحدة() -> None:
    from zubair.brain.brain import Zubair

    storage = _CountingStorage()
    child = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True, heritage=False)
    storage.writes = 0
    async with child.deferred_saves():
        for _ in range(7):
            await child.save()
    assert storage.writes == 0, "أثناء التأجيل لا كتابة"
    assert await child.flush() and storage.writes == 1, "ثم مرّةٌ واحدة لا سبع"
    assert not await child.flush(), "ولا شيءَ متّسخٌ بعدها فلا كتابة"
    assert storage.writes == 1


async def test_ولا_يُكتَب_قبل_أن_تمضي_المهلة_ودرسُ_الأب_يكتب_فوراً_وكلَّ_ما_تأجّل() -> None:
    from zubair.brain.brain import Zubair

    storage = _CountingStorage()
    child = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True, heritage=False)
    await child.save()  # كتابةٌ حديثة
    async with child.deferred_saves():
        await child.save()
    storage.writes = 0
    assert not await child.flush(every_s=3600), "لم تمضِ المهلة"
    assert storage.writes == 0
    # وأبٌ علّمه شيئاً: say في الواجهة تحفظ بعد كل درسٍ (خارج التأجيل) فلا يضيع درسُه ولا ما تأجّل قبله
    await child.hear("القطة حيوان", 1_700_000_000_000.0)
    await child.save()
    assert storage.writes >= 1 and not child._dirty
    assert "قطه" in storage.map["zubair.brain.v1"] or "القطة" in storage.map["zubair.brain.v1"]


async def test_والتأجيل_ينتهي_ولو_رمى_الرعي_استثناءً() -> None:
    from zubair.brain.brain import Zubair

    child = await Zubair.create(storage=_CountingStorage(), seed=0x5E1F, fresh=True, heritage=False)
    with pytest.raises(RuntimeError):
        async with child.deferred_saves():
            raise RuntimeError("عطب")
    assert child._defer_saves is False, "بقي التأجيلُ مفتوحاً فلا يُكتَب لأبٍ شيءٌ بعدها"

# ————— مرشِّحُ الجودة: الدقّةُ مقدَّمةٌ على التغطية —————
#
# قِيس على ١٢٠ موضوعاً بارزاً من الفهرس الحقيقي بدماغٍ منسوخ عن الجوال: بلا مرشِّحٍ نحو ثلث ما يُقرأ فاسد («طالبان ← ابدت»، «يسوع ← اليه»)،
# وبمرشِّح `auto_learn` مرّ ٤٩ (نحو ٨٨٪ صحيحٌ) — والباقي من الفاسد مرّ لأن **مقروءاً فاسداً سابقاً** («ثاني»، «تحويل») صار جنساً «يعرفه»،
# فصار المرشِّحُ `strict`: ما قرأه هو لا يُقاس عليه مقروء.


def _read(subject: str, obj: str, sentence: str):
    from types import SimpleNamespace

    return SimpleNamespace(subject=subject, object=obj, sentence=sentence)


async def test_المرشِّح_يقبل_جنساً_من_القائمة_المغلقة_ويرفض_ما_ليس_منها() -> None:
    child = await newborn(heritage=True)
    ok = _read("هولندا", "دولة", "هولندا دولة أوروبية تقع في الشمال الغربي")
    assert child._plausible_definition(ok, strict=True)
    bad = _read("إستونيا", "تحويل", "إستونيا تحويل من الروسية")
    assert not child._plausible_definition(bad, strict=True)


async def test_ومقروءٌ_فاسدٌ_سابقٌ_لا_يصير_جنساً_يُقاس_عليه(monkeypatch: pytest.MonkeyPatch) -> None:
    """الشاهدُ: بلا `strict` يمرّ «الصومال ← تحويل» لأن «تحويل» جنسٌ «معروفٌ» من مقروءٍ فاسدٍ قبله؛ ومع `strict` لا يمرّ."""
    from zubair.brain.core.reading import READ_SOURCE
    from zubair.brain.core.types import Fact

    child = await newborn(heritage=True)
    junk = Fact(subject="استونيا", object="تحويل", confidence=0.6, taught_by=READ_SOURCE, last_seen_tick=0)
    monkeypatch.setattr(type(child.parietal), "category_facts", lambda self: [junk])
    candidate = _read("الصومال", "تحويل", "الصومال تحويل إلى دولة")
    assert child._plausible_definition(candidate) is True, "الفرض: بلا strict يمرّ (وهو العيب)"
    assert child._plausible_definition(candidate, strict=True) is False
    # وما ورثه جنساً يُقاس عليه؛ وما سُجِّل عن أبيه لا (جملةٌ عابرةٌ قد تُقرأ درساً فتُنتج جنساً فاسداً — قِيس على نسخة الجوال)
    heritage = Fact(subject="قط", object="مخلوق", confidence=0.9, taught_by="الميراث", last_seen_tick=0)
    monkeypatch.setattr(type(child.parietal), "category_facts", lambda self: [heritage])
    assert child._plausible_definition(_read("فيل", "مخلوق", "الفيل مخلوق ضخم"), strict=True)
    father = Fact(subject="قط", object="ثاني", confidence=0.9, taught_by="أبوه", last_seen_tick=0)
    monkeypatch.setattr(type(child.parietal), "category_facts", lambda self: [father])
    assert not child._plausible_definition(_read("وهران", "ثاني", "وهران ثاني مدينة"), strict=True)


async def test_وما_لم_يقبله_المرشِّح_لا_يُحفَظ_ولا_يُعاد_طلبُه(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    child = await newborn(heritage=True)
    child.appetite.permit(True)
    kept: list[object] = []

    async def fake_look_up(word: str):
        fact = SimpleNamespace(subject="نيزك", object="تحويل", sentence="s")
        return SimpleNamespace(fact=fact, said="ولقيت", source="ويكيبيديا", warning=None, offline=False, article=None)

    async def fake_learn(found):
        kept.append(found)
        return "حفظتها"

    monkeypatch.setattr(child, "look_up", fake_look_up, raising=False)
    monkeypatch.setattr(child, "learn", fake_learn, raising=False)
    report = await graze(
        child, child.appetite, rounds=1, topics=[Gap("نيزك", "نيزك", CORPUS_TOPIC, 0.3)], accept=lambda found: False
    )
    assert not kept and report.kept == 0 and report.bites[0].fact is None
    assert "نيزك" in child.appetite.tried, "ما رُفض لا يُعاد طلبُه"
