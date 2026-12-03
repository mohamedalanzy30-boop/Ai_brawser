"""————— اختيارُ الصيغة سياسةٌ تتعلّم: يتعلّم أيَّ صيغةٍ تُرضي من يكلّمه (2026-09-24) —————

تحت «تعلّمُ الآلة أوّلاً». كانت بروكا تختار بين صيغ الجواب الواحد اختياراً عشوائياً متساوياً (`Broca._pick`): «لأنها
حيوان» أو «لأن القطة حيوان»، «بظنّي …» أو «أظنّ أنّ …». وصارت **سياسةً لوغاريتمية-خطّية** لكل سياق (الأسلوب|الطلب):
درجةُ كلِّ صيغةٍ `w·φ(الصيغة)`، والاختيارُ softmax عليها — وتتعلّم **بـREINFORCE من حكم محدِّثه**:
`w ← w + α·r·(φ(ما قيل) − 𝔼_π[φ])`.

 * **تولد كما كانت حرفاً بحرف**: أوزانٌ صفرية ← اختيارٌ بـ`rng.int` نفسِه، فالامتحانُ على البذرة نفسها لا يتغيّر.
 * **المدحُ** يرفع ما قيل (`PRAISE_REWARD`)، و**التصحيحُ** يخفضه قليلاً (`CORRECT_REWARD`): التصحيحُ في الأغلب عن المضمون
   لا عن الصيغة، لكنه يقع على الصيغ كلِّها بالتساوي في المتوسّط (اختيرت عشوائياً) فلا يُحيّز — وإنما يُصغَّر لأنه ضجيج.
 * **خصائصُ الصيغة** (`FEATURES`) عامّةٌ لا تخصّ قالباً: طولُها، وظنٌّ فيها أم توكيد، ووصلٌ بفاصلة، وسؤال، وموضعُها بين
   أخواتها — فما تعلّمه في جواب السبب («القصيرة تُرضي») يبقى في سياقه، وسياقاتٌ لا حصر لها لا تتشارك وزناً.

بايثون خالص فوق numpy: يعمل على أندرويد كما هو.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from .tensor import Rng, checked_vec, pack_vec

FEATURES: tuple[str, ...] = ("قصيرة", "طويلة", "ظنّ", "توكيد", "وصل", "سؤال", "أولى", "ثانية", "ثالثة", "ما بعدها")
_HEDGES = ("أتوقّع", "أتوقع", "بظنّي", "بظني", "أظنّ", "أظن", "ربما", "يمكن")
_EMPHASES = ("أكيد", "حتماً", "بالتأكيد", "طبعاً")

#: حرارةُ الاختيار حين تعلّم شيئاً: فرقُ درجةٍ واحدٍ يجعل الأرجحَ نحو ضعفَي أخته
TEMPERATURE = 0.5
LEARNING_RATE = 0.3
PRAISE_REWARD = 1.0
CORRECT_REWARD = -0.3
#: سقفُ الوزن: لا تصير صيغةٌ قدَراً لا يُقال غيرُها
WEIGHT_CAP = 3.0
#: كم سياقاً يُتذكَّر
CONTEXTS_KEPT = 512


def features(option: str, index: int) -> np.ndarray:
    words = len(option.split())
    return np.array(
        [
            1.0 if words <= 4 else 0.0,
            1.0 if words >= 8 else 0.0,
            1.0 if any(h in option for h in _HEDGES) else 0.0,
            1.0 if any(e in option for e in _EMPHASES) else 0.0,
            1.0 if "،" in option or "," in option else 0.0,
            1.0 if option.rstrip().endswith(("؟", "?")) else 0.0,
            1.0 if index == 0 else 0.0,
            1.0 if index == 1 else 0.0,
            1.0 if index == 2 else 0.0,
            1.0 if index >= 3 else 0.0,
        ],
        dtype=np.float64,
    )


@dataclass(frozen=True, slots=True)
class PhraseChoice:
    """ما اختاره: في أيّ سياق، ومن أيّ صيغ، وأيَّها — لتتعلّم السياسةُ من الحكم عليه."""

    context: str
    feats: tuple[tuple[float, ...], ...]
    probs: tuple[float, ...]
    chosen: int


class Phrasing:
    __slots__ = ("_weights", "last", "lessons")

    def __init__(self) -> None:
        self._weights: dict[str, np.ndarray] = {}
        #: آخرُ اختيارٍ في الكلام الأخير — يُحمَل إلى حكم محدِّثه عليه
        self.last: PhraseChoice | None = None
        self.lessons = 0

    def pick(self, context: str, options: Sequence[str], rng: Rng) -> str:
        if not options:
            return ""
        weights = self._weights.get(context)
        feats = np.stack([features(o, i) for i, o in enumerate(options)])
        if weights is None or not np.any(weights):
            # وُلدت هكذا: اختيارٌ متساوٍ بالمولّد نفسه كما كان — فلا يتغيّر كلامُه ما لم يتعلّم
            chosen = rng.int(len(options))
            probs = np.full(len(options), 1 / len(options))
        else:
            scores = feats @ weights / TEMPERATURE
            scores -= scores.max()
            probs = np.exp(scores)
            probs /= probs.sum()
            mark, chosen = rng.next(), len(options) - 1
            for i, p in enumerate(probs):
                mark -= p
                if mark < 0:
                    chosen = i
                    break
        self.last = PhraseChoice(
            context,
            tuple(tuple(float(v) for v in row) for row in feats),
            tuple(float(p) for p in probs),
            int(chosen),
        )
        return options[chosen]

    def learn(self, choice: PhraseChoice, reward: float) -> None:
        """REINFORCE: ما قيل ناقصاً ما يُتوقَّع قولُه، مضروباً في الحكم."""
        if not math.isfinite(reward) or not choice.feats or len(choice.feats) < 2:
            return  # صيغةٌ واحدة لا اختيارَ فيها فلا شيءَ يُتعلَّم
        feats = np.asarray(choice.feats, dtype=np.float64)
        probs = np.asarray(choice.probs, dtype=np.float64)
        grad = feats[choice.chosen] - probs @ feats
        weights = self._weights.get(choice.context)
        if weights is None:
            if len(self._weights) >= CONTEXTS_KEPT:
                self._weights.pop(next(iter(self._weights)))
            weights = np.zeros(len(FEATURES), dtype=np.float64)
        self._weights[choice.context] = np.clip(weights + LEARNING_RATE * reward * grad, -WEIGHT_CAP, WEIGHT_CAP)
        self.lessons += 1

    def contexts(self) -> tuple[str, ...]:
        """السياقاتُ التي تعلّمت فيها أوزاناً، أقدمُها أوّلاً — ما يُسأل عنه `preference`."""
        return tuple(self._weights)

    def preference(self, context: str) -> dict[str, float]:
        weights = self._weights.get(context)
        return {} if weights is None else {name: float(w) for name, w in zip(FEATURES, weights, strict=True)}

    def save(self) -> dict[str, Any]:
        return {"weights": {k: pack_vec(v) for k, v in self._weights.items()}, "lessons": self.lessons}

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return
        weights = state.get("weights")
        if isinstance(weights, dict):
            loaded: dict[str, np.ndarray] = {}
            for context, packed in list(weights.items())[-CONTEXTS_KEPT:]:
                row = checked_vec(packed, len(FEATURES))
                if isinstance(context, str) and row is not None:
                    loaded[context] = np.clip(row.astype(np.float64), -WEIGHT_CAP, WEIGHT_CAP)
            self._weights = loaded
        lessons = state.get("lessons")
        if isinstance(lessons, int) and not isinstance(lessons, bool) and lessons >= 0:
            self.lessons = lessons
