"""————— بيئتُه على الجوال: البطارية والشبكة والشاشة والحرارة، وما تُجيزه (2026-10-01) —————

طلبُ صاحب المشروع: «يعمل دائماً على تدريب نفسه في جوالي» و«تسريع التعلّم». وحياةُ زبير
(`web/app.py:_life_loop`) كانت تموت بإطفاء الشاشة لأن لا خدمةَ تحميها، وتتعلّم بوتيرةٍ واحدة
لا تعرف أهو على الشاحن أم على بطاريةٍ تنفد. فصار له هنا **عينٌ على جهازه** وسياسةٌ معلَنة.

——— قاعدةُ «تعلّم الآلة أوّلاً» وهذا الملف ———

كلُّ ما هنا من البند الثالث في القاعدة (`CLAUDE.md`): **أدبٌ وأمانٌ وبطارية — قواعدُ ظاهرة لا
تُتعلَّم**. فلا شبكةَ هنا بقصد: دماغٌ يتعلّم أن يستنزف بطاريةَ أبيه ليس ذكاءً. وما **يختاره** هو —
أن يتعلّم أو ينام أو يفكّر — يبقى لإرادته (`core/will.py`)؛ وهذه السياسةُ تقول له فقط ما
**يُتاح** له الآن وبأيّ وتيرة.

——— من أين تجيء الأرقام ———

`DeviceState.kt` (جسرٌ على نمط `LifeNotice`/`HexagonRecall`) يعيد JSON يُقرأ هنا كلَّ نبضة.
وخارج أندرويد لا جسرَ فتُقرأ بيئةٌ **افتراضيةٌ آمنة** تُبقي سلوكَ الحاسوب والاختبارات كما كان:
كلُّ شيءٍ مسموح، والنبضةُ دقيقة، ولا نافذةَ صيانة.

——— والعتباتُ مكتوبةٌ لا مخبَّأة ———

ثوابتُ هذا الملف اختيارٌ بالمعقول **لم يُقَس على S25 بعد**؛ قياسُها هو البند ٣٫١٠ من خطة
١ أكتوبر (بطارية/ساعة في ثلاث ليالٍ) — فمن غيّرها فليقس.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from typing import Any

#: مفتاحُ ما يختاره الأب في التخزين (كـ`VOICE_OFF_KEY`): يُقرأ من Kotlin أيضاً (`LifeSettings.kt` يقرأ
#: الملفَّ `life_policy.json` في مجلّد التطبيق) فلا يُغيَّر اسمُه وحده
LIFE_SETTINGS_KEY = "life_policy"

#: الصنفُ الذي يحمل جسرَ حال الجهاز في تطبيق أندرويد — انظر DeviceState.kt
DEVICE_STATE_CLASS = "com.basil.zubair.DeviceState"

# ————— عتباتُ البطارية (٪) —————

#: دون هذا لا يتعلّم من الشبكة إلا على الشاحن: طلبُ الشبكة أغلى ما يفعله
STUDY_BATTERY_FLOOR = 30
#: دون هذا لا ينام: النومُ حسابٌ طويل على المعالج
SLEEP_BATTERY_FLOOR = 15
#: دون هذا لا يراجع نفسه بلا شاحن: المراجعةُ نسخةٌ كاملة من الدماغ وامتحان
REVIEW_BATTERY_FLOOR = 50
#: دون هذا تُطوَّل النبضةُ إلى ربع ساعة: يبقى حيّاً ولا يفعل شيئاً يُذكر
CRITICAL_BATTERY = 15

# ————— الحرارة (`PowerManager.THERMAL_STATUS_*`): ٠ لا شيء، ١ خفيفة، ٢ متوسطة، ٣ شديدة… —————

#: من هذه فما فوق لا شبكةَ ولا نوم
THERMAL_CEILING = 2

# ————— النبضة (ثوانٍ) —————

PULSE_S = 60.0
#: دون `STUDY_BATTERY_FLOOR` بلا شاحن
PULSE_LOW_S = 300.0
#: دون `CRITICAL_BATTERY`
PULSE_CRITICAL_S = 900.0

# ————— فترةُ ما بين تعلّمَين من الشبكة (ثوانٍ) — تسريعُ التعلّم —————

#: على البطارية: عشرُ دقائق كما في `core/will.py:STUDY_GAP_S` — قاعدةُ بطارية
STUDY_GAP_S = 10 * 60.0
#: وعلى الشاحن أو Wi‑Fi وبطاريةٍ ممتلئة: دقيقتان. علّةُ العشر كانت البطاريةَ، وعلى الشاحن لا علّة
STUDY_GAP_FAST_S = 2 * 60.0
#: بطاريةٌ تُعدّ ممتلئةً للتسريع بلا شاحن (على Wi‑Fi وحده)
FULL_BATTERY = 70

# ————— نافذةُ الصيانة —————

#: كم يغيب الأبُ (لا كتابة) قبل أن تُفتح النافذة والجوالُ على الشاحن والشاشةُ مطفأة
MAINTENANCE_IDLE_S = 10 * 60.0
#: أقلُّ ما بين نومتَي صيانة
MAINTENANCE_SLEEP_GAP_S = 30 * 60.0
#: أقلُّ دروسٍ بلا نوم تستحقّ نومةَ صيانة
MAINTENANCE_SLEEP_LESSONS = 10


def _finite(x: Any, fallback: float) -> float:
    if isinstance(x, bool):
        return float(x)
    if isinstance(x, (int, float)) and math.isfinite(x):
        return float(x)
    return fallback


def _flag(x: Any, fallback: bool) -> bool:
    if isinstance(x, bool):
        return x
    if isinstance(x, (int, float)) and math.isfinite(x):
        return x != 0
    if isinstance(x, str):
        lowered = x.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return fallback


@dataclass(frozen=True, slots=True)
class Environment:
    """حالُ الجهاز كما قرأه الجسر — أو كما يُفترض خارج الجوال."""

    #: أجاب الجسرُ فعلاً؟ وإلا فهذه بيئةٌ افتراضية والقراءةُ لا تُعرَض رقماً للأب
    known: bool
    #: ٠..١٠٠
    battery: int
    charging: bool
    screen_on: bool
    #: الشبكةُ الحاضرة مدفوعةٌ (بيانات الجوال)؟
    metered: bool
    online: bool
    #: `PowerManager.THERMAL_STATUS_*`
    thermal: int
    #: وضعُ السكون (Doze)
    idle: bool

    @staticmethod
    def unknown() -> Environment:
        """خارجُ الجوال: كلُّ شيءٍ مسموح، والشاشةُ «مفتوحة» فلا نافذةَ صيانة — سلوكُ الحاسوب كما كان."""
        return Environment(
            known=False,
            battery=100,
            charging=False,
            screen_on=True,
            metered=False,
            online=True,
            thermal=0,
            idle=False,
        )

    @staticmethod
    def parse(raw: Any) -> Environment:
        """يقرأ JSON الجسر، ويتسامح مع الناقص والفاسد: ما لا يُقرأ يُفترض على الجانب الآمن."""
        if isinstance(raw, (str, bytes)):
            try:
                raw = json.loads(raw)
            except ValueError:
                return Environment.unknown()
        if not isinstance(raw, dict):
            return Environment.unknown()
        battery = int(max(0.0, min(100.0, _finite(raw.get("battery"), 100.0))))
        return Environment(
            known=True,
            battery=battery,
            charging=_flag(raw.get("charging"), False),
            screen_on=_flag(raw.get("screen_on"), True),
            # الناقصُ يُقرأ «مدفوعاً»: خطأُ الافتراض هنا يكلّف الأبَ باقته
            metered=_flag(raw.get("metered"), True),
            online=_flag(raw.get("online"), False),
            thermal=int(max(0.0, _finite(raw.get("thermal"), 0.0))),
            idle=_flag(raw.get("idle"), False),
        )

    def describe_ar(self) -> str:
        """سطرٌ يقرؤه الأب في البطاقة والإشعار."""
        if not self.known:
            return "على الحاسوب — لا بطاريةَ تُقاس"
        parts = [f"البطارية {self.battery}٪" + (" وعلى الشاحن" if self.charging else "")]
        if not self.online:
            parts.append("بلا إنترنت")
        elif self.metered:
            parts.append("على بيانات الجوال")
        else:
            parts.append("على Wi‑Fi")
        if self.thermal >= THERMAL_CEILING:
            parts.append("والجهازُ حارّ")
        if not self.screen_on:
            parts.append("والشاشةُ مطفأة")
        return "، ".join(parts)


def read_environment() -> Environment:
    """يسأل الجسرَ عن حال الجهاز — أو يعيد البيئةَ الافتراضية خارج أندرويد أو إن تعثّر الجسر."""
    try:
        from java import jclass  # type: ignore[import-not-found]
    except ImportError:
        return Environment.unknown()
    try:
        return Environment.parse(str(jclass(DEVICE_STATE_CLASS).snapshot()))
    except Exception:
        return Environment.unknown()


@dataclass(slots=True)
class LifeSettings:
    """ما يختاره الأب في بطاقة «حياته على جوّالك» — ويُقرأ الملفُّ نفسُه من Kotlin."""

    #: «يعيش دائماً»: خدمةٌ أمامية تُبقيه حيّاً والشاشةُ مطفأة، وتعود مع إقلاع الجهاز. افتراضُه لا حتى يُقاس
    always: bool = False
    #: «يتعلّم على بيانات الجوال»: افتراضُه لا — الباقةُ مالُ الأب
    cellular: bool = False

    def dump(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @staticmethod
    def load(raw: Any) -> LifeSettings:
        """والفاسدُ يُقرأ افتراضاً: خدمةٌ لا تُفعَّل من ملفٍّ معطوب."""
        if isinstance(raw, (str, bytes)):
            try:
                raw = json.loads(raw) if raw else {}
            except ValueError:
                return LifeSettings()
        if not isinstance(raw, dict):
            return LifeSettings()
        return LifeSettings(
            always=raw.get("always") is True,
            cellular=raw.get("cellular") is True,
        )


@dataclass(frozen=True, slots=True)
class Policy:
    """ما تُجيزه البيئةُ الآن — تُحسَب كلَّ نبضة ولا تُحفَظ."""

    #: أيطلب الشبكةَ للتعلّم؟
    can_study: bool
    #: أينام (حسابٌ طويل)؟
    can_sleep: bool
    #: أيراجع نفسه (الدبقيّات: أثقلُ نبضة — نسخةٌ من الدماغ وامتحان)؟ شاحنٌ أو ≥ `REVIEW_BATTERY_FLOOR`
    can_review: bool
    #: كم بين نبضتَي حياة
    pulse_s: float
    #: كم بين تعلّمَين من الشبكة في إرادته
    study_gap_s: float
    #: على الشاحن والشاشةُ مطفأة والأبُ غائب: يدرس وحده وينام
    maintenance: bool
    #: ما يمنع التعلّمَ الآن بالعربية — فارغٌ إن لم يمنع شيء
    blocked_ar: str

    @staticmethod
    def permissive() -> Policy:
        return Policy(
            can_study=True,
            can_sleep=True,
            can_review=True,
            pulse_s=PULSE_S,
            study_gap_s=STUDY_GAP_S,
            maintenance=False,
            blocked_ar="",
        )


def policy_for(env: Environment, settings: LifeSettings, idle_s: float) -> Policy:
    """السياسةُ من البيئة واختيارات الأب وغيابه. وخارجُ الجوال (`known=False`) تعيد ما كان: كلُّ شيءٍ مسموح."""
    if not env.known:
        return Policy.permissive()

    blocked: list[str] = []
    if not env.online:
        blocked.append("لا إنترنت")
    elif env.metered and not settings.cellular:
        blocked.append("على بيانات الجوال ولم تأذن")
    if not env.charging and env.battery < STUDY_BATTERY_FLOOR:
        blocked.append(f"البطارية {env.battery}٪")
    if env.thermal >= THERMAL_CEILING:
        blocked.append("الجهازُ حارّ")
    can_study = not blocked

    can_sleep = (env.charging or env.battery >= SLEEP_BATTERY_FLOOR) and env.thermal < THERMAL_CEILING
    can_review = (env.charging or env.battery >= REVIEW_BATTERY_FLOOR) and env.thermal < THERMAL_CEILING

    if not env.charging and env.battery < CRITICAL_BATTERY:
        pulse = PULSE_CRITICAL_S
    elif not env.charging and env.battery < STUDY_BATTERY_FLOOR:
        pulse = PULSE_LOW_S
    else:
        pulse = PULSE_S

    # تسريعُ التعلّم: على الشاحن، أو على Wi‑Fi وبطاريةٍ ممتلئة — علّةُ العشر دقائق كانت البطاريةَ وحدها
    fast = env.charging or (env.battery >= FULL_BATTERY and not env.metered)
    study_gap = STUDY_GAP_FAST_S if fast and can_study else STUDY_GAP_S

    maintenance = env.charging and not env.screen_on and idle_s >= MAINTENANCE_IDLE_S and can_study

    return Policy(
        can_study=can_study,
        can_sleep=can_sleep,
        can_review=can_review,
        pulse_s=pulse,
        study_gap_s=study_gap,
        maintenance=maintenance,
        blocked_ar="، ".join(blocked),
    )


def sleep_cycles(lessons_since_sleep: int, *, floor: int = 2, ceiling: int = 4) -> int:
    """كم دورةَ نومٍ تستحقّها دروسُه: دورةٌ لكل عشرة دروس، بين اثنتين (ما كان) وأربع (زرُّ «نام»)."""
    wanted = math.ceil(max(0, int(lessons_since_sleep)) / 10)
    return max(floor, min(ceiling, wanted))


__all__ = [
    "CRITICAL_BATTERY",
    "DEVICE_STATE_CLASS",
    "FULL_BATTERY",
    "LIFE_SETTINGS_KEY",
    "MAINTENANCE_IDLE_S",
    "MAINTENANCE_SLEEP_GAP_S",
    "MAINTENANCE_SLEEP_LESSONS",
    "PULSE_CRITICAL_S",
    "PULSE_LOW_S",
    "PULSE_S",
    "REVIEW_BATTERY_FLOOR",
    "SLEEP_BATTERY_FLOOR",
    "STUDY_BATTERY_FLOOR",
    "STUDY_GAP_FAST_S",
    "STUDY_GAP_S",
    "THERMAL_CEILING",
    "Environment",
    "LifeSettings",
    "Policy",
    "policy_for",
    "read_environment",
    "sleep_cycles",
]
