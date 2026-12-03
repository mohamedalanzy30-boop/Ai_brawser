"""العدد في `Syntax._number_of`: قوائمُ مغلقة لا قاعدةٌ عامة.

أصلُ هذا الملف قياسٌ لا رأي: حين أُريد أن يُقارَن عددُ الضمير بعدد ما يعود عليه، وُجد أن
`_number_of` تقرأ «حيوان» مثنّى و«ليمون» جمعاً و«القطط» مفرداً، فكانت المطابقةُ ستُسيء
أكثر مما تُحسن. وقِيس الأمر على **مفرداته الموروثة كلِّها** (١١٠٦ كلمة): ٤٠ من ٤٤ كلمةً
منتهيةً بـ«ان/ين» مفردة، ووزنُ جمع التكسير (`افعال`/`فعول`) أخطأ في ٣٠ من ٤٠.

فهذه اختباراتُ **ردّة**: كلُّ مثالٍ فيها كان خطأً مقيساً، وسقوطُ أحدها يعني أن قائمةً
تراجعت. ولا قاعدةٌ عامة تُغني عنها — فلا تستبدل قائمةً بنمطٍ دون أن تُعيد التدقيق الأخير.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.lobes.syntax import Syntax

syntax = Syntax()


def number(word: str) -> str:
    return syntax.classify(word).number


def test_مفردات_تنتهي_بلاحقة_جمعٍ_صدفةً_تبقى_مفردة() -> None:
    """«ليمون» كلمةٌ واحدة لا «ليم + ون»: كانت تُقرأ جمعاً."""
    for word in ("ليمون", "زيتون", "صابون", "قانون", "تلفون", "نبات", "الليمون", "الزيتون"):
        assert number(word) == "مفرد", f"{word}: {number(word)}"


def test_مفردات_تنتهي_بان_أو_تان_تبقى_مفردة() -> None:
    """«حيوان» و«فستان» و«بستان» كانت تُقرأ مثنّى — أغلبُ ما ينتهي بـ«ان» مفرد."""
    for word in ("حيوان", "انسان", "بستان", "ميدان", "حصان", "رمان", "لسان", "فستان", "الفستان"):
        assert number(word) == "مفرد", f"{word}: {number(word)}"


def test_ين_لا_يُحكَم_فيها_بشيء() -> None:
    """جمعُ مذكرٍ في الشامية ومثنّى ومفردٌ كثيراً — فلا دليلَ في اللاحقة وحدها."""
    for word in ("مسكين", "ياسمين", "فلسطين", "مهندسين"):
        assert number(word) == "مجهول", f"{word}: {number(word)}"


def test_جموع_التكسير_الشائعة_تُقرأ_جمعاً() -> None:
    """«القطط» كانت تُقرأ مفرداً، فلا يُرى أنها جمعٌ ولا يُمنَع «هو» أن يعود عليها."""
    for word in ("قطط", "رجال", "اولاد", "كلاب", "اشياء", "ناس", "نساء", "جوارب", "القطط", "الرجال"):
        assert number(word) == "جمع", f"{word}: {number(word)}"


def test_ما_التبس_بمفردٍ_ليس_في_قائمة_الجموع() -> None:
    """خارجها بقصد: «اسود» صفة، و«جمال» مصدر، و«خضار» مفردٌ نحواً («الخضار طازج»)."""
    for word in ("اسود", "جمال", "كتب", "خضار"):
        assert number(word) == "مفرد", f"{word}: {number(word)}"


def test_الجمع_السالم_والمثنى_المؤنث_يبقيان() -> None:
    for word in ("معلمون", "معلمات", "حيوانات", "مكسرات", "مهندسون"):
        assert number(word) == "جمع", f"{word}: {number(word)}"
    for word in ("قطتان", "مدرستين", "مدرستان"):
        assert number(word) == "مثنى", f"{word}: {number(word)}"
    assert number("هم") == "جمع"
    assert number("الكتاب") == "مفرد"


async def _referent(lines: list[str]) -> str | None:
    """على مَن عاد الضمير في آخر جملةٍ قيلت، من أثر النبضة."""
    child = await newborn(0x4D4D)
    note = None
    for line in lines:
        out = await child.hear(line)
        note = next((s.note for s in out.trace if "تعود على" in s.note), note)
    return note


@pytest.mark.asyncio
async def test_هو_لا_يعود_على_جمعٍ_أحدث_إن_وُجد_مفردٌ_مذكر() -> None:
    note = await _referent(["الحصان حيوان", "الرجال بشر", "هو كبير"])
    assert note is not None
    assert "حصان" in note and "رجال" not in note, note


@pytest.mark.asyncio
async def test_بلا_جمعٍ_يعود_على_الأحدث_كما_كان() -> None:
    """الضابط: المطابقةُ لا تُغيّر شيئاً حين لا يوجد جمع."""
    note = await _referent(["الحصان حيوان", "الفيل حيوان", "هو كبير"])
    assert note is not None and "فيل" in note, note


@pytest.mark.asyncio
async def test_هي_تعود_على_جمعٍ_أحدث_فغير_العاقل_يُضمَّر_بالمؤنث_المفرد() -> None:
    """«السيارات هي كبيرة» صحيحة: لذلك التعارضُ في المذكر وحده."""
    note = await _referent(["القطه حيوان", "السيارات كبيره", "هي جميله"])
    assert note is not None and "سيارات" in note, note


@pytest.mark.asyncio
async def test_إن_لم_يبقَ_غير_الجمع_رجع_السلوك_القديم() -> None:
    """تفضيلٌ لا منع: ضميرٌ بلا مرجعٍ أفضلُ من ضميرٍ يضيع."""
    note = await _referent(["الرجال بشر", "هو كبير"])
    assert note is not None and "رجال" in note, note


#: ما في مفرداته الموروثة من جمعٍ حقيقيّ — رآه المدقِّق بعينه كلمةً كلمة (٢٠٢٦-٠٩-١٨).
#: «الاشياء» و«الجوارب» و«الناس» و«ناس» و«النقود» جموعُ تكسير، و«مكسرات» جمعٌ مؤنثٌ سالم.
#: والأساسُ الفصيح (2026-09-24) لا «جوارب» فيه — سقطت مع قائمة الملابس الشامية
INHERITED_PLURALS = {"الاشياء", "الناس", "ناس", "النقود", "مكسرات"}


@pytest.mark.asyncio
async def test_ما_في_المفردات_الموروثة_من_جمعٍ_وتثنيةٍ_جمعٌ_وتثنيةٌ_فعلاً() -> None:
    """التدقيقُ الذي وُلدت منه القوائم: كلُّ كلمةٍ موروثة تُوسَم جمعاً أو مثنّى **يجب** أن
    تكون كذلك بالمعنى. فإن ظهرت كلمةٌ مفردةٌ هنا فقد فسدت قائمة، وإن غابت جمعٌ معروف
    فقد نقصت قائمة الجموع (والنقصُ سكوتٌ لا ادّعاء، فهو الأخفّ).
    """
    child = await newborn(heritage=True)
    flagged = {w for w in child.lexicon.words() if number(w) in ("جمع", "مثنى")}
    assert flagged == INHERITED_PLURALS, (
        f"زاد: {sorted(flagged - INHERITED_PLURALS)}، ونقص: {sorted(INHERITED_PLURALS - flagged)}"
    )
