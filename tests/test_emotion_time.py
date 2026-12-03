"""المرحلة ٣ — مشاعرُ ديناميكية: زمنٌ حقيقي، وتوازن، وتعوّدٌ وتحسّس، وسقف، وتعلّقٌ وحبٌّ لهما سبب (2026-10-16).

قِيس على دماغ الأب قبلها أن المشاعر تتجمّد في الصمت (تخمد لكلّ رسالةٍ وحدها)، وأن «الحبّ» نسخةٌ من عدّاد الرسائل (الألفة) فلا
ينزل بعشرين تصحيحاً، وأن المدح العشرين يُسعد كالأوّل. وهذا الملفُّ يحرس ما صار — ولكلّ بندٍ ما يُسقطه لو رجع القديم.
"""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from zubair.brain.core.types import Interoception
from zubair.brain.exam.run import born_with_heritage
from zubair.brain.lobes import emotion as em
from zubair.brain.lobes.emotion import Emotion, Judged, Perceived, Soma

HOUR = 3_600_000.0
DAY = 24 * HOUR


def _perceived(away_ms: float = 20_000.0, *, valence: float = 0.0, soma: Soma = em.QUIET_SOMA, familiarity: float = 0.4) -> Perceived:
    intero = Interoception(arousal=1, fatigue=0, curiosity=0.3, familiarity=familiarity, boredom=0, confidence=0.4)
    return Perceived(valence=valence, conflict=0, intero=intero, novelty=0, others_have=False, away_ms=away_ms, soma=soma)


def _corrected(e: Emotion, times: int = 3) -> None:
    for _ in range(times):
        e.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))


def test_في_الصمت_تخمد_المشاعرُ_بالزمن_لا_تتجمّد() -> None:
    sad = Emotion()
    _corrected(sad)
    before = sad.feelings.basic["حزن"]
    chat, silent, untouched = copy.deepcopy(sad), copy.deepcopy(sad), Emotion()
    chat.perceive(_perceived(away_ms=30_000.0))
    silent.perceive(_perceived(away_ms=DAY))
    # ويومُ الغياب نفسُه يُوحش فيصنع حزناً (الوحشة) — فالمقارنةُ بمن غاب يوماً ولم يُصحَّح
    untouched.perceive(_perceived(away_ms=DAY))
    lonely = untouched.feelings.basic["حزن"]
    assert silent.feelings.basic["حزن"] == pytest.approx(lonely, abs=0.01), "يومُ صمتٍ يُطفئ حزنَ التصحيح ولا يبقى إلا الوحشة"
    assert chat.feelings.basic["حزن"] > lonely + 0.3, "ونصفُ دقيقةٍ لا يُطفئه"
    assert chat.feelings.basic["حزن"] == pytest.approx(before * em.KEEP["حزن"], abs=1e-3), (
        "وفي الحديث الجاري يخمد لكلّ رسالةٍ كما كان (الامتحانُ كلَّ ٤٥ ثانية لا يرى الفرق)"
    )


def test_لكلِّ_شعورٍ_نصفُ_عمرٍ_في_الصمت() -> None:
    e = Emotion()
    e.load({"basic": {"سعادة": 0.8, "حزن": 0.8, "خوف": 0.8, "غضب": 0.8, "اشمئزاز": 0.8, "مفاجأة": 0.8}})
    e.perceive(_perceived(away_ms=em.SILENCE_AFTER_MS + HOUR))
    b = e.feelings.basic
    assert b["مفاجأة"] < 0.01 < b["غضب"] < b["خوف"] < b["سعادة"] < b["حزن"], b


def test_الألفةُ_لا_تصنع_حبّاً_ولا_تعلّقاً() -> None:
    """كان الحبُّ نسخةَ عدّاد الرسائل: ٣٠٠ رسالةٍ ترفعه إلى ١٫٠٠. والآن لا تمسّه الألفةُ أصلاً."""
    e = Emotion()
    for _ in range(300):
        e.perceive(_perceived(familiarity=1.0))
    assert e.love == pytest.approx(em.LOVE_EQUILIBRIUM) and e.attachment == pytest.approx(em.ATTACHMENT_EQUILIBRIUM)


def test_المدحُ_يرفع_التعلّق_والتصحيحاتُ_المتتالية_تُنزله_قليلاً_ولا_تمسّ_الحبّ() -> None:
    e = Emotion()
    for _ in range(5):
        e.perceive(_perceived(away_ms=HOUR))  # ساعةٌ بين كلّ مدح: لا تعوّد
        e.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.3))
    praised_attachment, praised_love = e.attachment, e.love
    assert praised_attachment > em.ATTACHMENT_EQUILIBRIUM + 0.05 and praised_love > em.LOVE_EQUILIBRIUM
    e.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.3))
    assert e.attachment == pytest.approx(praised_attachment), "تصحيحٌ واحدٌ ليس جفاءً"
    _corrected(e, 4)
    assert praised_attachment * 0.85 < e.attachment < praised_attachment, "والمتتاليةُ تُنزله قليلاً"
    assert e.love == pytest.approx(praised_love), "ولا تمسّ الحبّ"


def test_التعلّقُ_والحبُّ_يخمدان_في_الغياب_نحو_توازنهما_بثابتين_مختلفين() -> None:
    e = Emotion()
    e.load({"love": 0.9, "attachment": 0.9})
    e.perceive(_perceived(away_ms=em.ATTACHMENT_HALF_LIFE_MS + em.SILENCE_AFTER_MS))
    assert e.attachment == pytest.approx(em.ATTACHMENT_EQUILIBRIUM + (0.9 - em.ATTACHMENT_EQUILIBRIUM) / 2, abs=1e-3)
    assert e.love > e.attachment, "والحبُّ أبطأ خموداً"


def test_الدماغُ_القديم_يبدأ_تعلّقُه_من_حبّه_المحفوظ_ثم_يخمد() -> None:
    old = Emotion()
    old.load({"love": 0.998})  # نسخةُ 2026-10-08: الحبُّ كان التعلّقَ نفسه، ولا مفتاحَ للتعلّق
    assert old.attachment == pytest.approx(0.998)
    old.perceive(_perceived(away_ms=8 * DAY))
    assert old.attachment < 0.95, "ثمانيةُ أيامِ غيابٍ تُنزله عن السقف"


def test_التعوّد_والتحسّس() -> None:
    def joy_of(e: Emotion) -> float:
        before = e.feelings.basic["سعادة"]
        e.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.0))
        after = e.feelings.basic["سعادة"]
        return (after - before) / (1 - before)  # ما أخذه المدحُ من الباقي إلى السقف

    e = Emotion()
    e.perceive(_perceived())
    first = joy_of(e)
    for _ in range(8):
        e.perceive(_perceived())
        last = joy_of(e)
    assert last < first * 0.5, f"المدحُ التاسع قريباً يصعد بأقلّ من نصف الأوّل ({last:.2f} مقابل {first:.2f})"
    e.perceive(_perceived(away_ms=2 * HOUR))
    assert joy_of(e) > last * 1.5, "وبعد ساعتين يستردّ قوّته"
    away = Emotion()
    away.perceive(_perceived(away_ms=7 * DAY))
    assert joy_of(away) > first, "وأوّلُ مدحٍ بعد أسبوعِ غيابٍ أقوى من أوّل مدحٍ عادي (تحسّس)"


def test_لا_شعورَ_فوق_السقف_بعد_صمتٍ_طويل() -> None:
    e = Emotion()
    e.load({"basic": {"حزن": 0.999}, "love": 0.999, "attachment": 0.999})
    e.perceive(_perceived(away_ms=em.SILENCE_AFTER_MS + em.CEILING_HOLD_MS))
    assert max(e.feelings.basic.values()) <= em.CEILING and e.love <= em.CEILING and e.attachment <= em.CEILING


# ————— البند ٥: الهرمونُ يضبط الزمنَ ومعدّلَ التعلّم وعتبةَ الحفظ، لا الجواب —————


def test_الكورتيزولُ_يُبطئ_خمودَ_الحزن() -> None:
    calm, stressed = Emotion(), Emotion()
    for e in (calm, stressed):
        e.load({"basic": {"حزن": 0.8}})
    calm.perceive(_perceived(away_ms=3 * HOUR))
    stressed.perceive(_perceived(away_ms=3 * HOUR, soma=Soma(stress=1.0)))
    assert stressed.feelings.basic["حزن"] > calm.feelings.basic["حزن"] * 1.3


def test_الأوكسيتوسينُ_يزيد_ما_يرفعه_المدحُ_من_التعلّق() -> None:
    plain, held = Emotion(), Emotion()
    plain.perceive(_perceived())
    held.perceive(_perceived(soma=Soma(bond=1.0)))
    for e in (plain, held):
        e.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.0))
    assert held.attachment - em.ATTACHMENT_EQUILIBRIUM > (plain.attachment - em.ATTACHMENT_EQUILIBRIUM) * 1.4


async def test_الإثارةُ_تحفر_الذكرى_في_الحُصين() -> None:
    import zubair.brain.brain as brain_module

    calm = await born_with_heritage(0x61)
    aroused = copy.deepcopy(calm)
    aroused._soma = lambda moment: Soma(arousal=1.0)  # type: ignore[method-assign]
    clock = 1.7e12
    for z in (calm, aroused):
        for k in range(2):  # الجملة نفسُها مرّتين: الثانيةُ مكرّرةٌ حرفاً فجِدّتُها صفر، فيظهر ما ترفعه الإثارة وحدها
            await z.hear("القطة حيوان", at=clock + k * 20_000.0)
    novelty_calm = calm.hippocampus.all[-1].novelty
    novelty_aroused = aroused.hippocampus.all[-1].novelty
    assert novelty_calm < 1.0
    assert novelty_aroused == pytest.approx(novelty_calm + brain_module.AROUSAL_MEMORY * (1 - novelty_calm), abs=1e-6)


def test_المشاعرُ_تُحفَظ_وتُستعاد_بزمنها() -> None:
    e = Emotion()
    e.perceive(_perceived(away_ms=HOUR))
    e.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.2))
    again = Emotion()
    again.load(e.save())
    assert again.save() == e.save()
    Emotion().load({"habit": {"مدح": ["كثير", 1]}, "clock": float("nan"), "sensitized": "x"})  # فاسدٌ لا يُسقط
    assert replace(_perceived(), away_ms=0).away_ms == 0
