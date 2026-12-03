"""————— القشرة تحت الصدغية: التعرّف على الأشياء —————

نهاية المسار البصري البطني («ما هذا؟»). القشرة البصرية تُخرج شكلاً ولوناً
وأبعاداً، وهذا الفص يجيب: **ما اسمه؟**

وهو موضع الوصل بين حاسّتين: ما تراه العين وما تقوله أنت. تُوجّه الكاميرا إلى
تفاحة وتكتب «هذه تفاحة»، فيُقرن الشكل بالاسم. وهذا هو أصل تعلّم الأسماء عند
الطفل: لا يُلقَّن الكلمات، بل يُشار له إلى الشيء ويُسمّى.

التعلّم بالنماذج لا بالانتشار الخلفي، وهذا قرار مقصود:

  • الطفل يتعلّم اسم الشيء من **عرضة واحدة**. شبكة تُدرَّب بالانتشار الخلفي
    تحتاج عشرات الأمثلة لكل صنف قبل أن تُصيب، وأبٌ لا يُري ابنه التفاحة خمسين
    مرة. أما النموذج فيُحفظ من المرة الأولى ويُصيب بعدها.
  • والنموذج يتحسّن بالتكرار: كل عرضة جديدة تُقرّب النموذج المحفوظ إلى ما رآه،
    فيصير وسطاً لكل ما رآه من ذلك الشيء — لا صورةً واحدةً بزاويتها.
  • ويُحفظ لكل اسم أكثر من نموذج: التفاحة من فوق والتفاحة من الجانب شكلان
    مختلفان، وحصرهما في نموذج واحد يُنتج وسطاً لا يشبه أيّاً منهما.

وعتبةٌ معلنة تمنعه من تسمية ما لا يعرف: من يسمّي كل ما يرى بأقرب اسم عنده يُعلّم
أباه أن يكذّبه.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, TypedDict

import numpy as np

from ..core.compat import pick
from ..core.tensor import Vec, clamp, cosine, normalized
from .visual_cortex import VISION_FEATURES

#: أقصى عدد نماذج لكل اسم: زوايا مختلفة للشيء نفسه.
VIEWS_PER_NAME = 4

#: أقصى عدد أسماء مرئية يحملها — حدٌّ يحمي حجم دماغه على الجوال.
MAX_NAMES = 200

#: أقلّ تشابه يُبيح أن يُسمّي ما يراه.
#:
#: الرقم عالٍ بقصد: الوصف البصري مُسوّى الطول، والتشابه الجيبي بين منظرين مختلفين
#: تماماً يبلغ ٠٫٥ بسهولة لأن كليهما «منظر» فيه حدود وألوان. فالعتبة يجب أن تكون
#: فوق شبه المناظر العام لا فوق الصفر.
RECOGNIZE_THRESHOLD = 0.82

#: وأقربُ اسم يجب أن يسبق الذي بعده بهذا الهامش، وإلا فالمنظر ملتبس بينهما.
RECOGNIZE_MARGIN = 0.03

#: نصيب ما رآه الآن في تحديث النموذج: ثلاثةُ أعشار تُحسّن بلا أن تُمحي.
REFINE_RATE = 0.3


@dataclass(slots=True)
class Prototype:
    #: وصف بصري مُسوّى الطول
    view: Vec
    #: كم مرة أُكِّد هذا النموذج: مقياس رسوخه
    hits: int
    last_seen_tick: int


@dataclass(slots=True)
class ObjectRecord:
    name: str
    prototypes: list[Prototype] = field(default_factory=list)
    #: كم مرة سُمّي هذا الشيء لزبير
    taught: int = 0
    #: كم مرة عرفه بعينه فأصاب
    recognized: int = 0
    #: كم مرة سمّاه فصحّح له أبوه
    corrected: int = 0


@dataclass(slots=True)
class Recognition:
    name: str
    #: التشابه مع أقرب نموذج
    similarity: float
    #: ثقته: التشابه معزّزاً برسوخ النموذج ومنقوصاً بتصحيحات أبيه
    confidence: float
    #: الاسم الثاني الأقرب — به يعرف أنه ملتبس
    runner_up: str | None


class InferotemporalState(TypedDict):
    objects: list[dict[str, Any]]


def _int_or(value: Any, fallback: int) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, int(value))
    return fallback


class Inferotemporal:
    name = "inferotemporal"
    ar = "القشرة تحت الصدغية"
    role = "يعرف الأشياء بعينه: تُريه شيئاً وتسمّيه له مرة، فيعرفه بعدها"

    __slots__ = ("_objects",)

    def __init__(self) -> None:
        self._objects: dict[str, ObjectRecord] = {}

    @property
    def known_count(self) -> int:
        return len(self._objects)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self._objects.keys())

    def teach(self, name: str, features: Vec, tick: int) -> None:
        """التسمية: هذا الذي أراه اسمه كذا.

        إن كان الاسم معروفاً ورأى منظراً قريباً من نموذج محفوظ، حُسِّن النموذج
        بدل أن يُضاف — فلا تتكرّر أربع نُسخ من الزاوية نفسها. وإن كان المنظر
        بعيداً عن كل نماذجه فهو زاوية جديدة تستحقّ نموذجاً خاصاً بها.
        """
        key = name.strip()
        if not key or features.size != VISION_FEATURES:
            return
        view = normalized(features)

        record = self._objects.get(key)
        if record is None:
            if len(self._objects) >= MAX_NAMES:
                self._forget_weakest()
            record = ObjectRecord(name=key)
            self._objects[key] = record
        record.taught += 1

        closest: Prototype | None = None
        closest_similarity = -math.inf
        for prototype in record.prototypes:
            similarity = cosine(view, prototype.view)
            if similarity > closest_similarity:
                closest_similarity = similarity
                closest = prototype

        # عتبة «الزاوية الجديدة» أدنى من عتبة التعرّف: منظرٌ يشبه النموذج بنسبة
        # ٠٫٧ هو الشيء نفسه من زاوية قريبة فيُحسّنه، وما دونها منظرٌ آخر لنفس
        # الشيء فيُحفَظ بنموذج ثانٍ.
        if closest is not None and closest_similarity > 0.7:
            closest.view[:] = closest.view * (1 - REFINE_RATE) + view * REFINE_RATE
            closest.view[:] = normalized(closest.view)
            closest.hits += 1
            closest.last_seen_tick = tick
            return

        if len(record.prototypes) >= VIEWS_PER_NAME:
            # نُسقط أقلّ النماذج رسوخاً: زاوية رآها مرة واحدة أهون من زاوية رآها عشراً
            record.prototypes.sort(key=lambda p: p.hits)
            record.prototypes.pop(0)
        record.prototypes.append(Prototype(view=view, hits=1, last_seen_tick=tick))

    def recognize(self, features: Vec) -> Recognition | None:
        """التعرّف: ما اسم هذا الذي أراه؟ وNone إن لم يبلغ يقينه العتبة."""
        if features.size != VISION_FEATURES or not self._objects:
            return None
        view = normalized(features)

        best: ObjectRecord | None = None
        best_similarity = -math.inf
        best_hits = 0
        second_name: str | None = None
        second_similarity = -math.inf

        for record in self._objects.values():
            similarity = -math.inf
            hits = 0
            for prototype in record.prototypes:
                score = cosine(view, prototype.view)
                if score > similarity:
                    similarity = score
                    hits = prototype.hits
            if similarity > best_similarity:
                second_similarity = best_similarity
                second_name = best.name if best is not None else None
                best_similarity = similarity
                best_hits = hits
                best = record
            elif similarity > second_similarity:
                second_similarity = similarity
                second_name = record.name

        if best is None or not math.isfinite(best_similarity) or best_similarity < RECOGNIZE_THRESHOLD:
            return None

        # الهامش يمنع التسمية الملتبسة: منظرٌ يشبه اسمين بنفس القدر ليس معروفاً
        # بل مشتبهاً، والصدق أن يقول «لا أعرف» لا أن يقترع بينهما.
        if second_similarity > -math.inf and best_similarity - second_similarity < RECOGNIZE_MARGIN:
            return None

        # الثقة ليست التشابه: نموذجٌ أُكِّد عشر مرات أوثق من نموذج رآه مرة، وشيءٌ
        # صُحّح فيه مراراً أقلّ ثقةً مهما تشابه المنظر.
        #
        # والأرضية مرتفعة (٠٫٦) بقصد، وقد صُحّحت بعد قياس: كانت ٠٫٤ فأعطت العرضة
        # الواحدة ثقةً ٠٫٤٠ رغم تشابهٍ ٠٫٩٩٨، فكان زبير يقول «ما بعرف» عن تفاحةٍ
        # يراها وسمّاها له أبوه قبل لحظة. والخطأ في التعليل لا في الرقم: الشكّ من
        # العرضة الواحدة شكٌّ في أن الاسم **يعمّم** على زوايا أخرى، لا في مطابقة
        # هذا المنظر بعينه — والطفل الذي سمع الاسم قبل لحظة واثقٌ بحقّ.
        grounding = clamp(0.6 + best_hits / 10, 0.6, 1)
        doubt = clamp(best.corrected / (best.taught + best.corrected + 1), 0, 0.5)
        confidence = clamp(best_similarity * grounding * (1 - doubt), 0, 1)

        return Recognition(
            name=best.name,
            similarity=best_similarity,
            confidence=confidence,
            runner_up=second_name,
        )

    def confirm(self, name: str, features: Vec, tick: int) -> None:
        """أصاب في تسميته: يُقوّى النموذج الذي أعطاه الجواب."""
        record = self._objects.get(name.strip())
        if record is None:
            return
        record.recognized += 1
        self.teach(name, features, tick)

    def correct(
        self, wrong_name: str, right_name: str | None, features: Vec, tick: int
    ) -> None:
        """أخطأ في تسميته: يُضعَف الخطأ ويُعلَّم الصواب.

        لا يُمحى النموذج الخاطئ من مرة واحدة — قد يكون أبوه هو من أخطأ في الفهم،
        أو المنظر كان ملتبساً حقاً. لكن الإصرار يُسقطه: هذا هو نفس منطق الحقائق
        في الفص الجُداري، وسببه واحد.
        """
        wrong = self._objects.get(wrong_name.strip())
        if wrong is not None:
            wrong.corrected += 1
            # نُبعد النموذج الأقرب عمّا رآه: تعلّمٌ سالب على مستوى النموذج
            closest: Prototype | None = None
            closest_similarity = -math.inf
            view = normalized(features)
            for prototype in wrong.prototypes:
                similarity = cosine(view, prototype.view)
                if similarity > closest_similarity:
                    closest_similarity = similarity
                    closest = prototype
            if closest is not None:
                n = min(closest.view.size, view.size)
                closest.view[:n] = closest.view[:n] - view[:n] * np.float32(0.15)
                closest.view[:] = normalized(closest.view)
            # نموذجٌ صُحّح أكثر مما أُكِّد لا يستحقّ البقاء: خير له أن يجهل الشيء
            if wrong.corrected > wrong.taught + wrong.recognized:
                self._objects.pop(wrong.name, None)

        if right_name and right_name.strip():
            self.teach(right_name, features, tick)

    def _forget_weakest(self) -> None:
        weakest: ObjectRecord | None = None
        weakest_score = math.inf
        for record in self._objects.values():
            hits = sum(p.hits for p in record.prototypes)
            score = hits + record.taught + record.recognized
            if score < weakest_score:
                weakest_score = score
                weakest = record
        if weakest is not None:
            self._objects.pop(weakest.name, None)

    def save(self) -> InferotemporalState:
        return {
            "objects": [
                {
                    "name": record.name,
                    "taught": record.taught,
                    "recognized": record.recognized,
                    "corrected": record.corrected,
                    "prototypes": [
                        {
                            "view": [float(x) for x in p.view],
                            "hits": p.hits,
                            "last_seen_tick": p.last_seen_tick,
                        }
                        for p in record.prototypes
                    ],
                }
                for record in self._objects.values()
            ]
        }

    def load(self, state: InferotemporalState | Any) -> None:
        try:
            if not isinstance(state, dict) or not isinstance(state.get("objects"), list):
                return
            restored: dict[str, ObjectRecord] = {}
            for entry in state["objects"]:
                if not isinstance(entry, dict):
                    continue
                name = entry.get("name")
                if not isinstance(name, str) or not name:
                    continue
                raw_protos = entry.get("prototypes")
                if not isinstance(raw_protos, list):
                    continue
                prototypes: list[Prototype] = []
                for p in raw_protos:
                    if not isinstance(p, dict):
                        continue
                    raw_view = p.get("view")
                    if not isinstance(raw_view, list) or len(raw_view) != VISION_FEATURES:
                        continue
                    view = np.array(
                        [
                            float(v) if isinstance(v, (int, float)) and math.isfinite(v) else 0.0
                            for v in raw_view
                        ],
                        dtype=np.float32,
                    )
                    prototypes.append(
                        Prototype(
                            view=view,
                            hits=_int_or(p.get("hits"), 1),
                            last_seen_tick=_int_or(pick(p, "last_seen_tick"), 0),
                        )
                    )
                if not prototypes:
                    continue
                restored[name] = ObjectRecord(
                    name=name,
                    prototypes=prototypes,
                    taught=_int_or(entry.get("taught"), 1),
                    recognized=_int_or(entry.get("recognized"), 0),
                    corrected=_int_or(entry.get("corrected"), 0),
                )
            self._objects = restored
        except Exception:
            # ذاكرة أشياء عطبة تُترك: يعود يتعلّم ما يرى من جديد
            return
