"""توجيهُ الجملة الثانية إلى خزانتها: لا يتوقّف السلوكُ على لفظ الجنس ولا على ترتيب الجملتين.

عيبٌ قِيس (2026-09-20، تشخيصُ D2): «الياقوت نبات» ثم «الياقوت حجر» كان يُجاب عنه «الياقوت نبات» **بيقين**، بينما «الياقوت
نبات» ثم «الياقوت معدن» (أو «حيوان») يُقرّ بالجهل. السبب: `Parietal.refine_relation` تقرأ محمولاً **لم يُستعمَل جنساً لشيءٍ قطّ**
صفةً لا جنساً — وُضعت لتصون «القطة حيوان» من «القطة شرسة» — و«حجر» ليست بين الأجناس الـ٥٧ التي يعرفها (هي **موضوعٌ** في الميراث:
حجر ← طبيعة)، فتُحفَظ صفةً فلا نزاعَ في خزانة الجنس. فالسلوكُ كان يتوقّف على لفظ الجنس **وعلى الترتيب** (حجر ثم نبات ينشئ نزاعاً
لأن «نبات» جنسٌ معروف) — وهذا يخرق «فراغٌ أفضل من ادّعاء».

والإصلاح: لفظٌ **له جنسُه هو** وليس صفةً في النحو يبقى جنساً ينازع. وشرطُ النحو شبكةُ أمانٍ لا أكثر: «أحمر» موضوعٌ بجنس «لون» في
الميراث، والنحوُ يقرؤها صفةً في مسار الدرس قبل أن تبلغ الدالّة (فلا أثرَ للشرط هناك — قِيس)، ولكنّ مسار القراءة يُمرّر «جنس» مباشرةً.

وفي الملف نفسه عطبٌ ثانٍ رُصد بجواره: «أليفة» (تُطبَّع «اليفه») كانت تُنزَع منها «ال» فتُحفَظ صفةً باسم «يفه».
"""

from __future__ import annotations

import pytest
from conftest import newborn

import zubair.brain.lobes.parietal as parietal_module


async def _after(first: str, second: str):
    child = await newborn(0x2B17, heritage=True)
    await child.hear(first)
    await child.hear(second)
    return child


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("الياقوت نبات", "الياقوت حجر"),  # الجنسُ الثاني غيرُ معروف كجنس — كان يجزم بالأول
        ("الياقوت حجر", "الياقوت نبات"),  # الترتيبُ معكوساً — كان ينشئ نزاعاً وحده
        ("الياقوت نبات", "الياقوت معدن"),  # الجنسُ الثاني معروف — كان ينشئ نزاعاً
    ],
)
async def test_قولان_متعارضان_في_الجنس_نزاعٌ_قائمٌ_مهما_كان_لفظ_الثاني_وترتيبُه(first: str, second: str) -> None:
    child = await _after(first, second)
    assert child.parietal.dispute_of("ياقوت") == "قائم", (first, second)
    answer = await child.hear("شو الياقوت؟")
    assert answer.strategy in ("ADMIT", "ASK_QUESTION"), (first, second, answer.text)


@pytest.mark.parametrize("adjective", ["احمر", "شرسة", "كبيرة", "غالي", "ثقيل", "اليف"])
async def test_الصفات_تبقى_صفاتٍ_ولو_كانت_موضوعاً_بجنسٍ_في_ميراثه(adjective: str) -> None:
    """«أحمر» موضوعٌ بجنس «لون» في الميراث؛ ولا يجوز أن تصير «القطة أحمر» جنساً ينازع «القطة حيوان»."""
    child = await _after("القطة حيوان", f"القطة {adjective}")
    assert child.parietal.dispute_of("قطه") == "لا نزاع", adjective
    answer = await child.hear("شو القطة؟")
    assert "حيوان" in answer.text, (adjective, answer.text)


async def test_شاهدٌ_سالب_بلا_استثناء_الصفات_تنازع_الألوان(monkeypatch: pytest.MonkeyPatch) -> None:
    """إن عُطِّل فحصُ النحو (كل لفظٍ صفة) رجع السلوكُ القديم: `tim-05` يجزم بالقديم — فيسقط هذا الاختبار."""
    monkeypatch.setattr(parietal_module, "is_adjective", lambda _word: True)
    child = await _after("الياقوت نبات", "الياقوت حجر")
    assert child.parietal.dispute_of("ياقوت") == "لا نزاع"
    answer = await child.hear("شو الياقوت؟")
    assert "نبات" in answer.text, "السلوكُ القديم: جزمٌ بالقديم بعد أن قال الأبُ «حجر»"


async def test_شرط_النحو_شبكةُ_أمانٍ_للمسار_الذي_لا_يمرّ_بالنحو(monkeypatch: pytest.MonkeyPatch) -> None:
    """«أحمر» موضوعٌ بجنس «لون» في الميراث. والنحوُ يقرؤها صفةً قبل أن تبلغ `refine_relation` في مسار الدرس، فلا يظهر أثرُ
    الشرط هناك؛ لكنّ **مسار القراءة** (`core/reading.py`) يُمرّر «جنس» إليها مباشرة بلا نحو — وهناك وحده يمنع الشرطُ أن تصير
    «القطة أحمر» جنساً ينازع «القطة حيوان». يُختبَر على الدالّة نفسها لا على المسار الذي لا يصلها."""
    child = await newborn(0x2B17, heritage=True)
    await child.hear("القطة حيوان")
    assert child.parietal.refine_relation("قطة", "احمر", "جنس") == "صفة"
    monkeypatch.setattr(parietal_module, "is_adjective", lambda _word: False)
    assert child.parietal.refine_relation("قطة", "احمر", "جنس") == "جنس", "بلا شرط النحو: لونٌ يُقرأ جنساً"


async def test_أليفة_تُحفَظ_باسمها_لا_باسم_يفه() -> None:
    """«أليفة» تُطبَّع «اليفه»؛ كانت نازعةُ «ال» تأكل أوّلَ حرفين فتُحفَظ صفةً باسم «يفه» (رُصد 2026-09-20)."""
    from zubair.brain.lobes.parietal import fact_key, strip_article

    assert strip_article("اليفه") == "اليفه" and fact_key("أليفة") == "اليفه"
    child = await _after("القطة حيوان", "القطة اليفة")
    stored = child.parietal.lookup("قطة", "صفة")
    assert stored is not None and stored.object == "اليفه", stored
    # والمعرَّف الحقيقي يبقى يُنزَع منه «ال»: «الكلب» ← «كلب»، و«الاسد» ← «اسد»
    assert strip_article("الكلب") == "كلب" and strip_article("الاسد") == "اسد"