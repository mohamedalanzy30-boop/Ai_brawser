"""————— بيئتُه على الجوال وسياستُها (`core/environment.py`) —————

طلبُ الأب: «يعمل دائماً على تدريب نفسه في جوالي» و«تسريع التعلّم». والسياسةُ قواعدُ بطاريةٍ ظاهرة (البند الثالث من
قاعدة «تعلّم الآلة أوّلاً») فتُختبَر جدولاً: بيئةٌ تدخل، وإجازةٌ تخرج. وخارجُ الجوال يجب أن يبقى كلُّ شيءٍ كما كان —
وهذا أوّلُ ما يُحرَس: الحاسوبُ والاختباراتُ لا يعرفان بطاريةً.
"""

from __future__ import annotations

import json

import pytest

from zubair.brain.core import environment as env
from zubair.brain.core.will import ALONE, NEAR, SLEEP_ACT, STUDY, Will


def _device(**over: object) -> env.Environment:
    base = {
        "battery": 80,
        "charging": False,
        "screen_on": True,
        "metered": False,
        "online": True,
        "thermal": 0,
        "idle": False,
    }
    base.update(over)
    return env.Environment.parse(json.dumps(base))


def test_خارج_الجوال_كلُّ_شيءٍ_مسموح_كما_كان() -> None:
    policy = env.policy_for(env.Environment.unknown(), env.LifeSettings(), idle_s=0.0)
    assert policy == env.Policy.permissive()
    assert policy.can_study and policy.can_sleep and not policy.maintenance
    assert policy.pulse_s == env.PULSE_S and policy.study_gap_s == env.STUDY_GAP_S


def test_الفاسدُ_والناقصُ_يُقرآن_على_الجانب_الآمن() -> None:
    assert env.Environment.parse("ليس json") == env.Environment.unknown()
    assert env.Environment.parse([1, 2]) == env.Environment.unknown()
    sparse = env.Environment.parse("{}")
    assert sparse.known and sparse.battery == 100 and sparse.metered and not sparse.online
    assert env.Environment.parse('{"battery": "x", "charging": "yes"}').battery == 100
    assert env.Environment.parse('{"battery": 250}').battery == 100
    assert env.Environment.parse('{"battery": -4}').battery == 0


@pytest.mark.parametrize(
    ("device", "cellular", "study", "blocked"),
    [
        (dict(), False, True, ""),
        (dict(online=False), False, False, "لا إنترنت"),
        (dict(metered=True), False, False, "على بيانات الجوال ولم تأذن"),
        (dict(metered=True), True, True, ""),
        (dict(battery=29), False, False, "البطارية 29٪"),
        (dict(battery=29, charging=True), False, True, ""),
        (dict(thermal=env.THERMAL_CEILING), False, False, "الجهازُ حارّ"),
    ],
)
def test_متى_يتعلّم_من_الشبكة(device: dict[str, object], cellular: bool, study: bool, blocked: str) -> None:
    policy = env.policy_for(_device(**device), env.LifeSettings(cellular=cellular), idle_s=0.0)
    assert policy.can_study is study
    assert policy.blocked_ar == blocked


def test_النومُ_حسابٌ_لا_شبكة_فيُمنع_دون_أرضيته_وحدها() -> None:
    settings = env.LifeSettings()
    assert env.policy_for(_device(online=False), settings, 0.0).can_sleep, "بلا إنترنت ينام"
    assert not env.policy_for(_device(battery=env.SLEEP_BATTERY_FLOOR - 1), settings, 0.0).can_sleep
    assert env.policy_for(_device(battery=5, charging=True), settings, 0.0).can_sleep, "على الشاحن ينام"
    assert not env.policy_for(_device(thermal=env.THERMAL_CEILING), settings, 0.0).can_sleep


def test_النبضةُ_تتباطأ_كلّما_نفدت_البطارية() -> None:
    settings = env.LifeSettings()
    assert env.policy_for(_device(battery=80), settings, 0.0).pulse_s == env.PULSE_S
    assert env.policy_for(_device(battery=25), settings, 0.0).pulse_s == env.PULSE_LOW_S
    assert env.policy_for(_device(battery=10), settings, 0.0).pulse_s == env.PULSE_CRITICAL_S
    assert env.policy_for(_device(battery=10, charging=True), settings, 0.0).pulse_s == env.PULSE_S


def test_تسريعُ_التعلّم_على_الشاحن_أو_ممتلئاً_على_Wi_Fi() -> None:
    settings = env.LifeSettings()
    assert env.policy_for(_device(battery=50), settings, 0.0).study_gap_s == env.STUDY_GAP_S
    assert env.policy_for(_device(battery=50, charging=True), settings, 0.0).study_gap_s == env.STUDY_GAP_FAST_S
    assert env.policy_for(_device(battery=env.FULL_BATTERY), settings, 0.0).study_gap_s == env.STUDY_GAP_FAST_S
    # ممتلئٌ لكن على بيانات الجوال: لا تسريعَ بلا إذن (ولا تعلّمَ أصلاً)
    fast_but_metered = env.policy_for(_device(battery=90, metered=True), settings, 0.0)
    assert fast_but_metered.study_gap_s == env.STUDY_GAP_S and not fast_but_metered.can_study


def test_نافذةُ_الصيانة_شاحنٌ_وشاشةٌ_مطفأة_وأبٌ_غائب() -> None:
    settings = env.LifeSettings()
    night = _device(charging=True, screen_on=False)
    assert env.policy_for(night, settings, env.MAINTENANCE_IDLE_S).maintenance
    assert not env.policy_for(night, settings, env.MAINTENANCE_IDLE_S - 1).maintenance, "غاب أقلّ من المدّة"
    assert not env.policy_for(_device(charging=True, screen_on=True), settings, 1e9).maintenance, "الشاشة مفتوحة"
    assert not env.policy_for(_device(charging=False, screen_on=False), settings, 1e9).maintenance, "بلا شاحن"
    assert not env.policy_for(
        _device(charging=True, screen_on=False, online=False), settings, 1e9
    ).maintenance, "بلا إنترنت لا درس"


def test_اختياراتُ_الأب_تُحفَظ_وتُقرأ_ولا_يُفعَّل_شيءٌ_من_ملفٍّ_فاسد() -> None:
    chosen = env.LifeSettings(always=True, cellular=True)
    again = env.LifeSettings.load(chosen.dump())
    assert again == chosen
    assert env.LifeSettings.load(None) == env.LifeSettings()
    assert env.LifeSettings.load("{{ليس json") == env.LifeSettings()
    assert env.LifeSettings.load('{"always": "true"}') == env.LifeSettings(), "النصّ «true» ليس إذناً"
    assert env.LifeSettings.load('{"always": 1}') == env.LifeSettings(), "والرقمُ ليس إذناً"


def test_دوراتُ_النوم_بقدر_دروسه_بين_اثنتين_وأربع() -> None:
    assert env.sleep_cycles(0) == 2
    assert env.sleep_cycles(12) == 2
    assert env.sleep_cycles(25) == 3
    assert env.sleep_cycles(40) == 4
    assert env.sleep_cycles(400) == 4
    assert env.sleep_cycles(-3) == 2


def test_وصفُ_البيئة_بالعربية() -> None:
    assert "لا بطاريةَ" in env.Environment.unknown().describe_ar()
    said = _device(battery=42, charging=True, metered=True, screen_on=False).describe_ar()
    assert "42٪" in said and "الشاحن" in said and "بيانات الجوال" in said and "مطفأة" in said


# ————— ما تمرّره السياسةُ إلى إرادته —————

MINUTE = 60_000.0


def test_فترةُ_التعلّم_في_إرادته_تأتي_من_السياسة() -> None:
    will = Will(seed=1)
    will.studied(0.0)
    slow = will.sense(3 * MINUTE, where=ALONE, hunger=0.5, lessons_since_sleep=0, can_study=True)
    assert not slow.can_study, "بعد ثلاث دقائق على فترة عشرٍ: لا"
    fast = will.sense(
        3 * MINUTE, where=ALONE, hunger=0.5, lessons_since_sleep=0, can_study=True, study_gap_s=env.STUDY_GAP_FAST_S
    )
    assert fast.can_study and STUDY in will.options(fast), "وعلى فترة دقيقتين: نعم"


def test_ولا_ينام_إن_منعته_بطاريتُه_ولو_كان_ناعساً_وحده() -> None:
    will = Will(seed=1)
    tired = will.sense(MINUTE, where=ALONE, hunger=0.1, lessons_since_sleep=40, can_study=False)
    assert SLEEP_ACT in will.options(tired)
    forbidden = will.sense(2 * MINUTE, where=ALONE, hunger=0.1, lessons_since_sleep=40, can_study=False, can_sleep=False)
    assert SLEEP_ACT not in will.options(forbidden)
    near = will.sense(3 * MINUTE, where=NEAR, hunger=0.1, lessons_since_sleep=40, can_study=False)
    assert SLEEP_ACT not in will.options(near), "ولا ينام ومحدِّثُه معه — كما كان"
