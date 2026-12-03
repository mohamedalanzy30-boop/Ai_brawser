"""الحاجاتُ الحيوية h والانحراف D (خطة النمو، المرحلة ١).

**لا نظامَ حاجاتٍ ثانٍ**: كلُّ حاجةٍ هنا قراءةٌ لآليةٍ قائمة لها قانونُها في الزمن (نظامُ حاجاتٍ واحد — `will.sense_needs`):
 • energy  ← يقظةُ جذع الدماغ (`Brainstem.arousal`، ٠٫٢–١): تُستنزَف بكلّ نبضة وتعود بالراحة والنوم.
 • novelty_need ← حاجةُ «فضول» في الإرادة: جوعُه المعرفي (شبعُه يتلاشى في نصف ساعة) أو حيرتُه فيما لم يُحَلّ.
 • social_bond ← ١ − حاجةُ «اجتماع»: تنمو بالوحدة وتُشبَع بالحديث.
 • coherence ← (١ − حيرة)(١ − قلق) من رقيبه (`core/introspection.py`): ما لم يُحَلّ بضغطه وأنصاف أعماره.

و D = Σ w_i (h_i − h*_i)² — **رقمٌ لا يقرّر شيئاً بعد** (المرحلة ١ بالتوازي مع `brain.py`)؛ وإشارةُ التعديل m من انخفاضه (المرحلة ٢).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from .params import PARAMS, VITALS, Params

#: أسماءُ حاجات الإرادة كما هي في `zubair/motivation/drives.py` — تُنسَخ هنا كي لا يستورد هذا الملفُّ الإرادة
CURIOSITY_NEED = "فضول"
SOCIAL_NEED = "اجتماع"
AROUSAL_MIN, AROUSAL_MAX = 0.2, 1.0


def _unit(x: float) -> float:
    return 0.0 if not math.isfinite(x) else min(1.0, max(0.0, x))


@dataclass(frozen=True, slots=True)
class Vitals:
    energy: float
    novelty_need: float
    social_bond: float
    coherence: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.energy, self.novelty_need, self.social_bond, self.coherence)

    def to_dict(self) -> dict[str, float]:
        return {name: round(value, 4) for name, value in zip(VITALS, self.as_tuple(), strict=True)}


def vitals_of(arousal: float, needs: Mapping[str, float], *, puzzled: float, worried: float) -> Vitals:
    """الحاجاتُ الأربع من آلياتها القائمة — كلُّها في [٠، ١]."""
    return Vitals(
        energy=_unit((arousal - AROUSAL_MIN) / (AROUSAL_MAX - AROUSAL_MIN)),
        novelty_need=_unit(needs.get(CURIOSITY_NEED, 0.0)),
        social_bond=_unit(1.0 - needs.get(SOCIAL_NEED, 0.0)),
        coherence=_unit((1.0 - _unit(puzzled)) * (1.0 - _unit(worried))),
    )


def deviations(vitals: Vitals, params: Params = PARAMS) -> tuple[float, ...]:
    """h − h* لكلّ حاجة، بترتيب `VITALS` — وهي ما يدخل الوحداتِ من D (جزءٌ من I_body)."""
    return tuple(h - star for h, star in zip(vitals.as_tuple(), params.optimum, strict=True))


def drive_of(vitals: Vitals, params: Params = PARAMS) -> float:
    """D = Σ w_i (h_i − h*_i)²."""
    return sum(w * d * d for w, d in zip(params.weights, deviations(vitals, params), strict=True))


__all__ = ["CURIOSITY_NEED", "SOCIAL_NEED", "Vitals", "deviations", "drive_of", "vitals_of"]
