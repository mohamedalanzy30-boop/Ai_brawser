"""————— رتبةُ اليقين شبكةٌ تتعلّم التواضع (2026-09-24) —————

تحت «تعلّمُ الآلة أوّلاً». رتبةُ ما يريد أن يقوله — **يقين** (يجزم) أو **راجح** (يقول «بظنّي») أو **ضعيف** (تُسقطه
المراجعة غالباً) — كانت سلسلةَ شروط في `review.rank_of`. وصارت شبكةً من `core/decision_net.py` **تولد تحسبها حرفاً
بحرف** (مُثبَت على كل تركيبٍ في `tests/test_certainty_net.py`)، وممرُّها موضوعُ الحقيقة ومصدرُها.

**وتتعلّم التواضعَ وحده**: صحّحه محدِّثُه في جوابٍ عن موضوعٍ ثلاثاً فصار يقول فيه «بظنّي» — كمن أخطأ في أمرٍ
مرّاتٍ فصار يتحفّظ فيه. والمدحُ يُعيد الثقةَ **إلى ما تقوله الشروط لا فوقه**: الرتبةُ النهائيةُ أضعفُ الاثنتين
(`_weaker_of`)، فلا يبلغ المقروءُ اليقينَ أبداً ولا يُجزَم بتعميم — وهما عهدان في المشروع لا يمسّهما تعلّم.

والشروطُ كما كانت، بحال البيّنة لا بعدّها:
  يقين — قيل له ولم يُنازعه شيء. ودرسُ أبيه الواحد من هذا: هو لا يستنتج بل ينقل ما سمع.
  راجح — نُوزع ثم استقرّ، أو قرأه، أو عمّمه بقاعدةٍ استقرأها أو بمعنىً دلالي.
  ضعيف — لا حقيقة، أو تعميمٌ بشبهٍ حرفيّ، أو نزاعٌ قائم، أو محمولٌ كذّبه الأب حتى هوت ثقتُه.

**ومدخلان عدديان (2026-10-22)**: كم ذكرى ولّدت الحقيقةَ (`Parietal.episodes_of`) وكم ليلةً ثبّتها النوم (`consolidated_times`) — كانتا
تُكتبان وتُحفَظان ولا يقرؤهما أحد. يدخلان درجاتِ الرتبة بمصفوفةٍ **تولد أصفاراً** (`DecisionNet(extra=…)`) فالشبكةُ تولد تحسب ما كانت
تحسبه بالبايت، ثم تتعلّم من أحكام الأب كم يزنان في كلّ رتبة. ولا نصَّ جديداً في المسار: أثرُهما رتبةٌ تُقال بصيغة «أتوقّع» القائمة.
 • **مركَّزان على وسيط ما قِيس** (نسخةُ دماغ الأب 2026-10-21: ٨٢ من ٨٤ حقيقةً مربوطةً بذكرى واحدة، وليالي تثبيتها ٠ في ٣٠ و١ في ٥٤):
   ذكرى وليلة ← صفرٌ محايد، فيتعلّم كلٌّ من الجهتين — الرقيقُ أحقُّ بالتواضع أو الغليظ — بحسب ما يُصحَّح لا بما كُتب.
 • **وبلا ذكرى لا مدخلَ أصلاً** (`episodes <= 0` ← لا شيء): الميراثُ والمقروءُ وما نُسيت ذكراه ليست «رقيقة»، هي مجهولة — وأكثر من نصف
   ما علّمه الأب كذلك. فلا تتعلّم الشبكةُ من غياب الربط حكماً على الحقيقة.
 • **والرتبةُ لا تعلو الشروط أبداً** (`_weaker_of`): فأثرُهما تواضعٌ لا جزم — لا يرفعان مقروءاً إلى يقين.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .decision_net import DecisionNet, Rule, hashed
from .review import _FRAIL, Claim, Rank

SIGNALS: tuple[str, ...] = (
    "لا_حقيقة",
    "رآه",  # الحاضرُ أقوى من المحفوظ
    "تعميم",
    "استقراء_أو_دلالي",  # بيّنةٌ تُقال ظنّاً لا شبهاً حرفياً بواحد
    "نزاع_قائم",
    "واهية",  # ثقةٌ دون أرض الشكّ: كذّبه الأب ولم يُبنَ بعد
    "مقروء",  # سقفُ المقروء «راجح»: الكتابُ لا يسمع الجواب فيصحّحه
    "نزاع_انقضى",
)
RULES: tuple[Rule, ...] = (
    (("لا_حقيقة",), (), "ضعيف"),
    (("رآه",), (), "يقين"),
    (("تعميم", "استقراء_أو_دلالي"), (), "راجح"),
    (("تعميم",), (), "ضعيف"),
    (("نزاع_قائم",), (), "ضعيف"),
    (("واهية",), (), "ضعيف"),
    (("مقروء",), (), "راجح"),
    (("نزاع_انقضى",), (), "راجح"),
    ((), (), "يقين"),
)
OUTPUTS: tuple[str, ...] = ("يقين", "راجح", "ضعيف")
_STRENGTH = {name: i for i, name in enumerate(OUTPUTS)}

#: خاناتُ ممرّ الموضوع
LEXICAL_DIM = 1024
#: خطوةُ الممرّ من حكمٍ واحد: تصحيحان لا يُنزلان رتبة، وثلاثةٌ تُنزلها درجة
LEX_RATE = 2.0
OUT_RATE = 0.005
#: مركزُ مدخلَي الدليل: لوغاريتم ما قِيس **وسيطاً** على نسخة دماغ الأب (2026-10-21): ذكرى واحدة وليلةٌ واحدة. قاعدةُ مركزٍ معلَنة
#: لا متعلَّمة — فمن كان دليلُه وسيطاً لا يُدفَع في أيّ جهة، والأبعدُ عنه يُدفَع بقدر بُعده
EVIDENCE_CENTER: tuple[float, float] = (math.log1p(1), math.log1p(1))
#: خطوةُ مدخلَي الدليل من حكمٍ واحد — **أصغرُ من خطوة الصيغة** عمداً: الصيغةُ تخصّ موضوعاً بعينه (ثلاثةُ تصحيحاتٍ تُنزل رتبةً)،
#: والدليلُ يعمّ كلَّ حقيقةٍ بدليلٍ كهذا. فتصحيحٌ واحد لا يقلب شيئاً، ويحتاج الأثرُ إلى تاريخٍ من التصحيح (قاعدةُ أمانٍ معلَنة)
EVIDENCE_RATE = 0.2


def _weaker_of(a: str, b: str) -> str:
    return a if _STRENGTH.get(a, 2) >= _STRENGTH.get(b, 2) else b


def _weaker(rank: str) -> str:
    return OUTPUTS[min(len(OUTPUTS) - 1, _STRENGTH.get(rank, 2) + 1)]


def claim_signals(claim: Claim) -> tuple[float, ...]:
    fact = claim.fact
    confidence = fact.confidence if fact is not None else 0.0
    signals = {
        "لا_حقيقة": fact is None,
        "رآه": claim.seen,
        "تعميم": claim.generalized,
        "استقراء_أو_دلالي": claim.induced or claim.semantic,
        "نزاع_قائم": claim.dispute == "قائم",
        "واهية": not math.isfinite(confidence) or confidence < _FRAIL,
        "مقروء": claim.read,
        "نزاع_انقضى": claim.dispute == "انقضى",
    }
    return tuple(1.0 if signals[name] else 0.0 for name in SIGNALS)


def claim_features(claim: Claim) -> tuple[int, ...]:
    """الموضوعُ ومصدرُه: ما يُتعلَّم من التصحيح يخصّ ما أخطأ فيه — لا كلَّ ما علّمه أبوه."""
    fact = claim.fact
    if fact is None:
        return ()
    return hashed([f"م:{fact.subject}", f"م|مصدر:{fact.subject}|{fact.taught_by}"], LEXICAL_DIM)


def claim_evidence(claim: Claim) -> tuple[float, ...]:
    """مدخلا الدليل: لوغاريتمُ عدد ذكريات الحقيقة وعدد ليالي تثبيتها، منقوصاً مركزَهما — أو `()` بلا ذكرى (مجهولٌ لا رقيق)."""
    if claim.episodes <= 0:
        return ()
    return (
        math.log1p(claim.episodes) - EVIDENCE_CENTER[0],
        math.log1p(max(0, claim.nights)) - EVIDENCE_CENTER[1],
    )


@dataclass(frozen=True, slots=True)
class CertaintyDecision:
    rank: Rank
    #: ما تقوله الشروطُ وحدها — والرتبةُ لا تعلوه أبداً
    prior: Rank
    signals: tuple[float, ...]
    features: tuple[int, ...]
    #: مدخلا الدليل كما دخلا — ليتعلّم منهما حكمُ الأب على هذا الجواب بعينه
    evidence: tuple[float, ...] = ()


class CertaintyNet:
    __slots__ = ("net",)

    def __init__(self) -> None:
        self.net = DecisionNet(SIGNALS, RULES, OUTPUTS, lexical_dim=LEXICAL_DIM, extra=len(EVIDENCE_CENTER))

    def rank(self, claim: Claim) -> CertaintyDecision:
        signals, features, evidence = claim_signals(claim), claim_features(claim), claim_evidence(claim)
        learned, _, prior = self.net.decide(signals, features, evidence)
        return CertaintyDecision(_weaker_of(learned, prior), prior, signals, features, evidence)  # type: ignore[arg-type]

    def corrected(self, decision: CertaintyDecision) -> None:
        """صُحِّح جوابٌ بهذه الرتبة: درجةٌ أضعف مما قالها."""
        if decision.features:
            self.net.learn(
                decision.signals, decision.features, _weaker(decision.rank), lex_rate=LEX_RATE, out_rate=OUT_RATE,
                extra=decision.evidence, extra_rate=EVIDENCE_RATE,
            )

    def praised(self, decision: CertaintyDecision) -> None:
        """مُدح: تعود الثقةُ نحو ما تقوله الشروط — لا فوقه."""
        if decision.features:
            self.net.learn(
                decision.signals, decision.features, decision.prior, lex_rate=LEX_RATE, out_rate=OUT_RATE,
                extra=decision.evidence, extra_rate=EVIDENCE_RATE,
            )

    @property
    def lessons(self) -> int:
        return self.net.lessons

    def save(self) -> dict[str, Any]:
        return dict(self.net.save())

    def load(self, state: Any) -> None:
        self.net.load(state)


#: الشبكةُ كما وُلدت — لمن يسأل عن الرتبة بلا دماغٍ تعلّم (`review.rank_of`)
BIRTH = CertaintyNet()
