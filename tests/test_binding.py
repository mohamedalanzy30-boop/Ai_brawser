"""————— اختبار الربط والدوافع: الجُداري والجهاز الحوفي —————

الجُداري يُختبر بما لا يفعله أكثر ممّا يفعله: حقيقة ملفّقة أسوأ من لا حقيقة،
لأن زبير يجيب بها واثقاً فيتعلّم أبوه أن يكذّبه. والحوفي يُختبر بحدوده: قيمة
تخرج من [0,1] أو تصير NaN تُفسد كل قرار بعدها في الدماغ.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from zubair.brain.core.npu import cpu_compute
from zubair.brain.core.tensor import Rng, vec
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import DIMS, Interoception
from zubair.brain.lobes.limbic import (
    INSULA_ORDER,
    Amygdala,
    Cingulate,
    ConflictInput,
    DriveInput,
    Hypothalamus,
    Insula,
)
from zubair.brain.lobes.parietal import CONTRADICT_FACTOR, DOUBT_FLOOR, Parietal

compute = cpu_compute()
ARABIC = re.compile("[؀-ۿ]")

ZERO = DriveInput(
    unknown_count=0, repeated_input=False, away_ms=0, lessons_since_sleep=0, known_vocab=0
)


def lexicon_with(sentences: Sequence[str]) -> Lexicon:
    lexicon = Lexicon(Rng(0x4B1D))
    for sentence in sentences:
        lexicon.perceive(sentence, True)
    return lexicon


# ————— الفص الجُداري: الاستخلاص —————


def test_يستخلص_العلاقة_من_ستّ_صيغ_عربية() -> None:
    parietal = Parietal()
    lexicon = Lexicon(Rng(1))

    cases = [
        ("القطة هي حيوان", "قطه", "حيوان"),
        ("الكلب هو حيوان", "كلب", "حيوان"),
        ("التفاحة يعني فاكهة", "تفاحه", "فاكهه"),
        ("الجوال عبارة عن جهاز", "جوال", "جهاز"),
        ("هذه تفاحة", "هذه", "تفاحه"),
        ("البندورة خضار", "بندوره", "خضار"),
    ]

    for sentence, subject, obj in cases:
        bound = parietal.bind(lexicon.perceive(sentence, True), "TEACH_FACT")
        assert bound.subject == subject, f"موضوع «{sentence}»"
        assert bound.object == obj, f"محمول «{sentence}»"


def test_لا_يفبرك_علاقة_حيث_لا_علاقة() -> None:
    parietal = Parietal()
    lexicon = Lexicon(Rng(2))

    no_relation = [
        "شو القطة؟",  # سؤال لا تعليم
        "أحسنت",  # كلمة واحدة
        "مرحبا يا زبير",  # تحية
        "خرجت من البيت",  # «من» حرف جرّ لفعل لا رابط
        "القطة هي القطة",  # ترديد لا حقيقة
        "",  # فراغ
    ]

    for sentence in no_relation:
        bound = parietal.bind(lexicon.perceive(sentence, True), "TEACH_FACT")
        assert bound.subject is None, f"«{sentence}» لا موضوع فيها"
        assert bound.object is None, f"«{sentence}» لا محمول فيها"


# ————— الفص الجُداري: الثقة —————


def test_الثقة_تقاربية_التكرار_يقرّبها_من_الواحد_ولا_يبلغه() -> None:
    parietal = Parietal()
    first = parietal.learn_fact("قطه", "حيوان", 1, "أبوه")
    assert 0 < first.confidence < 1, f"ثقة أول سماع {first.confidence}"

    previous = first.confidence
    for i in range(50):
        again = parietal.learn_fact("قطه", "حيوان", i + 2, "أبوه")
        assert again.confidence >= previous, "التكرار لا يُنقص الثقة"
        assert again.confidence <= 1, f"لا تتجاوز الواحد أبداً ({again.confidence})"
        previous = again.confidence
    assert previous > 0.99, f"بلغت ما يقارب الواحد بعد خمسين تكراراً ({previous:.4f})"
    assert previous < 1, "ولا حقيقة في دماغه لا تقبل النقض"


def test_التصحيح_يهدم_الثقة_والإصرار_يقلب_الغالب_والمتهاوي_يُنسى() -> None:
    parietal = Parietal()
    parietal.learn_fact("قطه", "حيوان", 1, "أبوه")
    known = parietal.lookup("قطه")
    strong = known.confidence if known else 0

    parietal.contradict("قطه", "حيوان")
    hit = parietal.lookup("قطه")
    assert hit is None or hit.confidence < strong, "التكذيب يهدم الثقة لا يُبقيها"

    # الإصرار على بديل يقلب الغالب — لا كلمة واحدة تقلب معرفته
    other = Parietal()
    other.learn_fact("قطه", "حيوان", 1, "أبوه")
    other.learn_fact("قطه", "نبات", 2, "أبوه")
    still = other.lookup("قطه")
    assert still is not None and still.object == "حيوان", "لا يقلب معرفته من مرة واحدة"
    for i in range(6):
        other.learn_fact("قطه", "نبات", i + 3, "أبوه")
    flipped = other.lookup("قطه")
    assert flipped is not None and flipped.object == "نبات", "لكنه يقلبها بالإصرار"

    # الثقة المتهاوية تُزيل الحقيقة كلها: خير له أن يجهل من أن يعرف خطأ
    doomed = Parietal()
    doomed.learn_fact("بندوره", "حيوان", 1, "أبوه")
    for _ in range(8):
        doomed.contradict("بندوره", "حيوان")
    assert doomed.lookup("بندوره") is None, "سقطت الحقيقة بعد الإصرار على تكذيبها"


def test_تكذيبان_يسقطان_أي_حقيقة_مهما_تكرّرت() -> None:
    """حارسُ اقتران `CONTRADICT_FACTOR` بـ`DOUBT_FLOOR`.

    العددُ **اثنان ثابتاً**: لا يشتري التكرارُ تكذيباً ثالثاً أبداً، لأن الأب
    هو المرجع الوحيد فلا يُعاند بما علّمه هو. وقِيس أن الامتحان لا يحرس هذا:
    رُفع العامل إلى ٠٫٦ فبقي ١٧٤/١٧٤ و«النفي والتصحيح» ٩/٩ لم يهتزّ. فهذا
    الاختبار وحده يقف في وجه انفكاكهما.
    """
    assert CONTRADICT_FACTOR**2 < DOUBT_FLOOR, (
        f"شرط الاقتران انكسر: {CONTRADICT_FACTOR}² = {CONTRADICT_FACTOR**2:.3f} "
        f"ليست دون {DOUBT_FLOOR} — فصار عددُ التكذيبات يتبع عددَ التكرارات"
    )

    for lessons in (1, 3, 10, 50):
        parietal = Parietal()
        for tick in range(lessons):
            parietal.learn_fact("قطه", "حيوان", tick, "أبوه")
        taught = parietal.lookup("قطه")
        assert taught is not None, f"لم تُحفظ بعد {lessons} درساً"

        parietal.contradict("قطه", "حيوان")
        assert parietal.lookup("قطه") is not None, (
            f"تكذيبٌ واحد أسقطها بعد {lessons} درساً — والواحدة لا تكفي"
        )
        parietal.contradict("قطه", "حيوان")
        assert parietal.lookup("قطه") is None, (
            f"نجت من تكذيبين بعد {lessons} درساً (ثقتها {taught.confidence:.4f}) — "
            "والتكرار لا يشتري حصانةً من تصحيح الأب"
        )


# ————— الفص الجُداري: التعميم —————


def test_يعمّم_على_الشبيه_القريب_ويسكت_حين_يكون_الشبه_بعيداً() -> None:
    lexicon = lexicon_with(["القطة حيوان", "الكلب حيوان", "التفاحة فاكهة"])
    parietal = Parietal()
    parietal.learn_fact("قطه", "حيوان", 1, "أبوه")
    parietal.learn_fact("تفاحه", "فاكهه", 2, "أبوه")

    # «القطط» جمعُ ما عُلّمه: تشترك معه في ملامح حروفه فتتجاوز العتبة. القياس على
    # الملامح لا على معنى متعلَّم، لأن كلمة لم يسمعها قط لا تمثيل لها بعد.
    near = parietal.generalize("قطط", lexicon)
    assert near is not None, "نقل محمولاً إلى موضوع لم يُعلَّم قط"
    assert near.fact.object == "حيوان", "ومن أقرب شبيه لا من أي حقيقة"
    assert near.similarity >= 0.3, f"الشبه فوق العتبة ({near.similarity:.3f})"
    taught = parietal.lookup("قطه")
    assert near.fact.confidence < (taught.confidence if taught else 1), (
        "وثقة التخمين أدنى من ثقة الدرس الذي قِيس عليه"
    )
    assert "تعميم" in near.fact.taught_by, "ويُفصح أنه تخمين لا درس"

    # العتبة تُقاس بما تمنعه لا بما تسمح به: التعميم بلا عتبة يجعل كل مجهول
    # «حيواناً» لأن شيئاً في دماغه أقرب إليه من غيره — والأقرب ليس قريباً بالضرورة.
    for stranger in ("برتقال", "زجزج", "خ", "كمبيوتر", "مستشفي"):
        guess = parietal.generalize(stranger, lexicon)
        if guess is not None:
            assert guess.similarity >= 0.3, (
                f"«{stranger}» عُمّم عليه بشبه {guess.similarity:.3f} — فوق العتبة"
            )

    # وما يعرفه صريحاً لا يُخمَّن: الدرس أصدق من القياس عليه
    assert parietal.generalize("قطه", lexicon) is None, "لا تخمين فيما عُلّم صريحاً"
    assert parietal.generalize("القطة", lexicon) is None, "ولو جاء معرَّفاً بأل"


def test_تعادلٌ_بين_مرشّحين_يُعاد_لا_يُسقَط_صامتاً(monkeypatch) -> None:
    """نفس التعادل الذي تُسقطه `generalize()` صامتاً عند بوابة الهامش — لكن
    `ambiguous_kin` تُبقي هوية الطرفين بدل أن تكتفي بإسقاط أحدهما.

    و«قطل» مقيسٌ فعلاً: تشابهه بـ«فطل» 0.332 وبـ«قطه» 0.326 — فرقٌ 0.006 دون
    الهامش المطلوب (0.05)، وكلاهما فوق العتبة (0.3) منفرداً.

    ويُعزَل شرطُ **الجذر المشترك** (`shares_root`) هنا: هذا اختبارُ آلية التعادل بكلماتٍ اصطناعية
    (حرفٌ واحد يفرق بينها)، لا اختبارُ القرابة الحقيقية — وشرطُ الجذر يحرسه `test_memory_live`.
    """
    monkeypatch.setattr("zubair.brain.lobes.parietal.shares_root", lambda a, b: True)
    lexicon = lexicon_with(["القطة حيوان", "الكلب حيوان", "الفيل حيوان", "التفاحة فاكهة"])
    parietal = Parietal()
    parietal.learn_fact("فطل", "نبات", 1, "أبوه")
    parietal.learn_fact("قطه", "معدن", 2, "أبوه")

    tie = parietal.ambiguous_kin("قطل", lexicon)
    assert tie is not None, "تعادلٌ حقيقي لم يُكتشف"
    subjects = {tie.first.subject, tie.second.subject}
    assert subjects == {"فطل", "قطه"}, f"مرشّحا التعادل خطأ: {subjects}"
    assert tie.first.object != tie.second.object, "لا معنى لسؤالٍ عن تعادلٍ جوابه واحد"

    # ونفسُ التعادل يُسقِط `generalize()` صامتة، لا يختار أحدهما بالمصادفة
    assert parietal.generalize("قطل", lexicon) is None, "التعادل يُسقَط لا يُختار عشوائياً"


def test_ولا_تعادل_حين_يتّفق_المرشّحان_في_الجواب() -> None:
    """جوابٌ واحدٌ من كليهما («حيوان») فلا التباس حقيقي يستحقّ سؤالاً — أياً
    كان المقصود، الجواب لا يتغيّر.
    """
    lexicon = lexicon_with(["القطة حيوان", "الكلب حيوان", "الفيل حيوان", "التفاحة فاكهة"])
    parietal = Parietal()
    parietal.learn_fact("فطل", "حيوان", 1, "أبوه")
    parietal.learn_fact("قطه", "حيوان", 2, "أبوه")

    assert parietal.ambiguous_kin("قطل", lexicon) is None, "جوابٌ واحدٌ من كليهما فلا تعادل"


def test_ولا_تعادل_مع_ما_يُعرف_صريحاً() -> None:
    lexicon = lexicon_with(["القطة حيوان", "الكلب حيوان", "الفيل حيوان", "التفاحة فاكهة"])
    parietal = Parietal()
    parietal.learn_fact("قطل", "جماد", 0, "أبوه")
    parietal.learn_fact("فطل", "نبات", 1, "أبوه")
    parietal.learn_fact("قطه", "معدن", 2, "أبوه")

    assert parietal.ambiguous_kin("قطل", lexicon) is None, "معرفةٌ مباشرة تُغني عن أي تعادل"


def test_الاستعادة_تحفظ_الحقائق_وثقتها_وبديلها() -> None:
    parietal = Parietal()
    parietal.learn_fact("قطه", "حيوان", 5, "أبوه")
    parietal.learn_fact("قطه", "حيوان", 6, "أبوه")
    parietal.learn_fact("قطه", "نبات", 7, "أبوه")
    parietal.learn_fact("دمشق", "مدينه", 8, "أبوه")
    expected = len(parietal.facts)
    known = parietal.lookup("قطه")
    confidence = known.confidence if known else 0

    fresh = Parietal()
    fresh.load(json.loads(json.dumps(parietal.save())))

    assert len(fresh.facts) == expected, "كل الحقائق انتقلت"
    restored = fresh.lookup("قطه")
    assert restored is not None and restored.object == "حيوان"
    assert abs(restored.confidence - confidence) < 1e-6, "بنفس الثقة"

    # والبديل المتنازع محفوظ أيضاً: بلاه يعود الإصرار من الصفر
    for i in range(5):
        fresh.learn_fact("قطه", "نبات", 20 + i, "أبوه")
    flipped = fresh.lookup("قطه")
    assert flipped is not None and flipped.object == "نبات", "البديل استُعيد فقلب الغالب"


def test_الحالة_العطبة_لا_تُسقط_الجُداري() -> None:
    parietal = Parietal()
    junk = [
        None,
        "نص",
        7,
        [],
        {},
        {"facts": "خطأ"},
        {
            "facts": [
                None,
                3,
                {"subject": ""},
                {"subject": "س", "object": "ص", "confidence": math.nan},
            ]
        },
    ]
    for bad in junk:
        parietal.load(bad)
    parietal.learn_fact("قطه", "حيوان", 1, "أبوه")


# ————— اللوزة —————


def test_اللوزة_تتعلّم_الخوف_بالاشتراط() -> None:
    amygdala = Amygdala(Rng(0xA1))
    meaning = vec(DIMS.meaning)
    meaning[:] = np.sin(np.arange(DIMS.meaning) * 0.3)

    before = amygdala.valence(meaning, compute)
    for _ in range(25):
        amygdala.condition(meaning, -1, 0.06)
    after = amygdala.valence(meaning, compute)

    assert after < before, f"الوسم صار أسلب ({before:.3f} ← {after:.3f})"
    assert after < -0.2, f"وصار سلبياً فعلاً ({after:.3f})"
    assert -1 <= after <= 1, "وبقي في مجاله"

    # والمدح يعكسه: ليس خوفاً دائماً بل وسماً يتبع التجربة
    for _ in range(40):
        amygdala.condition(meaning, 1, 0.06)
    assert amygdala.valence(meaning, compute) > after, "المدح المتكرّر يعكس الوسم"


# ————— الوطاء —————


def test_الفضول_من_الجهل_الحاضر_لا_من_العشوائية() -> None:
    hypothalamus = Hypothalamus()
    for _ in range(5):
        hypothalamus.update(replace(ZERO, unknown_count=4))
    curious = hypothalamus.state.curiosity
    for _ in range(5):
        hypothalamus.update(replace(ZERO, unknown_count=0))
    calm = hypothalamus.state.curiosity

    assert curious > calm, (
        f"الفضول يرتفع بالمجهول ويهدأ بلا مجهول ({curious:.2f} ← {calm:.2f})"
    )
    assert curious > 0.5, "ويبلغ حدّاً يدفعه للسؤال"


def test_الملل_من_تكرارك_والتعب_من_التعلّم_بلا_نوم() -> None:
    hypothalamus = Hypothalamus()
    hypothalamus.update(replace(ZERO, repeated_input=False))
    fresh = hypothalamus.state.boredom
    for _ in range(6):
        hypothalamus.update(replace(ZERO, repeated_input=True))
    bored = hypothalamus.state.boredom
    assert bored > fresh, f"الملل يرتفع بالتكرار ({fresh:.2f} ← {bored:.2f})"

    hypothalamus.update(replace(ZERO, repeated_input=False))
    assert hypothalamus.state.boredom < bored, "وجملة جديدة تُذهبه"

    # أربعون درساً بلا نوم تعبٌ تامّ — تعريفُ الإرادة الواحد (`will.SLEEP_AFTER_LESSONS`)، وكان الوطاءُ يحسبه بعشرين (حتى 2026-10-13)
    hypothalamus.update(replace(ZERO, lessons_since_sleep=40))
    assert hypothalamus.state.fatigue > 0.9, "التعلّم بلا تثبيت يُتعبه فيطلب النوم"
    hypothalamus.on_sleep()
    assert hypothalamus.state.fatigue == 0, "والنوم يُصفّر تعبه"
    assert hypothalamus.state.boredom == 0, "ومَلله"


def test_التعلّق_ينمو_بالصحبة_ويهبط_بالغياب_ولا_ينكر_أباه_أبداً() -> None:
    hypothalamus = Hypothalamus()
    for _ in range(200):
        hypothalamus.update(ZERO)
    attached = hypothalamus.state.familiarity
    assert attached > 0.3, f"التعلّق نما بطول الصحبة ({attached:.2f})"

    # سنة غياب كاملة
    hypothalamus.update(replace(ZERO, away_ms=365 * 24 * 60 * 60 * 1000))
    faded = hypothalamus.state.familiarity
    assert faded < attached, f"هبط بالغياب ({attached:.2f} ← {faded:.2f})"
    assert faded >= 0.25, f"ولم ينزل عن أرضيته: لا ينكر أباه ({faded:.2f})"


def test_كل_دوافعه_في_مجالها_ولو_كانت_المدخلات_متطرّفة() -> None:
    hypothalamus = Hypothalamus()
    extremes = [
        DriveInput(
            unknown_count=10**9,
            repeated_input=True,
            away_ms=1e15,
            lessons_since_sleep=10**6,
            known_vocab=10**9,
        ),
        DriveInput(
            unknown_count=-5,
            repeated_input=False,
            away_ms=-1,
            lessons_since_sleep=-10,
            known_vocab=-100,
        ),
        DriveInput(
            unknown_count=math.nan,  # type: ignore[arg-type]
            repeated_input=True,
            away_ms=math.nan,
            lessons_since_sleep=math.nan,  # type: ignore[arg-type]
            known_vocab=math.nan,  # type: ignore[arg-type]
        ),
        DriveInput(
            unknown_count=math.inf,  # type: ignore[arg-type]
            repeated_input=False,
            away_ms=math.inf,
            lessons_since_sleep=math.inf,  # type: ignore[arg-type]
            known_vocab=math.inf,  # type: ignore[arg-type]
        ),
    ]

    for _ in range(25):
        for drive in extremes:
            state = hypothalamus.update(drive)
            for key in INSULA_ORDER:
                value = getattr(state, key)
                assert math.isfinite(value), f"{key} رقم صحيح لا NaN"
                assert 0 <= value <= 1, f"{key} = {value} داخل [0,1]"


# ————— الجزيرة —————


def test_الجزيرة_تُشفّر_حاله_بترتيب_ثابت_معلن() -> None:
    insula = Insula()
    state = Interoception(
        arousal=0.9, fatigue=0.1, curiosity=0.7, familiarity=0.4, boredom=0.2, confidence=0.5
    )
    encoded = insula.encode(state)

    assert len(encoded) == len(INSULA_ORDER), "ستّة أبعاد"
    # الترتيب ليس تفصيلاً: أوزان العُقد القاعدية تتعلّم عليه، وتغييره يُفسد ما تعلّمه
    for index, key in enumerate(INSULA_ORDER):
        assert abs(float(encoded[index]) - getattr(state, key)) < 1e-6, (
            f"البُعد {index} هو {key}"
        )


# (حُذف 2026-10-13 اختبارُ `Insula.express`: شكوى حاله بلا مُنادٍ في التطبيق — الدالّةُ حُذفت معه.)


# ————— الحزام الحوفي —————


def test_الحزام_يفرّق_اليقين_من_الجهل() -> None:
    cingulate = Cingulate()

    certain = cingulate.conflict(
        ConflictInput(
            intent_probs=np.array([0.97, 0.01, 0.01, 0.01], dtype=np.float32),
            recall_score=0.95,
            fact_confidence=0.9,
            valence=0.5,
        )
    )
    lost = cingulate.conflict(
        ConflictInput(
            intent_probs=np.array([0.25, 0.25, 0.25, 0.25], dtype=np.float32),
            recall_score=0,
            fact_confidence=0,
            valence=-0.8,
        )
    )

    assert certain.level < lost.level, (
        f"اليقين أدنى تعارضاً ({certain.level:.2f} < {lost.level:.2f})"
    )
    assert certain.level < 0.3, "واليقين التام تعارضه ضئيل"
    assert lost.level > 0.7, "والجهل التام تعارضه مرتفع"
    assert len(lost.reason) > 0, "ويسمّي أقوى مصدر لتعارضه"
    assert ARABIC.search(lost.reason), "بالعربية كي يُعرض للأب"


def test_الحزام_لا_ينهار_على_مدخلات_فارغة_أو_شاذّة() -> None:
    cingulate = Cingulate()
    inputs = [
        ConflictInput(
            intent_probs=vec(0),
            recall_score=math.nan,
            fact_confidence=math.nan,
            valence=math.nan,
        ),
        ConflictInput(intent_probs=vec(9), recall_score=-5, fact_confidence=99, valence=-99),
        ConflictInput(
            intent_probs=np.array([1], dtype=np.float32),
            recall_score=math.inf,
            fact_confidence=0.5,
            valence=0,
        ),
    ]
    for data in inputs:
        out = cingulate.conflict(data)
        assert math.isfinite(out.level) and 0 <= out.level <= 1, (
            f"التعارض {out.level} في مجاله"
        )


def test_الحوفي_يحفظ_حاله_ويستعيده() -> None:
    hypothalamus = Hypothalamus()
    for _ in range(30):
        hypothalamus.update(replace(ZERO, unknown_count=3, known_vocab=40))
    expected = replace(hypothalamus.state)

    fresh = Hypothalamus()
    fresh.load(json.loads(json.dumps(hypothalamus.save())))
    for key in INSULA_ORDER:
        assert abs(getattr(fresh.state, key) - getattr(expected, key)) < 1e-6, f"{key} استُعيد"

    for lobe in (Amygdala(Rng(1)), Insula(), Cingulate()):
        for bad in (None, "نص", 5, [], {}):
            lobe.load(bad)  # يتحمّل حالة عطبة
