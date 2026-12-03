"""————— اختبار وجوه المشاعر —————

الوجهُ حلَّ محلّ الاسم في تبويب «نموّه»، وهذا يُحمّله ما لم يكن يحمله: صار هو
وحدَه ما يفرّق بين عشرة مشاعر. فيُحرَس بثلاثة:

  ١) لكلّ شعورٍ وجه — ولا يبقى شعورٌ يُضاف في `emotion.py` بلا وجهٍ هنا.
  ٢) ولا وجهَ يتكرّر بين شعورين في أيّ درجة — وإلّا صار سطران واحداً.
  ٣) والدرجة تتبع الشدّة صعوداً لا نزولاً.
"""

from __future__ import annotations

import pytest

from zubair.brain.lobes.emotion import BASIC_EMOTIONS, COMPLEX_EMOTIONS
from zubair.web.faces import FACES, UNKNOWN, face, heat

ALL_EMOTIONS = BASIC_EMOTIONS + COMPLEX_EMOTIONS


def test_لكلّ_شعورٍ_وجه() -> None:
    missing = [name for name in ALL_EMOTIONS if name not in FACES]
    assert not missing, f"مشاعرُ بلا وجه: {missing}"

    extra = [name for name in FACES if name not in ALL_EMOTIONS]
    assert not extra, f"وجوهٌ لشعورٍ لا وجود له: {extra}"


def test_ولا_وجهَ_يتكرّر_بين_شعورين() -> None:
    """الاسمُ ذهب، فالوجهُ وحده ما يفرّق. ووجهان متطابقان يجعلان السطرين واحداً."""
    seen: dict[str, str] = {}
    for name, ladder in FACES.items():
        for step, glyph in enumerate(ladder):
            where = f"{name}[{step}]"
            assert glyph not in seen, f"{where} يكرّر وجه {seen[glyph]}"
            seen[glyph] = where
    assert UNKNOWN not in seen, "وجهُ المجهول لا يُستعمل لشعورٍ معروف"


def test_ولا_يتكرّر_وجهٌ_داخل_الشعور_الواحد() -> None:
    """ثلاثُ درجاتٍ تعني ثلاثةَ وجوه: درجةٌ لا تتميّز لا تُقال."""
    for name, ladder in FACES.items():
        assert len(set(ladder)) == 3, f"{name} فيه درجتان متطابقتان"


@pytest.mark.parametrize("name", ALL_EMOTIONS)
def test_والدرجة_تتبع_الشدّة(name: str) -> None:
    faint, middle, strong = FACES[name]
    assert face(name, 0.0) == faint
    assert face(name, 0.33) == faint
    assert face(name, 0.34) == middle
    assert face(name, 0.66) == middle
    assert face(name, 0.67) == strong
    assert face(name, 1.0) == strong


def test_وشعورٌ_مجهولٌ_يُعلَن_ولا_يُسقط_الصفحة() -> None:
    assert face("لا شيء", 0.9) == UNKNOWN


def test_والشدّة_تُقصّ_في_مداها() -> None:
    """`--heat` تدخل في حسابٍ CSS، وقيمةٌ خارج المدى تُخرج حجماً سخيفاً."""
    assert heat(-3.0) == 0.0
    assert heat(0.5) == 0.5
    assert heat(4.0) == 1.0
