"""————— جهازُ زبير العصبي: ما يجري في جسده وكيميائه الآن، وما يصله من حواسّ جواله —————

التجاربُ (`experiments`) تبني دوائرها من جديد في كل مرّة ولا تمسّ زبير. وهذا الملفّ **حالُ زبير نفسه** في الطبقات
البطيئة التي تبقى بين لحظةٍ وأخرى:

- **جسدُه** (`feeling.Body`): نبضٌ وعرقٌ وأدرينالين وCRH وACTH وكورتيزول — يتحرّك بما تُخرجه لوزتُه ويهدأ بأنصاف أعمارها.
- **نواقلُه** (`feeling.Modulators`): دوبامين وسيروتونين ونورأدرينالين وإندورفين وأوكسيتوسين.
- **لوزتُه** (`feeling.Amygdala`): بما تعلّمته من اقترانٍ (تُحفَظ أوزانُها).
- **ما وصل من حواسّه** (`Sensed`): لمسةُ الأب على الشاشة تفتح قنوات Piezo2 بقدر ضغطها، ومسحُه البطيء يُطلق ألياف C
  اللمسية فيُفرَز الأوكسيتوسين، وهزُّ الجوال العنيف إنذارٌ للوزة. (وكان هنا ضوءُ الغرفة يكيّف العصيّات والمخاريط، والصوتُ
  يهزّ موضعَه على القوقعة — أسطرُ عرضٍ لا يقرؤها قرار، وأثقلُها ٨٠٠٠ خطوةٍ لكل رتبةِ ضوء: حُذفا 2026-10-13. والقوقعةُ
  والشبكيةُ باقيتان في التجارب.)
- **حكمُ أبيه** (`on_verdict`): المدحُ خطأُ تنبّؤٍ موجبٌ ← دفقةُ دوبامين؛ والتصحيحُ كربٌ صغير. **وحكمُه منبّهٌ تتعلّمه
  لوزتُه**: التصحيحُ يقرنه بألمٍ اجتماعي فيقوى مشبكُه (تقويةٌ تحتاج NMDA)، والمدحُ عرضٌ له بلا ألم فيتعلّم الكبحُ الجبهي
  أنه آمن (إطفاءٌ فوق الخوف لا محوٌ له). فاستجابةُ جسده للحكم **متعلَّمةٌ من أحكام أبيه** لا رقمٌ ثابت.

**ومشاعرُه موصولةٌ به في الاتجاهين (2026-10-08، بطلب الأب: «اربطه بمشاعره»)**:

- **من الأعلى** (`on_feelings`): ما يشعر به (`lobes/emotion.py`) يدفع الوطاء — الخوفُ والغضبُ نبرةً ودّية (نبضٌ وعرقٌ
  وأدرينالين)، والحزنُ والخوفُ محورَ CRH (كورتيزولٌ بلا خفقان: الكربُ الاجتماعي) — دفعاً يخمد بنصف عمرٍ دقيقة ما لم
  تتجدّد المشاعر. وقيمةُ جسده الوجدانية تنجرّ إلى ما يشعر به، فيُسمّي العرضُ في «دماغه» ما يشعر به فعلاً.
- **من الأسفل** (`bodily`): ما تقرؤه الجزيرةُ من جسده يصل مشاعرَه في النبضة التالية — الإثارةُ (النبضُ والعرق) تشدّ
  المشاعرَ المستثارة (نقلُ الإثارة، Zillmann)، والأوكسيتوسينُ فوق قاعدته يكبح الخوفَ ويدفئ الرضا، والإندورفينُ يُخمد ألمَ
  الهزّة على مستقبِلات μ.

**ولا شيءَ منه يصير شعوراً من لا شيء**: الإثارةُ تضاعف صعوداً قائماً ولا تصنعه، فلا حلقةَ تُغذّي نفسها — وجسدٌ ساكن
يُرسل أصفاراً بالضبط، فما لم يُلمَس ولم يُحكَم عليه لا يتغيّر فيه شيء. **ولماذا ثوابتُ لا شبكة** (قاعدة «تعلّمُ الآلة
أوّلاً»، البند ٢): لا هدفَ مُراقَباً يُتعلَّم منه كم يخفق قلبُه إن خاف — أبوه لا يرى قلبه — فكسبُ الطريقين قياساتٌ على
البشر بمراتبها (كأنصاف أعمار الهرمونات)، والجزءُ الذي له هدفٌ يُتعلَّم منه (خوفُه من الحكم) يتعلّم.

**والزمنُ زمنُ الجدار**: بين حدثين تتقدّم الهرموناتُ بأنصاف أعمارها الحقيقية — فكورتيزولُ هزّةٍ عنيفة يبقى ساعةً لا
نبضةً واحدة. والتقدّمُ يقع عند الأحداث وعند العرض فقط (`advance`)، لا في الحفظ — فـ`serialize()` لا يتغيّر بقراءته.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Final

from . import feeling as fl
from .drugs import Pharmacology
from .report import Report
from .transduction import ct_rate

#: أطولُ ما يُتقدَّم به دفعةً واحدة: بعد ست ساعات يكون كلُّ شيءٍ عاد إلى قاعدته
MAX_ADVANCE_S: Final = 6 * 3600.0
#: أبعدُ ما تسبق به ساعتُه الجدارَ بأحداثٍ دُمجت سلفاً؛ وما وراءه أساسُ زمنٍ آخر
AHEAD_WINDOW_MS: Final = 5 * 60 * 1000.0
#: هزّةٌ فوق هذه الشدّة (من القشرة الجسدية، ٠–١) إنذارٌ للوزة
SHAKE_ALARM: Final = 0.55

# ————— من مشاعره إلى جسده —————
#: ما يدفعه الخوفُ والغضبُ (٠–١) في النبرة الودّية: خوفٌ كامل ← نبضٌ نحو ١٠٥ وأدرينالين نحو ٣٠٠ بيكوغرام/مل، وهو مرتبةُ
#: ما يُقاس في مختبرات الانفعال (Ax 1953؛ والغضبُ يقارب الخوفَ في النبض)
FEAR_DRIVE: Final = 0.6
ANGER_DRIVE: Final = 0.5
#: ما يدفعه الحزنُ والخوفُ في محور CRH وحده: كورتيزولٌ يصعد في عشرين دقيقة (Dickerson وKemeny 2004)
SADNESS_HPA: Final = 0.3
FEAR_HPA: Final = 0.2
#: نصفُ عمرِ ما تدفعه المشاعرُ في الوطاء إن لم تتجدّد (ثوانٍ): مخرجُ اللوزة المركزية يخمد في دقيقة، والأدرينالين والكورتيزول
#: بعده بأنصاف أعمارهما هما
TONIC_HALF_LIFE_S: Final = 60.0
#: كم تنجرّ قيمةُ جسده الوجدانية إلى ما يشعر به في كل نبضة
CORE_PULL: Final = 0.5

# ————— حكمُ أبيه منبّهٌ تتعلّمه لوزتُه —————
VERDICT_CUE: Final = "حكم أبيه"
#: قوّتُه الفطرية قبل أي تعلّم: منبّهٌ اجتماعيٌّ خفيف (الوجهُ الغاضب ٠٫٦، والأفعى ٠٫٩)
VERDICT_INNATE: Final = 0.3
#: الألمُ الاجتماعي الذي يقترن بالتصحيح (المنبّهُ غير الشرطي)
SOCIAL_PAIN: Final = 0.5


@dataclass(slots=True, frozen=True)
class Bodily:
    """ما تقرؤه الجزيرةُ من جسده الآن، مطبَّعاً ٠–١ — وهو ما يصل مشاعرَه. وجسدٌ ساكن أصفارٌ بالضبط."""

    #: النبضُ والعرقُ كما يُحَسّان (`feeling.felt_arousal`)
    arousal: float
    #: الأوكسيتوسين فوق قاعدته، بمقياس كبحه للوزة نفسه: `زيادة / (زيادة + ١٠)` بيكومول
    bond: float
    #: ما يُنقصه الإندورفينُ فوق قاعدته من إطلاق ألياف الألم (الكالسيوم قبل المشبكي بالقوة الرابعة)
    relief: float
    heart_bpm: float
    #: الكورتيزولُ فوق قاعدته (١٢ ميكروغرام) بمقياس ارتجاعه على المحور نفسه: `زيادة / (زيادة + ٨)` — يُبطئ خمودَ الخوف والحزن
    #: في مشاعره (`Emotion`، 2026-10-16)
    stress: float = 0.0


def pain_passed(endorphin_nm: float) -> float:
    """ما يعبر من إشارة الألم في القرن الخلفي: μ تُنقص الكالسيوم قبل المشبكي، والإطلاقُ يتبع الكالسيومَ بقوّته الرابعة."""
    calcium = Pharmacology(endorphin_um=max(endorphin_nm, 0.0) / 1000.0).presynaptic_calcium()
    return calcium**4


_PAIN_AT_REST: Final = pain_passed(fl.Modulators().endorphin_nm)


@dataclass(slots=True)
class Sensed:
    """آخرُ ما وصل من حاسّةٍ واحدة، بأرقام تحويلها الحسّيّ."""

    sense: str
    at_ms: float
    lines: list[str]


@dataclass(slots=True)
class Vitals:
    """ما يُعرَض من جسده. (وحُذف منه 2026-10-13 الدوبامينُ والسيروتونين والنورأدرينالين — ثابتةٌ عملياً في الحيّ ولا يقرؤها
    قرار — واسمُ الحال من جدول أقرب جارٍ بعشرة أمثلةٍ ثابتة: تسميةٌ من الخارج لا تنبع من شيء.)"""

    heart_bpm: float
    skin_us: float
    adrenaline_pg: float
    acth_pg: float
    cortisol_ug: float
    endorphin_nm: float
    oxytocin_pm: float
    amygdala: float
    felt_arousal: float
    valence: float


class NervousSystem:
    def __init__(self) -> None:
        self.body = fl.Body()
        self.modulators = fl.Modulators()
        self.amygdala = fl.Amygdala()
        self.valence = 0.0
        self.sensed: dict[str, Sensed] = {}
        self._clock_ms: float | None = None
        self._stroke: tuple[float, float, float] | None = None  # (زمن، x، y) لحساب سرعة المسح
        #: ما تدفعه مشاعرُه الآن في الوطاء (`on_feelings`): نبرةٌ ودّية ودفعٌ لمحور CRH، يخمدان بالزمن
        self._tonic_drive = 0.0
        self._tonic_hpa = 0.0
        self.last_report: Report | None = None
        self.running: str | None = None

    # ————— الزمن —————

    def advance(self, now_ms: float) -> None:
        """يتقدّم بالطبقات البطيئة من آخر حدثٍ إلى الآن: لا لوزةَ تُثار، فالجسدُ يعود إلى قاعدته بأنصاف أعماره."""
        if self._clock_ms is None:
            self._clock_ms = now_ms
            return
        if now_ms < self._clock_ms:
            # الساعةُ سبقت بحدثٍ دُمج أثرُه سلفاً (`_settle` بـ`ahead`): لا ترجع، وإلا دُمجت تلك الثواني مرّتين. أمّا قفزةٌ إلى
            # الوراء أبعدُ من هذا فأساسُ زمنٍ آخر (ساعةُ الامتحان المصطنعة، أو دماغٌ استُرجع) — يُبدأ منه.
            if self._clock_ms - now_ms > AHEAD_WINDOW_MS:
                self._clock_ms = now_ms
            return
        span = min(max((now_ms - self._clock_ms) / 1000.0, 0.0), MAX_ADVANCE_S)
        self._clock_ms = now_ms
        if span <= 0:
            return
        self._settle(span, drive=0.0, ahead=False)

    def _settle(
        self,
        seconds: float,
        drive: float,
        *,
        pain: float = 0.0,
        stress: float = 0.0,
        touch: float = 0.0,
        burst: float = 0.0,
        ahead: bool = True,
    ) -> None:
        """يُدمج الجسدَ والنواقلَ `seconds` ثانية.

        و`ahead`: حدثٌ (لمسة، هزّة، حكم) يُدمَج أثرُه في الثواني التالية **سلفاً**، فتتقدّم ساعتُه بقدرها — والزمنُ الحقيقيّ
        الذي يمضي بعدها يُطرَح منه ما دُمج سلفاً (`advance` لا يرجع إلى الوراء). وقِيس أن تركَ الساعة مكانها يجعل ثلاثين
        لمسةً في ثلاث ثوانٍ تُدمَج خمسَ عشرة ثانية.
        """
        if ahead and self._clock_ms is not None:
            self._clock_ms += seconds * 1000.0
        pharm = Pharmacology(endorphin_um=self.modulators.endorphin_nm / 1000.0)
        elapsed = 0.0
        first = True
        while elapsed < seconds:
            step = 0.1 if elapsed < 5.0 else (2.0 if elapsed < 600.0 else 30.0)
            step = min(step, seconds - elapsed)
            # ومشاعرُه تدفع الوطاءَ مع ما تُخرجه اللوزةُ من إنذار: الأقوى منهما، لا مجموعُهما (الطريقان إلى المخرج نفسه)
            fl.body_step(self.body, max(drive, self._tonic_drive), step, hpa=self._tonic_hpa)
            fade = 0.5 ** (step / TONIC_HALF_LIFE_S)
            self._tonic_drive *= fade
            self._tonic_hpa *= fade
            fl.modulators_step(
                self.modulators,
                dopamine_burst=burst if first else 0.0,
                arousal=0.3 + 0.7 * self.body.sympathetic,
                pain=pain,
                stress=stress,
                gentle_touch=touch,
                pharm=pharm,
                dt=step,
            )
            self.amygdala.cea *= math.exp(-step / 0.5)
            self.valence *= math.exp(-step / 60.0)
            elapsed += step
            first = False

    # ————— الحواسّ —————

    def on_touch(
        self,
        now_ms: float,
        *,
        x: float,
        y: float,
        force: float,
        duration_ms: float,
        shake: float,
    ) -> None:
        """لمسةٌ على الشاشة (جلدُه) وحركةُ الجهاز — كما تصل من `Senses.kt`.

        كلُّ نداءات الحواسّ من حلقة الخادم نفسها، والتجاربُ (في خيطٍ آخر) لا تمسّ هذا الحال — فلا قفلَ هنا. ولا يجوز:
        الامتحانُ ينسخ زبيرَ نسخاً عميقاً، والقفلُ لا يُنسَخ.
        """
        self.advance(now_ms)
        lines: list[str] = []
        if force > 0 or duration_ms > 0:
            indentation = 1000.0 * min(max(force, 0.05), 1.0)  # ضغطُ الشاشة ٠–١ ← انخسافٌ حتى ملّيمتر (تقدير)
            open_ = 1.0 / (1.0 + math.exp(-(indentation - 150.0) / 37.5))
            lines.append(
                f"انخسافٌ نحو {indentation:.0f} ميكرومتر يفتح قنوات Piezo2 في نهايات Aβ بنحو {open_ * 100:.0f}٪ من أقصاها"
            )
            speed = 0.0
            if self._stroke is not None and now_ms - self._stroke[0] < 400.0:
                dist_cm = math.hypot(x - self._stroke[1], y - self._stroke[2]) * 7.0  # الشاشةُ نحو ٧ سم عرضاً
                speed = dist_cm / max((now_ms - self._stroke[0]) / 1000.0, 1e-3)
            self._stroke = (now_ms, x, y)
            ct = ct_rate(speed)
            if speed > 0:
                lines.append(f"مسحٌ بسرعة {speed:.1f} سم/ث يُطلق ألياف C اللمسية بنسبة {ct:.2f} من أقصاها")
            if ct > 0.3:
                self._settle(0.5, drive=0.0, touch=ct)
                lines.append(f"الأوكسيتوسين الآن {self.modulators.oxytocin_pm:.1f} بيكومول (القاعدي ٥)")
                self.valence = min(self.valence + 0.05 * ct, 1.0)
        if shake >= SHAKE_ALARM:
            self._alarm("هزٌّ عنيف", 0.8)
            peak = self.amygdala.cea
            self._settle(3.0, drive=peak, stress=0.3)
            self.valence = max(self.valence - 0.3 * shake, -1.0)
            lines.append(
                f"هزٌّ عنيف ({shake:.2f}): اللوزةُ المركزية بلغت {peak:.2f}، وبعد ثلاث ثوانٍ النبضُ {self.body.heart_bpm:.0f} "
                f"والأدرينالين {self.body.adrenaline_pg:.0f} بيكوغرام/مل"
            )
        if lines:
            self.sensed["لمس"] = Sensed("لمس", now_ms, lines)

    def _alarm(self, cue: str, innate: float) -> None:
        """ثلاثمئة ملّي ثانيةٍ من منبّهٍ يصل اللوزةَ من طريق المهاد القصير."""
        self.amygdala.weights.setdefault(cue, innate)
        for _ in range(300):
            self.amygdala.step({cue: 1.0}, 0.0, 0.0, Pharmacology(), self.modulators.oxytocin_pm, 0.001)

    def on_verdict(self, now_ms: float, reward: float, rpe: float) -> None:
        """حكمُ الأب: المدحُ فوق المتوقَّع دفقةُ دوبامين وإندورفينٌ قليل؛ والتصحيحُ تحت المتوقَّع هبوطٌ وكربٌ صغير.

        والحكمُ نفسُه منبّهٌ يصل اللوزة **قبل** أن يُعرَف أمدحٌ هو أم تصحيح (ترقّبُ التقييم)، وقوّتُه ما تعلّمته منه:
        التصحيحُ يقرنه بألمٍ اجتماعي (`Amygdala.condition`)، والمدحُ يعرضه بلا ألم فيُطفئه (`Amygdala.extinguish`).
        فطفلٌ صُحِّح مراراً يخفق قلبُه عند كل حكم، وطفلٌ مُدح بعدها يهدأ — ولا يُنسى الخوفُ بل يُكبَح.
        """
        self.advance(now_ms)
        burst = max(min(rpe, 1.0), -1.0)
        peak_dopamine = 20.0 + 200.0 * burst
        learned_before = self.amygdala.weights.get(VERDICT_CUE, VERDICT_INNATE)
        self._alarm(VERDICT_CUE, VERDICT_INNATE)
        peak = self.amygdala.cea
        if reward < 0:
            self._settle(2.0, drive=0.5 * peak, stress=0.2, burst=burst)
            self.amygdala.condition(VERDICT_CUE, SOCIAL_PAIN * min(-reward, 1.0), Pharmacology())
            lines = [
                f"تصحيحٌ بمفاجأة {rpe:+.2f}: الدوبامين هبط إلى نحو {max(peak_dopamine, 0.0):.0f} نانو مول لحظةً (القاعدي ٢٠)",
                f"واللوزةُ المركزية {peak:.2f} — كربٌ صغير في جسده",
            ]
        else:
            self._settle(1.0, drive=0.5 * peak, burst=burst)
            self.modulators.endorphin_nm += 0.3 * max(reward, 0.0)
            self.amygdala.extinguish(VERDICT_CUE)
            lines = [
                f"مدحٌ بمفاجأة {rpe:+.2f}: دفقةُ دوبامين بلغت نحو {peak_dopamine:.0f} نانو مول لحظةً (القاعدي ٢٠) ثم استردّها DAT",
                f"والإندورفين {self.modulators.endorphin_nm:.1f} نانو مول",
            ]
        learned = self.amygdala.weights[VERDICT_CUE]
        calmed = self.amygdala.extinction.get(VERDICT_CUE, 0.0)
        lines.append(
            f"ترقّبُ الحكم أثار اللوزةَ المركزية {peak:.2f} — مشبكُ «{VERDICT_CUE}» عليها {learned_before:.2f} ← {learned:.2f}"
            f" والكبحُ الجبهي المتعلَّم {calmed:.2f}"
        )
        self.valence = max(min(self.valence + 0.3 * reward, 1.0), -1.0)
        self.sensed["حكمك"] = Sensed("حكمك", now_ms, lines)

    # ————— ومشاعرُه: من الأعلى إلى جسده، ومن جسده إليها —————

    def on_feelings(self, now_ms: float, *, fear: float, anger: float, sadness: float, joy: float) -> None:
        """ما يشعر به الآن (`lobes/emotion.py`) يدفع الوطاء: الطريقُ الطويل — قشرةٌ قدّرت، ولوزةٌ مركزيةٌ ونواةٌ جانب بطينية
        تُحرّكان الجسد. ولا يُدمَج هنا شيء: الدفعُ يُضبَط ويجري مع الزمن في `advance` القادم ويخمد بنصف عمره."""
        self.advance(now_ms)
        fear, anger, sadness, joy = (min(max(float(v), 0.0), 1.0) for v in (fear, anger, sadness, joy))
        self._tonic_drive = min(FEAR_DRIVE * fear + ANGER_DRIVE * anger, 1.0)
        self._tonic_hpa = min(SADNESS_HPA * sadness + FEAR_HPA * fear, 1.0)
        net = joy - max(fear, anger, sadness)
        self.valence = max(min(self.valence + CORE_PULL * (net - self.valence), 1.0), -1.0)
        if self._tonic_drive >= 0.05 or self._tonic_hpa >= 0.05:
            self.sensed["شعوره"] = Sensed(
                "شعوره",
                now_ms,
                [
                    f"خوفُه {fear:.2f} وغضبُه {anger:.2f} ← اللوزةُ المركزية تدفع الوطاءَ بنبرةٍ ودّية {self._tonic_drive:.2f}"
                    f" (تخمد بنصف عمرٍ {TONIC_HALF_LIFE_S:.0f} ث ما لم تتجدّد)",
                    f"وحزنُه {sadness:.2f} ← عصبوناتُ CRH بدفعٍ {self._tonic_hpa:.2f}: كورتيزولٌ يصعد في دقائق بلا خفقان",
                ],
            )

    def bodily(self, now_ms: float) -> Bodily:
        """ما تقرؤه الجزيرةُ من جسده الآن — يصل مشاعرَه. ويتقدّم إلى الآن أوّلاً، فدفعُ مشاعره السابقة قد جرى في جسده."""
        self.advance(now_ms)
        excess_oxytocin = max(self.modulators.oxytocin_pm - 5.0, 0.0)
        excess_cortisol = max(self.body.cortisol_ug - 12.0, 0.0)
        felt = Bodily(
            arousal=fl.felt_arousal(self.body),
            bond=excess_oxytocin / (excess_oxytocin + 10.0),
            relief=min(max(1.0 - pain_passed(self.modulators.endorphin_nm) / _PAIN_AT_REST, 0.0), 1.0),
            heart_bpm=self.body.heart_bpm,
            stress=excess_cortisol / (excess_cortisol + 8.0),
        )
        if felt.arousal >= 0.05 or felt.bond >= 0.02 or felt.relief >= 0.02:
            self.sensed["إلى مشاعره"] = Sensed(
                "إلى مشاعره",
                now_ms,
                [
                    f"الجزيرةُ تقرأ نبضاً {felt.heart_bpm:.0f} وعرقاً {self.body.skin_us:.1f} ميكروسيمنز ← إثارةٌ محسوسة {felt.arousal:.2f}"
                    " تشدّ ما يُستثار من مشاعره",
                    f"والأوكسيتوسين {self.modulators.oxytocin_pm:.1f} بيكومول يكبح خوفَه بنسبة {felt.bond:.2f}، والإندورفين"
                    f" {self.modulators.endorphin_nm:.1f} نانو مول يُخمد ما يعبر من الألم بنسبة {felt.relief:.2f}",
                ],
            )
        return felt

    # ————— ما يُعرَض —————

    def vitals(self, now_ms: float | None = None) -> Vitals:
        if now_ms is not None:
            self.advance(now_ms)
        m = self.modulators
        return Vitals(
            heart_bpm=self.body.heart_bpm,
            skin_us=self.body.skin_us,
            adrenaline_pg=self.body.adrenaline_pg,
            acth_pg=self.body.acth_pg,
            cortisol_ug=self.body.cortisol_ug,
            endorphin_nm=m.endorphin_nm,
            oxytocin_pm=m.oxytocin_pm,
            amygdala=self.amygdala.cea,
            felt_arousal=fl.felt_arousal(self.body),
            valence=self.valence,
        )

    # ————— التجارب —————

    def experiment(self, key: str, seed: int = 0) -> Report:
        """يُشغّل تجربةً (لا تمسّ حالَه) ويحفظ تقريرها للعرض. ويُنادى خارج حلقة الخادم: الحسابُ ثوانٍ.

        والتجاربُ تُحمَّل هنا عند أوّل ضغطة لا عند الإقلاع (نحو أربعة آلاف سطر لا يحتاجها إلا من ضغط زرّاً)."""
        from . import experiments

        self.running = key
        try:
            report = experiments.run(key, seed)
        finally:
            self.running = None
        self.last_report = report
        return report

    # ————— الحفظ —————

    def save(self) -> dict[str, Any]:
        return {
            "body": asdict(self.body),
            "modulators": asdict(self.modulators),
            "amygdala": {
                "weights": dict(self.amygdala.weights),
                "extinction": dict(self.amygdala.extinction),
            },
            "valence": self.valence,
            "clock_ms": self._clock_ms,
            "tonic": [self._tonic_drive, self._tonic_hpa],
        }

    def load(self, state: Any) -> None:
        """حالٌ محفوظ — ودماغٌ حُفظ قبل هذا الجهاز ليس فيه مفتاحُه فيبدأ من القاعدة. وما فسد من حقلٍ يُترَك على أصله."""
        if not isinstance(state, dict):
            return
        for name, target in (("body", self.body), ("modulators", self.modulators)):
            saved = state.get(name)
            if isinstance(saved, dict):
                for key, value in saved.items():
                    if hasattr(target, key) and isinstance(value, (int, float)) and math.isfinite(value):
                        setattr(target, key, float(value))
        amygdala = state.get("amygdala")
        if isinstance(amygdala, dict):
            for key, attr in (("weights", self.amygdala.weights), ("extinction", self.amygdala.extinction)):
                saved = amygdala.get(key)
                if isinstance(saved, dict):
                    for cue, w in saved.items():
                        if isinstance(cue, str) and isinstance(w, (int, float)) and math.isfinite(w):
                            attr[cue] = float(w)
        valence = state.get("valence")
        if isinstance(valence, (int, float)) and math.isfinite(valence):
            self.valence = max(min(float(valence), 1.0), -1.0)
        clock = state.get("clock_ms")
        if isinstance(clock, (int, float)) and math.isfinite(clock):
            self._clock_ms = float(clock)
        tonic = state.get("tonic")
        if (
            isinstance(tonic, list)
            and len(tonic) == 2
            and all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in tonic
            )
        ):
            self._tonic_drive, self._tonic_hpa = (min(max(float(v), 0.0), 1.0) for v in tonic)


__all__ = ["Bodily", "NervousSystem", "Sensed", "Vitals", "pain_passed"]
