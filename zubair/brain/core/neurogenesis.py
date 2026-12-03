"""————— النموّ العصبيّ: شبكاتُه تكبر بقدر ما تحتاج، وبقدر ما نضج (`core/neurogenesis.py`، 2026-10-07) —————

طلبُ الأب: «هل يمكن تكبير الشبكات بخلايا وطبقاتٍ أكثر حسب ما يحتاج الدماغ وتطوره». وقِيس من قبل أن التكبيرَ دفعةً واحدة
(الأبعادُ كلُّها ١٢٨/٢٥٦) لم يُحسّن مقياساً وكسر سبعة حرّاس — فالشبكةُ الأوسع على أمثلةٍ قليلة تحفظ ولا تعمّم. فالنموُّ هنا
مشروطٌ بثلاثٍ لا تُترك واحدةٌ منها:

١) **حاجةٌ مقيسة**: الشبكةُ كفّت عن التحسّن — خطؤها المتحرّك لم يهبط ٢٪ في نافذتين متتاليتين من مئة تحديث — وما زال خطؤها
   فوق الحدّ، وتعلّمت كفايةً منذ آخر حدثٍ (٢٠٠ تحديث، تتضاعف بعد كلِّ قصّ). شبكةٌ تتحسّن لا تنمو، وشبكةٌ أصابت لا تنمو.
٢) **طورٌ**: النموُّ الأوّل بعد ٣٠ درساً من الأب، والثاني بعد ٦٠، ثم ١٢٠… — كما ينمو الدماغ سريعاً في صغره ثم يبطؤ، ولا
   يكبر بلا تجربةٍ تملأ ما كبر. وسقفٌ لا يُتجاوَز: الخفيّةُ أربعةُ أضعاف ولادتها، وطبقتان مضافتان.
٣) **فترةُ اختبار**: ما نما يُحفَظ معه ما كانت عليه الشبكةُ قبله، فإن لم يهبط خطؤها ٥٪ عمّا كان في ٢٠٠ تحديثٍ بعده **قُصَّ**
   ورجعت إلى حجمها — كالخلايا الجديدة التي تموت إن لم تندمج.

والجديدُ يولد لا يغيّر شيئاً (`core/net.py`: خليةٌ مخارجُها أصفار، وطبقةٌ فرعُها صفر)، فالنموُّ نفسُه لا يحرّك الامتحانَ ولا
الجبهة — وإنما التعلّمُ بعده. ويقع **في النوم وحده** (`Zubair.sleep`) كما يقع التثبيت. وهذه كلُّها قواعدُ أمانٍ معلَنة (البند
الثالث من «تعلّم الآلة أوّلاً»): ما ينمو وكيف يتعلّم الجديد شبكةٌ، ومتى يُسمح بالنموّ قاعدة.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .net import MAX_RESIDUALS, MAX_WIDTH_FACTOR, Mlp
from .tensor import Rng

if TYPE_CHECKING:
    from ..brain import Zubair

#: تحديثاتٌ منذ الولادة أو آخر حدثٍ قبل أن يُنظر في النموّ — وتتضاعف بعد كلِّ قصّ
MIN_UPDATES = 200
#: نوافذُ متتالية بلا تحسّن (من مئة تحديث) تعني «كفّ عن التحسّن»
PLATEAU_WINDOWS = 2
#: خطأٌ دون هذا (أكبرُ فرقٍ في الخرج، متوسّطاً) خطأٌ صغيرٌ لا يستدعي نموّاً
ERR_FLOOR = 0.05
#: فترةُ الاختبار، والتحسّنُ الذي يُبقي النموّ
PROBATION_UPDATES = 200
PROBATION_GAIN = 0.05
#: كم تكبر الخفيّةُ في المرّة: ربعُها، ولا أقلّ من خليتين
WIDEN_FRACTION = 0.25
MIN_WIDEN = 2
#: دروسُ الأب التي يتطلّبها النموُّ الأوّل — ويتضاعف لكلِّ نموٍّ بقي بعده
STAGE_BASE = 30
#: كم حدثاً يُحفَظ في سجلّ النموّ
HISTORY_CAP = 40


def stage_lessons(events: int) -> int:
    """دروسُ الأب التي يتطلّبها النموُّ رقم `events + 1`."""
    return STAGE_BASE * (2 ** max(0, events))


@dataclass(slots=True)
class GrowthEvent:
    at_ms: float
    net: str
    #: widen | deepen | integrated | pruned
    kind: str
    before: str
    after: str
    why: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "at_ms": self.at_ms,
            "net": self.net,
            "kind": self.kind,
            "before": self.before,
            "after": self.after,
            "why": self.why,
        }

    def said_ar(self) -> str:
        match self.kind:
            case "widen":
                return f"كبرت {self.net}: {self.before} ← {self.after}"
            case "deepen":
                return f"زادت طبقةٌ في {self.net}"
            case "pruned":
                return f"قصصتُ ما نما في {self.net}: لم ينفع"
            case _:
                return f"اندمج ما نما في {self.net}"


@dataclass(slots=True)
class NeuroState:
    """سجلُّ ما نما وما قُصّ — يُحفَظ في اللقطة تحت `neurogenesis`، بقراءةٍ متسامحة."""

    history: list[GrowthEvent] = field(default_factory=list)

    def record(self, event: GrowthEvent) -> None:
        self.history.append(event)
        if len(self.history) > HISTORY_CAP:
            del self.history[: len(self.history) - HISTORY_CAP]

    def save(self) -> dict[str, Any]:
        return {"history": [e.to_dict() for e in self.history]}

    def load(self, state: Any) -> None:
        self.history = []
        if not isinstance(state, dict) or not isinstance(state.get("history"), list):
            return
        for item in state["history"][-HISTORY_CAP:]:
            if not isinstance(item, dict):
                continue
            at = item.get("at_ms")
            texts = [item.get(k) for k in ("net", "kind", "before", "after", "why")]
            if not isinstance(at, (int, float)) or not all(isinstance(t, str) for t in texts):
                continue
            self.history.append(GrowthEvent(float(at), *texts))  # type: ignore[arg-type]


def growable_nets(child: Zubair) -> list[tuple[str, str, Mlp]]:
    """الشبكاتُ التي تنمو: كلُّ `Mlp` بطبقةٍ خفيّة في فصٍّ — (مفتاحُ الفصّ، اسمُه بالعربية، الشبكة)."""
    out: list[tuple[str, str, Mlp]] = []
    for key, lobe in child.lobe_table().items():
        names = list(getattr(type(lobe), "__slots__", ())) + list(getattr(lobe, "__dict__", {}).keys())
        for attr in dict.fromkeys(names):
            try:
                net = getattr(lobe, attr)
            except Exception:
                continue
            if isinstance(net, Mlp) and net.growable:
                out.append((key, str(getattr(lobe, "ar", key)), net))
    return out


def needs_growth(net: Mlp, lessons: int) -> str | None:
    """لماذا لا ينمو الآن — أو `None` إن وجب أن ينمو. السببُ بالعربية للبطاقة."""
    g = net.growth
    if not net.can_widen() and not net.can_deepen():
        return "بلغ سقفه"
    if g.probation is not None:
        return "نما قريباً وهو في فترة اختبار"
    wanted = MIN_UPDATES * (1 + g.pruned)
    if g.since_event < wanted:
        return f"يتعلّم بعدُ: {g.since_event} من {wanted} تحديثاً"
    if lessons < stage_lessons(g.events):
        return f"ينتظر طوره: {lessons} من {stage_lessons(g.events)} درساً"
    if not math.isfinite(g.err) or g.err < ERR_FLOOR:
        return "خطؤه صغير: لا حاجة"
    if g.plateaus < PLATEAU_WINDOWS:
        return "خطؤه ما زال يتحسّن: لا حاجة"
    return None


def _rng_for(name: str, net: Mlp) -> Rng:
    return Rng(0x6E0E + sum(ord(c) for c in name) * 31 + net.growth.events * 7 + net.hidden)


def develop(child: Zubair, *, now_ms: float = 0.0) -> list[GrowthEvent]:
    """ينظر في كلِّ شبكةٍ تنمو: يحسم فترةَ اختبارٍ انتهت (يُبقي أو يقصّ)، ثم ينمّي ما احتاج وبلغ طورَه. يعيد ما وقع."""
    events: list[GrowthEvent] = []
    lessons = child.lessons
    for _key, name, net in growable_nets(child):
        g = net.growth
        if g.probation is not None and g.since_event >= PROBATION_UPDATES:
            before_err = float(g.probation["before"])
            shape = net.shape()
            if math.isfinite(g.err) and g.err <= before_err * (1 - PROBATION_GAIN):
                g.probation = None
                events.append(
                    GrowthEvent(
                        now_ms, name, "integrated", shape, shape, f"هبط خطؤه {before_err:.3f} ← {g.err:.3f}"
                    )
                )
            elif net.restore_structure(g.probation["state"]):
                g.probation = None
                g.events = max(0, g.events - 1)
                g.pruned += 1
                g.reset_after_event()
                events.append(
                    GrowthEvent(
                        now_ms,
                        name,
                        "pruned",
                        shape,
                        net.shape(),
                        f"لم يهبط خطؤه: {before_err:.3f} ← {g.err:.3f}",
                    )
                )
            continue
        if needs_growth(net, lessons) is not None:
            continue
        before_state = {"layers": net.save()["layers"]}
        before_shape = net.shape()
        before_err = g.err
        rng = _rng_for(name, net)
        if net.can_widen():
            added = net.widen(max(MIN_WIDEN, round(net.hidden * WIDEN_FRACTION)), rng)
            kind = "widen" if added else ""
        else:
            kind = "deepen" if net.deepen(rng) else ""
        if not kind:
            continue
        g.events += 1
        g.probation = {"before": before_err, "state": before_state, "kind": kind}
        g.reset_after_event()
        events.append(
            GrowthEvent(
                now_ms, name, kind, before_shape, net.shape(), f"كفّ خطؤه عن الهبوط عند {before_err:.3f}"
            )
        )
    for event in events:
        child.neuro.record(event)
    return events


def table(child: Zubair) -> list[dict[str, Any]]:
    """ما تعرضه بطاقةُ «نموّ شبكاته»: حجمُ كلِّ شبكة وسقفُها وخطؤها ولماذا لا تنمو الآن."""
    rows: list[dict[str, Any]] = []
    for key, name, net in growable_nets(child):
        g = net.growth
        rows.append(
            {
                "key": key,
                "name": name,
                "shape": net.shape(),
                "params": net.parameters(),
                "hidden": net.hidden,
                "cap": net.born_hidden * MAX_WIDTH_FACTOR,
                "layers_added": net.residuals,
                "layers_cap": MAX_RESIDUALS,
                "err": None if not math.isfinite(g.err) else round(g.err, 4),
                "updates": g.updates,
                "events": g.events,
                "pruned": g.pruned,
                "next_stage": stage_lessons(g.events),
                "why_not": needs_growth(net, child.lessons) or "ينمو في نومته القادمة",
            }
        )
    return rows


__all__ = [
    "ERR_FLOOR",
    "MIN_UPDATES",
    "PLATEAU_WINDOWS",
    "PROBATION_GAIN",
    "PROBATION_UPDATES",
    "STAGE_BASE",
    "GrowthEvent",
    "NeuroState",
    "develop",
    "growable_nets",
    "needs_growth",
    "stage_lessons",
    "table",
]
