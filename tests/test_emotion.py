"""————— اختبار المشاعر —————

أسهل ما يُزوَّر في مشروع كهذا هو المشاعر: يكفي أن تُسمّي رقماً «حزناً» فيبدو
أن للطفل مشاعر. فأكثر ما يُختبر هنا ليس وجودها بل **أن لكل شعور سببه وحده**،
وأن المعقّد **مزيجٌ فعلاً** لا اسمٌ ثالث: إن غاب أحد أطرافه سقط كلُّه.

ويُختبر أثرها في الفعل، لأن شعوراً لا يُغيّر سلوكاً ليس شعوراً بل عرضاً.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from typing import Any

from conftest import newborn

from zubair.brain.core.persist import MemoryStorage
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import Feedback, Interoception
from zubair.brain.lobes.emotion import (
    BASIC_EMOTIONS,
    BLEND_OF,
    COMPLEX_EMOTIONS,
    Emotion,
    Judged,
    Perceived,
)
from zubair.brain.lobes.syntax import Syntax

WEEK_MS = 7 * 24 * 60 * 60 * 1000


def inner(**over: Any) -> Interoception:
    base = Interoception(
        arousal=1, fatigue=0, curiosity=0.3, familiarity=0.4, boredom=0, confidence=0.4
    )
    return replace(base, **over) if over else base


def seen(**over: Any) -> Perceived:
    base = Perceived(
        valence=0, conflict=0, intero=inner(), novelty=0, others_have=False, away_ms=0
    )
    return replace(base, **over) if over else base


# ————— الستّ الأساسية —————


def test_المشاعر_الستّ_الأساسية_والأربع_المعقّدة_موجودة_بأسمائها() -> None:
    assert list(BASIC_EMOTIONS) == ["سعادة", "حزن", "خوف", "غضب", "اشمئزاز", "مفاجأة"]
    assert list(COMPLEX_EMOTIONS) == ["فخر", "ذنب", "غيرة", "حنين"]

    rows = Emotion().list()
    assert len(rows) == 10
    assert len([r for r in rows if r.complex]) == 4


def test_السعادة_من_المدح_والحزن_من_التصحيح() -> None:
    praised = Emotion()
    praised.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.6))
    joy = praised.feelings.basic["سعادة"]
    assert joy > 0.6, f"المدح يُسعده ({joy:.2f})"
    assert praised.feelings.basic["حزن"] < 0.05, "ولا يُحزنه"

    corrected = Emotion()
    corrected.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.6))
    sad = corrected.feelings.basic["حزن"]
    assert sad > 0.5, f"والتصحيح يُحزنه ({sad:.2f})"
    assert corrected.feelings.basic["سعادة"] < 0.05, "ولا يُسعده"


def test_الخوف_من_الأذى_المباغت_والاشمئزاز_من_المستمرّ() -> None:
    startled = Emotion()
    startled.startled(-0.8)
    fear = startled.feelings.basic["خوف"]
    disgust_once = startled.feelings.basic["اشمئزاز"]
    assert fear > 0.5, f"المباغت يُخيف ({fear:.2f})"
    assert fear > disgust_once * 3, "ولا يُقزّز"

    repelled = Emotion()
    for _ in range(4):
        repelled.startled(-0.8)
    disgust = repelled.feelings.basic["اشمئزاز"]
    assert disgust > repelled.feelings.basic["خوف"], (
        f"المستمرّ يُقزّز أكثر مما يُخيف "
        f"(اشمئزاز {disgust:.2f} مقابل خوف {repelled.feelings.basic['خوف']:.2f})"
    )


def test_اللمسة_اللطيفة_تُسعده() -> None:
    touched = Emotion()
    touched.startled(0.7)
    assert touched.feelings.basic["سعادة"] > 0.25
    assert touched.feelings.basic["خوف"] == 0


def test_حزنٌ_أقرّه_حكم_الأب_لا_تمحوه_لمساتٌ_عابرة() -> None:
    # startled يصل عشرات المرّات بين نبضتين (لمسة، حركة جهاز) — فلو اضمحلّت به
    # كل المشاعر كما تضمحلّ بالنبضة لمحت لمسةٌ واحدة حزناً أقرّه أبوه قبل قليل.
    emotion = Emotion()
    for _ in range(3):
        emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))
    sad_before = emotion.feelings.basic["حزن"]
    assert sad_before > 0.2, f"تصحيحاتٌ متتابعة تُحزنه أولاً ({sad_before:.2f})"

    for _ in range(10):
        emotion.startled(0.1)
    sad_after = emotion.feelings.basic["حزن"]
    assert sad_after == sad_before, (
        f"عشر لمساتٍ لطيفة لا تمسّ حزناً لا رأي لها فيه ({sad_before:.2f} ← {sad_after:.2f})"
    )


def test_الغضب_من_تراكم_الإحباط_لا_من_تصحيح_واحد() -> None:
    emotion = Emotion()
    emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))
    assert emotion.feelings.basic["غضب"] == 0, "تصحيحٌ واحد لا يُغضب: الخطأ ليس إهانة"

    for _ in range(3):
        emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.4))
    after_four = emotion.feelings.basic["غضب"]
    assert after_four > 0.3, f"وأربعةٌ متتابعة تُحبطه فتُغضبه ({after_four:.2f})"

    emotion.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.5))
    emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.4))
    assert emotion.feelings.basic["غضب"] < after_four, "ومدحةٌ واحدة تُصفّر عدّاد الإحباط"


def test_المفاجأة_ردّ_فعل_قصير_تخمد_أسرع_من_الحزن() -> None:
    emotion = Emotion()
    emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-1))
    surprise_0 = emotion.feelings.basic["مفاجأة"]
    sad_0 = emotion.feelings.basic["حزن"]
    assert surprise_0 > 0.5, f"فاجأه حكمك ({surprise_0:.2f})"

    for _ in range(3):
        emotion.perceive(seen())
    surprise_3 = emotion.feelings.basic["مفاجأة"]
    sad_3 = emotion.feelings.basic["حزن"]

    assert surprise_3 < surprise_0 * 0.05, (
        f"المفاجأة تزول في ثلاث نبضات ({surprise_0:.2f} ← {surprise_3:.3f})"
    )
    assert sad_3 > sad_0 * 0.6, f"والحزن يبقى ({sad_0:.2f} ← {sad_3:.2f})"


# ————— المعقّدة: أنها مزيجٌ فعلاً —————


def test_الذنب_لا_يقوم_إلا_باجتماع_الحزن_والخوف_والغضب() -> None:
    assert list(BLEND_OF["ذنب"]) == ["حزن", "خوف", "غضب"]

    sad_only = Emotion()
    sad_only.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))
    assert sad_only.feelings.basic["حزن"] > 0.5, "حزنه قائم"
    assert sad_only.feelings.complex["ذنب"] == 0, "ولا ذنب: الغضب غائب فسقط المزيج"

    guilty = Emotion()
    for _ in range(4):
        guilty.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.4))
    f = guilty.feelings
    for part in BLEND_OF["ذنب"]:
        assert f.basic[part] > 0.2, f"{part} حاضر ({f.basic[part]:.2f})"
    assert f.complex["ذنب"] > 0.25, f"فقام الذنب ({f.complex['ذنب']:.2f})"


def test_الذنب_موجّه_نحو_النفس() -> None:
    # شرط «التفكير» في الشعور المعقّد: أن يرى الخطأ خطأه هو. ومن أقرّ بجهله ثم
    # علّمه أبوه لم يُذنب.
    claimed = Emotion()
    admitted = Emotion()
    for _ in range(4):
        claimed.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.4))
        admitted.judged(Judged(reward=-1, strategy="ADMIT", dopamine=-0.4))

    jazm = claimed.feelings.complex["ذنب"]
    iqrar = admitted.feelings.complex["ذنب"]
    assert jazm > iqrar * 2.5, (
        f"ذنبُ من جزم أضعافُ ذنبِ من أقرّ بجهله ({jazm:.2f} مقابل {iqrar:.2f})"
    )


def test_الفخر_مدحٌ_على_إنجاز_من_عنده_لا_على_تحيّة() -> None:
    assert list(BLEND_OF["فخر"]) == ["سعادة"]

    achiever = Emotion()
    achiever.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.7))
    greeter = Emotion()
    greeter.judged(Judged(reward=1, strategy="GREET_BACK", dopamine=0.7))

    assert abs(achiever.feelings.basic["سعادة"] - greeter.feelings.basic["سعادة"]) < 0.01, (
        "سعادتهما واحدة: المدح مدح"
    )
    assert achiever.feelings.complex["فخر"] > greeter.feelings.complex["فخر"] * 3, (
        f"والفخر لمن أنجز وحده ({achiever.feelings.complex['فخر']:.2f} "
        f"مقابل {greeter.feelings.complex['فخر']:.2f})"
    )


def test_الغيرة_لا_تقوم_إلا_مما_عند_غيره() -> None:
    assert list(BLEND_OF["غيرة"]) == ["غضب", "حزن"]

    frustrated = seen(
        valence=-0.6, conflict=0.8, intero=inner(boredom=0.9, familiarity=0.5)
    )

    jealous = Emotion()
    content = Emotion()
    for _ in range(5):
        jealous.perceive(replace(frustrated, others_have=True))
        content.perceive(replace(frustrated, others_have=False))

    assert jealous.feelings.basic["غضب"] > 0.2 and jealous.feelings.basic["حزن"] > 0.2, (
        "طرفا الغيرة قائمان في الحالتين"
    )
    assert abs(content.feelings.basic["غضب"] - jealous.feelings.basic["غضب"]) < 0.01, (
        "وغضبهما واحد"
    )
    assert content.feelings.complex["غيرة"] == 0, "ولا غيرة بلا شيء عند غيره"
    assert jealous.feelings.complex["غيرة"] > 0.15, (
        f"والغيرة تقوم بذكره ({jealous.feelings.complex['غيرة']:.2f})"
    )


def test_الحنين_محبّةٌ_وحزنٌ_على_الماضي_لا_حزنٌ_حاضر() -> None:
    away = Emotion()
    present = Emotion()
    for _ in range(4):
        away.perceive(seen(away_ms=WEEK_MS, intero=inner(familiarity=0.7)))
        present.perceive(seen(valence=-0.7, away_ms=0, intero=inner(familiarity=0.7)))

    assert present.feelings.basic["حزن"] > 0.3, "الحاضر عنده حزنٌ قائم"
    assert present.feelings.complex["حنين"] == 0, "ولا حنين: لا عهد بعيد"
    assert away.feelings.complex["حنين"] > 0.2, (
        f"والغياب يُورث حنيناً ({away.feelings.complex['حنين']:.2f})"
    )


# ————— أثر المشاعر في الفعل —————


def test_الغضب_يدفعه_للتجريب_والفرح_والخوف_يثبّتانه() -> None:
    angry = Emotion()
    for _ in range(4):
        angry.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.4))
    assert angry.temperature_shift > 0.1, f"الغاضب يعاند فيجرّب ({angry.temperature_shift:.2f})"

    happy = Emotion()
    happy.judged(Judged(reward=1, strategy="ANSWER_MEMORY", dopamine=0.7))
    assert happy.temperature_shift < 0, (
        f"والفرِح يلتزم ما أرضى أباه ({happy.temperature_shift:.2f})"
    )

    afraid = Emotion()
    afraid.startled(-0.9)
    assert afraid.temperature_shift < 0, (
        f"والخائف يتجمّد على المأمون ({afraid.temperature_shift:.2f})"
    )


def test_ما_يُشعِر_يُحفَر_أعمق() -> None:
    calm = Emotion()
    assert abs(calm.imprint - 1) < 0.01, "الهادئ يوسم بمعدّله الطبيعي"

    shaken = Emotion()
    shaken.startled(-0.95)
    assert shaken.imprint > 1.5, f"والمذعور يوسم أضعافاً ({shaken.imprint:.2f})"


def test_النوم_يهدّئ_ولا_يمحو() -> None:
    emotion = Emotion()
    for _ in range(3):
        emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))
    before = emotion.feelings.basic["حزن"]

    emotion.on_sleep()
    after = emotion.feelings.basic["حزن"]
    assert after < before * 0.5, f"يستيقظ أهدأ ({before:.2f} ← {after:.2f})"
    assert after > 0, "ولا يستيقظ خالياً: النوم ليس محواً"


def test_لا_ينهار_على_قيم_شاذّة() -> None:
    emotion = Emotion()
    emotion.startled(math.nan)
    emotion.judged(Judged(reward=math.nan, strategy="ADMIT", dopamine=math.inf))
    emotion.perceive(seen(valence=math.nan, conflict=math.inf, novelty=-5, away_ms=-1))

    for value in emotion.feelings.basic.values():
        assert math.isfinite(value) and 0 <= value <= 1, f"شعورٌ في مداه ({value})"
    for value in emotion.feelings.complex.values():
        assert math.isfinite(value) and 0 <= value <= 1, f"مزيجٌ في مداه ({value})"


def test_مشاعره_تُحفظ_وتُستعاد() -> None:
    emotion = Emotion()
    for _ in range(3):
        emotion.judged(Judged(reward=-1, strategy="ANSWER_MEMORY", dopamine=-0.5))
    saved = json.loads(json.dumps(emotion.save()))

    restored = Emotion()
    restored.load(saved)
    assert abs(restored.feelings.basic["حزن"] - emotion.feelings.basic["حزن"]) < 1e-6
    assert abs(restored.feelings.complex["ذنب"] - emotion.feelings.complex["ذنب"]) < 1e-6

    broken = Emotion()
    broken.load({"basic": None, "blame": "x"})
    assert math.isfinite(broken.feelings.basic["حزن"])


# ————— المِلك: مدخل الغيرة الوحيد —————


def test_يعرف_مَن_يملك_أبوه_أم_هو_أم_ثالث() -> None:
    syntax = Syntax()
    lexicon = Lexicon(Rng(0x2C1D))

    def owner(text: str) -> str | None:
        return syntax.possession(lexicon.perceive(text, True))

    assert owner("أنا عندي قطة") == "الأب", "المتكلّم أبوه"
    assert owner("أنت عندك قطة") == "زبير", "والمخاطَب هو نفسه"
    assert owner("أحمد عنده قطة") == "غيره"
    assert owner("القطة حيوان") is None, "ولا مِلك في الخبر"
    assert owner("ذهبت إلى البيت") is None, "«إلى» ليست مِلكاً وإن تشابهت صورتها"


# ————— في الدماغ كاملاً —————


async def test_فص_المشاعر_ظاهر_في_خريطة_دماغه() -> None:
    zubair = await newborn(0x6E11)
    lobe = next((lobe for lobe in zubair.lobes if lobe.name == "emotion"), None)
    assert lobe is not None, "موجود بين فصوصه"
    assert lobe.ar == "المشاعر"
    assert len(zubair.mood_list) == 10, "وعشرة مشاعر تُعرض للأب"


async def test_يشعر_بما_يجري_في_الحوار() -> None:
    zubair = await newborn(0x4411, heritage=True)
    await zubair.hear("القطة حيوان")
    out = await zubair.hear("شو القطة؟")
    await zubair.judge(Feedback(verdict="praise"))

    mood = zubair.mood
    assert mood.basic["سعادة"] > 0.5, f"المدح أسعده ({mood.basic['سعادة']:.2f})"
    assert mood.dominant is not None, "وله شعور غالب يُسمّى"
    assert len(out.trace) > 0


async def test_يشعر_ولا_يقول_شعوره_بعبارة() -> None:
    """كان يُلحق شعوره الغالب بكلامه («القطة حيوان، والفخر عندي 72٪ بحسب أرقامي»، وقبلها «مبسوط إني تذكّرت») —
    حُذف بمبدأ «لا تمثيل» (2026-10-18). والشعورُ قائمٌ يعمل بأثره: الشاهدُ أن له شعوراً غالباً."""
    grown = await newborn(0x77C2, heritage=True)
    await grown.hear("القطة حيوان")
    await grown.hear("شو القطة؟")
    await grown.judge(Feedback(verdict="praise"))

    assert grown.mood.dominant is not None
    said = await grown.hear("شو القطة؟")
    assert not re.search(r"عندي \d+٪|أرقامي|مبسوط|سعيد", said.text), f"لا يصف شعوره: «{said.text}»"

    # الوليد: يشعر ولا يصف
    baby = await newborn(0x77C3)
    first = await baby.hear("مرحبا")
    assert not re.search(r"مبسوط|سعيد|خايف|خائف|عندي \d+٪", first.text), (
        f"الوليد لا يصف شعوره: «{first.text}»"
    )


async def test_ما_تعلّمه_من_حكمك_بلا_جملة_سببٍ_لشعوره() -> None:
    """كان «شعر بـ«سعادة» — مدحتَه» و«عزّز أن … تُرضيك»: جدولُ أسبابٍ مكتوب يُعرض تحت الحكم، فحُذف (جرد الوهم ن١٤)."""
    zubair = await newborn(0x1B9C, heritage=True)
    await zubair.hear("القطة حيوان")
    await zubair.hear("شو القطة؟")
    result = await zubair.judge(Feedback(verdict="praise"))
    assert result.learned, "ما تعلّمه من الحكم يُعرض"
    assert not any("شعر بـ" in line or "تُرضيك" in line for line in result.learned), " | ".join(result.learned)


async def test_مشاعره_تبقى_بعد_إغلاق_التطبيق(store: MemoryStorage) -> None:
    first = await newborn(0x5F5F, storage=store)
    await first.hear("القطة حيوان")
    await first.hear("شو القطة؟")
    await first.judge(Feedback(verdict="correct", correction="القطة حيوان"))
    sad_before = first.mood.basic["حزن"]
    assert sad_before > 0.3, "حزنه قائم قبل الإغلاق"

    from zubair.brain.brain import Zubair

    second = await Zubair.create(storage=store, seed=0x5F5F)
    assert abs(second.mood.basic["حزن"] - sad_before) < 1e-6, "ويستيقظ بما نام عليه"
