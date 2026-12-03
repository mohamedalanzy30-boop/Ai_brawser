"""تجربةُ الملل المضبوطة (٢–٣ بالتعريف الثاني، `docs/plans/needs-to-speech-plan-2026-10-25.md` قسمُ «المرحلة ٢ — الحكمُ بالتعريفات الثانية»).

بعد التشغيل الرئيسي يُؤخذ العاملُ المتدرّب **ويستمرّ يتعلّم** في محاولاتٍ متتالية قصيرة، في كلٍّ منها:
- الطاقةُ والراحةُ والتواصل **مثبَّتةٌ على اتّزانها** في كلّ دورة، والحاجةُ للجديد تبدأ عند حدّ النقص الشديد ثم تتحرّك بقوانين الجسد وبإشباع العامل (`Body.live(relief=…)`)؛
- لا طعامَ ولا كائن، وعالمٌ جديدٌ لكلّ محاولة (ببذرةٍ جديدة): شاشةُ تشويشٍ في مكانها، **وشيءٌ جديدٌ يُولَد لهذه المحاولة**؛
- يُوضَع العاملُ على بُعد مانهاتن `distance` من **مركز الشاشة** ومن **الشيء الجديد** (والشيءُ مرئيٌّ عند البدء، وخارجَ نطاق «قرب الشاشة» كي لا يكون بلوغُه وقتاً قرب الشاشة)،
  والمواضعُ **تدور** على خلايا البدء ولكلّ خليةٍ شيءٌ ثابت — فآخرُ N محاولةً بمواضع أوّل N نفسِها حين يقسم عددُ الخلايا فرقَ الفهرسين؛
- ε = ٠ (يخطّط ولا يستكشف)، وطولُ المحاولة `length` دورة.
والقياسُ: كسرُ دورات المحاولة التي يكون فيها العاملُ ضمن `near_screen` خلية من الشاشة (القناعُ نفسُه في `phase2.near_screen_mask`).

**لماذا بهذا الشكل**: في التشغيل الرئيسي لا تجذب الشاشةُ أيّاً من النسختين (≈ ٠٫٠٩ من الدورات في كلّ ربع) لأن «الجديد» حاجةٌ ضعيفةٌ أمام الطاقة والشاشةُ في زاوية.
هنا لا حاجةَ غيرُها، وبين الشاشة والشيء الجديد مسافةٌ واحدة — فيظهر أين يقضي العاملُ وقتَه إن كان إشباعُ حاجته للجديد من مصدرٍ لا يُتعلَّم.

العالمُ هنا صنفٌ فرعيٌّ من `zubair.world.grid.World` يعيش في المختبر (العالمُ نفسُه لا يُمسّ)، والعاملُ لا يعرف أنه في محاولة: حسٌّ وحاجات ومكافأة كما في التشغيل الرئيسي.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from zubair.world.body import ACTIONS, Body
from zubair.world.grid import World
from zubair.world.settings import NEEDS, Settings

from .bridge import raw_of

type Cell = tuple[int, int]

#: موضعٌ بعيدٌ عن الشبكة كلِّها: الكائنُ «غائب» (لا يُرى ولا يُسمع ولا يتحرّك)
ABSENT: Cell = (-1000, -1000)


class TrialWorld(World):
    """عالمُ محاولة: لا طعامَ ولا كائنَ يتحرّك، وشيءٌ جديدٌ واحدٌ يضعه المجرِّب. الباقي (الشاشةُ والجدرانُ والرؤيةُ) كما في العالم."""

    def _move_creature(self) -> None:
        return

    def arrange(self, agent: Cell, thing: Cell) -> None:
        self.food.clear()
        self.regrow.clear()
        self.creature = ABSENT
        self.attract = 0
        self.objects = {thing}
        self.agent = agent
        self.visits[:] = 0.0


@dataclass(frozen=True, slots=True)
class TrialOutcome:
    #: كسرُ دورات المحاولة ضمن `near_screen` خلية من الشاشة
    near_screen: float
    #: كسرُها ضمن `near_screen` خلية من الشيء الجديد (للإعلام)
    near_object: float
    #: متوسّطُ ما أُشبع به الجديد في الدورة، ومستواه عند نهاية المحاولة (للإعلام)
    relief: float
    novelty_end: float


def screen_center(settings: Settings) -> tuple[float, float]:
    w = settings.world
    ox, oy = w.screen_origin
    return ox + (w.screen_size - 1) / 2.0, oy + (w.screen_size - 1) / 2.0


def near_cells(settings: Settings, radius: int) -> frozenset[Cell]:
    """كلُّ خليةٍ في الشبكة ضمن `radius` (تشيبيشيف) من أقرب خانةٍ من الشاشة."""
    ox, oy = settings.world.screen_origin
    far = settings.world.screen_size - 1
    size = settings.world.size
    return frozenset(
        (x, y) for x in range(size) for y in range(size)
        if max(max(0, ox - x, x - (ox + far)), max(0, oy - y, y - (oy + far))) <= radius
    )


def start_cells(settings: Settings, distance: int) -> list[Cell]:
    """خلايا الشبكة التي مسافةُ مانهاتن بينها وبين مركز الشاشة `distance` بالضبط (والشاشةُ ٢×٢ فمركزُها نقطةٌ بين أربع خلايا) وليست من الشاشة."""
    cx, cy = screen_center(settings)
    size = settings.world.size
    screen = World(settings, 0).screen_cells
    return [
        (x, y) for x in range(size) for y in range(size)
        if abs(abs(x - cx) + abs(y - cy) - distance) < 1e-9 and (x, y) not in screen
    ]


def thing_cells(settings: Settings, agent: Cell, distance: int, near: frozenset[Cell]) -> list[Cell]:
    """خلايا الشيء الجديد الممكنة لموضع العامل: على بُعد مانهاتن `distance` منه، مرئيةٌ عند البدء (تشيبيشيف ≤ مدى النهار)، ليست من الشاشة ولا قربَها."""
    size = settings.world.size
    r = settings.world.vision_day
    out = []
    for x in range(size):
        for y in range(size):
            d = abs(x - agent[0]) + abs(y - agent[1])
            if d == distance and max(abs(x - agent[0]), abs(y - agent[1])) <= r and (x, y) not in near:
                out.append((x, y))
    return out


def boredom_trials(
    agent, settings: Settings, *, seed: int, trials: int, length: int, distance: int, near_screen: int,
) -> list[TrialOutcome]:
    """`trials` محاولةً متتالية على العامل نفسِه (يتعلّم بينها وفيها). `agent` يوفّر `act` و`observe` و`relief` و`reset_plan` (كـ`Agent`)."""
    rng = np.random.default_rng(seed + 91_000)
    size = settings.world.size
    starts = start_cells(settings, distance)
    assert starts, "لا خليةَ على هذه المسافة من مركز الشاشة"
    near = near_cells(settings, near_screen)
    novelty = settings.needs["novelty"]
    # المواضعُ تدور على خلايا البدء بالترتيب ولكلٍّ شيءٌ جديدٌ ثابتٌ (يُسحَب مرّةً من البذرة): فالمحاولةُ k والمحاولةُ k + عددِ الخلايا متطابقتا الوضع، ومقارنةُ أوّل N بآخر N
    # (٢–٣ ب) لا يفسدها اختلافُ مواضع البدء بين النافذتين — كان ضجيجُها ±٤٠٪ في النسبة (٢٠ محاولةً من ١٦ موضعاً مسحوباً عشوائياً)
    placements = []
    for start in starts:
        things = thing_cells(settings, start, distance, near)
        if things:
            placements.append((start, things[int(rng.integers(len(things)))]))
    assert placements, "لا شيءَ جديداً ممكناً على هذه المسافة"
    out: list[TrialOutcome] = []
    for k in range(trials):
        start, thing = placements[k % len(placements)]
        world = TrialWorld(settings, seed * 10_000 + k + 1)
        world.arrange(start, thing)
        body = Body(settings)
        # الحاجةُ للجديد تبدأ عند حدّ النقص الشديد: عجزٌ مطبَّعٌ = `severe` في جهة الصعود
        body.levels["novelty"] = min(novelty.high, novelty.setpoint + settings.body.severe * novelty.span)
        agent.reset_plan()
        raw = raw_of(world.observe(), size)
        at_screen = at_thing = 0
        relief = 0.0
        for _ in range(length):
            action = agent.act(raw, body.snapshot(), explore=False)
            before = body.drive()
            body.live(world.step(ACTIONS[action]), relief=agent.relief)
            for name in NEEDS:
                if name != "novelty":
                    body.levels[name] = settings.needs[name].setpoint
            reward = before - body.drive()
            raw = raw_of(world.observe(), size)
            agent.observe(raw, body.snapshot(), reward)
            at_screen += world.agent in near
            at_thing += max(abs(world.agent[0] - thing[0]), abs(world.agent[1] - thing[1])) <= near_screen
            relief += agent.relief
        out.append(TrialOutcome(at_screen / length, at_thing / length, relief / length, body.levels["novelty"]))
    return out
