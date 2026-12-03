"""تشغيلُ حلقةٍ واحدة: متحكّمٌ يقود الجسدَ في العالم دوراتٍ بأقصى سرعة، وكلُّ دورةٍ صفٌّ في السجلّ، وتُجمَع أرقامُها.

لا مؤقّتَ هنا ولا انتظار: «التدريبُ والتجاربُ بأقصى سرعة» (البرومبت). والحلقةُ الحيّة بـ١٠٠ مث للعرض شأنٌ آخر لم يُبنَ في المرحلة ١.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from .body import Body
from .grid import Observation, World
from .log import CycleLog
from .settings import NEEDS, Settings


class Controller(Protocol):
    name: str

    def act(self, obs: Observation, needs: tuple[float, ...]) -> str: ...


@dataclass(slots=True)
class EpisodeStats:
    controller: str
    seed: int
    steps: int
    mean_drive: float
    severe_fraction: float
    #: كم مرّةً دخلت كلُّ حاجةٍ نطاقَ الراحة من خارجه، لكلّ ١٠٬٠٠٠ دورة؛ وهل غادرته قطّ
    comfort_entries: dict[str, float] = field(default_factory=dict)
    left_comfort: dict[str, bool] = field(default_factory=dict)
    #: خروجٌ عن الأرضية أو السقف، وقيمٌ غيرُ منتهية — يجب أن يكونا صفراً
    bound_violations: int = 0
    nonfinite: int = 0
    median_cycle_ms: float = 0.0
    p95_cycle_ms: float = 0.0
    mean_levels: dict[str, float] = field(default_factory=dict)
    run_id: int | None = None


def run_episode(
    controller: Controller, *, seed: int, steps: int, settings: Settings, log: CycleLog | None = None,
    experiment: str = "phase1",
) -> EpisodeStats:
    world = World(settings, seed)
    body = Body(settings)
    run_id = (
        log.start(experiment=experiment, seed=seed, controller=controller.name, world_version=settings.version,
                  settings=settings.as_dict())
        if log is not None else None
    )
    drive_sum = 0.0
    severe = 0
    violations = 0
    nonfinite = 0
    comfortable = {name: body.comfortable(name) for name in NEEDS}
    entries = dict.fromkeys(NEEDS, 0)
    left = dict.fromkeys(NEEDS, False)
    level_sums = dict.fromkeys(NEEDS, 0.0)
    times = np.empty(steps, dtype=np.float64)
    clock = time.perf_counter
    for t in range(steps):
        start = clock()
        obs = world.observe()
        action = controller.act(obs, body.snapshot())
        sensed = world.step(action)
        reward = body.live(sensed)
        drive = body.drive()
        is_severe = body.severe()
        if log is not None:
            log.cycle(t, body.snapshot(), drive, reward, action, world.agent, sensed.night, is_severe)
        times[t] = clock() - start

        drive_sum += drive
        severe += is_severe
        for name in NEEDS:
            level = body.levels[name]
            spec = settings.needs[name]
            level_sums[name] += level
            if not math.isfinite(level):
                nonfinite += 1
            elif not spec.low <= level <= spec.high:
                violations += 1
            now = body.comfortable(name)
            if now and not comfortable[name]:
                entries[name] += 1
            if not now:
                left[name] = True
            comfortable[name] = now
        if not (math.isfinite(drive) and math.isfinite(reward)):
            nonfinite += 1
    if log is not None:
        log.finish(steps)
    per_10k = 10_000 / steps
    return EpisodeStats(
        controller=controller.name,
        seed=seed,
        steps=steps,
        mean_drive=drive_sum / steps,
        severe_fraction=severe / steps,
        comfort_entries={name: entries[name] * per_10k for name in NEEDS},
        left_comfort=left,
        bound_violations=violations,
        nonfinite=nonfinite,
        median_cycle_ms=float(np.median(times) * 1000),
        p95_cycle_ms=float(np.percentile(times, 95) * 1000),
        mean_levels={name: level_sums[name] / steps for name in NEEDS},
        run_id=run_id,
    )
