"""————— اختبار أسئلته: أن تكون أسئلة طفلٍ لا حشوَ قالب —————

قال الأب: «أسئلته غبية». وكانت كذلك، وسببها واحد: قالبٌ واحد يُحشى فيه أيُّ
لفظٍ كان بلا نظرٍ إلى قسمه ولا إلى موضوع الحوار. فخرجت جملٌ ملحونة:

  «علّمني أكثر عن بيطير»   ← و«عن» لا تدخل على فعل
  «علّمني أكثر عن ضخم»     ← ولا على صفة مفردة
  «كلب دايماً صغيرة؟»       ← ولا يُوصَف مذكّرٌ بمؤنّث
  «الجمل متل جمل؟»          ← ولا يُسأل عن تشابه الشيء بنفسه

وأكثر ما يُختبر هنا **زوالُ اللحن**، ثم أن يسأل سؤال الطفل الحقيقي: امتحانَ
قاعدةٍ بناها لا استفهاماً عن لفظ معلّق.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from conftest import newborn

from zubair.brain.lobes.parietal import Parietal

SEEDS = (0x77, 0x1234, 0x99AA, 0x4B2C)

CONVERSATION = (
    "القطة حيوان",
    "الكلب حيوان",
    "صغيرة",
    "الفيل حيوان",
    "ضخم",
    "الوردة حلوة",
    "بتفوح",
    "العصفور بيطير",
    "الجمل حيوان",
    "بتاكل",
)

LIKENESS = re.compile(r"(\S+) (?:متل|مثل) (\S+)؟?")


async def harvest(turns: Sequence[str], seeds: Sequence[int] = SEEDS) -> list[str]:
    """كل ما يسأله في حوارٍ كامل، من عدّة بذور — عيّنةٌ تكفي للحكم."""
    asked: list[str] = []
    for seed in seeds:
        zubair = await newborn(seed, heritage=True)
        for turn in turns:
            for _ in range(3):
                out = await zubair.hear(turn)
                if out.kind == "question":
                    asked.append(out.text)
    return asked


# ————— زوال اللحن —————


async def test_لا_يُدخِل_عن_ولا_كل_على_فعلٍ_ولا_صفة() -> None:
    asked = await harvest(CONVERSATION)
    assert len(asked) > 10, f"سأل أسئلة كثيرة ({len(asked)})"

    verbs_and_adjectives = ("بيطير", "بتفوح", "بتاكل", "ضخم", "صغيرة", "حلوة")
    for question in asked:
        for word in verbs_and_adjectives:
            assert f"عن {word}" not in question, f"«عن» لا تدخل على «{word}»: «{question}»"
            assert f"كل {word}" not in question, f"«كل» لا تدخل على «{word}»: «{question}»"
            assert f"شو {word}؟" not in question, (
                f"و«شو» لا تُسأل بها صفةٌ ولا فعل: «{question}»"
            )


async def test_لا_يصف_مذكّراً_بمؤنّث_ولا_العكس() -> None:
    asked = await harvest(CONVERSATION)
    mismatched = (
        ("كلب", "صغيرة"),
        ("كلب", "حلوة"),
        ("فيل", "صغيرة"),
        ("جمل", "حلوة"),
        ("هاد", "صغيرة"),
        ("هاد", "حلوة"),
        ("وردة", "ضخم"),
        ("قطة", "ضخم"),
    )
    for question in asked:
        for masculine, feminine in mismatched:
            assert not re.search(f"{masculine}[^؟]*{feminine}", question), (
                f"مطابقةٌ مكسورة: «{question}»"
            )


async def test_لا_يسأل_عن_تشابه_الشيء_بنفسه() -> None:
    asked = await harvest(CONVERSATION)

    def bare(word: str) -> str:
        stripped = word[2:] if len(word) >= 5 and word.startswith("ال") else word
        return re.sub("[؟،]", "", stripped)

    for question in asked:
        like = LIKENESS.search(question)
        if not like:
            continue
        assert bare(like.group(1)) != bare(like.group(2)), (
            f"لا يُسأل عن تشابه الشيء بنفسه: «{question}»"
        )


async def test_لا_يسأل_عن_أدوات_سؤالك() -> None:
    asked = await harvest(["كيف عرفتها", "ليش هيك", "وين القطة", "شو هذا", "متى نروح"])
    for question in asked:
        for tool in ("كيف", "ليش", "وين", "شو", "متى", "هيك"):
            assert f"عن {tool}" not in question and f"يعني {tool}؟" not in question, (
                f"أداة سؤالك ليست شيئاً يُسأل عنه: «{question}»"
            )


async def test_ولا_يستزيد_عمّا_سُئل_عنه_وهو_يجهله() -> None:
    """«شو الديناصور؟» فردّ «وشو كمان عن الديناصور؟» — استزادةٌ تفترض معرفةً.

    ومن سُئل عمّا يجهل يسأل عن معناه، لا يستزيد ولا يقارن. رُصد بتشغيل الواجهة.
    """
    zubair = await newborn(0x5EED, heritage=True)
    said: list[str] = []
    for _ in range(8):
        out = await zubair.hear("شو الزقفوط؟")
        if out.kind == "question":
            said.append(out.text)
    for question in said:
        assert "كمان عن" not in question and "الفرق بين" not in question, (
            f"استزادةٌ في وجه سؤال: «{question}»"
        )


async def test_وضميرُ_الفصل_لا_يُحمَل_على_آخر_ما_تحدّثتما_عنه() -> None:
    """«القطة حيوان» ثم «ماهي السعادة؟» فأجاب **«القطة حيوان»**.

    والعلّة أن «هي» حُملت على آخر موضوع، وهي في «ما هي س» ضميرُ فصلٍ لا يعود
    على شيء. رُصد بتشغيل الواجهة بعد فصل «ماهي» إلى كلمتين.
    """
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("القطة حيوان")
    for text in ("ماهي السعادة؟", "ما هي السعادة؟"):
        out = await zubair.hear(text)
        assert "القطة" not in out.text, f"{text} ← {out.text}"

    # والضميرُ العائد يبقى عائداً: «هي صغيرة» بعد الكلام عن القطة تعليمٌ عنها.
    # والحُكم على ما حُفظ لا على صياغة جوابه: الصياغة تُختار بالقرعة وتتبدّل.
    await zubair.hear("شو القطة؟")
    await zubair.hear("هي صغيرة")
    described = zubair.parietal.lookup("القطة", "صفة")
    assert described is not None and "صغير" in described.object, "انقطع مرجعُ الضمير"


async def test_وضميرُ_الفصل_ذلك_لا_يُحمَل_كذلك_على_آخر_ما_تحدّثتما_عنه() -> None:
    """نفس عطل «ماهي»/«ما هي» بعينه، لضميرٍ شقيقٍ انضمّ لمسار الإرجاع: «ذلك»
    بعد أداة استفهامٍ ضميرُ فصلٍ لا إرجاعاً — انظر `SEPARATOR_PRONOUNS`.
    """
    zubair = await newborn(0x5EED, heritage=True)
    await zubair.hear("القطة حيوان")
    for text in ("ماذلك السعادة؟", "ما ذلك السعادة؟"):
        out = await zubair.hear(text)
        assert "القطة" not in out.text, f"{text} ← {out.text}"


# ————— أنها أسئلة طفل —————


async def test_يمتحن_قاعدته_القطة_حيوان_وكمان_الكلب_حيوان() -> None:
    # أنفع سؤال يسأله طفل، وكان مكبوحاً: مُنع السؤالُ عند العلم لأنه كان يردّ
    # سؤال أبيه بسؤاله. وامتحانُ القاعدة ليس ردّ سؤال بسؤال.
    asked = await harvest(["القطة حيوان", "الكلب حيوان", "الفيل حيوان", "الجمل حيوان"])
    assert any(re.search("كمان|أيضاً|متل بعض|كل شي", q) for q in asked), (
        "يمتحن ما بناه على شيء آخر:\n" + "\n".join(asked[:12])
    )


async def test_يسأل_عن_الصفة_سؤال_الصفة_وعن_الفعل_سؤال_الفعل() -> None:
    on_adjective = await harvest(["الفيل حيوان", "ضخم"])
    # والأساسُ فصيح (2026-09-24): «ما معنى» و«من أيضاً» و«دائماً» و«لماذا» صيغُها بالفصحى
    assert any(re.search("مين كمان|يعني|دايماً|ليش|معنى|من أيضاً|دائماً|لماذا", q) for q in on_adjective), (
        "الصفة تُسأل بـ«شو يعني» أو «مين كمان» أو «دايماً» أو «ليش» (أو فصيحها):\n"
        + "\n".join(on_adjective)
    )

    on_verb = await harvest(["العصفور حيوان", "بيطير"])
    assert any(re.search("ليش|كيف|مين كمان|دايماً|لماذا|من أيضاً|دائماً", q) for q in on_verb), (
        "والفعل يُسأل عن سببه وفاعله وكيفيته:\n" + "\n".join(on_verb)
    )


async def test_كل_سؤال_ينتهي_بعلامة_استفهام_ولا_يخرج_فارغاً() -> None:
    asked = await harvest(CONVERSATION)
    for question in asked:
        assert len(question.strip()) >= 3, f"سؤالٌ ذو معنى: «{question}»"
        assert re.search("[؟?]", question) or len(question) < 12, f"سؤالٌ بعلامته: «{question}»"


async def test_ولا_يُعيد_السؤال_نفسه_في_كل_دور() -> None:
    asked = await harvest(CONVERSATION, [0x77, 0x1234])
    unique = {re.sub("، .*$", "", q) for q in asked}
    assert len(unique) >= 5, (
        f"يُنوّع أسئلته ({len(unique)} صيغة مختلفة من {len(asked)} سؤالاً)"
    )


# ————— الأخ في الجنس: أصل سؤال القاعدة —————


def test_يجد_أخاً_في_الجنس_ولا_يجد_ما_ليس_له_أخ() -> None:
    parietal = Parietal()
    parietal.learn_fact("قطه", "حيوان", 1, "أبوه")
    parietal.learn_fact("كلب", "حيوان", 2, "أبوه")
    parietal.learn_fact("تفاحه", "فاكهه", 3, "أبوه")

    first = parietal.sibling("قطه")
    second = parietal.sibling("كلب")
    assert first is not None and first.subject == "كلب", "أخوها في الجنس"
    assert second is not None and second.subject == "قطه"
    assert parietal.sibling("تفاحه") is None, "ولا أخ لمن لا شريك له في جنسه"
    assert parietal.sibling("زرافه") is None, "ولا لمن لا يعرفه أصلاً"
