"""————— الأسماء: اسمُ أبيه، واسمُه هو —————

وثلاثةُ أعطابٍ رآها الأب على الشاشة، وهذا الملف يحرسها:

 ١) **قال «أنا باسل أبوك» فردّ «ليش قلت باسل؟»** — سأل أباه عن اسمه بدل أن
    يحفظه. والجملة لا رابطَ فيها ولا لفظَ تسمية، فقُرئ «باسل» لفظاً غريباً.

 ٢) **وكلُّ جوابٍ عن اسمٍ كان مقلوبَ الشخص**: «شو اسمك؟ ← اسمك زبير» — أي أن
    اسمَ أبيه زبير. والمفتاح يُحفَظ كما قاله الأب، واللسانُ هو الذي ينقلب.

 ٣) **و«مين إنت؟» لم يكن له جواب**: «ما فهمت عليك، شو قصدك؟» — وهو يعرف اسمه،
    به سُمّي ويقوله في تحيّته.

والقاعدةُ التي تحكم الملف كلَّه: **لا اسمَ يُختلَق**. «أنا مشغول» حالٌ لا تعريف،
ولفظُ القرابة هو الذي يفرّق — لا وزنُ الكلمة ولا موضعُها.
"""

from __future__ import annotations

from conftest import newborn

from zubair.brain.lobes.syntax import FATHER_NAME_KEY, SELF_NAME_KEY

# ————— اسمُ أبيه: كيف يدخل —————


async def test_التعريفُ_بالنفس_يُحفَظ_بمفتاح_التسمية_نفسه() -> None:
    """«أنا باسل أبوك» و«اسمي باسل» شيءٌ واحد، ومفتاحُهما واحد.

    ولو حُفظت الأولى تحت «انا» لصار للأب اسمان لا يلتقيان: يسأل «شو اسمي؟»
    فيبحث تحت «اسمي» ولا يجد شيئاً.
    """
    zubair = await newborn(0x5EED, heritage=True)
    out = await zubair.hear("أنا باسل أبوك")
    assert out.kind != "question", f"سأل عن الاسم بدل أن يحفظه: {out.text}"

    fact = zubair.parietal.lookup(FATHER_NAME_KEY)
    assert fact is not None and fact.object == "باسل", "لم يُحفَظ اسم الأب"
    assert zubair.parietal.lookup("انا") is None, "حُفظ تحت الضمير لا تحت الاسم"


async def test_ويستعيده_بالسؤالين_كليهما() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("أنا باسل أبوك")
    for question in ("مين انا؟", "شو اسمي؟"):
        out = await zubair.hear(question)
        assert "باسل" in out.text, f"{question} ← {out.text}"


async def test_ولا_يُختلَق_اسمٌ_من_حال() -> None:
    """«أنا مشغول» و«أنا تعبان يا أبوك» حالٌ لا تعريف — والفراغ خيرٌ من اسمٍ مختلَق."""
    for said in ("انا مشغول", "انا تعبان يا ابوك", "انا هون"):
        zubair = await newborn(0x5EED, heritage=True)
        await zubair.hear(said)
        fact = zubair.parietal.lookup(FATHER_NAME_KEY)
        assert fact is None, f"«{said}» صارت اسماً: {fact.object if fact else ''}"


# ————— الضمير ينقلب بانقلاب المتكلّم —————


async def test_يقول_اسمَ_أبيه_بضمير_المخاطَب_لا_المتكلّم() -> None:
    """الأب يقول «اسمي باسل»، وزبير يقولها «اسمك باسل» — وإلا نسب اسم أبيه لنفسه."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("اسمي باسل")
    out = await zubair.hear("شو اسمي؟")
    assert "باسل" in out.text
    assert SELF_NAME_KEY in out.text, f"لم ينقلب الضمير: {out.text}"
    assert FATHER_NAME_KEY not in out.text, f"نسب اسم أبيه إلى نفسه: {out.text}"


async def test_ويقول_اسمَه_هو_بضمير_المتكلّم() -> None:
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("اسمك زبير")
    out = await zubair.hear("شو اسمك؟")
    assert "زبير" in out.text
    assert FATHER_NAME_KEY in out.text, f"لم ينقلب الضمير: {out.text}"


# ————— واسمُه هو ليس معرفةً تُعلَّم —————


async def test_يعرف_اسمَه_قبل_أن_يُعلَّمه_أحد() -> None:
    """«مين إنت؟» كان جوابها «ما فهمت عليك» — وهو يعرف اسمه، به سُمّي."""
    zubair = await newborn(0x5EED, heritage=True)
    for question in ("مين انت؟", "شو اسمك؟"):
        out = await zubair.hear(question)
        assert zubair.name in out.text, f"{question} ← {out.text}"
        assert out.kind == "answer", f"{question} ← {out.kind}: {out.text}"


async def test_وما_علّمه_أبوه_من_اسمٍ_أولى_مما_وُلد_به() -> None:
    """أبٌ سمّاه باسمٍ آخر يُسمع منه لا من تهيئته."""
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("اسمك سراج")
    out = await zubair.hear("مين انت؟")
    assert "سراج" in out.text, out.text
