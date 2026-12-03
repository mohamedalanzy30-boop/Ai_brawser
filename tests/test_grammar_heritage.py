"""معرفةُ القواعد النحوية ميراثٌ إضافيّ: تُعلَّم بلا تدريب أوزانٍ، ولا تُنسَب إلى الأب.

أصلُه قياسٌ على نسخةٍ من دماغ الجوال: تعليمُ القواعد بمسار الدرس (`zubair teach`: `hear` ثم `judge`)
**أزاح المصنِّفَ المتعلَّم** — كلُّ بنودِه جملةٌ من كلمتين «س ص» تُمدَح، فتعلّم العُقدُ القاعدية والصدغي
أن الجملة القصيرة تعليم، وتغيّر قصدُ ٨ من ٢٠ جملةً عادية. فأُلغي ذاك المسار لها، وصارت معرفةً
موروثة بـ`inherit_supplement`: **حقائقُ فقط**، لا تدريب (لا يمرّ على الصدغي ولا العُقد القاعدية)،
ولا تُكتَب فوق موضوعٍ له حقيقة، وتلحق بها الأدمغةُ القديمة عند فتح التطبيق.
"""

from __future__ import annotations

import json

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.brain.core.heritage import HERITAGE_SUPPLEMENT_ALL, HERITAGE_SUPPLEMENT_VERSION
from zubair.brain.core.persist import MemoryStorage

AT = 1_780_000_000_000.0

#: ما أُضيف: أقسامُ الكلام، والإعرابُ الأصلي للأبواب الشائعة (قواعدُ قاطعة لا خلاف عليها)
GRAMMAR_GENUS = ("الاسم", "الفعل", "الحرف", "الفاعل", "المفعول", "المبتدأ", "التمييز", "النحو", "الصرف")
GRAMMAR_ADJECTIVE = {"الفاعل": "مرفوع", "المبتدأ": "مرفوع", "الخبر": "مرفوع", "المفعول": "منصوب", "التمييز": "منصوب"}


def test_القواعد_في_الميراث_الإضافي_والنسخة_رُفعت() -> None:
    subjects = {entry[0] for entry in HERITAGE_SUPPLEMENT_ALL}
    assert set(GRAMMAR_GENUS) <= subjects
    assert set(GRAMMAR_ADJECTIVE) <= subjects
    assert HERITAGE_SUPPLEMENT_VERSION >= 2, "الأدمغة القديمة (نسخة ١) لا تلحق بالجديد إلا برفع النسخة"


@pytest.mark.asyncio
async def test_يجيب_عمّا_ورث_من_القواعد_بمصدر_الميراث() -> None:
    child = await newborn(heritage=True)
    said = (await child.hear("شو الفاعل؟", AT)).text
    assert "اسم" in said, said
    said = (await child.hear("كيف الفاعل؟", AT + 20_000)).text
    assert "مرفوع" in said, said
    said = (await child.hear("كيف المفعول؟", AT + 40_000)).text
    assert "منصوب" in said, said
    fact = child.parietal.lookup("الفاعل", "صفة")
    assert fact is not None and fact.taught_by == "الميراث", "ليس «تعليم أب»"


@pytest.mark.asyncio
async def test_دماغٌ_على_النسخة_القديمة_يلحق_بها_ولا_يمسّ_دروس_أبيه_ولا_أوزانه() -> None:
    """ما فعله الجوال فعلاً: دماغٌ حُفظ بنسخةٍ سابقة يُفتح فيلحق بالجديد وحده."""
    storage = MemoryStorage()
    # دماغٌ حُفظ قبل هذه الإضافة: الميراثُ الأصلي وحدَه، كما في اختبار المشاعر
    old = await Zubair.create(storage=storage, seed=0x5E1F, fresh=True, heritage=False)
    await old.inherit()
    await old.hear("الفاعل ابن", AT)  # أبوه علّمه شيئاً عن موضوعٍ من مواضع القواعد
    await old.hear("القطة حيوان", AT + 20_000)
    assert old._heritage_supplement == 0
    await old.save()
    father = old.parietal.lookup("الفاعل", "جنس")
    assert father is not None and father.taught_by == "أبوه" and father.object == "ابن"
    # المقارنةُ **بفتحٍ بلا الإضافي** لا بالذاكرة: الحفظُ والتحميل وحدَهما يُقرّبان الأوزان (قِيس: الصدغي
    # يختلف عن الذاكرة حتى بلا إضافي). فالفرقُ الذي يعنينا هو ما يُحدثه الإضافيُّ نفسُه.
    plain = await Zubair.create(storage=storage, seed=0x5E1F, heritage=False)
    lobes = ("temporal", "thalamus", "basal_ganglia", "amygdala", "hippocampus")
    without = {name: json.dumps(getattr(plain, name).save(), sort_keys=True, default=str) for name in lobes}

    reopened = await Zubair.create(storage=storage, seed=0x5E1F, heritage=True)
    assert reopened._heritage_supplement == HERITAGE_SUPPLEMENT_VERSION
    # لحق بالجديد: موضوعٌ لم يكن عنده
    assert reopened.parietal.lookup("الحرف", "جنس") is not None
    # ودرسُ أبيه لم يُكتَب فوقه، ولا نُسب إلى الميراث
    kept = reopened.parietal.lookup("الفاعل", "جنس")
    assert kept is not None and kept.taught_by == "أبوه" and kept.object == "ابن"
    # **ولا تدريب**: أوزانُ الصدغي والمهاد والعُقد القاعدية كما كانت حرفاً حرفاً
    for name in lobes:
        after = json.dumps(getattr(reopened, name).save(), sort_keys=True, default=str)
        assert after == without[name], f"الإضافيُّ غيّر «{name}» — وهو حقائقُ لا تدريب"


# ————— النسخة ٣ (2026-09-20، بطلب الأب: «علّمه القواعد ليتمكّن من الفهم») —————
#
# ٣٨ مصطلحاً مفرداً بعلاقةٍ **صريحة**: كان النحو يقرأ «تابع» و«نوع» و«إعراب» و«أسلوب» أفعالاً (حرفُ المضارعة) فتُحفَظ
# الحقيقةُ في خزانة الفعل لا الجنس ولا يُجاب «شو النعت؟» (قِيس: ١٩ من ٤٤ مصطلحاً لا تُجاب حتى صُرِّحت علاقتُها).

V3_TERMS = {
    "النعت": "تابع", "البدل": "تابع", "التوكيد": "تابع", "العطف": "تابع",
    "الضمير": "اسم", "المصدر": "اسم", "الظرف": "اسم",
    "المذكر": "نوع", "المؤنث": "نوع", "الرفع": "إعراب", "النصب": "إعراب", "الجزم": "إعراب",
    "الضمة": "علامة", "الفتحة": "علامة", "الكسرة": "علامة", "السكون": "علامة",
    "النفي": "أسلوب", "الاستفهام": "أسلوب", "الشرط": "أسلوب", "النداء": "أسلوب", "التعجب": "أسلوب",
    "الجملة": "كلام", "الكلمة": "كلام", "الهمزة": "حرف", "الجذر": "أصل",
}  # fmt: skip

#: ما التبس بكلام الأب اليوميّ فبقي خارج الميراث بقصد (الحال، كيف الحال؟ — و«كان» و«في» و«من» أكثرُ ما يُقال)
EXCLUDED_EVERYDAY = ("الحال", "الجر", "كان", "في", "من", "الألف", "الأمر", "الوزن", "الجمع", "حال")


def test_النسخة_٣_تحمل_مصطلحاتٍ_بعلاقةٍ_صريحة_ولا_تلمس_كلام_الأب_اليومي() -> None:
    assert HERITAGE_SUPPLEMENT_VERSION >= 3
    by_subject = {}
    for entry in HERITAGE_SUPPLEMENT_ALL:
        by_subject.setdefault(entry[0], []).append(entry)
    for term, genus in V3_TERMS.items():
        entries = by_subject.get(term)
        assert entries, term
        assert any(e[1] == genus and len(e) == 3 and e[2] == "جنس" for e in entries), (
            f"{term}: علاقةٌ غير صريحة — النحو يقرأ «{genus}» فعلاً فلا تُحفَظ جنساً"
        )
    for word in EXCLUDED_EVERYDAY:
        assert word not in by_subject, f"«{word}» يلتبس بكلام الأب اليومي فلا يُورَّث"


@pytest.mark.asyncio
async def test_يجيب_عن_مصطلحات_النحو_الجديدة_بمصدر_الميراث() -> None:
    child = await newborn(0x77, heritage=True)
    clock = AT
    for term, genus in V3_TERMS.items():
        clock += 20_000
        said = (await child.hear(f"شو {term}؟", clock)).text
        assert genus in said, (term, said)
    fact = child.parietal.lookup("النعت", "جنس")
    assert fact is not None and fact.taught_by == "الميراث", "ليس «تعليم أب»"
    clock += 20_000
    assert "مبني" in (await child.hear("كيف الضمير؟", clock)).text
    clock += 20_000
    assert "معرب" in (await child.hear("كيف المثنى؟", clock)).text


@pytest.mark.asyncio
async def test_كلام_الأب_اليومي_لا_يتغيّر_بالنسخة_٣() -> None:
    """«كيف الحال؟» و«شو كان؟» بقيا كما كانا: لا مصطلحَ نحويّاً يردّ على كلامٍ يوميّ."""
    child = await newborn(0x77, heritage=True)
    said = (await child.hear("كيف الحال؟", AT)).text
    assert "مبني" not in said and "معرب" not in said and "إعراب" not in said, said
    said = (await child.hear("شو كان؟", AT + 20_000)).text
    assert "فعل" not in said and "كلمة" not in said, said