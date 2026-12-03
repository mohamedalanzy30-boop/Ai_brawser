"""العامل: نموذجُ عالمٍ وقيمةٌ ومخطِّطٌ وتقدّمُ تعلّمٍ، تدور في حلقة حسٍّ ← فعلٍ ← حسٍّ تالٍ.

الواجهةُ تُماثل متحكّمات العالم: `act(raw, levels)` يعيد رقمَ الفعل، ثم يُطبَّق الفعلُ في العالم، ثم `observe(raw_next, levels_next, reward)` يعلّم
النماذجَ بما وقع ويعيد تقريرَ الدورة (المفاجأة وتوقّعُ الحاجات). **ولا يرى العاملُ إلا** ما يصل عبر `RawSense` والحاجاتِ ومكافأةِ الجسد — لا حالةَ
العالم ولا قواعدَه ولا اسمَ أيّ فعل.

والحاجةُ للجديد يُشبعها العاملُ بتقدّم تعلّمه: `relief` (بعد `act`) ما يُنقَص من حاجته في هذه الدورة، يُمرَّر إلى الجسد (`Body.live(relief=…)`).
وهو دالّةٌ في السياق الحسّيّ الذي قبل الفعل — فنموذجُ العالم يقدر أن يتنبّأ به كجزءٍ من حاجاته التالية، فيراه المخطِّطُ.

لا نصَّ هنا يقوله العامل: أرقامٌ وأفعالٌ وتقارير.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import numpy as np

from .memory import SpatialMemory
from .model import WorldModel
from .planner import Planner
from .progress import ProgressTracker
from .senses import (
    BASE_DIM,
    CONTEXTS,
    I_FOOD,
    I_NIGHT,
    PRIMARY_DIM,
    SENSE_DIM,
    Geometry,
    RawSense,
    context_of,
    contexts_of,
    derive,
    featurize,
)
from .spec import AgentSpec, DriveSpec
from .value import ValueNet

#: لا تخيّلَ للقيمة قبل أن يرى النموذجُ هذا العددَ من الانتقالات
IMAGINE_AFTER = 500
#: لا مرونةَ مفتوحةً قبل أن يستقرّ متوسّطُ المفاجأة، ومعاملُ المتوسّط المتحرّك (نحو ٢٠٠ دورة)
BURST_AFTER = 300
EMA_RATE = 0.005
#: أرضيةُ أولوية الانتقال: لا يصير احتمالُ إعادته صفراً
PRIORITY_FLOOR = 0.005
#: هامشُ اتّساق التنبّؤ مع القصّ (بوحدة الانحراف المطبَّع): تنبّؤٌ دون الحدّ بأقلّ منه (نحو ٣ أضعاف انجرافِ الطاقة في الدورة) يُعدّ متّسقاً فتُهمَل الملاحظةُ المقصوصة
CENSOR_MARGIN = 0.02
#: انحرافُ أيّ حاجةٍ غير الجديد (بوحدة الانحراف المطبَّع) الذي عنده يتلاشى تفاؤلُ المخطِّط تماماً: يأكل العاملُ عند انحراف ≈ ٠٫٤ (وسيطُ ما قِيس)، فعند ٠٫٥ فما فوق لا ينشغل بالتجريب
OPTIMISM_COMFORT = 0.5


@dataclass(frozen=True, slots=True)
class StepReport:
    #: مفاجأةُ الدورة: متوسّطُ مربّع خطأ توقّع الحسّ والحاجات التالية
    surprise: float
    #: توقّعُ الحاجات التالية (مستوياتٍ) كما كان قبل أن تقع
    predicted_levels: tuple[float, ...]
    context: int
    relief: float


class Agent:
    def __init__(self, spec: AgentSpec, drive: DriveSpec, geo: Geometry, seed: int) -> None:
        self.spec = spec
        self.drive = drive
        self.geo = geo
        n = drive.size
        self.model = WorldModel(spec.model, geo, n, spec.actions, seed + 1)
        self.value = ValueNet(spec.value, SENSE_DIM + n, seed + 2)
        self.progress = ProgressTracker(spec.progress, CONTEXTS)
        #: خريطةُ ما رآه؛ بلا ذاكرة (`spec.memory.enabled = False`) لا تملأ شيئاً فيبقى الحسُّ بالشكل نفسه
        self.memory = SpatialMemory(spec.memory, geo.size)
        self.planner = Planner(spec.planner, spec.value.gamma, drive, self._imagine, self._leaf, spec.actions, seed + 3)
        self.rng = np.random.default_rng(seed + 4)
        cap = spec.replay
        self._rx = np.zeros((cap, self.model.in_dim), dtype=np.float32)
        self._ry = np.zeros((cap, self.model.out_dim), dtype=np.float32)
        self._rm = np.zeros((cap, self.model.out_dim), dtype=np.float32)
        self._rs = np.zeros((cap, SENSE_DIM + n), dtype=np.float32)
        self._rs2 = np.zeros((cap, SENSE_DIM + n), dtype=np.float32)
        self._rr = np.zeros(cap, dtype=np.float32)
        self._rp = np.ones(cap, dtype=np.float64)
        self._filled = 0
        self._ptr = 0
        self._cached: tuple[RawSense, np.ndarray] | None = None
        self._last: tuple[np.ndarray, np.ndarray, int, int, float] | None = None
        self.relief = 0.0
        self._meal = 0.0
        self._imag_state: np.ndarray | None = None
        self._imag_base: np.ndarray | None = None
        self.context = 0
        self.steps = 0
        #: متوسّطُ المفاجأة المتحرّك — مقياسُ «مفاجأةٍ كبيرة» لفتح المرونة (`AgentSpec.burst`)
        self._surprise_ema = 0.0

    # ————— ما يراه المخطِّط —————

    def _imagine(self, sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """الحالةُ التالية المتخيَّلة: النموذجُ يتنبّأ بالحسّ الأوّلي، وحيث لا يُرى طعامٌ في الموضع المتخيَّل تملأ الذاكرةُ إزاحةَ أحسن ما يُتذكَّر منه على الخريطة الحاليّة (لقطةٌ لا تتغيّر أثناء التخيّل)."""
        relief = self._relief_of(sense, dev) if self.spec.model.relief_input else None
        # الخطوةُ التالية في التسلسل نفسِه تتلقّى المصفوفةَ نفسَها التي أعدناها: مشتقّتُها (قبل الملء) محفوظةٌ فلا تُحسَب ثانيةً (القيمُ هي هي حرفاً)
        base = self._imag_base if self._imag_state is sense else None
        nxt, dev2 = self.model.step_batch(sense, dev, actions, relief, base)
        self._imag_base = nxt[:, :BASE_DIM].copy()
        self.memory.fill(nxt, self.geo.radius)
        self._imag_state = nxt
        return nxt, dev2

    def _relief_factor(self) -> float:
        prog = self.spec.progress
        return prog.raw_gain if prog.mode == "raw" else prog.gain

    def _relief_of(self, sense: np.ndarray, dev: np.ndarray | None = None) -> np.ndarray:
        """إشباعُ الجديد في دورةٍ تبدأ من كلّ حسٍّ في `sense` (دفعة): معاملُ الإشباع × ما يُشبَع به سياقُه الآن (جدولُ التقدّم الحاليّ — لقطةٌ).

        وفي التخيّل (`dev` معطى) يُضاف تفاؤلُ المخطِّط بما قلّ اختبارُه (`ProgressSpec.optimism`) مضروباً براحة الحاجات الأخرى: يتلاشى حين يبلغ انحرافُ أيٍّ منها `OPTIMISM_COMFORT`.
        """
        ctx = contexts_of(sense)
        table = self.progress.table()[ctx]
        if dev is not None and self.spec.progress.optimism > 0:
            gate = self._comfort_gate(dev)
            table = np.minimum(1.0, table + gate * self.progress.bonus_table()[ctx])
        return self._relief_factor() * table

    def _comfort_gate(self, dev: np.ndarray) -> np.ndarray:
        """راحةُ الحاجات الأخرى غير الجديد لكلّ صفٍّ من `dev`: ١ حين لا انحرافَ، وتهبط خطّياً إلى ٠ عند `OPTIMISM_COMFORT`."""
        others = [i for i in range(self.drive.size) if i != self.drive.curious]
        worst = np.abs(dev[:, others]).max(axis=1) if others else np.zeros(len(dev))
        return np.clip(1.0 - worst / OPTIMISM_COMFORT, 0.0, 1.0)

    def _leaf(self, sense: np.ndarray, dev: np.ndarray) -> np.ndarray:
        return self.value.value_batch(np.concatenate((sense, dev), axis=1))

    @property
    def epsilon(self) -> float:
        p = self.spec.planner
        if p.epsilon_decay <= 0:
            return p.epsilon
        return max(p.epsilon, p.epsilon_start + (p.epsilon - p.epsilon_start) * self.steps / p.epsilon_decay)

    # ————— الفعل —————

    def _features(self, raw: RawSense) -> np.ndarray:
        if self._cached is not None and self._cached[0] is raw:
            return self._cached[1]
        return self._sense(raw)

    def _sense(self, raw: RawSense) -> np.ndarray:
        """متّجهُ الحسّ الكامل: الرؤيةُ والسمع (`featurize`)، وحيث لا يُرى طعامٌ أو شيءٌ جديد تملأ الذاكرةُ (بعد أن تُحدَّث الخريطةُ بهذه المشاهدة) إزاحةَ أحسن ما يُتذكَّر."""
        self.memory.observe(raw)
        feat = featurize(raw, self.geo)
        self.memory.fill(feat[None, :], self.geo.radius)
        return feat

    def act(self, raw: RawSense, levels: tuple[float, ...], *, explore: bool = True) -> int:
        feat = self._features(raw)
        dev = self.drive.deviation(levels)
        ctx = context_of(feat)
        self.context = ctx
        self.relief = self._relief_factor() * self.progress.signal(ctx)
        if self.spec.policy == "random" or (explore and self.rng.random() < self.epsilon):
            action = int(self.rng.integers(self.spec.actions))
            self.planner.last_plan = None
        else:
            if self.spec.planner.explore > 0 and self.memory.enabled:
                self.planner.reveal_factory = partial(self.memory.reveal, radius=1 if feat[I_NIGHT] > 0.5 else self.geo.radius)
                self.planner.meal = self._meal_gain()
            action = self.planner.plan(feat, dev)
        self._last = (feat, dev, action, ctx, self.relief)
        return action

    def last_state(self) -> tuple[np.ndarray, np.ndarray]:
        """(الحسُّ، انحرافاتُ الحاجات) كما بنى عليهما آخرَ فعلٍ اختاره — لقياس ما يتوقّعه النموذجُ في حالاتٍ عاشها (مجسّات ٢–٢، التعريف الثاني). نسخةٌ لا تُغيَّر."""
        assert self._last is not None, "last_state بلا act قبلها"
        return self._last[0].copy(), self._last[1].copy()

    def _meal_gain(self) -> float:
        """ما يرفعه الأكلُ على طعامٍ من انحراف الطاقة **كما تعلّمه النموذج**: في حالةٍ جائعةٍ واقفةٍ على طعام، أكبرُ أثرٍ لفعلٍ على الطاقة ناقصاً وسيطَ أثر الأفعال (ساكنةً وحاملةً كلفتَها) —
        بلا تسمية فعل. يُجدَّد كلَّ ٢٠ دورة؛ وصفرٌ قبل أن يتعلّم شيئاً."""
        if self.steps % 20 == 0:
            n = self.spec.actions
            sense = np.zeros((n, SENSE_DIM), dtype=np.float32)
            sense[:, I_FOOD] = 1.0  # طعامٌ يُرى عند الموضع نفسِه (إحداثياه المطلقان = موضعُه) فمؤشّرُ «واقفٌ على طعام» = ١
            dev = np.zeros((n, self.drive.size), dtype=np.float32)
            dev[:, 0] = -0.5
            change = self.model.need_change(sense, dev, np.arange(n))[:, 0]
            self._meal = max(0.0, float(change.max() - np.median(change)))
        return self._meal

    def reset_plan(self) -> None:
        """ينسى الخطّةَ السابقة وخريطةَ العالم السابق (موقفٌ وعالمٌ جديدان لا يتّصلان بما قبلهما)؛ ويبقى ما قدّره عن عالمه (ρ وk)."""
        self.planner.last_plan = None
        self._cached = None
        self.memory.forget_map()

    # ————— التعلّم —————

    def _sample(self, count: int) -> np.ndarray:
        """فهارسُ `count` انتقالاً من الذاكرة: منتظمةٌ، أو بأولويةٍ (مفاجأة + |مكافأة|)^أُس."""
        if self.spec.priority <= 0:
            return self.rng.integers(0, self._filled, size=count)
        weight = self._rp[: self._filled] ** self.spec.priority
        return self.rng.choice(self._filled, size=count, p=weight / weight.sum())

    def _nstep(self, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """عائدُ n خطوة لكلّ صفّ: انتقالاتُه التاليةُ المتتالية في الحلقة حتى n (أقلَّ قربَ رأسها حيث لم يقع ما بعدُ بعد)، والحالةُ المُستعارُ منها، وγ^(عدد الخطوات)."""
        n, cap, gamma = self.spec.value.nstep, self.spec.replay, self.spec.value.gamma
        ahead = np.minimum((self._ptr - 1 - rows) % cap, n - 1)  # كم انتقالاً بعده متاحاً (٠ = الأحدث)
        returns = np.zeros(len(rows), dtype=np.float64)
        for k in range(n):
            live = k <= ahead
            returns += np.where(live, gamma**k * self._rr[(rows + k) % cap], 0.0)
        return returns, self._rs2[(rows + ahead) % cap], gamma ** (ahead + 1)

    def observe(
        self, raw_next: RawSense, levels_next: tuple[float, ...], reward: float, *, learn: bool = True, learn_model: bool = True,
    ) -> StepReport:
        """يعلّم النماذجَ بالانتقال (الحسّ والحاجاتُ والفعل ← الحسُّ والحاجاتُ التالية)، ويعيد مفاجأتَه. `learn_model=False`: نموذجُ العالم مجمَّد."""
        assert self._last is not None, "observe بلا act قبلها"
        feat, dev, action, ctx, relief = self._last
        feat2 = self._sense(raw_next)
        self._cached = (raw_next, feat2)
        dev2 = self.drive.deviation(levels_next)
        x = self.model.inputs(feat, dev, action, relief)
        y, mask = self.model.target(feat, dev, feat2, dev2)
        predicted = self.model.predict(x)
        # الجسدُ يقصّ كلَّ حاجةٍ إلى أرضيتها وسقفها: يُقارَن بما وقع تنبّؤٌ مقصوصٌ كذلك (لا خطأَ في حاجةٍ بلغت أرضيتَها لأن الرأسَ الخطّيّ تنبّأ بنزولٍ أكبر منها) — وإلا ارتفعت المفاجأةُ
        # بالقصّ وحده (٢–٣ في الدورة بدل ٠٫٠٥ حين ٢٤٪ من انتقالات الجديد مقصوصة) وتبعها تقدّمُ التعلّم المشتقُّ منها
        needs = slice(PRIMARY_DIM, None)
        unit = self.model.out_scale[needs]
        predicted_dev_raw = dev + predicted[needs] / unit
        predicted[needs] = (np.clip(predicted_dev_raw, self.drive.dev_low, self.drive.dev_high) - dev) * unit
        surprise = self.model.error(predicted, y, mask)
        predicted_dev = self.model.decode_needs(dev, predicted)
        predicted_levels = tuple(float(v) for v in (predicted_dev * self.drive.span + self.drive.setpoint))

        i = self._ptr
        self._rx[i], self._ry[i], self._rm[i] = x, y, mask
        self._rs[i] = np.concatenate((feat, dev))
        self._rs2[i] = np.concatenate((feat2, dev2))
        self._rr[i] = reward
        self._rp[i] = surprise + abs(reward) + PRIORITY_FLOOR
        self._ptr = (i + 1) % self.spec.replay
        self._filled = min(self._filled + 1, self.spec.replay)
        if learn:
            rows = np.concatenate(([i], self._sample(self.spec.batch)))
            if learn_model:
                # حاجةٌ بلغت أرضيتَها أو سقفَها في هذه الدورة قُصَّ تغيّرُها فملاحظتُها **حدٌّ** لا قيمة: تُهمَل (لا يُعلَّم منها الرأسُ الخطّي أثرَ الفعل) إن كان تنبّؤُه متّسقاً مع القصّ
                # (بلغ الحدَّ أو جاوزه بهامش `CENSOR_MARGIN`)، وتُستعمل إن كان تنبّؤُه دونه — إشباعٌ متوقَّعٌ لم يقع على حاجةٍ في سقف عجزها (أكلٌ لا يُغذّي) ملاحظةٌ تدحض التوقّع
                # فلا يجوز إهمالُها: كان الإهمالُ المطلق يوقف تعلّمَ الطاقة كلَّه بعد أن يبلغ العاملُ الجائعُ أرضيتَه (قِيس: أثرُ الأكل المتوقَّع يثبت عند ٠٫٣ بعد الكسر)
                at_high = dev2 >= self.drive.dev_high - 1e-5
                at_low = dev2 <= self.drive.dev_low + 1e-5
                if self.spec.model.head_censor == "all":
                    censored = at_high | at_low
                else:
                    consistent = (at_high & (predicted_dev_raw >= self.drive.dev_high - CENSOR_MARGIN)) | (at_low & (predicted_dev_raw <= self.drive.dev_low + CENSOR_MARGIN))
                    censored = consistent
                losses = self.model.train(self._rx[rows], self._ry[rows], self._rm[rows], censored=censored)
                if self.spec.priority > 0:
                    self._rp[rows[1:]] = losses[1:] + np.abs(self._rr[rows[1:]]) + PRIORITY_FLOOR
                if self.spec.burst > 0 and self.steps >= BURST_AFTER and surprise > self.spec.burst_factor * self._surprise_ema:
                    for _ in range(self.spec.burst):
                        self.model.train(self._rx[rows], self._ry[rows], self._rm[rows], fresh=False)
            if self.spec.value.nstep > 1:
                returns, boot, discount = self._nstep(rows)
                self.value.td_update_n(self._rs[rows], returns, boot, discount)
            else:
                self.value.td_update(self._rs[rows], self._rr[rows], self._rs2[rows])
            if self.spec.value.imagine > 0 and self.steps >= IMAGINE_AFTER:
                states = self._rs[self._sample(self.spec.value.imagine)]
                if self.memory.enabled:
                    # اتّساق اللقطة: ما ملأته الذاكرةُ وقتَ التجربة يُعاد من الخريطة الحاليّة (المشتقّةُ من الأوّلية ثم الملء)، لتتّفق مع الحالة التالية المتخيَّلة (تُملأ منها)
                    states = states.copy()
                    states[:, :BASE_DIM] = derive(states[:, :PRIMARY_DIM], self.geo)
                    self.memory.fill(states[:, :SENSE_DIM], self.geo.radius)
                self.value.imagine_update(states, SENSE_DIM, self._imagine, self.drive, self.spec.actions)
        self.progress.update(ctx, surprise)
        self._surprise_ema += EMA_RATE * (surprise - self._surprise_ema) if self.steps else surprise - self._surprise_ema
        self.steps += 1
        return StepReport(surprise, predicted_levels, ctx, relief)
