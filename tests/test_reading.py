"""————— اختبار القراءة: مصدرٌ ثالث لا مصدرٌ مساوٍ —————

وأخطر ما في هذه الميزة ليس تقنياً. كلُّ ما بُني في المراجعة يقوم على أن مصدر
المعرفة **محكوم**: الرتبة تسأل «هل نُوزعت؟»، والسجلّ يجمع حكم الحَكَم بحكم
الأب. والكتاب لا يُصحَّح — صفحةٌ واحدة تُدخل مئة حقيقةٍ بلا معلّم.

فهذه الاختبارات تحرس القيود الخمسة التي تجعل القراءة نافعةً لا مُفسِدة.
"""

from __future__ import annotations

import re
from dataclasses import replace

from conftest import newborn

from zubair.brain.core.reading import READ_SOURCE, split_sentences
from zubair.brain.core.review import Claim, rank_of
from zubair.brain.core.types import Fact

CLOCK = 1_700_000_000_000

#: صفحةٌ فيها ما يُفهَم وما لا يُفهَم — كما تجيء الصفحات فعلاً.
PAGE = """
النمر حيوان مفترس. يعيش النمر في الغابات.
الزرافة حيوان طويل الرقبة، وتأكل أوراق الشجر.
الحوت أكبر كائن في البحر. وهو يتنفّس الهواء.
كان يا ما كان، في قديم الزمان، أرنبٌ صغير يسكن قرب النهر.
الحديد معدن صلب. النحاس معدن كذلك.
"""

#: وصفحةٌ عمّا **لا يعرفه**. فالأساسُ الفصيح (2026-09-24) يعرف النمرَ والزرافةَ والحديدَ والنحاس، وقراءةُ ما يعرفه تأكيدٌ
#: لا حفظ: مصدرٌ أضعف يوافق لا يأخذ الحقيقةَ ممّن هو أقوى (`parietal._strength`، مراجعةُ 2026-09-23 البند الرابع). وكانت
#: اختباراتُ الحفظ هنا تمرّ بالعيب نفسه حين صار الأساسُ يعرف صفحتها: القراءةُ كانت تكتب «المقروء» فوق «الميراث».
NEW_PAGE = """
الخبنتر حيوان مفترس. يعيش الخبنتر في الغابات.
الطرطوش حيوان طويل الرقبة، ويأكل أوراق الشجر.
كان يا ما كان، في قديم الزمان، أرنبٌ صغير يسكن قرب النهر.
الزقفور معدن صلب. الكرفنطس معدن كذلك.
"""

HEDGE = re.compile("أتوقّع|بظنّي|أظنّ")


# ————— فصل الجمل —————


def test_يفصل_الجمل_بعلامات_الوقف_العربية_وبالسطر_الجديد() -> None:
    parts = split_sentences("القطة حيوان. الكلب حيوان؟ الفيل ضخم!\nالنمر مفترس")
    assert len(parts) == 4
    assert parts[0] == "القطة حيوان"


def test_ويُهمل_ما_هو_أطول_من_أن_يكون_جملة() -> None:
    long = " ".join(f"كلمة{i}" for i in range(30))
    assert split_sentences(long) == []


# ————— القيد الأول: لا يتعلّم إلا ما يفهمه نحوُه —————


async def test_لا_يستخرج_من_السرد_إلا_الجملة_التعريفية() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    report = zubair.study(PAGE)
    pairs = [f"{f.subject}←{f.object}" for f in report.understood]

    # ما يجب أن يخرج
    assert "نمر←حيوان" in pairs, f"لم يستخرج «النمر حيوان»: {'، '.join(pairs)}"
    assert "حديد←معدن" in pairs

    # وما لا يجوز أن يخرج — وكلُّه خرج قبل تشديد الشرط، فسقطت الميزة بأربعةٍ
    # من ستّة «مفهومة» ركاماً
    for junk in ("يعيش←نمر", "وهو←يتنفس", "قديم←زمان", "حوت←اكبر"):
        assert junk not in pairs, f"ركامٌ خرج معرفةً: {junk}"


async def test_والرقمُ_يُقال_بصدق_ولو_كان_قليلاً() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    report = zubair.study(PAGE)
    # أُهملَ أكثرُ ممّا فُهم، وهذه هي الحقيقة: نحوُه يفكّ التعريف لا السرد.
    # ورقمٌ يُجمّل هنا يجعل الأب يظنّ أن صفحةً تعطي مئة حقيقة.
    assert report.skipped > len(report.understood), (
        f"فهم {len(report.understood)} وأهمل {report.skipped} — الرقم يبدو مُجمَّلاً"
    )
    assert report.sentences == len(report.understood) + report.skipped


async def test_ولا_يحفظ_حرفاً_قبل_الإذن() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    before = zubair.metrics.facts
    zubair.study(PAGE)
    assert zubair.metrics.facts == before, "حفظ من القراءة بلا إذن"


# ————— القيد الثاني: ما يخالف الأب يُعرَض محذَّراً —————


async def test_ما_يخالف_ما_علّمه_أبوه_يجيء_مطفأً_لا_مدموجاً() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("النمر أليف", CLOCK)
    # و«الحديد معدن» صارت في الأساس الفصيح (2026-09-24) فتجيء «مؤكِّدة» — فالجديدُ هنا ما لا يعرفه
    report = zubair.study("النمر مفترس. الياقوت حجر.")

    clash = next((f for f in report.understood if f.subject == "نمر"), None)
    assert clash is not None, "لم يلتقط المخالفة أصلاً"
    assert clash.state == "مخالف"
    assert clash.accepted is False, "المخالف قُبل تلقائياً — والكتاب لا يُرجَّح على الأب"
    assert clash.known_from == "أبوه"

    novel = next((f for f in report.understood if f.subject == "ياقوت"), None)
    assert novel is not None
    assert novel.state == "جديد"
    assert novel.accepted is True


async def test_وما_لم_يُجَز_لا_يُحفَظ_ولو_مرّ_في_القراءة() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("النمر أليف", CLOCK)
    report = zubair.study("النمر مفترس.")
    await zubair.absorb(report.understood, encountered=True)
    out = await zubair.hear("كيف النمر؟", CLOCK + 90_000)
    assert "أليف" in out.text, f"الكتابُ غلب الأب: «{out.text}»"


# ————— القيد الثالث: سقفُ الرتبة —————


def test_المقروء_لا_يبلغ_اليقين_مهما_لم_يُنازَع() -> None:
    fact = Fact(
        subject="حديد",
        object="معدن",
        confidence=1,
        taught_by=READ_SOURCE,
        last_seen_tick=1,
    )
    base = Claim(fact=fact, generalized=False, dispute="لا نزاع", seen=False, read=False)
    assert rank_of(base) == "يقين"
    assert rank_of(replace(base, read=True)) == "راجح", (
        "المقروء بلغ اليقين — والكتاب لا يسمع الجواب فيصحّحه"
    )


async def test_ويقولها_بظنّي_حتى_يؤكّدها_أبوه_بلسانه() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    # موضوعٌ لا يعرفه: «الحديد معدن» في أساسه، فقراءتُها تأكيدٌ يبقى «يقيناً» بميراثه (انظر `NEW_PAGE`)
    report = zubair.study("الخبنتر معدن.")
    await zubair.absorb(report.understood, encountered=True)

    read = await zubair.hear("شو الخبنتر؟", CLOCK)
    assert "معدن" in read.text
    assert read.rank == "راجح"
    assert HEDGE.search(read.text), f"جزم بما قرأه: «{read.text}»"

    # فإذا قالها أبوه صارت كلامَ أبيه وبلغت اليقين
    await zubair.hear("الخبنتر معدن", CLOCK + 90_000)
    told = await zubair.hear("شو الخبنتر؟", CLOCK + 135_000)
    assert told.rank == "يقين"
    assert not HEDGE.search(told.text), f"بقي متحفّظاً بعد تأكيدك: «{told.text}»"


# ————— القيد الرابع: الأرقام تفصل المصادر الثلاثة —————


async def test_ما_قرأه_لا_يُحسب_فيما_علّمتَه() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("الزقفوط نبات", CLOCK)
    taught_before = zubair.metrics.facts_from_father

    report = zubair.study(NEW_PAGE)
    learned, _words = await zubair.absorb(report.understood, encountered=True)
    m = zubair.metrics

    assert learned > 0, "لم يحفظ شيئاً من الصفحة"
    assert m.facts_read == learned
    assert m.facts_from_father == taught_before, "حُسب المقروء على أنه من تعليمك"
    assert m.facts == m.facts_inherited + m.facts_from_father + m.facts_read


async def test_وكلمةُ_الأب_تعلو_المقروء_من_أول_مرّة() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    report = zubair.study("الحديد معدن.")
    await zubair.absorb(report.understood, encountered=True)
    # والمخالفة تكون في الخزانة نفسها: «الحديد سائل» صفةٌ لا تنازع جنساً.
    await zubair.hear("الحديد نبات", CLOCK)
    out = await zubair.hear("شو الحديد؟", CLOCK + 90_000)
    # لا ينازعه ثماني مرات قبل أن يصدّقه: قولُ الأب فصلٌ في الأولى
    assert "نبات" in out.text, f"عاند ما قرأه في وجه أبيه: «{out.text}»"
    assert not HEDGE.search(out.text), f"بقي متحفّظاً وقد قالها أبوه: «{out.text}»"


# ————— القيد الخامس: القراءة لا تُنمّي مفرداته بما لم يفهمه —————


async def test_لا_تقفز_مفرداته_بما_مرّ_عليه_بصرُه() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    before = zubair.metrics.vocab
    zubair.study(NEW_PAGE)
    assert zubair.metrics.vocab == before, "نمت مفرداته بالقراءة وحدها"

    report = zubair.study(NEW_PAGE)
    learned, words = await zubair.absorb(report.understood, encountered=True)
    # وتنمو بما فُهم وأُجيز وحده — بعددٍ لا يتجاوز طرفَي كل حقيقة
    assert 0 < words <= learned * 2, f"زادت {words} كلمة بـ{learned} حقيقة"


# ————— القيد السادس: ما ليس جملةً لا يُستخرَج منه علم —————
#
# وهذا القيد كُتب بعد أن رآه الأب على شاشته: عُرضت عليه من مقالة «أسد» ثلاثُ
# حقائق مُشعَلةٍ للحفظ، اثنتان منها ركام — «شرق ← أوسط» من «الشرق الأوسط»
# مقطوعةً عند فاصلة، و«كثير ← أنحاء» من «الكثير من أنحاء أوراسيا».
#
# وقِيس على ثماني مقالات قبل الإصلاح وبعده: ١٨ حقيقةً صارت ١٢، والستُّ
# الذاهبات ركامٌ كلُّها، ولم تسقط حقيقةٌ صحيحةٌ واحدة.


async def test_مركّبٌ_وصفيّ_ليس_إسناداً_فلا_يصير_حقيقة() -> None:
    """«الشرق الأوسط» نعتٌ لا جملة: خبرُ الجملة الاسمية نكرة، والنعتُ يتبع."""
    zubair = await newborn(0x0A11, heritage=True)
    facts = zubair.study("الشرق الأوسط").understood
    assert not facts, f"استخرج من مركّبٍ وصفيّ: {[(f.subject, f.object) for f in facts]}"

    facts = zubair.study("أمّا الحالة الصلبة فتتشكّل عند نقطة التجمّد").understood
    assert not any(f.subject == "حاله" for f in facts), "«الحالة الصلبة» نعتٌ لا إسناد"


async def test_وضميرُ_الفصل_يُبقي_الإسناد_بين_معرفتين() -> None:
    """ولولا استثناؤه لسقط أصحُّ ما يُستخرَج: «الشمس هي النجم المركزي»."""
    zubair = await newborn(0x0A12, heritage=True)
    facts = zubair.study("الشمس هي النجم المركزي للمجموعة الشمسية").understood
    assert any(f.subject == "شمس" and f.object == "نجم" for f in facts), (
        f"سقط إسنادٌ صحيحٌ طرفاه معرفتان: {[(f.subject, f.object) for f in facts]}"
    )


async def test_والكمّيةُ_لا_تصلح_موضوعاً_كما_لا_تصلح_محمولاً() -> None:
    """«الكثير» تطلب تمييزاً — والفحص كان على المحمول وحده، فمرّت موضوعاً."""
    zubair = await newborn(0x0A13, heritage=True)
    facts = zubair.study("الكثير من أنحاء أوراسيا من أوروبا الغربية").understood
    assert not any(f.subject == "كثير" for f in facts), (
        f"صارت الكمّيةُ موضوعاً: {[(f.subject, f.object) for f in facts]}"
    )
    # والمحمولُ يبقى محروساً كما كان
    assert not any(f.object == "اكبر" for f in zubair.study("الحوت أكبر").understood)


async def test_ولا_يُهدَم_الإسنادُ_الصحيح_بهذه_الحُرّاس() -> None:
    """حارسٌ يقتل الصحيح مع الركام ليس حارساً."""
    zubair = await newborn(0x0A14, heritage=True)
    for sentence, subject, obj in (
        ("الأسد حيوان", "اسد", "حيوان"),
        ("النمر حيوان مفترس", "نمر", "حيوان"),
        ("التفاحة حمراء", "تفاحه", "حمراء"),
        ("الحديد معدن صلب", "حديد", "معدن"),
    ):
        facts = zubair.study(sentence).understood
        assert any(f.subject == subject and f.object == obj for f in facts), (
            f"سقطت: «{sentence}» — {[(f.subject, f.object) for f in facts]}"
        )


async def test_والصمتُ_عند_محمولٍ_ملتبس_خيرٌ_من_حقيقةٍ_خطأ() -> None:
    """«الأسد حيوان من الثدييات» تسكت الآن، وكانت تُخرج «أسد ← ثدييات».

    والرابطُ يختار «الثدييات» ولا يختار «حيوان» وهو المحمول الحقيقي — وذاك
    عطبٌ في الربط لا في هذه الحُرّاس، وهو قائمٌ من قبلها. والذي تغيّر أنها
    كانت تُخرج به حقيقةً خطأً، فصارت تسكت. والصمتُ أصدق.

    وصدرُ المقالة لا يمرّ من هنا أصلاً: `definition_fact` يأخذ موضوعَه من
    عنوانها، فيُخرج «أسد ← حيوان» صحيحةً — وهي التي تُعرَض على الأب فعلاً.
    """
    zubair = await newborn(0x0A15, heritage=True)
    facts = zubair.study("الأسد حيوان من الثدييات").understood
    assert not any(f.object == "ثدييات" for f in facts), "حقيقةٌ خطأٌ عادت"


# ————— القيد السابع: تتمّةٌ ليست جملة، ورابطٌ ليس محمولاً —————
#
# وهاتان آخرُ ما بقي من ركام القياس على ثماني مقالات: ١٨ حقيقةً صارت ١٢ بحارسَي
# الإسناد والطرفين، ثم صارت **٨** بهذين — وكلُّ الثمانية صحيحة، تعريفٌ واحدٌ
# نظيفٌ لكل مقالة.


async def test_جملةٌ_تبدأ_بواو_العطف_تتمّةٌ_فلا_تُقرأ() -> None:
    """والواوُ تلتصق فتُفسد المفتاح: «ونيوترونات» شيءٌ غير «نيوترونات»."""
    zubair = await newborn(0x0A16, heritage=True)
    for sentence in (
        "وخاصة زراعة القطن الضرورية لمعامل النسيج",
        "وتتكون النواة من بروتونات موجبة الشحنة",
        "ونيوترونات متعادلة",
    ):
        facts = zubair.study(sentence).understood
        assert not facts, f"«{sentence}» → {[(f.subject, f.object) for f in facts]}"
        assert not any(f.subject.startswith("و") for f in facts), "مفتاحٌ ملوَّثٌ بالواو"


async def test_والواوُ_العارية_لا_تُقَصّ_من_أوّل_الكلمة() -> None:
    """ولهذا تُترَك الجملةُ كلُّها بدل أن تُقَصّ واوُها.

    قصُّ واوٍ عاريةٍ عامّاً يُفسد ما هي من أصله: «وردة» تصير «ردة»، و«وزير»
    يصير «زير». و«وال» وحدها مقصوصةٌ لأنها لا تلتبس بأصل كلمة.
    """
    from zubair.brain.lobes.syntax import ARTICLES

    assert "و" not in ARTICLES, "واوٌ عاريةٌ تُقصّ فتُفسد «وردة»"
    assert "وال" in ARTICLES, "و+ال تُقصّان معاً ولا تلتبسان"

    # وأثرُ ذلك في الإدراك: الواو تبقى في الكلمة، فيبقى المفتاح ملوَّثاً لولا
    # أن الجملة تُترَك أصلاً.
    zubair = await newborn(0x0A18, heritage=True)
    percept = zubair.lexicon.perceive("ونيوترونات متعادلة", False)
    first = zubair.syntax.parse(percept).words[0]
    assert first.stem.startswith("و"), "لو قُصّت لما احتجنا إلى ترك الجملة"


async def test_رابطُ_الكينونة_ليس_محمولاً() -> None:
    """«بعض الجبال تكون قمماً» — الخبرُ «قمماً»، و«تكون» رابطٌ يطلب خبراً."""
    zubair = await newborn(0x0A17, heritage=True)
    facts = zubair.study("بعض الجبال تكون قممًا معزولة").understood
    assert not any(f.object == "تكون" for f in facts), (
        f"صار الرابطُ محمولاً: {[(f.subject, f.object) for f in facts]}"
    )
