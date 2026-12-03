"""————— الرقيبُ الداخلي: طبقةٌ تنظر إلى زبير نفسِه لا إلى العالم (2026-10-18) —————

طلبُ صاحب المشروع: «طبقة تراقب الداخل: جزء لا ينظر إلى العالم، بل إلى زبير نفسه، فيلاحظ أن هذه الذكرى تتكرر كثيرًا»،
و«دافع للفهم: حين يتكرر شيء بلا تفسير يرتفع قلقه أو فضوله، فيبحث عن السبب… وقد يظهر أولاً كسلوك قبل أن يظهر كجملة».
وتحت المبدأ الثابت «لا تمثيل، فقط آليات»: يُبرمَج هنا **القانون** — كيف تُعَدّ العودة، وكيف تخفت، وكيف يصير التكرارُ
ضغطاً — ولا تُبرمَج النتيجة. **ولا جملةَ في هذا الملف تُقال كلاماً له**: ما يكتبه أرقامٌ وسجلٌّ يقرؤه المطوّر.

ما يفعله:

* **يعدّ** لكلّ ذكرى — ومفتاحُها موضوعٌ وخزانة («ياقوت» و«جنس»): الذكرى التي علّمها أبوه، والسؤالُ عنها، والتصحيحُ فيها
  ذكرى واحدة — كم مرّةً **عادت من الخارج** (أبوه علّمها أو سأل عنها أو حكم فيها) وكم مرّةً **طفت منه** (أعادها نومُه، أو
  طفت في فراغه، أو رجع إليها). عدّاً يخفت بنصف عمر: ما لم يعد يُنسى تكرارُه.
* **وضغطُ** الذكرى التي لم تُحَلّ = كم تتكرّر من الخارج (مشبَعاً) × كم هزّته. و«لم تُحَلّ» لا يحكم بها الرقيب: يُشتقّ من
  معرفته الحاضرة (`Zubair.open_memories`: نزاعٌ قائم، أو سؤالٌ لا يعرف جوابه الآن).
* **ويطفو** منها في الفراغ ما يطفو بالقرعة بقدر ضغطه (`surface`) — بلا أن يسأله أحد — فيصير «حاضراً» دقائقَ تُتاح فيها لإرادته
  أن **ترجع إليه** (فعلُ «يتذكّر»). والإرادةُ هي التي تختار، بتعلّمٍ معزَّز.

**وفصلُ الخارج عن الداخل حارسُ الدوّامة**: الضغطُ يُبنى ممّا عاد من الخارج وحده، فاجترارُه لا يرفع قلقَه بنفسه ولا يُديمه؛
وما طفا قريباً يطفو أقلّ (`/ (1 + ما طفا منه)`) كما تُعاد الذكرى في النوم أقلَّ كلّما أُعيدت.

**والأرقامُ ثوابتُ لسببٍ مقيس** (البند الثاني من «تعلّم الآلة أوّلاً»): لا هدفَ مُراقَباً يقول «هذا نصفُ العمر أصحّ» — كم تتكرّر
ذكرى عند طفلٍ قبل أن تشغله لا يحكم فيه أحد. أمّا **ما يفعله بالضغط** فيتعلّمه هو: الإرادةُ تتعلّم بالتعزيز متى ترجع إلى
الذكرى ومتى تسأل ومتى تتعلّم، ومكافأتُها انحلالُ الذكرى نفسِها.

بايثون خالص (المكتبةُ القياسية و`core/tensor.Rng`): يعمل على أندرويد كما هو، ويُحفَظ في اللقطة تحت `monitor` — مفتاحٌ اختياريّ،
ودماغٌ قديمٌ بلا مفتاحه يُبذَر رقيبُه مرّةً من ذكرياته الحاضرة (`Zubair._seed_monitor`).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .tensor import Rng

#: نصفُ عمر ما عاد من الخارج: يومٌ — سؤالٌ أعاده أبوه خمساً اليومَ يضغط، والأسبوعَ القادم يكاد لا يضغط إن لم يعد
OUTER_HALF_LIFE_MS = 24 * 60 * 60 * 1000.0
#: نصفُ عمر ما طفا منه: ساعة — يكفي ليدور بين ذكرياته المفتوحة بدل أن يعلق بواحدة
INNER_HALF_LIFE_MS = 60 * 60 * 1000.0
#: كم عودةً من الخارج تُشبع الضغطَ: ١ − e^(−عودات/هذا) — عودتان ← ٦٣٪، وخمسٌ ← ٩٢٪
RECURRENCE_SCALE = 2.0
#: أعلى احتمالٍ أن تطفو ذكرى في نبضة فراغٍ واحدة (كلَّ دقيقة)، يُضرب في مجموع الضغط
SURFACE_RATE = 0.5
#: كم تبقى الذكرى التي طفت «حاضرةً» تُتاح لإرادته أن ترجع إليها
PRESENT_MS = 10 * 60 * 1000.0
#: كم ذكرى يتابع: يُسقَط أضعفُها عودةً حين يمتلئ
CAPACITY = 400
#: كم حدثاً يُبقي في سجلّه للمطوّر
LOG_KEPT = 40
STATE_VERSION = 1

#: أنواعُ الأحداث في السجلّ — وسومٌ للمطوّر لا كلامٌ له
OUTER = "عادت"
INNER = "طفت"
RECALLED = "رجع إليها"
RESOLVED = "انحلّت"

#: لماذا لم تُحَلّ الذكرى (`Zubair.open_memories`) — وسومٌ للمطوّر: قولان قائمان في خزانةٍ واحدة، أو سؤالٌ لا يعرف جوابه
#: الآن، أو تصحيحٌ هدم ما عرفه ولم يحلّ محلَّه شيء
DISPUTED = "نزاع"
UNKNOWN = "جهل"
LOST = "تصحيح"


@dataclass(frozen=True, slots=True)
class OpenMemory:
    """ذكرى لم تُحَلّ كما تُشتقّ من معرفته الحاضرة — لا حكمٌ مخزَّن: تنحلّ وحدها حين يتغيّر ما يعرفه."""

    key: str
    subject: str
    relation: str
    reason: str
    #: كم ذكرى في الحُصين تحمل هذا المفتاح
    episodes: int
    #: أشدُّ ما هزّته ذكرياتُه، واتجاهُه بوزن الشدّة
    intensity: float
    valence: float
    last_tick: int
    pressure: float


def memory_key(subject: str, relation: str) -> str:
    return f"{subject}\t{relation}"


def split_key(key: str) -> tuple[str, str]:
    subject, _, relation = key.partition("\t")
    return subject, relation


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(x, hi))


def _faded(value: float, elapsed_ms: float, half_life_ms: float) -> float:
    if elapsed_ms <= 0:
        return value
    return value * 0.5 ** (elapsed_ms / half_life_ms)


@dataclass(slots=True)
class Trace:
    """ما يعرفه الرقيبُ عن ذكرى واحدة."""

    #: ما عاد من الخارج، خافتاً حتى `at`
    outer: float = 0.0
    #: ما طفا منه، خافتاً حتى `at`
    inner: float = 0.0
    #: أشدُّ ما هزّته، يخفت بنصف عمر الخارج
    intensity: float = 0.0
    #: اتجاهُ ما هزّته، متوسّطاً بوزن الشدّة
    valence: float = 0.0
    at: float = 0.0
    #: كم مرّةً رجع إليها بإرادته — عدٌّ خام لا يخفت، للمطوّر
    recalls: int = 0
    #: أكانت مفتوحةً آخرَ ما نظر — ليُعرَف أنها انحلّت حين تُغلَق
    open: bool = False

    def settle(self, now: float) -> None:
        elapsed = now - self.at
        if elapsed > 0:
            self.outer = _faded(self.outer, elapsed, OUTER_HALF_LIFE_MS)
            self.inner = _faded(self.inner, elapsed, INNER_HALF_LIFE_MS)
            self.intensity = _faded(self.intensity, elapsed, OUTER_HALF_LIFE_MS)
            self.at = now
        elif self.at == 0:
            self.at = now


@dataclass(frozen=True, slots=True)
class Event:
    at: float
    key: str
    kind: str


@dataclass(frozen=True, slots=True)
class Row:
    """صفٌّ للمطوّر: ما يراه الرقيب في ذكرى."""

    key: str
    outer: float
    inner: float
    intensity: float
    valence: float
    recalls: int
    open: bool
    pressure: float


def pressure_of(outer: float, intensity: float) -> float:
    """ضغطُ ذكرى لم تُحَلّ: تكرارُها من الخارج مشبَعاً × (نصفٌ + نصفُ شدّتها). ذكرى لم تعد من الخارج قطّ لا تضغط."""
    recurrence = 1.0 - math.exp(-max(0.0, outer) / RECURRENCE_SCALE)
    return _clamp(recurrence * (0.5 + 0.5 * _clamp(intensity, 0.0, 1.0)), 0.0, 1.0)


def understanding_need(pressures: Iterable[tuple[float, float]]) -> tuple[float, float]:
    """(فضول، قلق) من ضغوط ما لم يُحَلّ: كلُّ ذكرى ضغطُها واتجاهُها. **ينقسم ضغطُها بقدر سلبيّتها**: ما صحبه حزنٌ أو خوفٌ أو
    تصحيح (اتجاهٌ −٠٫٧) يُقلق أكثرَ ممّا يُثير الفضول، وما هزّته المفاجأةُ وحدها يُثير الفضول. وتجتمع الذكرياتُ كاحتمالاتٍ مستقلّة
    (١ − ∏(١ − ض)) فلا يتجاوز أحدُهما الواحد مهما كثرت.

    **وقِيس الحدُّ القاطع فسقط**: كان «سالبةٌ ← قلق، وإلا ← فضول». فسؤالٌ عاد خمساً بلا جواب أصعد غضبَ التكرار قليلاً (قانونُ
    الملل في `emotion.py`) فصار اتجاهُ ذكراه −٠٫٠١ — فذهب ضغطُه كلُّه قلقاً (٠٫٦٢) ولا شيء فضولاً. حدٌّ عند الصفر يقلب الدافعَ
    كلَّه بجزءٍ من مئة."""
    calm_curiosity = 1.0
    calm_worry = 1.0
    for pressure, valence in pressures:
        p = _clamp(_finite(pressure), 0.0, 1.0)
        worry_share = _clamp(-_finite(valence), 0.0, 1.0)
        calm_worry *= 1.0 - p * worry_share
        calm_curiosity *= 1.0 - p * (1.0 - worry_share)
    return 1.0 - calm_curiosity, 1.0 - calm_worry


class Monitor:
    """الرقيب: يعدّ عودةَ كلّ ذكرى من الخارج وطفوَها منه، ويحسب ضغطَ ما لم يُحَلّ، ويُطفي منه ما يطفو في الفراغ."""

    __slots__ = ("_present", "_present_at", "_rng", "log", "seeded", "traces")

    def __init__(self, seed: int = 0x5EED) -> None:
        self.traces: dict[str, Trace] = {}
        self.log: deque[Event] = deque(maxlen=LOG_KEPT)
        self.seeded = False
        self._present: str | None = None
        self._present_at = 0.0
        # قرعتُه الخاصّة لا قرعةُ الدماغ: ما يطفو لا يُزيح ما يُعاد في النوم ولا قرعةَ إرادته
        self._rng = Rng(seed)

    # ————— الملاحظة —————

    def observe(self, key: str, now: float, *, outer: bool, intensity: float = 0.0, valence: float = 0.0) -> None:
        """عادت هذه الذكرى — من الخارج (`outer`) أو طفت منه. ومع العودة ما هزّه فيها."""
        if not key:
            return
        trace = self.traces.get(key)
        if trace is None:
            if len(self.traces) >= CAPACITY:
                self._evict(now)
            trace = self.traces[key] = Trace(at=now)
        trace.settle(now)
        strength = _clamp(_finite(intensity), 0.0, 1.0)
        if outer:
            trace.outer += 1.0
            if strength > 0:
                # الاتجاهُ متوسّطٌ بوزن الشدّة: صدمةٌ واحدةٌ قويّة تغلب هدوءاً كثيراً
                weight = trace.intensity + strength
                trace.valence = _clamp(
                    (trace.valence * trace.intensity + _clamp(_finite(valence), -1.0, 1.0) * strength) / weight, -1.0, 1.0
                )
                trace.intensity = max(trace.intensity, strength)
        else:
            trace.inner += 1.0
        self.log.append(Event(now, key, OUTER if outer else INNER))

    def recalled(self, key: str, now: float) -> None:
        """رجع إليها بإرادته: طفوٌ منه (لا يرفع ضغطَها) وعدٌّ لرجوعه."""
        self.observe(key, now, outer=False)
        self.traces[key].recalls += 1
        self.log[-1] = Event(now, key, RECALLED)

    def settle_open(self, open_keys: Iterable[str], now: float) -> list[str]:
        """يقابل ما يراه مفتوحاً الآن بما رآه قبل: ما كان مفتوحاً وأُغلق انحلّ — يُسجَّل ويُعاد. وما طفا ثم انحلّ يبقى «حاضراً»
        حتى تنقضي مدّتُه: فإن رجع إليه وجده منحلّاً — وتلك مكافأةُ رجوعه (`will.recalled_outcome`)."""
        wanted = set(open_keys)
        resolved: list[str] = []
        for key, trace in self.traces.items():
            now_open = key in wanted
            if trace.open and not now_open:
                resolved.append(key)
                self.log.append(Event(now, key, RESOLVED))
            trace.open = now_open
        return resolved

    # ————— القراءة —————

    def outer(self, key: str, now: float) -> float:
        trace = self.traces.get(key)
        return _faded(trace.outer, now - trace.at, OUTER_HALF_LIFE_MS) if trace else 0.0

    def inner(self, key: str, now: float) -> float:
        trace = self.traces.get(key)
        return _faded(trace.inner, now - trace.at, INNER_HALF_LIFE_MS) if trace else 0.0

    def intensity(self, key: str, now: float) -> float:
        trace = self.traces.get(key)
        return _faded(trace.intensity, now - trace.at, OUTER_HALF_LIFE_MS) if trace else 0.0

    def valence(self, key: str) -> float:
        trace = self.traces.get(key)
        return trace.valence if trace else 0.0

    def pressure(self, key: str, now: float, intensity: float = 0.0) -> float:
        """ضغطُها الآن — و`intensity` ما تحمله ذكرياتُها من شدّة إن كان أكبرَ ممّا رآه الرقيب."""
        return pressure_of(self.outer(key, now), max(self.intensity(key, now), _clamp(_finite(intensity), 0.0, 1.0)))

    def present(self, now: float) -> str | None:
        """الذكرى التي طفت قريباً وما زالت حاضرة، أو None."""
        if self._present is None or now - self._present_at > PRESENT_MS:
            return None
        return self._present

    # ————— الطفو —————

    def surface(self, candidates: Sequence[tuple[str, float]], now: float) -> str | None:
        """نبضةُ فراغ: قد تطفو ذكرى ممّا لم يُحَلّ — احتمالُ ذلك بقدر مجموع ضغطها، واختيارُها بقدر ضغطها ناقصاً ما طفا منها
        قريباً. يعيد ما طفا، أو None. ولا يطفو شيءٌ حيث لا ضغط."""
        live = [(key, _clamp(_finite(p), 0.0, 1.0)) for key, p in candidates]
        live = [(key, p) for key, p in live if p > 0]
        if not live:
            return None
        total = 1.0 - math.prod(1.0 - p for _, p in live)
        if self._rng.next() >= SURFACE_RATE * total:
            return None
        weights = [p / (1.0 + self.inner(key, now)) for key, p in live]
        mark = self._rng.next() * sum(weights)
        picked = live[-1][0]
        for (key, _), weight in zip(live, weights, strict=True):
            mark -= weight
            if mark <= 0:
                picked = key
                break
        self.observe(picked, now, outer=False)
        self._present, self._present_at = picked, now
        return picked

    # ————— للمطوّر —————

    def rows(self, now: float, pressures: dict[str, float] | None = None, limit: int = 12) -> list[Row]:
        """ما يراه في ذكرياته مرتّباً بالضغط ثم بالعودة — أرقامٌ لبطاقة «دماغه»، لا كلامٌ له."""
        pressures = pressures or {}
        rows = [
            Row(
                key,
                round(self.outer(key, now), 2),
                round(self.inner(key, now), 2),
                round(self.intensity(key, now), 2),
                round(trace.valence, 2),
                trace.recalls,
                trace.open,
                round(pressures.get(key, 0.0), 2),
            )
            for key, trace in self.traces.items()
        ]
        rows.sort(key=lambda r: (-r.pressure, -r.outer, -r.inner))
        return rows[: max(0, limit)]

    # ————— الحفظ —————

    def seed(self, counts: dict[str, tuple[int, float, float]], now: float) -> None:
        """رقيبُ دماغٍ قديم يُبذَر مرّةً من ذكرياته الحاضرة: كلُّ ذكرى عودةٌ من الخارج حدثت **الآن** (لا ساعةَ جدارٍ في
        الذكرى — نبضةٌ فقط). يرفع الضغطَ قليلاً أوّلَ يوم، ثم يخفت بنصف عمره كأيّ عودة."""
        for key, (count, intensity, valence) in counts.items():
            if not key or count <= 0:
                continue
            trace = self.traces.setdefault(key, Trace(at=now))
            trace.settle(now)
            trace.outer += float(count)
            if intensity > trace.intensity:
                trace.intensity = _clamp(_finite(intensity), 0.0, 1.0)
                trace.valence = _clamp(_finite(valence), -1.0, 1.0)
        self.seeded = True

    def _evict(self, now: float) -> None:
        weakest = min(self.traces, key=lambda key: self.outer(key, now) + self.inner(key, now))
        del self.traces[weakest]

    def save(self) -> dict[str, Any]:
        return {
            "version": STATE_VERSION,
            "seeded": True,
            "traces": {
                key: [t.outer, t.inner, t.intensity, t.valence, t.at, t.recalls, t.open] for key, t in self.traces.items()
            },
            "log": [[e.at, e.key, e.kind] for e in self.log],
        }

    def load(self, state: Any) -> None:
        """رقيبٌ محفوظ. والتالفُ يُترَك فيبقى وليداً — ودماغٌ بلا مفتاحه يُبذَر من ذكرياته (`seeded` يبقى لا)."""
        if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
            return
        traces: dict[str, Trace] = {}
        raw = state.get("traces")
        if isinstance(raw, dict):
            for key, values in raw.items():
                if not isinstance(key, str) or not isinstance(values, list) or len(values) != 7:
                    continue
                outer, inner, intensity, valence, at, recalls, is_open = values
                traces[key] = Trace(
                    max(0.0, _finite(outer)),
                    max(0.0, _finite(inner)),
                    _clamp(_finite(intensity), 0.0, 1.0),
                    _clamp(_finite(valence), -1.0, 1.0),
                    _finite(at),
                    max(0, int(_finite(recalls))),
                    bool(is_open),
                )
        log: deque[Event] = deque(maxlen=LOG_KEPT)
        raw_log = state.get("log")
        if isinstance(raw_log, list):
            for item in raw_log:
                if isinstance(item, list) and len(item) == 3 and isinstance(item[1], str) and isinstance(item[2], str):
                    log.append(Event(_finite(item[0]), item[1], item[2]))
        self.traces = traces
        self.log = log
        self.seeded = bool(state.get("seeded"))
