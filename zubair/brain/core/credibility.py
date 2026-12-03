"""————— صدقُ المصادر: يحسب أخطاءَ كلِّ مصدرٍ بنفسه (2026-09-24) —————

طلبُ صاحب المشروع: «مع إضافةٍ لنفسه يحسب الأخطاءَ وغيرَه من منطق المصادر عبر الويب». فلكلِّ
مصدرٍ يتعلّم منه (ويكيبيديا، «المعرفة»، النموذجُ على الويب، وكلُّ موقعٍ يزحف عليه) سجلٌّ:

 * **ما أخذ منه**: حقائقُ حفظها منه (`claims`).
 * **ما صدّقه غيرُه**: شهد له مصدرٌ من نوعٍ آخر بالجنس نفسه، أو مدح المحدِّثُ جواباً بُني عليه
   (`confirmed`).
 * **ما نازعه فيه غيرُه**: قال الشاهدُ جنساً آخر (`disputed`) — ولا يُعرَف أيُّهما المخطئ، فيُحسَب
   على الاثنين **نصفَ خطأ**.
 * **ما صُحِّح**: صحّح المحدِّثُ جواباً بُني على حقيقةٍ أُخذت منه (`corrected`) — خطأٌ كامل مؤكَّد.
 * **ما أسقط**: طلبٌ لم يُجب عنه (مهلةٌ، ٥٠٢، انقطاع) من كل ما طُلب منه (`failures`/`requests`).

ومنها رقمان: **الصدق** `(confirmed + 1) / (confirmed + disputed/2 + corrected + 2)` — تقديرُ بيتا
بأوّليّةٍ محايدة، فالمصدرُ الجديد ٥٠٪ لا مئة ولا صفر — و**الحضور** `1 − failures/requests`.

والصدقُ **يحكم** لا يُعرَض فقط: مصدرٌ صار له ما يكفي من الشواهد (`MIN_OBSERVATIONS`) وصدقُه دون
`DISTRUST` لا يُحفَظ منه شيءٌ بلا شاهد ولو كان جنسُه معروفاً (`Zubair.autonomous_accepts`).

**والشهادةُ نفسُها توزَن بصدق الشاهد** (2026-10-13، بقرار صاحب المشروع): كان أيُّ شاهدٍ وافق — والنموذجُ على الويب
(pollinations) أكثرُهم شهادةً — بوّابةً تُجيز حفظ جنسٍ لا يعرفه، أيّاً كان سجلُّه. فصار ما يُجيز الحفظَ **`vouched`**: وزنُ كلِّ
شاهدٍ صدقُه المتعلَّم (`weight`: بيتا أعلاه، ٠٫٥ لمن لم يُختبَر، والأبُ ١)، ويُجمَع الشهودُ جمعَ احتمالاتٍ مستقلّة
`1 − Π(1 − wᵢ)`، ويُجاز ما بلغ `VOUCH`. فدماغٌ وليد يحكم كما كان حرفاً (شاهدٌ لم يُختبَر = ٠٫٥ = العتبة)، وشاهدٌ نازعه غيرُه
أو صحّح المحدِّثُ ما شهد عليه يهبط وزنُه فلا تكفي شهادتُه وحدها — ويكفي معه شاهدٌ ثانٍ.

بايثون خالص؛ ويُحفَظ في لقطة الدماغ. ولا يمسّ مصدرَ الحقيقة في الجداري (`taught_by`)، فكلُّ ما
أُخذ من الويب يبقى «المقروء» — وهذا السجلُّ يعرف **من أين** قُرئ.

————— ثقةٌ تشبه ثقة الطفل (2026-10-16، المرحلة ٢ من `docs/mechanisms-phase0.md`) —————

قِيس على دماغ الأب أن الصدق المحسوب أعلاه دفن المصادر الثلاثة في ٠٫٠٢–٠٫٠٣ بعد ألفٍ وسبعمئة «نزاع»، لأن النزاع كان
**لفظيّاً** (لفظا جنسٍ مختلفان) و**متماثلاً** (نصفُ خطأٍ على كلٍّ أيّاً كان أوثق) و**أبديّاً** (لا ساعة). فصار:

 * **النزاعُ تنافٍ مُثبَت** (`sources.relate_genera`): الجنسُ نفسُه أو أعلى منه أو أدنى فيما يعرف = **توافقٌ يعزّز الطرفين**،
   وجنسان يعرفهما بلا صلة = تنافٍ، وما لا يعرفه = لا شيء.
 * **الخطأُ يُقسَم بالثقة**: في التنافي خطأٌ واحد يُقسَم بينهما، ونصيبُ كلٍّ منه **ثقةُ مخالفه** نسبةً إلى مجموع ثقتيهما — فمن
   خالفه مصدرٌ أوثقُ منه خسر أكثر. والتصديقُ يُكسِب كلّاً منهما **وزنَ الآخر**. والأبُ وزنُه واحد: مدحُه تصديقٌ كامل وتصحيحُه خطأٌ كامل.
 * **الشاهدُ يخفت بالزمن** (`EVIDENCE_HALF_LIFE_MS`): كلُّ ما شُهد به يتلاشى نحو الأوّليّة المحايدة، فلا مصدرَ يُدفَن في الصفر
   إلى الأبد ولا يُرفَع إلى اليقين بماضٍ بعيد — والتوافقُ الجديد يستردّ ثقته أسرعَ من أن يتلاشى.
 * **الثقةُ لمصدرٍ في مجال** (`domain`): جذرُ سلسلة «جنس» للجنس الذي قاله (`Zubair.genus_domain`) — ويكيبيديا في «مدينة» غيرُها
   في «شعور». ومجالٌ لم تكفِ شواهدُه (`MIN_OBSERVATIONS`) يُحكَم فيه بثقة المصدر كلِّها.

والعدّاداتُ القديمة (`confirmed`/`disputed`/`corrected`) باقيةٌ **للعرض** وحده، والحكمُ للشاهد الموزون. ودماغٌ حُفظ قبل هذا
يُرحَّل شاهدُه مرّةً عند الفتح (`_migrate_legacy`): نزاعاتُه اللفظية تُخصَم بنسبة ما ثبت بالقياس أنه تنافٍ فعلاً.
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .types import FATHER_SOURCE

#: كم شاهداً (موزوناً، بعد خفوته) قبل أن يُحكَم على مصدرٍ — أو على مصدرٍ في مجال — بصدقه
MIN_OBSERVATIONS = 5

#: صدقٌ دون هذا بعد ما يكفي من الشواهد: لا يُحفَظ منه شيءٌ بلا شاهد
DISTRUST = 0.5

#: كم موضوعاً يتذكّر مصدرَه — به يُنسَب تصحيحُ المحدِّث إلى المصدر الذي أُخذت منه الحقيقة
PROVENANCE_CAP = 4096
#: شاهدُ الأب: حقيقةٌ مقروءة رآها أبوه فأجازها بضغطة — أقوى من شاهدَين من نوعين
FATHER_WITNESS = FATHER_SOURCE

#: كم يكفي من الشهادة الموزونة ليُجاز حفظُ ما لا يُعرَف جنسُه بلا أن يراه أحد (`Credibility.vouched`). وهو وزنُ شاهدٍ واحدٍ
#: لم يُختبَر بعد (أوّليّةُ بيتا المحايدة)، فالوليدُ يُجيز بشاهدٍ واحد كما كان قبل الوزن
VOUCH = 0.5
#: وزنُ شاهدٍ لا سجلَّ له — أوّليّةُ بيتا نفسُها
UNTESTED_WEIGHT = 0.5

_HOUR_MS = 3_600_000.0
_DAY_MS = 24 * _HOUR_MS
#: نصفُ عمر الشاهد: بعده يُحسَب نصفُه. ثلاثون يوماً: شهرٌ بلا تصديقٍ ولا تكذيب يُرجع نصفَ الطريق نحو المحايدة، والمصدرُ الذي
#: يُستشار كلَّ يوم يتجدّد شاهدُه أسرعَ من أن يخفت. قاعدةُ أمانٍ معلنة (البند الثالث من «تعلّم الآلة أوّلاً») لا متعلَّمة: لا
#: هدفَ يُراقَب لكم ينبغي أن يُنسى خطأُ موسوعة
EVIDENCE_HALF_LIFE_MS = 30 * _DAY_MS
#: المجالُ حين لا يُعرَف جنسُ ما قيل
GENERAL_DOMAIN = "عامّ"
#: كم مجالاً يُذكَر للمصدر الواحد — الأقلُّ شاهداً يُنسى أوّلاً
DOMAIN_CAP = 64

#: من «نزاعات» القاعدة اللفظية القديمة، كم ثبت بالقياس أنه تنافٍ فعلاً — به يُرحَّل دماغٌ حُفظ قبل 2026-10-16. **مقيس** (2026-10-16):
#: أُعيدت الشهادةُ على ١٠٠ حقيقةٍ «مقروءة» من دماغ الأب بالنموذج على الويب نفسه (مرّةً كلَّ ٣١ ثانية — حدُّه)، فأجاب بجنسٍ عن ٨٦،
#: ونازع بالقاعدة القديمة في ٧٩، منها ٣٨ تنافٍ بالجديدة (و٤٠ لفظٌ لا يعرفه، وواحدٌ جنسٌ وأعلاه). ٣٨/٧٩ ≈ ٠٫٤٨ (مدى ٩٥٪ نحو
#: ٠٫٣٧–٠٫٥٩). **وهو حدٌّ أعلى**: من الـ٣٨ ما ليس تناقضاً بل رابطةٌ تغيب عن جُداريه («بوتسدام: عاصمة ↔ مدينة») أو لفظٌ مشترك
#: («ماركيت: مدينة ↔ سوق») — فالمرحَّلُ لا يظلم المصدرَ بأقلّ ممّا أخطأ، وقد يظلمه بأكثر
LEGACY_REAL_DISPUTE_SHARE = 0.48


def _now(now: float | None) -> float:
    return time.time() * 1000 if now is None else now


@dataclass(slots=True)
class Evidence:
    """شاهدٌ موزون يخفت: ما صدّقه (`support`) وما خطّأه (`against`)، وآخرُ ما حُدِّث."""

    support: float = 0.0
    against: float = 0.0
    at_ms: float = 0.0

    def decayed(self, now: float) -> tuple[float, float]:
        # بالساعات الكاملة: نصفُ عمرٍ شهرٌ لا يحتاج أدقّ، وبه يثبت الرقمُ بين قراءتين متتاليتين فلا يتغيّر التقريرُ بمِللي ثانية
        elapsed = max(0.0, now - self.at_ms) // _HOUR_MS * _HOUR_MS if self.at_ms else 0.0
        keep = 0.5 ** (elapsed / EVIDENCE_HALF_LIFE_MS)
        return self.support * keep, self.against * keep

    def add(self, now: float, *, support: float = 0.0, against: float = 0.0) -> None:
        s, a = self.decayed(now)
        self.support = s + max(0.0, support)
        self.against = a + max(0.0, against)
        self.at_ms = now

    def reliability(self, now: float) -> float:
        s, a = self.decayed(now)
        return (s + 1) / (s + a + 2)

    def observations(self, now: float) -> float:
        s, a = self.decayed(now)
        return s + a


@dataclass(slots=True)
class SourceRecord:
    claims: int = 0
    #: عدّاداتٌ للعرض: كم مرّةً صُدِّق ونوزِع وصُحِّح — والحكمُ للشاهد الموزون في `domains`
    confirmed: int = 0
    disputed: int = 0
    corrected: int = 0
    requests: int = 0
    failures: int = 0
    domains: dict[str, Evidence] = field(default_factory=dict)

    def evidence(self, domain: str) -> Evidence:
        found = self.domains.get(domain)
        if found is None:
            found = self.domains[domain] = Evidence()
            if len(self.domains) > DOMAIN_CAP:
                weakest = min((d for d in self.domains if d != domain), key=lambda d: self.domains[d].observations(0.0))
                del self.domains[weakest]
        return found

    def total(self, now: float) -> tuple[float, float]:
        s = a = 0.0
        for ev in self.domains.values():
            ds, da = ev.decayed(now)
            s += ds
            a += da
        return s, a

    def _scope(self, now: float, domain: str | None) -> tuple[float, float]:
        """شاهدُ المجال إن كفى، وإلا شاهدُ المصدر كلِّه."""
        if domain is not None and domain in self.domains and self.domains[domain].observations(now) >= MIN_OBSERVATIONS:
            return self.domains[domain].decayed(now)
        return self.total(now)

    def reliability(self, now: float | None = None, domain: str | None = None) -> float:
        s, a = self._scope(_now(now), domain)
        return (s + 1) / (s + a + 2)

    def observations(self, now: float | None = None, domain: str | None = None) -> float:
        s, a = self._scope(_now(now), domain)
        return s + a

    def errors(self, now: float | None = None) -> float:
        """الأخطاء المحسوبة عليه الآن: ما خطّأه الشاهدُ الموزون بعد خفوته."""
        return self.total(_now(now))[1]

    def availability(self) -> float:
        return 1 - self.failures / self.requests if self.requests else 1.0


@dataclass(frozen=True, slots=True)
class SourceRow:
    """سطرُ المصدر كما يُعرَض."""

    source: str
    claims: int
    confirmed: int
    disputed: int
    corrected: int
    errors: float
    reliability: float
    availability: float
    requests: int
    trusted: bool


def _count(value: Any) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0, int(value))
    return 0


def _amount(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0.0, float(value))
    return 0.0


COUNTERS = ("claims", "confirmed", "disputed", "corrected", "requests", "failures")


class Credibility:
    __slots__ = ("_provenance", "_records", "_witnessed")

    def __init__(self) -> None:
        self._records: dict[str, SourceRecord] = {}
        #: مفتاحُ الموضوع ← المصدرُ الذي حُفظت منه حقيقتُه
        self._provenance: dict[str, str] = {}
        #: مفتاحُ الموضوع ← من شهد على حقيقته المقروءة حين حُفظت (مصدرٌ من نوعٍ آخر وافق، أو الأبُ رآها فأجاز).
        #: والدبقيّاتُ تقرؤه (`core/glia.py`): ما شُهد عليه ليس «مقروءاً لا يسنده إلا مقروء» ولو كان جنسُه جديداً عليه
        self._witnessed: dict[str, str] = {}

    def _record(self, source: str) -> SourceRecord | None:
        source = source.strip()
        if not source:
            return None
        return self._records.setdefault(source, SourceRecord())

    # ————— ما يُسجَّل —————

    def requested(self, source: str, ok: bool) -> None:
        record = self._record(source)
        if record is None:
            return
        record.requests += 1
        if not ok:
            record.failures += 1

    def claimed(self, source: str, subject: str) -> None:
        """حُفظت حقيقةٌ عن `subject` من هذا المصدر."""
        record = self._record(source)
        if record is None or not subject:
            return
        record.claims += 1
        self._provenance.pop(subject, None)
        self._provenance[subject] = source
        while len(self._provenance) > PROVENANCE_CAP:
            self._provenance.pop(next(iter(self._provenance)))
        # حقيقةٌ جديدة عن الموضوع: شهادةُ القديمة لا تنتقل إليها — يشهد عليها من شهد عليها هي (`corroborated`)
        self._witnessed.pop(subject, None)

    def corroborated(self, subject: str, witnesses: Sequence[str]) -> None:
        """شهد على الحقيقة المحفوظة عن `subject` هؤلاء — يُنادى بعد `claimed`."""
        names = "، ".join(w.strip() for w in witnesses if w and w.strip())
        if not subject or not names:
            return
        self._witnessed.pop(subject, None)
        self._witnessed[subject] = names
        while len(self._witnessed) > PROVENANCE_CAP:
            self._witnessed.pop(next(iter(self._witnessed)))

    def witnessed(
        self,
        source: str,
        witness: str,
        agreed: bool,
        *,
        domain: str = GENERAL_DOMAIN,
        now: float | None = None,
    ) -> None:
        """شهد `witness` على ما قاله `source` في `domain`: وافقه فكلاهما مصدَّقٌ **بوزن الآخر**، أو نافاه فخطأٌ واحدٌ يُقسَم بينهما
        **بثقة المخالف** — من خالفه أوثقُ منه حمل أكثرَه. («وافق» و«نافى» يُقرَّران قبلُ بـ`sources.relate_genera`.)"""
        at = _now(now)
        mine, theirs = self._record(source), self._record(witness)
        if mine is None or theirs is None or mine is theirs:
            return
        if agreed:
            gain_mine, gain_theirs = self.weight(witness, domain, at), self.weight(source, domain, at)
            mine.confirmed += 1
            theirs.confirmed += 1
            mine.evidence(domain).add(at, support=gain_mine)
            theirs.evidence(domain).add(at, support=gain_theirs)
            return
        trust_mine, trust_theirs = self.weight(source, domain, at), self.weight(witness, domain, at)
        share_mine = trust_theirs / (trust_mine + trust_theirs) if trust_mine + trust_theirs > 0 else 0.5
        mine.disputed += 1
        theirs.disputed += 1
        mine.evidence(domain).add(at, against=share_mine)
        theirs.evidence(domain).add(at, against=1.0 - share_mine)

    def judged(
        self, subject: str, praised: bool, *, domain: str = GENERAL_DOMAIN, now: float | None = None
    ) -> str | None:
        """حكمُ المحدِّث على جوابٍ بُني على حقيقةٍ عن `subject` — شاهدٌ كامل (وزنُ الأب واحد). يعيد المصدرَ الذي حُسب عليه، إن عُرف."""
        source = self._provenance.get(subject)
        record = self._record(source) if source else None
        if record is None:
            return None
        if praised:
            record.confirmed += 1
            record.evidence(domain).add(_now(now), support=1.0)
        else:
            record.corrected += 1
            record.evidence(domain).add(_now(now), against=1.0)
        return source

    # ————— ما يُقرأ —————

    def source_of(self, subject: str) -> str | None:
        return self._provenance.get(subject)

    def witnesses_of(self, subject: str) -> tuple[str, ...]:
        """شهودُ حقيقته المقروءة أسماءً — تُوزَن بـ`vouched` بصدقهم **الآن** لا يومَ شهدوا."""
        names = self._witnessed.get(subject) or ""
        return tuple(n.strip() for n in names.split("،") if n.strip())

    def trusted(self, source: str, domain: str | None = None, now: float | None = None) -> bool:
        """أيُؤخذ منه بلا شاهد؟ نعم ما لم تكفِ الشواهدُ ويهبط صدقُه — في هذا المجال إن كفى شاهدُه — دون `DISTRUST`."""
        record = self._records.get(source.strip())
        at = _now(now)
        if record is None or record.observations(at, domain) < MIN_OBSERVATIONS:
            return True
        return record.reliability(at, domain) >= DISTRUST

    def weight(self, witness: str, domain: str | None = None, now: float | None = None) -> float:
        """وزنُ شهادة هذا الشاهد: صدقُه المتعلَّم (في المجال إن كفى شاهدُه) — والأبُ ١، ومن لا سجلَّ له أوّليّةُ بيتا."""
        name = witness.strip()
        if name == FATHER_WITNESS:
            return 1.0
        record = self._records.get(name)
        return record.reliability(now, domain) if record is not None else UNTESTED_WEIGHT

    def reliability(self, source: str, domain: str | None = None, now: float | None = None) -> float:
        record = self._records.get(source.strip())
        return record.reliability(now, domain) if record is not None else UNTESTED_WEIGHT

    def vouched(self, witnesses: Sequence[str], domain: str | None = None, now: float | None = None) -> bool:
        """أتكفي شهادةُ هؤلاء (من وافق) ليُحفَظ ما لا يُعرَف جنسُه؟ — جمعُ احتمالاتٍ مستقلّة لأوزانهم لا «أحدٌ وافق»."""
        doubt = 1.0
        for witness in witnesses:
            if witness and witness.strip():
                doubt *= 1.0 - min(max(self.weight(witness, domain, now), 0.0), 1.0)
        return 1.0 - doubt >= VOUCH

    def report(self, now: float | None = None) -> list[SourceRow]:
        at = _now(now)
        rows = [
            SourceRow(
                source=name,
                claims=r.claims,
                confirmed=r.confirmed,
                disputed=r.disputed,
                corrected=r.corrected,
                errors=r.errors(at),
                reliability=r.reliability(at),
                availability=r.availability(),
                requests=r.requests,
                trusted=self.trusted(name, now=at),
            )
            for name, r in self._records.items()
        ]
        return sorted(rows, key=lambda row: (-row.claims - row.requests, row.source))

    # ————— الحفظ —————

    def save(self) -> dict[str, Any]:
        return {
            "version": 2,
            "records": {
                name: {
                    **{c: getattr(r, c) for c in COUNTERS},
                    "domains": {d: [ev.support, ev.against, ev.at_ms] for d, ev in r.domains.items()},
                }
                for name, r in self._records.items()
            },
            "provenance": dict(self._provenance),
            "witnessed": dict(self._witnessed),
        }

    def load(self, state: Any, now: float | None = None) -> None:
        if not isinstance(state, dict):
            return
        records = state.get("records")
        if isinstance(records, dict):
            self._records = {}
            for name, values in records.items():
                if not isinstance(values, dict):
                    continue
                record = SourceRecord(**{c: _count(values.get(c)) for c in COUNTERS})
                domains = values.get("domains")
                if isinstance(domains, dict):
                    for d, triple in list(domains.items())[-DOMAIN_CAP:]:
                        if isinstance(triple, (list, tuple)) and len(triple) == 3:
                            record.domains[str(d)] = Evidence(*(_amount(x) for x in triple))
                else:
                    _migrate_legacy(record, _now(now))
                self._records[str(name)] = record
        provenance = state.get("provenance")
        if isinstance(provenance, dict):
            self._provenance = {
                str(k): str(v)
                for k, v in list(provenance.items())[-PROVENANCE_CAP:]
                if isinstance(v, str) and v
            }
        # ودماغٌ حُفظ قبل الشهادات بلا مفتاحها: لا شاهدَ مسجَّلاً — فتحجر الدبقيّاتُ ما لا يسنده إلا مقروء، ويُرجعه الأبُ إن شاء
        witnessed = state.get("witnessed")
        if isinstance(witnessed, dict):
            self._witnessed = {
                str(k): str(v)
                for k, v in list(witnessed.items())[-PROVENANCE_CAP:]
                if isinstance(v, str) and v
            }


def _migrate_legacy(record: SourceRecord, now: float) -> None:
    """سجلٌّ حُفظ بالعدّادات وحدها: تصديقُه شاهدٌ له، وتصحيحُ الأب عليه كاملاً، و**من نزاعاته اللفظية ما ثبت بالقياس أنه تنافٍ**
    وحده (`LEGACY_REAL_DISPUTE_SHARE`) نصفُ خطأ — فلا يُعرَف بأيّ ثقةٍ كان المخالف. وكلُّه في المجال العامّ، ويبدأ خفوتُه الآن."""
    support = float(record.confirmed)
    against = record.corrected + record.disputed * LEGACY_REAL_DISPUTE_SHARE / 2
    if support or against:
        record.domains[GENERAL_DOMAIN] = Evidence(support, against, now)
