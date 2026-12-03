"""————— اختبار الواجهة: أن تُرسَم القوالبُ كلُّها فعلاً —————

لم يكن في المشروع اختبارٌ واحد يرسم قالباً. وثمنُ ذلك دُفع على الجهاز لا هنا:
سطرٌ في `growth.html` يقرأ `mood.dominant.value` وليس في `Dominant` حقلٌ بهذا
الاسم — فسقط تبويب «نموّه» بالحال ٥٠٠ عند الأب، ومرّت الاختبارات كلُّها.

ولمَ مرّت: لأن الفرع لا يُرسَم إلا إذا كان لزبير **شعورٌ غالب**، وهو هادئٌ
أكثر الوقت. فالفرع الأندر هو الذي كُشف أوّلاً — وهذه سنّةُ العطب لا شذوذه.

فيُرسَم هنا كلُّ تبويب، ويُجبَر الشعور الغالب على الظهور صراحةً.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from zubair import android_boot
from zubair.brain.core.web import WebResult
from zubair.brain.lobes.emotion import BASIC_EMOTIONS
from zubair.web import app as webapp
from zubair.web.faces import face


def _page(query: str = "") -> str:
    status, headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/{query}")
    text = body.decode("utf-8", "replace")
    assert status == 200, f"{status}: {text[:400]}"
    assert "application/json" not in json.loads(headers).get("content-type", "")
    return text


@pytest.mark.parametrize("tab", ["chat", "read", "growth", "brain", "hunger"])
def test_كلُّ_تبويبٍ_يُرسَم(awake: None, tab: str) -> None:
    page = _page(f"?tab={tab}")
    assert "زبير" in page
    # صفحةُ خطأ Starlette تحمل هذا، وصفحةُ زبير لا تحمله
    assert "Traceback" not in page


def test_وتبويبٌ_مجهولٌ_يعود_إلى_الحوار(awake: None) -> None:
    assert "كلّم زبير" in _page("?tab=لا-شيء")


def test_ونموّه_يُرسَم_وله_شعورٌ_غالب(awake: None) -> None:
    """الفرعُ الذي سقط على الجهاز — يُجبَر على الظهور هنا.

    ويُبلَغ الشعورُ من داخله لا من حوارٍ يُرجى أن يُغضبه: الغرض رسمُ الفرع لا
    اختبارُ الفصّ نفسه، وله اختباراته في `test_emotion.py`.
    """
    child = webapp.STATE.require()
    emotion = child.emotion
    before = dict(emotion._basic)
    try:
        emotion._basic["سعادة"] = 0.95
        dominant = emotion.feelings.dominant
        assert dominant is not None, "صار له شعورٌ غالب"
        # ولا يُفرَض أيُّ شعورٍ يغلب: رفعُ السعادة قد يُخرج **الفخر** غالباً،
        # لأنه سعادةٌ منسوبةٌ إلى نفسه. والمقصود رسمُ الفرع لا حكمُ الفصّ.

        page = _page("?tab=growth")
        assert "أقوى ما فيه الآن" in page
        # الوجه لا الاسم: الاسم انتقل إلى `title`
        assert face(dominant.name, dominant.intensity) in page, "وجهُ الغالب بشدّته"
        assert f'title="{dominant.name}"' in page, "والاسم باقٍ لمن يقرأ بقارئ شاشة"
    finally:
        emotion._basic.clear()
        emotion._basic.update(before)


def test_ولكلّ_شعورٍ_وجهٌ_في_الصفحة(awake: None) -> None:
    """عشرةُ أسطر، وفي كلٍّ وجهٌ واسمٌ مخفيّ — لا سطرَ يخرج فارغاً."""
    page = _page("?tab=growth")
    for name in BASIC_EMOTIONS:
        assert f'title="{name}"' in page, f"سطرُ {name} حاضر"
    assert "❔" not in page, "ولا شعورَ بلا وجه"


def test_ولكلّ_فصٍّ_أيقونةٌ_في_الصفحة(awake: None) -> None:
    """أربعةٌ وعشرون فصّاً في تبويب «دماغه»، ولكلٍّ أيقونةٌ مختارة على وظيفته
    الحقيقية — فصٌّ جديدٌ يُضاف ولم يُذكر في `LOBE_ICONS` يخرج بعلامة استفهام
    ظاهرة (`LOBE_ICON_UNKNOWN`) لا أيقونةً باهتة تُخفي النقص."""
    child = webapp.STATE.require()
    for lobe in child.lobes:
        assert lobe.name in webapp.LOBE_ICONS, f"لا أيقونة لِـ{lobe.name}"
    page = _page("?tab=brain")
    assert webapp.LOBE_ICON_UNKNOWN not in page, "ولا فصّ بلا أيقونة"


def test_بطاقة_الحواسّ_مخفيّةٌ_في_القالب_ولا_يرفع_إخفاءَها_غيرُ_الجسر(awake: None) -> None:
    """السمع واللمس لا يبلغهما إلا `Senses.kt` عبر `ZubairBridge`. فالبطاقة تخرج من
    بايثون `hidden` دائماً (على الحاسوب لا جسرَ فلا حواسَّ تُعرَض)، و`app.ts:bindSenses`
    وحده يرفع الإخفاءة إن وُجد الجسر."""
    page = _page("?tab=brain")
    assert 'id="senses-card" hidden' in page
    assert 'data-sense="ear"' in page and 'data-sense="body"' in page
    # والصفحةُ تقول ما يُحفَظ وما لا يُحفَظ — الصوتُ لا يُخزَّن
    assert "لا يُحفَظ ولا يخرج من الجهاز" in page
    js = (Path(webapp.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert "sensesState" in js and "__zubairSenses" in js


def test_الترويسة_صفٌّ_واحدٌ_بلا_شارات_ولا_سطر_تبويب(awake: None) -> None:
    """قال الأب (2026-09-20): «الشريط العلوي سميك للغاية بلا فائدة» — كان ١٠٥ بكسلات: صفٌّ فيه الاسم والمصباح، وتحته
    سطرُ التبويب، وتحته شاراتُ (كلمات/حقائق/وحدة). صار صفّاً واحداً؛ وأرقامُه في «نموّه» لا تُفقَد."""
    page = _page()
    header = page.split("<header", 1)[1].split("</header>", 1)[0]
    assert 'class="chips"' not in header and 'id="tagline"' not in header
    assert 'class="brand"' in header and 'id="lamp"' in header and 'id="theme"' in header
    assert "كلمة" in _page("?tab=growth"), "أرقامه في تبويب «نموّه»"


def test_الحوار_يلتصق_بآخره_والتبويبات_تغيب_أثناء_الكتابة() -> None:
    """عيبان رآهما الأب على الجوال: (١) يُرسل فلا ينزل الحوار إلى آخره فتُحجَب رسالتُه — لأن ارتفاعه يتغيّر بعد
    التمرير الوحيد (الكيبورد يُغلق ثم يُفتح)، فصار للتمرير نافذةُ التصاقٍ تتبع الحجم؛ (٢) شريطُ التبويبات يقع
    بين حقل «كلّم زبير» والكيبورد. ولا متصفّحَ هنا، فالحارسُ على الشيفرة المبنيّة: أن `app.js` (الناتج) يحمل الدالّتين
    وأن CSS يحمل قاعدةَ الإخفاء. وسلوكُهما قِيس في متصفّحٍ بحجم الجوال (CLAUDE.md، الواجهة 2026-09-20)."""
    static = Path(webapp.__file__).parent / "static"
    js = (static / "app.js").read_text(encoding="utf-8")
    ts = (static.parent / "static-src" / "app.ts").read_text(encoding="utf-8")
    for name in ("stickToEnd", "followEnd", "syncTyping"):
        assert name in js, f"`{name}` غائبة عن app.js — أُعيد بناؤه (`npm run build` في static-src)؟"
        assert name in ts
    assert "ResizeObserver" in js and "focusin" in js
    # (٣) «زر الإرسال لا يعمل من أول مرة»: عودةُ التبويبات عند فقد التركيز تُزيح الزرَّ ٧١ بكسلاً تحت الإصبع فتفوت النقرة
    assert "pressingUntil" in js and "onmousedown" in js, "حارسُ النقرة الأولى غاب عن app.js"
    assert "html.typing .tabs" in (static / "styles.css").read_text(encoding="utf-8")


# ————— يذهب بعيداً: أوّل اختبارٍ على مستوى المسار لتبويب «جوعه» —————
#
# لم يكن لأيّ مسارٍ تحت `/api/hunger/*` اختبارٌ على مستوى HTTP من قبل — هذان
# المساران الجديدان أوّل من يُختبَر هنا، لا آخر من يبقى بلا اختبار.


async def _no_network(topic: str) -> WebResult:
    """بديلٌ عن `fetch_topic` يعيد فوراً بلا اتصال — لا لأنه غير موجود، بل
    كي لا تلمس هذه الاختبارات الشبكة الحقيقية أثناء عملها في الخلفية."""
    return WebResult("", "", "لا اتصال هنا", offline=True)


def _post(path: str) -> dict:
    status, _headers, body = android_boot.request(
        "POST", f"{android_boot.ORIGIN}{path}", "multipart/form-data; boundary=x", b"--x--\r\n"
    )
    assert status == 200, body.decode("utf-8", "replace")
    return json.loads(body)


def test_يذهب_بعيداً_يبدأ_ويوقفه_الأب(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """يبدأ بضغطة، ولا يبدأ مهمّةً ثانية فوق الأولى، ويتوقّف فعلاً بـ«كفى»."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", _no_network)
    child = webapp.STATE.require()
    child.appetite.permit(True)
    try:
        started = _post("/api/hunger/deep_start")
        assert not started["bad"], started["toast"]
        assert webapp.STATE.deep_task is not None

        again = _post("/api/hunger/deep_start")
        assert again["bad"], "هو أصلاً يبحث — لا يبدأ مهمّةً ثانية فوقها"

        stopped = _post("/api/hunger/deep_stop")
        assert not stopped["bad"]
        time.sleep(0.3)  # يُعطى دورَ الحلقة فرصةً ليُنفَّذ الإلغاء فعلاً
        assert webapp.STATE.deep_task is None, "توقّف فعلاً لا طلباً معلَّقاً فقط"
    finally:
        if webapp.STATE.deep_task is not None:
            webapp.STATE.deep_task.cancel()
        child.appetite.permit(False)


def _post_fields(path: str, **fields: str) -> dict:
    body = b"".join(
        f'--x\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    ) + b"--x--\r\n"
    status, _headers, payload = android_boot.request(
        "POST", f"{android_boot.ORIGIN}{path}", "multipart/form-data; boundary=x", body
    )
    assert status == 200, payload.decode("utf-8", "replace")
    return json.loads(payload)


def test_زرٌّ_واحدٌ_يتعلّم_وحده_لا_يُعطَّل_بلا_إذن_والقديمةُ_حُذفت(awake: None) -> None:
    """شكوى الأب (2026-09-20): «زر دعه يذهب بعيداً لا يعمل» — كان `disabled` بصمتٍ حين يغيب الإذن. ثم طلب (2026-09-21) حذفَ
    المكرَّر وأن يعمل تلقائياً: صار زرٌّ واحد («اتركه يتعلّم وحده») ضغطتُه هي الإذن ونصُّه مكتوبٌ فوقه، وحُذفت «اتركه يبحث الآن»
    و«تعلّم» و«دعه يذهب بعيداً» وزرُّ «ائذن له». هذا يحرس القالب؛ وسلوكُ الضغطة قِيس بمعاينة."""
    child = webapp.STATE.require()
    assert not child.appetite.permitted
    page = _page("?tab=hunger")
    tag = page.split('id="roam-start"', 1)[1].split(">", 1)[0]
    assert "disabled" not in tag, "زرٌّ معطَّلٌ لا يقول لمَ"
    assert 'data-permitted="0"' in tag
    assert "ضغطُك على الزرّ هو إذنُك" in page, "الإذنُ مكتوبٌ فوق الزرّ لا مخفيّ"
    for gone in ("deep-start", "study-start", 'id="graze"', "ائذن له"):
        assert gone not in page, f"{gone}: زرٌّ مكرَّرٌ حُذف"
    # قِيس على الجوال 2026-09-21: نجمتان مزدوجتان (`**`) في نصّ القالب ظهرتا حرفياً — Jinja لا يفهم Markdown
    body = page.split('id="roam-card"', 1)[1].split('id="bites"', 1)[0]
    assert "**" not in body, "علامةُ Markdown حرفيةٌ في نصّ البطاقة"
    # و«اسحب الإذن» لا يظهر إلا والإذنُ مرفوع
    assert 'id="permit"' not in page
    child.appetite.permit(True)
    try:
        assert 'id="permit"' in _page("?tab=hunger") and "اسحب الإذن" in _page("?tab=hunger")
    finally:
        child.appetite.permit(False)


def test_لا_زرَّ_نوم_ولا_جملٌ_مقترحةٌ_مكرَّرة(awake: None) -> None:
    """حُذف زرُّ «نَم يا زبير» (النومُ بكلمة «نام» في الحوار)، وكانت الجملُ المقترحة تظهر مرّتين معاً في أول جلسة.
    (وزرّا «أحسنت/خطأ» عادا بقرار الأب 2026-10-16 — حارسُهما `tests/test_verdict_stage1.py`.)"""
    growth = _page("?tab=growth")
    assert 'id="sleep"' not in growth and "«نام»" in growth
    js = (Path(webapp.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert "'sleep'" not in js and "'graze'" not in js
    chat = _page("?tab=chat")
    assert chat.count('data-say="القطة حيوان"') <= 1, "الجملُ المقترحةُ مرّتان"


def test_نام_في_الحوار_تنوّمه_ولا_تُقرأ_جملةٌ_فيها_نام_أمراً(awake: None) -> None:
    """بطلب الأب: «الذي ينام بس كلّمتُه في الشات نام ينام». **الرسالةُ كلُّها** الأمر — «الولد نام» تعليمٌ كما كان."""
    from zubair.brain.core.speech_act import SpeechActs

    acts = SpeechActs()  # نوعُ الكلام يعرفه بنفسه (`core/speech_act.py`) — وقائمتا النمط القديم حارستان عليه
    for text in ("نام", "نم يا زبير", "يلا نام", "روح نام الآن", "ارقد!"):
        assert acts.decide(text).act == "أمر:نم", text
    for text in ("الولد نام", "نام الولد", "تنام؟", "لا تنام", "نام في البيت", "نامت القطة", "مين نام؟"):
        assert acts.decide(text).act != "أمر:نم", f"«{text}» ليست أمراً"

    child = webapp.STATE.require()
    before = len(webapp.STATE.session.turns)
    data = _post_fields("/api/say", text="نام")
    assert not data["bad"], data
    turns = webapp.STATE.session.turns[before:]
    assert [t.role for t in turns] == ["father", "child"], turns
    assert turns[-1].text.startswith("نمت."), turns[-1].text
    assert webapp.STATE.session.last_sleep and str(child.metrics.facts) in webapp.STATE.session.last_sleep


def test_تعلّم_لا_يبدأ_بلا_مدوّنةٍ_محلية_ويقول_لماذا(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    child = webapp.STATE.require()
    monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": False, "mb": 0, "why": "ملف المدوّنة غير موضوع"})
    child.appetite.permit(True)
    try:
        data = _post_fields("/api/hunger/deep_start", mode="study")
        assert data["bad"] and "غير موضوع" in data["toast"], data
        assert webapp.STATE.deep_task is None
        # و«يذهب بعيداً» العاديّ لا يتأثّر بغياب المدوّنة
        monkeypatch.setattr("zubair.brain.brain.fetch_topic", _no_network)
        assert not _post_fields("/api/hunger/deep_start", mode="deep")["bad"]
    finally:
        if webapp.STATE.deep_task is not None:
            webapp.STATE.deep_task.cancel()
            time.sleep(0.3)
        child.appetite.permit(False)


def test_الضغطة_الثانية_ترفع_الإذن_في_طلب_البدء_نفسه_وبعد_التحقّق(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`allow=1` هو إذنُ الأب (ضغطتُه الثانية). ولا يُرفَع إن كانت المهمّة لن تبدأ أصلاً (لا مدوّنة) — وإلا بقي الإذنُ
    مرفوعاً بلا أن يبدأ شيء؛ ويُرفَع إن بدأت."""
    child = webapp.STATE.require()
    assert not child.appetite.permitted
    monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": False, "mb": 0, "why": "لا مدوّنة"})
    refused = _post_fields("/api/hunger/deep_start", mode="study", allow="1")
    assert refused["bad"] and not child.appetite.permitted, "إذنٌ رُفع ثم فشلت المهمّة"

    monkeypatch.setattr("zubair.brain.brain.fetch_topic", _no_network)
    try:
        started = _post_fields("/api/hunger/deep_start", mode="deep", allow="1")
        assert not started["bad"] and child.appetite.permitted, started
    finally:
        if webapp.STATE.deep_task is not None:
            webapp.STATE.deep_task.cancel()
            time.sleep(0.3)
        child.appetite.permit(False)


def test_يتعلّم_سريعاً_بلا_سقف_ولا_شبع_ويقف_حين_يُتمّ_الفهرس(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """المهمّةُ نفسُها بوتيرةٍ سريعة، **بلا سقفِ جولات** (حُذف بعد دمج الزرّين، 2026-09-21) **ولا حدِّ شبع** (حُذف بطلب الأب):
    تستمرّ ما دامت فجواتُه أو منهجُ المدوّنة يمدّانها، وتقف حين لا يبقى فيهما شيءٌ وتقول ذلك — ولا تنتظر ثانيتين بين الجولات."""
    import asyncio
    from types import SimpleNamespace

    calls = {"n": 0}
    found_rounds = 12  # عددٌ لا يعني شيئاً: المقصودُ أنها لا تقف عند عددٍ ثابت ولا عند جولاتٍ عقيمة

    async def fake_graze(_child, _appetite, *, rounds: int = 1, judge: bool = True, topics=None, accept=None):
        calls["n"] += 1
        found = calls["n"] <= found_rounds
        bites = [SimpleNamespace(why='x')] if found else []
        return SimpleNamespace(kept=1 if found else 0, found=1 if found else 0, bites=bites, said=f"جولة {calls['n']}", offline=False)

    async def no_topics(_child, _count):
        return []

    monkeypatch.setattr(webapp, "graze", fake_graze)
    monkeypatch.setattr(webapp, "_corpus_gaps", no_topics)
    monkeypatch.setattr(webapp, "STUDY_ROUND_PAUSE_MS", 1.0)
    monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": True, "mb": 900, "why": ""})
    assert not hasattr(webapp, "STUDY_MAX_ROUNDS") and not hasattr(webapp, "DEEP_DRY_LIMIT"), "السقفُ والشبعُ حُذفا"
    child = webapp.STATE.require()
    child.appetite.permit(True)
    try:
        started = time.monotonic()
        future = asyncio.run_coroutine_threadsafe(webapp._deep_forage(study=True), android_boot._loop)
        future.result(timeout=20)
        elapsed = time.monotonic() - started
    finally:
        child.appetite.permit(False)
    deep = webapp.STATE.session.deep
    assert deep.mode == "study" and deep.rounds == found_rounds + 1 and deep.kept == found_rounds, deep
    assert "أتمّ كلَّ المواضيع" in deep.stopped_reason and "شبع" not in deep.stopped_reason and not deep.running, deep
    assert elapsed < 5, f"بوتيرة «يذهب بعيداً» (ثانيتان بين الجولات) لا بوتيرة المدوّنة المحلية: {elapsed:.1f}ث"

def test_الزرُّ_الواحد_يختار_المدوّنة_المحلية_إن_وُجدت_وإلا_الشبكة(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`mode=auto` (ما يرسله زرُّ الواجهة): يبدأ سريعاً من المدوّنة إن كانت موضوعة، وبلاها على الشبكة بوتيرة «يذهب بعيداً» —
    ولا يرفض بغياب المدوّنة كما كان «تعلّم» يرفض. ويرفع الإذنَ في الطلب نفسه (`allow=1`)."""
    monkeypatch.setattr("zubair.brain.brain.fetch_topic", _no_network)
    child = webapp.STATE.require()
    assert not child.appetite.permitted
    try:
        for ready, mode in ((True, "study"), (False, "deep")):
            monkeypatch.setattr(webapp, "_corpus_status", lambda ready=ready: {"ready": ready, "mb": 900, "why": "لا مدوّنة"})
            started = _post_fields("/api/hunger/deep_start", mode="auto", allow="1")
            assert not started["bad"] and child.appetite.permitted, started
            time.sleep(0.2)  # المهمّةُ تُنشأ في الخلفية: يُترك لها دورُها لتُثبِّت `deep.mode`
            assert webapp.STATE.session.deep.mode == mode, (ready, webapp.STATE.session.deep)
            _post("/api/hunger/deep_stop")
            time.sleep(0.3)
            child.appetite.permit(False)
    finally:
        if webapp.STATE.deep_task is not None:
            webapp.STATE.deep_task.cancel()
            time.sleep(0.3)
        child.appetite.permit(False)


def test_يأمر_نفسه_دفعةً_من_الجولات_مع_المدوّنة_المحلية_وجولةً_بدونها(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """بطلب الأب: «يدرّب ويأمر نفسه بنفسه». كان جولةً واحدة كلَّ نصف ساعة؛ ومع المدوّنة المحلية (بلا شبكة) دفعةٌ من ١٢، تقف
    حين يعود الأب أو يُسحَب الإذن أو يشبع — والتدريبُ (`judge`) مطفأٌ في الدفعة: مكافأةُ كل لقمةٍ تُزيح السياسة (قِيس)."""
    import asyncio
    from types import SimpleNamespace

    from zubair.brain.core.hunger import Gap

    child = webapp.STATE.require()
    calls: list[bool] = []
    focused: list[list[str]] = []

    async def fake_graze(_child, _appetite, *, rounds: int = 1, judge: bool = True, accept=None, topics=None):
        calls.append(judge)
        if topics is not None:
            focused.append([gap.word for gap in topics])
        return SimpleNamespace(kept=1, found=1, bites=[object()], said="x", offline=False)

    monkeypatch.setattr(webapp, "graze", fake_graze)
    monkeypatch.setattr(webapp, "MIN_HUNGER", -1.0)  # الجوعُ شرطٌ قائمٌ، لا شأن هذا الاختبار به
    monkeypatch.setattr(webapp, "SELF_STUDY_PAUSE_MS", 1.0)
    monkeypatch.setattr(webapp.STATE, "touched_at", 0.0)  # أبوه غائبٌ منذ زمن
    # وجولةُ التركيز على ما لم يُحَلّ (`study_focus`) يُقاس وحده أدناه: دماغُ الواجهة مشتركٌ بين الاختبارات، فما سُئله قبلُ يصير
    # موضوعاً «لم يُحَلّ» ويُضيف جولةً — فكان عددُ الجولات يتوقّف على ترتيب الاختبارات (قِيس على فرع mechanisms-rumination وحده)
    monkeypatch.setattr(child, "study_focus", lambda limit=2, now=None: [])

    def run() -> int:
        return asyncio.run_coroutine_threadsafe(webapp._self_directed_burst(), android_boot._loop).result(timeout=30)

    child.appetite.permit(True)
    try:
        monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": True, "mb": 900, "why": ""})
        assert run() == webapp.SELF_STUDY_ROUNDS == len(calls) and not any(calls), "دفعةٌ بلا `judge`"

        # وما لم يُحَلّ يُطلَب أوّلاً بجولةٍ زائدة، بلا تدريبٍ كسائر ما يقرؤه وحده
        calls.clear()
        monkeypatch.setattr(child, "study_focus", lambda limit=2, now=None: [Gap("زقفوط", "الزقفوط", "اختبار", 1.0)])
        assert run() == webapp.SELF_STUDY_ROUNDS + 1 and not any(calls) and focused == [["زقفوط"]]
        monkeypatch.setattr(child, "study_focus", lambda limit=2, now=None: [])

        calls.clear()
        monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": False, "mb": 0, "why": "لا مدوّنة"})
        assert run() == 1 and calls == [True], "بلا مدوّنةٍ جولةٌ واحدة كما كان، بتدريبها الخفيف كما كان"

        calls.clear()
        monkeypatch.setattr(webapp, "_corpus_status", lambda: {"ready": True, "mb": 900, "why": ""})
        child.appetite.permit(False)
        assert run() == 0 and not calls, "بلا إذنٍ لا يأمر نفسه أبداً"

        child.appetite.permit(True)
        monkeypatch.setattr(webapp.STATE, "touched_at", __import__("time").monotonic())  # الأبُ حاضرٌ الآن
        assert run() == 0 and not calls, "والأبُ حاضرٌ لا يُشغَل"
    finally:
        child.appetite.permit(False)

def test_يذهب_بعيداً_لا_يبدأ_بلا_إذن(awake: None) -> None:
    """لا فائدة بلا إذن: سيعرض ولن يتقدّم، فيُرفض قبل أن يبدأ أصلاً."""
    child = webapp.STATE.require()
    assert not child.appetite.permitted, "الحال الافتراضي بعد الاختبار السابق"
    data = _post("/api/hunger/deep_start")
    assert data["bad"]
    assert webapp.STATE.deep_task is None


# ————— لا يكتب في دماغه إلا صفحتُه (2026-10-01؛ البند ٣٫١ من خطة ١٠ سبتمبر) —————


def test_طلبُ_POST_من_أصلٍ_آخر_يُرفَض_ومن_غير_متصفّحٍ_يمرّ(awake: None) -> None:
    """المتصفّحُ يرسل `Origin`/`Sec-Fetch-Site` مع كل طلبٍ عابرٍ للأصل ولا يستطيع إخفاءهما؛ وما لا يحملهما
    (جسرُ الجوال، وhttpx هنا) ليس متصفّحاً فيمرّ كما كان."""
    import asyncio

    import httpx

    async def go(headers: dict[str, str]) -> int:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=webapp.app), base_url=android_boot.ORIGIN
        ) as client:
            answer = await client.post("/api/voice/status", headers=headers)
            return answer.status_code

    run = asyncio.run_coroutine_threadsafe
    assert run(go({}), android_boot._loop).result(30) == 200, "بلا ترويسات: ليس متصفّحاً"
    assert run(go({"origin": android_boot.ORIGIN}), android_boot._loop).result(30) == 200, "أصلُنا"
    assert run(go({"sec-fetch-site": "same-origin"}), android_boot._loop).result(30) == 200
    assert run(go({"origin": "https://evil.example"}), android_boot._loop).result(30) == 403
    assert run(go({"sec-fetch-site": "cross-site"}), android_boot._loop).result(30) == 403
    # وGET لا يُحرَس: القراءةُ مباحةٌ كما كانت
    status, _h, _b = android_boot.request("GET", f"{android_boot.ORIGIN}/api/life/state")
    assert status == 200
