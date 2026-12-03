"""مسارُ المحادثة من أساسه الفصيح: أزواجُ التخاطب — ما يَردّ به الناسُ على الفاتحة الاجتماعية.

قِيس قبلها على وليدٍ بالأساس القديم: «شكراً لك» ← «فهمت»، و«مع السلامة» ← «أخذتها برضو»، و«تصبح
على خير» ← «شو يعني تصبح؟»، و«عيد مبارك» يُحفَظ درساً «عيد ← مبارك». وهذا الملفُّ يحرس أن يُرَدّ
عليها بالعُرف، وألّا تُمسّ الأسئلةُ والدروس، وأن يتعلّم أزواجاً جديدة من حواراتٍ بشرية.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import newborn
from zubair.brain.core.conversation import BUILTIN_WEIGHT, LEARNED_MIN, Conversation


@pytest.mark.parametrize(
    ("said", "reply"),
    [
        ("السلام عليكم", "وعليكم السلام"),
        ("صباح الخير يا زبير", "صباح النور"),
        ("مساء الخير", "مساء النور"),
        ("شكراً على المساعدة", "عفواً"),
        ("آسف على التأخير", "لا بأس"),
        ("مع السلامة", "في أمان الله"),
        ("تصبح على خير", "وأنت من أهل الخير"),
        ("عيد مبارك", "وعيدك مبارك"),
        ("هل يمكنك مساعدتي؟", "بماذا أساعدك"),
    ],
)
def test_الفاتحة_الاجتماعية_يُردّ_عليها_بالعرف(said: str, reply: str) -> None:
    found = Conversation().match(said)
    assert found is not None and reply in found.reply, found


@pytest.mark.parametrize("said", ["ما القطة؟", "القطة حيوان", "كيف حالك؟", "أنا حزين اليوم", "شكرا ما القطة"])
def test_ولا_تُحسَب_الأسئلة_والدروس_فواتح(said: str) -> None:
    assert Conversation().match(said) is None


def test_والتحية_قبل_الدرس_لا_تغطّيه() -> None:
    found = Conversation().match("مرحبا القطة حيوان")
    assert found is not None and found.coverage < 0.5, "تحيةٌ في صدر درسٍ لا تبتلعه"


def test_التعارف_يُكتب_بالاسم_كما_كُتب() -> None:
    found = Conversation().match("أنا اسمي سارة يا زبير")
    assert found is not None and found.reply == "أهلاً يا سارة" and found.name == "سارة"


def test_يتعلّم_زوجاً_تكرّر_في_الحوارات_لا_ما_سُمع_مرّة() -> None:
    talk = Conversation()
    talk.learn_dialogue(["ما أخبار الطقس عندكم", "الجو لطيف والحمد لله"])
    assert talk.match("ما أخبار الطقس عندكم") is None, "مرّةٌ واحدة كلامٌ عابر لا عُرف"
    for _ in range(LEARNED_MIN - 1):
        talk.learn_dialogue(["ما أخبار الطقس عندكم", "الجو لطيف والحمد لله"])
    found = talk.match("ما أخبار الطقس عندكم")
    assert found is not None and found.reply == "الجو لطيف والحمد لله" and found.learned
    assert talk.learned_pairs == 1


def test_والعُرف_المسموع_كثيراً_يغلب_ردّ_الأساس() -> None:
    talk = Conversation()
    for _ in range(BUILTIN_WEIGHT + 1):
        talk.learn_dialogue(["صباح الخير", "صباح الورد"])
    assert talk.match("صباح الخير").reply == "صباح الورد"
    fewer = Conversation()
    fewer.learn_dialogue(["صباح الخير", "صباح الورد"])
    fewer.learn_dialogue(["صباح الخير", "صباح الورد"])
    assert fewer.match("صباح الخير").reply == "صباح النور", "وما دون وزن الأساس لا يغلبه"


def test_ولا_يتعلّم_من_الأدوار_الطويلة() -> None:
    talk = Conversation()
    long = "هذه جملة طويلة جدا فيها كلام كثير لا يصلح أن يكون فاتحة اجتماعية أبدا"
    assert talk.learn_dialogue([long, "نعم"]) == 0


def test_وما_تعلّمه_يُحفَظ_ويُستعاد() -> None:
    talk = Conversation()
    for _ in range(LEARNED_MIN):
        talk.learn_dialogue(["كيف كان يومك", "كان يوماً طيباً"])
    again = Conversation()
    again.load(json.loads(json.dumps(talk.save(), ensure_ascii=False)))
    assert again.match("كيف كان يومك").reply == "كان يوماً طيباً"
    for bad in (None, "نص", {"learned": 5}, {"learned": {"x": {"y": "z"}}}):
        Conversation().load(bad)


# ————— في الدماغ —————


async def test_الدماغ_يردّ_بالعرف_ولا_يحفظ_الفاتحة_درساً() -> None:
    z = await newborn(0xC0, heritage=True)
    out = await z.hear("عيد مبارك")
    assert "وعيدك مبارك" in out.text and out.kind == "greeting", out.text
    assert not z.parietal.lookup_all("عيد"), "ولم تُحفَظ «عيد ← مبارك» حقيقة"


async def test_والشكر_المتكرّر_لا_يكبحه_الجبهي() -> None:
    z = await newborn(0xC1, heritage=True)
    replies = [(await z.hear(s)).text for s in ("شكراً لك", "شكراً جزيلاً", "جزاك الله خيراً", "شكراً لك")]
    assert all(("عفو" in r or "الرحب" in r or "وإيّاك" in r) for r in replies), replies


async def test_والتعارف_يبقى_درس_اسم() -> None:
    z = await newborn(0xC2, heritage=True)
    out = await z.hear("اسمي أحمد")
    assert out.text == "أهلاً يا أحمد", out.text
    answer = await z.hear("ما اسمي؟")
    assert "أحمد" in answer.text, answer.text


async def test_ويتعلّم_من_حوارٍ_يُعطى_له_ويحفظه() -> None:
    from zubair.brain.brain import Zubair
    from zubair.brain.core.persist import MemoryStorage

    store = MemoryStorage()
    z = await newborn(0xC3, storage=store, heritage=True)
    for _ in range(LEARNED_MIN):
        await z.learn_conversation(["ما أخبار الطقس عندكم", "الجو لطيف والحمد لله"])
    again = await Zubair.create(storage=store, seed=0xC3, heritage=True)
    assert again.conversation.match("ما أخبار الطقس عندكم").reply == "الجو لطيف والحمد لله"
