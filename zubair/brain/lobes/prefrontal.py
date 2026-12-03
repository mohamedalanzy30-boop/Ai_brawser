"""————— الفص الجبهي والمخيخ —————

الجبهي هو الكبح: أحدث ما نما في الدماغ وآخر ما يكتمل في الإنسان، ووظيفته ليست أن
يفعل بل أن **يمنع**. طفل بلا فص جبهي يعيد السؤال نفسه عشر مرات ويُجيب عن سؤال لم
يُسأل. وهنا يمنع زبير من ذلك، ويحمل الحوار في رأسه.

والمخيخ هو الإتقان: لا يقرّر ما يُقال بل كيف يُقال، ويتعلّم من تصحيح أبيه ألّا
يعيد نفس الخطأ في الصياغة.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, NotRequired, TypedDict

import numpy as np

from ..core.net import Mlp, MlpState, squared_loss_grad
from ..core.tensor import Rng, Vec, clamp, vec
from ..core.types import DIMS, INTENTS, STRATEGIES, Intent, Interoception, Strategy

if TYPE_CHECKING:
    from .temporal import Understanding


@dataclass(slots=True)
class Turn:
    said: str
    replied: str
    tick: int = 0
    strategy: Strategy | None = None


class PrefrontalState(TypedDict):
    turns: list[dict[str, Any]]


type Goal = Literal["LEARN", "ANSWER", "BOND", "REST"]

#: ما يوافق كل هدف من الاستجابات.
#:
#: وكان الهدف يُحسَب في كل نبضة ثم **يُعرَض في أثر النبضة ولا يفعل شيئاً**: فصٌّ
#: يقول «هدفي أن أتعلّم» ثم لا يُغيّر قراره ليس له هدف بل عبارة.
#:
#: وهو **ترجيحٌ لا كبح**، ولذلك لا يُطبَّق هنا بل يُسلَّم إلى العُقد القاعدية
#: ميلاً يُضاف إلى قيمها المتعلَّمة. والفرق جوهري: الكبح يمنع، والميل يُرجّح ثم
#: تغلبه التجربة إن كذّبته — فلو مُنع الجوابُ على مَن هدفه التعلّم لصار لا يجيب
#: سؤالاً وهو يعرف.
GOAL_FITS: dict[Goal, frozenset[Strategy]] = {
    "LEARN": frozenset({"ASK_QUESTION", "ADMIT", "ACKNOWLEDGE"}),
    "ANSWER": frozenset({"ANSWER_MEMORY", "ANSWER_GENERAL", "ADMIT"}),
    "BOND": frozenset({"GREET_BACK", "ACKNOWLEDGE", "ANSWER_MEMORY"}),
    "REST": frozenset({"ACKNOWLEDGE", "GREET_BACK"}),
}

#: أدنى شبهٍ يجوز أن يُخمَّن عليه. أعلى من عتبة الجُداري بكثير: التخمين على شبه
#: الحروف منبع الهلوسة الأول، فيُشدَّد عليه في الكلام لا في الاستنتاج.
STRONG_LIKENESS = 0.55

#: الاستجابات التي يكون تكرارها عادةً لا قراراً، فتُكبَح عند تواليها.
#:
#: الجواب ليس منها بقصد، وهذا إصلاح عطل حقيقي كُشف بتشغيل التطبيق: كانت القاعدة
#: تمنع **كل** استجابة تكرّرت مرّتين، فكان زبير يجيب صواباً مرّتين ثم يُمنع من
#: الجواب في الثالثة فيقول «ما بعرف» عن حقيقة يعرفها. وقد ثبّت ذلك إصابته على
#: ٦٣–٧٥٪ في اثنتي عشرة جولة تعليم بلا تقدّم، وكان يُقرأ ضعفَ تعلّمٍ وهو منعٌ
#: مفروض عليه: نفس الأسئلة تفشل في كل جولة لا أسئلة مختلفة.
#:
#: وأن يجيب المرء صواباً ثلاث مرات متتالية كفاءةٌ لا رُتّة. أما السؤال والإقرار
#: بالتلقّي وردّ التحية فتكرارها المتوالي عَرَضٌ لا معنى فيه.
RUT_PRONE: frozenset[Strategy] = frozenset({"ASK_QUESTION", "ACKNOWLEDGE", "GREET_BACK"})


def _safe01(value: Any) -> float:
    if isinstance(value, (int, float, np.floating)) and not isinstance(value, bool):
        f = float(value)
        return clamp(f, 0, 1) if math.isfinite(f) else 0.0
    return 0.0


@dataclass(slots=True)
class InhibitContext:
    intent: Intent
    asked_recently: Sequence[str]
    last_strategies: Sequence[Strategy]
    has_fact: bool
    has_generalization: bool
    recall_score: float
    vocab: int
    #: كم كلمة في كلام أبيه لم يسمعها قط — مقياس جهله الحاضر
    unknown_count: int
    #: ثقته في الحقيقة التي يملكها الآن — بها يُعرف أإقرارُه بالجهل صدقٌ أم عجز
    fact_confidence: float
    #: قوّة الشبه الذي يبني عليه تعميمه — دونها لا يخمّن الشابّ
    generalize_strength: float
    #: أنزل درسُ أبيه في هذه النبضة فعلاً؟ أي: فُهم وحُفظ لا أنه قيل فحسب
    lesson_landed: bool
    #: أسألك أبوك سؤالاً يطلب معرفة؟ **من النحو لا من المصنِّف**.
    #:
    #: وهذا تصحيحُ خلطٍ كشفه بابُ «ما لا يُمتنَع عنه»: كان «أهو سؤال» يُقرأ من
    #: `intent` المتعلَّم، فإن أخطأ المصنِّف صار «شو تعمل الدرقاوة؟» غيرَ سؤال،
    #: فانفتح بابُ «لا أعرف» على معرفةٍ يملكها — فامتنع عن جوابٍ عنده في ثلثي
    #: البذور. وكونُ الجملة سؤالاً بنيةٌ لا احتمال، ومالكُها النحو.
    asks_knowledge: bool
    #: أعند مالكِ الطلب جوابٌ جاهزٌ مطابقٌ لنوعه؟
    #:
    #: فإن كان، فردُّ السؤال بسؤالٍ **ليس اختياراً وارداً** — لا مرجوحاً بل غيرَ
    #: صالح. ومَن سُئل عمّا يعرف فسأل بدل أن يجيب لم يستكشف، بل بدا كأنه لم يسمع.
    #:
    #: وقد قِيس قبل هذا الكبح: «شو تعمل الدرقاوة؟» بعد تعليمه إياها، على ٢٤
    #: دماغاً — اثنا عشر أجابوا واثنا عشر سألوا. أي أن **نصف ما يعرفه كان يسكت
    #: عنه بقرعة**.
    answer_ready: bool
    #: أعنده قاعدةٌ يمتحنها الآن؟ أي: يعرف شيئين من جنسٍ واحد فيسأل عن حدّه.
    #:
    #: وهذا استثناءٌ من كبح السؤال، وسببه أن الكبح بُني على عطلٍ آخر: كان يردّ
    #: سؤال أبيه بسؤاله عن الشيء نفسه، فمُنع السؤالُ عند العلم. لكن «القطة
    #: حيوان… والكلب كمان حيوان؟» ليس ردّ سؤال بسؤال بل امتحانُ قاعدة، وهو أنفع
    #: ما يقوله طفل — به يعرف حدّ الصنف من جوابك في دورٍ واحد.
    rule_to_test: bool
    #: أتعادَل مرشَّحان للتعميم فلم يتميّز أحدُهما (`Parietal.ambiguous_kin`)؟
    #:
    #: استثناءٌ من كبح السؤال كأخيه `rule_to_test` بعينه، ولنفس العلّة: هذا
    #: ليس ردّ سؤالٍ بسؤال بل صدقٌ في موضع تعادلٍ حقيقي — لا يجوز أن يختار
    #: أحد المرشَّحين بالقرعة فيُخمِّن، ولا أن يصمت وعنده مرشَّحان بأعينهما.
    #: يسأل الأب: «تقصد الفيل ولا القطة؟».
    ambiguous_choice: bool


class Prefrontal:
    name = "prefrontal"
    ar = "الفص الجبهي"
    role = "يحمل الحوار في رأسه ويكبح نفسه: لا يعيد سؤالاً سأله، ولا يجزم بما لا يعرف"

    __slots__ = ("_turns",)

    def __init__(self) -> None:
        self._turns: list[Turn] = []

    def push(self, turn: Turn) -> None:
        self._turns.append(turn)
        # ذاكرة عاملة لا ذاكرة دائمة: الحفظ الطويل شأن الحُصين، وهذه سعتها محدودة
        # بقصد لأن حمل الحوار كله في الرأس ليس ذاكرة عاملة بل أرشيفاً
        if len(self._turns) > DIMS.working_memory:
            self._turns = self._turns[-DIMS.working_memory :]

    @property
    def recent(self) -> tuple[Turn, ...]:
        return tuple(self._turns)

    @property
    def recent_strategies(self) -> tuple[Strategy, ...]:
        return tuple(t.strategy for t in self._turns if t.strategy)

    def goal(self, intero: Interoception, u: Understanding) -> Goal:
        """الهدف الآن. الترتيب أولوية: الراحة أولاً لأن دماغاً متعباً لا يتعلّم."""
        if _safe01(intero.fatigue) > 0.85:
            return "REST"
        if u.intent in ("TEACH_FACT", "TEACH_WORD", "TEACH_NAME"):
            return "LEARN"
        if _safe01(intero.curiosity) > 0.7:
            return "LEARN"
        if _safe01(intero.familiarity) < 0.3:
            return "BOND"
        return "ANSWER"

    def inhibit(self, candidates: Sequence[Strategy], ctx: InhibitContext) -> list[Strategy]:
        """الكبح: ما لا يصلح الآن يُمنع.

        لا يعيد قائمة فارغة أبداً — دماغ بلا استجابة مسموحة دماغ مشلول. فإن سقط
        كل شيء أعاد الإقرار بالجهل.
        """
        #: ما يصحّ أصلاً — حَتْم
        allowed: list[Strategy] = []
        #: وما يصحّ ولا يُكرّر — تفضيل يُخالَف عند الضيق
        preferred: list[Strategy] = []
        last_two = list(ctx.last_strategies[-2:])
        stuck_on = last_two[0] if len(last_two) == 2 and last_two[0] == last_two[1] else None

        # قصد الأب يحدّد ما يصلح أصلاً: مَن سُئل لا يردّ التحية، ومَن عُلّم لا
        # يُجيب عن سؤال لم يُسأل. بلا هذا الكبح يبدو زبير مجنوناً لا وليداً،
        # ويضيع تعزيز أبيه على استجابات لا علاقة لها بالموضع
        teaching = ctx.intent in ("TEACH_FACT", "TEACH_WORD", "TEACH_NAME")
        # والسؤالُ من النحو أولاً: علامتُه لا تخطئ، والمصنِّف يخطئ. ويبقى
        # المصنِّف دليلاً فيما لا علامةَ فيه — وذاك حدُّ عمله.
        answering = ctx.asks_knowledge or ctx.intent in ("ASK", "CHITCHAT", "UNKNOWN")
        last_strategy = ctx.last_strategies[-1] if ctx.last_strategies else None

        for strategy in candidates:
            match strategy:
                case "ANSWER_MEMORY":
                    # جواب من ذاكرة صريحة يحتاج حقيقة صريحة، وإلا صار اختراعاً
                    if not ctx.has_fact:
                        continue
                    if not answering:
                        continue
                    # ومَن يُعلَّم الآن لا يُجيب: قال له أبوه «صغيرة» يصف بها
                    # القطة، فردّ «القطة حيوان، علّمتني هيك» — جوابٌ عن سؤال لم
                    # يُسأل. والدرس النازل قصدٌ صريح، ولو لم يُبيّنه ظاهرُ الجملة.
                    if ctx.lesson_landed:
                        continue
                case "ANSWER_GENERAL":
                    if not ctx.has_generalization:
                        continue
                    if not answering:
                        continue
                    if ctx.lesson_landed:
                        continue
                    # والجواب بالتعميم تخمينٌ مُعلَن، والشاب لا يخمّن إلا على
                    # شبهٍ قويّ. و`generalize_strength` رقمٌ واحد مهما اختلف
                    # مصدره (`Generalization.source`): شبهٌ حرفيّ، أو ثقةُ
                    # قاعدةٍ مستقرأة، أو تشابهٌ دلاليّ بالمعنى — العتبة تحكم
                    # الثلاثة سواءً، فلا تفترض أنها تقيس الحروف وحدها.
                    #
                    # وأصل الهلوسة الأقدم في هذا الدماغ كان الشبهَ الحرفيّ حصراً:
                    # أن يُنقَل محمولُ شيءٍ إلى شيءٍ يشبهه في حروفه لا في معناه.
                    # فيُشدَّد عليه عند النضج: شبهٌ دون العتبة العالية يُردّ
                    # ويُقرّ بجهله.
                    if ctx.generalize_strength < STRONG_LIKENESS:
                        continue
                case "ASK_QUESTION":
                    # ولا يُردّ السؤال بسؤالٍ وعنده جوابه
                    if ctx.answer_ready:
                        continue
                    # سؤال أعاده عن نفس الكلمة يُنفّر أباه ولا يُعلّمه شيئاً جديداً
                    if len(ctx.asked_recently) >= 3 and stuck_on == "ASK_QUESTION":
                        continue
                    # ومن يملك الجواب ولا يجهل شيئاً حاضراً لا يسأل، وهذا عطلٌ
                    # كُشف بتشغيل التطبيق: سُئل «شو القطة؟» وهو يعرف أنها حيوان
                    # فأجاب «شو القطه؟» — ردّ سؤال أبيه بسؤاله عن الشيء نفسه.
                    # والسؤال في موضع المعرفة ليس فضولاً بل تهرّب، ويُعلّم الأب
                    # أن ابنه لا يجيب.
                    if (
                        ctx.has_fact
                        and ctx.unknown_count == 0
                        and not ctx.rule_to_test
                        and not ctx.ambiguous_choice
                    ):
                        continue
                    # ومَن نزل فيه الدرس لا يسأل عن شيء ليس فيه جهلٌ حاضر: قال
                    # له أبوه «القطة حيوان» فحفظها، فسؤاله بعدها «شو هذا؟»
                    # يُظهره كأنه لم يسمع.
                    if (
                        ctx.lesson_landed
                        and ctx.unknown_count == 0
                        and not ctx.rule_to_test
                        and not ctx.ambiguous_choice
                    ):
                        continue
                    # ومَن سأل للتوّ وعُلِّم الجواب — فليُقرّ بالتعليم أولاً ولا
                    # يسأل عن ألفاظ الجواب في الحال. العطل: سُئل «شو القطة؟»
                    # فأُجيب «القطة حيوان» فسأل «شو الحيوان؟» — جواب يُنبت
                    # سؤالاً، وذاك يُنبت سؤالاً، حتى لا ينتهي الحوار.
                    if teaching and last_strategy == "ASK_QUESTION":
                        continue
                    # والتحيّة تُردّ بتحيّة: مَن قيل له «مرحبا» فسأل «شو صار؟» لم
                    # يردّ السلام. ويبقى السؤال مباحاً إن كان في تحيّتك لفظٌ يجهله.
                    if ctx.intent == "GREET" and ctx.unknown_count == 0:
                        continue
                case "ACKNOWLEDGE":
                    # الإقرار بالتلقّي لا معنى له إلا بعد تعليم أو حكم — والدرس
                    # النازل تعليمٌ ولو لم يُصنَّف كذلك: «صغيرة» وحدها درسٌ عن
                    # القطة حُفظ فعلاً.
                    if (
                        not teaching
                        and not ctx.lesson_landed
                        and ctx.intent != "PRAISE"
                        and ctx.intent != "CORRECT"
                    ):
                        continue
                case "GREET_BACK":
                    if ctx.intent != "GREET":
                        continue
                case "ADMIT":
                    # «لا أعرف» مع اليقين ليس صدقاً بل عجزٌ عن النطق بما يعرف.
                    # أُضيف بعد قياس: أُريَ تفاحةً وسمّاها له أبوه، ثم سُئل «شو
                    # هذا؟» فقال «ما بعرف» وهو يراها ويعرف اسمها. والإقرار بالجهل
                    # يبقى مباحاً حين تكون ثقته ضعيفة فعلاً — فذاك صدقٌ لا عجز.
                    if ctx.has_fact and answering and ctx.fact_confidence >= 0.5:
                        continue
                    # ومَن عُلّم الآن لا يقول «علّمني».
                    #
                    # هذا أظهر عطلٍ رآه الأب في التطبيق بعينه: قال «القطة حيوان»
                    # فردّ زبير «علّمني، أريد أن أعرف» — وقد عُلّم للتوّ. ثم مدحه
                    # الأب على هذا الردّ، فعُزّز «الإقرار بالجهل» في موضع
                    # التعليم، فصار يقولها في كل درس بعده. عطلٌ واحد في الكبح
                    # أفسد التعليم كلَّه.
                    if ctx.lesson_landed:
                        continue
                    # ولا يُقرّ بالجهل في وجه تحيّةٍ أو مدح: «لا أعرف» ليست رداً
                    # على «مرحبا» ولا على «أحسنت».
                    if ctx.intent in ("GREET", "PRAISE"):
                        continue
                case _:
                    pass
            allowed.append(strategy)
            # تكرار العَرَض يُكبَح، وتكرار الكفاءة لا — انظر RUT_PRONE أعلاه
            if stuck_on == strategy and strategy in RUT_PRONE:
                continue
            preferred.append(strategy)

        # المفاضلة على مرتبتين، وهذا إصلاح عطلٍ رآه الأب بعينه.
        #
        # قواعد الصلاحية أعلاه **حَتْمٌ**: مَن عُلّم لا يقول «علّمني». وكبحُ
        # التكرار **تفضيلٌ**: لا يُعيد الصيغة نفسها ثلاثاً. وكانا في مرتبة
        # واحدة، فاجتمعا على إسقاط كل الخيارات في موضعٍ بعينه — درسٌ ثالث بعد
        # درسين أُقرّ بتلقّيهما: الجواب ممنوع (أبوه يُعلّم لا يسأل)، والسؤال
        # ممنوع (لا جهل حاضر)، و«حفظت» مكبوحة بالتكرار. فسقط إلى آخر السطر —
        # «علّمني» — وهو أسوأ ما يُقال لمن يُعلّم.
        #
        # والصواب أن يُخالَف التفضيل عند الضيق ولا يُخالَف الحَتْم: أن يُعيد
        # «حفظت» خيرٌ من أن يطلب تعليماً نزل فيه للتوّ.
        if preferred:
            return preferred
        if allowed:
            return allowed
        # وآخر السطر إقرارٌ بالجهل لا ثغثغة: من ضاق عليه كل شيء يقول «لا أعرف»،
        # وهذا صدقٌ. والثغثغة كانت آخر السطر حين كان طفلاً.
        return ["ADMIT"]

    def save(self) -> PrefrontalState:
        # لا نحفظ متجهات المعنى: الذاكرة العاملة تُبنى من جديد في كل جلسة،
        # وحفظها يضخّم ملف الدماغ بلا فائدة — الحفظ الطويل شأن الحُصين
        return {
            "turns": [
                {"said": t.said, "replied": t.replied, "tick": t.tick, "strategy": t.strategy}
                for t in self._turns
            ]
        }

    def load(self, state: PrefrontalState | Any) -> None:
        try:
            turns = state.get("turns") if isinstance(state, dict) else None
            if not isinstance(turns, list):
                return
            restored: list[Turn] = []
            for t in turns[-DIMS.working_memory :]:
                if not isinstance(t, dict):
                    continue
                if not isinstance(t.get("said"), str) or not isinstance(t.get("replied"), str):
                    continue
                tick = t.get("tick")
                restored.append(
                    Turn(
                        said=t["said"],
                        replied=t["replied"],
                        tick=int(tick)
                        if isinstance(tick, (int, float)) and math.isfinite(tick)
                        else 0,
                        strategy=t.get("strategy"),
                    )
                )
            self._turns = restored
        except Exception:
            # ذاكرة عاملة عطبة: يبدأ الحوار من جديد ولا يُفقد شيئاً دائماً
            return


# ————— المخيخ —————


class CerebellumState(TypedDict):
    rules: list[dict[str, Any]]


#: لا تُطبَّق قاعدة استبدال قبل أن تتكرّر: تصحيح واحد قد يكون سوء فهم أو استثناءً،
#: والقاعدة من مثال واحد تُفسد أكثر مما تُصلح.
RULE_MIN_HITS = 2
RULE_CAP = 200

# ولا لواحقَ تنويعٍ على الجواب المكرَّر ولا «هم؟» على الفراغ (2026-10-18، مبدأ «لا تمثيل، فقط آليات»): كانت «برضو»،
# «كمان»، «مثل ما قلت»، «هيك» تُلحَق بما يكرّره حرفياً ليبدو حيّاً لا ببغاء — تنويعٌ مسرحيّ. فما تكرّر يُقال كما هو، وما
# يتغيّر من جوابه يتغيّر لأن ما يعرفه تغيّر.

_SPACES = re.compile(r"\s+")
_BEFORE_MARK = re.compile(r"\s+([،؛؟!.:])")
_AFTER_MARK = re.compile(r"([،؛؟!:])(?=[^\s])")


@dataclass(slots=True)
class Rule:
    to: str
    hits: int


class Cerebellum:
    name = "cerebellum"
    ar = "المخيخ"
    role = "يُتقن صياغته، ويتعلّم من تصحيحك ألّا يعيد نفس الخطأ"

    __slots__ = ("_rules",)

    def __init__(self) -> None:
        self._rules: dict[str, Rule] = {}

    def refine(self, text: str) -> str:
        out = text if isinstance(text, str) else ""

        # ١. قواعد تعلّمها من تصحيح أبيه — بعد أن تكرّرت لا من أول مرة.
        #
        # وتُستبدَل **الكلمةُ كاملةً** لا أيُّ موضعٍ فيه حروفُها: قاعدةٌ من كلمتين («لا» ← «ما»)
        # كانت تُغيّر «الفلافل» و«القلا» إلى غير ما هما، لأن `str.replace` لا يعرف حدَّ الكلمة.
        #
        # وتُطبَّق كلُّها **مرّةً واحدة على النصّ الأصلي** لا واحدةً بعد أخرى على ما بدّلته سابقتُها: كانت
        # «صغير ← كبير» ثم «كبير ← ضخم» تقلبان «الفأر صغير» إلى «الفأر ضخم» — كلمةٌ لم يقلها أحد، صنعها تسلسلُ
        # قاعدتين. فبديلٌ واحدٌ لكلّ كلمة، والأطولُ مصدراً أوّلاً في البدائل.
        active = {
            source: rule.to
            for source, rule in self._rules.items()
            if rule.hits >= RULE_MIN_HITS and source and source in out
        }
        if active:
            alternatives = "|".join(re.escape(s) for s in sorted(active, key=len, reverse=True))
            out = re.sub(rf"(?<!\w)(?:{alternatives})(?!\w)", lambda m: active[m.group(0)], out)

        # ٢. تنظيف الترقيم العربي: لا مسافة قبل علامة، ومسافة واحدة بعدها
        out = _SPACES.sub(" ", out)
        out = _BEFORE_MARK.sub(r"\1", out)
        out = _AFTER_MARK.sub(r"\1 ", out)
        # ولا يُخترع ما يُقال حين تفرغ المسودّة: بروكا لا تُسلّم فراغاً (ما خرج فارغاً يُقال إقراراً — `Broca.speak`)
        return out.strip()

    def learn_from_correction(self, wrong: str, right: str) -> None:
        """يستخلص من التصحيح فرقاً على مستوى الكلمة: كلمة في الخطأ يقابلها كلمة
        في الصواب في نفس الموضع. لا يحفظ الجملة كلها لأن قاعدة بجملة كاملة لا
        تُطبَّق إلا على نفس الجملة، وهذا حفظٌ لا تعلّم.
        """
        if not isinstance(wrong, str) or not isinstance(right, str):
            return
        wrong_words = [w for w in _SPACES.split(wrong) if w]
        right_words = [w for w in _SPACES.split(right) if w]
        if not wrong_words or not right_words:
            return

        # شرط الصلة: لا تُستخلص قاعدة صياغة إلا من جملتين متقاربتين بنيةً — نفس
        # عدد الكلمات، ومعظمها مشترك. وإلا كانت المقابلة بالموضع عبثاً.
        #
        # قِسته: لمّا سأل الأب «شو القطة؟» فأجاب «لا أعرف، علّمني» وصحّح الأب
        # «القطة حيوان»، بنى المخيخ قاعدتين («أعرف»←«حيوان» و«علّمني»←«القطة»)
        # فصار يقول «علّمني، حيوان أعرف». والسبب أن الجملتين ليستا صياغتين لمعنى
        # واحد بل جوابٌ وحقيقة: تصحيح المضمون شأن الفص الجُداري لا المخيخ، وهذا
        # الفص لا يملك ما يُصحّح فليصمت.
        if len(wrong_words) != len(right_words):
            return
        differing = sum(1 for a, b in zip(wrong_words, right_words, strict=True) if a != b)
        # كلمة أو كلمتان مختلفتان تعديلُ صياغة، وأكثر من ذلك جملة أخرى بالكلّية
        if differing == 0 or differing > 2 or differing == len(wrong_words):
            return

        for source, target in zip(wrong_words, right_words, strict=True):
            if source == target or len(source) < 2:
                continue
            existing = self._rules.get(source)
            if existing is not None and existing.to == target:
                existing.hits += 1
            else:
                self._rules[source] = Rule(to=target, hits=1)

        if len(self._rules) > RULE_CAP:
            # نُسقط الأقل تكراراً: القواعد النادرة أرجح أن تكون سوء فهم
            ordered = sorted(self._rules.items(), key=lambda kv: kv[1].hits, reverse=True)
            self._rules = dict(ordered[:RULE_CAP])

    def save(self) -> CerebellumState:
        return {
            "rules": [
                {"from": source, "to": rule.to, "hits": rule.hits}
                for source, rule in self._rules.items()
            ]
        }

    def load(self, state: CerebellumState | Any) -> None:
        try:
            rules = state.get("rules") if isinstance(state, dict) else None
            if not isinstance(rules, list):
                return
            self._rules = {}
            for rule in rules:
                if not isinstance(rule, dict):
                    continue
                source = rule.get("from")
                target = rule.get("to")
                if not isinstance(source, str) or not isinstance(target, str):
                    continue
                raw_hits = rule.get("hits")
                hits = (
                    max(1, int(raw_hits))
                    if isinstance(raw_hits, (int, float)) and math.isfinite(raw_hits)
                    else 1
                )
                self._rules[source] = Rule(to=target, hits=hits)
        except Exception:
            # قواعد عطبة تُترك: يعود يصوغ بلا تصحيحات متعلَّمة
            return


# ————— القشرة المدارية الجبهية —————
#
# في الدماغ الحقيقي تقع أسفل الفص الجبهي فوق المدارات العينية، وهي الجزء من
# القشرة الأمامية الأشدّ ارتباطاً بتقييم المكافأة — لا اللحظية كاللوزة، بل
# التاريخية: كم أفادني هذا الأسلوب عموماً؟
#
# ووظيفتها هنا تختلف عن العُقد القاعدية: القاعدية تتعلّم قيمةَ الأسلوب في سياقٍ
# بعينه، والمدارية تتذكّر قيمته الكليّة عبر كل السياقات — كمن يعرف أن «الاعتراف
# بالجهل» نادراً ما يُرضي أباه بصرف النظر عن السياق الآني.


class OrbitofrontalState(TypedDict):
    #: الشبكة — وتغيب في دماغٍ حُفظ قبلها
    net: NotRequired[MlpState]
    lessons: NotRequired[int]
    #: تاريخُ ما قبل الشبكة (مجموعٌ مضمحلّ وعدّ) — يُقرأ مرّةً ويُقطَّر فيها، ولا يُكتب بعدها
    rewards: NotRequired[dict[str, dict[str, float]]]


#: اضمحلال الأحكام القديمة في التاريخ الذي كان يُحفَظ قبل الشبكة، وسقفُ عدّه
_DECAY = 0.95
_COUNT_CAP = 200


def _weight_of(count: int) -> float:
    """مجموعُ أوزان الأحكام بعد `count` تحديثاً: ١ + ٠٫٩٥ + ٠٫٩٥² … — أي مقامُ المتوسّط الصحيح.

    يبقى لقراءة التاريخ المحفوظ قبل الشبكة: البسطُ فيه **مضمحلٌّ** والعدُّ خام، فمتوسّطُه الصحيح
    البسطُ على هذا المجموع لا على العدّ (كان `sum / count` فيهبط متوسّطُ أسلوبٍ مُدح دائماً إلى ٠٫١٠).
    """
    n = max(1, min(int(count), _COUNT_CAP))
    return (1 - _DECAY**n) / (1 - _DECAY)


#: دخل المدارية: أيُّ أسلوب، ثم ماذا كان يريد أبوه (قصدُه). بلا قصدٍ يبقى الشقّ الثاني صفراً.
ORBITO_IN = len(STRATEGIES) + len(INTENTS)
ORBITO_HIDDEN = 8

#: انحدارٌ بسيط لا Adam: قيمةٌ تقترب من المكافأة ولا تعبرها (انظر `Dense.step_plain`).
ORBITO_LR = 0.1

#: خطواتُ تقطير التاريخ القديم في الشبكة عند أوّل قراءةٍ لدماغٍ حُفظ قبلها
_DISTILL_STEPS = 400


class Orbitofrontal:
    """المدارية الجبهية: شبكةٌ صغيرة تتعلّم قيمةَ كلِّ أسلوبٍ لكلِّ قصد.

    كانت مجموعاً مضمحلّاً لكل أسلوب — جدولاً يعرف أن «الإقرار بالجهل» نادراً ما
    يُرضي أباه، ولا يعرف أنه يُرضيه حين يسأل عمّا لم يُعلَّم ويُغضبه حين يُسأل
    عمّا علّمه. فصارت شبكةً بطبقةٍ خفيّة (أسلوب ⊕ قصد ← ٨ ← ١) تتعلّم من كل
    حكمٍ قيمةَ الأسلوب في مثل ذلك القصد، وتعمّم بين القصود المتشابهة عبر خلاياها
    المشتركة — لا جدولاً لكل زوج.

    وقيمتُه «التاريخية» التي كان يُسأل عنها بلا سياق هي **متوسّطُها على القصود
    كلّها**: ما يساويه الأسلوب عموماً، وهو دورُ هذه القشرة أصلاً.

    وطبقتُها الأخيرة تولد أصفاراً: لا رأي لمن لا تجربة له (القيمة صفر)، كما كانت.
    """

    name = "orbitofrontal"
    ar = "القشرة المدارية الجبهية"
    role = "يتعلّم كم يفيد كلُّ أسلوبٍ في كل قصدٍ من أبيه، ويتذكّره عبر التاريخ كله"

    __slots__ = ("_grad", "_input", "_lessons", "_net", "_target")

    def __init__(self, rng: Rng | None = None) -> None:
        self._net = Mlp(
            [ORBITO_IN, ORBITO_HIDDEN, 1], ["tanh", "none"], rng if rng is not None else Rng(0x0F0C)
        )
        # الطبقة الأخيرة أصفار: قيمة الوليد صفر لكل أسلوب. ويتعلّم مع ذلك: تدرّجُ
        # وزنها خرجُ الخلايا الخفيّة مضروباً في الخطأ، وخرجُها ليس صفراً.
        self._net.layers[-1].w.fill(0)
        self._net.layers[-1].b.fill(0)
        self._lessons = 0
        self._input: Vec = vec(ORBITO_IN)
        self._grad: Vec = vec(1)
        self._target: Vec = vec(1)

    def _fill(self, strategy: str, intent: str | None) -> bool:
        self._input.fill(0)
        if strategy not in STRATEGIES:
            return False
        self._input[STRATEGIES.index(strategy)] = 1
        if intent in INTENTS:
            self._input[len(STRATEGIES) + INTENTS.index(intent)] = 1
        return True

    def _value(self, strategy: str, intent: str | None) -> float:
        if not self._fill(strategy, intent):
            return 0.0
        out = self._net.forward(self._input)
        value = float(out[0]) if out.size else 0.0
        return clamp(value, -1, 1) if math.isfinite(value) else 0.0

    def expected(self, strategy: str, intent: str | None = None) -> float:
        """القيمة المتوقّعة لهذا الأسلوب.

        بقصدٍ: قيمتُه حين يريد أبوه ذلك. وبلا قصد: متوسّطُها على القصود كلّها —
        ما يساويه الأسلوب عبر التاريخ كله. وأسلوبٌ لا يعرفه قيمتُه صفر.
        """
        if intent is not None:
            return self._value(strategy, intent)
        if strategy not in STRATEGIES:
            return 0.0
        return sum(self._value(strategy, i) for i in INTENTS) / len(INTENTS)

    def update(self, strategy: str, reward: float, intent: str | None = None) -> None:
        """حدِّث بعد كل حكم من الأب على هذا الأسلوب في هذا القصد."""
        if not isinstance(strategy, str) or not math.isfinite(reward):
            return
        if intent is None:
            # حكمٌ بلا قصدٍ معلوم حكمٌ على الأسلوب في كل قصد
            for each in INTENTS:
                self._learn(strategy, each, reward, ORBITO_LR)
        else:
            self._learn(strategy, intent, reward, ORBITO_LR)
        self._lessons += 1

    def _learn(self, strategy: str, intent: str | None, reward: float, lr: float) -> None:
        if not self._fill(strategy, intent):
            return
        prediction = self._net.forward(self._input)
        self._target[0] = clamp(reward, -1, 1)
        squared_loss_grad(prediction, self._target, self._grad)
        self._net.backward(self._grad)
        self._net.step_plain(lr)

    @property
    def lesson_count(self) -> int:
        return self._lessons

    def save(self) -> OrbitofrontalState:
        return {"net": self._net.save(), "lessons": self._lessons}

    def load(self, state: OrbitofrontalState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            if state.get("net"):
                self._net.load(state["net"])
                lessons = state.get("lessons")
                if isinstance(lessons, (int, float)) and not isinstance(lessons, bool):
                    if math.isfinite(lessons):
                        self._lessons = max(0, int(lessons))
                return
            self._distill(state.get("rewards"))
        except Exception:
            # تاريخ عطب: يبدأ بلا تحيّز
            return

    def _distill(self, rewards: Any) -> None:
        """دماغٌ حُفظ قبل الشبكة: يُقرأ متوسّطُ كلِّ أسلوب ويُقطَّر فيها، فلا يضيع تاريخ أبيه.

        تُدرَّب الشبكة على متوسّط كل أسلوبٍ في كل قصد (لم يكن التاريخ يعرف القصد، فالمتوسّط
        واحدٌ لها كلّها) حتى تُعيده. وحتميٌّ: الترتيب ثابت ولا عشوائية فيه.
        """
        if not isinstance(rewards, dict):
            return
        targets: list[tuple[str, float]] = []
        for key, value in rewards.items():
            if key not in STRATEGIES or not isinstance(value, dict):
                continue
            total = value.get("sum")
            count = value.get("count")
            if not isinstance(total, (int, float)) or not isinstance(count, (int, float)):
                continue
            if isinstance(total, bool) or isinstance(count, bool):
                continue
            if not math.isfinite(total) or not math.isfinite(count) or count <= 0:
                continue
            targets.append((key, clamp(float(total) / _weight_of(int(count)), -1, 1)))
        if not targets:
            return
        for _ in range(_DISTILL_STEPS):
            for strategy, average in targets:
                for intent in INTENTS:
                    self._learn(strategy, intent, average, ORBITO_LR)
        self._lessons = max(self._lessons, len(targets))


