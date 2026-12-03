"""————— ما يُكتب باسم الأب: لا يُختلَق، ولا يُحيا ما رفضه —————

زحفٌ على الكود كلِّه (2026-09-23) وجد ثلاثة عشر مسلكاً يكتب في معرفة زبير **بلسان أبيه** ما لم يقله، أو يُحيي
ما رفضه، أو يُضيّع ما علّمه — وكلُّها أُعيد إنتاجها على ثلاث بذور بمسار التطبيق نفسه قبل أن تُصلَح. وهذا الملف
يُجري كلَّ واحدٍ منها كما يجري كلامُ الأب في التطبيق: `judge_from_reply` أولاً (أحكمٌ هي؟) ثم `hear`. وكلُّ اختبارٍ
فيه سقط على الشيفرة قبل الإصلاح.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.verdict import read_verdict
from zubair.brain.lobes.parietal import INITIAL_CONFIDENCE, Parietal, fact_key
from zubair.brain.lobes.syntax import FATHER_NAME_KEY

SEEDS = (0x7, 0xABC123, 0x1379)
T0 = 1_000_000


async def talk(z: Zubair, *lines: str) -> list[str]:
    """كلامُ الأب كما يمرّ في التطبيق: حكمٌ إن قُرئ حكماً، وإلا نبضة."""
    said: list[str] = []
    for i, line in enumerate(lines):
        judged = await z.judge_from_reply(line)
        if judged is not None:
            said.append(f"[{judged[0]}]")
            continue
        said.append((await z.hear(line, at=T0 + 1000 * (i + 1))).text)
    return said


def pairs(z: Zubair) -> set[tuple[str, str]]:
    return {(f.subject, f.object) for f in z.facts}


# ————— ١. النوم لا يُحيي ما رفضه الأب —————


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize(
    "rejection",
    [("الخبنتر ليس نبات",), ("شو الخبنتر؟", "خطأ")],
    ids=["نفيٌ-صريح", "خطأ-بعد-الجواب"],
)
async def test_النومُ_لا_يُحيي_حقيقةً_رفضها_الأب(seed: int, rejection: tuple[str, ...]) -> None:
    """كانت تهوي إلى ٠٫٢٤ ثم يرفعها النومُ إلى ٠٫٥١ فيُجيب «الخبنتر نبات» **بيقين**: التذكّرُ كان يُثبّت
    ما هدمه الأب، لأن حكمَه يُلحَق بذكرى السؤال لا بذكرى الدرس، و`consolidate` لا يسأل عن النفي إلا لحقيقةٍ غائبة."""
    z = await newborn(seed, heritage=True)
    await talk(z, "الخبنتر نبات", *rejection)
    before = z.parietal.lookup("الخبنتر")
    assert before is not None and before.confidence < INITIAL_CONFIDENCE, "لم يقع الرفضُ أصلاً"
    await z.sleep()
    after = z.parietal.lookup("الخبنتر")
    assert after is None or after.confidence <= before.confidence, after
    (answer,) = await talk(z, "شو الخبنتر؟")
    assert "نبات" not in answer, answer


async def test_والنومُ_يُثبّتُ_ما_لم_يُرفَض() -> None:
    """الشاهدُ الموجب: التثبيتُ باقٍ لما علّمه الأبُ ولم يرفضه — وإلا كان الإصلاحُ إطفاءً للنوم."""
    z = await newborn(0x7, heritage=True)
    await talk(z, "الخبنتر نبات")
    await z.sleep()
    fact = z.parietal.lookup("الخبنتر")
    assert fact is not None and fact.confidence > INITIAL_CONFIDENCE


async def test_النومُ_لا_يُعيد_حقيقةً_أسقطها_إصرارُ_الأب() -> None:
    """تكذيبان يُسقطان الحقيقة (`CONTRADICT_FACTOR ** 2 < DOUBT_FLOOR`) — ولا يُسقطها إلا ذلك. فلا غائبَ يُستعاد
    من ذكرى درسها إلا ما أسقطه الأبُ نفسُه، وكان النومُ يُعيده بثقة ٠٫٦ منسوباً إليه."""
    z = await newborn(0x7, heritage=True)
    await talk(z, "الخبنتر نبات")
    z.parietal.contradict("الخبنتر", "نبات", "جنس")
    z.parietal.contradict("الخبنتر", "نبات", "جنس")
    assert z.parietal.lookup("الخبنتر") is None
    await z.sleep()
    assert z.parietal.lookup("الخبنتر") is None


# ————— ٢. مدحُ جوابٍ مركَّب لا يكتب لفظَه جنساً —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_مدحُ_جوابِ_التصديق_لا_يكتب_نعم_جنساً(seed: int) -> None:
    """«العصفور بيطير؟» ← «اي» ← «أحسنت» كانت تكتب `عصفور ← نعم` جنساً بلسان أبيه وتمحو «طائر»."""
    z = await newborn(seed, heritage=True)
    genus = z.parietal.lookup("العصفور")
    await talk(z, "العصفور بيطير؟", "أحسنت")
    assert z.parietal.lookup("العصفور") == genus
    (answer,) = await talk(z, "شو العصفور؟")
    assert "ما بعرف" not in answer and "نعم" not in answer, answer


@pytest.mark.parametrize("seed", SEEDS)
async def test_مدحُ_ملخّصِ_الجلسة_لا_يكتب_حقيقة(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "الخبنتر طعام")
    known = pairs(z)
    await talk(z, "شو تعلمت اليوم؟", "أحسنت")
    assert pairs(z) == known


# ————— ٣. النداءُ والتوكيد ليسا صواباً —————


@pytest.mark.parametrize(
    ("text", "correction"),
    [
        ("غلط يا بابا", None),
        ("غلط يا حبيبي", None),
        ("غلط بالمرة", None),
        ("غلط كتير", None),
        ("لا، أبداً", None),
        ("غلط يا زبير، القطة حيوان", "القطة حيوان"),
        ("لا يا بابا، القطة حيوان", "القطة حيوان"),
    ],
)
def test_النداءُ_والتوكيد_لا_يدخلان_الصواب(text: str, correction: str | None) -> None:
    reading = read_verdict(text)
    assert reading is not None and reading.verdict == "correct", text
    assert reading.correction == correction, reading


def test_مش_غلط_ليست_تخطئة() -> None:
    """«لا، مش غلط» تأكيدٌ لا تصحيح: كانت تهدم الحقيقة وتعرض على الأب «الصواب عندك «مش غلط»»."""
    for text in ("لا، مش غلط", "لا، ما غلطت", "لا مو غلط"):
        reading = read_verdict(text)
        assert reading is None or reading.verdict != "correct", (text, reading)


def test_الشدّةُ_لا_تقطّع_الصواب() -> None:
    reading = read_verdict("لا، الزقفوط طيّارة")
    assert reading is not None and reading.correction is not None
    assert len(reading.correction.split()) == 2, reading.correction


@pytest.mark.parametrize("seed", SEEDS)
async def test_غلط_يا_بابا_لا_تُعلّمه_أن_القطة_بابا(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "شو القطة؟", "غلط يا بابا")
    fact = z.parietal.lookup("القطة")
    assert fact is None or fact.object != "بابا", fact


# ————— ٤. «يا زبير» نداءٌ لا محمولٌ محذوف —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_النداءُ_بعد_درسٍ_ليس_صفةً_للموضوع(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "القطة حيوان", "يا زبير")
    (answer,) = await talk(z, "كيف القطة؟")
    assert "زبير" not in answer, answer
    assert all("زبير" not in o for s, o in pairs(z) if s == "قطه")


@pytest.mark.parametrize("seed", SEEDS)
async def test_اسمٌ_معرَّف_وحده_موضوعٌ_جديد_لا_محمول(seed: int) -> None:
    """«القطة حيوان» ثم «الكلب»: الخبرُ في الجملة الاسمية نكرة، والمعرَّفُ وحده موضوعٌ يُبتدأ به."""
    z = await newborn(seed, heritage=True)
    await talk(z, "القطة حيوان", "الكلب")
    record = z.parietal._records.get("قطه\x00جنس")
    assert record is not None and record.main.object == "حيوان"
    assert record.alt is None or record.alt.object != "كلب"


# ————— ٥. «ال» تُنزع مرّةً واحدة —————


@pytest.mark.parametrize(
    "word", ["الكالسيوم", "الوالدين", "البالونات", "الإلياذة", "القطة", "بالبيت", "والقطة", "كاليفورنيا"]
)
def test_المفتاحُ_نقطةٌ_ثابتة(word: str) -> None:
    """المفتاحُ يُمرَّر إلى `fact_key` ثانيةً في كل مكان (البحث، والنوم، والذكرى) — فمفتاحٌ يتغيّر بالمرور الثاني
    حقيقةٌ تُحفَظ ولا تُوجَد: «الكالسيوم معدن» حُفظت `سيوم` وبُحث عنها `كالسيوم`."""
    once = fact_key(word)
    assert fact_key(once) == once


@pytest.mark.parametrize("seed", SEEDS)
async def test_ما_عُلِّم_بـال_يُوجَد_بها(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    (_, answer) = await talk(z, "الكالسيوم معدن", "شو الكالسيوم؟")
    assert "معدن" in answer, answer


async def test_دماغٌ_حُفظ_بالمفتاح_القديم_يُقرأ_بالجديد() -> None:
    """مفتاحٌ قديمٌ نُزعت منه «ال» مرّةً (`كالسيوم`) يُستعاد بمفتاحه الثابت فيُوجَد — لا يضيع بتغيّر المفتاح."""
    parietal: Parietal = (await newborn(0x7)).parietal
    parietal.load(
        {"facts": [{"subject": "كالسيوم", "object": "معدن", "confidence": 0.6, "taught_by": "أبوه",
                    "last_seen_tick": 1.0, "alt_object": None, "alt_confidence": 0, "relation": "جنس"}]}
    )
    found = parietal.lookup("الكالسيوم")
    assert found is not None and found.object == "معدن"


# ————— ٦. أدواتُ الاستفهام باللهجات بلا علامة —————


@pytest.mark.parametrize(
    "question", ["ايش القطة", "شنو القطة", "شلون القطة", "فين القطة", "امتى العيد", "ليه القطة نايمة", "كام قطة عندك"]
)
async def test_سؤالُ_اللهجة_بلا_علامة_لا_يُحفَظ_حقيقة(question: str) -> None:
    z = await newborn(0x7, heritage=True)
    known = pairs(z)
    await talk(z, question)
    tool = fact_key(question.split()[0])
    assert not [p for p in pairs(z) - known if tool in p], pairs(z) - known


# ————— ٧. «إي» الشامية نعمٌ لا «أيّ» —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_إي_والله_ليست_سؤالَ_مفاضلة(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    known = pairs(z)
    (answer,) = await talk(z, "إي والله")
    assert "أفاضل" not in answer, answer
    assert ("اي", "والله") not in pairs(z) - known


async def test_وأيّ_في_سؤالٍ_تبقى_مفاضلة() -> None:
    z = await newborn(0x7)
    percept = z.lexicon.perceive("أي واحد أكبر، الفيل ولا القطة؟", False)
    assert z.syntax.parse(percept).asks == "اختيار"


# ————— ٨. الاستدراكُ يصحّح في خزانته —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_استدراكٌ_بصفةٍ_لا_يكتب_فوق_الجنس(seed: int) -> None:
    """«لا، القطة كبيرة» بلا جوابٍ معلَّق (بعد إعادة فتح التطبيق مثلاً): كانت تذهب إلى أوّل خزانةٍ للقطة — الجنس."""
    z = await newborn(seed, heritage=True)
    await talk(z, "لا، القطة كبيرة")
    assert z.parietal.lookup("القطة", "جنس").object == "حيوان"
    assert z.parietal.lookup("القطة", "صفة").object == "كبيره"


@pytest.mark.parametrize("seed", SEEDS)
async def test_تصحيحُ_درسِ_صفةٍ_يبقى_في_الصفة(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "القطة صغيرة", "لا، القطة كبيرة")
    assert z.parietal.lookup("القطة", "جنس").object == "حيوان"
    assert z.parietal.lookup("القطة", "صفة").object == "كبيره"


async def test_واستدراكُ_الجنس_باقٍ_كما_كان() -> None:
    """الحالةُ التي كُتب لها الاستدراك أصلاً: «المرنجل أداة» ثم «لا، المرنجل آلة»."""
    z = await newborn(0x7, heritage=True)
    await talk(z, "المرنجل أداة", "لا، المرنجل آلة")
    assert z.parietal.lookup("المرنجل", "جنس").object == "اله"


# ————— ٩. اسمُ الأب لا يُختلَق —————


@pytest.mark.parametrize(
    "line", ["انا صديق ابوك", "انا ابوك يا حبيبي", "انا ابوك بس", "انا ابوك الله يحميك", "انا ابوك وبحبك"]
)
async def test_لا_اسمَ_للأب_من_غير_اسم(line: str) -> None:
    z = await newborn(0x7, heritage=True)
    await talk(z, line)
    assert z.parietal.lookup(FATHER_NAME_KEY) is None, z.parietal.lookup(FATHER_NAME_KEY)


@pytest.mark.parametrize("line", ["انا ابوك باسل", "انا باسل ابوك"])
@pytest.mark.parametrize("seed", SEEDS)
async def test_والتعريفُ_الصحيح_يُحفَظ_ويُجاب(line: str, seed: int) -> None:
    z = await newborn(seed, heritage=True)
    (_, answer) = await talk(z, line, "شو اسمي؟")
    assert "باسل" in answer, answer


# ————— ١٠. العددُ لا يطرد الجنس —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_الفيل_عشرة_لا_تمحو_أنه_حيوان(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "الفيل عشرة")
    assert z.parietal.lookup("الفيل", "جنس").object == "حيوان"


async def test_والمفاضلةُ_بالعدد_باقية() -> None:
    z = await newborn(0x7, heritage=True)
    (*_, answer) = await talk(z, "الفيل عشرة", "القطة ثلاثة", "مين أكبر، الفيل ولا القطة؟")
    assert "الفيل" in answer, answer


async def test_عددٌ_في_غير_موضع_الخبر_ليس_عدَّ_الموضوع() -> None:
    z = await newborn(0x7, heritage=True)
    (_, answer) = await talk(z, "الفيل عمره عشرين سنة", "كم فيل عندي؟")
    assert "20" not in answer and "٢٠" not in answer, answer


# ————— ١١. السؤالُ المنفيّ لا يمحو —————


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("question", ["ليش القطة ما بتنام؟", "القطة ما بتنام؟"])
async def test_السؤالُ_المنفيّ_لا_يهدم_ما_علّمه(seed: int, question: str) -> None:
    z = await newborn(seed, heritage=True)
    await talk(z, "القطة بتنام")
    before = z.parietal.lookup("القطة", "فعل")
    await talk(z, question)
    after = z.parietal.lookup("القطة", "فعل")
    assert before is not None and after is not None and after.confidence >= before.confidence
    assert not z.parietal.denies("القطة", before.object, "فعل")


# ————— ١٢. النفيُ بالضمير، والضميرُ بلا مرجع —————


@pytest.mark.parametrize("seed", SEEDS)
async def test_النفيُ_بالضمير_يقع_على_مرجعه(seed: int) -> None:
    z = await newborn(seed, heritage=True)
    (*_, answer) = await talk(z, "القطة نبات", "هي مش نبات", "شو القطة؟")
    assert "نبات" not in answer, answer
    assert z.parietal.denies("القطة", "نبات")


async def test_ضميرٌ_بلا_مرجع_لا_يصير_موضوعاً() -> None:
    z = await newborn(0x7, heritage=False)
    await talk(z, "هي صغيرة")
    assert not [p for p in pairs(z) if p[0] in ("هي", "هو", "هم")]


# ————— ١٣. النداءُ الملتصق بعلامة ترقيم —————


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("line", ["يازبير، الياقوت حجر", "يازبير! الياقوت حجر"])
async def test_النداءُ_الملتصق_بعلامة_لا_يأكل_الدرس(seed: int, line: str) -> None:
    z = await newborn(seed, heritage=True)
    (_, answer) = await talk(z, line, "شو الياقوت؟")
    assert "حجر" in answer, answer
