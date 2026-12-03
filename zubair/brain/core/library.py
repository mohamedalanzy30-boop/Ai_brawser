"""————— مكتبته: ما قرأه يبقى عنده —————

الحقيقةُ المحفوظة ثلاثُ كلمات: «شمس ← نجم». وهي أنفعُ ما في المقالة لأنها ما
دخل معرفتَه فعلاً — يُسأل عنه فيجيب. لكنّها ليست **المقالة**. والأب حين يقول
«احفظ ليسترجع» يريد الاثنين: أن يعرف، وأن يبقى عنده ما قرأ منه.

وهذه المكتبة هي الثاني. وفيها ثلاث فوائد، أولاها هي التي بُنيت لها:

 ١) **يقرأ بلا شبكة.** الجوال في السيارة والمصعد ومدرسةٍ لا واي فاي فيها. وما
    جُلب مرّةً لا يُجلَب ثانيةً: يُسأل عن «الشمس» فيخرجها من مكتبته ويقول من
    أين. وبلا هذه المكتبة يكون جوابُه «تعذّر الوصول» — وهو يملك النصّ.

 ٢) **يُراجَع ما لم يُجَز.** الأب يشطب اليوم حقيقةً ثم يبدو له أنها صحيحة، فلا
    يعيد الجلب: يفتح المقالة من مكتبته ويُجيزها.

 ٣) **يُعرَف ما قرأ.** جدولٌ يقول: هذه المواضيع، ومن أين، ومتى، وكم أُجيز منها.

وحدُّها مقصود. الدماغُ كلُّه ملفٌّ واحد على جوال، فلا تُترك مكتبةٌ تنمو بلا سقف:
أربعون مقالة، وثلاثةُ آلاف حرفٍ للواحدة — نحو مئةٍ وعشرين ألف حرف في أسوأ حال.
وما زاد يُنسى الأقدمُ منه، كما يُنسى في `Hippocampus` الأضعف.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from .text import normalize_arabic

#: كم مقالةً تُحفَظ قبل أن يُنسى أقدمُها
CAPACITY = 40

#: وكم حرفاً من الواحدة. ملخّصُ ويكيبيديا دونه في الغالب، وهذا سقفُ الشاذّ.
MAX_TEXT_CHARS = 3000

# ————— رفُّ الانتظار (2026-10-16، المرحلة ٤ من `docs/mechanisms-phase0.md`) —————
#
# طلبُ صاحب المشروع: «ما يُقرأ من ويكيبيديا يبقى في المكتبة حتى يصادفه في حوار أو يُسأل عنه، فعندها فقط يُوحَّد. أولويةُ التعلّم:
# المستخدم ثم ما صودف في الحوار ثم القراءةُ الذاتية». وقِيس قبله أن ٩٣٪ من معرفته مقروءٌ لم يمرّ عليه حديث (٨٧١٨ من ٩٤٠٤، و٥٠٠٦
# منها «X مدينة») — فكان يدخل التعميمَ والاستقراءَ والجوعَ كأنه عرفه. فما يقرؤه وحده (الرعي، الزحف، المنهج، حزمة ويكيبيديا)
# **ينتظر هنا** حقائقَ لا مقالات، ويُوحَّد في الجُداري حين يذكر الأبُ موضوعَه (`Zubair._promote_staged`). وما رآه الأبُ فأجازه، أو وجده
# لسؤالٍ في الحوار، يدخل الجُداريَّ مباشرةً كما كان.

#: كم حقيقةً تنتظر قبل أن يُنسى أقدمُ موضوعٍ منها. عشرون ألفاً: حزمةُ ويكيبيديا كلُّها (٨٤٨٦) ومثلُها، في نحو ٢ ميغابايت
STAGED_CAP = 20_000


@dataclass(slots=True, frozen=True)
class StagedFact:
    """حقيقةٌ قرأها وحده وتنتظر أن يصادفها في حوار — بمفتاح الجُداري لموضوعها."""

    subject: str
    object: str
    relation: str
    #: تسميةُ المصدر كما تُعرَض («ويكيبيديا: قط») — به يُنسَب إليه ما يُصحَّح بعد توحيدها
    source: str
    #: من شهد عليها حين قُرئت (`Credibility.corroborated`)
    witnesses: tuple[str, ...]
    at: float


class StoredArticle(TypedDict):
    topic: str
    title: str
    source: str
    text: str
    facts: int
    at: float


class LibraryState(TypedDict):
    articles: list[StoredArticle]
    #: رفُّ الانتظار: [موضوع، محمول، علاقة، مصدر، [شهود]، وقت] — اختياريّ: دماغٌ قديم بلاه
    staged: NotRequired[list[list[Any]]]


@dataclass(slots=True)
class Article:
    """مقالةٌ قرأها وأذِن الأب بحفظها."""

    #: ما كتبه الأب في خانة البحث — وبه يسترجعها إذ هو ما يتذكّره
    topic: str
    #: وما سمّتها الموسوعة — قد يخالفه: «القطة» ← «قط»
    title: str
    #: تسمية المصدر كما تُعرَض: «ويكيبيديا: قط»
    source: str
    text: str
    #: كم حقيقةً أجازها الأب منها — صفرٌ جوابٌ صحيح
    facts: int
    #: متى قُرئت، بالمللي ثانية من مبدأ الحقبة
    at: float


def key_of(topic: str) -> str:
    """مفتاحُ الاسترجاع: صورةٌ منمَّطة بلا «ال» — «القطة» و«قط» يلتقيان.

    و«ال» تُنزَع من **كل** كلمةٍ في العبارة لا أولاها وحدها: «الذكاء الاصطناعي»
    و«ذكاء اصطناعي» مفهومٌ واحد، وعنوانُ ويكيبيديا نكرةٌ غالباً على كلمتيه معاً
    بخلاف ما يكتبه الأب. قِيس فعلاً: بلا هذا أخفق البحث في «ذكاء اصطناعي» حين
    كُتب بأداتي تعريف، رغم أنّ المقالة موجودة بعنوانها النكرة.
    """
    words = normalize_arabic(topic).strip().split()
    stripped = [w[2:] if w.startswith("ال") and len(w) > 3 else w for w in words]
    return " ".join(stripped)


class Library:
    """ما قرأه زبير وأُذن له بحفظه، الأحدثُ أوّلاً."""

    __slots__ = ("_articles", "_capacity", "_staged", "_staged_count", "_staging_known")

    def __init__(self, capacity: int = CAPACITY) -> None:
        self._capacity = max(1, capacity)
        # الأحدثُ أوّلاً: هو ما يُعرَض، وهو ما يُبحَث فيه أوّلاً
        self._articles: list[Article] = []
        #: مفتاحُ الموضوع ← ما ينتظر عنه، بترتيب الدخول (الأقدمُ يُنسى أوّلاً)
        self._staged: dict[str, list[StagedFact]] = {}
        self._staged_count = 0
        #: أعُرف الرفّ في هذه الحال؟ لا في دماغٍ حُفظ قبله — فيُرحَّل مقروؤه مرّةً (`Zubair._stage_unencountered_reading`)
        self._staging_known = True

    # ————— رفُّ الانتظار —————

    @property
    def staged_count(self) -> int:
        return self._staged_count

    @property
    def staging_known(self) -> bool:
        return self._staging_known

    def mark_staging_known(self) -> None:
        self._staging_known = True

    def stage(self, fact: StagedFact) -> None:
        """يضع حقيقةً على رفّ الانتظار، ويُبدل بها ما كان بالموضوع والعلاقة نفسيهما."""
        if not fact.subject or not fact.object:
            return
        waiting = self._staged.pop(fact.subject, [])
        self._staged_count -= len(waiting)
        waiting = [w for w in waiting if w.relation != fact.relation] + [fact]
        self._staged[fact.subject] = waiting
        self._staged_count += len(waiting)
        while self._staged_count > STAGED_CAP and self._staged:
            oldest = next(iter(self._staged))
            self._staged_count -= len(self._staged.pop(oldest))

    def staged_for(self, subject: str) -> tuple[StagedFact, ...]:
        return tuple(self._staged.get(subject, ()))

    def staged_keys(self) -> set[tuple[str, str]]:
        """(الموضوع، العلاقة) لكلّ ما ينتظر — به يُعرَف ما قرأه في جولة تعلّمٍ وحده فصار خبراً يشاركه."""
        return {(fact.subject, fact.relation) for waiting in self._staged.values() for fact in waiting}

    def take_staged(self, subject: str) -> list[StagedFact]:
        """ما ينتظر عن هذا الموضوع، ويُرفع عن الرفّ — يُنادى حين يصادفه في حوار."""
        taken = self._staged.pop(subject, [])
        self._staged_count -= len(taken)
        return taken

    @property
    def count(self) -> int:
        return len(self._articles)

    @property
    def articles(self) -> tuple[Article, ...]:
        return tuple(self._articles)

    def remember(self, article: Article) -> None:
        """يحفظ مقالةً، ويُبدل بها ما كان عن الموضوع نفسه بدل أن يُكرّره."""
        text = article.text[:MAX_TEXT_CHARS]
        kept = Article(
            topic=article.topic.strip(),
            title=article.title.strip(),
            source=article.source.strip(),
            text=text,
            facts=max(0, int(article.facts)),
            at=float(article.at),
        )
        if not kept.topic or not kept.text:
            return
        keys = {key_of(kept.topic), key_of(kept.title)} - {""}
        self._articles = [a for a in self._articles if not (keys & self._keys(a))]
        self._articles.insert(0, kept)
        # وما زاد يُنسى أقدمُه — والجوال هو الذي يفرض هذا لا التصميم
        del self._articles[self._capacity :]

    def recall(self, topic: str, *, loose: bool = True) -> Article | None:
        """أقربُ ما قرأ إلى هذا الموضوع، أو None إن لم يقرأ فيه شيئاً.

        ويُلتمَس بالمطابقة أوّلاً ثم بالاحتواء: أبٌ قرأ «المجموعة الشمسية» ثم
        سأل عن «المجموعة الشمسية للأطفال» يجد ما قرأ، ولا يُترك بلا شيء.

        و`loose=False` يقطع الاحتواء ويُبقي المطابقة وحدها — وهو لمن يسأل
        المكتبة بلا أن يطلبها الأب. فـ«قطار» تحتوي «قط»، فلو بحث زبير عن قطارٍ
        وفي مكتبته مقالةُ القطّ لخرج له تعريفُ الهرّ عن القطار. والأب حين يفتح
        مقالةً بيده يرى ما فُتح فيصحّح، وزبير حين يبحث وحده لا يرى.
        """
        key = key_of(topic)
        if not key:
            return None
        for article in self._articles:
            if key in self._keys(article):
                return article
        if not loose:
            return None
        for article in self._articles:
            if any(key in stored or stored in key for stored in self._keys(article)):
                return article
        return None

    def forget(self, topic: str) -> bool:
        key = key_of(topic)
        before = len(self._articles)
        self._articles = [a for a in self._articles if key not in self._keys(a)]
        return len(self._articles) != before

    @staticmethod
    def _keys(article: Article) -> set[str]:
        return {key_of(article.topic), key_of(article.title)} - {""}

    # ————— الحفظ والاستعادة —————

    def save(self) -> LibraryState:
        return {
            "articles": [
                {
                    "topic": a.topic,
                    "title": a.title,
                    "source": a.source,
                    "text": a.text,
                    "facts": a.facts,
                    "at": a.at,
                }
                for a in self._articles
            ],
            "staged": [
                [f.subject, f.object, f.relation, f.source, list(f.witnesses), f.at]
                for waiting in self._staged.values()
                for f in waiting
            ],
        }

    def _load_staged(self, raw: Any) -> None:
        self._staged, self._staged_count = {}, 0
        for item in raw if isinstance(raw, list) else ():
            if not (isinstance(item, list) and len(item) == 6 and all(isinstance(x, str) for x in item[:4])):
                continue
            witnesses = tuple(w for w in item[4] if isinstance(w, str)) if isinstance(item[4], list) else ()
            at = float(item[5]) if isinstance(item[5], (int, float)) and math.isfinite(item[5]) else 0.0
            self.stage(StagedFact(item[0], item[1], item[2], item[3], witnesses, at))

    def load(self, state: LibraryState | Any) -> None:
        """يستعيد المكتبة، ويُبقي الحاضرةَ إن كانت الحالُ لا تُقرأ.

        ودماغٌ محفوظ قبل هذه المكتبة ليس فيه مفتاحُها أصلاً — فيصل None، وتبقى
        المكتبة فارغةً ولا يسقط شيء. وهذا هو عهدُ كلِّ فصٍّ في `_restore`.
        """
        if not isinstance(state, dict):
            return
        # ورفُّ الانتظار: دماغٌ حُفظ قبله بلا مفتاحه يُعلَّم ليُرحَّل مقروؤه مرّةً
        self._staging_known = "staged" in state
        self._load_staged(state.get("staged"))
        raw = state.get("articles")
        if not isinstance(raw, list):
            return
        restored: list[Article] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            topic = item.get("topic")
            text = item.get("text")
            if not isinstance(topic, str) or not isinstance(text, str) or not topic or not text:
                continue
            title = item.get("title")
            source = item.get("source")
            at = item.get("at")
            facts = item.get("facts")
            restored.append(
                Article(
                    topic=topic,
                    title=title if isinstance(title, str) else topic,
                    source=source if isinstance(source, str) else topic,
                    text=text[:MAX_TEXT_CHARS],
                    # و`NaN` يقبله `json` ويرمي به `int()`: عددٌ معطوبٌ واحد كان يُسقط الاستعادة كلَّها
                    facts=int(facts) if isinstance(facts, (int, float)) and math.isfinite(facts) else 0,
                    at=float(at) if isinstance(at, (int, float)) and math.isfinite(at) else 0.0,
                )
            )
        self._articles = restored[: self._capacity]


__all__ = ["CAPACITY", "MAX_TEXT_CHARS", "STAGED_CAP", "Article", "Library", "LibraryState", "StagedFact", "key_of"]
