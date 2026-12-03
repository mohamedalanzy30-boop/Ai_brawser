"""————— القراءة: مصدرٌ ثالث لا مصدرٌ مساوٍ —————

لزبير حتى اليوم مصدران متمايزان في أرقامه: **الميراث** — عربيةُ محيطٍ عامّة جاء
بها — و**أبوه**. وكلُّ ما بُني في المراجعة يقوم على أن المصدر محكوم: الرتبة
تسأل «هل نُوزعت؟»، والسجلّ يجمع حكم الحَكَم بحكم الأب.

والكتاب لا يُصحَّح. صفحةٌ واحدة تُدخل مئات الجمل بلا «أحسنت» ولا «خطأ» — أي بلا
معلّم. فلو دخلت كما تدخل جملةُ الأب لصارت **يقيناً** بحكم الرتبة، إذ لم يُنازعها
أحد، فيقولها جزماً. وكتابٌ فيه خطأٌ واحد يُلقّنه إياه بثقةٍ كاملة والأب لا يعرف
أنه تعلّمه.

فالمقروء **مصدرٌ ثالث**، وله في هذا الملف ثلاثة قيود:

 ١) **لا يتعلّم إلا ما يفهمه نحوُه.** الجملة التي لا يُستخرج منها موضوعٌ ومحمولٌ
    وعلاقةٌ تُهمَل. ويُعرَض الرقم بصدق: «قرأتُ ٤٠٠ جملة، فهمتُ ٣١». وهذه هي
    الحقيقة، ومن وعد بغيرها كذب.

 ٢) **ما يناقض ما علّمه أبوه يُعرَض محذَّراً لا يُدمَج صامتاً.** وهذا أهمّ ما في
    الملف: كتابٌ يخالف الأب لا يُرجَّح عليه ولا يُخفى عنه.

 ٣) **لا يُحفَظ شيءٌ بلا إذن.** يُعرَض ما فُهم، ويشطب الأب منه، ثم يُحفَظ. الكتاب
    يدخل بإذنه لا بلا إذن.

وسقفُ رتبته «راجح»: يقولها «بظنّي، قريتها». وهذا ليس تحقيراً للكتاب بل وصفٌ صادق
لحاله — قرأ ولم يُصدَّق عليه أحد.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from .text import COMPOUND_JOINER

#: وسمُ المصدر كما يُكتب في `taught_by` — يُفصَل في الأرقام عن الأب والميراث (يُعرَّف في `types.py` وحده).
from .types import READ_SOURCE  # noqa: F401 — يُعاد تصديره: يستورده الدماغُ والأدواتُ من هنا

if TYPE_CHECKING:
    from ..lobes.parietal import Parietal
    from ..lobes.syntax import RelationKind, Syntax
    from .text import Lexicon

#: حالُ الجملة المفهومة تجاه ما يعرفه سلفاً.
type ReadState = Literal[
    "جديد",  # لا يعرف عن هذا الموضوع شيئاً في هذه الخزانة
    "مؤكِّد",  # يعرفه بعينه — لا يزيده علماً، ويقوّي ما عنده
    "مخالف",  # يعرف غيره — وهذا ما يجب أن يراه الأب بعينه
]


@dataclass(slots=True)
class ReadFact:
    subject: str
    object: str
    relation: RelationKind
    #: الجملة كما وردت في الكتاب — كي يحكم الأب على السياق لا على الطرفين
    sentence: str
    state: ReadState
    #: ما يعرفه الآن عن هذا الموضوع في هذه الخزانة، إن كان يعرف
    known: str | None
    #: ومن علّمه إيّاه: بها يُعرَف أن الكتاب يخالف الأب لا يخالف كتاباً آخر
    known_from: str | None
    #: يبدأ مقبولاً إلا المخالف — والأب يشطب أو يُجيز
    accepted: bool


@dataclass(slots=True)
class ReadingReport:
    #: كم جملةً فُصلت من النصّ
    sentences: int
    #: وكم منها استُخرجت منها معرفة
    understood: list[ReadFact]
    #: وكم أُهملت لأن نحوه لم يفكّها
    skipped: int
    #: حروفُ النصّ — يُعرَض ليُعرَف أن الملف قُرئ أصلاً
    characters: int


# ————— فصل الجمل —————
# علاماتُ الوقف العربية والغربية معاً، والسطرُ الجديد وقفٌ كذلك: كثيرٌ من القوائم
# والمعاجم لا ترقيم فيها أصلاً، وكلُّ سطرٍ فيها جملة.
_BREAKS = re.compile(r"[.؟!؛\n\r]+|(?<=\S)\s*[،](?=\s)")

#: أطولُ جملةٍ تُقرأ. ما زاد ركامُ عبارةٍ لا جملة، ونحوُه لا يفكّه أصلاً.
MAX_WORDS = 12

#: وأقصرُها: كلمتان لا تحملان موضوعاً ومحمولاً.
MIN_WORDS = 2

_SPACES = re.compile(r"\s+")


def split_sentences(text: str) -> list[str]:
    if not isinstance(text, str):
        return []
    out: list[str] = []
    for chunk in _BREAKS.split(text):
        if chunk is None:
            continue
        s = _SPACES.sub(" ", chunk).strip()
        if not s:
            continue
        words = len(s.split(" "))
        if MIN_WORDS <= words <= MAX_WORDS:
            out.append(s)
    return out


# ————— القراءة —————


@dataclass(slots=True)
class ReadDeps:
    lexicon: Lexicon
    syntax: Syntax
    parietal: Parietal


def read(text: str, deps: ReadDeps) -> ReadingReport:
    """يقرأ نصّاً ويُخرج ما فهمه — **ولا يحفظ شيئاً**.

    والفصلُ بين الفهم والحفظ مقصود: بينهما يقف الأب. ولولاه لكان الكتاب معلّماً
    ثانياً لا يُراجَع، وذاك ما لا يحتمله بناءٌ كلُّه قائم على أن المصدر محكوم.

    ولا يمرّ النصّ على `hear` بحال: تلك نبضةُ حوار — فيها مشاعر، وردٌّ، وذكرى،
    ومراجعةٌ، وسجلّ. وصفحةٌ من كتاب ليست أربعمئة دورِ حوار.
    """
    parietal = deps.parietal
    sentences = split_sentences(text)
    understood: list[ReadFact] = []
    # لا يتكرّر الموضوع والعلاقة مرّتين في القراءة الواحدة: كتابٌ يقول الشيء
    # ثلاث مرات ليس ثلاث معارف، وعرضُه ثلاثاً على الأب إرهاقٌ بلا فائدة.
    seen: set[str] = set()
    skipped = 0

    for sentence in sentences:
        fact = _extract(sentence, deps)
        if fact is None:
            skipped += 1
            continue
        subject, obj, relation = fact
        key = f"{subject} {relation}"
        if key in seen:
            skipped += 1
            continue
        seen.add(key)

        # حالُه تجاه ما يعرف: هذا هو موضع القيد الثاني.
        known = parietal.lookup(subject, relation)
        if known is None:
            state: ReadState = "جديد"
        elif known.object == obj:
            state = "مؤكِّد"
        else:
            state = "مخالف"

        understood.append(
            ReadFact(
                subject=subject,
                object=obj,
                relation=relation,
                sentence=sentence,
                state=state,
                known=known.object if known else None,
                known_from=known.taught_by if known else None,
                # والمخالفُ لا يُقبل تلقائياً: يُعرَض مطفأً حتى يُشعله الأب بيده.
                # فكتابٌ يخالف ما علّمه أبوه لا يُدمَج صامتاً بحال.
                accepted=state != "مخالف",
            )
        )

    return ReadingReport(
        sentences=len(sentences),
        understood=understood,
        skipped=skipped,
        characters=len(text),
    )


def definition_fact(
    subject: str, obj: str, sentence: str, deps: ReadDeps
) -> ReadFact | None:
    """يبني حقيقةً من تعريفٍ **موضوعُه معلوم** — كتعريف صدر مقالة الموسوعة.

    والفرقُ عن `_extract` واحدٌ لا أكثر: هناك يُستخرَج الموضوع من الجملة بشروطٍ
    ثلاثة، وهنا يجيء من عنوان المقالة. والموسوعةُ تصرّح به فلا يُخمَّن — وشروطُ
    `_extract` الثلاثة إنّما وُضعت لتخمينٍ لا موضعَ له هنا.

    وما دون ذلك فهو ما هو: المعجمُ يُنمّط الطرفين، و`refine_relation` يحكم على
    العلاقة، و`lookup` يقول أيخالف ما يعرف، والأب يقف بين هذا والحفظ.

    وموضوعٌ من كلمتين يُردّ. «محمد بن موسى الخوارزمي» لا يُخزَّن في `Parietal`
    كلمةً واحدة، واختيارُ إحدى كلماته اختلاقٌ — فيُترك، ويبقى النصّ لقارئه.
    """
    parietal = deps.parietal
    head = _sole_token(deps, subject)
    tail = _sole_token(deps, obj)
    if not head or not tail or head == tail or tail in RELATIONAL:
        return None

    relation = parietal.refine_relation(head, tail, "جنس")
    known = parietal.lookup(head, relation)
    if known is None:
        state: ReadState = "جديد"
    elif known.object == tail:
        state = "مؤكِّد"
    else:
        state = "مخالف"

    return ReadFact(
        subject=head,
        object=tail,
        relation=relation,
        sentence=sentence,
        state=state,
        known=known.object if known else None,
        known_from=known.taught_by if known else None,
        accepted=state != "مخالف",
    )


def _sole_token(deps: ReadDeps, text: str) -> str | None:
    """الكلمةُ بمفتاحها إن كانت واحدة، وإلا None. ولا تُنمّى المفردات هنا.

    والمفتاحُ من `Parietal` لا من هنا: «الشمس» تُخزَّن «شمس»، ومفتاحٌ يخالفه
    يُخرج حقيقتين عن شيءٍ واحد — «الشمس ← النجم» و«شمس ← نجم» معاً.
    """
    if len(deps.lexicon.perceive(text, False).tokens) != 1:
        return None
    return deps.parietal.key_of(text) or None


#: ألفاظٌ لا تصلح طرفاً وحدها لأنها **تطلب طرفاً ثانياً**: «الحوت أكبر» ناقصة
#: — أكبر من ماذا؟ وقد قِيست فخرجت «حوت ← أكبر» حقيقةً، وهي ليست حقيقة.
#:
#: وزِيدت فيها الكمّيات بعد قياسٍ على مقالة «أسد»: خرجت منها «كثير ← أنحاء»
#: من «الكثير من أنحاء أوراسيا». و«الكثير» تطلب تمييزاً كما تطلب «بعض» — ولم
#: تكن تُردّ لأن الفحص كان على المحمول وحده، انظر `_extract`.
#: وأفعالُ الكينونة الناقصة منها: «تكون» و«صار» لا تخبران عن شيء بأنفسهما بل
#: تطلبان خبراً بعدهما. وقد قِيست فخرجت «جبال ← تكون» من «بعض الجبال تكون قمماً
#: معزولة» — والخبرُ «قمماً»، و«تكون» رابطٌ لا محمول.
RELATIONAL: frozenset[str] = frozenset(
    {
        "اكبر", "اصغر", "اطول", "اقصر", "اكثر", "اقل", "افضل", "احسن", "اسوا",
        "اول", "اخر", "بعض", "كل", "نفس", "غير", "مثل", "عدد", "نوع", "جزء",
        "كثير", "معظم", "جميع", "غالبيه", "عديد", "رغم", "اغلب", "سائر",
        "كان", "يكون", "تكون", "صار", "اصبح", "ظل", "بقي", "ليس", "مازال",
    }
)

#: أدواتُ الفصل: بها يصحّ الإسناد بين معرفتين — «الشمس **هي** النجم المركزي».
_COPULA: frozenset[str] = frozenset({"هو", "هي", "هما", "هم", "هن"})


def _definite(word: str) -> bool:
    """أمعرَّفٌ بـ«ال»؟ والطولُ شرطٌ كي لا تُعَدّ «الي» و«الا» تعريفاً."""
    return len(word) > 3 and word.startswith("ال")


def _extract(sentence: str, deps: ReadDeps) -> tuple[str, str, RelationKind] | None:
    """جملةٌ واحدة: أتحمل معرفةً يفكّها نحوُه؟

    ———— والقراءة أشدُّ شرطاً من السماع، وهذا مقصود ————

    جملةُ الأب **موجَّهةٌ إليه**: يقولها ليعلّمه، فبنيتها بنيةُ تعليم. وجملةُ
    الكتاب سردٌ لا يُخاطبه، وفيها أسماءٌ متجاورة في كل سطر. فلو قُبلت بشروط
    السماع لخرج ركامٌ يبدو معرفة. وقد قِيس على صفحةٍ من خمس فقرات:

      يعيش ← نمر        (فعلٌ صار موضوعاً)
      وهو ← يتنفس       (ضميرٌ صار موضوعاً)
      قديم ← زمان       (من «في قديم الزمان»)
      حوت ← أكبر        (ناقصةٌ تطلب طرفاً ثانياً)

    عشرةٌ «مفهومة» ستّةٌ منها ركام. وعرضُ الستّة على الأب ليشطبها بيده ليس صدقاً
    بل إلقاءُ عملي عليه. فثلاثة شروطٍ تُضاف للقراءة وحدها:

     ١) **الموضوع أوّلُ كلمةِ معنىً في الجملة.** الجملة الاسمية العربية تبدأ
        بموضوعها، و«يعيش النمر في الغابات» فعليّةٌ لا يفكّها نحوُه.
     ٢) **والموضوع اسمٌ** لا فعلاً ولا ضميراً ولا صفة.
     ٣) **والمحمولُ تامٌّ** لا يطلب طرفاً ثانياً.
    """
    lexicon, syntax, parietal = deps.lexicon, deps.syntax, deps.parietal

    # `learn_new=False` — القراءة لا تُنمّي مفرداته بنفسها.
    #
    # وهذا قيدٌ مقصود: لو نمت مفرداته بالقراءة لصار عددُ كلماته يقفز بصفحةٍ
    # واحدة، فيبدو الرقم نموّاً وهو ورق. المفردات تُبنى بما يُفهَم لا بما يُمرّ
    # عليه البصر، فتُضاف كلماتُ ما قُبل من حقائق وحدها — عند الحفظ لا هنا.
    percept = lexicon.perceive(sentence, False)
    if len(percept.tokens) < MIN_WORDS:
        return None

    parse = syntax.parse(percept)
    # سؤالٌ أو نفيٌ أو لفظٌ اجتماعي: ليست تعليماً. والاستدراك كذلك يُترك — لا
    # معنى لتصحيحٍ في كتابٍ لا يعرف ما قاله قبله.
    if parse.asks is not None or parse.negated or parse.corrects:
        return None
    if syntax.social(percept):
        return None

    bound = parietal.bind(percept, "TEACH_FACT")
    subject = bound.subject or parse.topic
    obj = bound.object or parse.comment
    if not subject or not obj or subject == obj or COMPOUND_JOINER in subject:
        return None

    # (٣) طرفٌ ناقصٌ يطلب طرفاً ثانياً ليس طرفاً — **في الجهتين**.
    #
    # وكان الفحص على المحمول وحده، فمرّت «الكثير من أنحاء أوراسيا» فأخرجت
    # «كثير ← أنحاء»: موضوعُها كمّيةٌ لا تقوم بنفسها. والقاعدة واحدةٌ في
    # الطرفين — ما لا يصلح محمولاً لا يصلح موضوعاً.
    if obj in RELATIONAL or subject in RELATIONAL:
        return None

    # (١) الموضوع أوّلُ كلمةِ معنىً في الجملة
    first = next((w for w in parse.words if w.pos != "حرف"), None)
    if first is None:
        return None
    if first.stem != subject and first.word != subject:
        return None

    # (٢) وهو اسمٌ لا فعلٌ ولا ضميرٌ ولا صفة
    if first.pos != "اسم":
        return None
    if syntax.describes(first.stem):
        return None

    # ————— (٥) وجملةٌ تبدأ بواو العطف تتمّةٌ لا جملة —————
    #
    # «وتتكون النواة من بروتونات» تتمّةُ ما قبلها، وموضوعُها قد يكون محذوفاً
    # يعود على الجملة السابقة. وأشدُّ من ذلك أثراً أن الواو تلتصق فتُفسد
    # المفتاح نفسه: قِيست فخرجت «وخاصه ← زراعه» و«وتتكون ← نواه»
    # و«ونيوترونات ← متعادله» — ثلاثةُ مفاتيحَ ملوَّثة، لو حُفظت لصار عنده
    # «ونيوترونات» شيئاً غير «نيوترونات».
    #
    # ولا تُقَصّ الواو هنا ولا في `syntax`: قصُّها عامّاً يُفسد ما هي منه —
    # «وردة» تصير «رده»، و«وزير» يصير «زير». و«وال» وحدها مقصوصةٌ من قبلُ في
    # `syntax.ARTICLES` لأنها لا تلتبس.
    #
    # والقراءة أشدُّ شرطاً من السماع كما في صدر هذا الملف: يُترَك المشكوكُ فيه
    # ولا يُخمَّن. وثمنُ هذا أن تُترَك جملةٌ تبدأ بـ«وزير» أو «وقت» — وهو أهون
    # من مفتاحٍ ملوَّثٍ يدخل معجمه.
    if first.word.startswith("و") and len(first.word) > 3:
        return None

    # ————— (٤) وخبرُ الجملة الاسمية نكرة —————
    #
    # هذه قاعدةٌ نحوية لا حيلة: «الأسد حيوان» إسناد، و«الشرق الأوسط» نعتٌ لا
    # إسناد — والفرق أن الخبر نكرة والنعت يتبع منعوته في التعريف. فمعرفتان
    # متجاورتان بلا ضمير فصلٍ **مركّبٌ وصفيّ لا جملة**.
    #
    # وقد قِيست على ثماني مقالات فخرجت منها: «شرق ← أوسط» (من «الشرق الأوسط»
    # مقطوعةً عند فاصلة)، و«ظروف ← قياسية»، و«حالة ← صلبة». وليست حقائق.
    #
    # وضميرُ الفصل يُستثنى ولا بدّ: «الشمس **هي** النجم المركزي» إسنادٌ تامّ
    # طرفاه معرفتان، وهو أصحُّ ما يُستخرَج من مقالة الشمس كلِّها.
    if _definite(first.word) and not any(w.word in _COPULA for w in parse.words):
        surface = next(
            (
                w.word
                for w in parse.words
                if w.stem == obj or w.word == obj or parietal.key_of(w.word) == obj
            ),
            None,
        )
        if surface is not None and _definite(surface):
            return None

    relation = parietal.refine_relation(subject, obj, parse.relation or "جنس")
    return subject, obj, relation
