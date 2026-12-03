"""————— اختبار الكلام: منطقة بروكا —————

هذا الفص هو ما يراه الأب، فاختباره اختبارُ الصدق قبل أن يكون اختبار وظيفة:
أن يُظهر التخمين تخميناً لا يقيناً، وأن يسأل عمّا يجهله فعلاً لا عمّا يُلفَّق
له، وأن يقول ما يعرف بلا حشو ولا استئذان.

وقد حُذف من هنا كل ما كان يقيس الأطوار: «الوليد يُثغثغ»، و«جملة المُهد أربع
كلمات». لم يبقَ طور، ولا ثغثغة، ولا حدٌّ يتغيّر بالسنّ — بل لسانٌ واحد.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

import numpy as np

from zubair.brain.core.tensor import Rng, vec
from zubair.brain.core.text import Lexicon
from zubair.brain.core.types import (
    MAX_SENTENCE_WORDS,
    STRATEGIES,
    Fact,
    Interoception,
    Strategy,
)
from zubair.brain.lobes.broca import Broca, SpeechRequest
from zubair.brain.lobes.hippocampus import Recall
from zubair.brain.lobes.parietal import Ambiguity, Generalization
from zubair.brain.lobes.temporal import Understanding

INTERO = Interoception(
    arousal=1, fatigue=0.1, curiosity=0.6, familiarity=0.5, boredom=0.1, confidence=0.3
)

HEDGES = ("أظن", "يمكن", "ربما", "مثل", "مو متأكّد", "لست متأكّد")
EXPLICIT = re.compile("مو متأكّد|لست متأكّد")
DANGLING = re.compile("[،؛:,\\-–—]$")
LATIN = re.compile("[a-zA-Z]")
ADMISSION = re.compile("ما بعرف|ما عندي|ما وصلني|لا أعرف|لا أملك|لم يصلني")
APOLOGY = re.compile("آسف|عفوا|سامحني")
BEGGING = re.compile("بدي أعرف|أريد أن أعرف")


def fact(subject: str, obj: str, confidence: float = 0.8) -> Fact:
    return Fact(
        subject=subject, object=obj, confidence=confidence, taught_by="أبوه", last_seen_tick=1
    )


def request(
    strategy: Strategy,
    *,
    said: str = "القطة حيوان",
    unknown: Sequence[str] | None = None,
    asked_before: Sequence[str] = (),
    known: Fact | None = None,
    generalized: Generalization | None = None,
    ambiguity: Ambiguity | None = None,
    topic: str | None = None,
    seed: int = 0x1234,
    lexicon: Lexicon | None = None,
) -> SpeechRequest:
    """يبني طلب كلام كاملاً كما يبنيه الدماغ، فلا يُختبر الفص في فراغ."""
    lex = lexicon if lexicon is not None else Lexicon(Rng(0x5A1D))
    percept = lex.perceive(said, True)
    return SpeechRequest(
        strategy=strategy,
        percept=percept,
        understanding=Understanding(
            meaning=vec(64),
            intent="ASK",
            intent_probs=np.array([0.6, 0.2, 0.2], dtype=np.float32),
            uncertainty=0.3,
        ),
        recall=Recall(),
        fact=known,
        generalized=generalized,
        ambiguity=ambiguity,
        topic=topic,
        intero=INTERO,
        unknown_words=percept.unknown if unknown is None else unknown,
        asked_before=asked_before,
        lexicon=lex,
        self_name="زبير",
        rng=Rng(seed),
    )


def word_count(text: str) -> int:
    return len([w for w in text.strip().split() if w])


def has_hedge(text: str) -> bool:
    return any(hedge in text for hedge in HEDGES)


# ————— حدُّ الجملة: واحدٌ لا سُلَّم —————


def test_جملته_تامّة_ولا_تتجاوز_حدّ_الوضوح() -> None:
    broca = Broca()
    for seed in range(50):
        for strategy in STRATEGIES:
            speech = broca.speak(
                request(
                    strategy,
                    seed=seed,
                    known=fact("قطه", "حيوان"),
                    generalized=Generalization(fact("قطط", "حيوان", 0.4), 0.4),
                )
            )
            assert word_count(speech.text) <= MAX_SENTENCE_WORDS, (
                f"[{strategy}] «{speech.text}» تجاوزت {MAX_SENTENCE_WORDS}"
            )


def test_ويقول_الحقيقة_جملةً_تامّة_لا_مقصوصةً_بحدّ_طور() -> None:
    # كان الوليد يعرف «القطة حيوان» فيقول «حيوان» وحدها لأن مرحلته لا تسمح
    # بكلمتين. وقد حُذف السُّلّم: ما يعرفه يقوله كما يعرفه.
    broca = Broca()
    full = 0
    for seed in range(30):
        speech = broca.speak(request("ANSWER_MEMORY", known=fact("قطه", "حيوان"), seed=seed))
        if "قطه" in speech.text or "القطة" in speech.text:
            full += 1
        assert "حيوان" in speech.text, f"يذكر المحمول: «{speech.text}»"
    assert full >= 25, f"ويذكر الموضوع معه في أكثر جمله ({full}/30)"


def test_لا_فراغ_ولا_فاصلة_معلّقة_في_آخر_كلامه() -> None:
    broca = Broca()
    for strategy in STRATEGIES:
        for seed in range(20):
            speech = broca.speak(request(strategy, seed=seed))
            assert speech.text.strip(), f"[{strategy}] لا يسكت"
            assert not DANGLING.search(speech.text.strip()), (
                f"[{strategy}] «{speech.text}» تنتهي بعلامة وصل معلّقة"
            )
            assert not LATIN.search(speech.text), "ولا حرف لاتيني في كلام عربي"


# ————— السؤال —————


def test_يسأل_عن_كلمة_يجهلها_فعلاً_وحاضرة_في_كلامك() -> None:
    broca = Broca()
    speech = broca.speak(
        request("ASK_QUESTION", said="عندي شيء اسمه كنكارو", unknown=["كنكارو"])
    )
    assert speech.kind == "question"
    assert speech.about == "كنكارو", "يُسمّي ما سأل عنه ليُسجّله الجبهي"
    assert "كنكارو" in speech.text, f"وسؤاله عنها فعلاً: «{speech.text}»"


def test_لا_يعيد_سؤالاً_سأله_يبحث_عن_جهل_آخر() -> None:
    broca = Broca()
    speech = broca.speak(
        request(
            "ASK_QUESTION",
            said="عندي كنكارو وأيضاً بنغول",
            unknown=["كنكارو", "بنغول"],
            asked_before=["كنكارو"],
        )
    )
    assert speech.about != "كنكارو", "لا يعيد ما سأل عنه"
    assert speech.about == "بنغول", "بل ينتقل إلى جهله الآخر"


def test_حين_لا_يجهل_شيئاً_حاضراً_يسأل_سؤالاً_عامّاً_ولا_يسكت() -> None:
    broca = Broca()
    lexicon = Lexicon(Rng(3))
    for _ in range(3):
        lexicon.perceive("القطة حيوان", True)
    speech = broca.speak(
        request(
            "ASK_QUESTION",
            said="القطة حيوان",
            unknown=[],
            asked_before=["قطه", "القطه", "حيوان"],
            lexicon=lexicon,
        )
    )
    assert speech.kind == "question"
    assert "؟" in speech.text, f"سؤالٌ فيه علامته: «{speech.text}»"


def test_تعادلٌ_بين_مرشّحين_يُسأل_عن_اسميهما_معاً() -> None:
    """تعادلٌ في التعميم يُقدَّم على كل سؤالٍ آخر — حتى لو كان في كلامه لفظٌ
    مجهول آخر: هو أخصّ ما يمكن أن يُسأل الآن.
    """
    broca = Broca()
    ambiguity = Ambiguity(
        first=fact("فيل", "حيوان"), second=fact("قطه", "معدن"), similarity=0.5
    )
    speech = broca.speak(
        request(
            "ASK_QUESTION",
            said="شو القطل؟",
            unknown=["قطل"],
            ambiguity=ambiguity,
            topic="قطل",
        )
    )
    assert speech.kind == "question"
    assert speech.about == "قطل", "يُسجَّل موضوع الحوار لا أحد المرشَّحين"
    assert "فيل" in speech.text and "قطه" in speech.text, f"يسمّي كليهما: «{speech.text}»"
    assert "؟" in speech.text


# ————— الصدق في التعبير عن يقينه —————


def test_الجواب_من_ذاكرة_صريحة_بلا_تحفّظ_والتعميم_بتحفّظ() -> None:
    broca = Broca()
    memory_hedged = 0
    general_hedged = 0
    for seed in range(30):
        from_memory = broca.speak(
            request("ANSWER_MEMORY", known=fact("قطه", "حيوان"), seed=seed)
        )
        if has_hedge(from_memory.text):
            memory_hedged += 1

        by_guess = broca.speak(
            request(
                "ANSWER_GENERAL",
                seed=seed,
                generalized=Generalization(fact("قطه", "حيوان", 0.5), 0.6),
            )
        )
        if has_hedge(by_guess.text):
            general_hedged += 1

    assert memory_hedged == 0, "التحفّظ في موضع اليقين كذبٌ معكوس: أبوه علّمه هذا بنفسه"
    assert general_hedged >= 25, f"والتخمين يظهر تخميناً ({general_hedged} من ٣٠)"


def test_شبه_بعيد_يستحقّ_تحفّظاً_أصرح() -> None:
    broca = Broca()
    explicit = 0
    for seed in range(20):
        speech = broca.speak(
            request(
                "ANSWER_GENERAL",
                seed=seed,
                generalized=Generalization(fact("قطه", "حيوان", 0.4), 0.35),
            )
        )
        if EXPLICIT.search(speech.text):
            explicit += 1
    assert explicit >= 18, f"يقول إنه غير متأكّد حين يكون الشبه بعيداً ({explicit} من ٢٠)"


def test_الإقرار_بالجهل_بيانُ_حدٍّ_لا_اعتذار_ولا_استجداء() -> None:
    broca = Broca()
    for seed in range(20):
        speech = broca.speak(request("ADMIT", seed=seed))
        assert speech.kind == "admission"
        assert ADMISSION.search(speech.text), f"يبيّن حدّ معرفته: «{speech.text}»"
        assert not APOLOGY.search(speech.text), "ولا يعتذر عن جهله"
        assert not BEGGING.search(speech.text), "ولا يستجدي"


# ————— اللهجة: كلامه يصير كلامك —————


def test_يتعلّم_لهجتك_خمس_جمل_شامية_تُحوّل_كلامه() -> None:
    shami = Broca()
    fusha = Broca()

    def count(broca: Broca, markers: Sequence[str]) -> int:
        hits = 0
        for seed in range(20):
            text = broca.speak(request("ADMIT", seed=seed)).text
            if any(marker in text for marker in markers):
                hits += 1
        return hits

    for sentence in ["شو هذا", "ليش هيك", "كيفك اليوم", "بدي أعرف كتير", "هاد منيح"]:
        shami.learn_style(sentence)
    for sentence in [
        "ماذا هذا",
        "لماذا هكذا",
        "كيف حالك",
        "أريد أن أعرف كثيرا",
        "هذا جيد",
        "ليس هكذا",
    ]:
        fusha.learn_style(sentence)

    assert shami.dialect_ar == "شامية", "من كلّمه بالشامية صار شامياً"
    assert fusha.dialect_ar == "فصحى", "ومن كلّمه بالفصحى صار فصيحاً"

    # علاماتُ اللهجة في صيغه: «ما بعرف» و«هيك» و«حكيلي» شامية، ومقابلها فصيح
    shami_hits = count(shami, ["ما بعرف", "هيك", "حكيلي", "هاد"])
    fusha_hits = count(fusha, ["لا أعرف", "لا أملك", "حدّثني", "ذلك"])
    assert shami_hits >= 18, f"كلامه شاميّ ({shami_hits} من ٢٠)"
    assert fusha_hits >= 18, f"وكلام الآخر فصيح ({fusha_hits} من ٢٠)"


def test_لا_يحكم_بلهجة_قبل_ثلاث_شواهد() -> None:
    broca = Broca()
    assert broca.dialect_ar == "لم يتبيّن بعد", "وليدٌ لم يسمع شيئاً لا لهجة له"
    broca.learn_style("ماذا هذا")
    assert broca.dialect_ar == "لم يتبيّن بعد", "وشاهدٌ واحد لا يكفي"


# ————— التعرّف على الخليجية والمصرية: تعرّفٌ لا نطق —————


def test_يتعرّف_على_الخليجية_والمصرية_بأسمائهما_الحقيقية() -> None:
    gulf = Broca()
    egypt = Broca()
    for sentence in ["وش قصدك", "زين كتير", "ابغى اعرف وايد", "الحين شخبارك"]:
        gulf.learn_style(sentence)
    for sentence in ["ازيك النهارده", "عايز اعرف كده", "خالص بتاع علشان"]:
        egypt.learn_style(sentence)

    assert gulf.dialect_ar == "خليجية", f"«{gulf.dialect_ar}» — كان يجب أن يتبيّن خليجياً"
    assert egypt.dialect_ar == "مصرية", f"«{egypt.dialect_ar}» — كان يجب أن يتبيّن مصرياً"


def test_ويردّ_شامياً_لمن_يكتب_خليجياً_أو_مصرياً_محضاً() -> None:
    """زبير لا ينطق إلا شامياً أو فصحى — فأبٌ يكتب خليجياً أو مصرياً محضاً
    يستحقّ رداً عامياً (شامياً، سجلّه الوحيد العامي) لا فصيحاً بلا داع.
    """
    gulf = Broca()
    for sentence in ["وش قصدك", "زين كتير", "ابغى اعرف وايد", "الحين شخبارك"]:
        gulf.learn_style(sentence)

    admissions = [gulf.speak(request("ADMIT", seed=seed)).text for seed in range(20)]
    shami_markers = ("ما بعرف", "ما عندي", "ما وصلني")
    assert any(marker in text for text in admissions for marker in shami_markers), (
        f"لا أثر لردٍّ عاميّ: {admissions[:3]}"
    )


def test_وتعرّفُ_اللهجة_لا_يُخطئ_قرار_النطق_حين_يختلطان() -> None:
    """خليجيٌّ وشاميٌّ معاً يتّفقان على العامية في قرار النطق، ولو غلبت
    الخليجية وحدها في `dialect_ar`.
    """
    broca = Broca()
    for sentence in ["وش قصدك", "زين كتير", "ابغى اعرف وايد"]:  # 4 شواهد خليجية
        broca.learn_style(sentence)
    broca.learn_style("شو هيك")  # شاهدٌ شاميّ واحد

    assert broca.dialect_ar == "خليجية", "الخليجية غالبةٌ عدداً"
    admissions = [broca.speak(request("ADMIT", seed=seed)).text for seed in range(20)]
    assert any("ما بعرف" in text or "ما عندي" in text for text in admissions), (
        "ويبقى نطقه عامياً رغم أن لهجة أبيه الغالبة خليجية لا شامية"
    )


# ————— الثبات والحفظ —————


def test_نفس_البذرة_تُعطي_نفس_الكلام_حرفياً() -> None:
    broca = Broca()
    for strategy in STRATEGIES:
        first = broca.speak(request(strategy, seed=777, known=fact("قطه", "حيوان")))
        second = broca.speak(request(strategy, seed=777, known=fact("قطه", "حيوان")))
        assert second.text == first.text, f"«{strategy}» ثابت — وبلا ثبات لا يُختبر تعلّمه"


def test_يتكلّم_بإملاء_أبيه_لا_بالصورة_المطبَّعة() -> None:
    broca = Broca()
    lexicon = Lexicon(Rng(0xE1))
    lexicon.perceive("التفاحة فاكهة", True)

    # مفتاح الحقيقة مطبَّع («تفاحه») لأن الجُداري يُسقط التعريف ويطبّع
    speech = broca.speak(
        request("ANSWER_MEMORY", lexicon=lexicon, known=fact("تفاحه", "فاكهه"))
    )
    assert "فاكهة" in speech.text, f"يقول «فاكهة» لا «فاكهه»: «{speech.text}»"
    assert "فاكهه" not in speech.text, "فالتطبيع للفهم لا للكلام"


def test_كلامه_لا_ينهار_على_مدخلات_فقيرة() -> None:
    broca = Broca()
    empty = Lexicon(Rng(5))
    for strategy in STRATEGIES:
        for said in ("", "   ", "؟", "١٢٣"):
            speech = broca.speak(
                request(
                    strategy,
                    said=said,
                    unknown=[],
                    asked_before=[],
                    known=None,
                    generalized=None,
                    lexicon=empty,
                )
            )
            assert speech.text.strip(), f"«{strategy}» على «{said}» لا يُخرج فراغاً"


def test_أسلوب_أبيه_يُحفظ_ويُستعاد() -> None:
    broca = Broca()
    for sentence in ["شو هذا", "ليش هيك", "كيفك", "بدي أعرف"]:
        broca.learn_style(sentence)
    expected = broca.speak(request("ADMIT", seed=42)).text

    fresh = Broca()
    fresh.load(json.loads(json.dumps(broca.save())))
    assert fresh.dialect_ar == broca.dialect_ar, "اللهجة انتقلت"
    assert fresh.speak(request("ADMIT", seed=42)).text == expected, "ونفس الكلام بعد الاستعادة"

    for bad in (None, "نص", 6, {}, {"shami": "خطأ", "openers": "لا"}):
        fresh.load(bad)  # وحالة عطبة لا تُسقطه


def test_عدّادا_الخليجية_والمصرية_ينتقلان_مع_الحفظ() -> None:
    broca = Broca()
    for sentence in ["وش قصدك", "زين كتير", "ابغى اعرف وايد", "الحين شخبارك"]:
        broca.learn_style(sentence)

    fresh = Broca()
    fresh.load(json.loads(json.dumps(broca.save())))
    assert fresh.dialect_ar == "خليجية" == broca.dialect_ar


def test_دماغٌ_محفوظٌ_قبل_الخليجية_والمصرية_يُقرأ_بلا_كسر() -> None:
    """لقطةٌ قديمة لا تحمل `gulf`/`egypt` أصلاً — بلا هذين المفتاحين تماماً،
    لا صفرٍ مكتوب. ولا يجوز أن يُسقط تحميلُها شيئاً.
    """
    old_state = {
        "shami": 5,
        "fusha": 1,
        "total_words": 20,
        "sentences": 4,
        "openers": [],
    }
    broca = Broca()
    broca.load(old_state)
    assert broca.dialect_ar == "شامية", "يقرأ ما قبل الخليجية والمصرية بلا كسر"
