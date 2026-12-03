"""————— يراجع ذاكرته: تناقضٌ وشكٌّ ومعروفٌ ومجهول — بلا تعلّم —————

طلب الأب (2026-09-21): «هل يمكن جعله يكلّم نفسه ويناقشها؟» — فبُني **قراءةً محضة**: تناقضٌ يكشفه، وشكٌّ فيما قرأه، وأسئلةٌ لأبيه.
وكان يُخرج ذلك حواراً بين صوتين («أنا»/«أنا الثاني»: «مين الصح؟»، «وأنت متأكد؟») — تساؤلٌ ذاتيٌّ مكتوب، فصار **صفوفَ بيانات**
(مبدأ «لا تمثيل»، 2026-10-18): `تناقض: قطه: حيوان / نبات`.
والقيدُ الذي لا يُنقَض: **لا يُحفَظ منه شيء**. فأقوى حراسه أن لقطةَ دماغه قبله وبعده متطابقةٌ حرفاً.
"""

from __future__ import annotations

from conftest import newborn

from zubair.brain.core.reflection import MAX_EXCHANGES, MemoryFact, reflect

CLOCK = 1_700_000_000_000.0


def _fact(subject: str, obj: str, *, source: str = "أبوه", confidence: float = 0.9, alt: str | None = None,
          relation: str = "جنس") -> MemoryFact:
    return MemoryFact(subject, relation, obj, confidence, source, alt_object=alt, alt_confidence=0.5 if alt else 0.0)


# ————— الدالّةُ النقية —————


def test_تناقضٌ_يُكشَف_ويصير_سؤالاً_لأبيه() -> None:
    out = reflect([_fact("قطه", "حيوان", alt="نبات")], [], shami=True)
    assert out.conflicts == 1
    assert [(line.kind, line.text) for line in out.lines] == [("تناقض", "قطه: حيوان / نبات")]
    assert out.questions == ("قطه حيوان ولا نبات؟",), out.questions


def test_وما_قرأه_ولم_يجزم_به_يسأل_أباه_عنه_وما_علّمه_أبوه_لا_يشكّ_فيه() -> None:
    out = reflect(
        [_fact("بحر", "ازرق", source="المقروء", confidence=0.6), _fact("قطه", "حيوان", source="أبوه", confidence=0.6)],
        [],
        shami=True,
    )
    assert out.doubts == 1
    assert ("مقروء", "بحر ازرق (60٪)") in [(line.kind, line.text) for line in out.lines]
    assert out.questions == ("بحر ازرق — صح؟",), "درسُ أبيه لا يُشَكّ فيه ولو خفضت ثقتُه"


def test_والراسخ_يُذكَر_بمصدره() -> None:
    out = reflect([_fact("شمس", "نجم", source="الميراث"), _fact("قطه", "صغيره", relation="صفة")], [], shami=True)
    rows = [(line.kind, line.text) for line in out.lines]
    assert ("معروف", "شمس نجم — الميراث") in rows and ("معروف", "قطه صغيره — أبوه") in rows, rows
    assert not out.questions, "المعروف الراسخ لا يُسأل عنه الأب"


def test_وجهله_يصير_سؤالاً_عن_المعنى() -> None:
    out = reflect([], ["زقفوط"], shami=True)
    assert out.questions == ("شو معنى «زقفوط»؟",)
    assert [(line.kind, line.text) for line in out.lines] == [("مجهول", "زقفوط")]


def test_وبلا_ذاكرةٍ_لا_يختلق_حواراً() -> None:
    assert reflect([], [], shami=True).empty


def test_وبالفصحى_لأبٍ_فصيح() -> None:
    out = reflect([_fact("قطه", "حيوان", alt="نبات")], [], shami=False)
    assert out.questions == ("هل قطه حيوان أم نبات؟",)


def test_وحدٌّ_أقصى_للفقرات_فلا_يسرد() -> None:
    many = [_fact(f"كلمه{i}", f"جنس{i}", alt=f"بديل{i}") for i in range(20)]
    out = reflect(many, [], shami=True)
    assert len(out.lines) == MAX_EXCHANGES and len(out.questions) == MAX_EXCHANGES


def test_ويُدوِّر_الاختيار_فلا_يكرّر_نفسه_في_كل_مرّة() -> None:
    many = [_fact(f"كلمه{i}", f"جنس{i}", source="الميراث") for i in range(12)]
    first = reflect(many, [], shami=True, turn=0)
    second = reflect(many, [], shami=True, turn=MAX_EXCHANGES)
    assert first.lines != second.lines


# ————— على الدماغ: قراءةٌ محضة —————


async def test_وحوارُه_الداخلي_لا_يغيّر_دماغه_حرفاً() -> None:
    """الحارسُ الأقوى: لقطةُ دماغه (كلُّ ما يُحفَظ منه) قبل أن يكلّم نفسه وبعده **واحدة**."""
    child = await newborn(0x5E1F, heritage=True)
    await child.hear("القطة حيوان", CLOCK)
    await child.hear("القطة نبات", CLOCK + 60_000)  # يخلق تناقضاً
    before = child.serialize()
    out = child.reflect()
    child.reflect()  # مرّتان: العدّادُ يتقدّم ولا يُحفَظ
    assert out.lines, "يراجع ذاكرته"
    assert child.serialize() == before, "حوارُه الداخلي غيّر دماغه"


async def test_ويكشف_تناقض_القطة_بين_حيوان_ونبات() -> None:
    child = await newborn(0x5E1F, heritage=True)
    await child.hear("القطة حيوان", CLOCK)
    await child.hear("القطة نبات", CLOCK + 60_000)
    out = child.reflect()
    assert out.conflicts >= 1, "تناقضٌ حقيقيٌّ في ذاكرته لم يكتشفه"
    assert any("حيوان" in q and "نبات" in q for q in out.questions), out.questions


async def test_ودماغٌ_بلا_تعليم_يحكي_ما_ورثه() -> None:
    """ولو لم يعلّمه أبوه شيئاً: ميراثُه فيه ما يحكيه (وفيه لفظٌ مشتركٌ حقيقيٌّ: «حمص» مدينةٌ وطعام — يسأل عنه كتناقض، وهو صادق)."""
    child = await newborn(0x5E1F, heritage=True)
    out = child.reflect()
    assert not out.empty, "عنده ميراثٌ يحكيه"


# ————— في الحوار: «كلّم نفسك» —————


def test_ولا_يُقرأ_أمراً_إلا_الرسالةُ_كلُّها() -> None:
    from zubair.brain.core.speech_act import SpeechActs

    acts = SpeechActs()  # نوعُ الكلام يعرفه بنفسه (`core/speech_act.py`) — وقائمتا النمط القديم حارستان عليه

    def matches(text: str) -> bool:
        return acts.decide(text).act == "أمر:فكّر"

    for text in ("كلّم نفسك", "كلِّم نفسك", "ناقش نفسك", "يلا كلم نفسك", "حاور نفسك شوي", "فكّر بصوت عالٍ".replace("ٍ", "")):
        assert matches(text), text
    for text in ("كلم نفسك يا حمار", "لا تكلم نفسك", "هو بيكلم نفسه", "شو كلم نفسك؟", "كلم القطة", "ناقش نفسك في الرياضيات"):
        assert not matches(text), f"«{text}» ليست أمراً"


def test_وفي_الحوار_يعرض_أدوارَه_وأسئلتَه_ولا_يحفظ_شيئاً(awake: None) -> None:
    import json

    from zubair import android_boot
    from zubair.brain.core.orthography import Orthography
    from zubair.web import app as webapp

    def without_writing(raw: str) -> dict:
        # وعادةُ كتابة أبيه تُقرأ من كلِّ رسالةٍ منه (`core/orthography.py`) — تعلّمٌ من رسالته لا من حواره الداخلي
        state = json.loads(raw)
        state["lobes"].pop("orthography", None)
        return state

    child = webapp.STATE.require()
    kept, child.orthography = child.orthography, Orthography()  # عادةٌ تعلّمها تشغيلٌ سابق لا يُقاس عليها
    try:
        before = without_writing(child.serialize())
        turns_before = len(webapp.STATE.session.turns)
        body = b'--x\r\nContent-Disposition: form-data; name="text"\r\n\r\n\xd9\x83\xd9\x84\xd9\x91\xd9\x85 \xd9\x86\xd9\x81\xd8\xb3\xd9\x83\r\n--x--\r\n'
        status, _headers, payload = android_boot.request(
            "POST", f"{android_boot.ORIGIN}/api/say", "multipart/form-data; boundary=x", body
        )
        assert status == 200, payload[:200]
        assert not json.loads(payload)["bad"]
        added = webapp.STATE.session.turns[turns_before:]
        assert added[0].role == "father"
        spoken = [t.text for t in added[1:]]
        # دورٌ واحدٌ صفوفُه بيانات («• تناقض: …») وأسئلتُه بعدها — لا صوتان ولا «عندي أسئلة إلك يا بابا»
        assert len(spoken) == 1 and spoken[0].startswith("• "), spoken
        assert "أنا الثاني" not in spoken[0] and "يا بابا" not in spoken[0], spoken
        assert without_writing(child.serialize()) == before, "«كلّم نفسك» غيّر دماغه"
    finally:
        child.orthography = kept
