"""————— اختبار الفهم: جذع الدماغ والفص الصدغي —————

أهم ما يُقاس هنا ليس أن الغريزة تصيب، بل أن **القشرة تتجاوزها بالتعليم**.
طفل لا يستطيع أن يخالف فطرته حين يعلّمه أبوه ليس طفلاً يتعلّم بل جدول أنماط.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from zubair.brain.core.npu import cpu_compute
from zubair.brain.core.tensor import Rng
from zubair.brain.core.text import Lexicon, Percept
from zubair.brain.core.types import INTENTS, Intent, Interoception
from zubair.brain.lobes.brainstem import Brainstem, Reflex
from zubair.brain.lobes.temporal import TemporalLobe
from zubair.brain.lobes.thalamus import GateResult, Thalamus

compute = cpu_compute()
MUTE = Reflex(intent="UNKNOWN", strength=0)


@dataclass(slots=True)
class Sensed:
    """المسار نفسه الذي يسلكه الدماغ: حاسّة ← غريزة ← بوابة ← فهم."""

    percept: Percept
    reflex: Reflex
    gate: GateResult


class Born:
    def __init__(self) -> None:
        rng = Rng(0x11CE)
        self.lexicon = Lexicon(rng)
        self.thalamus = Thalamus(rng)
        self.temporal = TemporalLobe(rng)
        self.stem = Brainstem()
        self.intero = Interoception(
            arousal=1, fatigue=0, curiosity=0.5, familiarity=0.3, boredom=0, confidence=0.1
        )

    def perceive(self, text: str, learn: bool = True) -> Sensed:
        percept = self.lexicon.perceive(text, learn)
        return Sensed(
            percept=percept,
            reflex=self.stem.reflex_intent(percept),
            gate=self.thalamus.gate(percept, self.intero, compute),
        )


# ————— جذع الدماغ —————


def test_الغريزة_تُخمّن_قصد_الأب_من_أنماط_سطحية() -> None:
    brain = Born()
    cases: list[tuple[str, Intent]] = [
        ("أحسنت يا زبير", "PRAISE"),
        ("لا، الصحيح غير هذا", "CORRECT"),
        ("شو القطة؟", "ASK"),
        ("اسمك زبير", "TEACH_NAME"),
        ("القطة هي حيوان", "TEACH_FACT"),
        ("هذه تُسمّى تفاحة", "TEACH_WORD"),
        ("مرحبا", "GREET"),
        ("القطة حيوان", "TEACH_FACT"),
    ]

    for text, expected in cases:
        sensed = brain.perceive(text)
        assert sensed.reflex.intent == expected, (
            f"«{text}» → {sensed.reflex.intent} والمنتظر {expected}"
        )
        assert 0 < sensed.reflex.strength <= 1, f"قوّة «{text}» في مجالها"
        assert len(sensed.percept.tokens) > 0


def test_الالتباسات_الخطرة_تُحسم_بالترتيب_لا_بالحظّ() -> None:
    brain = Born()

    # «لا، أحسنت في الأولى» تصحيحٌ فيه كلمة مدح. لو قُدّم المدح سمع ثناءً حيث وُبِّخ
    assert brain.perceive("لا، أحسنت في الأولى").reflex.intent == "CORRECT"

    # «ما اسمك؟» سؤالٌ لا تعليمُ اسم. لو قُدِّمت التسمية لسمّى نفسه بكلمة السؤال
    assert brain.perceive("ما اسمك؟").reflex.intent == "ASK"

    # «مرحبا اسمك زبير» درسٌ فيه تحية، والدرس أغلى من التحية
    assert brain.perceive("مرحبا اسمك زبير").reflex.intent == "TEACH_NAME"

    # «خرجت من البيت» ليست سؤالاً: «من» حرف جرّ لا أداة استفهام في هذا الموضع
    assert brain.perceive("خرجت من البيت").reflex.intent != "ASK"


def test_أول_درس_يُفهَم_ولو_كانت_كلماته_كلها_مجهولة() -> None:
    brain = Born()
    sensed = brain.perceive("القطة حيوان")

    # الشرط الذي انكشف بالقياس: كل كلمات أول درس مجهولة بالضرورة
    assert len(sensed.percept.unknown) == len(sensed.percept.tokens), "الكلمتان مجهولتان فعلاً"
    assert sensed.reflex.intent == "TEACH_FACT", (
        "البنية تُعرَف ولو جُهل المعنى — وإلا استحال التعلّم من الدرس الأول"
    )


def test_الصمت_ليس_قصداً() -> None:
    brain = Born()
    reflex = brain.perceive("   ").reflex
    assert reflex.intent == "UNKNOWN"
    assert reflex.strength == 0, "قوّة صفرية كي لا يتعلّم من لا شيء"


def test_اليقظة_تهبط_بالجلسة_وترتفع_بالراحة_ولا_تنزل_عن_أرضيتها() -> None:
    stem = Brainstem()
    at = 1_000_000
    first = stem.tick(at)
    assert first.ticks == 1
    assert first.away_ms == 0, "أول نبضة لا غياب قبلها"

    for _ in range(60):
        at += 1000
        stem.tick(at)
    tired = stem.tick(at + 1000).arousal
    assert tired < first.arousal, f"اليقظة هبطت ({first.arousal:.2f} ← {tired:.2f})"
    assert tired >= 0.2, "لا تنزل عن أرضيتها: دماغ بلا يقظة لا يستجيب"

    rested = stem.tick(at + 60 * 60 * 1000)
    assert rested.arousal > tired, "الراحة تُعيد يقظته"
    assert rested.away_ms > 0, "يعرف كم غاب أبوه"

    stem.on_sleep()
    # النوم يُعيدها كاملة، ثم تستهلك النبضة التالية جزءاً منها: نقيس أنها عادت
    # إلى ما يقارب الكمال لا أنها تساوي واحداً بالضبط — النبضة نفسها تُتعب
    after_sleep = stem.tick(at + 2 * 60 * 60 * 1000).arousal
    assert after_sleep > tired and after_sleep >= 0.95, (
        f"النوم يُعيد يقظته ({tired:.3f} ← {after_sleep:.3f})"
    )


# ————— الفص الصدغي —————


def test_الوليد_يعتمد_على_غريزته_قصده_هو_قصدها() -> None:
    brain = Born()
    s = brain.perceive("أحسنت")
    understanding = brain.temporal.understand(s.percept, s.gate.bag, s.reflex, compute)

    assert understanding.intent == s.reflex.intent, "بلا تعليم، الغريزة هي الحاكم"
    assert len(understanding.meaning) == 64
    assert len(understanding.intent_probs) == len(INTENTS)
    probs = understanding.intent_probs
    assert bool(np.isfinite(probs).all()) and bool((probs >= 0).all())


def test_التعليم_يخفض_خسارته_التدريب_يعمل_فعلاً() -> None:
    brain = Born()
    samples: list[tuple[str, Intent]] = [
        ("القطة حيوان", "TEACH_FACT"),
        ("شو القطة؟", "ASK"),
        ("أحسنت", "PRAISE"),
        ("لا خطأ", "CORRECT"),
        ("مرحبا", "GREET"),
    ]
    prepared = [(brain.perceive(text), intent) for text, intent in samples]

    first_loss = 0.0
    last_loss = 0.0
    for epoch in range(25):
        total = 0.0
        for sensed, intent in prepared:
            total += brain.temporal.teach_intent(sensed.percept, sensed.gate.bag, intent, 0.03)
        if epoch == 0:
            first_loss = total / len(prepared)
        last_loss = total / len(prepared)

    assert last_loss < first_loss * 0.5, (
        f"الخسارة هبطت إلى أقلّ من نصفها ({first_loss:.3f} ← {last_loss:.3f})"
    )

    # وما تعلّمه يُقرأ فعلاً في تصنيفه، لا في الخسارة وحدها
    right = 0
    for sensed, intent in prepared:
        understanding = brain.temporal.understand(sensed.percept, sensed.gate.bag, MUTE, compute)
        if understanding.intent == intent:
            right += 1
    assert right >= 4, f"صنّف {right} من {len(prepared)} صحيحاً بلا معونة غريزته"


def test_الطفل_يتجاوز_غريزته_بالتعليم() -> None:
    brain = Born()
    # جملة تخطئ فيها الغريزة. تُسمَع مرتين أولاً: في المرة الأولى كل كلماتها
    # مجهولة فتُقرأ «جهلاً» لا «كلاماً عادياً»، وفرق الحالتين مقصود في الجذع.
    brain.perceive("الجو حلو اليوم كثير")
    s = brain.perceive("الجو حلو اليوم كثير")
    assert s.reflex.intent == "CHITCHAT", "الغريزة تقرؤها كلاماً عادياً"

    before = brain.temporal.understand(s.percept, s.gate.bag, s.reflex, compute)
    assert before.intent == "CHITCHAT", "وقبل التعليم يتبع غريزته"

    # الأب يصرّ أنها تعليم حقيقة، ثلاثين مرة — كأب يكرّر على ابنه
    for _ in range(30):
        brain.temporal.teach_intent(s.percept, s.gate.bag, "TEACH_FACT", 0.04)

    after = brain.temporal.understand(s.percept, s.gate.bag, s.reflex, compute)
    assert after.intent == "TEACH_FACT", (
        f"تجاوز غريزته: كانت تقول {s.reflex.intent} فصار يقول {after.intent}"
    )


def test_يقين_قشرته_يزيد_بالتعليم_لا_يقين_غريزته() -> None:
    brain = Born()
    s = brain.perceive("القطة حيوان")

    # الغريزة تُحيَّد في القياس، وهذا ليس تسهيلاً بل هو المقصود: الوليد يبدو
    # **قاطعاً** لأن غريزته ترميز واحد ساخن فإنتروبياه صفر، فلو قِسنا القصد
    # الممزوج لقِسنا يقيناً موروثاً لا يقيناً متعلَّماً.
    before = brain.temporal.understand(s.percept, s.gate.bag, MUTE, compute)
    assert before.uncertainty > 0.8, (
        f"الوليد لا تعرف قشرته شيئاً فاحتمالاته موزّعة ({before.uncertainty:.3f})"
    )

    for _ in range(40):
        brain.temporal.teach_intent(s.percept, s.gate.bag, "TEACH_FACT", 0.04)
    after = brain.temporal.understand(s.percept, s.gate.bag, MUTE, compute)

    assert after.uncertainty < before.uncertainty * 0.7, (
        f"عدم يقين قشرته هبط ({before.uncertainty:.3f} ← {after.uncertainty:.3f})"
    )
    assert after.uncertainty >= 0 and before.uncertainty <= 1, "الإنتروبيا المعيارية في [0,1]"


def test_الاستعادة_تحفظ_ما_تعلّمه_وعدد_دروسه() -> None:
    brain = Born()
    s = brain.perceive("الجو حلو اليوم كثير")
    for _ in range(30):
        brain.temporal.teach_intent(s.percept, s.gate.bag, "TEACH_FACT", 0.04)
    expected = brain.temporal.understand(s.percept, s.gate.bag, s.reflex, compute)
    saved = json.loads(json.dumps(brain.temporal.save()))

    fresh = TemporalLobe(Rng(0x999))
    fresh.load(saved)
    restored = fresh.understand(s.percept, s.gate.bag, s.reflex, compute)

    assert restored.intent == expected.intent, "نفس القصد بعد الاستعادة"
    assert fresh.lesson_count == brain.temporal.lesson_count, "عدد الدروس محفوظ"
    # وزن الغريزة يعتمد على عدد الدروس، فلو ضاع العدد لعاد يتبع فطرته
    assert fresh.lesson_count >= 30


def test_الحالة_العطبة_تُتجاهل_ولا_تُسقط_الفص() -> None:
    lobe = TemporalLobe(Rng(1))
    for bad in (None, "نص", 42, [], {}, {"encoder": "خطأ", "head": None, "lessons": -5}):
        lobe.load(bad)
    assert lobe.lesson_count >= 0, "وعدّاده يبقى سليماً"


def test_الفصّان_يعملان_بلا_متصفّح() -> None:
    brain = Born()
    s = brain.perceive("القطة حيوان")
    understanding = brain.temporal.understand(s.percept, s.gate.bag, s.reflex, compute)
    assert len(understanding.meaning) > 0
