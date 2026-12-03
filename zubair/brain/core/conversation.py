"""————— المحادثة: كيف يتكلّم الناسُ بعضُهم مع بعض (2026-09-24) —————

المسارُ الأوّل من أساسه الفصيح (`core/heritage.py`): **أزواجُ التخاطب** — لكلِّ فاتحةٍ اجتماعية
ما يَردّ به الناسُ عليها عادةً. التحيةُ بمثلها أو بأحسن منها («صباح الخير» ← «صباح النور»)،
والشكرُ بالعفو، والاعتذارُ بالقبول، والوداعُ بالدعاء، والبشارةُ بالتهنئة.

وكان قبلها يَردّ على هذه كلِّها بما يَردّ به على الدرس — قِيس على وليدٍ بالأساس القديم:
«شكراً لك» ← «فهمت»، و«مع السلامة» ← «أخذتها برضو»، و«تصبح على خير» ← «شو يعني تصبح؟»،
و«نجحت في الامتحان» ← «مين كمان نجحت؟»، و«صباح الخير» ← تحيةٌ عشوائيةٌ من أربع. لأن النحو يقرأ
«عيد مبارك» جملةً اسمية تامّة الطرفين فيحسبها درساً، ولا يعرف أن للكلام وظيفةً غير الخبر.

وهو **يتعلّم** لا يحفظ قائمةً فقط:

 * من **حواراتٍ بشرية** تُعطى له (`learn_dialogue`: أدوارٌ متتالية بين اثنين): كلُّ فاتحةٍ قصيرة
   ورَدُّها زوجٌ يُعَدّ، ولا يُستعمل زوجٌ متعلَّم إلا إن تكرّر (`LEARNED_MIN`) — مرّةٌ واحدة قد
   تكون كلاماً عابراً لا عُرفاً. وإن كثر ردٌّ متعلَّم على فاتحةٍ في الأساس غلب ردَّ الأساس
   (`BUILTIN_WEIGHT`): العُرفُ ما يفعله الناس لا ما كُتب أوّلاً.
 * ويُعرَف الزوجُ بالمطابقة لا بالتطابق: فاتحتُه كلُّها في الجملة، وما زاد عليها قليل
   (`EXTRA_MAX`)، ولا أداةَ استفهامٍ زائدة — فـ«شكراً على المساعدة يا زبير» شكرٌ، و«مرحباً،
   القطة حيوان» درسٌ قبله تحية لا تحيةٌ وحدها (`Zubair.hear` يشترط التغطية).

ولا يمسّ ما له مالكٌ آخر: السؤالُ عن حاله («كيف حالك؟») تجيب عنه الجزيرة، والإخبارُ بالشعور
(«أنا حزين») تجيب عنه المشاعر، والتعارفُ («اسمي أحمد») يبقى درسَ اسمٍ ويُرَدّ عليه بلطف.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from .text import normalize_arabic

#: خانةُ الاسم في الفاتحة والرد: «اسمي {اسم}» ← «تشرفت بمعرفتك يا {اسم}»
SLOT = "{اسم}"


@dataclass(frozen=True, slots=True)
class Exchange:
    act: str
    opener: str
    reply: str


#: أزواجُ التخاطب في الأساس — فصحى كلُّها، وعرفٌ لا شعور: لا ردَّ فيها يدّعي سعادةً أو شوقاً («سعيدٌ برؤيتك»،
#: «سعدت بالحديث معك»، «وأنا أسعد بمعرفتك»، «بكلّ سرور» حُذفت 2026-10-18 بمبدأ «لا تمثيل»).
DIALOGUES: tuple[Exchange, ...] = (
    # التحية: بمثلها أو بأحسن منها
    Exchange("تحية", "السلام عليكم", "وعليكم السلام ورحمة الله"),
    Exchange("تحية", "السلام عليكم ورحمة الله", "وعليكم السلام ورحمة الله وبركاته"),
    Exchange("تحية", "مرحبا", "أهلاً وسهلاً"),
    Exchange("تحية", "أهلا", "أهلاً بك"),
    Exchange("تحية", "أهلا وسهلا", "أهلاً وسهلاً بك"),
    Exchange("تحية", "صباح الخير", "صباح النور"),
    Exchange("تحية", "مساء الخير", "مساء النور"),
    Exchange("تحية", "حياك الله", "وحيّاك"),
    Exchange("تحية", "طاب يومك", "ويومك طيّب"),
    # الشكر
    Exchange("شكر", "شكرا", "عفواً"),
    Exchange("شكر", "شكرا لك", "العفو، لا شكر على واجب"),
    Exchange("شكر", "شكرا جزيلا", "على الرحب والسعة"),
    Exchange("شكر", "جزاك الله خيرا", "وإيّاك"),
    Exchange("شكر", "أشكرك", "العفو"),
    # الاعتذار
    Exchange("اعتذار", "آسف", "لا بأس"),
    Exchange("اعتذار", "أنا آسف", "لا عليك"),
    Exchange("اعتذار", "آسف على التأخير", "لا بأس، المهمّ أنك وصلت بسلامة"),
    Exchange("اعتذار", "أعتذر", "اعتذارك مقبول"),
    Exchange("اعتذار", "أعتذر منك", "لا عليك، حصل خير"),
    # الوداع
    Exchange("وداع", "مع السلامة", "في أمان الله"),
    Exchange("وداع", "إلى اللقاء", "إلى اللقاء"),
    Exchange("وداع", "تصبح على خير", "وأنت من أهل الخير"),
    Exchange("وداع", "أراك غدا", "إن شاء الله، إلى الغد"),
    Exchange("وداع", "في أمان الله", "في حفظ الله"),
    # التعارف
    Exchange("تعارف", "تشرفنا", "الشرف لي"),
    Exchange("تعارف", "تشرفت بمعرفتك", "الشرف لي"),
    Exchange("تعارف", "سعيد بلقائك", "أهلاً بك"),
    Exchange("تعارف", f"اسمي {SLOT}", f"أهلاً يا {SLOT}"),
    Exchange("تعارف", f"أنا اسمي {SLOT}", f"أهلاً يا {SLOT}"),
    # التهنئة والبشارة
    Exchange("تهنئة", "عيد مبارك", "وعيدك مبارك، كلّ عامٍ وأنت بخير"),
    Exchange("تهنئة", "كل عام وأنت بخير", "وأنت بخير"),
    Exchange("تهنئة", "رمضان كريم", "الله أكرم"),
    Exchange("تهنئة", "مبارك", "بارك الله فيك"),
    Exchange("بشارة", "نجحت في الامتحان", "مبارك! جهدُك لم يذهب سدى"),
    Exchange("بشارة", "حصلت على عمل جديد", "مبارك، وفّقك الله فيه"),
    Exchange("بشارة", "رزقت بمولود", "مبارك، جعله الله من الصالحين"),
    # المجاملة والطلب والاستئذان والدعاء
    Exchange("مجاملة", "كلامك جميل", "شكراً لك، هذا من لطفك"),
    Exchange("مجاملة", "أنت لطيف", "وأنت ألطف"),
    Exchange("طلب", "هل يمكنك مساعدتي", "تفضّل، بماذا أساعدك؟"),
    Exchange("طلب", "من فضلك", "تفضّل"),
    Exchange("استئذان", "عن إذنك", "تفضّل"),
    Exchange("استئذان", "هل تسمح لي", "تفضّل"),
    Exchange("دعاء", "الحمد لله على السلامة", "سلّمك الله"),
    Exchange("دعاء", "شفاك الله", "آمين، شكراً لك"),
    Exchange("تمنٍّ", "بالتوفيق", "شكراً، ولك مثله"),
    Exchange("تمنٍّ", "نهارك سعيد", "ونهارك أسعد"),
    Exchange("ترحيب", "تفضل", "شكراً لك"),
)

#: ما يزيد على الفاتحة من كلماتٍ ولا تزال هي: «شكراً على المساعدة» شكر
EXTRA_MAX = 3

#: كم مرّةً يُسمَع زوجٌ في الحوارات قبل أن يُستعمَل — مرّةٌ واحدة كلامٌ عابر لا عُرف
LEARNED_MIN = 2

#: وزنُ ردِّ الأساس في المفاضلة: يغلبه ردٌّ متعلَّم إن سُمع أكثر من هذا
BUILTIN_WEIGHT = 3

#: فاتحةٌ أو ردٌّ أطولُ من هذا (كلمات) حديثٌ لا عُرفٌ اجتماعي — لا يُتعلَّم زوجاً
LEARN_MAX_WORDS = 8

#: سقفُ الأزواج المتعلَّمة المحفوظة: ينسى الأقلَّ سماعاً إذا امتلأ
LEARNED_CAP = 2000

#: أدواتُ الاستفهام بعد التطبيع: زائدةٌ منها تجعل الجملة سؤالاً لا فاتحةً اجتماعية
QUESTION_WORDS = frozenset(
    normalize_arabic(w)
    for w in ("ما", "ماذا", "من", "مين", "شو", "أين", "وين", "متى", "كيف", "لماذا", "ليش", "كم", "هل", "أي")
)

_WORD = re.compile(r"[\w{}]+", re.UNICODE)


def _pairs(text: str) -> list[tuple[str, str]]:
    """(الكلمة مطبَّعة، وكما كُتبت) بلا النداء واسمِ المنادى («يا زبير»)."""
    out: list[tuple[str, str]] = []
    skip = False
    for w in _WORD.findall(text):
        key = w if w == SLOT else normalize_arabic(w)
        if not key:
            continue
        if skip:
            skip = False
            continue
        if key == "يا":
            skip = True
            continue
        out.append((key, w))
    return out


def words(text: str) -> list[str]:
    """كلماتُ الجملة مطبَّعةً، بلا النداء واسمِ المنادى («يا زبير»)."""
    return [key for key, _ in _pairs(text)]


@dataclass(frozen=True, slots=True)
class SocialMatch:
    act: str
    #: الردُّ جاهزاً للقول (والاسمُ في خانته إن كان)
    reply: str
    #: نسبةُ ما غطّته الفاتحةُ من الجملة: ١ = الجملة هي الفاتحة بعينها
    coverage: float
    #: الاسمُ الذي في خانة الفاتحة، إن كانت فاتحةَ تعارف
    name: str | None = None
    #: أمتعلَّمٌ ردُّه من حوارات، لا من الأساس؟
    learned: bool = False


class Conversation:
    """أزواجُ التخاطب: ما في الأساس، وما تعلّمه من حواراتٍ بشرية."""

    __slots__ = ("_learned",)

    def __init__(self) -> None:
        #: فاتحةٌ مطبَّعة ← {ردّ: كم مرّةً سُمع}
        self._learned: dict[str, dict[str, int]] = {}

    # ————— المطابقة —————

    def _candidates(self) -> Iterable[tuple[str, str, str, int, bool]]:
        """(الفعل، الفاتحة، الرد، الوزن، متعلَّم؟) لكل زوجٍ صالحٍ للاستعمال."""
        for ex in DIALOGUES:
            yield ex.act, ex.opener, ex.reply, BUILTIN_WEIGHT, False
        for opener, replies in self._learned.items():
            for reply, count in replies.items():
                if count >= LEARNED_MIN:
                    yield "متعلَّم", opener, reply, count, True

    def match(self, text: str) -> SocialMatch | None:
        """الفاتحةُ الاجتماعية التي في هذه الجملة وردُّها، أو None."""
        pairs = _pairs(text)
        said = [key for key, _ in pairs]
        if not said:
            return None
        surface = [shown for _, shown in pairs]
        best: tuple[float, int, int, SocialMatch] | None = None
        for act, opener, reply, weight, learned in self._candidates():
            found = self._fit(said, words(opener))
            if found is None:
                continue
            coverage, slot = found
            # والاسمُ يُقال كما كتبه صاحبُه («أحمد») لا بصورته المطبَّعة («احمد»)
            name = surface[slot] if slot is not None else None
            spoken = reply.replace(SLOT, name) if name else reply
            key = (coverage, len(words(opener)), weight)
            if best is None or key > best[:3]:
                best = (*key, SocialMatch(act, spoken, coverage, name, learned))
        return best[3] if best is not None else None

    @staticmethod
    def _fit(said: list[str], opener: list[str]) -> tuple[float, int | None] | None:
        """(التغطية، موضعُ كلمة الخانة إن كانت) أو None إن لم تكن هذه الفاتحة."""
        if not opener:
            return None
        if SLOT in opener:
            # «اسمي أحمد»: الفاتحةُ بعينها وكلمةٌ واحدة في الخانة، لا أكثر
            if len(said) != len(opener):
                return None
            slot = None
            for index, (got, want) in enumerate(zip(said, opener, strict=True)):
                if want == SLOT:
                    slot = index
                elif got != want:
                    return None
            return 1.0, slot
        if not all(w in said for w in opener):
            return None
        extra = [w for w in said if w not in opener]
        if len(extra) > EXTRA_MAX or any(w in QUESTION_WORDS for w in extra):
            return None
        return len(opener) / len(said), None

    # ————— التعلّم —————

    def learn_dialogue(self, turns: Sequence[str]) -> int:
        """يتعلّم من حوارٍ بين اثنين: كلُّ دورٍ قصيرٍ ودورُ من يليه زوجٌ يُعَدّ. يعيد عدد الأزواج."""
        clean = [t.strip() for t in turns if isinstance(t, str) and t.strip()]
        learned = 0
        for opener, reply in pairwise(clean):
            said = words(opener)
            if not said or len(said) > LEARN_MAX_WORDS or len(words(reply)) > LEARN_MAX_WORDS:
                continue
            key = " ".join(said)
            replies = self._learned.setdefault(key, {})
            replies[reply] = replies.get(reply, 0) + 1
            learned += 1
        self._trim()
        return learned

    def _trim(self) -> None:
        total = sum(len(r) for r in self._learned.values())
        if total <= LEARNED_CAP:
            return
        rows = sorted(
            ((count, opener, reply) for opener, replies in self._learned.items() for reply, count in replies.items()),
        )
        for _, opener, reply in rows[: total - LEARNED_CAP]:
            self._learned[opener].pop(reply, None)
            if not self._learned[opener]:
                del self._learned[opener]

    @property
    def learned_pairs(self) -> int:
        return sum(1 for replies in self._learned.values() for count in replies.values() if count >= LEARNED_MIN)

    def save(self) -> dict[str, Any]:
        return {"learned": {k: dict(v) for k, v in self._learned.items()}}

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return
        learned = state.get("learned")
        if not isinstance(learned, dict):
            return
        out: dict[str, dict[str, int]] = {}
        for opener, replies in learned.items():
            if not isinstance(opener, str) or not isinstance(replies, dict):
                continue
            kept = {
                str(r): int(c)
                for r, c in replies.items()
                if isinstance(r, str) and isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0
            }
            if kept:
                out[opener] = kept
        self._learned = out
