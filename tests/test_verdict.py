"""قراءة الحكم من الجملة التالية: تقرأ ما هو حكمٌ يقيناً، وتسكت عمّا سواه.

الحالاتُ السالبة هي الأهمّ: حكمٌ خاطئ يُدفَع به ‎±١٫٠ في دماغه، وفواتُ حكمٍ
لا يضرّ (تمرّ الجملة درساً عادياً كما كانت).
"""

from __future__ import annotations

import pytest

from zubair.brain.core.verdict import read_verdict


@pytest.mark.parametrize(
    "said",
    [
        "أحسنت",
        "أحسنت يا زبير",
        "احسنت جدا",
        "ممتاز",
        "برافو عليك",
        "تمام",
        "صح",
        "هيك صح",
        "عفارم",
        "شاطر يا بطل",
        "  أحسنت!  ",
    ],
)
def test_مدحٌ_خالص_يُقرأ_مدحاً(said: str) -> None:
    reading = read_verdict(said)
    assert reading is not None
    assert reading.verdict == "praise"
    assert reading.correction is None


@pytest.mark.parametrize(
    ("said", "correction"),
    [
        ("لا، القطة حيوان", "القطة حيوان"),
        ("لا. القطة حيوان", "القطة حيوان"),
        ("غلط، القطة حيوان", "القطة حيوان"),
        ("غلط القطة حيوان", "القطة حيوان"),
        ("هذا غلط، التفاحة فاكهة", "التفاحة فاكهة"),
        ("مو هيك، التفاحة فاكهة", "التفاحة فاكهة"),
        ("مش صحيح، دمشق مدينة", "دمشق مدينة"),
        ("لا يا زبير، الصح فاكهة", "فاكهة"),
        ("لا الصحيح فاكهة", "فاكهة"),
        ("لا، الصح هو فاكهة", "فاكهة"),
        ("لا، بل فاكهة", "فاكهة"),
        ("خطأ، الكنكارو بأستراليا", "الكنكارو بأستراليا"),
    ],
)
def test_تصحيحٌ_بصواب_يُقرأ_وصوابُه_بإملائه(said: str, correction: str) -> None:
    reading = read_verdict(said)
    assert reading is not None
    assert reading.verdict == "correct"
    assert reading.correction == correction


@pytest.mark.parametrize(
    "said",
    ["لا", "لا.", "لا!", "غلط", "خطأ", "مو صح", "لا يا زبير", "غلطت", "لا، لا تقل هيك"],
)
def test_تخطئةٌ_بلا_صواب_تُقرأ_حكماً_بلا_درس(said: str) -> None:
    reading = read_verdict(said)
    assert reading is not None
    assert reading.verdict == "correct"
    assert reading.correction is None


def test_يُعرَض_ما_قرأ_منه_الحكم() -> None:
    assert read_verdict("لا، القطة حيوان").cue == "لا"  # type: ignore[union-attr]
    assert read_verdict("هذا غلط، التفاحة فاكهة").cue == "هذا غلط"  # type: ignore[union-attr]
    assert read_verdict("أحسنت يا زبير").cue == "أحسنت يا زبير"  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "said",
    [
        # تعليمٌ بنفي: «ليس» و«مو» ليستا أوّل الجملة
        "الحوت ليس سمكة",
        "القطة مو نبات",
        "الشمس مو حيوان",
        # «لا» التي ليست تخطئة
        "لا تقل هيك",
        "لا أعرف",
        "لا شيء",
        "لا لا",
        # أسئلة
        "صح؟",
        "لا؟",
        "غلط؟",
        "شو القطة؟",
        # درسٌ عاديّ وكلامٌ عادي
        "القطة حيوان",
        "شكرا لك على وقتك اليوم كله",
        "مرحبا",
        "تمام لكن القطة حيوان",
        "",
        "   ",
    ],
)
def test_ما_ليس_حكماً_لا_يُقرأ_حكماً(said: str) -> None:
    assert read_verdict(said) is None


def test_تصحيحٌ_فيه_مدحٌ_لا_يُحفظ_مدحُه_صواباً() -> None:
    reading = read_verdict("لا، أحسنت في الأولى")
    assert reading is not None
    assert reading.verdict == "correct"
    assert reading.correction is None


def test_فقرةٌ_طويلة_بعد_التخطئة_حكمٌ_بلا_درس() -> None:
    reading = read_verdict("غلط، " + " ".join(["كلمة"] * 12))
    # أطول من `MAX_TOKENS`: لا تُقرأ حكماً أصلاً
    assert reading is None

    reading = read_verdict("غلط، " + " ".join(["كلمة"] * 9))
    assert reading is None or reading.correction is None
