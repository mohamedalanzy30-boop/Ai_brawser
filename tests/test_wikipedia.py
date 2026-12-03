"""————— اختبار البحث في ويكيبيديا: أن يبحث، ويحفظ، ويسترجع —————

وأوّلُ ما يحرسه هذا الملف عطبٌ لم يكن أحدٌ ليراه: ترويسةُ `User-Agent` كانت
عربية، وhttpx تُرمّز الترويسات ascii — فكان **بناءُ الطلب** يرمي قبل أن تُلمَس
الشبكة، والاستثناءُ ليس `httpx.HTTPError` فلا يُمسَك، فيصعد إلى المسار فيسقط
بالحال ٥٠٠. أي أن الميزة لم تعمل مرّةً واحدة على الجهاز، ولا اختبارَ يقولها.

ولا شبكةَ في هذه الاختبارات: صدورُ المقالات مثبَّتةٌ نصّاً كما جاءت من
ar.wikipedia.org، فيُقاس الاستخراجُ على واقعٍ لا على مثالٍ مصنوع.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import newborn

from zubair.brain.brain import WebReport, Zubair
from zubair.brain.core.library import CAPACITY, MAX_TEXT_CHARS, Article, Library, key_of
from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.reading import READ_SOURCE, ReadDeps, definition_fact
from zubair.brain.core.text import normalize_arabic
from zubair.brain.core.web import (
    USER_AGENT,
    Definition,
    WebResult,
    _candidates,
    fits_search,
    lead_definition,
)
from zubair.brain.lobes.syntax import Syntax

CLOCK = 1_700_000_000_000

#: صدورُ مقالاتٍ حقيقية، منقولةٌ كما تعيدها الموسوعة — بشكلها وأقواسها وطولها.
LEADS: dict[str, str] = {
    "الشمس": "الشَّمْسُ هي النجم المركزي للمجموعة الشمسية. وهي تقريباً كروية.",
    "حلب": (
        "حَلَب هي مدينة في شمال سوريا وهي مركز محافظة حلب التي تعد أكبر المحافظات "
        "السورية من ناحية تعداد السكان."
    ),
    "أسد": "الأسد حيوان من الثدييات من فصيلة السنوريات وأحد السنوريات الأربعة الكبيرة.",
    "حاسوب": "الحاسوب أو الحاسِب أو الحاسِبَة آلة يمكن برمجتها لتُنفِّذ آلياً سلسلة من العمليات.",
    "قط": "القِطّ أو الهِرّ أو البَسّ هو حيوان أليف من الثدييات آكلات اللحوم.",
    "ماء": "الماء مادةٌ شفافةٌ عديمة اللون والرائحة، وهو المكوّن الأساسي للجداول والبحيرات.",
    "طائرة": "الطائرة ، هي مركبة جوية ثابتة الأجنحة تحلق في الهواء.",
    "نحل": "النحل وهي حشرات مجنحة مرتبطة ارتباطًا وثيقًا بالدبابير والنمل.",
    "ذرة": "الذرة هي أصغر جزء من العنصر الكيميائي يمكن الوصول إليه.",
    "القمر": "الْقَمَر هو القمر الطبيعي الوحيد للأرض بالإضافة إلى أنه خامس قمرٍ طبيعيٍ كِبراً.",
}


# ————— العطب الذي لم يُرَ: ترويسةٌ لا تُرمَّز —————


def test_تعريفُ_العميل_لاتينيٌّ_فلا_ينكسر_بناءُ_الطلب() -> None:
    """عربيةٌ في الترويسة تعني ميزةً لا تعمل قط. وهذا الاختبار وحده يمنع عودتها."""
    assert USER_AGENT.isascii(), f"ترويسةٌ لا تُرمَّز ascii: {USER_AGENT!r}"
    # وهذا هو موضع السقوط بعينه: `Headers` هي التي كانت ترمي
    assert httpx.Headers({"User-Agent": USER_AGENT})["user-agent"] == USER_AGENT


def test_وعربيةٌ_فيها_كانت_ترمي_فعلاً() -> None:
    """يُثبَّت السببُ نفسه، فلا يُظنّ الحارسُ أعلاه احتياطاً بلا علّة."""
    with pytest.raises(UnicodeEncodeError):
        httpx.Headers({"User-Agent": "Zubair/2.0 (تطبيق تعليمي شخصي)"})


# ————— تعريفُ صدر المقالة —————


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("الشمس", "النجم"),
        ("حلب", "مدينة"),
        ("أسد", "حيوان"),
        ("حاسوب", "آلة"),  # مرادفاتٌ معطوفة بـ«أو» تُتخطّى إلى المحمول
        ("قط", "حيوان"),
        ("ماء", "مادة"),  # ولا يُقفَز إلى «وهو المكوّن» بعد الفاصلة
        ("طائرة", "مركبة"),  # وفاصلةٌ وحدها بين العنوان وأداته لا تُوقِف
        ("نحل", "حشرات"),  # و«وهي» أداةُ ربطٍ كـ«هي»
    ],
)
def test_يستخرج_تعريف_صدر_المقالة(title: str, expected: str) -> None:
    """صدرُ مقالة ويكيبيديا تعريفٌ بالبناء، وطولُه يُسقطه من قارئه العاديّ."""
    found = lead_definition(title, LEADS[title])
    assert found is not None, f"لم يستخرج تعريف «{title}»"
    # يخرج منمَّطاً كما يخرج من المعجم: «آلة» ← «اله»، و«مادة» ← «ماده»
    assert found.object == normalize_arabic(expected), f"{title}: {found.object} لا {expected}"
    assert found.sentence, "والجملةُ تُعرَض ليحكم الأب على السياق"


# ————— أربعةُ أعطابٍ قِيست على مقالاتٍ حقيقية، وهذه صدورُها كما جاءت —————
#
# وكلُّها من قياسٍ واحد على عشرين كلمةً يسأل عنها طفل: خرج منها خمسٌ بلا تعريف
# أصلاً، وثلاثٌ بتعريفٍ لا يعني شيئاً. وهذه الأربعة تُصلح سبعاً منها.

VARIANTS: dict[str, str] = {
    # ١) جمعٌ يفتتح الصدر وعنوانُ المقالة مفرد — فتسقط المطابقة وحدها
    "بركان": "البَراكِين هي تشققاتٌ في قشرة الكواكب، مثل الأرض، وتسمح بخروج الحمم.",
    # ٢) ظرفُ مكانٍ محمولاً: «فوق» لا تقول ما هو
    "أخطبوطيات الشكل": (
        "أخطبوطيات الشكل هي فوق رتبة من الرخويات تتبع تحت طائفة الغمديات من الرأسقدميات."
    ),
    # ٣) كنيةٌ مرادفةٌ في كلمتين: «أبو دقيق»
    "فراشة": "الفراشة أو أبو دقيق حشرة من رتبة ليبيدوبترا، وتنتمي إلى فوق عائلة بابيلونوديا.",
    # ٤) أجوفُ يطلب مضافاً إليه بعد «من»، وبينهما صفة
    "ديناصور": (
        "الديناصورات أو الدَناصِير ومفردها ديناصور هي مجموعة متنوعة من الحيوانات البائدة."
    ),
}


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("بركان", "تشققات"),
        ("أخطبوطيات الشكل", "الرخويات"),
        ("فراشة", "حشرة"),
        ("ديناصور", "الحيوانات"),
    ],
)
def test_وأربعةُ_أعطابٍ_قِيست_فأُصلحت(title: str, expected: str) -> None:
    found = lead_definition(title, VARIANTS[title])
    assert found is not None, f"لم يستخرج تعريف «{title}»"
    assert found.object == normalize_arabic(expected), f"{title}: {found.object} لا {expected}"


#: صدرُ مقالة «طائر» كما هو: اعتراضٌ بين العنوان وأداة ربطه، وفعلٌ في أوّله.
TAIR = (
    "الطَّائِرُ أو الطَّيْرُ، وتُجمع على طُيُورٌ أو أَطيَارٌ، هي مجموعةٌ من الفقاريَّات "
    "داخليَّة الحرارة."
)


def _is_verb(word: str) -> bool:
    return Syntax().classify(word).pos == "فعل"


def test_والفعلُ_لا_يقوم_محمولاً_حين_يُسأل_النحو() -> None:
    """قِيس على مقالة «طائر»: كان يقف على «وتُجمع» — فعلاً — والتعريفُ بعد الاعتراض.

    ومن نادى الدالّة بلا نحوٍ يبقى على ما كان: طبقةُ النصّ لا تفرّق الفعل من
    الاسم، ولا تُكتب فيها قائمةُ أفعالٍ ثانية.
    """
    blind = lead_definition("طائر", TAIR)
    assert blind is not None and blind.object == "وتجمع", "بلا نحوٍ: حروفٌ لا أقسام"

    seeing = lead_definition("طائر", TAIR, is_verb=_is_verb)
    assert seeing is not None
    assert seeing.object == normalize_arabic("الفقاريات"), f"خرج: {seeing.object}"


def test_وصورةُ_العنوان_لا_تُقبَل_بلا_أداةِ_ربط() -> None:
    """الحارسُ الذي يمنع الجمعَ أن يفتح باباً لكل صدرٍ لا يفتتحه عنوانُه.

    فـ«البراكين **هي** تشققات» تعريفٌ، و«البراكين تنفجر في الصيف» خبرٌ عنها.
    """
    assert lead_definition("بركان", "البراكين تنفجر في فصل الصيف كثيراً.") is None
    # ولا يلتقي هيكلان مختلفان: مقالةُ الشمس جواباً عن «زقفوط» لا تعريفَ فيها
    assert lead_definition("زقفوط", "الشموس هي نجوم مركزية للمجموعات.") is None


def test_ولا_يخرج_تعريفاً_موضوعُه_محمولُه() -> None:
    """«القمر هو القمر الطبيعي الوحيد» ليست تعريفاً، ولا شيءَ خيرٌ من ركام."""
    found = lead_definition("القمر", LEADS["القمر"])
    assert found is None or found.object != "القمر"


def test_ولا_محمولاً_أجوفَ_يطلب_طرفاً_ثانياً() -> None:
    """«الذرة هي أصغر جزء من العنصر» — أصغرُ ماذا؟ فيُتخطّى الأجوف إلى ما يقوم."""
    found = lead_definition("ذرة", LEADS["ذرة"])
    assert found is not None
    assert found.object not in ("أصغر", "اصغر", "جزء")


def test_وما_لا_يفتتح_صدرُه_بعنوانه_لا_تعريفَ_فيه() -> None:
    assert lead_definition("زقفوط", "الشمس هي النجم المركزي للمجموعة الشمسية.") is None
    assert lead_definition("", LEADS["الشمس"]) is None
    assert lead_definition("الشمس", "") is None


def test_وما_يجده_البحث_يُوزَن_قبل_أن_يُقرأ() -> None:
    """البحثُ يجيب دائماً، وليس كلُّ جوابٍ جواباً عمّا سُئل.

    وقِيس على كلمة قالها الأب: ليس عند الموسوعة مقالةٌ اسمها «وقت»، فأقربُ ما
    عندها «معطيات الوقت الفعلي» — وصدرُها «هي معلومات تُعرض فور جمعها». فخرج
    للأب: «الوقت ← معلومات». والصدقُ أن يُقال «ما لقيت».
    """
    assert not fits_search("الوقت", "معطيات الوقت الفعلي")
    assert not fits_search("الزقفوط", "زقاق المدق")

    # وصدرُ العنوان إن كان هو المسؤول عنه، أو صورةً منه، فهو جوابُه
    assert fits_search("قطه", "قط"), "«قطه» ← «قط»: التاء المربوطة لا تفرّق"
    assert fits_search("الاخطبوط", "أخطبوطيات الشكل"), "صورةٌ من الاسم"
    assert fits_search("التفاحة", "تفاحة")

    # والكلمتان وصفٌ لا اسم: لا مقالةَ اسمُها «أكبر كوكب»، والبحثُ وحده يفكّه
    assert fits_search("اكبر كوكب", "المشتري")


def test_والنكرةُ_تُجرَّب_قبل_أن_يُسأل_البحث() -> None:
    """الأب يكتب «التفاحة»، وعناوينُ الموسوعة نكرة. وبحثُها يُخرج مسلسلاً."""
    assert _candidates("التفاحة") == ["التفاحة", "تفاحة"]
    assert _candidates("قط") == ["قط"]


def test_وعبارةٌ_من_كلمتين_تُسوَّى_معاً_لا_أولاهما_فقط() -> None:
    """«الذكاء الاصطناعي» ← «ذكاء اصطناعي»، لا «ذكاء الاصطناعي» وحدها."""
    assert _candidates("الذكاء الاصطناعي") == [
        "الذكاء الاصطناعي",
        "ذكاء الاصطناعي",
        "ذكاء اصطناعي",
    ]
    # كلمةٌ واحدة: لا صورة ثالثة، والسلوك القديم يبقى كما هو
    assert _candidates("التفاحة") == ["التفاحة", "تفاحة"]


# ————— من التعريف إلى حقيقةٍ تُحفَظ —————


async def test_التعريف_يصير_حقيقةً_بمفتاح_المعرفة_نفسه() -> None:
    """«الشمس» تُخزَّن «شمس». ومفتاحٌ يخالفه يُخرج حقيقتين عن شيءٍ واحد."""
    zubair = await newborn(0x5EED, heritage=True)
    deps = ReadDeps(lexicon=zubair.lexicon, syntax=zubair.syntax, parietal=zubair.parietal)
    fact = definition_fact("الشمس", "النجم", "الشمس هي النجم المركزي", deps)
    assert fact is not None
    assert fact.subject == "شمس", f"مفتاحٌ يخالف مفتاح التعليم: {fact.subject}"
    assert fact.object == "نجم"


async def test_وما_خالف_ما_يعرفه_يجيء_مطفأً() -> None:
    """القيدُ الثاني في القراءة يسري على التعريف كما يسري على المتن."""
    zubair = await newborn(0x5EED, heritage=True)
    deps = ReadDeps(lexicon=zubair.lexicon, syntax=zubair.syntax, parietal=zubair.parietal)
    zubair.parietal.learn_fact("زقفوط", "حيوان", CLOCK, "الأب", "جنس")
    fact = definition_fact("الزقفوط", "معدن", "الزقفوط هو معدن لامع", deps)
    assert fact is not None
    assert fact.state == "مخالف"
    assert not fact.accepted, "لا يُدمَج ما يخالف الأب صامتاً"
    assert fact.known == "حيوان" and fact.known_from == "الأب"


async def test_وموضوعٌ_من_كلمتين_يُردّ_ولا_تُختار_إحداهما() -> None:
    zubair = await newborn(0x5EED)
    deps = ReadDeps(lexicon=zubair.lexicon, syntax=zubair.syntax, parietal=zubair.parietal)
    assert definition_fact("اللغة العربية", "لغات", "اللغة العربية هي أكثر اللغات", deps) is None


# ————— المكتبة: ما قرأه يبقى عنده —————


def _article(topic: str, *, title: str = "", text: str = "نصٌّ يكفي", facts: int = 0) -> Article:
    return Article(
        topic=topic,
        title=title or topic,
        source=f"ويكيبيديا: {title or topic}",
        text=text,
        facts=facts,
        at=CLOCK,
    )


def test_المكتبة_تسترجع_بلفظ_الأب_وبعنوان_الموسوعة_معاً() -> None:
    library = Library()
    library.remember(_article("القطة", title="قط"))
    assert library.recall("القطة") is not None
    assert library.recall("قط") is not None, "وعنوانُ الموسوعة مفتاحٌ كذلك"
    assert library.recall("الزقفوط") is None


def test_ولا_تُكرّر_الموضوع_بل_تُبدل_به() -> None:
    library = Library()
    library.remember(_article("الشمس", text="قديم"))
    library.remember(_article("الشمس", text="جديد"))
    assert library.count == 1
    found = library.recall("الشمس")
    assert found is not None and found.text == "جديد"


def test_وتنسى_أقدمَها_عند_الحدّ() -> None:
    """الدماغُ ملفٌّ واحد على جوال: مكتبةٌ بلا سقف تُثقله."""
    library = Library()
    for i in range(CAPACITY + 5):
        library.remember(_article(f"موضوع{i}"))
    assert library.count == CAPACITY
    assert library.recall("موضوع0") is None, "الأقدمُ نُسي"
    assert library.recall(f"موضوع{CAPACITY + 4}") is not None


def test_ويُقصّ_النصُّ_الطويل() -> None:
    library = Library()
    library.remember(_article("طويل", text="ك" * (MAX_TEXT_CHARS * 3)))
    found = library.recall("طويل")
    assert found is not None and len(found.text) == MAX_TEXT_CHARS


def test_وتُحفَظ_وتُستعاد_ولا_تسقط_بحالٍ_لا_تُقرأ() -> None:
    library = Library()
    library.remember(_article("الشمس", title="الشمس", facts=3))
    restored = Library()
    restored.load(library.save())
    assert restored.count == 1
    found = restored.recall("الشمس")
    assert found is not None and found.facts == 3

    intact = Library()
    intact.remember(_article("الشمس"))
    for broken in (None, {}, {"articles": "لا"}, {"articles": [{"topic": "بلا نصّ"}]}):
        intact.load(broken)
    assert intact.count <= 1, "حالٌ تالفة تُترك، ولا تُسقط الجلسة"


def test_ومفتاحُ_الاسترجاع_يُسوّي_أداة_التعريف() -> None:
    assert key_of("القطة") == key_of("قطة")
    assert key_of("") == ""


def test_ومفتاحٌ_من_كلمتين_يُسوّي_أداتيهما_معاً() -> None:
    """«الذكاء الاصطناعي» و«ذكاء اصطناعي» مفهومٌ واحد، لا مفتاحان مختلفان."""
    assert key_of("الذكاء الاصطناعي") == key_of("ذكاء اصطناعي") == "ذكاء اصطناعي"
    # كلمةٌ واحدة: لا تغيير على السلوك القديم
    assert key_of("القطة") == key_of("قطة")


async def test_والنسيان_يمحو_المقالة_ويُبقي_ما_تُعلّم_منها() -> None:
    zubair = await newborn(0x5EED)
    zubair.parietal.learn_fact("قط", "حيوان", CLOCK, READ_SOURCE, "جنس")
    await zubair.shelve(_article("القطة", title="قط", facts=1))
    assert zubair.library.forget("القطة")
    assert zubair.library.count == 0
    assert zubair.parietal.lookup("قط") is not None, "ما دخل معرفتَه لا يخرج بنسيان مقالة"


# ————— الحلقة كاملةً: يبحث، فيحفظ، فيُغلَق، فيسترجع —————


async def test_المكتبة_تبقى_بعد_إغلاق_التطبيق() -> None:
    store = MemoryStorage()
    zubair = await newborn(0x5EED, storage=store)
    await zubair.shelve(_article("الشمس", text="الشمس هي النجم المركزي للمجموعة الشمسية."))

    again = await Zubair.create(storage=store, seed=0x5EED)
    assert again.library.count == 1
    found = again.library.recall("الشمس")
    assert found is not None and "النجم" in found.text


async def test_ودماغٌ_حُفظ_قبل_المكتبة_يُقرأ_ولا_يسقط() -> None:
    """نسخةُ الأب المحفوظة ليس فيها مفتاحُ المكتبة أصلاً."""
    zubair = await newborn(0x5EED, heritage=True)
    state = zubair._snapshot()
    del state["lobes"]["library"]
    fresh = await newborn(0xBEEF)
    assert fresh._restore(state), "تُقرأ النسخة القديمة"
    assert fresh.library.count == 0


async def test_وإن_سقطت_الشبكة_قرأ_من_مكتبته(monkeypatch: pytest.MonkeyPatch) -> None:
    """جوالٌ في مصعد: ما جُلب مرّةً لا يُجلَب ثانيةً."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.shelve(_article("الشمس", text=LEADS["الشمس"]))

    async def down(topic: str) -> WebResult:
        return WebResult("", f"ويكيبيديا: {topic}", "تعذّر الوصول", offline=True)

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", down)
    report: WebReport = await zubair.web_search("الشمس")
    assert report.from_library, "قرأ من مكتبته"
    assert report.warning is None
    assert "مكتبته" in report.source, "ويُقال للأب من أين جاءت"
    assert report.report.understood, "وفهم منها كما فهم أوّل مرّة"


async def test_وما_لم_يقرأه_لا_يختلقه_بلا_شبكة(monkeypatch: pytest.MonkeyPatch) -> None:
    zubair = await newborn(0x5EED)

    async def down(topic: str) -> WebResult:
        return WebResult("", f"ويكيبيديا: {topic}", "تعذّر الوصول", offline=True)

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", down)
    report = await zubair.web_search("الزقفوط")
    assert not report.report.understood
    assert report.warning == "تعذّر الوصول"


async def test_والتعريف_يتقدّم_ما_استُخرج_من_المتن(monkeypatch: pytest.MonkeyPatch) -> None:
    """هو أنفعُ ما في المقالة: موضوعُه عنوانُها، وهو الذي يُسأل عنه بعدُ."""
    zubair = await newborn(0x5EED, heritage=True)

    async def article(topic: str) -> WebResult:
        text = "الزقفوط هو معدن لامع. ويعيش الناس قربه. الدرنبوش حجر صلب."
        return WebResult(
            text,
            "ويكيبيديا: زقفوط",
            None,
            title="زقفوط",
            definition=Definition("زقفوط", "معدن", "الزقفوط هو معدن لامع"),
        )

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", article)
    report = await zubair.web_search("الزقفوط")
    first = report.report.understood[0]
    assert (first.subject, first.object) == ("زقفوط", "معدن")
    assert report.text and report.title == "زقفوط", "ونصُّها معه ليدخل المكتبة"


async def test_وتعريفُ_الصدر_يُسقِط_ما_خالفه_من_المتن(monkeypatch: pytest.MonkeyPatch) -> None:
    """كان المتنُ يُسقط الصدر لأنه سبقه في القائمة، وهو أضعفُ منه بالبناء.

    وقِيس على مقالة «زرافة» الحقيقية: «الزرافة هي **جنس** من الثدييات» — قارئُه
    العاديّ يأخذ «جنس» (وهو جنسُ التصنيف لا جنسُ الشيء، لا يعني للأب شيئاً)،
    ومستخرِجُ الصدر يتخطّى الأجوف فيبلغ «الثدييات». وهذه صورتُها بكلمةٍ مصنوعة.

    والتعريفُ هنا يُستخرَج في الدماغ لا في `fetch_topic`: نحوُه يعرف الفعل من
    الاسم وطبقةُ النصّ لا تعرفه — فما يجيء في `WebResult.definition` لا يُؤخذ.
    """
    zubair = await newborn(0x5EED, heritage=True)

    async def article(topic: str) -> WebResult:
        return WebResult(
            "الزقفوط هو نوع من المعادن الثمينة.",
            "ويكيبيديا: زقفوط",
            None,
            title="زقفوط",
        )

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", article)
    report = await zubair.web_search("الزقفوط")
    about = [(f.subject, f.object) for f in report.report.understood if f.subject == "زقفوط"]
    assert about == [("زقفوط", "معادن")], f"ما بقي عن الزقفوط: {about}"


async def test_وما_حُفظ_من_المقالة_يُسترجَع_بالسؤال(monkeypatch: pytest.MonkeyPatch) -> None:
    """آخرُ الحلقة وأصدقُها: يُسأل بعد الحفظ فيجيب — و«بظنّي» لأنه قرأه لا سمعه."""
    zubair = await newborn(0x5EED, heritage=True)

    async def article(topic: str) -> WebResult:
        return WebResult(
            "الزقفوط هو معدن لامع.",
            "ويكيبيديا: زقفوط",
            None,
            title="زقفوط",
            definition=Definition("زقفوط", "معدن", "الزقفوط هو معدن لامع"),
        )

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", article)
    report = await zubair.web_search("الزقفوط")
    learned, _ = await zubair.absorb(report.report.understood)
    assert learned >= 1

    out = await zubair.hear("شو الزقفوط؟")
    assert "معدن" in out.text, f"ما استرجعه: {out.text}"
    assert out.rank == "راجح", "قرأه ولم يسمعه، فلا يبلغ اليقين"
