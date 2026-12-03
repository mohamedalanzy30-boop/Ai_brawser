"""يكتب كما يكتب محدِّثُه (`core/orthography.py`): همزةُ الألف والتشكيل عادتان يتعلّمهما من كلامه.

بطلب صاحب المشروع: «نحن في الأغلب لا نكتب الألف مع همزة». فهمُه لم يكن فيه عطب (التطبيعُ يطوي الهمزات)، وإنما
كتابتُه: كان يكتب «أتوقّع» لمن يكتب «اتوقع». والتقديرُ من كلامه: لا يُحكَم قبل ثلاث فرص، ويتبع من يكلّمه الآن.
"""

from __future__ import annotations

import json

import pytest

from tests.conftest import newborn
from zubair.brain.core.orthography import Orthography

SAID = "أتوقّع ذلك، أنا أقدر أن أبحث عن «الآن» إلى الأبد"


def test_يولد_يكتب_الإملاء_المعياري() -> None:
    assert Orthography().write(SAID) == SAID


def test_من_لا_يكتب_الهمزة_يُكتب_له_بلاها_بعد_ثلاث_فرص() -> None:
    o = Orthography()
    o.observe("انا ما بعرف")
    o.observe("ان شاء الله")
    assert o.writes_hamza, "فرصتان لا تكفيان"
    o.observe("احسنت يا زبير")
    assert not o.writes_hamza
    assert o.write("أنا أقدر إلى الأبد") == "انا اقدر الى الابد"


def test_ومن_يكتبها_تبقى_له() -> None:
    o = Orthography()
    for said in ("أنا ما بعرف", "إن شاء الله", "أحسنت يا زبير", "وأنت كيفك؟"):
        o.observe(said)
    assert o.writes_hamza and o.write(SAID).startswith("أتوقع ذلك، أنا أقدر"), "والتشكيلُ عادةٌ وحدها: لا يشكّل فلا يُشكَّل له"


def test_وما_يُكتَب_بلا_همزةٍ_صواباً_ليس_فرصة() -> None:
    o = Orthography()
    for said in ("اسمي بابا", "ابني الولد", "الولد اكل التفاحة", "اشرب الماء", "استمع للقصة"):
        o.observe(said)
    assert o.hamza_chances == pytest.approx(1.0), "«اكل» وحدها فرصة: «أكلَ» بهمزة، و«اسم» و«ابن» و«استمع» وصلٌ"
    assert o.writes_hamza


def test_والتشكيلُ_عادةٌ_وحدها() -> None:
    o = Orthography()
    for said in ("أنا بعرف القطة", "إلى البيت يا زبير", "أحسنت يا بطل"):
        o.observe(said)
    assert o.writes_hamza and not o.writes_marks
    assert o.write("أتوقّع ذلكَ") == "أتوقع ذلك"
    shakl = Orthography()
    for said in ("القِطّة حيوان", "الكلب حيوان", "الشمس نجم", "الفِيل كبير"):
        shakl.observe(said)
    assert shakl.writes_marks, "ومن يشكّل في بعض رسائله يُشكَّل له"


def test_ويتبع_من_يكلّمه_الآن() -> None:
    o = Orthography()
    for _ in range(10):
        o.observe("انا بحب القطط")
    assert not o.writes_hamza
    for _ in range(6):
        o.observe("أنا أحب القطط")
    assert o.writes_hamza, "رجع يكتبها فرجع يكتبها له"


def test_ويُحفَظ_ويُستعاد() -> None:
    o = Orthography()
    for said in ("انا ما بعرف", "ان شاء الله", "احسنت يا زبير"):
        o.observe(said)
    again = Orthography()
    again.load(json.loads(json.dumps(o.save())))
    assert not again.writes_hamza and again.write("أنا") == "انا"
    for bad in (None, 3, {"hamzaSeen": -1}, {"hamzaSeen": 5, "hamzaChances": 1, "markSeen": 0, "markChances": 0}):
        fresh = Orthography()
        fresh.load(bad)
        assert fresh.write(SAID) == SAID


async def test_في_الدماغ_يُحفَظ_مع_دماغه_وجوابُه_بإملائه() -> None:
    z = await newborn(0x0A7, heritage=True)
    for said in ("انا بابا", "ان شاء الله", "احسنت"):
        z.observe_writing(said)
    assert z.write("أنا زبير") == "انا زبير"
    again = await newborn(0x0A8, heritage=True)
    await again.adopt(z.serialize())
    assert again.write("أنا زبير") == "انا زبير"


# ————— في الحوار —————


@pytest.fixture
def fresh_writing(awake: None):
    """دماغُ الواجهة يُحفَظ على القرص ويبقى بين التشغيلات: عادةٌ تعلّمها تشغيلٌ سابق لا يُقاس عليها."""
    from zubair.web import app as webapp

    child = webapp.STATE.require()
    kept = child.orthography
    child.orthography = Orthography()
    yield
    child.orthography = kept


def _say(text: str) -> None:
    from zubair import android_boot

    body = f'--x\r\nContent-Disposition: form-data; name="text"\r\n\r\n{text}\r\n--x--\r\n'.encode()
    status, _headers, payload = android_boot.request(
        "POST", f"{android_boot.ORIGIN}/api/say", "multipart/form-data; boundary=x", body
    )
    assert status == 200, payload[:300]


def test_في_الحوار_يكتب_لك_كما_تكتب(fresh_writing: None) -> None:
    from zubair.web import app as webapp

    for said in ("انا بابا", "ان الشمس نجم", "احسنت يا زبير", "اكتب قصيدة"):
        _say(said)
    reply = webapp.STATE.session.turns[-1]
    assert reply.role == "child" and "أ" not in reply.text and "لا اقدر عليه" in reply.text, reply.text
    assert not any(ch in reply.text for ch in "ًٌٍَُِّْ"), "ولا تشكيلَ لمن لا يشكّل"
