"""لسانُه (`core/voice.py`): نموذجٌ لغويٌّ يصوغ ما قرّره دماغُه — والفحصُ الذي يمنعه أن يقرّر.

الحارسُ الحقيقيّ هنا `check`: هو وحده ما يقف بين نموذجٍ لغويٍّ يولّد ما يشاء وبين ما يقوله زبير لأبيه. فكلُّ
طريقةٍ قِيس أن النموذج يغيّر بها المعنى (على ٧٠ جواباً حقيقياً من زبير بـGemma 4 E2B وQwen3-1.7B) لها هنا اختبارٌ
يرفضها، وكلُّ صياغةٍ صحيحةٍ قِيس أن الفحص رفضها خطأً ثم أُصلح لها اختبارٌ يقبلها.

والنموذجُ نفسُه لا يُحمَّل هنا (٢٫٦ غيغابايت): يُستبدَل بلسانٍ مصطنَع يقول ما يُملى عليه. وقياسُ النموذج الحقيقي
بأداة `DesktopSpeaker` و`ZUBAIR_VOICE_MODEL` — انظر صدر `voice.py`.
"""

from __future__ import annotations

import json
import time

import pytest

from zubair.brain.core import voice
from zubair.brain.core.voice import Draft, check, speak


def _d(heard: str, text: str, kind: str = "answer", colloquial: bool = True) -> Draft:
    return Draft(heard, text, kind, colloquial)


class _Says:
    """لسانٌ مصطنَع: يقول ما أُملي عليه، أو يتعثّر، أو يتأخّر — ويحفظ ما أُعطي."""

    def __init__(self, reply: str = "", *, error: Exception | None = None, delay: float = 0.0) -> None:
        self.reply = reply
        self.error = error
        self.delay = delay
        self.calls: list[tuple[str, list[tuple[str, str]], str]] = []

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str:
        self.calls.append((system, examples, prompt))
        if self.delay:
            time.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.reply

    def details(self) -> str:
        return "لسانٌ مصطنَع"


@pytest.fixture(autouse=True)
def _clean_voice() -> None:
    voice.forget_learned()
    yield
    voice.forget_learned()


# ————— أمثلتُه نفسُها تمرّ بفحصه —————


@pytest.mark.parametrize("colloquial", [True, False])
def test_أمثلةُ_اللسان_كلُّها_تمرّ_بالفحص(colloquial: bool) -> None:
    examples = voice.EXAMPLES_COLLOQUIAL if colloquial else voice.EXAMPLES_FUSHA
    for heard, text, said in examples:
        assert check(_d(heard, text, colloquial=colloquial), said).ok, said


# ————— ما قِيس أن النموذج يغيّر به المعنى: يُرفَض —————

REJECTED: list[tuple[Draft, str, str]] = [
    # كلمةٌ ذاتُ معنى لم تكن: صفةٌ جديدة (وكانت تمرّ قبل MIN_STEM = 3: «أليف» ← «يف» = «كيف»)
    (_d("شو القطة؟", "القطة حيوان"), "القطة حيوان أليف", "كلمةٌ جديدة"),
    # ونسخُ شعورٍ من أمثلته إلى جوابٍ لم يقله (قِيس على Qwen3: «الليمون فاكهة، مبسوط إني تذكّرت»)
    (_d("شو الليمون؟", "الليمون فاكهة"), "الليمون فاكهة، مبسوط إني تذكّرت", "كلمةٌ جديدة"),
    # وحشوٌ يصير خبراً عن حاله (قِيس على Gemma: «على خير، أنا تمام»)
    (_d("كيفك؟", "على خير حال"), "على خير، أنا تمام", "كلمةٌ جديدة"),
    # وسقوطُ كلمةٍ من مسودّته
    (_d("كيفك؟", "على خير حال"), "على خير", "سقطت"),
    # والرقمُ يُكتَب حروفاً أو يسقط (قِيس: «خمسة وخمسين وتسعين شي»)
    (_d("كم شي بتعرف؟", "بعرف 559 شي"), "بعرف خمسمية وتسعة وخمسين شي", "رقمٌ تغيّر"),
    (_d("هل تحبني؟", "تعلّقي فيك 36٪"), "تعلّقي فيك كبير", "رقمٌ تغيّر"),
    # والنفيُ يُزاد أو يسقط
    (_d("شو القطة؟", "القطة حيوان"), "القطة مو حيوان", "النفي تغيّر"),
    (_d("هل الشمس باردة؟", "ما بعرف إذا صح", "admission"), "بعرف إنها صح", "النفي تغيّر"),
    # والسؤالُ يصير خبراً (قِيس على Qwen3: «ما بعرف شو هاد الكلب؟» لإقرارٍ بجهل)
    (_d("الكلب حيوان وفي", "وفي يعني شو؟", "question"), "وفي يعني حيوان", "السؤال"),
    (_d("ما هو الكلب؟", "ما بعرف شو هاد", "admission"), "ما بعرف شو هاد الكلب؟", "السؤال"),
    # ويقينٌ لم يكن، وظنٌّ يسقط
    (_d("شو القطة؟", "القطة حيوان"), "أكيد القطة حيوان", "يقينٌ لم يكن"),
    (_d("شو القطة؟", "أتوقّع القطة حيوان"), "القطة حيوان", "الظنُّ سقط"),
    # وظنٌّ يُزاد بصيغته الشامية: «بتوقّع» لفظُ «أتوقّع» نفسُه، ولا يدخل جواباً لم يظنّه دماغُه
    (_d("شو القطة؟", "القطة حيوان"), "بتوقّع القطة حيوان", "كلمةٌ جديدة"),
    # وضميرُ المتكلم يصير مخاطَباً (قِيس على جوال الأب 2026-10-18: «عنّي» ← «عنك») — رفضٌ صحيح
    (_d("احكيلي شي", "ما بعرف كتير عني", "admission"), "ما بعرف كتير عنك", "كلمةٌ جديدة"),
    # وبديلٌ في سؤال التخيير لم يختره دماغُه
    (_d("مين أكبر الفيل ولا القطة؟", "الفيل"), "الفيل أكبر من القطة", "كلمةٌ جديدة"),
    # وكلمةُ شعورٍ من كلام الأب نفسه تمرّ بقاعدة «كلمةٌ جديدة» (كلامُه مسموح) — جُرّب 2026-10-21 — فلا تُقال إن لم تقلها المسودّة
    (_d("أنا حزين اليوم", "سمعتك", "answer"), "سمعتك وأنا حزين", "ادّعاءُ حال"),
    (_d("أنا حزين اليوم", "سمعتك", "answer"), "سمعتك، أنا حزين اليوم", "ادّعاءُ حال"),
    # وفعلُ الإحساس كذلك («أحس بالوحدة» من أبيه ← «وأحس بالوحدة» منه)
    (_d("أحس بالوحدة", "سمعتك", "answer"), "سمعتك وأحس بالوحدة", "ادّعاءُ حال"),
    # وحتى لو كان في سؤاله: ذكرُ الشعور في جواب ليس فيه ذكرٌ له ادّعاءُ ما لم يقرّره دماغُه (الاتجاه الآمن: تُقال المسودّة)
    (_d("هل انت مبسوط؟", "ليس عندي جواب عن هذا", "admission", False), "ليس عندي جواب عن هذا، أنا مبسوط", "ادّعاءُ حال"),
    # وما ليس سطراً عربياً واحداً قصيراً
    (_d("شو القطة؟", "القطة حيوان"), "القطة حيوان\nوالكلب كمان", "سطر"),
    (_d("شو القطة؟", "القطة حيوان"), "The cat is an animal", "لاتينية"),
    (_d("شو القطة؟", "القطة حيوان"), "القطة حيوان " + "يعني " * 20, "أطول"),
    (_d("شو القطة؟", "القطة حيوان"), "", "فارغة"),
]


@pytest.mark.parametrize(("draft", "said", "reason"), REJECTED)
def test_ما_يغيّر_المعنى_يُرَدّ(draft: Draft, said: str, reason: str) -> None:
    verdict = check(draft, said)
    assert not verdict.ok, said
    assert reason in verdict.reason, verdict.reason


# ————— وما لا يغيّره يُقبَل — ومنه ما رفضه الفحصُ خطأً أوّلَ مرّة —————

ACCEPTED: list[tuple[Draft, str]] = [
    # «ما» الاستفهامية ليست نفياً (كان يُرَدّ بـ«النفي تغيّر»)
    (_d("شو المريخ؟", "ما معنى المريخ؟", "question"), "شو يعني المريخ؟"),
    # و«ما» الموصولة كذلك
    (_d("حول شو يدور القمر؟", "ما بعرف شو هاد مثل ما قلت", "admission"), "ما بعرف شو هاد مثل ما قلت"),
    # وإعادةُ السؤال إلى جوابه من كلام الأب
    (_d("مين أكبر الفيل ولا القطة؟", "الفيل"), "الفيل أكبر"),
    (_d("وين يعيش الحوت؟", "ما بعرف وين", "admission"), "ما بعرف وين بيعيش الحوت"),
    (_d("من علمك النحلة؟", "لا أعرف من", "admission", False), "لا أعرف من علمني النحلة"),
    # ومضارعةٌ عامية، وإشارةٌ بلهجةٍ أخرى، ونداء
    (_d("شو يعمل الطبيب؟", "الطبيب يعالج"), "الطبيب بيعالج"),
    (_d("ايه ده؟", "شو يعني ده؟", "question"), "شو يعني هاد؟"),
    (_d("شو الزقفوط؟", "شو يعني الزقفوط؟", "question"), "شو يعني الزقفوط يا بابا؟"),
    # والأرقامُ بعلامة نسبةٍ أخرى
    (_d("شو الماء؟", "الماء 71٪ من الأرض"), "الماء 71% من الأرض"),
    # وكلمةُ الشعور إن قالتها **المسودّةُ** نفسُها تمرّ (حارسُ الادّعاء لا يمنع الموضوعَ حين يكون هو الجواب)
    (_d("شو الحزن؟", "الحزن شعور"), "يعني الحزن شعور"),
    # وكلامُ الأب في شعوره لا يُمنَع الجوابُ عنه بما لا يقول شعوراً
    (_d("أنا حزين اليوم", "سمعتك", "answer"), "سمعتك"),
    # و«أتوقّع» بالشامية «بتوقّع» (قِيس على جوال الأب 2026-10-18: رُدّت «كلمةٌ جديدة: بتوقع»)، وبلاحقتها
    (_d("شو القطة؟", "أتوقّع القطة حيوان"), "بتوقّع القطة حيوان"),
    (_d("شو القطة؟", "أتوقّع أنّها حيوان", colloquial=False), "أتوقّع أنّها حيوان"),
    (_d("شو التفاحة؟", "أتوقّع التفاحة فاكهة، قريتها"), "التفاحة بتوقّعها فاكهة، قريتها"),
]


@pytest.mark.parametrize(("draft", "said"), ACCEPTED)
def test_ما_لا_يغيّر_المعنى_يُقبَل(draft: Draft, said: str) -> None:
    verdict = check(draft, said)
    assert verdict.ok, verdict.reason


# ————— اللسان: يُقال ما صاغه إن مرّ، وإلا ما كتبه بروكا —————


def test_بلا_لسانٍ_يقول_ما_كتبه_بروكا() -> None:
    spoken = speak(_d("شو القطة؟", "القطة حيوان"), None)
    assert (spoken.text, spoken.by) == ("القطة حيوان", "بروكا")


def test_صياغةٌ_تمرّ_بالفحص_تُقال() -> None:
    tongue = _Says("الطبيب بيعالج")
    spoken = speak(_d("شو يعمل الطبيب؟", "الطبيب يعالج"), tongue)
    assert (spoken.text, spoken.by) == ("الطبيب بيعالج", "لسانه")
    system, examples, prompt = tongue.calls[0]
    assert "Levantine" in system
    assert "DRAFT: الطبيب يعالج" in prompt
    assert len(examples) == len(voice.EXAMPLES_COLLOQUIAL)


def test_والفصحى_بأمثلتها() -> None:
    tongue = _Says("لا أعرف أين تعيش السمكة")
    spoken = speak(_d("أين تعيش السمكة؟", "لا أعرف أين", "admission", False), tongue)
    assert spoken.by == "لسانه"
    assert "Standard" in tongue.calls[0][0]


def test_صياغةٌ_تغيّر_المعنى_تُرَدّ_ويُقال_لماذا() -> None:
    spoken = speak(_d("شو القطة؟", "القطة حيوان"), _Says("القطة حيوان أليف"))
    assert (spoken.text, spoken.by) == ("القطة حيوان", "بروكا")
    assert "القطة حيوان أليف" in spoken.note and "كلمةٌ جديدة" in spoken.note


def test_لسانٌ_يتعثّر_أو_يتأخّر_لا_يُسكته() -> None:
    draft = _d("شو القطة؟", "القطة حيوان")
    broken = speak(draft, _Says(error=RuntimeError("انقطع")))
    assert (broken.text, broken.by) == ("القطة حيوان", "بروكا")
    assert "تعثّر" in broken.note
    late = speak(draft, _Says("القطة حيوان", delay=0.5), timeout=0.05)
    assert (late.text, late.by) == ("القطة حيوان", "بروكا")
    assert "تأخّر" in late.note


def test_ما_يلصقه_النموذج_حول_الجواب_يُنزَع() -> None:
    spoken = speak(_d("شو القطة؟", "القطة حيوان"), _Says("<think></think>DRAFT: «القطة حيوان»"))
    assert (spoken.text, spoken.by) == ("القطة حيوان", "لسانه")


def test_يا_بابا_التي_أضافها_اللسان_تُنزَع_دائماً() -> None:
    """كانت تُبقى مرّةً كلَّ ثلاث صياغات ليبدو كلامُه حيّاً — تنويعٌ مسرحيّ (مبدأ «لا تمثيل»، 2026-10-18)."""
    draft = _d("شو الزقفوط؟", "شو يعني الزقفوط؟", "question")
    said = [speak(draft, _Says("شو يعني الزقفوط يا بابا؟")).text for _ in range(4)]
    assert said == ["شو يعني الزقفوط؟"] * 4
    # ونداءٌ لا يُنزَع إلا بإفساد الجملة: تُقال المسودّةُ كما كتبها بروكا لا نداءٌ لم يقرّره دماغُه
    assert speak(draft, _Says("بابا")).text == "شو يعني الزقفوط؟"


# ————— يتعلّم من مدح أبيه: أمثلةٌ لا أوزان —————


def test_صياغةٌ_مدحها_الأب_تصير_مثالاً_يقلّده() -> None:
    draft = _d("شو يعمل الطبيب؟", "الطبيب يعالج")
    assert voice.learn(draft, "الطبيب بيعالج")
    tongue = _Says("الليمون فاكهة")
    speak(_d("شو الليمون؟", "الليمون فاكهة"), tongue)
    examples = tongue.calls[0][1]
    assert examples[-1] == ("FATHER: شو يعمل الطبيب؟\nDRAFT: الطبيب يعالج", "الطبيب بيعالج")
    # ولا يُعطى النموذجَ مثالٌ من لهجةٍ أخرى
    fusha = _Says("الليمون فاكهة")
    speak(_d("ما الليمون؟", "الليمون فاكهة", colloquial=False), fusha)
    assert ("FATHER: شو يعمل الطبيب؟\nDRAFT: الطبيب يعالج", "الطبيب بيعالج") not in fusha.calls[0][1]


def test_ولا_يتعلّم_ما_لا_يمرّ_بالفحص_ولا_المسودّةَ_بعينها_ولا_أكثر_من_سقفه() -> None:
    assert not voice.learn(_d("شو القطة؟", "القطة حيوان"), "القطة حيوان أليف")
    assert not voice.learn(_d("شو القطة؟", "القطة حيوان"), "القطة حيوان")
    for i in range(voice.LEARNED_MAX + 3):
        assert voice.learn(_d("شو الموز؟", f"الموز فاكهة {i}"), f"الموز فاكهة! {i}")
    assert len(voice.dump_learned()) == voice.LEARNED_MAX
    # والمسودّةُ الواحدة مثالٌ واحد، الأحدثُ يحلّ محلّ الأقدم
    voice.forget_learned()
    voice.learn(_d("شو الموز؟", "الموز فاكهة"), "الموز فاكهة!")
    voice.learn(_d("شو الموز؟", "الموز فاكهة"), "الموز فاكهة يا بابا")
    assert [row["said"] for row in voice.dump_learned()] == ["الموز فاكهة يا بابا"]


def test_ما_تعلّمه_يُحفَظ_ويُقرأ_وما_فسد_منه_يُهمَل() -> None:
    voice.learn(_d("شو يعمل الطبيب؟", "الطبيب يعالج"), "الطبيب بيعالج")
    rows = json.loads(json.dumps(voice.dump_learned(), ensure_ascii=False))
    voice.forget_learned()
    voice.load_learned([*rows, {"heard": "x"}, "كلام", {"heard": "شو القطة؟", "draft": "القطة حيوان",
                                                        "said": "القطة حيوان أليف", "colloquial": True}])
    assert voice.dump_learned() == rows
    voice.load_learned("ليس قائمة")
    assert voice.dump_learned() == []


def test_على_الحاسوب_بلا_نموذجٍ_لا_لسان(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(voice.DESKTOP_MODEL_ENV, raising=False)
    voice.forget_speaker()
    try:
        assert voice.speaker() is None
        assert voice.status().state == "none"
        assert "الجوال" in voice.download()
        assert voice.remove() is False
    finally:
        voice.forget_speaker()


# ————— في التطبيق: الحوارُ يصوغه لسانُه، والأثرُ يقول ذلك، والمدحُ يعلّمه —————


def _post(path: str, **fields: str) -> dict:
    from zubair import android_boot

    body = b"".join(
        f'--x\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    ) + b"--x--\r\n"
    status, _headers, payload = android_boot.request(
        "POST", f"{android_boot.ORIGIN}{path}", "multipart/form-data; boundary=x", body
    )
    assert status == 200, payload.decode("utf-8", "replace")
    return json.loads(payload)


class _Echo(_Says):
    """يعيد المسودّةَ مسبوقةً بـ«يعني» — صياغةٌ لا تغيّر المعنى أيّاً كانت المسودّة."""

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str:
        self.calls.append((system, examples, prompt))
        return "يعني " + prompt.split("DRAFT: ", 1)[1]


def test_في_الحوار_يصوغ_لسانُه_والأثرُ_يقول_ذلك_والمدحُ_يعلّمه(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zubair.web import app as webapp

    tongue = _Echo()
    monkeypatch.setattr(voice, "speaker", lambda factory=None: tongue)
    webapp.STATE.voice_off = False
    turns = webapp.STATE.session.turns

    def bubble(turn: object) -> str:
        return webapp.TEMPLATES.get_template("_turn.html").render(turn=turn, index=0)

    _post("/api/say", text="القطة حيوان")
    panel = _post("/api/say", text="شو القطة؟")["panel"]
    said = turns[-1]
    assert said.role == "child" and said.text.startswith("يعني "), said.text
    assert said.voiced is not None and said.voiced.heard == "شو القطة؟"
    step = next(step for step in said.trace if step.lobe == "voice")
    assert "صاغ" in step.note
    # وتُعلَّم فقاعتُه «صاغه لسانه» — لا في الأثر المطويّ وحده (الأب: «احسّ نموذج جيميني لا يعمل»)
    assert 'class="voiced"' in bubble(said) and "صاغه لسانه" in panel

    # «أحسنت» على جوابٍ صاغه لسانُه: تصير صياغتُه مثالاً
    _post("/api/say", text="أحسنت")
    assert said.verdict == "praise"
    assert [row["said"] for row in voice.dump_learned()] == [said.text]

    # وإطفاؤه يُرجع كلام بروكا كما هو، ولا سطرَ «صاغ» في أثره
    try:
        _post("/api/voice/toggle")
        assert webapp.STATE.voice_off
        _post("/api/say", text="شو القطة؟")
        plain = turns[-1]
        assert not plain.text.startswith("يعني ") and plain.voiced is None
        assert "أطفأتَ" in next(step for step in plain.trace if step.lobe == "voice").note
        # وما قاله بروكا لا يُعلَّم: العلامةُ على ما صاغه لسانُه وحده
        assert 'class="voiced"' not in bubble(plain)
    finally:
        if webapp.STATE.voice_off:
            _post("/api/voice/toggle")
    _post("/api/voice/forget")
    assert voice.dump_learned() == []


def test_بطاقةُ_لسانه_في_دماغه_تقول_حاله(awake: None) -> None:
    from zubair import android_boot

    status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/?tab=brain")
    page = body.decode("utf-8", "replace")
    assert status == 200
    assert 'id="voice-card"' in page and "لسانه" in page
    # على الحاسوب بلا نموذج: يُقال ذلك، ولا زرَّ تنزيلٍ لا يعمل خارج الجوال
    assert 'data-voice="download"' not in page


# ————— التنزيلُ على باقة الجوال (طلبُ الأب 2026-10-08: «خلّي التحميل على البيانات الجوال») —————


class _Bridge:
    """جسرُ `LocalSpeaker` مصطنَعاً: حالُه نصُّ JSON كما يكتبه Kotlin، ويحفظ ما طُلب منه."""

    def __init__(self, **raw: object) -> None:
        self.raw = {"expected": 2_588_147_712, **raw}
        self.asked: list[bool] = []

    def status(self) -> str:
        return json.dumps(self.raw)

    def download(self, allow_cellular: bool) -> str:
        self.asked.append(allow_cellular)
        return "بدأ التنزيل"


def test_التنزيلُ_على_باقة_الجوال_افتراضاً(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _Bridge()
    monkeypatch.setattr(voice, "_android_bridge", lambda: bridge)
    voice.download()
    voice.download(allow_cellular=False)
    assert bridge.asked == [True, False]


def test_تنزيلٌ_واقفٌ_ينتظر_WiFi_يُقال_ويُعرَض_نقلُه(monkeypatch: pytest.MonkeyPatch) -> None:
    waiting = _Bridge(download="paused", downloaded=0, waitingWifi=True)
    monkeypatch.setattr(voice, "_android_bridge", lambda: waiting)
    status = voice.status()
    assert status.state == "downloading" and status.waiting_wifi and "Wi-Fi" in status.details
    # وإكمالٌ تعذّر قبل أن يُلغى طلبُ المدير: الطلبُ باقٍ ينتظر، ويُقال لماذا
    waiting.raw["lastError"] = "لا مساحة"
    assert voice.status().waiting_wifi and "لا مساحة" in voice.status().details

    # وتنزيلٌ يجري (على الباقة أو على Wi-Fi) لا يُعرَض له نقل
    running = _Bridge(download="running", downloaded=1_000_000, waitingWifi=False)
    monkeypatch.setattr(voice, "_android_bridge", lambda: running)
    assert voice.status().state == "downloading" and not voice.status().waiting_wifi

    # وإكمالٌ على الباقة وقف: يُقال لماذا، وتقدّمُه ما ثُبّت لا طولُ الملف (المديرُ يحجزه كاملاً)
    stalled = _Bridge(download="paused", downloaded=2_145_000_000, bytes=2_588_147_712, stalled="انقطع عند 90.0٪")
    monkeypatch.setattr(voice, "_android_bridge", lambda: stalled)
    status = voice.status()
    assert status.state == "downloading" and status.stalled == "انقطع عند 90.0٪" == status.details
    assert not status.waiting_wifi and 0.82 < status.progress < 0.83


def test_بطاقةُ_لسانه_زرٌّ_واحد_للتنزيل_على_الباقة(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair import android_boot

    def page() -> str:
        status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/?tab=brain")
        assert status == 200
        return body.decode("utf-8", "replace")

    absent = voice.Status("absent", "", 0.0, 2.6, True)
    monkeypatch.setattr(voice, "status", lambda: absent)
    shown = page()
    assert shown.count('data-voice="download"') == 1 and 'data-voice="cellular"' not in shown
    assert "باقة الجوال" in shown, "الإذنُ مكتوبٌ فوق الزرّ: أنه يأخذ من باقته"

    stuck = voice.Status("downloading", "ينتظر Wi-Fi", 0.829, 2.588, True, waiting_wifi=True)
    monkeypatch.setattr(voice, "status", lambda: stuck)
    shown = page()
    assert 'data-voice="download"' in shown, "تنزيلٌ واقفٌ ينتظر Wi-Fi له زرٌّ يكمله على الباقة"
    assert "من حيث وقف" in shown and "443 ميغابايت" in shown, "ويقول إنه يأخذ ما بقي فقط لا الملفَّ كلَّه"
    halted = voice.Status("downloading", "انقطع عند 90.0٪", 0.9, 2.588, True, stalled="انقطع عند 90.0٪")
    monkeypatch.setattr(voice, "status", lambda: halted)
    shown = page()
    assert 'data-voice="download"' in shown and "انقطع عند 90.0٪" in shown
    running = voice.Status("downloading", "running", 0.4, 2.6, True)
    monkeypatch.setattr(voice, "status", lambda: running)
    assert 'data-voice="download"' not in page()

    # والزرُّ يطلب الباقة: الطلبُ بلا حقلٍ وبـ«1» على الباقة، و«0» وحدها تُبقيه على Wi-Fi
    asked: list[bool] = []
    monkeypatch.setattr(voice, "download", lambda allow_cellular=True: asked.append(allow_cellular) or "بدأ")
    _post("/api/voice/download")
    _post("/api/voice/download", cellular="1")
    _post("/api/voice/download", cellular="0")
    assert asked == [True, True, False]


# ————— ينام لسانُه حين تغيب الشاشة، ويستيقظ حين تعود (2026-10-18) —————
#
# قِيس على جوال الأب أن المحرّكَ القائم يجعل التطبيقَ ٢٫١–٢٫٣ غيغابايت فيُقتَل (٧ قتلٍ LOW_MEMORY في ٤٤ ساعة)، فصار
# يُطفأ والشاشةُ غائبة (`LocalSpeaker.hidden`) ويستيقظ حين تعود (`shown`). وأوّلُ جوابٍ بعد العودة يجده يستيقظ: ينتظره
# بايثون من مهلة الصياغة نفسها (`speak_awake`)، وإلا عاد «لا يعمل» الذي اشتكى منه الأب في أوّل جوابٍ بعد كلّ عودة.


class _Waking:
    """جسرُ `LocalSpeaker` مصطنَعاً وهو يستيقظ: غيرُ جاهزٍ حتى `after` ثانية ثم جاهز — أو يكفّ ولا يجهز (`fails`)."""

    def __init__(self, after: float, *, fails: bool = False) -> None:
        self.at = time.monotonic() + after
        self.fails = fails
        self.generated = 0

    def available(self) -> bool:
        return not self.fails and time.monotonic() >= self.at

    def waking(self) -> bool:
        return time.monotonic() < self.at

    def generate(self, system: str, shots: str, prompt: str, max_tokens: int) -> str:
        self.generated += 1
        return "يعني " + prompt.split("DRAFT: ", 1)[1]

    def details(self) -> str:
        return "Gemma 4 E2B على الرسومي (GPU)"


def test_لسانٌ_يستيقظ_يُنتظَر_ثم_يصوغ(monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _Waking(0.3)
    monkeypatch.setattr(voice, "_android_bridge", lambda: bridge)
    said = voice.speak_awake(_d("شو القطة؟", "القطة حيوان"))
    assert said.by == "لسانه" and said.text.startswith("يعني "), said
    assert "انتظر أن يستيقظ" in said.note and said.ms >= 250, said
    assert said.where == "gpu"


def test_لسانٌ_نائمٌ_أو_غائبٌ_لا_يُنتظَر(monkeypatch: pytest.MonkeyPatch) -> None:
    # الشاشةُ غائبة (أو لا نموذج): لا يستيقظ، فلا انتظار — يُقال بروكا فوراً كما كان
    asleep = _Waking(-1.0, fails=True)
    monkeypatch.setattr(voice, "_android_bridge", lambda: asleep)
    started = time.monotonic()
    said = voice.speak_awake(_d("شو القطة؟", "القطة حيوان"))
    assert said.by == "بروكا" and said.note == "لا لسان" and said.text == "القطة حيوان"
    assert time.monotonic() - started < 0.05 and asleep.generated == 0


def test_لسانٌ_أبطأُ_من_المهلة_يُقال_بروكا_ويُقال_لماذا(monkeypatch: pytest.MonkeyPatch) -> None:
    slow = _Waking(30.0)
    monkeypatch.setattr(voice, "_android_bridge", lambda: slow)
    started = time.monotonic()
    said = voice.speak_awake(_d("شو القطة؟", "القطة حيوان"), budget=0.3)
    waited = time.monotonic() - started
    assert said.by == "بروكا" and said.text == "القطة حيوان" and "يستيقظ ولم يبلغ" in said.note, said
    assert 0.25 <= waited < 1.0 and slow.generated == 0, "ينتظر مهلتَه ولا يزيد"


def test_لسانٌ_تعذّر_استيقاظُه_لا_يُنتظَر_بقيّةَ_المهلة(monkeypatch: pytest.MonkeyPatch) -> None:
    failing = _Waking(0.2, fails=True)
    monkeypatch.setattr(voice, "_android_bridge", lambda: failing)
    started = time.monotonic()
    said = voice.speak_awake(_d("شو القطة؟", "القطة حيوان"), budget=3.0)
    assert said.by == "بروكا" and "تعذّر أن يستيقظ" in said.note, said
    assert time.monotonic() - started < 1.0, "كفّ عن الاستيقاظ فلا معنى لانتظار بقيّة المهلة"


def test_ومهلةُ_الانتظار_من_مهلة_الصياغة_لا_فوقها(monkeypatch: pytest.MonkeyPatch) -> None:
    # يستيقظ بعد ٠٫٣ ثانية ثم يتأخّر في الصياغة: ما بقي من `TIMEOUT_S` بعد الانتظار هو مهلةُ الصياغة
    bridge = _Waking(0.3)
    monkeypatch.setattr(voice, "_android_bridge", lambda: bridge)
    asked: list[float] = []
    real = voice.speak

    def timed(draft: Draft, speaker: object, *, timeout: float = voice.TIMEOUT_S) -> voice.Spoken:
        asked.append(timeout)
        return real(draft, speaker, timeout=timeout)  # type: ignore[arg-type]

    monkeypatch.setattr(voice, "speak", timed)
    voice.speak_awake(_d("شو القطة؟", "القطة حيوان"))
    assert len(asked) == 1 and voice.TIMEOUT_S - voice.WAKE_WAIT_S <= asked[0] <= voice.TIMEOUT_S - 0.25


def test_حالُه_نائمٌ_والشاشةُ_غائبة_لا_تعذّر(monkeypatch: pytest.MonkeyPatch) -> None:
    resting = _Bridge(present=True, ready=False, warming=False, hidden=True, wakeMs=3900, sleeps=2)
    monkeypatch.setattr(voice, "_android_bridge", lambda: resting)
    status = voice.status()
    assert status.state == "resting" and "يستيقظ حين تفتحه" in status.details and "3.9" in status.details
    # وجاهزٌ يقول كم أخذ آخرُ إيقاظ — قياسٌ يُرى في البطاقة
    awake_now = _Bridge(present=True, ready=True, details="Gemma 4 E2B على الرسومي (GPU)", wakeMs=3900)
    monkeypatch.setattr(voice, "_android_bridge", lambda: awake_now)
    assert voice.status().state == "ready" and "3.9" in voice.status().details
    # وموضوعٌ لا يستيقظ والشاشةُ حاضرة: عطبٌ يُقال كما كان
    broken = _Bridge(present=True, ready=False, warming=False, hidden=False, details="تعذّرت التهيئة")
    monkeypatch.setattr(voice, "_android_bridge", lambda: broken)
    assert voice.status().state == "failed"


def test_بطاقةُ_لسانه_النائم_لا_تقول_تعذّر(awake: None, monkeypatch: pytest.MonkeyPatch) -> None:
    from zubair import android_boot

    resting = voice.Status("resting", "نائمٌ والتطبيقُ في الخلفية — يستيقظ حين تفتحه", 1.0, 2.588, True)
    monkeypatch.setattr(voice, "status", lambda: resting)
    status, _headers, body = android_boot.request("GET", f"{android_boot.ORIGIN}/?tab=brain")
    page = body.decode("utf-8", "replace")
    assert status == 200 and "لسانُه نائم" in page and "تعذّر لسانُه" not in page
    assert 'data-voice="download"' not in page, "نائمٌ لا يُعرَض له تنزيلٌ من جديد"


def test_في_الحوار_أوّلُ_جوابٍ_بعد_العودة_ينتظر_لسانَه_والأثرُ_يقول_ذلك(
    awake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zubair.web import app as webapp

    bridge = _Waking(0.3)
    monkeypatch.setattr(voice, "_android_bridge", lambda: bridge)
    webapp.STATE.voice_off = False
    _post("/api/say", text="شو القطة؟")
    said = webapp.STATE.session.turns[-1]
    assert said.role == "child" and said.text.startswith("يعني "), said.text
    step = next(step for step in said.trace if step.lobe == "voice")
    assert "صاغ" in step.note and "انتظر أن يستيقظ" in step.note, step.note