"""مدخلا الدليل في شبكة اليقين (`certainty_net.claim_evidence`، `DecisionNet(extra=…)`): كم ذكرى ولّدت الحقيقة وكم ليلةً ثبّتها النوم.

عددان حقيقيان يدخلان درجاتِ الرتبة بمصفوفةٍ **تولد أصفاراً** ثم تتعلّم من أحكام الأب كم يزنان. والاختباراتُ الثلاثة الإلزامية لمبدأ
«لا تمثيل، فقط آليات»: **البحث** (لا نصَّ جديداً في المسار، والميلادُ بالبايت كما كان)، و**الإزالة** (يُجرَّد الدليلُ من الدعوى
فيعود الحكمُ إلى ما كان ولو تعلّمت الشبكة)، و**المفاجأة** (التصحيحاتُ نفسُها بعكس توزيعها على الدليل تُنتج سلوكاً معكوساً — فلا
سطرَ في الشيفرة يقول «الرقيقُ أحقُّ بالتواضع»؛ يقوله ما صُحِّح).
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from zubair.brain.core.certainty_net import (
    EVIDENCE_CENTER,
    LEXICAL_DIM,
    OUTPUTS,
    RULES,
    SIGNALS,
    CertaintyNet,
    claim_evidence,
    claim_features,
    claim_signals,
)
from zubair.brain.core.decision_net import DecisionNet
from zubair.brain.core.review import Claim
from zubair.brain.core.types import Fact


def _claim(subject: str = "زقفوط", source: str = "أبوه", **changes: object) -> Claim:
    fact = Fact(subject=subject, object="حيوان", confidence=0.9, taught_by=source, last_seen_tick=0)
    return replace(Claim(fact=fact, generalized=False, dispute="لا نزاع", seen=False, read=source == "المقروء"), **changes)


#: ذكرى واحدة ولا ليلة (وسيطُ ما قِيس على نسخة دماغ الأب: ذكرى ونصف ليلة) — رقيقٌ في الليالي
def _thin(tag: object) -> Claim:
    return _claim(f"رقيق{tag}", episodes=1, nights=0)


#: ثلاثُ ذكرياتٍ وثلاثُ ليالٍ — غليظٌ في الاثنين
def _thick(tag: object) -> Claim:
    return _claim(f"غليظ{tag}", episodes=3, nights=3)


def _correct_all(net: CertaintyNet, make: Callable[[object], Claim], n: int) -> set[int]:
    """يصحّح الشبكةَ على `n` دعوى كلٌّ بموضوعٍ مختلف — ويعيد خاناتِ الصيغة التي مسّها ممرُّ الموضوع."""
    touched: set[int] = set()
    for i in range(n):
        claim = make(i)
        touched.update(claim_features(claim))
        net.corrected(net.rank(claim))
    return touched


def _fresh(make: Callable[[object], Claim], touched: set[int]) -> Claim:
    """دعوى بموضوعٍ لم يمسّه التصحيح، **ولا تتصادم خاناتُه** مع خانةٍ تعلّمتها الصيغة: فلا يُنسَب إلى الدليل ما هو ممرُّ الموضوع."""
    for j in range(10_000):
        claim = make(f"فحص{j}")
        if not set(claim_features(claim)) & touched:
            return claim
    raise AssertionError("لا موضوعَ بلا تصادم")


# ————— البحث: الميلاد كما كان —————


def test_تولد_بوزنٍ_صفر_فالدليلُ_لا_يغيّر_درجةً_ولا_رتبة_ولا_لقطة() -> None:
    net = CertaintyNet()
    bases = (_claim(), _claim(source="المقروء"), _claim(dispute="انقضى"), _claim(generalized=True), _claim(dispute="قائم"))
    for episodes, nights in itertools.product((0, 1, 2, 5, 8), (0, 1, 3, 9)):
        for base in bases:
            claim = replace(base, episodes=episodes, nights=nights)
            plain, with_evidence = net.rank(base), net.rank(claim)
            assert (plain.rank, plain.prior) == (with_evidence.rank, with_evidence.prior)
            bare = net.net.forward(claim_signals(base), claim_features(base))[2]
            fed = net.net.forward(claim_signals(claim), claim_features(claim), claim_evidence(claim))[2]
            assert np.array_equal(bare, fed), "الدرجاتُ كما هي بالبايت ما لم يتعلّم شيء"
    assert set(net.save()) == {"signature", "out", "lex", "lessons"}, "ولا مفتاحَ جديداً في لقطة وليدٍ لم يتعلّم"
    assert net.net.signature == DecisionNet(SIGNALS, RULES, OUTPUTS, lexical_dim=LEXICAL_DIM).signature, (
        "والتوقيعُ كما كان: لقطةٌ حُفظت قبل المدخلين تُحمَّل (وإلا ضاع تعلّمُ الأب عند أوّل فتح)"
    )


def test_ذكرى_غائبة_ليست_دليلاً_رقيقاً_والوسيطُ_محايد() -> None:
    """بلا ذكرى (٠) لا مدخلَ أصلاً: الميراثُ والمقروءُ والمنسيُّ لا يُحسَبون رقاقاً — ووسيطُ ما قِيس على نسخة الأب محايد."""
    assert claim_evidence(_claim(episodes=0, nights=5)) == ()
    assert claim_evidence(_claim(episodes=1, nights=1)) == (0.0, 0.0), "ذكرى وليلة: وسيطُه"
    thin, thick = claim_evidence(_thin(0)), claim_evidence(_thick(0))
    assert thin[1] < 0 < thick[1] and thin[0] == 0.0 < thick[0]
    assert (np.log1p(1), np.log1p(1)) == EVIDENCE_CENTER


# ————— الإزالة —————


def test_يتعلّم_ممّا_يُصحَّح_ويعود_إلى_ما_كان_إن_جُرّدت_الدعوى_من_دليلها() -> None:
    net = CertaintyNet()
    touched = _correct_all(net, _thin, 250)
    probe = _fresh(_thin, touched)
    learned = net.rank(probe)
    assert learned.rank != learned.prior, f"بعد ٢٥٠ تصحيحاً على رقيق الليالي صار الرقيقُ أدنى: {learned.rank}"
    stripped = net.rank(replace(probe, episodes=0, nights=0))
    assert stripped.rank == stripped.prior, "**إزالة**: بلا دليلٍ لا يعمل المدخلان فيعود الحكمُ إلى ما تقوله الشروط"
    median = net.rank(replace(probe, episodes=1, nights=1))
    assert median.rank == median.prior, "ووسيطُ الدليل محايدٌ فلا أثرَ له"
    assert "extra" in net.save(), "وما تعلّمه يُكتب في اللقطة"


def test_لا_يُضعِف_ما_يقوله_الشرطُ_ولا_يعلو_عليه() -> None:
    """الرتبةُ النهائيةُ أضعفُ الاثنتين (`_weaker_of`): عهدُ المشروع — ولو تعلّم الدليلُ ما تعلّم لا يرفع مقروءاً إلى يقين."""
    net = CertaintyNet()
    _correct_all(net, _thick, 250)
    for claim in (_claim(source="المقروء", episodes=3, nights=3), _claim(generalized=True, episodes=3, nights=3)):
        decision = net.rank(claim)
        assert decision.rank in OUTPUTS
        assert OUTPUTS.index(decision.rank) >= OUTPUTS.index(decision.prior), "ضعفاً أو مساواةً، لا قوةً"


# ————— المفاجأة —————


def test_التصحيحاتُ_نفسُها_بعكس_توزيعها_على_الدليل_تعطي_سلوكاً_معكوساً() -> None:
    """شبكتان بالشيفرة نفسِها وبالعدد نفسه من التصحيحات: الأولى صُحِّحت على الرقيق، والثانية على الغليظ. فمن لم يُصحَّح يبقى كما هو."""
    on_thin, on_thick = CertaintyNet(), CertaintyNet()
    touched = _correct_all(on_thin, _thin, 250) | _correct_all(on_thick, _thick, 250)
    thin, thick = _fresh(_thin, touched), _fresh(_thick, touched)

    first_thin, first_thick = on_thin.rank(thin), on_thin.rank(thick)
    assert first_thin.rank != first_thin.prior and first_thick.rank == first_thick.prior, "صُحِّح رقيقاً فتواضع في الرقيق وحده"
    second_thin, second_thick = on_thick.rank(thin), on_thick.rank(thick)
    assert second_thick.rank != second_thick.prior and second_thin.rank == second_thin.prior, "وصُحِّح غليظاً فانعكس"


# ————— الحفظ —————


def test_ما_تعلّمه_المدخلان_يُحفَظ_ويُقرأ_وقراءةُ_لقطةٍ_قديمةٍ_سليمة() -> None:
    net = CertaintyNet()
    touched = _correct_all(net, _thin, 250)
    probe = _fresh(_thin, touched)
    state = json.loads(json.dumps(net.save()))
    again = CertaintyNet()
    again.load(state)
    assert again.rank(probe).rank == net.rank(probe).rank != net.rank(probe).prior

    # لقطةٌ حُفظت قبل المدخلين (بلا `extra`) تُحمَّل كما هي: ما تعلّمته الصيغةُ يبقى والمدخلان أصفار
    old = {key: value for key, value in state.items() if key != "extra"}
    legacy = CertaintyNet()
    legacy.load(old)
    assert legacy.rank(probe).rank == legacy.rank(probe).prior
    assert legacy.lessons == net.lessons

    # ولقطةٌ بمدخلين تالفين لا تُسقط الفتح
    for bad in ({"extra": {"x": "ح"}}, {"extra": {"9": "AAAA"}}, {"extra": 5}):
        CertaintyNet().load({**old, **bad})


# ————— في الدماغ: الدليلُ يصل الشبكةَ، وحكمُ الأب يعلّمها منه —————

CLOCK = 1_000_000.0
STEP = 20_000.0


async def test_الدماغ_يمرّر_دليلَ_الحقيقة_ومنه_يتعلّم_حكمُ_أبيه_ولا_يتعلّم_من_غياب_الربط(monkeypatch) -> None:
    from conftest import newborn

    from zubair.brain.core.types import Feedback

    seen: list[Claim] = []
    real = CertaintyNet.rank

    def spy(self: CertaintyNet, claim: Claim):
        seen.append(claim)
        return real(self, claim)

    monkeypatch.setattr(CertaintyNet, "rank", spy)
    z = await newborn(0xC4, heritage=True)
    await z.hear("الكركدن حيوان", at=CLOCK)
    await z.hear("شو الكركدن؟", at=CLOCK + STEP)
    claim = seen[-1]
    assert (claim.episodes, claim.nights) == (1, 0), "ذكرى واحدة ولا ليلة: كما جرى"

    await z.judge(Feedback(verdict="correct"))
    assert "extra" in z.certainty.save(), "وحكمُ الأب على جوابٍ بدليلٍ رقيق علّم المدخلين"

    await z.sleep()
    await z.hear("شو الكركدن؟", at=CLOCK + 2 * STEP)
    assert (seen[-1].episodes, seen[-1].nights) == (1, 1), "وبعد النوم ليلةُ تثبيت"

    # وحقيقةٌ وُلد بها بلا ذكرى: لا دليلَ فلا يتعلّم المدخلان من تصحيحها — الغيابُ ليس رقّة
    fresh = await newborn(0xC5, heritage=True)
    await fresh.hear("شو الكلب؟", at=CLOCK)
    assert seen[-1].episodes == 0
    await fresh.judge(Feedback(verdict="correct"))
    assert "extra" not in fresh.certainty.save()
