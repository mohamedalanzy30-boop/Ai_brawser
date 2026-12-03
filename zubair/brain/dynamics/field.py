"""وحداتٌ بحالةٍ مستمرة: τ·dx/dt = −x + W·r + I_ext + I_body، و r = tanh(x) (خطة النمو، المرحلة ١، 2026-10-18).

 • **I_ext** معنى الرسالة (`understanding.meaning`) مسقَطاً على الوحدات، **نبضةً** تدوم `hold_ms` بعد أن تُسمَع ثم تسكت.
 • **I_body** جسدُه من جهازه العصبي (نبضٌ وعرقٌ وأدرينالين وACTH وكورتيزول وإندورفين وأوكسيتوسين ودوبامين واللوزةُ والقيمة،
   مطبَّعةً بقواعدها) ومعه انحرافُ الحاجات (h − h*) — فـD تدخل المعادلة مدخلاً لا جملة.
 • **التكامل أويلر أسّيّ** لكل وحدة: x ← a·x + (1 − a)·(W·r + I) و a = exp(−dt/τ). دقيقٌ للجزء الخطّيّ ومستقرٌّ بأيّ خطوة، فيُلحَق
   بغيابٍ طويل بخطواتٍ خشنة قليلة بعد خطواتٍ دقيقة (dt = ٥٠ مث) حيث تجري الأحداث.
 • **لا مؤقّتَ كلَّ ٥٠ مث** (قرارُ صاحب المشروع: «قِس البطارية على الجوال قبل تشغيل الديناميكا المستمرة»): تُلحَق بالزمن حين يسمع
   وفي نبضة حياته، فتكون حالُها حالَ من جرى زمنُه كلُّه، وكلفتُها خطواتُ اللحاق وحدها.
 • **لا تعلّمَ بعد ولا أثرَ في قرار**: W ومصفوفاتُ الإدخال ثابتةٌ من بذرة (المرحلة ٢: هيب المعدَّل بـm)، والحالُ تُقرأ في الأثر وحده.
   وسببُ «لا تعلّم» مقيسٌ لا ذوق (قاعدة «تعلّمُ الآلة أوّلاً»، البند ٢): لا إشارةَ m بعد يُتعلَّم بها — بناؤها المرحلةُ التالية.
 • **ولا كلام**: لا جملةَ هنا ولا عتبةَ تُحوّل حالاً إلى عبارة (مبدأ «لا تمثيل، فقط آليات»).
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from .params import BODY_FIELDS, PARAMS, VITALS, Params
from .vitals import Vitals, deviations, drive_of

#: قفزةٌ إلى الوراء أبعدُ من هذا أساسُ زمنٍ آخر (ساعةُ الامتحان المصطنعة، أو دماغٌ استُرجع) — يُبدأ منه (كـ`NervousSystem`)
REBASE_MS = 5 * 60 * 1000.0
#: سقفُ الحالة: لا تبلغه وحدةٌ في حلقةٍ مستقرّة — يحرس من مدخلٍ معطوب
X_CEILING = 50.0


def _finite(x: Any, fallback: float = 0.0) -> float:
    try:
        value = float(x)
    except (TypeError, ValueError):
        return fallback
    return value if math.isfinite(value) else fallback


@dataclass(frozen=True, slots=True)
class Reading:
    """ما تُقرأ به الديناميكا الآن — للأثر والأدوات، لا لقرار."""

    drive: float
    vitals: Vitals
    activity: float
    steps: int
    step_ms_mean: float
    step_ms_max: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "D": round(self.drive, 4),
            "vitals": self.vitals.to_dict(),
            "activity": round(self.activity, 4),
            "steps": self.steps,
            "step_ms_mean": round(self.step_ms_mean, 4),
            "step_ms_max": round(self.step_ms_max, 4),
        }


def _matrices(params: Params, ext_dims: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """W ومصفوفتا الإدخال وثوابتُ الزمن — من البذرة وحدها، فتُعاد كما هي في كلّ فتح."""
    rng = np.random.default_rng(params.seed)
    n = params.units
    w = rng.normal(0.0, 1.0 / math.sqrt(n), (n, n))
    np.fill_diagonal(w, 0.0)
    radius = float(np.max(np.abs(np.linalg.eigvals(w))))
    w *= params.spectral_radius / radius
    body_dims = len(BODY_FIELDS) + len(VITALS)
    u_ext = rng.normal(0.0, 1.0 / math.sqrt(ext_dims), (n, ext_dims))
    u_body = rng.normal(0.0, 1.0 / math.sqrt(body_dims), (n, body_dims))
    tau = np.geomspace(params.tau_min_s, params.tau_max_s, n)
    return w.astype(np.float64), u_ext, u_body, tau


class Dynamics:
    """الوحداتُ المستمرة وحاجاتُه وD — طبقةٌ موازية: تُحدَّث من الدماغ ولا يقرؤها قرارُه في المرحلة ١."""

    def __init__(self, ext_dims: int, params: Params = PARAMS) -> None:
        self.params = params
        self.ext_dims = int(ext_dims)
        self.w, self.u_ext, self.u_body, self.tau = _matrices(params, self.ext_dims)
        self.x = np.zeros(params.units)
        self._ext = np.zeros(self.ext_dims)
        self._ext_until = -math.inf
        self._body = np.zeros(self.u_body.shape[1])
        self.vitals = Vitals(*params.optimum)
        self.clock_ms: float | None = None
        self.steps = 0
        self._step_ms_sum = 0.0
        self._step_ms_max = 0.0

    # ————— المدخلات —————

    @staticmethod
    def body_vector(fields: dict[str, float], vitals: Vitals, params: Params = PARAMS) -> np.ndarray:
        """I_body قبل إسقاطه: جسدُه مطبَّعاً بقواعده، ثم انحرافُ حاجاته."""
        body = [(_finite(fields.get(name), base) - base) / scale for name, base, scale in BODY_FIELDS]
        return np.asarray([*body, *deviations(vitals, params)], dtype=np.float64)

    def sense(self, now_ms: float, fields: dict[str, float], vitals: Vitals) -> None:
        """يلحق بالزمن بمدخلاته السابقة، ثم يأخذ جسدَه وحاجاتِه الحاضرة مدخلاً لما بعد."""
        self.advance(now_ms)
        self.vitals = vitals
        self._body = self.body_vector(fields, vitals, self.params)

    def stimulate(self, now_ms: float, meaning: Sequence[float] | np.ndarray) -> None:
        """معنى ما سمعه نبضةً خارجية — مطبَّعاً إلى طولٍ واحد، فلا تغلب رسالةٌ طويلةُ المتّجه أخرى."""
        self.advance(now_ms)
        v = np.zeros(self.ext_dims)
        raw = np.asarray(meaning, dtype=np.float64).ravel()[: self.ext_dims]
        v[: raw.size] = np.nan_to_num(raw, nan=0.0, posinf=0.0, neginf=0.0)
        norm = float(np.linalg.norm(v))
        self._ext = v / norm if norm > 0 else v
        self._ext_until = (self.clock_ms if self.clock_ms is not None else now_ms) + self.params.hold_ms

    # ————— الزمن —————

    def _step(self, dt_s: float, external: bool, *, timed: bool) -> None:
        started = time.perf_counter() if timed else 0.0
        drive = self.w @ np.tanh(self.x) + self.u_body @ self._body
        if external:
            drive = drive + self.u_ext @ self._ext
        a = np.exp(-dt_s / self.tau)
        self.x = np.clip(a * self.x + (1.0 - a) * drive, -X_CEILING, X_CEILING)
        if timed:
            ms = (time.perf_counter() - started) * 1000.0
            self.steps += 1
            self._step_ms_sum += ms
            self._step_ms_max = max(self._step_ms_max, ms)

    def _run(self, span_s: float, external: bool) -> None:
        """يقطع `span_s` ثانيةً: خطواتٌ دقيقة (dt) **أوّلاً** — حيث يتغيّر كلُّ شيءٍ بعد الحدث — ثم خشنةٌ تكبر هندسياً حتى `coarse_dt_s`.

        قِيس: الدقيقةُ في **آخر** الفترة والخشنةُ في أوّلها أخطأت ٢١٪ بعد ثلاث دقائق — العابرُ يقع بعد الحدث لا قبل الآن؛ وخشنةٌ تكبر
        ×١٫٥ فتبلغ ٣٠ ثانيةً في دقيقةٍ ونصف أخطأت ٢٠٪. فالخطوةُ الخشنة **نسبةٌ ممّا مضى** (`coarse_fraction`): صغيرةٌ قربَ الحدث وتكبر
        بعده — والمقيسُ بـ٤٪: خطأٌ ≤ ٢٫٥٪ من الحالة بعد دقيقةٍ وثلاث وعشر، وصفرٌ عملياً بعدها.
        """
        if span_s <= 0:
            return
        p = self.params
        dt = p.dt_ms / 1000.0
        done, fine = 0.0, 0
        while span_s - done > 1e-9:
            if fine < p.max_fine_steps:
                step, timed = dt, True
                fine += 1
            else:
                # والخشنُ لا يُقاس خطوةً: ليس خطوةَ الزمن dt التي في الميزانية
                step, timed = min(max(dt, p.coarse_fraction * done), p.coarse_dt_s), False
            step = min(step, span_s - done)
            self._step(step, external, timed=timed and step == dt)
            done += step

    def advance(self, now_ms: float) -> None:
        """يلحق بالزمن من آخر حدثٍ إلى الآن: ما بقي من نبضة المعنى أوّلاً ثم بلاها."""
        now = _finite(now_ms, math.nan)
        if not math.isfinite(now):
            return
        if self.clock_ms is None:
            self.clock_ms = now
            return
        if now < self.clock_ms:
            if self.clock_ms - now > REBASE_MS:
                self.clock_ms = now
                self._ext_until = -math.inf
            return
        start = self.clock_ms
        end = min(now, start + self.params.max_catch_up_s * 1000.0)
        self.clock_ms = now
        with_ext = max(0.0, min(end, self._ext_until) - start) / 1000.0
        self._run(with_ext, external=True)
        self._run(max(0.0, end - max(start, min(end, self._ext_until))) / 1000.0, external=False)

    # ————— القراءة —————

    @property
    def drive(self) -> float:
        return drive_of(self.vitals, self.params)

    def reading(self) -> Reading:
        mean = self._step_ms_sum / self.steps if self.steps else 0.0
        return Reading(
            drive=self.drive,
            vitals=self.vitals,
            activity=float(np.mean(np.abs(np.tanh(self.x)))),
            steps=self.steps,
            step_ms_mean=mean,
            step_ms_max=self._step_ms_max,
        )

    # ————— الحفظ —————

    def save(self) -> dict[str, Any]:
        """الحالُ وحدها: المصفوفاتُ من البذرة (لا تعلّمَ في المرحلة ١)."""
        return {
            "units": self.params.units,
            "seed": self.params.seed,
            "x": [round(float(v), 6) for v in self.x],
            "clock_ms": self.clock_ms,
            "vitals": self.vitals.to_dict(),
            "steps": self.steps,
            "step_ms_sum": round(self._step_ms_sum, 6),
            "step_ms_max": round(self._step_ms_max, 6),
        }

    def load(self, state: Any) -> None:
        """دماغٌ حُفظ قبلها (بلا مفتاحها) أو حالٌ لا تطابق بنيتَها: تبقى ساكنةً كما وُلدت — ولا رفعَ لنسخة الحالة."""
        if not isinstance(state, dict):
            return
        if state.get("units") != self.params.units or state.get("seed") != self.params.seed:
            return
        x = state.get("x")
        if not isinstance(x, list) or len(x) != self.params.units:
            return
        self.x = np.clip(np.asarray([_finite(v) for v in x], dtype=np.float64), -X_CEILING, X_CEILING)
        clock = state.get("clock_ms")
        self.clock_ms = _finite(clock, math.nan) if clock is not None else None
        if self.clock_ms is not None and not math.isfinite(self.clock_ms):
            self.clock_ms = None
        saved = state.get("vitals")
        if isinstance(saved, dict):
            self.vitals = Vitals(*(_finite(saved.get(name), star) for name, star in zip(VITALS, self.params.optimum, strict=True)))
        self.steps = max(0, int(_finite(state.get("steps"))))
        self._step_ms_sum = max(0.0, _finite(state.get("step_ms_sum")))
        self._step_ms_max = max(0.0, _finite(state.get("step_ms_max")))


__all__ = ["REBASE_MS", "Dynamics", "Reading"]
