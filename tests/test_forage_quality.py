"""«يذهب بعيداً» بعد أن قُيس بمساره الحقيقي على نسخةٍ من دماغ الجوال ١٥ دقيقة (وقياس الأعطال).

ما قِيس وأُصلح، وكلُّ سطرٍ هنا حارسُ رقمٍ لا رأي:

١) **انقطاعُ الشبكة أحرق الفجوات**: دقيقةٌ واحدة بلا شبكةٍ = ٢٨ فجوةً من ١٠٢ استُهلكت بلا أكلٍ ولا
   تنبيه (تنتهي كلُّها في نحو أربع دقائق). فالانقطاعُ لا يُحسب خيبةً.
٢) **صفحةُ توضيحٍ قُبلت تعريفاً**: «الدرقاوة» ← «قد يقصد من «درقاوة»: دوار…» فحُفظ `درقاوه ← دوار`.
٣) **عنوانٌ يمتدّ على الكلمة كيانٌ آخر**: «وقت» ← «وقت المغامرة» (مسلسل رسوم متحركة) فحُفظ
   `وقت ← مسلسل` — يقوله «بظنّي» عن الوقت نفسه.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import newborn

import zubair.brain.brain as brain_module
from zubair.brain.core.forage import graze
from zubair.brain.core.web import WebResult


class Offline:
    """شبكةٌ مقطوعة: كلُّ اتصالٍ يرمي ConnectError كما يفعل الجوال خارج التغطية."""

    def __init__(self, *args, **kwargs) -> None: ...

    async def __aenter__(self):
        raise httpx.ConnectError("offline")

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_انقطاع_الشبكة_لا_يحرق_الفجوات(monkeypatch: pytest.MonkeyPatch) -> None:
    child = await newborn(heritage=True)
    child.appetite.permit(True)
    gaps = child.open_gaps
    assert gaps >= 3

    monkeypatch.setattr(httpx, "AsyncClient", Offline)
    card = await graze(child, child.appetite, rounds=3)

    assert card.offline, "لم يُعرف أنّ الشبكة مقطوعة"
    assert card.kept == 0 and all(bite.offline for bite in card.bites)
    assert len(child.appetite.tried) == 0, f"احترقت {len(child.appetite.tried)} فجوةً بلا أكل"
    assert child.open_gaps == gaps, "نقصت فجواتُه وهو لم يقرأ شيئاً"
    assert "إنترنت" in card.said, card.said


@pytest.mark.asyncio
async def test_الضابط_خيبةٌ_حقيقية_تُحسَب_كما_كانت(monkeypatch: pytest.MonkeyPatch) -> None:
    """مقالةٌ لا وجود لها ليست انقطاعاً: تُحسَب مجرَّبةً فلا تُعاد."""
    child = await newborn(heritage=True)
    child.appetite.permit(True)

    async def missing(topic: str) -> WebResult:
        return WebResult("", f"ويكيبيديا: {topic}", f"لم أجد «{topic}» في ويكيبيديا.")

    monkeypatch.setattr(brain_module, "fetch_topic", missing)
    card = await graze(child, child.appetite, rounds=3)

    assert not card.offline
    assert len(child.appetite.tried) == 3


def _generic_article():
    """مقالةٌ عن **أيّ** موضوعٍ يُسأل عنه: «س هو نوعٌ من الحيوانات الأليفة الصغيرة»."""

    async def fetch(topic: str) -> WebResult:
        return WebResult(
            f"{topic} هو نوع من الحيوانات الأليفة الصغيرة.", f"ويكيبيديا: {topic}", None, title=topic
        )

    return fetch


@pytest.mark.asyncio
async def test_judge_False_يقرأ_ويحفظ_بلا_تدريب_اللوزة_والعقد_القاعدية(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """قِيس: رعيٌّ بعينه ١٥ دقيقة مرّتين — **بلا** `self_judge` لم يتغيّر قصدُ أيٍّ من ٢٠ جملةً عادية،
    و**معه** تغيّرت استجابةُ ٧ منها وسقط `coh-03` («أحسنت» ← «ما وصلني شي عن هيك»)."""
    calls: list[float] = []

    async def spy(self, subject, obj, reward):
        calls.append(reward)
        return 0.0

    monkeypatch.setattr(brain_module.Zubair, "self_judge", spy)
    monkeypatch.setattr(brain_module, "fetch_topic", _generic_article())

    quiet = await newborn(heritage=True)
    quiet.appetite.permit(True)
    card = await graze(quiet, quiet.appetite, rounds=3, judge=False)
    assert card.kept >= 1, "لم يحفظ شيئاً فالاختبارُ بلا معنى"
    assert calls == [], f"استُدعيت self_judge {len(calls)} مرّةً رغم judge=False"

    # الضابط: الافتراضيُّ يُدرّب كما كان (الرعيُ الصامتُ الصغير، والحفظُ بيد الأب)
    trained = await newborn(heritage=True)
    trained.appetite.permit(True)
    await graze(trained, trained.appetite, rounds=3)
    assert calls, "الافتراضيُّ كان يُدرّب ولم يعد"


@pytest.mark.asyncio
async def test_حلقة_يذهب_بعيداً_تمرّ_بـjudge_False(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import contextlib

    import zubair.web.app as app_module

    child = await newborn(heritage=True)
    child.appetite.permit(True)
    seen: list[dict] = []

    async def recorder(mind, appetite, **kwargs):
        seen.append(kwargs)
        raise asyncio.CancelledError  # تُوقف الحلقة بعد أول جولة

    monkeypatch.setattr(app_module, "graze", recorder)
    monkeypatch.setattr(app_module.STATE, "child", child)
    monkeypatch.setattr(app_module.STATE, "session", app_module.Session())
    monkeypatch.setattr(app_module.STATE, "deep_task", None)

    with contextlib.suppress(asyncio.CancelledError):
        await app_module._deep_forage()

    assert seen and seen[0].get("judge") is False, seen


def _fast_deep_loop(monkeypatch: pytest.MonkeyPatch, cards: list):
    """يُشغّل `_deep_forage` الحقيقية على بطاقاتٍ مفروضة بلا انتظار — ويعيد تقدّمَها.

    وحين تنفد البطاقاتُ يُلقى `CancelledError` (كأنّ الأب ضغط «كفى»): فلا حدَّ يقطع الحلقةَ من نفسها، ومن ثمّ يُحرَس **أنها لا تقطع**.
    """
    import asyncio

    import zubair.web.app as app_module

    it = iter(cards)

    async def scripted(mind, appetite, **kwargs):
        card = next(it, None)
        if card is None:
            raise asyncio.CancelledError
        return card

    monkeypatch.setattr(app_module, "graze", scripted)
    monkeypatch.setattr(app_module, "DEEP_ROUND_PAUSE_MS", 0.0)
    monkeypatch.setattr(app_module, "DEEP_IDLE_RETRY_MS", 0.0)
    monkeypatch.setattr(app_module, "DEEP_OFFLINE_RETRY_MS", 0.0)
    monkeypatch.setattr(app_module.STATE, "session", app_module.Session())
    monkeypatch.setattr(app_module.STATE, "deep_task", None)
    return app_module


def _card(kept: int = 0, *, offline: bool = False, bites: int = 1):
    from types import SimpleNamespace

    return SimpleNamespace(kept=kept, offline=offline, bites=(None,) * bites, said="")


@pytest.mark.asyncio
async def test_ولا_يتوقّف_يذهب_بعيداً_من_نفسه_مهما_كثرت_الجولات_العقيمة(monkeypatch: pytest.MonkeyPatch) -> None:
    """حُذف حدُّ «الشبع» (ثلاثون جولةً بلا حفظ) بطلب الأب 2026-09-21: «احذف نظام الشبع وخلّه يتعلّم أكثر». كان يقطعه عند الثلاثين؛
    الآن تمرّ مئتان ولا يقف إلا بـ«كفى» (هنا: `CancelledError` بعد نفاد البطاقات)."""
    import asyncio
    import contextlib

    child = await newborn(heritage=True)
    child.appetite.permit(True)
    app_module = _fast_deep_loop(monkeypatch, [_card(kept=0)] * 200)
    monkeypatch.setattr(app_module.STATE, "child", child)
    assert not hasattr(app_module, "DEEP_DRY_LIMIT"), "حدُّ الشبع حُذف"

    with contextlib.suppress(asyncio.CancelledError):
        await app_module._deep_forage()

    deep = app_module.STATE.session.deep
    assert deep.rounds == 200, deep.rounds
    assert "شبع" not in deep.stopped_reason and deep.stopped_reason == "أوقفه الأب", deep.stopped_reason
    assert not deep.running


@pytest.mark.asyncio
async def test_والانقطاع_لا_يقطعه_ولا_يُحسَب_جولةً_عقيمة(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import contextlib

    child = await newborn(heritage=True)
    child.appetite.permit(True)
    cards = [_card(0)] * 40 + [_card(1)] + [_card(0, offline=True)] * 60 + [_card(0)] * 40
    app_module = _fast_deep_loop(monkeypatch, cards)
    monkeypatch.setattr(app_module.STATE, "child", child)

    with contextlib.suppress(asyncio.CancelledError):
        await app_module._deep_forage()

    assert app_module.STATE.session.deep.rounds == len(cards), app_module.STATE.session.deep.rounds
    assert app_module.STATE.session.deep.kept == 1

def test_ذاكرة_المجرَّب_تتّسع_لكل_فجواته_فلا_تُنسى_وتُعاد() -> None:
    from zubair.brain.core.hunger import Appetite

    appetite = Appetite()
    for i in range(3000):
        appetite.missed(f"كلمة{i}")
    assert len(appetite.tried) == 3000, "نُسيت فجواتٌ فاشلة فعادت تُطلَب في حلقةٍ لا تنتهي"
    assert "كلمة0" in appetite.tried


def _article(text: str, title: str):
    async def fetch(topic: str) -> WebResult:
        return WebResult(text, f"ويكيبيديا: {title}", None, title=title)

    return fetch


#: **نصوصُ ويكيبيديا الحقيقية** كما رجعت (٢٠٢٦-٠٩-١٩) لا مصنوعة — النصوصُ المصنوعة الأولى لم تُعِد العطب
#: (نجحت على الكود الأصلي)، فلم تكن حارساً. وعناوينُ التوضيح فيها بـ«(توضيح)».
REAL_DISAMBIGUATION_TEXT = (
    "الحال مؤنث ويذكرحال : قرية في عزلة القارة، محافظة أبين اليمنية.\n"
    "حاضر: الوقت الذي نعيشه الآن من أحداث ولا يمكننا العودة إليها."
)
REAL_MEASURE_TEXT = (
    "القياس قد يراد به:قياس قياس : عملية تحديد الكميات للأشياء أو الأحداث.\n"
    "قياس القياس أحد مصادر التشريع في المذهب السني"
)
REAL_TIME_TEXT = (
    "وقت المغامرة هو مسلسل رسوم متحركة أمريكي يتألف من عشرة أجزاء من تأليف بيندليتون وارد لكرتون نتورك."
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("word", "title", "text"),
    [
        # بالعنوان: «(توضيح)» — حُفظ `حال ← ويذكرحال` و`قياس ← يراد`
        ("الحال", "حال (توضيح)", REAL_DISAMBIGUATION_TEXT),
        ("القياس", "قياس (توضيح)", REAL_MEASURE_TEXT),
        # وبالمتن وحده إن غاب الوسم من العنوان: كما رجعت «الدرقاوة»، فحُفظ `درقاوه ← دوار`
        (
            "الدرقاوة",
            "درقاوة",
            "قد يقصد من «درقاوة» :درقاوة : دوار تابع لجماعة الريصاني في إقليم الرشيدية، المغرب.",
        ),
        ("القياس", "قياس", REAL_MEASURE_TEXT),
    ],
)
async def test_صفحة_التوضيح_لا_تُقبل_تعريفاً(
    word: str, title: str, text: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    child = await newborn(heritage=True)
    monkeypatch.setattr(brain_module, "fetch_topic", _article(text, title))
    found = await child.look_up(word)
    assert found.fact is None, (found.fact.subject, found.fact.object)


@pytest.mark.asyncio
async def test_عنوان_يمتدّ_على_الكلمة_كيانٌ_آخر(monkeypatch: pytest.MonkeyPatch) -> None:
    child = await newborn(heritage=True)
    monkeypatch.setattr(brain_module, "fetch_topic", _article(REAL_TIME_TEXT, "وقت المغامرة"))
    # «وقت» كما طلبها الرعي (`gap.shown`): الفجوةُ بلا أداة التعريف
    found = await child.look_up("وقت")
    assert found.fact is None, (found.fact.subject, found.fact.object)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("word", "title", "text", "subject"),
    [
        ("الشمس", "الشمس", "الشمس هي النجم المركزي للمجموعة الشمسية.", "شمس"),
        # مفرِّقُ المعنى بين قوسين ليس كلمةً من العنوان: «ذرة (فيزياء)» هي «ذرة»
        ("الذرة", "ذرة (فيزياء)", "الذرة هي جسيم صغير جدا لا يمكن رؤيته بالعين.", "ذره"),
    ],
)
async def test_الضابط_تعريفٌ_صحيح_يُقبَل_كما_كان(
    word: str, title: str, text: str, subject: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    child = await newborn(heritage=True)
    monkeypatch.setattr(brain_module, "fetch_topic", _article(text, title))
    found = await child.look_up(word)
    assert found.fact is not None, found.said
    assert found.fact.subject == subject
