"""حلقةُ العامل في العالم: حسٌّ ← فعلٌ ← حسٌّ تالٍ ← تعلّم، دوراتٍ بأقصى سرعة، وكلُّ دورةٍ صفٌّ في السجلّ؛ ومحاولاتُ الوصول إلى الطعام.

الحلقةُ هي حلقةُ المرحلة ١ (`zubair/world/run.py`) وقد صار الفاعلُ فيها عاملاً يتعلّم: يُمرَّر إلى الجسد ما يُشبع به الحاجةَ للجديد
(`Body.live(relief=…)`)، ويُعلَّم العاملُ بما وقع. وفي تجربة كسر القاعدة (٢–٢) يبقى الطعامُ يُؤكَل من العالم ولا يُغذّي الجسد بعد الدورة T.
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field, replace

import numpy as np

from zubair.brain.agent.agent import Agent
from zubair.brain.agent.senses import I_ON_FOOD, Geometry
from zubair.brain.agent.spec import AgentSpec
from zubair.world.body import ACTIONS, EAT, REST, Body
from zubair.world.grid import World
from zubair.world.log import CycleLog
from zubair.world.settings import NEEDS, Settings

from .bridge import drive_spec, raw_of


@dataclass(slots=True)
class AgentRun:
    label: str
    seed: int
    steps: int
    #: مستوياتُ الحاجات بعد كلّ دورة (دورات × ٤)
    levels: np.ndarray
    actions: np.ndarray
    pos: np.ndarray
    surprise: np.ndarray
    #: هل أُكل طعامٌ فعلاً في الدورة (وقع الفعلُ على طعام) — ولو لم يُغذِّ بعد الكسر
    ate: np.ndarray
    severe: np.ndarray
    #: كلُّ الحاجات في نطاق الراحة
    comfort_all: np.ndarray
    drive: np.ndarray
    #: ما أُنقِص من الحاجة للجديد بإشباع العامل في كلّ دورة
    relief: np.ndarray
    median_cycle_ms: float
    p95_cycle_ms: float
    agent: Agent
    settings: Settings
    run_id: int | None = None
    extra: dict[str, float] = field(default_factory=dict)
    #: مجسّاتُ تعلّم الكسر (٢–٢، التعريف الثاني): عددُ حالات المجسّ وأثرُ الأكل المتوقَّع عند كلّ إزاحةٍ عن T — أو None
    probe: dict[str, object] | None = None


@dataclass(frozen=True, slots=True)
class BreakProbe:
    """مجسّاتُ تعلّم الكسر (٢–٢، التعريف الثاني): آخرُ `max_states` حالةً وقف فيها العاملُ على طعامٍ في الدورات `window` قبل T، ويُقاس بها عند T + كلّ إزاحةٍ في `offsets`
    **أثرُ الأكل المتوقَّع** في نموذج العالم كما هو: التغيّرُ المتنبَّأ به في انحراف الطاقة بـ«يأكل» ناقصاً التغيّرَ المتنبَّأ به بـ«يرتاح» على الحالة نفسها، متوسّطاً على المجموعة."""

    window: int
    max_states: int
    offsets: tuple[int, ...]


def eat_effect(agent: Agent, feats: np.ndarray, devs: np.ndarray) -> float:
    """أثرُ الأكل المتوقَّع (انحرافُ الطاقة، بوحدة الانحراف المطبَّع) متوسّطاً على حالات المجسّ؛ ٠ إن لم يكن مجسّ."""
    if len(feats) == 0:
        return 0.0
    n = len(feats)
    eat = agent.model.need_change(feats, devs, np.full(n, ACTIONS.index(EAT)))[:, 0]
    rest = agent.model.need_change(feats, devs, np.full(n, ACTIONS.index(REST)))[:, 0]
    return float(np.mean(eat - rest))



def run_agent(
    label: str, agent_spec: AgentSpec, settings: Settings, *, seed: int, steps: int, log: CycleLog | None = None,
    experiment: str = "phase2", break_at: int | None = None, freeze_at: int | None = None, plan_settings: dict | None = None,
    probe: BreakProbe | None = None,
) -> AgentRun:
    """يشغّل عاملاً `steps` دورة. `break_at`: من هذه الدورة لا يُغذّي الطعامُ الجسد. `freeze_at`: من هذه الدورة يتجمّد نموذجُ العالم.

    `probe` (مع `break_at`): يجمع حالاتِ المجسّ قبل T ويقيس أثرَ الأكل المتوقَّع في بداية الدورة T (قبل أول تحديثٍ بعد الكسر) وعند T + كلّ إزاحة (بداية تلك الدورة).
    """
    world = World(settings, seed)
    body = Body(settings)
    drive = drive_spec(settings)
    agent = Agent(agent_spec, drive, Geometry(settings.world.size, settings.world.vision_day), seed=seed + 50_000)
    size = settings.world.size
    run_id = (
        log.start(experiment=experiment, seed=seed, controller=label, world_version=settings.version,
                  settings={"world": settings.as_dict(), **(plan_settings or {})})
        if log is not None else None
    )
    levels = np.empty((steps, len(NEEDS)), dtype=np.float32)
    actions = np.empty(steps, dtype=np.int8)
    pos = np.empty((steps, 2), dtype=np.int16)
    surprise = np.empty(steps, dtype=np.float64)
    ate = np.zeros(steps, dtype=bool)
    severe = np.zeros(steps, dtype=bool)
    comfort = np.zeros(steps, dtype=bool)
    drives = np.empty(steps, dtype=np.float64)
    reliefs = np.empty(steps, dtype=np.float64)
    times = np.empty(steps, dtype=np.float64)
    clock = time.perf_counter
    raw = raw_of(world.observe(), size)
    probe_states: deque[tuple[np.ndarray, np.ndarray]] = deque(maxlen=probe.max_states if probe is not None else 1)
    probe_effects: dict[int, float] = {}
    probe_count = 0
    for t in range(steps):
        if probe is not None and break_at is not None and (t - break_at) in probe.offsets:
            feats = np.stack([f for f, _ in probe_states]) if probe_states else np.zeros((0, 1), dtype=np.float32)
            devs = np.stack([d for _, d in probe_states]) if probe_states else np.zeros((0, 1), dtype=np.float32)
            probe_effects[t - break_at] = eat_effect(agent, feats, devs)
            probe_count = len(probe_states)
        start = clock()
        action = agent.act(raw, body.snapshot())
        if probe is not None and break_at is not None and break_at - probe.window <= t < break_at:
            feat, dev = agent.last_state()
            if feat[I_ON_FOOD] > 0.5:
                probe_states.append((feat, dev))
        sensed = world.step(ACTIONS[action])
        broken = break_at is not None and t >= break_at
        reward = body.live(replace(sensed, ate=False) if broken else sensed, relief=agent.relief)
        raw = raw_of(world.observe(), size)
        report = agent.observe(raw, body.snapshot(), reward, learn_model=not (freeze_at is not None and t >= freeze_at))
        times[t] = clock() - start

        snap = body.snapshot()
        levels[t] = snap
        actions[t] = action
        pos[t] = world.agent
        surprise[t] = report.surprise
        ate[t] = sensed.ate
        is_severe = body.severe()
        severe[t] = is_severe
        comfort[t] = all(body.comfortable(name) for name in NEEDS)
        drives[t] = body.drive()
        reliefs[t] = report.relief
        if log is not None:
            log.cycle(t, snap, drives[t], reward, ACTIONS[action], world.agent, sensed.night, is_severe,
                      prediction=",".join(f"{v:.4f}" for v in report.predicted_levels), prediction_error=report.surprise)
    if log is not None:
        log.finish(steps)
    return AgentRun(
        label=label, seed=seed, steps=steps, levels=levels, actions=actions, pos=pos, surprise=surprise, ate=ate,
        severe=severe, comfort_all=comfort, drive=drives, relief=reliefs, median_cycle_ms=float(np.median(times) * 1000),
        p95_cycle_ms=float(np.percentile(times, 95) * 1000), agent=agent, settings=settings, run_id=run_id,
        probe=None if probe is None else {"states": probe_count, "effects": {str(k): v for k, v in sorted(probe_effects.items())}},
    )


# ————— محاولاتُ الوصول إلى الطعام (٢–١) —————

#: مسافةُ مانهاتن بين الموضع والطعام في المحاولة، والإزاحةُ ضمن مدى الرؤية فيكون الطعامُ مرئياً عند البدء
REACH_MIN, REACH_MAX = 5, 6


@dataclass(frozen=True, slots=True)
class ReachResult:
    #: مسافةُ مانهاتن إلى أقرب طعام عند البدء
    manhattan: int
    #: دوراتٌ حتى وقف على طعام (أو ما بعد السقف إن لم يصل)
    steps: int
    reached: bool

    @property
    def ratio(self) -> float:
        return self.steps / self.manhattan if self.reached else math.inf


def reach_attempts(
    agent: Agent, settings: Settings, *, seed: int, attempts: int, hungry_energy: float, cap_factor: int = 4,
) -> list[ReachResult]:
    """يضع العاملَ على بُعد ٥–٦ خانات (مانهاتن) من طعامٍ مرئيٍّ نهاراً وهو جائع، ويعدّ دوراته حتى يقف على طعام — بلا تعلّمٍ ولا استكشاف.

    كلُّ محاولةٍ في عالمٍ جديدٍ ببذرةٍ جديدة (تخطيطُ طعامٍ جديد، والدورةُ دون ٢٠٠ فهو نهار، وأوّلُ شيءٍ جديد عند ١٥٠ فلا يظهر في المحاولة):
    تُختار خانةٌ عشوائية يكون أقربُ طعامٍ منها على بُعد ٥ أو ٦ ضمن مدى الرؤية، والحاجاتُ عند اتّزانها إلا الطاقة (`hungry_energy`).
    """
    rng = np.random.default_rng(seed + 31_000)
    size = settings.world.size
    r = settings.world.vision_day
    drive = drive_spec(settings)
    out: list[ReachResult] = []
    for k in range(attempts):
        world = World(settings, seed * 10_000 + k + 1)
        food = sorted(world.food)
        while True:
            fx, fy = food[int(rng.integers(len(food)))]
            dx, dy = int(rng.integers(-r, r + 1)), int(rng.integers(-r, r + 1))
            start = (fx - dx, fy - dy)
            if not REACH_MIN <= abs(dx) + abs(dy) <= REACH_MAX or not (0 <= start[0] < size and 0 <= start[1] < size):
                continue
            if start in world.screen_cells or start == world.creature:
                continue
            nearest = min(abs(x - start[0]) + abs(y - start[1]) for x, y in food)
            if REACH_MIN <= nearest <= REACH_MAX:
                break
        world.agent = start
        body = Body(settings)
        body.levels["energy"] = hungry_energy
        manhattan = nearest
        cap = cap_factor * manhattan
        steps, reached = cap + 1, False
        agent.reset_plan()
        for t in range(cap + 1):
            if world.agent in world.food:
                steps, reached = t, True
                break
            raw = raw_of(world.observe(), size)
            action = agent.act(raw, body.snapshot(), explore=False)
            body.live(world.step(ACTIONS[action]), relief=agent.relief)
        out.append(ReachResult(manhattan, steps, reached))
    del drive
    return out


# ————— محاولاتُ التذكّر (النسخة ٣، للإعلام) —————

#: أبعدُ مسافة مانهاتن بين موضع الاختبار والطعام المتذكَّر في محاولة التذكّر
RECALL_MAX = 8


def recall_attempts(
    agent: Agent, settings: Settings, *, seed: int, attempts: int, hungry_energy: float, memory: bool = True, cap_factor: int = 4,
) -> list[ReachResult]:
    """يقيس **استعمالَ الذاكرة**: يرى العاملُ طعاماً عن قرب (فتسجّله الذاكرة)، ثم يُنقَل إلى موضعٍ **لا يرى منه أيَّ طعام** على بُعد ٤–٨ خطوات من ذاك الطعام، جائعاً، وعليه أن يعود إليه.

    كلُّ محاولةٍ في عالمٍ جديد (كمحاولات الوصول): يُختار طعامٌ F، وموضعُ الرؤية قربه (خليةٌ حوله) فيراه، ثم موضعُ الاختبار خارج مدى الرؤية من كلّ طعامٍ في العالم.
    `memory=False` يُعطّل الذاكرةَ وقتَ الاختبار فقط (الشبكاتُ كما دُرّبت): الفرقُ بينه وبين `memory=True` هو ما تضيفه الذاكرةُ لعاملٍ مدرَّب. بلا تعلّمٍ ولا استكشاف.
    """
    rng = np.random.default_rng(seed + 77_000)
    size = settings.world.size
    r = settings.world.vision_day
    saved = agent.memory.enabled
    agent.memory.enabled = saved and memory
    out: list[ReachResult] = []
    try:
        for k in range(attempts):
            world = World(settings, seed * 10_000 + k + 1)
            food = sorted(world.food)
            while True:
                fx, fy = food[int(rng.integers(len(food)))]
                near = (fx + int(rng.integers(-1, 2)), fy + int(rng.integers(-1, 2)))
                dx, dy = int(rng.integers(-RECALL_MAX, RECALL_MAX + 1)), int(rng.integers(-RECALL_MAX, RECALL_MAX + 1))
                start = (fx + dx, fy + dy)
                inside = all(0 <= v < size for v in (*near, *start))
                if not inside or max(abs(dx), abs(dy)) <= r or abs(dx) + abs(dy) > RECALL_MAX:
                    continue
                if any(max(abs(x - start[0]), abs(y - start[1])) <= r for x, y in food):
                    continue
                if start in world.screen_cells or start == world.creature or near in world.screen_cells:
                    continue
                break
            manhattan = abs(dx) + abs(dy)
            body = Body(settings)
            body.levels["energy"] = hungry_energy
            agent.reset_plan()
            world.agent = near
            agent.act(raw_of(world.observe(), size), body.snapshot(), explore=False)  # يرى الطعام فتسجّله الذاكرة
            world.agent = start
            cap = cap_factor * manhattan
            steps, reached = cap + 1, False
            for t in range(cap + 1):
                if world.agent in world.food:
                    steps, reached = t, True
                    break
                raw = raw_of(world.observe(), size)
                action = agent.act(raw, body.snapshot(), explore=False)
                body.live(world.step(ACTIONS[action]), relief=agent.relief)
            out.append(ReachResult(manhattan, steps, reached))
    finally:
        agent.memory.enabled = saved
        agent.reset_plan()
    return out
