"""————— سبعةُ عيوبٍ وجدها تدقيقٌ في طرق المعرفة واللهجة (2026-09-23، ونُقلت إلى `merge-all` 2026-10-08) —————

كلُّ اختبارٍ هنا سقط على الشيفرة قبل إصلاحه، ثم نجح بعده (أُعيد إثباتُ السقوط بإرجاع كلِّ إصلاحٍ وحده):

 ١) **محمولٌ لاتينيٌّ أو صيغةٌ يُقبَل تعريفاً** (`web.lead_definition`): «الزبرجد هو Olivine معدن» كانت تُحفَظ
    `زبرجد ← olivine` بوسم «المقروء»، ومثلُها `SiO2`. المرشِّحُ كان يرفض ما بدأ برقمٍ وحده.
 ٢) **مسارُ الفهرس المحلّي في رابط SQLite بلا ترميز** (`local_corpus`): مجلّدٌ فيه «#» يُسقط `mode=ro`
    (ويخلق SQLite ملفاً فارغاً شارداً)، وفيه «%41» يُفتح مجلّدٌ آخر.
 ٣) **ما يُدخَل في القوالب يُحرّك مولّدَها العشوائي** (`tools/grazing.py`): فكلُّ بندٍ بعده ينسخ مولّداً متقدّماً،
    فيُقاس موضعُ القرعة مع ما دخل لا ما دخل وحده. وهو عيبٌ كامن: قِيس 2026-10-08 أن الشاهدَ الموجب يحرّك البنودَ
    الـ٢١ نفسَها بالقرعة المُعادة وبلاها — فلم يقلب بنداً اليوم، ويقلبه حين تصير قرعةُ بندٍ حدّية.
 ٤) **«أنا مبسوط منك» جوابُها اعتذار** (`emotion_words.reply_ar`): الاتّجاهُ إليه كان يُفحَص قبل الإيجاب. (وحُذفت ردودُ
    التعاطف كلُّها 2026-10-18 بمبدأ «لا تمثيل»: يبقى التعرّفُ صحيحاً، والردُّ تلقٍّ محايد واحد.)
 ٥) **قواعدُ المخيخ تُطبَّق على ما بدّلته قاعدةٌ قبلها** (`Cerebellum.refine`): «صغير←كبير» و«كبير←ضخم»
    تقلبان «الفأر صغير» إلى «الفأر ضخم».
 ٦) **منهجُ `zubair teach` فيه مواضيعُ من كلماتٍ عدّة** (`tools/curriculum.py`): أوّلُ كلمةٍ وحدها تصير الموضوع
    فيُحفَظ هراءٌ منسوبٌ إلى الأب (قِيس: `امريكا ← شماليه` جنساً، `كره ← قدم`، `خليج ← عربي`، و`بحر ← ابيض`
    صفةً فيمتنع عن «كيف البحر؟» — وهو ما يُسقط `her-05`)، و«الموسيقي»/«الموسيقى» مفتاحٌ واحد.
 ٧) **عدُّ شواهد اللهجة على الكلمات الخام** (`Broca.learn_style`): «كيفك؟» و«ليش؟» بعلامتها، و«أبغى» و«الحين،»
    و«زين؟»، و«الان» بلا همزة، لا تطابق قوائمها — فأبٌ يكتب كما يكتب الناس لا تُحصى أكثرُ شواهده.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from conftest import newborn

import zubair.brain.brain as brain_module
from zubair.brain.core import local_corpus
from zubair.brain.core.emotion_words import report_of
from zubair.brain.core.forage import graze
from zubair.brain.core.hunger import Appetite, Gap
from zubair.brain.core.tensor import Rng
from zubair.brain.core.web import WebResult, lead_definition
from zubair.brain.exam.run import SEEDS, forget_templates, template_for
from zubair.brain.lobes.broca import Broca
from zubair.brain.lobes.parietal import fact_key
from zubair.brain.lobes.prefrontal import Cerebellum
from zubair.tools.curriculum import CURRICULUM
from zubair.tools.grazing import POISON, feed_templates, graze_templates, sleep_templates

CLOCK = 1_790_000_000_000.0

try:
    import zstandard as zstd
except ImportError:
    zstd = None


# ————— ١) لا يُقبَل محمولٌ لاتينيٌّ أو صيغةٌ تعريفاً —————


def _article(text: str):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text, f"ويكيبيديا: {topic}", None, title=topic)

    return fetch


LATIN_LEADS = (
    "الزبرجد هو Olivine معدن شائع في الصخور البركانية.",
    "الزبرجد هو SiO2 معدن شائع في الصخور البركانية.",
)


@pytest.mark.parametrize("text", LATIN_LEADS)
def test_المحمول_اللاتيني_يُتخطّى_إلى_الكلمة_العربية_بعده(text: str) -> None:
    found = lead_definition("الزبرجد", text)
    assert found is not None and found.object == "معدن", found


def test_وصدرٌ_لا_عربيَّ_فيه_بعد_الربط_لا_تعريفَ_له() -> None:
    assert lead_definition("الزبرجد", "الزبرجد هو (Mg,Fe)2SiO4 Olivine.") is None


def test_والمحمول_العربي_كما_كان() -> None:
    """الشاهدُ السالب: صدرٌ عربيٌّ خالص يُقرأ كما كان قبل الإصلاح."""
    found = lead_definition("الزبرجد", "الزبرجد هو معدن شائع في الصخور البركانية.")
    assert found is not None and found.object == "معدن", found


@pytest.mark.parametrize("text", LATIN_LEADS)
async def test_الرعي_المأذون_لا_يحفظ_لاتينياً_بوسم_المقروء(
    monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    monkeypatch.setattr(brain_module, "fetch_topic", _article(text))
    child = await newborn(0x5EED, heritage=True)
    found = await child.look_up("الزبرجد")
    assert found.fact is not None and found.fact.object == "معدن", found.fact

    other = await newborn(0x5EED, heritage=True)
    gap = Gap(word="زبرجد", shown="الزبرجد", why="تدقيق", weight=1.0)
    await graze(other, Appetite(), permitted=True, topics=[gap], judge=False)
    # ما رعاه وحده ينتظر في مكتبته حتى يُصادَف (المرحلة ٤) — والمحمولُ عربيٌّ على الرفّ وبعد أن يُوحَّد
    assert [s.object for s in other.library.staged_for("زبرجد")] == ["معدن"], other.library.staged_for("زبرجد")
    await other.hear("شو الزبرجد؟")
    kept = other.parietal.lookup("زبرجد")
    assert kept is not None and kept.object == "معدن" and kept.taught_by == "المقروء", kept


# ————— ٢) مسارُ الفهرس في رابط SQLite مُرمَّزاً —————

#: مسافةٌ و«#» و«%41» وحروفٌ عربية — كلُّ ما يكسر رابطاً غير مُرمَّز
ODD_FOLDERS = ("مجلد #1 %41 x", "مجلد %41", "a#b")


def _build_db(path: Path) -> None:
    """فهرسٌ صغيرٌ بمخطّط `tools/corpus.py`: مقالةٌ طويلةٌ واحدة ومعجمٌ مضغوط إن وُجدت `zstandard`."""
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE articles (key TEXT PRIMARY KEY, title TEXT NOT NULL, text BLOB NOT NULL, raw_len INTEGER NOT NULL)"
        )
        conn.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v BLOB NOT NULL)")
        text = "الزبرجد معدن شائع. " * 400
        blob = text.encode("utf-8")
        if zstd is not None:
            raw = zstd.ZstdCompressionDict(b"dummy dictionary content padding " * 4, dict_type=zstd.DICT_TYPE_RAWCONTENT)
            conn.execute("INSERT INTO meta (k, v) VALUES ('dict', ?)", (raw.as_bytes(),))
            blob = zstd.ZstdCompressor(dict_data=raw).compress(blob)
        conn.execute(
            "INSERT INTO articles (key, title, text, raw_len) VALUES (?, ?, ?, ?)",
            (fact_key("الزبرجد"), "زبرجد", blob, len(text.encode("utf-8"))),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("folder", ODD_FOLDERS)
def test_الفهرس_في_مجلدٍ_باسمٍ_غريب_يُقرأ_ولا_يُخلق_ملفٌ_شارد(tmp_path: Path, folder: str) -> None:
    home = tmp_path / folder
    home.mkdir()
    db = home / "corpus.db"
    _build_db(db)
    assert local_corpus.notable_topics(db, min_len=10) == [("زبرجد", "زبرجد")]
    assert "1 مقالة" in local_corpus.stats(db)
    if zstd is not None:
        article = local_corpus.read_article("الزبرجد", db)
        assert article is not None and article.title == "زبرجد"
    # ولا يخلق SQLite ملفاً فارغاً باسمٍ مقصوصٍ عند «#»
    assert sorted(p.name for p in tmp_path.iterdir()) == [folder]
    assert sorted(p.name for p in home.iterdir()) == ["corpus.db"]


@pytest.mark.parametrize("folder", ODD_FOLDERS)
def test_والفتح_للقراءة_وحدها_ولو_في_مجلدٍ_فيه_علامة(tmp_path: Path, folder: str) -> None:
    home = tmp_path / folder
    home.mkdir()
    db = home / "corpus.db"
    _build_db(db)
    conn = local_corpus._open_read_only(db)
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE sneaky (a)")
    finally:
        conn.close()


# ————— ٣) ما يُدخَل في القوالب لا يُحرّك مولّدها العشوائي —————


def _dice(rng: Rng) -> tuple[int, ...]:
    return tuple(getattr(rng, slot) for slot in Rng.__slots__)


@pytest.fixture
def _قوالبُ_نظيفة():
    forget_templates()
    yield
    forget_templates()


async def test_إطعام_القوالب_يُبقي_قرعتها_حيث_كانت(_قوالبُ_نظيفة: None) -> None:
    seeds = SEEDS[:1]
    mind = await template_for(seeds[0])
    before = _dice(mind._rng)
    words_before = _dice(mind.lexicon.embedding._rng)
    await feed_templates(POISON, seeds)
    assert _dice(mind._rng) == before, "قرعةُ اختيار الجواب تقدّمت بالإطعام فينجرف كلُّ بندٍ بعده"
    assert _dice(mind.lexicon.embedding._rng) == words_before
    # والإطعامُ نفسُه دخل: القياسُ على الكذب لا على لا شيء
    apple = mind.parietal.lookup("التفاحة")
    assert apple is not None and apple.object == "حيوان", apple


async def test_وتنويمُ_القوالب_كذلك(_قوالبُ_نظيفة: None) -> None:
    seeds = SEEDS[:1]
    mind = await template_for(seeds[0])
    await mind.hear("الزقفوط حيوان", CLOCK)
    before = _dice(mind._rng)
    await sleep_templates(seeds, cycles=1, say=False)
    assert _dice(mind._rng) == before


async def test_والرعيُ_نفسُه_لا_يقرع_من_القالب(_قوالبُ_نظيفة: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """حارسٌ لا شاهدُ إصلاح: `graze_templates` لا يُلَفّ بـ`_same_dice` لأن الرعي لا يقرع من `Zubair._rng` —
    فإن صار يقرع يوماً سقط هذا، ولُفّ كأخويه."""
    async def fetch(topic: str) -> WebResult:
        return WebResult(f"{topic} هو حيوان صغير يعيش في الجبال.", f"ويكيبيديا: {topic}", None, title=topic)

    monkeypatch.setattr(brain_module, "fetch_topic", fetch)
    seeds = SEEDS[:1]
    mind = await template_for(seeds[0])
    before = _dice(mind._rng)
    meals = await graze_templates(seeds, rounds=2, say=False)
    assert meals and meals[0].kept, "لم يُحفَظ شيء — فلا يُقاس شيء"
    assert _dice(mind._rng) == before


# ————— ٤) شعورٌ موجبٌ نحوه يُقرأ موجباً — ولا يُردّ عليه بعبارة شعور —————


@pytest.mark.parametrize("said", [("انا", "مبسوط", "منك"), ("انا", "فخور", "منك")])
def test_شعورٌ_موجبٌ_نحوه_يُقرأ_موجباً(said: tuple[str, ...]) -> None:
    report = report_of(said)
    assert report is not None and report.toward_me and report.valence == "موجب"


async def test_على_مسار_الكلام_شعورُ_أبيه_يُتلقّى_ولا_يُجاب_بتعاطفٍ_مكتوب() -> None:
    """كان «أنا زعلان منك» يُجاب «آسف إذا زعّلتك» و«أنا مبسوط منك» «يسعدني» — عباراتٌ تُختار بوسم كلامه (مبدأ
    «لا تمثيل»، 2026-10-18). والتعرّفُ باقٍ: يُتلقّى ولا يُحفَظ معرفة."""
    child = await newborn(0x5E1F, heritage=True)
    clock = CLOCK
    for said in ("أنا مبسوط منك", "أنا فخور منك", "أنا زعلان منك"):
        out = await child.hear(said, clock)
        clock += 45_000
        assert out.kind == "acknowledge", (said, out.text)
        assert out.text == "سمعتك", (said, out.text)
    assert child.parietal.lookup("انا", "صفة") is None, "ولا يُحفَظ شعورُ أبيه معرفةً"


# ————— ٥) قواعدُ المخيخ تُطبَّق على الأصل مرّةً واحدة —————


def _cerebellum(*rules: tuple[str, str]) -> Cerebellum:
    c = Cerebellum()
    c.load({"rules": [{"from": a, "to": b, "hits": 2} for a, b in rules]})
    return c


def test_قاعدتا_المخيخ_لا_تتسلسلان_على_كلمةٍ_واحدة() -> None:
    c = _cerebellum(("صغير", "كبير"), ("كبير", "ضخم"))
    assert c.refine("الفأر صغير") == "الفأر كبير"
    assert c.refine("الفيل كبير") == "الفيل ضخم"
    # والتبادلُ في جملةٍ واحدة لا يأكل أحدُهما الآخر
    swap = _cerebellum(("صغير", "كبير"), ("كبير", "صغير"))
    assert swap.refine("الفأر صغير والفيل كبير") == "الفأر كبير والفيل صغير"


def test_والكلمة_كاملةً_لا_حروفُها() -> None:
    c = _cerebellum(("لا", "ما"))
    assert c.refine("الفلافل طيبة، لا شك") == "الفلافل طيبة، ما شك"
    # وقاعدةٌ لم تتكرّر لا تُطبَّق
    once = Cerebellum()
    once.load({"rules": [{"from": "صغير", "to": "كبير", "hits": 1}]})
    assert once.refine("الفأر صغير") == "الفأر صغير"


# ————— ٦) منهجُ التعليم: موضوعُ كلِّ بندٍ كلمةٌ واحدة، ومفاتيحُه لا تتصادم —————


def test_كل_موضوعٍ_في_المنهج_كلمةٌ_واحدة() -> None:
    many = [item.subject for item in CURRICULUM if len(item.subject.split()) != 1]
    assert not many, f"مواضيعُ من كلماتٍ عدّة يصير أوّلُها وحده الموضوع: {many}"


def test_ومواضيعُ_المنهج_لا_تتصادم_بعد_التطبيع() -> None:
    surfaces: dict[str, set[str]] = {}
    seen: set[tuple[str, str]] = set()
    for item in CURRICULUM:
        key = fact_key(item.subject)
        surfaces.setdefault(key, set()).add(item.subject)
        assert (key, item.relation) not in seen, f"«{item.subject}» مكرَّرٌ بالعلاقة نفسها"
        seen.add((key, item.relation))
    clashes = {key: names for key, names in surfaces.items() if len(names) > 1}
    assert not clashes, f"لفظان مختلفان بمفتاحٍ واحد: {clashes}"


# ————— ٧) شواهدُ اللهجة تُعَدّ بعد التطبيع —————


def test_أبٌ_شامي_يُعَدّ_شاهدُه_وإن_ألصق_علامة_الاستفهام() -> None:
    broca = Broca()
    broca.learn_style("كيفك؟ ليش؟ شو هيك؟")
    # كيفك، ليش، شو، هيك — وكان يُعَدّ «شو» وحدها
    assert broca.save()["shami"] == 4, broca.save()
    assert broca.dialect_ar == "شامية"


def test_أبٌ_خليجي_يُعرَف_خليجياً_وإن_ألصق_الترقيم_وكتب_الهمزة() -> None:
    broca = Broca()
    for line in ("وش تبي؟", "أبغى أروح الحين", "الأكل زين؟"):
        broca.learn_style(line)
    state = broca.save()
    assert state["gulf"] == 4, state
    assert state["shami"] == 0, "«وش» خليجيةٌ لا تُعَدّ «شو» شامية"
    assert broca.dialect_ar == "خليجية"


def test_وأبٌ_مصري_يُعرَف_مصرياً() -> None:
    broca = Broca()
    broca.learn_style("إزيك؟ أنا عايزة كده.")
    assert broca.save()["egypt"] == 3
    assert broca.dialect_ar == "مصرية"


def test_وشواهدُ_الفصحى_بهمزتها_وبلاها_تُعَدّ() -> None:
    broca = Broca()
    broca.learn_style("ماذا تفعل الآن؟ أريد أن أعرف لماذا.")
    # ماذا، الآن، أريد، لماذا
    assert broca.save()["fusha"] == 4
    assert broca.dialect_ar == "فصحى"
    plain = Broca()
    plain.learn_style("ماذا تفعل الان؟ اريد ان اعرف لماذا.")
    assert plain.save()["fusha"] == 4


def test_وكلمةٌ_ليست_شاهداً_لا_تُعَدّ() -> None:
    """الشاهدُ السالب: جملةٌ بلا لفظٍ من القوائم لا تُحسَب لأيّ لهجة، ولا «شوك» تُعَدّ «شو»."""
    broca = Broca()
    broca.learn_style("القطة حيوان، والشوك يؤلم.")
    state = broca.save()
    assert (state["shami"], state["fusha"], state["gulf"], state["egypt"]) == (0, 0, 0, 0), state
