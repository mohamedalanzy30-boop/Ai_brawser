"""————— المحرّك: القشرة الجبهية تنسّق الدوافع والمكافأة والنفور واختيار الفعل —————

دورةُ الاستعمال (`docs/MOTIVATION_SPEC.md` §٦):

    engine.choose(state, actions)                       ← فعلٌ واحد
    ...ينفّذه العالم ويرجع بـ`Outcome`...
    report = engine.learn(state, action, next_state, outcome)
    engine.tick(dt)                                     ← يمضي الزمن

والسياقُ (الحالة + الدافعُ المهيمن) هو مفتاحُ كلِّ ما يُتعلَّم، فيتعلّم «حين أجوع آكل، وحين
أعطش أشرب». والمكافأةُ الكلية = خارجية + خفضُ الدافع + جِدّة؛ والعقابُ **لا يدخلها** بل يُطرح
من `delta` مرّةً واحدة في الحُصين الجانبي.

وكلُّ الحالة تُحفَظ JSON وتُستعاد بما فيها مولّدُ العشوائية، فيعطي المحفوظُ المستعادُ
السلوكَ نفسه قراراً بقرار. بايثون خالص (المكتبة القياسية وحدها) — يعمل على أندرويد كما هو.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .aversion import Aversion, defense
from .basal_ganglia import HABIT_GAIN, BasalGanglia, choices
from .drives import CURIOSITY, Drives
from .reward import GAMMA, Reward, addictive_delta, reported_dopamine

STATE_VERSION = 1

#: وزنُ الجِدّة في المكافأة الكلية (فوق ما تُنقصه من دافع الفضول)
NOVELTY_WEIGHT = 0.2

#: كم يعاقِب الخوفُ المترابطُ الفعلَ في درجته
FEAR_WEIGHT = 1.0


@dataclass(slots=True)
class Outcome:
    """ما رجع به العالمُ بعد الفعل."""

    reward: float = 0.0
    punishment: float = 0.0
    #: إشباعُ الدوافع: {اسمُ الدافع: كم نقصت حاجتُه}
    satisfies: dict[str, float] = field(default_factory=dict)
    novelty: float = 0.0
    #: مسافةُ التهديد في [0, 1] (صفرٌ ملاصق)، أو None إن لم يكن تهديد
    threat_distance: float | None = None
    escapable: bool = True
    #: قوّةُ المؤثّر (دوائي): صفرٌ للمكافأة الطبيعية
    potency: float = 0.0
    terminal: bool = False


@dataclass(slots=True)
class Report:
    #: خطأُ التنبّؤ قبل طرح العقاب (وبعد دوبامين المؤثّر إن كان)
    delta: float
    #: خطأُ التنبّؤ الفعلي بعد الحُصين الجانبي — به يُتعلَّم
    delta_effective: float
    #: الدوبامين كما يُبلَّغ: قفزاتٌ كاملة وهبوطٌ محدود
    dopamine: float
    wanting: float
    liking: float
    craving: float
    fear: float
    anxiety: float
    defense: str | None
    dominant: str | None
    habenula: float
    vigor: float
    total_reward: float


def _finite(x: Any, fallback: float = 0.0) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return fallback


class MotivationEngine:
    __slots__ = ("aversion", "bg", "drives", "habit_gain", "reward", "rng")

    def __init__(self, *, seed: int = 0, gamma: float = GAMMA, habit_gain: float = HABIT_GAIN) -> None:
        self.drives = Drives()
        self.reward = Reward(gamma=gamma)
        self.aversion = Aversion()
        self.bg = BasalGanglia()
        self.habit_gain = max(0.0, _finite(habit_gain, HABIT_GAIN))
        self.rng = random.Random(seed)

    # ————— الاختيار —————

    def context(self, state: str) -> str:
        return self.drives.context(state)

    def vigor(self) -> float:
        """الحيوية: يُنقصها فقدانُ المتعة (الحُصين الجانبي) — واليائسُ لا يستكشف."""
        return 1 - self.aversion.lhb.anhedonia()

    def scores(self, state: str, actions: Sequence[str]) -> dict[str, float]:
        ctx = self.context(state)
        risk = self.aversion.bnst.risk_aversion()
        curiosity = self.drives.urgency(CURIOSITY) * self.vigor()
        return {
            action: self.bg.score(
                ctx,
                action,
                risk_aversion=risk,
                curiosity=curiosity,
                fear_penalty=FEAR_WEIGHT * self.aversion.amygdala.fear_of(f"{state}|{action}"),
                habit_gain=self.habit_gain,
            )
            for action in choices(actions)
        }

    def choose(self, state: str, actions: Sequence[str]) -> str:
        """يحدّد السياق ← يحسب الدرجات ← يختار بـsoftmax بحرارةٍ من اليقظة (Yerkes-Dodson)."""
        return BasalGanglia.softmax_choice(self.scores(state, actions), self.drives.temperature(), self.rng)

    # ————— التعلّم —————

    def learn(self, state: str, action: str, next_state: str, outcome: Outcome) -> Report:
        ctx = self.context(state)
        punishment = max(0.0, _finite(outcome.punishment))
        potency = max(0.0, _finite(outcome.potency))
        external = _finite(outcome.reward)

        # المكافأةُ الكلية: خارجية + خفضُ الدافع + جِدّة. والعقابُ ليس منها.
        reduction = self.drives.satisfy(outcome.satisfies) + self.drives.novelty(outcome.novelty)
        total = external + reduction + NOVELTY_WEIGHT * max(0.0, _finite(outcome.novelty))

        next_ctx = self.context(next_state)
        delta = addictive_delta(self.reward.critic.delta(ctx, total, next_ctx, outcome.terminal), potency)
        effective = self.aversion.lhb.effective_delta(delta, punishment)

        self.reward.critic.update(ctx, effective)
        # والمشغّل يتعلّم من خطأٍ خاصٍّ بفعله: ما نال + γ·قيمةُ ما بعده − ما توقّعه من هذا الفعل هنا
        future = 0.0 if outcome.terminal else self.reward.critic.gamma * self.reward.critic.value(next_ctx)
        actor = addictive_delta(total + future - self.bg.value(ctx, action), potency) - punishment
        self.bg.update(ctx, action, actor, total - punishment)
        pair = f"{state}|{action}"
        self.aversion.amygdala.learn([pair], punishment)
        self.aversion.lhb.feed(punishment, delta)

        threat = punishment
        if outcome.threat_distance is not None:
            threat = max(threat, 1 - min(1.0, max(0.0, _finite(outcome.threat_distance, 1.0))))
        if threat > 0:
            self.aversion.bnst.feed(threat)
            self.drives.threat(threat)

        if external > 0 or potency > 0:
            self.reward.opponent.stimulate(max(0.0, external) + potency, potency)
        self.reward.sensitize(state, potency)

        return Report(
            delta=delta,
            delta_effective=effective,
            dopamine=reported_dopamine(effective),
            wanting=self.reward.wanting(state, ctx),
            liking=self.reward.liking(self.aversion.lhb.anhedonia()),
            craving=self.reward.craving(state),
            fear=self.aversion.amygdala.fear_of(pair),
            anxiety=self.aversion.bnst.anxiety,
            defense=defense(outcome.threat_distance, outcome.escapable),
            dominant=self.drives.dominant(),
            habenula=self.aversion.lhb.activity,
            vigor=self.vigor(),
            total_reward=total,
        )

    def tick(self, dt: float) -> None:
        """يمضي الزمن: تنمو الحاجات، ويتلاشى التوترُ والقلقُ ونشاطُ الحُصين والعمليةُ المضادة."""
        self.drives.tick(dt)
        self.aversion.tick(dt)
        self.reward.tick(dt)

    # ————— الحفظ والاسترجاع —————

    def export_state(self) -> dict[str, Any]:
        version, internal, gauss = self.rng.getstate()
        return {
            "version": STATE_VERSION,
            "habit_gain": self.habit_gain,
            "drives": self.drives.to_dict(),
            "reward": self.reward.to_dict(),
            "aversion": self.aversion.to_dict(),
            "basal_ganglia": self.bg.to_dict(),
            "rng": [version, list(internal), gauss],
        }

    def load_state(self, data: dict[str, Any]) -> None:
        """يستعيد حالةً محفوظة. وحالةٌ بإصدارٍ لا يعرفه تُرفض بلا أن يُمسّ شيء."""
        if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
            raise ValueError("حالةُ نظام الدوافع بإصدارٍ لا يُعرَف")
        self.habit_gain = max(0.0, _finite(data.get("habit_gain"), HABIT_GAIN))
        self.drives = Drives.from_dict(dict(data.get("drives", {})))
        self.reward = Reward.from_dict(dict(data.get("reward", {})))
        self.aversion = Aversion.from_dict(dict(data.get("aversion", {})))
        self.bg = BasalGanglia.from_dict(dict(data.get("basal_ganglia", {})))
        rng = data.get("rng")
        if isinstance(rng, list) and len(rng) == 3:
            self.rng.setstate((int(rng[0]), tuple(int(x) for x in rng[1]), rng[2]))

    @staticmethod
    def from_state(data: dict[str, Any]) -> MotivationEngine:
        engine = MotivationEngine()
        engine.load_state(data)
        return engine
