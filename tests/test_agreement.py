"""زبير يلتزم مطابقة الصفة لموصوفها: لا يردّد لحنَ من علّمه.

أصلُه قياسٌ: علّمه الأب «الولد كبيرة» فقال «الولد كبيرة، أنا مبسوط»، وعلّمه «الفيل صغيره» فقال
«الفيل صغيرة»، و«السيارة سريع» فقال «السيارة سريع». الحقيقةُ تُحفَظ كما قيلت (فالمحفوظ صدقٌ عمّا
قيل)، لكن **كلامَه** يجب أن يطابق العربية.

وحدودُ ما يُصلَحه مقصودةٌ لا عجزٌ: الصفاتُ المعروفةُ وحدها (`ADJECTIVE_HINTS`)، والموصوفُ المفرد
الجنسِ القاطع. وما سوى ذلك يُترَك كما هو — «تصحيحُ» صحيحٍ إلى خطأ أسوأُ من تركِ الخطأ.
"""

from __future__ import annotations

import pytest
from conftest import newborn

from zubair.brain.core.types import Feedback
from zubair.brain.lobes.syntax import agree_adjective, agree_with, subject_pronoun

AT = 1_780_000_000_000.0


# ————— الوحدة: الدالة نفسُها —————


@pytest.mark.parametrize(
    ("adjective", "gender", "expected"),
    [
        ("كبير", "مؤنث", "كبيره"),
        ("كبيره", "مذكر", "كبير"),
        ("كبير", "مذكر", "كبير"),
        ("كبيره", "مؤنث", "كبيره"),
        ("سريع", "مؤنث", "سريعه"),
        ("مبسوط", "مؤنث", "مبسوطه"),
        # غير المطّرد: أفعل ← فعلاء، وسيء ← سيئة (لا تُصاغ بإلحاق التاء)
        ("ابيض", "مؤنث", "بيضاء"),
        ("بيضاء", "مذكر", "ابيض"),
        ("اخضر", "مؤنث", "خضراء"),
        ("سيء", "مؤنث", "سيئه"),
    ],
)
def test_الصفة_تطابق_موصوفها_المفرد(adjective: str, gender: str, expected: str) -> None:
    assert agree_adjective(adjective, gender, "مفرد") == expected  # type: ignore[arg-type]


def test_ما_لا_يُقطَع_فيه_يُترَك_كما_هو() -> None:
    # صفةٌ غير معروفة: لا تُخمَّن صيغةُ مؤنثها
    assert agree_adjective("غريبه", "مذكر", "مفرد") == "غريبه"
    assert agree_adjective("غريب", "مؤنث", "مفرد") == "غريب"
    # جمعٌ أو مثنّى: لا صفةَ جمعٍ تُشتقّ بلا معجم («كبار» و«كبيرين» و«كبيرات»)
    assert agree_adjective("كبير", "مذكر", "جمع") == "كبير"
    assert agree_adjective("كبير", "مؤنث", "جمع") == "كبير"
    assert agree_adjective("كبير", "مؤنث", "مثنى") == "كبير"
    # جنسٌ غير قاطع
    assert agree_adjective("كبيره", "مجهول", "مفرد") == "كبيره"


def test_موصوفٌ_مؤنثٌ_بلا_علامة_لا_يُذكَّر_صفته() -> None:
    """أخطرُ الاتجاهين: «الدنيا جميلة» صحيحةٌ، وتذكيرُها «تصحيحٌ» إلى لحن. فالمؤنثُ غيرُ
    المعلَّم يُقرأ مؤنثاً بقائمة `FEMININE_BY_USE` لا بافتراض التذكير."""
    for noun in ("دنيا", "ساق", "كف", "عصا", "شمس", "ارض"):
        assert agree_with(noun, "جميله") == "جميله", noun


def test_ضمير_السبب_يطابق_الموصوف() -> None:
    assert subject_pronoun("قطه") == "ها"
    assert subject_pronoun("فيل") == "ه"
    assert subject_pronoun("شمس") == "ها"


# ————— التكامل: ما يقوله بعد أن يُعلَّم خطأً —————


async def _said_after(teach: str, question: str) -> str:
    child = await newborn(heritage=True)
    await child.hear(teach, AT)
    await child.judge(Feedback(verdict="praise"))
    return (await child.hear(question, AT + 20_000)).text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("teach", "question", "expected", "forbidden"),
    [
        ("القطة كبير", "كيف القطة؟", "القطة كبيرة", "القطة كبير،"),
        ("الولد كبيرة", "كيف الولد؟", "الولد كبير", "كبيرة"),
        ("الفيل صغيره", "كيف الفيل؟", "الفيل صغير", "صغيرة"),
        ("السيارة سريع", "كيف السيارة؟", "السيارة سريعة", "سريع،"),
        ("القطة ابيض", "كيف القطة؟", "القطة بيضاء", "ابيض"),
    ],
)
async def test_لا_يردّد_لحن_من_علّمه(teach: str, question: str, expected: str, forbidden: str) -> None:
    said = await _said_after(teach, question)
    assert expected in said, f"«{teach}» ← «{said}»"
    assert forbidden not in said, f"«{teach}» ← «{said}»"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("teach", "question", "pronoun", "wrong"),
    [
        ("القطة صغيرة لأنها حيوان", "ليش القطة صغيرة؟", "لأنها", "لأنه "),
        ("الثلج بارد لأنه جامد", "ليش الثلج بارد؟", "لأنه", "لأنها"),
    ],
)
async def test_ضمير_السبب_يطابق_موصوفه(teach: str, question: str, pronoun: str, wrong: str) -> None:
    """«ليش القطة صغيرة؟ ← لأنها حيوان» لا «لأنه حيوان»: كان الضميرُ مذكّراً دائماً."""
    child = await newborn(heritage=True)
    await child.hear(teach, AT)
    await child.judge(Feedback(verdict="praise"))
    said = [(await child.hear(question, AT + 20_000 * (i + 1))).text for i in range(3)]
    causal = [s for s in said if s.startswith("لأن")]
    assert causal, f"لم يُجب بلسان السبب: {said}"
    # وبالفصحى قد يُسمّي موصوفَه صريحاً («لأن القطة حيوان») فلا ضميرَ يطابق — والضميرُ إن جاء طابق
    assert all(s.startswith(pronoun) or s.startswith("لأن ") for s in causal), said
    assert not any(wrong in s for s in causal), said


@pytest.mark.asyncio
async def test_الصفة_المشتقّة_تُكتب_بتاء_مربوطة() -> None:
    """الصيغةُ المطبَّعة «كبيره» رسمُها للمقارنة لا للعرض: يُعرَض «كبيرة»."""
    said = await _said_after("القطة كبير", "كيف القطة؟")
    assert "كبيرة" in said and "كبيره" not in said, said


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("teach", "question"),
    [("القطة كبيرة", "كيف القطة؟"), ("الولد كبير", "كيف الولد؟"), ("الدنيا جميلة", "كيف الدنيا؟")],
)
async def test_الضابط_الصحيح_يبقى_صحيحاً(teach: str, question: str) -> None:
    said = await _said_after(teach, question)
    assert teach in said, f"«{teach}» ← «{said}»"
