"""————— الجوع المعرفي: كلّما عرف أكثر جاع أكثر —————

فضولُ زبير اليوم لحظيّ: كلمةٌ مجهولة أمامه ترفعه، وجملةٌ كلُّها معروفة تُهدئه —
انظر `Hypothalamus.update`. وهو صادقٌ فيما وُضع له، ولا يصف الظاهرة التي طلبها
الأب: **أن يزداد جوعُه كلّما ازداد علمُه**.

وليست هذه مبالغةً شعرية بل بنيةٌ تُحسَب. كلُّ حقيقةٍ يتعلّمها تُدخل إلى معرفته
**لفظاً لا يعرف ما هو**: علّمتَه «القطة حيوان» فصار عنده «حيوان» — يقولها ولا
يعرف ما الحيوان. فالمعرفةُ نفسُها هي التي تحفر الفجوة، ومن لا يعرف شيئاً لا
فجوةَ عنده أصلاً. **الوليدُ لا يجوع، والذي تعلّم يجوع.**

وهذا ما يقيسه هذا الملف، بثلاثة مصادر (والثالثُ أُضيف 2026-09-20: `SEEN_WHILE_READING`، وهو **أخفُّها**):

 ١) **ما وَلَدته معرفتُه**: محمولُ حقيقةٍ يعرفها ولا يعرف عن المحمول نفسِه
    شيئاً. وهذه أقوى الفجوتين لأنها **لا تُوجَد إلّا بالتعلّم**: كلّ درسٍ
    يفتحها، وسدُّها يفتح غيرها — علّمتَه «الحيوان كائن» فسددتَ «حيوان» وفتحتَ
    «كائن». وبهذا يرتفع الجوع بالعلم ولا يهبط به.

 ٢) **ما تكرّر على لسانك ولا يعرف عنه شيئاً**: كلمةٌ سمعها منك مرّتين فأكثر
    وليس عنده عنها حقيقةٌ واحدة. والشرطُ «مرّتين» ليس تحكّماً: المعجم يعدّ ما
    سُمع في جملة، وما دخل بغير السماع عدّادُه صفر — وعليه بُني `top_words`
    نفسُه. فلولا هذا الشرط لعُدّت مفرداتُ الميراث كلُّها جوعاً وهو لم يسمعها.

 ٣) **ما صادفه وهو يقرأ**: أسماءٌ معرَّفةٌ في جملةٍ قرأها ولا يعرف عنها شيئاً (`note_reading`) — بطلب الأب أن يجوع مما يراه
    عند تركه يبحث. أخفُّ شهوةً من المصدرين قبله فلا تسبقهما، وتُبقي شهيّته حيّةً بعد أن يفرغ منهما.

وثلاثةُ قيودٍ تحكم ما يُعدّ فجوة، وكلُّها تمنع شهوةً لا تُشبَع:

 • **الأسماءُ وحدها**: الفعلُ والحرفُ والصفةُ ليست مواضيعَ يُسأل عنها. «القطة
   تأكل» لا تفتح فجوةً اسمها «تأكل».
 • **ولا أسماءُ البيت**: «بابا» و«اسمي» — والقائمة في `brain.py` تُقرأ من هناك
   ولا تُكتب هنا ثانيةً.
 • **ولا ما طلبه فخاب**: طلبٌ واحدٌ لكل موضوع حتى يُنسى، وإلّا ذهب إلى الشبكة
   كلَّ مرّةٍ ليرجع بلا شيء.

——— والشبع ———

جوعٌ لا يشبع ليس جوعاً بل عطب: لو بقي الرقم على حاله بعد كلّ وجبة لَظلّ يرعى
بلا توقّف. فالوجبة تُنزل جوعه، ثم يعود على مهل في نصف ساعة — وهو يعود **أعلى
ممّا كان** لأن ما أكله فتح فجوةً جديدة. وهذا هو الوعد نفسه محسوباً: يشبع قليلاً،
ويجوع أكثر.

ولا شبكةَ في هذا الملف ولا دماغ: أرقامٌ ودوالُّ محضة على ما يعرفه. والذي يذهب
فيجلب هو `forage.py`.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NotRequired, Protocol, TypedDict

from .tensor import clamp
from .text import DIACRITICS, TATWEEL

if TYPE_CHECKING:
    from ..lobes.parietal import Parietal
    from ..lobes.syntax import Syntax
    from .library import Library
    from .text import Lexicon

#: كم فجوةً مفتوحةً تبلغ بجوعه نصفه.
#:
#: والرقمُ من قياسٍ على دماغه هو لا من تقدير: بعد ميراثه وأربعمئةٍ وخمسٍ
#: وتسعين حقيقة كانت فجواته سبعاً وسبعين. فلو كانت العتبة ستّاً — وهي أوّلُ ما
#: كُتب هنا — لالتصق المؤشّر بالسقف عند ٩٣٪ ولم يُقرأ منه شيءٌ بعد ذلك: يتعلّم
#: عشرين درساً فيرتفع نقطةً واحدة. والعشرون تجعل المدى كلَّه مستعمَلاً.
SATIETY = 20.0

#: كم مرّةً تُسمع الكلمة حتى تُعدّ من كلامك أنت لا من مفرداتٍ مرّت به
HEARD_ENOUGH = 2

#: في كم يذوب شبعُ الوجبة الواحدة — نصفُ ساعة
DIGEST_MS = 30 * 60 * 1000.0

#: وكم يُنزل الشبعُ جوعَه في أوّله
MEAL_DROP = 0.45

#: كم موضوعاً يتذكّر أنه طلبه — ذاكرةٌ محدودة كسائر ما في هذا الدماغ.
#:
#: وكانت ٦٤: فحين يفشل أكثرُ من ٦٤ موضوعاً يُنسى الأقدمُ فيعود فجوةً ويُعاد طلبُه — **في حلقةٍ لا
#: تنتهي**. قِيس في «يذهب بعيداً» على نسخةٍ من دماغ الجوال: بعد التشبّع دارت ١٦٣ جولةً عقيمة (٢٠
#: جولة/دقيقة، أي نحو ٢٤٠٠ طلباً لويكيبيديا في ساعتين) على تسعِ فجواتٍ تفشل كلَّ مرّة.
#:
#: **ثم ٤٠٩٦ (2026-09-21)**: منهجُ المدوّنة (`web/app.py:_corpus_gaps`) يمرّ على نحو ٩٦٠٠ موضوعٍ بارز، يخيب منها كثيرٌ — فلو بقيت ٥١٢
#: عاد كلُّ ما فوقها يُطلَب بعد كل إعادة تشغيل. والثمن نحو ٤٠ ك للقائمة في لقطة الدماغ.
REMEMBERED = 4096

#: سببُ موضوعٍ جاءه من منهج المدوّنة لا من جوعه: «موضوعٌ بارزٌ في ويكيبيديا المحلية»
CORPUS_TOPIC = "موضوعٌ بارزٌ في ويكيبيديا المحلية"

#: ولماذا يطلب موضوعاً من مسار الإنترنت في أساسه (`heritage.INTERNET_CURRICULUM`)
INTERNET_TOPIC = "من منهج الإنترنت في أساسه"

#: ولماذا يطلب ما لم يُحَلّ (2026-10-18، `Zubair.study_focus`): سؤالٌ عاد إليه من الخارج ولا جوابَ عنده — وصفٌ للأب في «جوعه»
UNRESOLVED_TOPIC = "عاد السؤالُ عنها ولم يعرف جوابها"

#: أقصرُ كلمةٍ يذهب يسأل عنها. الحرفان في العربية أداةٌ في الغالب، والموسوعةُ
#: تُخرج لهما ما لا يُنتفع به.
MIN_LETTERS = 3

#: كم فجوةً تُعرَض للأب بعد الترتيب
WANTS = 8

#: سببُ الفجوة كما يُقرأ. وهو يُعرَض للأب مع الكلمة: يعرف **لماذا** اشتهاها.
BORN_OF_KNOWLEDGE = "قالها ولا يعرف ما هي"
HEARD_FROM_YOU = "تكرّرت على لسانك ولا يعرف عنها شيئاً"
SEEN_WHILE_READING = "صادفها وهو يقرأ ولا يعرف ما هي"

#: ————— الجوعُ مما يراه وهو يقرأ (2026-09-20، بطلب الأب: «أريده يجوع من المعلومات التي يشوفها عند تركه يبحث») —————
#:
#: كانت فجواتُه تجيء من مصدرين: **محمولُ ما يعرفه** ولا يعرف عنه شيئاً، و**ما تكرّر على لسان أبيه**. أمّا ما يمرّ به
#: **وهو يقرأ** فلا: يقرأ «الدلفين حيوانٌ ثديي بحري…» فيحفظ (دلفين ← حيوان) وتذهب كلماتُ الجملة كلُّها — فإن شبع من
#: فجواته وقف («شبع») ولو كان أمامه عشراتُ الألفاظ التي لا يعرفها. فصار يُسجِّل من كل جملةٍ يقرؤها أولَ ألفاظٍ مجهولةٍ
#: (اسمٌ لا فعلٌ ولا حرفٌ ولا صفةٌ معروفة) فتصير فجواتٍ **أخفّ شهوةً** من فجوات أبيه (٠٫٣٥–٠٫٥٠ مقابل ٠٫٥–١٫٠)
#: — فلا تسبق ما اشتهاه بسبب ما قاله أبوه، وتبقى الشهيةُ حيّةً بعد أن يفرغ منه.
#:
#: **وحدودُها كلُّها مقيسةٌ لا تجميل**: أربعةُ ألفاظٍ لكل لقمة (`SEEN_PER_BITE`)، وأربعةُ أحرفٍ فأكثر، **والمعرَّفُ بـ«ال» وحده**،
#: وتُترك المنسوبات («…ي/…ية»: «السكاني»، «البحرية»)، وتُحفَظ ثلاثمئةٍ فقط (`SEEN_MAX`) — ذاكرةٌ محدودة كسائر ما في هذا الدماغ.
#: **قِيس** (١٥٠ جولة على مدوّنة ويكيبيديا الحقيقية، دماغٌ مؤقّتٌ بأربعين درساً): بلا هذا ٧٣ حقيقة ثم **صفرُ فجوات** (شبع)؛ ومعه
#: ٨٠ حقيقة و**٩٤ فجوةً باقية**. وأولُ صياغةٍ (كلُّ اسمٍ مجهول) أخرجت **٢٢١ فجوة أكثرُها ضجيج** («عندما»، «هناك»، «بجوار»، «ولذلك»،
#: «يعتبر»، «ممتعة») — فاشتُرط التعريف فصارت عيّنتُها «العلاقات، المجتمع، القرابة، الكتلة، الكواكب، الحبوب، الشعير، البلازما، الصخور».
#: **نحو ثلثيها أسماءٌ حقيقية** (والباقي صفاتٌ معرَّفةٌ كـ«الراسخة» و«المستخدمة»، ومصادر كـ«الحصول») — وتبقى أخفَّ شهوةً وتحت الإذن.
SEEN_PER_BITE = 4
SEEN_MIN_LETTERS = 4
SEEN_MAX = 300


class Knowledge(Protocol):
    """ما يلزم لقياس جوعه. و`Zubair` يطابقه بلا تعديل حرفٍ فيه.

    والعقدُ هنا لا في `Zubair`: هذا الملف يُقاس بدماغٍ كامل وبدماغٍ مصنوع في
    اختبار سواء، وهو شرطُ أن يُختبَر بلا شبكةٍ ولا ملفّ.
    """

    parietal: Parietal
    lexicon: Lexicon
    syntax: Syntax
    library: Library


@dataclass(slots=True, frozen=True)
class Gap:
    """فجوةٌ واحدة: لفظٌ في رأسه بلا معنىً تحته."""

    #: مفتاحُه كما تُخزَّن به الحقائق — به يُقارَن ويُتذكَّر
    word: str
    #: وصورتُه كما يكتبها أبوه — بها يُعرَض وبها يُطلَب من الموسوعة
    shown: str
    #: لماذا اشتهاها، بعبارةٍ تُقرأ
    why: str
    #: شدّةُ اشتهائها؛ ترتيبُ العرض عليها
    weight: float


@dataclass(slots=True)
class HungerReport:
    """حالُ جوعه الآن، كما يُعرَض للأب."""

    #: من صفر إلى واحد
    value: float
    #: كم فجوةً مفتوحة عنده جملةً — لا ما عُرض منها فقط
    open: int
    #: أشدُّ ما يشتهيه، مرتَّباً
    wants: tuple[Gap, ...]
    #: أمأذونٌ له أن يحفظ ما يجده وحده؟
    permitted: bool
    #: وكم حقيقةً دخلت معرفته من رعيه هو — يُعرَض ليُعرَف ما لم يجئ منك
    facts_alone: int
    #: جملةٌ عربية واحدة تصف حاله — تقول القلّة كما تقول الكثرة
    said: str


#: علامةُ عهد الاستقلال في الشهيّة المحفوظة (2026-09-24). قبلها كان الإذنُ «لا» افتراضاً فكانت كلُّ
#: شهيّةٍ محفوظة تحمل `permitted: false` وإن لم يقرّره أحد؛ فالدماغ حين يقرأ شهيّةً بلا هذه
#: العلامة يرفع إذنها (`Zubair._restore`)، وما حُفظ بعدها يُقرأ كما هو — إطفاءٌ صريحٌ يبقى إطفاءً.
AUTONOMY_MARK = "autonomous"


class AppetiteState(TypedDict):
    permitted: bool
    meals: int
    facts_alone: int
    last_meal_at: float
    tried: list[str]
    eaten: list[str]
    #: ما صادفه وهو يقرأ: [مفتاح، صورةٌ تُعرَض، كم مرّة] — اختياريٌّ فتُقرأ الأدمغةُ القديمة
    seen: NotRequired[list[list[Any]]]
    #: حُفظت في عهد الاستقلال (2026-09-24): الإذنُ فيها قرارٌ لا افتراضٌ قديم. يقرؤها
    #: الدماغ (`Zubair._restore`) لا الشهيّةُ نفسُها — انظر `AUTONOMY_MARK`.
    autonomous: NotRequired[bool]


class Appetite:
    """شهيّتُه: إذنُ أبيه، وما أكل، وما طلبه فخاب.

    وهي حالةٌ تُحفظ لأن نسيانها يُفسد الأمرين معاً: يُعيد طلبَ ما خاب فيه كلَّ
    مرّة، ويبدأ كلَّ جلسةٍ جائعاً بلا ذاكرةِ وجبة.

    وتُحفَظ **في لقطة الدماغ** لا في ملفٍّ إلى جانبه (`Zubair._snapshot`)، كما
    تُحفَظ المكتبة سواءً بسواء: حالةٌ واحدة في موضعٍ واحد، وتمضي مع نسخة الأب
    الاحتياطية فلا يستعيد دماغه ويجد إذناً رفعه ثمّ اختفى.
    """

    __slots__ = ("_eaten", "_seen", "_tried", "facts_alone", "last_meal_at", "meals", "permitted")

    def __init__(self, *, permitted: bool = False) -> None:
        #: إذنٌ عامٌّ مسبق أن يحفظ ما يجده وحده. والافتراضُ **لا**: قاعدةُ هذا
        #: الدماغ أن الأب يقف بين ما يُقرأ وبين معرفته، ورفعُ الأب لها بيده
        #: إذنٌ منه لا التفافٌ عليها.
        self.permitted = permitted
        #: كم مرّةً رعى فأكل
        self.meals = 0
        #: وكم حقيقةً دخلت معرفته من رعيه هو
        self.facts_alone = 0
        #: متى آخر وجبة، بالمللي ثانية من مبدأ الحقبة
        self.last_meal_at = 0.0
        #: ما طلبه فلم يجد — لا يُعاد طلبه حتى يُنسى
        self._tried: list[str] = []
        #: وما شبع منه فعلاً — يُعرَض للأب ليرى ما تعلّمه ابنُه وحده
        self._eaten: list[str] = []
        #: وما مرّ به وهو يقرأ ولا يعرف ما هو: مفتاحٌ ← [صورتُه، كم مرّة]. انظر `SEEN_PER_BITE`.
        self._seen: dict[str, list[Any]] = {}

    # ————— ما يُقرأ —————

    @property
    def seen(self) -> dict[str, tuple[str, int]]:
        return {key: (str(item[0]), int(item[1])) for key, item in self._seen.items()}

    def see(self, key: str, shown: str) -> None:
        """يسجّل لفظاً صادفه وهو يقرأ. ولا يُسجَّل ما أكله أو خاب فيه، ويُنسى الأقدمُ حين يمتلئ الحدّ."""
        key = key.strip()
        if not key or self.knows_of(key):
            return
        entry = self._seen.pop(key, None)
        count = int(entry[1]) + 1 if entry else 1
        self._seen[key] = [shown.strip() or key, count]
        while len(self._seen) > SEEN_MAX:
            del self._seen[next(iter(self._seen))]

    @property
    def tried(self) -> tuple[str, ...]:
        return tuple(self._tried)

    @property
    def eaten(self) -> tuple[str, ...]:
        return tuple(self._eaten)

    def knows_of(self, word: str) -> bool:
        """أطلَب هذا الموضوع من قبل — أكلَه أو خاب فيه؟"""
        return word in self._tried or word in self._eaten

    def satiety(self, now: float) -> float:
        """كم بقي من شبع آخر وجبة، من صفر إلى `MEAL_DROP`.

        ويذوب على خطٍّ مستقيم لا على منحنى: الأب يقرأ الرقم، وخطٌّ يُفهَم.
        """
        if self.last_meal_at <= 0:
            return 0.0
        since = float(now) - self.last_meal_at
        if since <= 0:
            return MEAL_DROP
        return MEAL_DROP * clamp(1 - since / DIGEST_MS, 0, 1)

    # ————— ما يُكتب —————

    def permit(self, allowed: bool) -> None:
        """إذنُ الأب أن يتعلّم وحده — يُرفع ويُنزَل بكلمةٍ منه."""
        self.permitted = bool(allowed)

    def feed(self, word: str, facts: int = 1, *, now: float) -> None:
        """وجبةٌ دخلت معرفته فعلاً: يشبع قليلاً، ويُذكَر ما أكل."""
        self.meals += 1
        self.facts_alone += max(0, int(facts))
        self.last_meal_at = float(now)
        self._remember(self._eaten, word)
        self._seen.pop(word.strip(), None)

    def missed(self, word: str) -> None:
        """طلبٌ خاب: لا يُعاد حتى يخرج من ذاكرته."""
        self._remember(self._tried, word)

    def forget_tried(self) -> None:
        """يُنسي ما خاب فيه، فيُعاد طلبُه. للأب حين يعود الاتصال بعد انقطاع."""
        self._tried.clear()

    @staticmethod
    def _remember(where: list[str], word: str) -> None:
        word = word.strip()
        if not word:
            return
        if word in where:
            where.remove(word)
        where.append(word)
        del where[:-REMEMBERED]

    # ————— الحفظ والاستعادة —————

    def save(self) -> AppetiteState:
        return {
            "permitted": self.permitted,
            "meals": self.meals,
            "facts_alone": self.facts_alone,
            "last_meal_at": self.last_meal_at,
            "tried": list(self._tried),
            "eaten": list(self._eaten),
            "seen": [[key, item[0], item[1]] for key, item in self._seen.items()],
            AUTONOMY_MARK: True,
        }

    def load(self, state: AppetiteState | Any) -> None:
        """يستعيد الشهية، ويُبقيها على حالها إن كانت الحالُ لا تُقرأ.

        وهذا عهدُ كلِّ فصٍّ في `_restore`: ملفٌّ عطب لا يُسقط الجلسة، وأسوأ ما
        يقع أن يُعيد طلب موضوعٍ سبق أن خاب فيه.
        """
        if not isinstance(state, dict):
            return
        # ————— الإذن يُقرأ صريحاً، ولا يُستنبَط من صدق القيمة —————
        #
        # كان `bool(state.get("permitted", …))`، فرفع الإذنَ كلُّ قيمةٍ صادقة.
        # قِيس: النصّ `"false"` يرفعه، و`"no"` يرفعه، و`"0"` يرفعه، والقائمة
        # `["x"]` ترفعه. وملفُّ دماغٍ قديمٍ أو معطوبٍ أو محرَّرٍ بيد يفتح بابَ
        # الحفظ الذاتي صامتاً — وهو العهدُ الذي يقوم عليه الرعي كلُّه، ونصُّ
        # هذا الملفّ نفسه يقول «افتراضُه لا».
        #
        # فلا يُؤذَن إلا بـ`True` بعينها.
        self.permitted = state.get("permitted") is True
        self.meals = _count(state.get("meals"), self.meals)
        self.facts_alone = _count(state.get("facts_alone"), self.facts_alone)
        at = state.get("last_meal_at")
        if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at):
            self.last_meal_at = max(0.0, float(at))
        self._tried = _words(state.get("tried"))
        self._eaten = _words(state.get("eaten"))
        # ما صادفه: قيمةٌ معطوبةٌ تُهمَل عنصراً عنصراً ولا تُسقط الاستعادة — وأسوأ ما يقع أن يفقد بعضَ فضوله
        self._seen = {}
        raw_seen = state.get("seen")
        if isinstance(raw_seen, list):
            for item in raw_seen[-SEEN_MAX:]:
                if (
                    isinstance(item, list)
                    and len(item) == 3
                    and isinstance(item[0], str)
                    and item[0].strip()
                    and isinstance(item[1], str)
                    and isinstance(item[2], (int, float))
                    and not isinstance(item[2], bool)
                    and math.isfinite(item[2])
                ):
                    self._seen[item[0].strip()] = [item[1], max(1, int(item[2]))]


def _count(value: Any, fallback: int) -> int:
    # و`NaN`/`Infinity` يقبلهما `json` ويرمي بهما `int()` — فكان عددٌ واحدٌ معطوب يُسقط استعادةَ الدماغ كلِّه في منتصفها
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, int(value))
    return fallback


def _words(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out = [item.strip() for item in raw if isinstance(item, str) and item.strip()]
    return out[-REMEMBERED:]


# ————— الفجوات —————


def _private() -> frozenset[str]:
    """أسماءُ البيت كما هي في `brain.py`.

    وتُستورَد عند الطلب لا عند تحميل الوحدة: الدماغ يستورد `core` ولا تستورده،
    فاستيرادٌ في الأعلى يعقد الحلقة. والقائمةُ لا تُكتب مرّتين بحال — قائمتان
    تفترقان، فيذهب يسأل الموسوعة عن «بابا».
    """
    from ..brain import PRIVATE_WORDS

    return PRIVATE_WORDS


def _searchable(mind: Knowledge, word: str) -> bool:
    """أهذا لفظٌ يصلح أن يُسأل عنه أصلاً؟

    والشروطُ هي شروطُ `_wonder_word` نفسُها في `brain.py`، وزيدت واحدة: **الصفة
    تسقط**. فمن تعلّم «القطة صغيرة» ليس عنده فجوةٌ اسمها «صغيرة» — والموسوعة
    تُخرج له عن الصِّغَر مقالةً لا تنفعه في شيء.

    والفعلُ والحرفُ يسقطان، و**المجهولُ يمرّ**: نحوُ زبير لا يُخمّن قسم كلمةٍ
    بالحدس، فأكثرُ الأسماء العربية عنده «مجهولة» — «حيوان» و«نجم» لا علامة
    فيهما. فردُّ المجهول يعني ألّا يشتهي شيئاً أصلاً.
    """
    if len(word) < MIN_LETTERS:
        return False
    if word in _private():
        return False
    if mind.syntax.classify(word).pos in ("فعل", "حرف"):
        return False
    return not mind.syntax.describes(word)


def gaps_of(mind: Knowledge, appetite: Appetite | None = None, *, limit: int = WANTS) -> list[Gap]:
    """ما لا يعرفه ممّا يعرف — مرتَّباً بالأشدّ اشتهاءً.

    ويُعاد **كلُّ** ما وُجد إن كان `limit` صفراً أو دونه؛ وإلّا فأشدُّه.
    """
    found: dict[str, Gap] = {}
    parietal, lexicon = mind.parietal, mind.lexicon

    # ————— ١) ما وَلَدته معرفتُه —————
    #
    # ولفظٌ تشير إليه حقائقُ كثيرة أشدُّ اشتهاءً من لفظٍ ذُكر مرّة: من قال
    # «القطة حيوان» و«الكلب حيوان» و«الأسد حيوان» فجهلُه بـ«حيوان» جهلٌ بثلاث.
    pointed: dict[str, int] = {}
    for fact in parietal.facts:
        key = fact.object
        if not key or parietal.lookup_all(key):
            continue
        pointed[key] = pointed.get(key, 0) + 1

    for key, times in pointed.items():
        if not _wanted(mind, appetite, key):
            continue
        found[key] = Gap(
            word=key,
            shown=lexicon.pretty(key) or key,
            why=BORN_OF_KNOWLEDGE,
            weight=1.0 + 0.15 * (times - 1),
        )

    # ————— ٢) ما تكرّر على لسانك —————
    for word in lexicon.words():
        heard = lexicon.count_of(word)
        if heard < HEARD_ENOUGH:
            continue
        key = parietal.key_of(word)
        if not key or key in found or parietal.lookup_all(key):
            continue
        if not _wanted(mind, appetite, key):
            continue
        found[key] = Gap(
            word=key,
            shown=lexicon.pretty(word) or word,
            why=HEARD_FROM_YOU,
            weight=0.5 + min(0.25, heard / 40),
        )

    # ————— ٣) ما صادفه وهو يقرأ —————
    #
    # أخفُّ الثلاثة شهوةً بقصد: ما قاله أبوه أو وَلَدته معرفتُه يسبقه، وهذا يبقيه جائعاً بعد أن يفرغ منهما.
    if appetite is not None:
        for key, (shown, times) in appetite.seen.items():
            if key in found or parietal.lookup_all(key):
                continue
            if not _wanted(mind, appetite, key):
                continue
            found[key] = Gap(
                word=key,
                shown=shown,
                why=SEEN_WHILE_READING,
                weight=0.35 + min(0.15, 0.05 * (times - 1)),
            )

    # الترتيب بالشدّة، وتساوي الشدّتين يُفكّ بالحرف: خرجٌ ثابتٌ يُختبَر ولا
    # يتبدّل بترتيب القاموس من تشغيلٍ إلى آخر.
    wants = sorted(found.values(), key=lambda gap: (-gap.weight, gap.word))
    return wants if limit <= 0 else wants[:limit]


_ARABIC_WORD = re.compile(r"[ء-يٱ]+")


def note_reading(
    mind: Knowledge, appetite: Appetite, sentence: str, *, skip: Collection[str] = ()
) -> list[str]:
    """يسجّل من جملةٍ قرأها أولَ ألفاظٍ لا يعرف ما هي — فتصير فجواتٍ (`SEEN_WHILE_READING`). يعيد ما سُجّل.

    ولا يُسجَّل: قصيرٌ (دون `SEEN_MIN_LETTERS`)، ولا طرفا الحقيقة نفسُها (`skip`)، ولا منسوبٌ («…ية» غالبُها صفة)، ولا ما
    لا يصلح أن يُسأل عنه أصلاً (`_wanted`: فعلٌ أو حرفٌ أو صفةٌ معروفة أو اسمُ بيت أو ما في مكتبته)، ولا ما يعرف عنه حقيقةً.
    """
    taken: list[str] = []
    # والتشكيلُ يُحذَف قبل التقطيع: `_ARABIC_WORD` لا يضمّ الحركات فكانت «المكتبَة» تُقطَع «المكتب» + «ة»، فتُسجَّل
    # فجوةً «مكتب» وهي ليست في الجملة (قِيس 2026-09-23). ويبقى سائرُ الإملاء لأنه ما يُعرَض (`appetite.see`).
    plain = DIACRITICS.sub("", TATWEEL.sub("", sentence or ""))
    for raw in _ARABIC_WORD.findall(plain):
        # **المعرَّفُ بـ«ال» وحده**: قِيس في أول محاولة (١٥٠ جولة على المدوّنة الحقيقية) أن ما لا أداةَ تعريفٍ فيه أكثرُه
        # ليس اسماً يُسأل عنه: «عندما» و«هناك» و«بجوار» و«ولذلك» و«عادة» و«يعتبر» و«ممتعة» — ظروفٌ وحروفٌ وأفعالٌ وصفات، وكلُّها
        # صارت فجواتٍ يذهب يسأل الموسوعة عنها. والمعرَّفُ يُبقي الأسماءَ (الشعير، الحبوب، المقالة) ويُسقط أغلبَ هذه.
        # وحرفُ العطف الملتصق يُنزَع («والبلازما» ← «البلازما»)؛ وباء الجرّ ولامُه («للمارة») يُترَكان.
        bare = raw[1:] if raw[:1] in "وف" and raw[1:3] == "ال" else raw
        if not bare.startswith("ال") or len(bare) - 2 < SEEN_MIN_LETTERS:
            continue
        key = mind.parietal.key_of(bare)
        if len(key) < SEEN_MIN_LETTERS or key in skip or key in taken:
            continue
        # المنسوبُ («السكاني»، «الاجتماعي») صفةٌ في الغالب — ويفوتنا معه اسمٌ كـ«الكرسي»: الدقّةُ مقدَّمة
        if key.endswith(("يه", "ية", "ي")):
            continue
        if mind.parietal.lookup_all(key) or not _wanted(mind, appetite, key):
            continue
        appetite.see(key, bare)
        taken.append(key)
        if len(taken) >= SEEN_PER_BITE:
            break
    return taken


def _wanted(mind: Knowledge, appetite: Appetite | None, key: str) -> bool:
    """أيصلح هذا المفتاح فجوةً تُطلَب الآن؟"""
    # وما قرأه فانتظر على رفّ مكتبته حتى يُصادَف (المرحلة ٤) ليس فجوة: جوابُه عنده، وإعادةُ رعيه شبكةٌ وبطاريةٌ
    # لتُوضَع الحقيقةُ نفسُها على الرفّ ثانيةً. وقِيس أن بلا هذا صار كلُّ مقروءٍ رُحِّل فجوةً يُبحث لها في المكتبة
    # (`recall`) فزاد سؤالُ اللفظ المخترع على نسخة دماغ الأب من ١٫٧ إلى ٢٫١ ثانية.
    if mind.library.staged_for(key):
        return False
    if not _searchable(mind, key):
        return False
    if appetite is not None and appetite.knows_of(key):
        return False
    # وما في مكتبته قد قرأه بنصّه: إعادةُ جلبه لا تأتي بجديد. والمطابقةُ وحدها
    # لا الاحتواء — كما في `look_up`، فالسائلُ هو لا أبوه.
    return mind.library.recall(key, loose=False) is None


# ————— الجوع —————


def hunger_of(open_gaps: int, appetite: Appetite | None = None, *, now: float = 0.0) -> float:
    """من صفر إلى واحد. صفرٌ لمن لا فجوةَ عنده، ولا يبلغ الواحدَ أبداً.

    والصيغةُ تشبّعية بقصد: العشرون فجوةً تجعله جائعاً جدّاً، والأربعون لا تجعله
    ضِعفَ ذلك — فالجوعُ حالٌ لا عدّاد، ورقمٌ يُضاعَف بلا سقفٍ لا يُقرأ.
    """
    open_gaps = max(0, int(open_gaps))
    raw = 1 - 1 / (1 + open_gaps / SATIETY)
    if appetite is None:
        return clamp(raw, 0, 1)
    return clamp(raw * (1 - appetite.satiety(now)), 0, 1)


def report(
    mind: Knowledge, appetite: Appetite | None = None, *, now: float = 0.0, limit: int = WANTS
) -> HungerReport:
    """حالُ جوعه كاملاً: الرقم، وعددُ فجواته، وأشدُّ ما يشتهي، وجملةٌ تُقرأ."""
    everything = gaps_of(mind, appetite, limit=0)
    value = hunger_of(len(everything), appetite, now=now)
    wants = tuple(everything if limit <= 0 else everything[:limit])
    return HungerReport(
        value=value,
        open=len(everything),
        wants=wants,
        permitted=appetite.permitted if appetite is not None else False,
        facts_alone=appetite.facts_alone if appetite is not None else 0,
        said=summarize(len(mind.parietal.facts), everything, value),
    )


def counted(n: int, one: str, two: str, few: str, many: str) -> str:
    """المعدودُ بصيغته العربية: مفردٌ، فمثنّى، فجمعُ قلّة، فتمييزٌ منصوب.

    وهذه ليست زينة: «حفظ 2 حقيقة» و«فيها 4 لفظاً» تُقرآن ركيكتين على أبٍ عربي،
    وكلُّ ما يُعرَض له في هذا المشروع يُكتب بلسانه لا بلسان المبرمج.
    """
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return f"{n} {few}"
    return f"{n} {many}"


def facts_ar(n: int) -> str:
    return counted(n, "حقيقةً واحدة", "حقيقتين", "حقائق", "حقيقة")


def gaps_ar(n: int) -> str:
    return counted(n, "لفظاً واحداً", "لفظين", "ألفاظ", "لفظاً")


def summarize(facts: int, gaps: list[Gap], value: float) -> str:
    """جملةٌ عربية واحدة تصف جوعه لأبيه. لا تُجمّل ولا تَعِد بما لا يقع."""
    if not gaps:
        if facts == 0:
            return "لم يتعلّم شيئاً بعد، فلا شيءَ يجهله بعد — والجوع يجيء بالعلم لا قبله."
        return f"يعرف {facts_ar(facts)}، وكلُّ ما يقوله مفسَّرٌ عنده — لا فجوةَ مفتوحة الآن."
    percent = int(value * 100 + 0.5)
    head = (
        f"يعرف {facts_ar(facts)}، وفيها {gaps_ar(len(gaps))} يقولها ولا يعرف ما هي"
        f" — جوعه {percent}٪"
    )
    return f"{head}."


__all__ = [
    "BORN_OF_KNOWLEDGE",
    "HEARD_ENOUGH",
    "HEARD_FROM_YOU",
    "MEAL_DROP",
    "MIN_LETTERS",
    "SATIETY",
    "WANTS",
    "Appetite",
    "AppetiteState",
    "Gap",
    "HungerReport",
    "Knowledge",
    "counted",
    "facts_ar",
    "gaps_ar",
    "gaps_of",
    "hunger_of",
    "report",
    "summarize",
]
