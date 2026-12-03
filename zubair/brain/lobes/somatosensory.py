"""————— القشرة الحسية الجسدية (الفص الجُداري الأمامي) —————

الخطوة الرابعة من الإدراك في مسارها الجسدي: تترجم **الحرارة والضغط والألم**.

وجوال زبير يملك من ذلك ثلاثة: اللمس على الشاشة، وحركة الجهاز، وضوء المحيط. ولا
يملك حرارةً ولا ألماً حقيقيين — فالألم هنا معنى لا إحساس: الهزّ العنيف يُوسَم
سلباً كما يُوسَم الألم، والمسح اللطيف يُوسَم إيجاباً كما تُوسَم الملامسة الحنون.
وهذا ليس تلفيقاً: اللوزة في الدماغ تسم ما يصلها من الحسّ الجسدي بالقيمة
العاطفية، وهذا بالضبط ما نصله بها.

ولماذا يهمّ هذا الفص في طفل يتعلّم بالكتابة: لأن اللمس أول ما يعرفه الوليد قبل
أن يرى بوضوح وقبل أن يفهم كلمة. وهو أول ما يخلق التعلّق: طفل يُلمَس برفق يتعلّق،
وجهاز يُهَزّ يتعلّم النفور.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from ..core.compat import pick
from ..core.senses import SENSE_DIMS, BodySignal
from ..core.tensor import Vec, clamp, vec

#: طول الوصف الجسدي بترتيب معلن ثابت:
#:   [0..7]  إشارة الجسد الخام
#:   [8]     نوع الملامسة: نقرة أم ضغط طويل
#:   [9]     الحركة المُهدّأة زمنياً — لا اللحظية
#:   [10]    الاهتزاز: تبدّل الحركة سريعاً — هذا هو الهزّ
#:   [11]    الظلمة: كفّ اليد على الكاميرا أو غرفة مطفأة
BODY_FEATURES = SENSE_DIMS.body + 4

#: فوق هذا الحدّ تكون الحركة هزّاً لا حملاً. مقدَّر على تسارع الجاذبية.
SHAKE = 0.55

#: لمسة أطول من هذا ضغطٌ لا نقرة.
PRESS_MS_RATIO = 0.35

type TouchKind = Literal["لا لمس", "نقرة", "ضغط", "مسح"]


@dataclass(slots=True)
class SomaticPercept:
    features: Vec
    kind: TouchKind
    #: شدّة ما يحدث للجسد: صفر سكون، وواحد هزّ عنيف
    intensity: float
    #: قيمة عاطفية فطرية للإحساس، تذهب إلى اللوزة كما يذهب الألم واللذّة.
    #: موجب للملامسة اللطيفة، سالب للهزّ العنيف، صفر للسكون.
    innate_valence: float
    salience: float


class SomatosensoryState(TypedDict):
    touches: int
    shakes: int
    smoothed_motion: float


class Somatosensory:
    name = "somatosensory"
    ar = "القشرة الحسية الجسدية"
    role = "يحسّ لمسك على الشاشة وحركة جهازه وضوء مكانه — والهزّ عنده أذى"

    __slots__ = ("_last_touch", "_previous_motion", "_shakes", "_smoothed_motion", "_touches")

    def __init__(self) -> None:
        self._smoothed_motion = 0.0
        self._previous_motion = 0.0
        self._last_touch: tuple[float, float] | None = None
        self._touches = 0
        self._shakes = 0

    def feel(self, body: BodySignal) -> SomaticPercept:
        features = vec(BODY_FEATURES)
        n = min(SENSE_DIMS.body, body.values.size)
        features[:n] = body.values[:n]

        base = SENSE_DIMS.body
        duration = float(body.values[3]) if body.values.size > 3 else 0.0
        force = float(body.values[2]) if body.values.size > 2 else 0.0

        # نوع الملامسة يُفرَّق بالمدّة والانتقال لا بالضغط وحده: الشاشات لا
        # تُخبر بالضغط الحقيقي في أكثر الأجهزة، فتكون المدّة والحركة هما ما نملكه.
        kind: TouchKind = "لا لمس"
        if body.touched:
            x = float(body.values[0]) if body.values.size > 0 else 0.0
            y = float(body.values[1]) if body.values.size > 1 else 0.0
            moved = (
                math.hypot(x - self._last_touch[0], y - self._last_touch[1])
                if self._last_touch is not None
                else 0.0
            )
            kind = "مسح" if moved > 0.06 else ("ضغط" if duration > PRESS_MS_RATIO else "نقرة")
            self._last_touch = (x, y)
            self._touches += 1
        else:
            self._last_touch = None

        features[base] = 1 if kind == "ضغط" else (0.5 if kind == "مسح" else 0)

        # تهدئة الحركة زمنياً: القراءة اللحظية من مقياس التسارع مليئة بالضجيج،
        # ويدٌ ثابتة تُعطي قيماً متذبذبة. المتوسط المتحرّك يفرّق الحمل من الهزّ.
        self._smoothed_motion = self._smoothed_motion * 0.7 + body.motion * 0.3
        features[base + 1] = clamp(self._smoothed_motion, 0, 1)

        # الاهتزاز: تبدّل الحركة نفسها. جهاز يُحمل تتغيّر حركته ببطء، والمهزوز بسرعة
        jerk = clamp(abs(body.motion - self._previous_motion) * 3, 0, 1)
        self._previous_motion = body.motion
        features[base + 2] = jerk

        light = float(body.values[7]) if body.values.size > 7 else 0.5
        features[base + 3] = clamp(1 - light * 2, 0, 1)

        shaking = self._smoothed_motion > SHAKE or jerk > 0.6
        if shaking:
            self._shakes += 1

        # القيمة الفطرية: هذه هي «الألم واللذّة» في حدود ما يملكه الجهاز.
        # المسح اللطيف موجب، والنقرة محايدة قليلة الإيجاب، والهزّ سالب بقدره.
        # والوسم فطري لا متعلَّم: الوليد ينفر من الهزّ قبل أن يتعلّم شيئاً.
        innate = 0.0
        if kind == "مسح":
            innate = 0.5
        elif kind == "ضغط":
            innate = 0.2
        elif kind == "نقرة":
            innate = 0.15
        if shaking:
            innate -= clamp(self._smoothed_motion + jerk, 0, 1)

        intensity = clamp(max(self._smoothed_motion, force, 0.3 if body.touched else 0), 0, 1)

        return SomaticPercept(
            features=features,
            kind=kind,
            intensity=intensity,
            innate_valence=clamp(innate, -1, 1),
            # اللمس بارز دائماً: لا يُلمَس الطفل فيتجاهل. والحركة تبرز بقدرها
            salience=clamp(
                (0.7 if body.touched else 0) + self._smoothed_motion * 0.6 + jerk * 0.5, 0, 1
            ),
        )

    @property
    def touch_count(self) -> int:
        return self._touches

    @property
    def shake_count(self) -> int:
        return self._shakes

    def save(self) -> SomatosensoryState:
        return {
            "touches": self._touches,
            "shakes": self._shakes,
            "smoothed_motion": self._smoothed_motion,
        }

    def load(self, state: SomatosensoryState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            touches = state.get("touches")
            if isinstance(touches, (int, float)) and math.isfinite(touches):
                self._touches = max(0, int(touches))
            shakes = state.get("shakes")
            if isinstance(shakes, (int, float)) and math.isfinite(shakes):
                self._shakes = max(0, int(shakes))
            motion = pick(state, "smoothed_motion")
            if isinstance(motion, (int, float)) and math.isfinite(motion):
                self._smoothed_motion = clamp(float(motion), 0, 1)
        except Exception:
            # حسٌّ يبدأ من سكون: لا معرفة تُفقَد
            return
