"""————— سجلُّ لياليه: ما يستهلكه وما يفعله والشاشةُ مطفأة (`core/nightlog.py`، 2026-10-01) —————

البندُ ٣٫١٠ من خطة ١ أكتوبر: «ثلاثُ ليالٍ: الخدمةُ مطفأة، تعمل بلا شاحن، على الشاحن — يُسجَّل نبضات/ساعة،
حقائق/ساعة، نومات/ليلة، أعلى حرارة». وكان القياسُ موكولاً إلى `dumpsys` وسطرِ الإشعار في `logcat` — فلا يقرؤه
الأبُ على جواله. فصار يُسجَّل هنا: صفٌّ في كلِّ نبضة، و**الليلةُ** امتدادٌ متّصلٌ والشاشةُ مطفأة على حالٍ واحدةٍ من
الشحن، لا يقصر عن نصف ساعة. وتُعرَض آخرُ لياليه في بطاقة «حياته على جوّالك» بالأرقام والهدفِ المكتوب في الخطة:
≤ ٢٪ في الساعة وهو وحده، ≤ ٥٪ وهو يتعلّم.

وهذا قياسٌ لا قرار: لا يُغيّر السجلُّ سياسةً ولا يختار فعلاً. ما يُقاس هنا هو ما يرفع به الأبُ «يعيش دائماً»
أو يُبقيها مطفأة — وهي مطفأةٌ حتى يُقاس.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .environment import THERMAL_CEILING, Environment

#: مفتاحُ التخزين — كـ`life_policy`
LIFE_LOG_KEY = "life_log"
#: سقفُ الصفوف المحفوظة: يومان بنبضةِ دقيقة — والأقدمُ يسقط
LOG_CAP = 2 * 24 * 60
#: امتدادٌ أقصر من هذا ليس ليلةً: إطفاءُ شاشةٍ عابر
NIGHT_MIN_S = 30 * 60
#: فجوةٌ بين نبضتين أطول من هذا تقطع الليلة: ماتت العملية بينهما
GAP_MAX_S = 60 * 60
#: الهدفان من الخطة (٣٫١٠): ٪ من البطارية في الساعة
TARGET_IDLE_PCT_H = 2.0
TARGET_STUDY_PCT_H = 5.0
#: كلُّ كم نبضةٍ يُكتب السجلُّ على القرص (وعند `flush` دائماً)
SAVE_EVERY = 10

THERMAL_AR: dict[int, str] = {
    0: "باردة",
    1: "خفيفة",
    2: "متوسطة",
    3: "شديدة",
    4: "حرجة",
    5: "طارئة",
    6: "إطفاء",
}


@dataclass(frozen=True, slots=True)
class Pulse:
    """نبضةٌ واحدة كما وقعت: متى، وحالُ الجهاز، وما فعل."""

    at_s: float
    battery: int
    charging: bool
    screen_on: bool
    thermal: int
    #: ما اختارت إرادتُه أو فعلته النافذة — بالعربية كما في `will.ACTIONS`
    action: str
    #: دروسُه التراكمية (`Zubair.lessons`) — الفرقُ بين طرفَي الليلة ما تعلّمه فيها
    lessons: int
    slept: bool
    reviewed: bool

    def to_row(self) -> list[Any]:
        return [
            round(self.at_s),
            self.battery,
            int(self.charging),
            int(self.screen_on),
            self.thermal,
            self.action,
            self.lessons,
            int(self.slept),
            int(self.reviewed),
        ]

    @staticmethod
    def from_row(row: Any) -> Pulse | None:
        if not isinstance(row, list) or len(row) != 9:
            return None
        try:
            return Pulse(
                at_s=float(row[0]),
                battery=max(0, min(100, int(row[1]))),
                charging=bool(row[2]),
                screen_on=bool(row[3]),
                thermal=max(0, int(row[4])),
                action=str(row[5]),
                lessons=max(0, int(row[6])),
                slept=bool(row[7]),
                reviewed=bool(row[8]),
            )
        except (TypeError, ValueError):
            return None

    def logcat(self) -> str:
        """سطرٌ واحد لـ`logcat` بوسم `zubair-life` — كما طلبت الخطة، لمن يقيس بـ`dumpsys` أيضاً."""
        return (
            f"battery={self.battery} charging={int(self.charging)} screen={int(self.screen_on)}"
            f" thermal={self.thermal} action={self.action or '-'} lessons={self.lessons}"
            f" slept={int(self.slept)} reviewed={int(self.reviewed)}"
        )


@dataclass(frozen=True, slots=True)
class Night:
    """امتدادٌ متّصلٌ والشاشةُ مطفأة على حالٍ واحدة من الشحن — بأرقامه."""

    start_s: float
    end_s: float
    charging: bool
    battery_start: int
    battery_end: int
    pulses: int
    lessons: int
    sleeps: int
    reviews: int
    max_thermal: int

    @property
    def hours(self) -> float:
        return max(0.0, (self.end_s - self.start_s) / 3600)

    @property
    def drain_pct_h(self) -> float | None:
        """٪ من البطارية في الساعة — ولا معنى له على الشاحن."""
        if self.charging or self.hours <= 0:
            return None
        return max(0, self.battery_start - self.battery_end) / self.hours

    @property
    def pulses_per_h(self) -> float:
        return self.pulses / self.hours if self.hours > 0 else 0.0

    @property
    def studied(self) -> bool:
        return self.lessons > 0

    @property
    def target_pct_h(self) -> float:
        return TARGET_STUDY_PCT_H if self.studied else TARGET_IDLE_PCT_H

    @property
    def within_target(self) -> bool | None:
        drain = self.drain_pct_h
        return None if drain is None else drain <= self.target_pct_h

    def to_dict(self) -> dict[str, Any]:
        return {
            "start_s": self.start_s,
            "end_s": self.end_s,
            "hours": round(self.hours, 2),
            "charging": self.charging,
            "battery_start": self.battery_start,
            "battery_end": self.battery_end,
            "drain_pct_h": None if self.drain_pct_h is None else round(self.drain_pct_h, 2),
            "pulses": self.pulses,
            "pulses_per_h": round(self.pulses_per_h, 1),
            "lessons": self.lessons,
            "sleeps": self.sleeps,
            "reviews": self.reviews,
            "max_thermal": self.max_thermal,
            "within_target": self.within_target,
        }

    def describe_ar(self) -> str:
        """سطرٌ للبطاقة: المدّةُ والشحنُ والاستهلاكُ والهدف، وما فعل."""
        hours = f"{self.hours:.1f} س"
        if self.charging:
            head = f"{hours} على الشاحن ({self.battery_start}٪ ← {self.battery_end}٪)"
        else:
            drain = self.drain_pct_h or 0.0
            mark = "✓" if self.within_target else "✗"
            head = (
                f"{hours} بلا شاحن ({self.battery_start}٪ ← {self.battery_end}٪): "
                f"{drain:.1f}٪ في الساعة — الهدف ≤ {self.target_pct_h:.0f}٪ {mark}"
            )
        did = [f"نبض {self.pulses}"]
        if self.lessons:
            did.append(f"تعلّم {self.lessons}")
        if self.sleeps:
            did.append(f"نام {self.sleeps}")
        if self.reviews:
            did.append(f"راجع {self.reviews}")
        if self.max_thermal >= THERMAL_CEILING:
            did.append(f"وبلغت الحرارةُ {THERMAL_AR.get(self.max_thermal, str(self.max_thermal))}")
        return head + "؛ " + "، ".join(did)


class NightLog:
    """الصفوفُ كما وقعت، وما يُستخرَج منها من ليالٍ. يُحفَظ تحت `LIFE_LOG_KEY` ويُقرأ بتسامح."""

    __slots__ = ("_unsaved", "rows")

    def __init__(self) -> None:
        self.rows: list[Pulse] = []
        self._unsaved = 0

    def add(self, pulse: Pulse) -> None:
        self.rows.append(pulse)
        if len(self.rows) > LOG_CAP:
            del self.rows[: len(self.rows) - LOG_CAP]
        self._unsaved += 1

    @property
    def due_save(self) -> bool:
        return self._unsaved >= SAVE_EVERY

    def dump(self) -> str:
        self._unsaved = 0
        return json.dumps({"rows": [p.to_row() for p in self.rows]}, ensure_ascii=False)

    @staticmethod
    def load(raw: Any) -> NightLog:
        log = NightLog()
        if isinstance(raw, (str, bytes)):
            try:
                raw = json.loads(raw)
            except ValueError:
                return log
        if not isinstance(raw, dict):
            return log
        rows = raw.get("rows")
        if isinstance(rows, list):
            for row in rows[-LOG_CAP:]:
                pulse = Pulse.from_row(row)
                if pulse is not None:
                    log.rows.append(pulse)
        return log

    def nights(self) -> list[Night]:
        """الليالي من الصفوف: الشاشةُ مطفأة، وحالُ الشحن واحد، ولا فجوةَ أطول من ساعة — وما قصر عن نصف ساعة ليس ليلة."""
        out: list[Night] = []
        run: list[Pulse] = []

        def close() -> None:
            if len(run) >= 2 and run[-1].at_s - run[0].at_s >= NIGHT_MIN_S:
                out.append(_night_of(run))
            run.clear()

        for pulse in self.rows:
            if not pulse.screen_on and (
                not run or (pulse.charging == run[-1].charging and pulse.at_s - run[-1].at_s <= GAP_MAX_S)
            ):
                run.append(pulse)
            else:
                close()
                if not pulse.screen_on:
                    run.append(pulse)
        close()
        return out

    def last_nights(self, count: int = 3) -> list[Night]:
        return self.nights()[-count:]

    def describe_ar(self, count: int = 3) -> list[str]:
        return [n.describe_ar() for n in reversed(self.last_nights(count))]


def _night_of(run: list[Pulse]) -> Night:
    first, last = run[0], run[-1]
    return Night(
        start_s=first.at_s,
        end_s=last.at_s,
        charging=first.charging,
        battery_start=first.battery,
        battery_end=last.battery,
        pulses=len(run),
        lessons=max(0, last.lessons - first.lessons),
        sleeps=sum(1 for p in run if p.slept),
        reviews=sum(1 for p in run if p.reviewed),
        max_thermal=max(p.thermal for p in run),
    )


def pulse_of(
    env: Environment, *, at_s: float, action: str, lessons: int, slept: bool, reviewed: bool
) -> Pulse:
    """صفٌّ من بيئة النبضة وما فعل فيها."""
    return Pulse(
        at_s=at_s,
        battery=env.battery,
        charging=env.charging,
        screen_on=env.screen_on,
        thermal=env.thermal,
        action=action,
        lessons=lessons,
        slept=slept,
        reviewed=reviewed,
    )


__all__ = [
    "GAP_MAX_S",
    "LIFE_LOG_KEY",
    "LOG_CAP",
    "NIGHT_MIN_S",
    "SAVE_EVERY",
    "TARGET_IDLE_PCT_H",
    "TARGET_STUDY_PCT_H",
    "Night",
    "NightLog",
    "Pulse",
    "pulse_of",
]
