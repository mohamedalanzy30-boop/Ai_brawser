"""————— القشرة السمعية (الفص الصدغي العلوي) —————

الخطوة الرابعة من الإدراك في مسارها السمعي: تترجم إشارة القوقعة إلى **أصوات
ونبرات**.

وحدٌّ يجب أن يُقال أولاً بلا مواربة: هذه أذنٌ تسمع الصوت لا الكلام. تحويل صوتك
إلى حروف يحتاج نموذجاً مدرَّباً على آلاف الساعات من الكلام المسجَّل، ولا سبيل
إليه من الصفر بهذا الحجم. فزبير يسمع علوّ صوتك ونبرته وإيقاعه، ويميّز تصفيقك من
كلامك، ويعرف صوتك من صوت غيرك بنبرته — أما الحروف فتبقى بالكتابة.

وهذا ليس نقصاً مخفيّاً بل هو حال الوليد نفسه: يعرف صوت أمه من الأسبوع الأول، ولا
يفهم كلمة واحدة منه قبل أشهر.

ثلاث وظائف تُبنى هنا، وكلها موجودة في القشرة السمعية الحقيقية:
  • الخريطة التونوتوبية: تمثيل مرتّب بالتردّد — نطاقات القوقعة كما وصلت
  • كشف البدايات (onset): خلايا تستجيب لبَدء الصوت لا لاستمراره
  • تمييز النبرة: من تردّد الأساس، وبه يُعرف المتكلّم
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, NamedTuple, NotRequired, TypedDict

import numpy as np

from ..core.compat import pick
from ..core.senses import SENSE_DIMS, CochlearSignal
from ..core.tensor import Vec, clamp, vec

#: طول الوصف السمعي بترتيب معلن ثابت:
#:   [0..23]  طاقة نطاقات القوقعة (تونوتوبية)
#:   [24]     علوّ الصوت
#:   [25]     حدّة البداية: كم ارتفع الصوت عن اللحظة السابقة
#:   [26]     النبرة مُسوّاة (٦٥–٤٠٠ هرتز → صفر إلى واحد)، وصفرٌ لغير النغمي
#:   [27]     أهو نغمي أصلاً؟
#:   [28]     خشونة الطيف: توزّع الطاقة — الكلام خشِن والصفير أملس
#:   [29]     مركز الثقل الطيفي: أهو صوت حادّ أم غليظ
HEARING_FEATURES = SENSE_DIMS.cochlea + 6

#: أدنى علوّ يُعدّ صوتاً. تحته سكونٌ لا يستحقّ معالجة ولا يُدرَّب عليه شيء.
SILENCE = 0.04

#: كم مقطعاً نغمياً (١٢٨ ملّي ثانية لكلٍّ) يلزم قبل أن يُسمّى صوتٌ «مألوفاً» بكامله: نحو ١٥ ثانية كلام. **غيرُ مقيسة
#: على جوالٍ حقيقي** — اختيارٌ بالمعقول يُعاد قياسُه مع الميكروفون الفعلي.
FAMILIAR_AFTER = 120

#: نغمة الطفل والمرأة والرجل كلها بين هذين، والتسوية عليهما.
PITCH_MIN = 65.0
PITCH_MAX = 400.0

type SoundKind = Literal["صمت", "صوت بشري", "طرق", "ضجيج"]


@dataclass(slots=True)
class AuditoryPercept:
    features: Vec
    loudness: float
    #: تصنيف خشن لنوع الصوت — لا تعرّف على الكلام
    kind: SoundKind
    #: النبرة بالهرتز إن كان نغمياً
    pitch_hz: float | None
    #: بروز الصوت: به يفتح المهاد بوابته أو يُغلقها
    salience: float


class _Spectrum(NamedTuple):
    roughness: float
    centroid: float


class AuditoryCortexState(TypedDict):
    #: متوسط نبرة ما سمعه: به يعرف صوت أبيه من صوت غريب
    familiar_pitch: float | None
    heard: int
    #: كم مقطعاً نغمياً سمع — به تُقاس رسوخُ «المألوف». اختياريٌّ: لقطةٌ قديمة تُقرأ بـ`heard`.
    tonal: NotRequired[int]


class AuditoryCortex:
    name = "auditoryCortex"
    ar = "القشرة السمعية"
    role = "يسمع الصوت ونبرته وإيقاعه — ويعرف صوتك من غيره، لا حروفه"

    __slots__ = ("_familiar_pitch", "_heard", "_previous_loudness", "_tonal")

    def __init__(self) -> None:
        self._previous_loudness = 0.0
        self._familiar_pitch: float | None = None
        self._heard = 0
        self._tonal = 0

    def listen(self, cochlea: CochlearSignal) -> AuditoryPercept:
        features = vec(HEARING_FEATURES)
        bands = cochlea.bands
        loudness = clamp(cochlea.loudness, 0, 1)

        n = min(SENSE_DIMS.cochlea, bands.size)
        if n > 0:
            features[:n] = np.clip(bands[:n], 0, 1)

        base = SENSE_DIMS.cochlea
        features[base] = loudness

        # حدّة البداية: الفرق الموجب عن اللحظة السابقة. خلايا البداية في القشرة
        # السمعية تستجيب لبَدء الصوت لا لاستمراره، ولهذا تلتفت إلى بابٍ يُطرق
        # ولا تشعر بهدير المكيّف بعد دقيقة.
        onset = clamp(loudness - self._previous_loudness, 0, 1)
        features[base + 1] = onset
        self._previous_loudness = loudness

        tonal = cochlea.pitch_hz is not None and loudness > SILENCE
        features[base + 2] = (
            clamp((cochlea.pitch_hz - PITCH_MIN) / (PITCH_MAX - PITCH_MIN), 0, 1) if tonal else 0
        )
        features[base + 3] = 1 if tonal else 0

        spectrum = self._describe_spectrum(bands)
        features[base + 4] = spectrum.roughness
        features[base + 5] = spectrum.centroid

        if loudness > SILENCE:
            self._heard += 1

        # نبرة مألوفة: متوسط متحرّك لنبرات ما سمع. أبوه هو من يكلّمه أكثر الوقت،
        # فمتوسط النبرات يقترب من نبرته، فيصير الشاذّ عنها صوتاً غريباً.
        if tonal and cochlea.pitch_hz is not None:
            self._tonal += 1
            pitch = cochlea.pitch_hz
            self._familiar_pitch = (
                pitch if self._familiar_pitch is None else self._familiar_pitch * 0.95 + pitch * 0.05
            )

        return AuditoryPercept(
            features=features,
            loudness=loudness,
            kind=self._classify(loudness, tonal, onset, spectrum.roughness),
            pitch_hz=cochlea.pitch_hz if tonal else None,
            # البداية أبرز من الاستمرار: صوتٌ يبدأ يستحقّ الانتباه أكثر من صوت قائم
            salience=clamp(loudness * 0.6 + onset * 1.4, 0, 1),
        )

    def _classify(self, loudness: float, tonal: bool, onset: float, roughness: float) -> SoundKind:
        """تصنيف خشن للصوت — ثلاثة أنواع لا أكثر، وكلها من خصائص فيزيائية صريحة:

          • صوت بشري: نغميّ (له تردّد أساس) وطيفه خشِن
          • طرق: بداية حادّة جداً بلا نغمة — تصفيق أو نقر على الطاولة
          • ضجيج: صوت مستمرّ بلا نغمة

        ولا يُزعم أكثر من هذا: تمييز الكلمات ليس من شأن هذا الفص ولا هذا المشروع.
        """
        if loudness <= SILENCE:
            return "صمت"
        if tonal and roughness > 0.25:
            return "صوت بشري"
        if onset > 0.3:
            return "طرق"
        return "ضجيج"

    def _describe_spectrum(self, bands: Vec) -> _Spectrum:
        """خشونة الطيف ومركز ثقله: أهو صوت حادّ أم غليظ، أملس أم متعدّد القمم."""
        n = bands.size
        if n == 0:
            return _Spectrum(0.0, 0.5)

        energies = bands.astype(np.float64)
        total = float(energies.sum())
        weighted = float((energies * np.arange(n)).sum())
        centroid = weighted / total / max(1, n - 1) if total > 1e-6 else 0.5

        # الخشونة: متوسط الفرق بين نطاق وجاره. طيفٌ أملس صفيرٌ، وطيفٌ متعرّج كلام
        roughness = float(np.abs(np.diff(energies)).sum()) if n > 1 else 0.0
        roughness = clamp((roughness / max(1, n - 1)) * 6, 0, 1)

        return _Spectrum(roughness, centroid)

    def familiarity(self, pitch_hz: float | None) -> float:
        """أهذا الصوت مألوف؟ يُقاس ببعد نبرته عن النبرة المألوفة."""
        if pitch_hz is None or self._familiar_pitch is None:
            return 0.0
        distance = abs(pitch_hz - self._familiar_pitch)
        # خمسون هرتزاً فرقٌ محسوس بين متكلّمين، فتكون نصف المسافة إلى الغرابة
        closeness = clamp(1 - distance / 100, 0, 1)
        # ولا مألوفَ بلا سماعٍ كافٍ: **أوّلُ صوتٍ يسمعه كان يصير «المألوفَ» فوراً** (نبرتُه هي المتوسّط الوحيد
        # فبُعدُها عن نفسها صفر ← مألوفٌ ١٫٠)، فيُطمئنه صوتُ أيّ غريبٍ يتكلّم أولاً — والمألوفُ ما تكرّر.
        return closeness * clamp(self._tonal / FAMILIAR_AFTER, 0, 1)

    def save(self) -> AuditoryCortexState:
        return {"familiar_pitch": self._familiar_pitch, "heard": self._heard, "tonal": self._tonal}

    def load(self, state: AuditoryCortexState | Any) -> None:
        try:
            if not isinstance(state, dict):
                return
            pitch = pick(state, "familiar_pitch")
            if isinstance(pitch, (int, float)) and not isinstance(pitch, bool):
                if math.isfinite(pitch) and pitch > 0:
                    self._familiar_pitch = float(pitch)
            heard = state.get("heard")
            if isinstance(heard, (int, float)) and not isinstance(heard, bool):
                if math.isfinite(heard):
                    self._heard = max(0, int(heard))
            # ولقطةٌ قبل الحقل: ما سمعه يُعدّ نغمياً (أقربُ تقدير)، فلا يفقد مألوفَه
            tonal = state.get("tonal")
            if isinstance(tonal, (int, float)) and not isinstance(tonal, bool) and math.isfinite(tonal):
                self._tonal = max(0, int(tonal))
            else:
                self._tonal = self._heard
        except Exception:
            # أذنٌ تبدأ بلا مألوف: أسوأ ما يحدث أن يتعلّم نبرتك من جديد
            return
