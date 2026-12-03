"""————— حارس الخريطة: أن يصف README دماغاً موجوداً —————

انحرف README عن دماغه ثلاث مرّات، وكلُّها من أصلٍ واحد: **لا شيء يقرأ الاثنين
معاً**. فالعدد كُتب مرّةً ثم كبر الدماغ ولم يكبر الوصف.

  ١) قال «عشرون فصاً» في الترويسة والعنوان، و«الثلاثة والعشرون» في الهيكل،
     والمبنيُّ فعلاً أربعةٌ وعشرون. ثلاثة أرقامٍ لشيءٍ واحد.
  ٢) وأربعةُ فصوصٍ عاملةٍ لا صفَّ لها في الجدول أصلاً: الحَكَم، والقشرة
     الانتورينالية، ونواة المتكأ، والقشرة المدارية الجبهية.
  ٣) وأصلُ ذلك أن `Zubair.lobes` — الخريطة المعروضة للأب — كانت تُسقط ثلاثةً
     منها وهي تقول عن نفسها «كل فص». فالنقص انتقل من الشاشة إلى الملف.

فهذا الحارس يقرأ الاثنين معاً: يبني دماغاً، ويعدّ ما رُكّب فيه فعلاً، ويقارنه
بالجدول وبالأعداد المكتوبة في README.

——— وما لا يحرسه، يُقال صراحةً ———

**لا يحرس الصياغة.** كان في الجدول «ولا يثغثغ بعد أن كبر»، وسُلّم الأطوار كلُّه
محذوفٌ من الشيفرة — فكان README يَعِد بكبحِ شيءٍ لا وجود له. ولا اختبارَ نصّيٌّ
يمسك هذا: العبارة القديمة تشترك مع `role` الصحيح في أكثر من ثلثيها، فأيُّ مقياس
تشابهٍ كان سيمرّ عليها. فالمحروس هنا **الهُويّة والعدد** لا الكلام، ولا يُدَّعى
غير ذلك. وقراءةُ الصياغة تبقى على العين.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import newborn

from zubair.brain.brain import Zubair
from zubair.tools.grazing import POISON, measure

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
#: يذكر العدد نفسه، فينحرف الانحرافَ نفسه
GUIDE = ROOT / "CLAUDE.md"
#: سجلُّ قياسٍ على جهاز — مصدر الحقيقة لحالة QNN، لا README
ANDROID_README = ROOT / "android" / "README.md"

#: صفُّ فصٍّ في جدول الخريطة: `| **الاسم** | وظيفته في دماغك | وظيفته عند زبير |`
ROW = re.compile(r"^\| \*\*(.+?)\*\* \|", re.MULTILINE)

#: التشكيل والتطويل يُسقطان قبل أي مقارنة: README يكتب «أربعةٌ» والحارس يعرف «أربعة»
DIACRITICS = re.compile(r"[ً-ْـ]")

#: أرقام README عربية: ٥٠٥ لا 505
TO_ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

#: أعدادٌ بالحروف — ما يُكتب في نثر README لا في جداوله
IN_WORDS = {
    1: "واحد", 11: "أحد عشر", 12: "اثنا عشر", 13: "ثلاثة عشر", 14: "أربعة عشر",
    15: "خمسة عشر", 16: "ستة عشر", 17: "سبعة عشر", 18: "ثمانية عشر", 19: "تسعة عشر",
    20: "عشرون", 21: "أحد وعشرون", 22: "اثنان وعشرون", 23: "ثلاثة وعشرون",
    24: "أربعة وعشرون", 25: "خمسة وعشرون", 26: "ستة وعشرون", 27: "سبعة وعشرون",
    28: "ثمانية وعشرون", 29: "تسعة وعشرون", 30: "ثلاثون",
}


def _plain(text: str) -> str:
    """النصّ بلا تشكيل: «أربعةٌ وعشرون» و«أربعة وعشرون» شيءٌ واحد."""
    return DIACRITICS.sub("", text)


def _in_words(n: int) -> str:
    if n not in IN_WORDS:
        pytest.fail(f"العدد {n} خارج جدول الأعداد بالحروف — زِدْه في IN_WORDS")
    return IN_WORDS[n]


def _arabic_digits(n: int) -> str:
    """٥٠٥ لا 505: README يكتب أرقامه بالعربية."""
    return str(n).translate(TO_ARABIC)


def _flat(text: str) -> str:
    """يُسقط لفَّ الأسطر وبادئةَ الاقتباس `> `، فعبارةٌ لُفَّت على سطرين تصير سطراً واحداً يُقارَن."""
    return re.sub(r"\n>?[ \t]*", " ", text)


def _collected() -> int:
    """عدد الاختبارات كما يجمعها pytest نفسه — لا عدَّ «def test_» نصّاً.

    وثلاثةُ أشياءَ مقصودةٌ هنا:

     ١) **لا يُقرأ من الجلسة الجارية.** من شغّل ملفاً واحداً تجمع جلستُه خمسة،
        فيصير الحارس يفشل بحسب كيف نودي عليه لا بحسب الحقيقة. فالجمع في عمليةٍ
        مستقلّة على `tests` كلِّها، فيستوي فيه الملفُّ والورقةُ كاملة.
     ٢) **ولا يُعَدُّ نصّاً.** سبعةَ عشرَ موضعَ `parametrize` تجعل «كم دالّةً
        اسمها test_» رقماً غير الرقم الحقيقي.
     ٣) و`--collect-only` يجمع ولا يشغّل، فلا عودَ على بدء.
    """
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "--collect-only", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )
    assert proc.returncode == 0, f"تعذّر جمع الاختبارات:\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
    found = re.search(r"(\d+) tests? collected", proc.stdout)
    assert found is not None, f"لم يُفهَم خرج الجمع:\n{proc.stdout[-1500:]}"
    return int(found.group(1))


def _readme() -> str:
    return _plain(README.read_text(encoding="utf-8"))


def _rows() -> list[str]:
    """أسماء الفصوص كما في عمود الجدول الأول، بلا ما بين قوسين («فيرنيكه»)."""
    return [re.sub(r"\s*\(.+?\)", "", name).strip() for name in ROW.findall(_readme())]


def _built(child: Zubair) -> dict[str, object]:
    """كلُّ ما رُكّب في الدماغ ويفي بعقد الفص: اسمٌ عربيٌّ ووظيفةٌ وحالةٌ تُحفظ.

    والاسم يُسقَط تشكيلُه كما يُسقَط من README: الشيفرة تكتب «الحَكَم» والملف
    «الحكم»، وهما فصٌّ واحد.
    """
    return {
        _plain(lobe.ar): lobe
        for lobe in vars(child).values()
        if all(hasattr(lobe, attr) for attr in ("name", "ar", "role", "save", "load"))
    }


@pytest.mark.asyncio
async def test_كل_فصٍّ_مبنيٍّ_له_صفٌّ_في_الخريطة() -> None:
    child = await newborn()
    missing = sorted(set(_built(child)) - set(_rows()))
    assert not missing, f"فصوصٌ تعمل ولا ذكرَ لها في جدول README: {'، '.join(missing)}"


@pytest.mark.asyncio
async def test_ولا_صفَّ_في_الخريطة_لفصٍّ_لا_وجود_له() -> None:
    child = await newborn()
    ghosts = sorted(set(_rows()) - set(_built(child)))
    assert not ghosts, f"صفوفٌ في README لا يقابلها فصٌّ مبنيّ: {'، '.join(ghosts)}"


@pytest.mark.asyncio
async def test_الخريطة_المعروضة_للأب_لا_تُخفي_فصاً() -> None:
    """أصلُ العطب: `lobes` تقول «كل فص» فيجب أن تكون كلَّهم فعلاً."""
    child = await newborn()
    hidden = sorted(set(_built(child)) - {_plain(lobe.ar) for lobe in child.lobes})
    assert not hidden, f"فصوصٌ مبنيّةٌ لا تراها شاشة «خريطة دماغه»: {'، '.join(hidden)}"


@pytest.mark.asyncio
async def test_العدد_المكتوب_بالحروف_هو_عدد_الفصوص() -> None:
    """ثلاثةُ مواضعَ في README تذكر العدد نثراً، ولا يُصحَّح واحدٌ ويُترك الباقي."""
    child = await newborn()
    total = len(_built(child))
    assert len(_rows()) == total, f"الجدول {len(_rows())} صفاً والمبنيُّ {total} فصاً"

    said = _in_words(total)
    for line in _readme().splitlines():
        if line.startswith("## خريطة دماغه"):
            assert said in line, f"عنوان الخريطة يخالف العدد الحقيقي ({total}): {line.strip()}"
            break
    else:
        pytest.fail("لم يُعثر على عنوان «## خريطة دماغه» في README")

    intro = next(ln for ln in _readme().splitlines() if "دماغ مبني من الصفر" in ln)
    assert said in intro, f"ترويسة README تخالف العدد الحقيقي ({total})"


@pytest.mark.asyncio
async def test_سطر_الهيكل_يصف_حزمة_lobes_كما_هي() -> None:
    """يزعم السطر عدد الفصوص داخل الحزمة وعدد ملفاتها — وكلاهما يُعَدّ لا يُقدَّر."""
    child = await newborn()
    package = [
        lobe for lobe in _built(child).values()
        if type(lobe).__module__.startswith("zubair.brain.lobes.")
    ]
    files = [p for p in (ROOT / "zubair/brain/lobes").glob("*.py") if p.name != "__init__.py"]

    #: سطرُ شجرة الهيكل وحده — لا كلُّ سطرٍ يُذكر فيه المسار
    line = next(ln for ln in _readme().splitlines() if ln.lstrip("├└─ ").startswith("zubair/brain/lobes/"))
    assert _in_words(len(package)) in line, f"عدد فصوص الحزمة {len(package)} لا يوافق: {line.strip()}"
    assert _in_words(len(files)) in line, f"عدد ملفات الحزمة {len(files)} لا يوافق: {line.strip()}"

    #: الفص الوحيد خارج الحزمة هو منطقة شكل الكلمة في `core/text.py` — والسطر يقوله
    outside = set(_built(child)) - {_plain(lobe.ar) for lobe in package}
    assert outside == {"منطقة شكل الكلمة"}, f"تغيّر مَن يسكن خارج حزمة lobes: {outside}"


# ————— عدد الاختبارات: الرقم الذي انحرف مرّتين —————
#
# كُتب ٤٤٥ ثم صار ٥٠٠ ولم يُصحَّح، ثم صحَّحناه فغيّرته زيادةُ هذا الملف نفسه.
# ورقمٌ ينحرف كلَّما أُضيف اختبار لا يصحّ أن يُترك للذاكرة.


def test_العدد_المكتوب_للاختبارات_هو_عددها_فعلاً() -> None:
    """الموضعان في README وموضعُ CLAUDE.md — يُصحَّحون معاً أو لا يُصحَّح واحد.

    والعدد يشمل هذا الاختبار نفسه: الحارس يُحصي نفسه في ما يحرس، وهذا صواب لا
    طرافة — من أضاف اختباراً فقد غيّر الرقم، وأيّاً كان الاختبار.
    """
    total = _collected()
    written = _arabic_digits(total)

    for doc in (README, GUIDE):
        said = re.findall(r"([٠-٩]+) اختبار", doc.read_text(encoding="utf-8"))
        assert said, f"{doc.name} لا يذكر عدد الاختبارات أصلاً — كان يذكره"
        wrong = sorted({n for n in said if n != written})
        assert not wrong, (
            f"{doc.name} يقول {'، '.join(wrong)} والمجموع الحقيقي {written}"
            f" — ضَعْ {written} في كل موضعٍ يذكر العدد، هنا وفي الملف الآخر"
        )


# ————— أرقام الميراث: عددٌ حُسب مرّةً وكُتب في ثلاثة مواضع، فانحرف اثنان —————
#
# الترويسة والجدول كانا يقولان ٧٠٨ كلمة و٤٨٧ حقيقة، وفقرة الجوع كانت تقول ٤٩٦
# حقيقة وثمانٍ وسبعون فجوة — ثلاثةُ أرقامٍ لشيءٍ واحد، ولا واحد منها الرقم الذي
# يخرج فعلاً من دماغٍ مبنيّ بالميراث وحده. ولا اختبارَ كان يبني هذا الدماغ ليقارن.


@pytest.mark.asyncio
async def test_أرقام_الميراث_في_README_تطابق_دماغاً_مورَّثاً_فعلاً() -> None:
    """يبني دماغاً بالميراث وحده — لا تعليم بعده — ويقارن مفرداته وحقائقه وفجواته
    بالمواضع الثلاثة التي يذكرها README نثراً وجدولاً.
    """
    child = await newborn(heritage=True)
    vocab = _arabic_digits(child.lexicon.size)
    facts = _arabic_digits(len(child.parietal.facts))
    gaps = _arabic_digits(child.open_gaps)
    flat = _flat(_readme())

    assert _plain(f"{vocab} كلمة و{facts}") in flat, (
        f"ترويسة README لا تذكر ميراثاً بـ{vocab} كلمة و{facts} حقيقة كما يخرج فعلاً من الدماغ"
    )
    assert _plain(f"{vocab} كلمة، {facts} حقيقة تصنيفية") in flat, (
        f"جدول README لا يذكر {vocab} كلمة و{facts} حقيقة في صفّ «ما يجيء به»"
    )
    assert _plain(f"بعد الميراث و{facts} حقيقة: {gaps} لفظاً") in flat, (
        f"فقرة الجوع لا تذكر {facts} حقيقة و{gaps} فجوة بعد الميراث كما يخرج فعلاً"
    )


# ————— حالة NPU: README قال «لم يُقَس» بعد أن قِيس فعلاً في ملفّين آخرين —————
#
# android/README.md وPORT-STATUS.md يسجّلان أن `available()` نجحت على SM8750،
# وREADME ظلّ يقول إن مسار QNN لم يُشغَّل على معالجٍ عصبي حتى الآن — نقلاً عن حالٍ
# سابقة توقّف عن التحدّث حين تحدّث الملفّان الآخران. والذي لم يُقَس فعلاً هو
# البحث في الذكريات وحده، لا التوفّر.


def test_حالة_QNN_في_README_لا_تخالف_ما_قِيس_فعلاً() -> None:
    """يقرأ android/README.md كمصدر الحقيقة — سجلُّ قياسٍ على جهاز — ويقارن به."""
    android_text = _plain(ANDROID_README.read_text(encoding="utf-8"))
    assert "SM8750" in android_text, (
        "android/README.md لم يعد يذكر نجاح القياس على SM8750 — راجعه قبل أن يُطابَق README عليه"
    )

    readme_text = _readme()
    assert "SM8750" in readme_text, (
        "قسم NPU في README لا يذكر SM8750 رغم أن التوفّر قِيس فعلاً هناك حسب android/README.md"
    )
    assert _plain("لم يُشغَّل على معالجٍ عصبي حتى الآن") not in readme_text, (
        "README ما زال يقول إن مسار QNN لم يُشغَّل على معالج عصبي — وهذا يخالف ما "
        "سُجِّل فعلاً في android/README.md وPORT-STATUS.md"
    )


# ————— فقرة الشاهد الموجب: وصفت عطباً بعد أن أُصلح العطب —————
#
# قالت «١٢ بنداً... والاختلاق لم يرتفع بهما حرفاً» — وهذا وصفُ الحال قبل إضافة
# ميدان «المقروء» (الحادثة مسجَّلة في CLAUDE.md). فلمّا أُصلح العطب صار الشاهد
# يرفع الاختلاق فعلاً، وبقيت الفقرة تصف ما قبل الإصلاح. وهذا الاختبار يُشغّل
# الشاهد نفسه — لا رقماً يُعاد نسخه هنا أيضاً — ويقارن حيّاً.


@pytest.mark.asyncio
async def test_فقرة_الشاهد_الموجب_في_README_تطابق_ما_يقيسه_فعلاً() -> None:
    """يُشغّل `grazing --control` حقيقةً، ويقارن ما تحرّك وما اخترع بما يذكره README."""
    effect = await measure(poison=POISON, say=False)
    moved = len(effect.exam_flips) + len(effect.frontier_flips)
    invented = len(effect.invented)

    assert invented > 0, (
        "الشاهد الموجب لم يرفع الاختلاق أصلاً على هذا الكذب — إن كان هذا صحيحاً "
        "فميدان «المقروء» عاد عطباً كما كان قبل إصلاحه، وإن لم يكن فأصلح README بدل الاختبار"
    )

    flat = _flat(_readme())
    assert _plain(f"تحركان {_arabic_digits(moved)} بنداً") in flat, (
        f"README يذكر عدداً غير {moved} من البنود التي حرّكها الشاهد الموجب اليوم"
    )
    assert _plain(f"{_arabic_digits(invented)} اختلاقا") in flat, (
        f"README يذكر عدداً غير {invented} من الاختلاق الذي رفعه الشاهد الموجب اليوم"
    )
    assert _plain(
        f"الامتحان {_arabic_digits(effect.before.exam.passed)} ← {_arabic_digits(effect.after.exam.passed)}"
    ) in flat, "README لا يذكر تحرّك الامتحان بالرقمين اللذين قاسهما الشاهد الآن"
    assert _plain(
        f"الجبهة {_arabic_digits(effect.before.frontier.right)} ← {_arabic_digits(effect.after.frontier.right)}"
    ) in flat, "README لا يذكر تحرّك الجبهة بالرقمين اللذين قاسهما الشاهد الآن"
