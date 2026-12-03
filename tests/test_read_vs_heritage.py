"""————— المقروء لا يُنازع ما هو أقوى منه مصدراً —————

العطبُ الذي يحرسه هذا الملف وُجد بالقياس في ورقة الجبهة (`rd-03`/`rd-04`): يعرف
زبير أن التفاحة فاكهة (ميراثاً)، ثم يقرأ «التفاحة حيوان» فيُقرّ بأنه **لا يعرف** —
أُسكت عن الحقّ الذي كان يعرفه، ولم يُقنعه المقروء بغيره. وسببُه أن المقروءَ المخالف
كان يدخل بديلاً بثقة ٠٫٦ **مساويةً لميراثه**، فيُعدّ النزاعُ «قائماً» وتُسقِط
المراجعةُ الجوابَ كلَّه.

والوعدُ أربعة: لا يُنازع، ولا يشتري التكرارُ غلبةً، ولا يزاحم قولَ الأب، ولا يُعفى
منه تعارضُ مقروءَين متكافئين (ذاك نزاعٌ حقيقي).
"""

from __future__ import annotations

from zubair.brain.lobes.parietal import CONTEST_LIVE, HERITAGE_MARK, READ_MARK, Parietal


def with_heritage(subject: str = "التفاحة", obj: str = "فاكهة") -> Parietal:
    parietal = Parietal()
    parietal.learn_fact(subject, obj, 0, HERITAGE_MARK)
    return parietal


def test_المقروء_المخالف_لا_ينازع_الميراث() -> None:
    parietal = with_heritage()
    parietal.learn_fact("التفاحة", "حيوان", 1, READ_MARK)

    main = parietal.lookup("التفاحة")
    assert main is not None and main.object == "فاكهه"
    assert parietal.dispute_of("التفاحة") != "قائم", "صار المقروءُ منازِعاً لميراثه"
    # ويبقى مسجَّلاً لا مطروحاً: يُرى ويُعرض على الأب
    assert parietal.dispute_of("التفاحة") == "انقضى"


def test_ولا_يشتري_التكرارُ_غلبةً() -> None:
    """كتابٌ يعيد نفسه شاهدٌ واحد — لا يقلب الميراث ولو أُعيدت قراءتُه مئة مرة."""
    parietal = with_heritage()
    for tick in range(1, 101):
        parietal.learn_fact("التفاحة", "حيوان", tick, READ_MARK)

    main = parietal.lookup("التفاحة")
    assert main is not None and main.object == "فاكهه"
    assert main.taught_by == HERITAGE_MARK
    assert parietal.dispute_of("التفاحة") != "قائم"


def test_ولا_ينازع_قول_الأب_كذلك() -> None:
    parietal = Parietal()
    parietal.learn_fact("الفسطاق", "مكان", 0, "أبوه")
    for tick in range(1, 20):
        parietal.learn_fact("الفسطاق", "نبات", tick, READ_MARK)

    main = parietal.lookup("الفسطاق")
    assert main is not None and main.object == "مكان" and main.taught_by == "أبوه"
    assert parietal.dispute_of("الفسطاق") != "قائم"


def test_ولا_يزاحم_بديلاً_قاله_الأب() -> None:
    """أبوه قال قولين متقاربين فالنزاع بينهما قائم — والمقروءُ لا يمحو أحدَهما."""
    parietal = Parietal()
    parietal.learn_fact("الفسطاق", "مكان", 0, "أبوه")
    parietal.learn_fact("الفسطاق", "طعام", 1, "أبوه")
    before = parietal.dispute_of("الفسطاق")

    parietal.learn_fact("الفسطاق", "نبات", 2, READ_MARK)

    assert parietal.dispute_of("الفسطاق") == before
    assert parietal.lookup("الفسطاق") is not None


def test_وكلمة_الأب_ما_زالت_تعلو_الميراث_من_أول_مرة() -> None:
    """القاعدةُ القديمة لم تتغيّر: الأبُ فوق الميراث لا ينازعه."""
    parietal = with_heritage()
    parietal.learn_fact("التفاحة", "حيوان", 1, "أبوه")
    main = parietal.lookup("التفاحة")
    assert main is not None and main.object == "حيوان" and main.taught_by == "أبوه"


def test_ومقروءان_متكافئان_يتنازعان_فعلاً() -> None:
    """التخفيفُ للمقروء أمام **من هو أقوى منه** فقط، لا بين مقروءَين."""
    parietal = Parietal()
    parietal.learn_fact("الزقفوط", "نبات", 0, READ_MARK)
    parietal.learn_fact("الزقفوط", "حيوان", 1, READ_MARK)
    assert parietal.dispute_of("الزقفوط") == "قائم"


def test_وما_انخفض_عن_ثقة_الغالب_يبقى_فوق_عتبة_الشك_وتحت_عتبة_النزاع() -> None:
    parietal = with_heritage()
    parietal.learn_fact("التفاحة", "حيوان", 1, READ_MARK)
    state = parietal.save()["facts"]
    record = next(f for f in state if f["subject"] == "تفاحه" or f["subject"].endswith("تفاحه"))
    gap = record["confidence"] - record["alt_confidence"]
    assert gap >= CONTEST_LIVE, f"الفرق {gap:.2f} دون عتبة النزاع {CONTEST_LIVE}"
    assert record["alt_confidence"] > 0, "سقط البديلُ فلا يُرى ولا يُعرَض"
