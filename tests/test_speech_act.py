"""نوعُ الكلام شبكةٌ تتعلّم (`core/speech_act.py`): سؤالٌ أم أمرٌ ينفّذه أم غيرُهما — يعرفه بنفسه.

تولد تحسب شروطَها على **كلِّ** تركيبٍ للإشارات، وتطابق الأنماطَ الثابتة التي كانت في الواجهة قبل 2026-09-25 (منقولةً
هنا مواصفةً)، وتزيد عليها الطلبَ غيرَ المباشر وطلبَ المعلومة والأمرَ الذي لا يقدر عليه. ثم تتعلّم من التصحيح: تصحيحٌ
صريحٌ واحدٌ يكفي للجملة بعينها، ولا يمسّ غيرها، ويُحفَظ.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import re
import time

import numpy as np
import pytest

from tests.conftest import newborn
from zubair.brain.core.speech_act import (
    ACTIONS,
    CORRECTION_WINDOW_MS,
    OUTPUTS,
    SIGNALS,
    SpeechActs,
    correction_of,
)

# ————— المواصفة: شروطُ الميلاد بإشاراتها —————


def _spec(s: dict[str, bool]) -> str:
    if s["صريح:ابحث"]:
        return "أمر:ابحث"
    for action in ACTIONS[1:]:
        if s[f"صريح:{action}"] and not s["علامة_استفهام"]:
            return f"أمر:{action}"
    if s["كفاية"] and s["يعمل"] and not s["علامة_استفهام"]:
        return "أمر:توقّف"
    if s["طلب"] and not s["نفي"]:
        for action in ACTIONS:
            if s[f"ضمني:{action}"]:
                return f"أمر:{action}"
    if s["طلب_معلومة"]:
        return "سؤال"
    if s["صريح:قل"] and not s["علامة_استفهام"]:
        return "أمر:قل"
    if s["صريح:لا_أقدر"]:
        return "أمر:لا_أقدر"
    return "سؤال" if s["استفهام"] else "غيره"


def test_تولد_تحسب_شروطها_على_كل_تركيب() -> None:
    net = SpeechActs().net
    fire, first_layer, out = net.layers()
    k, f, r = len(net.rules), len(SIGNALS), len(OUTPUTS)
    x = np.array(list(itertools.product((0.0, 1.0), repeat=f)), dtype=np.float32)
    fired = np.maximum(x @ fire.w.reshape(f, k) + fire.b, 0)
    first = np.maximum(fired @ first_layer.w.reshape(k, k) + first_layer.b, 0)
    got = (first @ out.w.reshape(k, r) + out.b).argmax(axis=1)
    assert np.all(first.sum(axis=1) == 1), "تطلق قاعدةٌ واحدة لا أكثر"
    for row, choice in zip(x, got, strict=True):
        spec = dict(zip(SIGNALS, (bool(v) for v in row), strict=True))
        assert OUTPUTS[choice] == _spec(spec), spec


# ————— والأنماطُ القديمة كما كانت في `web/app.py` —————

_OLD_SEARCH = re.compile(r"^ابحث\s+عن\s+(.+)$")
_OLD_SLEEP = re.compile(
    r"^(?:يلا\s+|هيا\s+)?(?:روح\s+|اذهب\s+)?(?:نم|نام|ارقد)(?:\s+يا\s+زبير|\s+زبير)?"
    r"(?:\s+(?:الآن|الان|هلق|شوي))?\s*[.!،]*$"
)
_OLD_REFLECT = re.compile(
    r"^(?:يلا\s+|هيا\s+)?(?:كلم|ناقش|حاور|حادث)\s+نفسك(?:\s+(?:الآن|الان|هلق|شوي))?\s*[.!،]*$"
    r"|^فكر\s+(?:بصوت\s+(?:عال|مسموع))\s*[.!،]*$"
)
_OLD_DIACRITICS = re.compile(r"[ً-ْٰـ]")


def _old(text: str) -> str:
    if _OLD_SEARCH.match(text):
        return "أمر:ابحث"
    if _OLD_SLEEP.match(text):
        return "أمر:نم"
    return "أمر:فكّر" if _OLD_REFLECT.match(_OLD_DIACRITICS.sub("", text)) else "-"


#: جملُ اختبارات الأنماط القديمة، ودروسٌ وأسئلةٌ وتحياتٌ مما يُقال له كلَّ يوم
OLD_CORPUS = (
    "نام", "نم يا زبير", "يلا نام", "روح نام الآن", "ارقد!", "نام زبير", "هيا نم", "اذهب نم شوي",
    "الولد نام", "نام الولد", "تنام؟", "لا تنام", "نام في البيت", "نامت القطة", "مين نام؟", "نام؟",
    "كلّم نفسك", "كلِّم نفسك", "ناقش نفسك", "يلا كلم نفسك", "حاور نفسك شوي", "فكّر بصوت عال", "فكر بصوت مسموع",
    "كلم نفسك يا حمار", "لا تكلم نفسك", "هو بيكلم نفسه", "شو كلم نفسك؟", "كلم القطة", "ناقش نفسك في الرياضيات",
    "ابحث عن الشمس", "ابحث عن الشمس؟", "ابحث عن مدينة حلب القديمة", "بحثت عن الشمس", "شو ابحث عن",
    "القطة حيوان", "القطة ليست نبات", "الفيل كبير", "شو القطة؟", "وين دمشق؟", "كيفك؟", "مرحبا", "أحسنت",
    "لا، القطة حيوان", "خرجت من البيت", "كل الطيور تطير", "اسمي بابا", "الشمس نجم", "مين أكبر، الفيل ولا القطة؟",
)  # fmt: skip


@pytest.mark.parametrize("text", OLD_CORPUS)
def test_وتطابق_الأنماط_القديمة_عند_الميلاد(text: str) -> None:
    act = SpeechActs().decide(text).act
    assert (act if act in {"أمر:ابحث", "أمر:نم", "أمر:فكّر"} else "-") == _old(text)


# ————— وما زادته: يعرف السؤالَ والأمرَ وإن لم يكونا في صورتهما —————


@pytest.mark.parametrize(
    ("text", "act", "topic"),
    [
        ("هل تقدر تبحث عن الشمس؟", "أمر:ابحث", "الشمس"),
        ("ممكن تدورلي على القمر", "أمر:ابحث", "القمر"),
        ("من فضلك ابحث عن الأسد", "أمر:ابحث", "الأسد"),
        ("يا زبير ابحث عن «الزرافة»", "أمر:ابحث", "الزرافة"),
        ("بدي تنام", "أمر:نم", None),
        ("تعلّم وحدك", "أمر:ادرس", None),
        ("روح تعلم من ويكيبيديا", "أمر:ادرس", None),
        ("توقّف", "أمر:توقّف", None),
        ("قول ماما", "أمر:قل", "ماما"),
        ("اكتب قصيدة", "أمر:لا_أقدر", None),
        ("افتح الباب لو سمحت", "أمر:لا_أقدر", None),
        ("احكيلي عن القطة", "سؤال", "القطة"),
        ("اشرح الجاذبية", "سؤال", "الجاذبية"),
        ("شو القطة؟", "سؤال", None),
        ("شو بتقدر تعمل؟", "سؤال", None),
        ("هل تنام؟", "سؤال", None),
        ("ما بدي تبحث عن شي", "سؤال", None),  # «ما» أوّلاً أداةُ سؤالٍ عند المُدرِك كما كانت — ولا أمرَ مع النفي
        ("القطة حيوان", "غيره", None),
        ("خلاص", "غيره", None),  # لا شيء يعمله فلا شيء يُوقَف
    ],
)
def test_يعرف_السؤال_والأمر_وغيرهما(text: str, act: str, topic: str | None) -> None:
    decision = SpeechActs().decide(text)
    assert decision.act == act, decision.note
    if topic is not None:
        assert decision.topic == topic


def test_والسؤالُ_في_غير_صورته_يُسمَع_في_صورته() -> None:
    acts = SpeechActs()
    assert acts.decide("احكيلي عن القطة").heard_as == "شو القطة؟"
    assert acts.decide("قلي شو القطة").heard_as == "شو القطة؟"
    assert acts.decide("شو الفيل؟").heard_as == "شو الفيل؟"
    assert acts.decide("القطة حيوان").heard_as == "القطة حيوان", "وغيرُ السؤال يُسمَع كما قيل"


def test_وكفى_أمرٌ_بالتوقّف_حين_يعمل_فقط() -> None:
    acts = SpeechActs()
    assert acts.decide("كفى", working=True).act == "أمر:توقّف"
    assert acts.decide("خلاص يا زبير", working=True).act == "أمر:توقّف"
    assert acts.decide("كفى", working=False).act == "غيره"


# ————— قراءةُ التصحيح —————


def test_التصحيحُ_بألفاظه_التامّة_لا_بكلمةٍ_فيه() -> None:
    assert correction_of("هذا سؤال") == ("سؤال", "")
    assert correction_of("لا، هذا سؤال يا زبير") == ("سؤال", "")
    assert correction_of("مو أمر") == ("غيره", "")
    assert correction_of("نفّذ") == ("أمر", "")
    assert correction_of("قصدي ابحث عن القمر") == ("أمر", "ابحث عن القمر")
    for text in ("هذا سؤال حلو", "قصدي القطة", "سؤالك صعب", "القطة حيوان"):
        assert correction_of(text) is None, text


# ————— التعلّم —————


def test_تصحيحٌ_واحد_يعلّمه_الجملةَ_ولا_يمسّ_غيرها() -> None:
    acts = SpeechActs()
    others = ("القطة حيوان", "الكلب بياكل لحم", "ابحث عن الشمس", "نام", "شو القطة؟", "اكتب قصيدة")
    before = {text: acts.decide(text).act for text in others}
    first = acts.heard("القطة بتاكل سمك", at=1000.0)
    assert first.act == "غيره"
    fix = acts.correct("هذا سؤال", at=2000.0)
    assert fix is not None and fix.changed and fix.redo.kind == "سؤال"
    assert fix.redo.heard_as == "القطة بتاكل سمك؟", "ويُعاد الآن سؤالاً"
    again = acts.decide("القطة بتاكل سمك")
    assert again.act == "سؤال" and again.learned
    assert {text: acts.decide(text).act for text in others} == before
    assert acts.correct("هذا سؤال", at=3000.0) is None, "تصحيحٌ واحدٌ لكلامٍ واحد"


def test_ونفّذ_بعد_أمرٍ_ناقص_يعلّمه_الأمرَ_وموضوعَه() -> None:
    acts = SpeechActs()
    first = acts.heard("ابحث الشمس", at=0.0)
    assert first.act == "غيره" and first.hint == "ابحث"
    fix = acts.correct("نفّذ", at=1.0)
    assert fix is not None and fix.redo.act == "أمر:ابحث" and fix.redo.topic == "الشمس"
    assert acts.decide("ابحث الشمس").act == "أمر:ابحث"


def test_وقصدي_يسمّي_الأمرَ_وموضوعَه() -> None:
    acts = SpeechActs()
    acts.heard("جيبلي شي عن الزرافة", at=0.0)
    fix = acts.correct("قصدي ابحث عن الزرافة", at=1.0)
    assert fix is not None and fix.redo.act == "أمر:ابحث" and fix.redo.topic == "الزرافة"
    assert acts.decide("جيبلي شي عن الزرافة").act == "أمر:ابحث"


def test_ومو_أمر_يعيد_الكلامَ_درساً() -> None:
    acts = SpeechActs()
    acts.heard("اكتب الولد الدرس", at=0.0)  # «أكتبُ» فصيحةً لا أمر
    fix = acts.correct("هذا مو أمر", at=1.0)
    assert fix is not None and fix.changed and fix.redo.kind == "غيره"
    assert acts.decide("اكتب الولد الدرس").act == "غيره"
    assert acts.decide("اكتب قصيدة").act == "أمر:لا_أقدر", "والأمرُ الآخرُ بالفعل نفسه يبقى أمراً"


def test_والعامُّ_يُتعلَّم_من_تصحيحاتٍ_متّفقة_لا_من_واحد() -> None:
    """«صلّح» ليست في ألفاظه: يتعلّم أنها أمرٌ لا يقدر عليه من صيغٍ مختلفة — لا من واحدة."""
    acts = SpeechActs()
    t = 0.0
    for text in ("زبط الكرسي", "زبط الباب", "زبط الساعة", "زبط اللعبة"):
        t += 1.0
        acts.heard(text, at=t)
        acts.correct("هذا أمر", at=t)
    assert acts.decide("زبط السيارة").act == "أمر:لا_أقدر"
    fresh = SpeechActs()
    fresh.heard("زبط الكرسي", at=0.0)
    fresh.correct("هذا أمر", at=0.0)
    assert fresh.decide("زبط السيارة").act == "غيره", "تصحيحٌ واحد لا يعمّ"


def test_والتصحيحُ_المتأخّر_لا_يقع_على_شيء() -> None:
    acts = SpeechActs()
    acts.heard("القطة بتاكل سمك", at=0.0)
    assert acts.correct("هذا سؤال", at=CORRECTION_WINDOW_MS + 1) is None
    assert SpeechActs().correct("هذا سؤال", at=0.0) is None, "ولا تصحيحَ بلا كلامٍ قبله"


def test_وما_تعلّمه_يُحفَظ_ويُستعاد() -> None:
    acts = SpeechActs()
    acts.heard("القطة بتاكل سمك", at=0.0)
    acts.correct("هذا سؤال", at=1.0)
    again = SpeechActs()
    again.load(json.loads(json.dumps(acts.save(), ensure_ascii=False)))
    assert again.decide("القطة بتاكل سمك").act == "سؤال"
    for bad in (None, 3, {"signature": 1}):
        SpeechActs().load(bad)


async def test_في_الدماغ_يُحفَظ_مع_دماغه_ولا_يكتب_القرارُ_وحده_شيئاً() -> None:
    z = await newborn(0x5A1, heritage=True)
    before = z.serialize()
    assert z.speech_act("نام").act == "أمر:نم"
    assert z.serialize() == before, "القرارُ وحده لا يكتب في دماغه"
    z.speech_act("القطة بتاكل سمك")
    fix = z.correct_speech_act("هذا سؤال")
    assert fix is not None and fix.changed
    raw = z.serialize()
    again = await newborn(0x5A2, heritage=True)
    await again.adopt(raw)
    assert again.speech_act("القطة بتاكل سمك").act == "سؤال"


def test_القرارُ_سريع() -> None:
    acts = SpeechActs()
    started = time.perf_counter()
    for _ in range(200):
        acts.decide("هل تقدر تبحث عن مدينة حلب القديمة؟")
    assert (time.perf_counter() - started) / 200 < 0.005, "أقلُّ من خمسة أجزاءٍ من الألف في الجملة"


# ————— في الحوار: ينفّذ ما يقدر عليه، ويقول بصدقٍ ما لا يقدر —————


@pytest.fixture
def fresh_acts(awake: None):
    """دماغُ الواجهة يُحفَظ على القرص ويبقى بين التشغيلات: فما تعلّمه تشغيلٌ سابق لا يُقاس عليه هنا."""
    from zubair.brain.core.orthography import Orthography
    from zubair.web import app as webapp

    child = webapp.STATE.require()
    kept, writing = child.speech_acts, child.orthography
    # وعادةُ الكتابة كذلك: رسائلُ الاختبارات بلا همزةٍ ولا تشكيل تُعلّمه أن يكتب بلاهما (`core/orthography.py`) —
    # فمحدِّثُه هنا كاتبٌ بالإملاء المعياري منذ زمن، والكتابةُ لها اختبارُها (`tests/test_orthography.py`)
    standard = Orthography()
    standard.load({"hamzaSeen": 50, "hamzaChances": 50, "markSeen": 50, "markChances": 50})
    child.speech_acts, child.orthography = SpeechActs(), standard
    # ولسانُه كذلك: صار ردُّ «لا يقدر عليه» يتبع لهجةَ محدِّثه (2026-10-25)، ودماغُ الواجهة قد يكون سمع الشاميةَ من اختبارٍ سابق
    broca = child.broca
    dialect = (broca._shami, broca._gulf, broca._egypt, broca._fusha)
    broca._shami = broca._gulf = broca._egypt = broca._fusha = 0
    yield
    child.speech_acts, child.orthography = kept, writing
    broca._shami, broca._gulf, broca._egypt, broca._fusha = dialect


def _say(text: str) -> dict:
    from zubair import android_boot

    body = f'--x\r\nContent-Disposition: form-data; name="text"\r\n\r\n{text}\r\n--x--\r\n'.encode()
    status, _headers, payload = android_boot.request(
        "POST", f"{android_boot.ORIGIN}/api/say", "multipart/form-data; boundary=x", body
    )
    assert status == 200, payload[:300]
    return json.loads(payload)


def _spoken(before: int) -> list[str]:
    from zubair.web import app as webapp

    return [t.text for t in webapp.STATE.session.turns[before:] if t.role == "child"]


def test_في_الحوار_الطلبُ_غيرُ_المباشر_يبحث(fresh_acts: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair.web import app as webapp

    searched: list[str] = []

    async def fake_search(topic: str) -> None:
        searched.append(topic)

    monkeypatch.setattr(webapp, "_do_search", fake_search)
    data = _say("هل تقدر تبحث عن الشمس؟")
    assert data.get("goto") == "read" and searched == ["الشمس"]
    assert webapp.STATE.session.reading.query == "الشمس"


def test_في_الحوار_ما_لا_يقدر_عليه_يقوله_بصدق_ولا_يتعلّمه(fresh_acts: None) -> None:
    from zubair.web import app as webapp

    child = webapp.STATE.require()
    facts = child.metrics.facts
    before = len(webapp.STATE.session.turns)
    data = _say("اكتب قصيدة عن البحر")
    assert not data["bad"]
    spoken = _spoken(before)
    assert len(spoken) == 1 and "لا أقدر عليه" in spoken[0] and "أبحث" in spoken[0], spoken
    assert child.metrics.facts == facts
    assert webapp.STATE.session.turns[-1].trace[0].lobe == "pragmatics", "ويقول في أثره ماذا فهم"


def test_في_الحوار_ما_لا_يقدر_عليه_يقوله_بلهجة_محدِّثه(fresh_acts: None) -> None:
    """كان فصيحاً دائماً ولو كلّمه أبوه بالشامية — يردّ «لا يقدر عليه» بالشامية بعد «ما بعرف» في الحوار نفسه (قِيس 2026-10-25)."""
    from zubair.web import app as webapp

    webapp.STATE.require().broca._shami = 5
    before = len(webapp.STATE.session.turns)
    _say("اكتب قصيدة عن البحر")
    spoken = _spoken(before)
    assert len(spoken) == 1 and "ما بقدر عليه" in spoken[0] and "لا أقدر" not in spoken[0], spoken


def test_في_الحوار_تعلّم_وحدك_ثم_توقّف(fresh_acts: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair.web import app as webapp

    async def idle(*, study: bool = False) -> None:
        try:
            await asyncio.sleep(3600)
        finally:
            webapp.STATE.deep_task = None

    monkeypatch.setattr(webapp, "_deep_forage", idle)
    child = webapp.STATE.require()
    permitted = child.appetite.permitted
    try:
        before = len(webapp.STATE.session.turns)
        _say("تعلّم وحدك")
        assert webapp.STATE.deep_task is not None
        assert _spoken(before) == ["بدأت أتعلّم وحدي — قل «توقّف» متى شئت."]
        before = len(webapp.STATE.session.turns)
        _say("كفى")  # يعمل الآن: فـ«كفى» أمرٌ لا حديث
        assert _spoken(before) == ["وقفت."]
        time.sleep(0.3)
        assert webapp.STATE.deep_task is None
        before = len(webapp.STATE.session.turns)
        _say("توقّف")
        assert _spoken(before) == ["ما كنت أعمل شيئاً أتوقّف عنه."]
    finally:
        if webapp.STATE.deep_task is not None:
            webapp.STATE.deep_task.cancel()
            time.sleep(0.3)
        child.appetite.permit(permitted)


def test_في_الحوار_يتعلّم_من_هذا_سؤال_ويجيب_في_الحال(fresh_acts: None) -> None:
    from zubair.web import app as webapp

    child = webapp.STATE.require()
    _say("الزرافة حيوان")
    _say("الزرافة طويلة")
    before = len(webapp.STATE.session.turns)
    _say("احكيلي عن الزرافة")
    answer = _spoken(before)
    assert answer and "حيوان" in answer[0], answer
    _say("الزرافة بتاكل ورق")
    before = len(webapp.STATE.session.turns)
    _say("هذا سؤال")
    spoken = _spoken(before)
    assert spoken[0].startswith("فهمت — كان سؤالاً"), spoken
    assert len(spoken) == 2, "ويجيبه الآن سؤالاً"
    assert child.speech_act("الزرافة بتاكل ورق").act == "سؤال"
    before = len(webapp.STATE.session.turns)
    _say("هذا سؤال")  # على ما لم يُصحَّح: يعرفه أصلاً
    assert _spoken(before) == ["أعرف أنه سؤال."]
