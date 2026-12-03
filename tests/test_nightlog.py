"""————— سجلُّ لياليه (`core/nightlog.py`): القياسُ الذي يرفع به الأبُ «يعيش دائماً» أو يُبقيها مطفأة —————

البندُ ٣٫١٠ من خطة ١ أكتوبر. يُختبَر جدولاً: صفوفٌ تدخل، وليالٍ بأرقامها تخرج — ولا يُغيّر السجلُّ سياسةً ولا فعلاً.
"""

from __future__ import annotations

import json

from zubair.brain.core import nightlog as nl
from zubair.brain.core.environment import Environment

H = 3600.0


def _pulse(
    at_s: float, battery: int, *, charging: bool = False, screen_on: bool = False, **over: object
) -> nl.Pulse:
    base: dict[str, object] = {
        "at_s": at_s,
        "battery": battery,
        "charging": charging,
        "screen_on": screen_on,
        "thermal": 0,
        "action": "يفكّر",
        "lessons": 0,
        "slept": False,
        "reviewed": False,
    }
    base.update(over)
    return nl.Pulse(**base)  # type: ignore[arg-type]


def _night(
    log: nl.NightLog, start: float, hours: float, battery_from: int, battery_to: int, **over: object
) -> None:
    pulses = int(hours * 60)
    for i in range(pulses + 1):
        frac = i / pulses
        log.add(
            _pulse(start + frac * hours * H, round(battery_from + (battery_to - battery_from) * frac), **over)
        )


def test_ليلةٌ_بلا_شاحن_تُحسَب_بالاستهلاك_في_الساعة_والهدفُ_هدفُ_الخطة() -> None:
    log = nl.NightLog()
    _night(log, 0, 6, 80, 68)
    nights = log.nights()
    assert len(nights) == 1
    night = nights[0]
    assert night.hours == 6 and night.battery_start == 80 and night.battery_end == 68
    assert (
        night.drain_pct_h == 2.0
        and night.target_pct_h == nl.TARGET_IDLE_PCT_H
        and night.within_target is True
    )
    assert round(night.pulses_per_h) == 60 and not night.studied
    assert "2.0٪ في الساعة" in night.describe_ar() and "✓" in night.describe_ar()


def test_وليلةٌ_تعلّم_فيها_هدفُها_خمسة_وتُحصى_دروسُها_ونوماتُه_ومراجعاتُه() -> None:
    log = nl.NightLog()
    for i in range(61):
        log.add(
            _pulse(
                i * 60.0,
                90 - i // 20,
                action="يتعلّم" if i % 10 == 5 else "يفكّر",
                lessons=i // 10,
                slept=(i == 30),
                reviewed=(i == 50),
                thermal=2 if i == 40 else 0,
            )
        )
    night = log.nights()[0]
    assert night.lessons == 6 and night.sleeps == 1 and night.reviews == 1 and night.max_thermal == 2
    assert night.studied and night.target_pct_h == nl.TARGET_STUDY_PCT_H and night.within_target is True
    said = night.describe_ar()
    assert "تعلّم 6" in said and "نام 1" in said and "راجع 1" in said and "الحرارةُ متوسطة" in said


def test_الشاحنُ_يفصل_ليلةً_عن_ليلة_ولا_استهلاكَ_عليه() -> None:
    log = nl.NightLog()
    _night(log, 0, 2, 50, 46)
    _night(log, 2 * H + 60, 3, 46, 90, charging=True)
    nights = log.nights()
    assert [n.charging for n in nights] == [False, True]
    assert nights[1].drain_pct_h is None and nights[1].within_target is None
    assert "على الشاحن" in nights[1].describe_ar() and "في الساعة" not in nights[1].describe_ar()


def test_إطفاءُ_شاشةٍ_عابرٌ_ليس_ليلةً_والشاشةُ_المفتوحة_تقطعها_والفجوةُ_الطويلة_كذلك() -> None:
    log = nl.NightLog()
    _night(log, 0, 0.25, 70, 70)  # ربعُ ساعة: لا
    assert log.nights() == []
    log = nl.NightLog()
    _night(log, 0, 1, 70, 68)
    log.add(_pulse(1 * H + 60, 68, screen_on=True))
    _night(log, 1 * H + 120, 1, 68, 66)
    assert len(log.nights()) == 2, "الشاشةُ المفتوحة بينهما تجعلهما ليلتين"
    log = nl.NightLog()
    _night(log, 0, 1, 70, 68)
    _night(log, 1 * H + 2 * nl.GAP_MAX_S, 1, 60, 58)  # ماتت العملية ساعتين
    assert len(log.nights()) == 2 and log.nights()[1].battery_start == 60


def test_السجلُّ_يُحفَظ_ويُقرأ_بتسامح_وله_سقف() -> None:
    log = nl.NightLog()
    for i in range(nl.LOG_CAP + 50):
        log.add(_pulse(i * 60.0, 50))
    assert len(log.rows) == nl.LOG_CAP and log.rows[0].at_s == 50 * 60.0
    again = nl.NightLog.load(log.dump())
    assert len(again.rows) == nl.LOG_CAP and again.rows[-1] == log.rows[-1]
    assert nl.NightLog.load("ليس json").rows == [] and nl.NightLog.load(None).rows == []
    broken = nl.NightLog.load(
        json.dumps({"rows": [[1, 50, 0, 0, 0, "x", 0, 0, 0], [1, 2], "لا", [1, "لا", 0, 0, 0, "", 0, 0, 0]]})
    )
    assert len(broken.rows) == 1
    assert nl.Pulse.from_row([1, 500, 0, 0, 0, "", -3, 0, 0]).battery == 100  # type: ignore[union-attr]


def test_الكتابةُ_كلَّ_عشر_نبضات_وصفٌّ_من_البيئة_وسطرُ_logcat() -> None:
    log = nl.NightLog()
    env = Environment.parse('{"battery": 42, "charging": true, "screen_on": false, "thermal": 1}')
    for i in range(nl.SAVE_EVERY - 1):
        log.add(nl.pulse_of(env, at_s=float(i), action="ينام", lessons=3, slept=True, reviewed=False))
        assert not log.due_save
    log.add(nl.pulse_of(env, at_s=9.0, action="", lessons=3, slept=False, reviewed=True))
    assert log.due_save
    log.dump()
    assert not log.due_save
    assert log.rows[-1].battery == 42 and log.rows[-1].charging and not log.rows[-1].screen_on
    assert (
        log.rows[-1].logcat()
        == "battery=42 charging=1 screen=0 thermal=1 action=- lessons=3 slept=0 reviewed=1"
    )


def test_آخرُ_الليالي_الأحدثُ_أوّلاً_وبلا_ليلةٍ_لا_شيء() -> None:
    log = nl.NightLog()
    assert log.describe_ar() == []
    # ثلاثُ ساعاتٍ بين ليلةٍ وليلة: فجوةٌ أطول من ساعةٍ تقطع
    _night(log, 0, 1, 90, 88)
    _night(log, 3 * H, 1, 80, 70)
    _night(log, 6 * H, 1, 60, 59)
    _night(log, 9 * H, 1, 40, 39)
    said = log.describe_ar(3)
    assert len(said) == 3 and "40٪ ← 39٪" in said[0] and "80٪ ← 70٪" in said[2]
    assert "90٪" not in "".join(said)
