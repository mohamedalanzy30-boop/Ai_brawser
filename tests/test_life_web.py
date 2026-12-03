"""حياتُه في التطبيق: نبضةٌ يختار فيها ما يفعل، وما يقوله بمبادرته يصل إلى الشاشة وحده (`web/app.py:_live_once`).

والحلقةُ نفسُها موقوفةٌ في الاختبارات (`ZUBAIR_LIFE=off` في `tests/conftest.py`)، فتُنادى النبضةُ هنا مباشرةً — في عملية
التطبيق نفسها كما يفعل الجوال.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import replace

import pytest

from zubair import android_boot
from zubair.brain.core.will import ALONE, NEAR, REVIEW, SHARE, TALKING, Choice
from zubair.web import app as webapp


def _life(count: int) -> dict:
    status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/api/life?count={count}")
    assert status == 200, body.decode("utf-8", "replace")
    return json.loads(body)


def _run(coro):
    return asyncio.run_coroutine_threadsafe(coro, android_boot._loop).result(timeout=30)


def test_أين_محدِّثُه_يُعرَف_من_كتابته_ومن_نظر_شاشته(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webapp.STATE, "touched_at", time.monotonic())
    assert webapp._where() == TALKING, "كتب للتوّ"
    monkeypatch.setattr(webapp.STATE, "touched_at", 0.0)
    monkeypatch.setattr(webapp.STATE, "seen_at", -1e9)
    assert webapp._where() == ALONE, "لا كتب ولا نظر"
    _life(0)
    assert webapp._where() == NEAR, "نظرت شاشتُه إليه فهو معه وإن سكت"


def test_ما_يقوله_بمبادرته_يُلحَق_بالحوار_وتجلبه_الشاشة(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    child = webapp.STATE.require()
    monkeypatch.setattr(webapp.STATE, "touched_at", 0.0)
    child.will.awaiting = None
    # ودماغُ التطبيق محفوظٌ على القرص بين الجلسات: ما بقي فيه من أسئلةٍ يُنسى هنا ليُسأل هذا بعينه
    child.will.questions.clear()
    child.will.asked.clear()
    child.will.note_question("ما الكائن؟")

    def choose(*_args, **_kwargs) -> Choice:
        return Choice("معه|-|سؤال", "يسأل", ("يفكّر", "يستريح", "يسأل"), None)

    monkeypatch.setattr(child, "will_choose", choose)
    shown = len(webapp.STATE.session.turns)
    event = _run(webapp._live_once())
    assert event.said == "ما الكائن؟"
    turn = webapp.STATE.session.turns[-1]
    assert turn.role == "child" and turn.kind == "initiative" and turn.text == "ما الكائن؟"
    fresh = _life(shown)
    assert fresh["count"] == shown + 1 and len(fresh["turns"]) == 1
    assert "ما الكائن؟" in fresh["turns"][0] and "بادر بها" in fresh["turns"][0]
    assert _life(fresh["count"])["turns"] == [], "وما عند الشاشة لا يُعاد"


def test_ولا_يتعلّم_من_الشبكة_ومحدِّثُه_يكتب(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    child = webapp.STATE.require()
    seen: dict[str, object] = {}

    def choose(*_args, **kwargs) -> Choice:
        seen.update(kwargs)
        return Choice("يحادثه|-|-", "يستريح", ("يفكّر", "يستريح"), None)

    monkeypatch.setattr(child, "will_choose", choose)
    monkeypatch.setattr(webapp.STATE, "touched_at", time.monotonic())
    _run(webapp._live_once())
    assert seen["where"] == TALKING and seen["can_study"] is False


def test_وتبويب_دماغه_يُري_ما_يدور_في_رأسه(awake: None) -> None:
    child = webapp.STATE.require()
    choice = Choice("وحده|-|-", "يفكّر", ("يفكّر", "يستريح"), None)
    _run(child.will_act(choice))
    status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/?tab=brain")
    page = body.decode("utf-8", "replace")
    assert status == 200 and "ما يدور في رأسه" in page and "يفكّر" in page


def test_والمشاركة_بلا_خبرٍ_لا_تقول_شيئاً(awake: None) -> None:
    child = webapp.STATE.require()
    child.will.news.clear()
    child.will.awaiting = None
    event = _run(child.will_act(Choice("معه|-|-", SHARE, (SHARE,), None)))
    assert event.said is None and child.will.awaiting is None


# ————— حياتُه على الجوال (2026-10-01): الحالُ والاختياراتُ والنافذةُ، كما يناديها الجسر والشاشة —————


def test_حالُ_حياته_تُقرأ_واختياراتُه_تُحفَظ_وتُعاد(awake: None) -> None:
    status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/api/life/state")
    assert status == 200
    state = json.loads(body)
    # خارجُ الجوال: بيئةٌ افتراضية مسموحة، ولا نافذةَ صيانة، والافتراضُ «لا يعيش دائماً» حتى يُقاس
    assert state["known"] is False and state["can_study"] is True and state["maintenance"] is False
    assert state["always"] is False and state["cellular"] is False
    assert state["study_gap_s"] == 600 and state["pulse_s"] == 60

    def policy(**fields: str) -> dict:
        payload = "&".join(f"{k}={v}" for k, v in fields.items()).encode()
        status, _h, body = android_boot.request(
            "POST", f"{android_boot.ORIGIN}/api/life/policy", "application/x-www-form-urlencoded", payload
        )
        assert status == 200, body.decode("utf-8", "replace")
        return json.loads(body)

    try:
        data = policy(cellular="1")
        assert "بيانات الجوال" in (data["toast"] or "")
        assert webapp.STATE.settings.cellular is True and webapp.STATE.settings.always is False
        assert 'data-cellular="1"' in data["panel"], "اللوحةُ تعود مبنيّةً بالاختيار الجديد"
        # وتُحفَظ في التخزين تحت مفتاحها فيقرأها Kotlin من الملفّ نفسه
        raw = _run(webapp.STATE.storage.read(webapp.LIFE_SETTINGS_KEY))  # type: ignore[union-attr]
        assert raw is not None and json.loads(raw) == {"always": False, "cellular": True}
        data = policy(always="1")
        assert webapp.STATE.settings.always is True
        assert "يعيش دائماً" in (data["toast"] or "")
    finally:
        policy(always="0", cellular="0")
        assert webapp.STATE.settings == webapp.LifeSettings()


def test_كفى_من_الإشعار_يوقف_التعلّمَ_ويُطفئ_يعيش_دائماً(awake: None) -> None:
    webapp.STATE.settings.always = True
    status, _h, body = android_boot.request("POST", f"{android_boot.ORIGIN}/api/life/stop")
    assert status == 200 and body.decode("utf-8") == "وقف."
    assert webapp.STATE.settings.always is False
    assert webapp.STATE.deep_task is None or webapp.STATE.deep_task.done()


def test_نافذةُ_الصيانة_لا_تفعل_شيئاً_خارج_الجوال(awake: None) -> None:
    assert webapp.STATE.policy.maintenance is False
    assert _run(webapp._maintain_once()) is None
    assert webapp.STATE.deep_task is None and webapp.STATE.deep_auto is False


def test_والشاشةُ_المطفأةُ_تجعله_وحده_فوراً(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair.brain.core.environment import Environment

    monkeypatch.setattr(webapp.STATE, "touched_at", 0.0)
    monkeypatch.setattr(webapp.STATE, "seen_at", time.monotonic())
    assert webapp._where() == NEAR, "نظرت شاشتُه إليه للتوّ"
    dark = Environment.parse('{"battery": 50, "screen_on": false}')
    monkeypatch.setattr(webapp.STATE, "environment", dark)
    assert webapp._where() == ALONE, "والشاشةُ مطفأة: لا أحد يراه"


def test_الجسرُ_يكتب_ما_تأجّل_ويوقظ_حياته(awake: None) -> None:
    """`flush` تكتب على حلقة الدماغ من خيط Kotlin، و`poke` يرفع حدثَ الإيقاظ عليها.

    وحلقةُ الحياة — إن كانت تعمل — تلتقط الحدثَ وتُطفئه في اللحظة نفسها، فيُقاس على حدثٍ جديدٍ لا ينتظره أحد.
    """
    assert android_boot.flush() is True
    old = webapp.STATE.wake
    fresh = _run(_fresh_wake())
    try:
        android_boot.poke()
        deadline = time.monotonic() + 2
        while not fresh.is_set() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert fresh.is_set(), "poke لم يصل الحلقة"
    finally:
        webapp.STATE.wake = old


def _bare(text: str) -> str:
    return re.sub(r"[\u064b-\u0652]", "", text)


async def _fresh_wake() -> asyncio.Event:
    event = asyncio.Event()
    webapp.STATE.wake = event
    return event


# ————— الدبقيّات من الشاشة: يراجع بضغطة، ويُرجع ما حُجر خطأً، ومحفِّزٌ صلب يتخطّى الإرادة —————


def _post(path: str, **fields: str) -> tuple[int, dict]:
    body = "&".join(f"{k}={v}" for k, v in fields.items()).encode("utf-8")
    status, _h, raw = android_boot.request(
        "POST", f"{android_boot.ORIGIN}{path}", "application/x-www-form-urlencoded", body
    )
    return status, json.loads(raw) if raw.startswith(b"{") else {}


def test_تقريرُ_الدبقيّات_فارغٌ_قبل_أوّل_مراجعة_ثم_يمتلئ_بضغطة(awake: None) -> None:
    from zubair.brain.core import glia

    child = webapp.STATE.require()
    child.glia = glia.GliaState()
    status, _h, raw = android_boot.request("GET", f"{android_boot.ORIGIN}/api/glia/report")
    assert status == 200
    before = json.loads(raw)
    assert before["report"] is None and before["quarantine"] == [] and before["reviews"] == 0

    status, reply = _post("/api/glia/run")
    assert status == 200 and reply["toast"].startswith("المراجعة")
    assert child.glia.reviews == 1 and child.glia.last_report is not None
    assert child.glia.last_report.exam is not None and child.glia.last_report.exam.invented == 0
    assert "glia-card" in reply["panel"]
    status, _h, raw = android_boot.request("GET", f"{android_boot.ORIGIN}/api/glia/report")
    after = json.loads(raw)
    assert after["reviews"] == 1 and after["report"]["exam"]["invented"] == 0


def test_ما_حُجر_يُرجَع_أو_يُنسى_بضغطة_ولا_فهرسَ_خارج_القائمة(awake: None) -> None:
    from zubair.brain.core import glia

    child = webapp.STATE.require()
    child.glia.quarantine.clear()
    child.glia.quarantine.append(glia.Quarantined("الكركدن", "جنس", "حيوان", glia.WHY_GENUS, "", 1.0, 0.6))
    child.glia.quarantine.append(glia.Quarantined("وهران", "جنس", "ثاني", glia.WHY_GENUS, "", 1.0, 0.6))
    assert child.parietal.lookup("الكركدن") is None

    status, reply = _post("/api/glia/restore", index="9")
    assert status == 200 and reply["bad"] is True

    status, reply = _post("/api/glia/restore", index="0")
    assert status == 200 and reply["bad"] is False
    fact = child.parietal.lookup("الكركدن")
    assert fact is not None and fact.object == "حيوان" and fact.taught_by == "أبوه", "رجّعها شهادةٌ من الأب"
    assert reply["toast"].startswith("أرجعتُها كلامَك")
    assert len(child.glia.quarantine) == 1 and child.glia.quarantine[0].subject == "وهران"

    status, reply = _post("/api/glia/forget", index="0")
    assert status == 200 and reply["bad"] is False
    assert child.glia.quarantine == [] and child.parietal.lookup("وهران") is None
    child.parietal.retract("الكركدن", "جنس", "حيوان")


def test_محفِّزٌ_صلبٌ_معلَّق_يُراجَع_في_النبضة_التالية_لا_بالإرادة(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zubair.brain.core.environment import Policy

    child = webapp.STATE.require()
    reviews = child.glia.reviews
    child.glia.pending.add("وزنٌ معطوب")
    monkeypatch.setattr(webapp.STATE, "policy", Policy.permissive())
    said = _run(webapp._maintain_once())
    assert said is not None and said.startswith("المراجعة")
    assert child.glia.reviews == reviews + 1 and not child.glia.pending
    assert child.will.deeds[-1].action == REVIEW and child.will.deeds[-1].text == said
    # والبيئةُ التي تمنع المراجعة (بطاريةٌ دون عتبتها) تُبقي المحفِّزَ معلَّقاً إلى نبضةٍ تُجيزها
    child.glia.pending.add("وزنٌ معطوب")
    blocked = replace(Policy.permissive(), can_review=False)
    monkeypatch.setattr(webapp.STATE, "policy", blocked)
    assert _run(webapp._maintain_once()) is None and child.glia.pending
    child.glia.pending.clear()


def test_نافذةُ_الصيانة_تبدأ_بمراجعةٍ_إن_حان_وقتُها_وما_غيّرته_يُسجَّل_ولا_يُقال(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zubair.brain.core.environment import Policy
    from zubair.brain.core.reading import READ_SOURCE

    child = webapp.STATE.require()
    child.glia.last_review_ms = 0.0
    child.glia.pending.clear()
    child.parietal.learn_fact("وهران", "ثاني", child.ticks, READ_SOURCE, "جنس")
    turns = len(webapp.STATE.session.turns)
    monkeypatch.setattr(webapp.STATE, "policy", replace(Policy.permissive(), maintenance=True))
    said = _run(webapp._maintain_once())
    assert said is not None and "حجرتُ 1" in said
    assert child.parietal.lookup("وهران") is None and child.will.deeds[-1].action == REVIEW
    # ولا دورَ في الحوار: كان «راجعت حالي: حجرتُ 1…» يُقال بمبادرته — عبارةٌ عن مراجعة ذاته (مبدأ «لا تمثيل»، 2026-10-18)
    assert len(webapp.STATE.session.turns) == turns
    assert "حجرتُ 1" in child.will.deeds[-1].text, "ويُسجَّل في «ما يدور في رأسه»"
    assert not child.glia.due(time.time() * 1000), "ومراجعةٌ للتوّ لا تُعاد في النبضة التالية"
    child.glia.quarantine.clear()


def test_كلُّ_نبضةٍ_صفٌّ_في_سجلّ_لياليه_ويُقرأ_من_الشاشة(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair.brain.core.environment import Environment
    from zubair.brain.core.nightlog import NightLog
    from zubair.brain.core.will import LifeEvent

    child = webapp.STATE.require()
    monkeypatch.setattr(webapp.STATE, "nightlog", NightLog())
    dark = Environment.parse('{"battery": 77, "charging": false, "screen_on": false}')
    monkeypatch.setattr(webapp.STATE, "environment", dark)
    _run(webapp._record_pulse(LifeEvent("يفكّر", None, "فكرة", None, ("يفكّر",)), None))
    _run(webapp._record_pulse(None, "نام فثبّت 3"))
    rows = webapp.STATE.nightlog.rows
    assert len(rows) == 2 and rows[0].battery == 77 and not rows[0].screen_on and rows[0].action == "يفكّر"
    assert rows[1].slept and rows[1].action == "نام فثبّت 3" and rows[1].lessons == child.lessons
    status, _h, body = android_boot.request("GET", f"{android_boot.ORIGIN}/api/life/log")
    assert status == 200
    payload = json.loads(body)
    assert len(payload["rows"]) == 2 and payload["nights"] == [], "نبضتان ليستا ليلة"
    state = _life_state()
    assert state["nights"] == []
    # والبطاقةُ تقول إنه لم تُقَس ليلةٌ بعد
    assert "لم تُقَس ليلةٌ بعد" in _run(webapp._panel("brain"))
    assert android_boot.flush() is True, "والجسرُ يكتب السجلَّ مع الدماغ"


def _life_state() -> dict:
    status, _h, body = android_boot.request("GET", f"{android_boot.ORIGIN}/api/life/state")
    assert status == 200
    return json.loads(body)


def test_بطاقةُ_نموّ_شبكاته_تُعرَض_بحجم_كلِّ_شبكةٍ_ولماذا_لا_تنمو(awake: None) -> None:
    panel = _run(webapp._panel("growth"))
    assert 'id="neuro-card"' in panel and "نموّ شبكاته" in panel
    assert "العُقد القاعدية" in panel and "القشرة المدارية الجبهية" in panel
    assert "←" in panel, "حجمُ الشبكة يُعرَض"
