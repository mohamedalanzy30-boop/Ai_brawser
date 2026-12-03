"""ذاكرةُ المكان (النسخة ٢ من تصميم المرحلة ٢، 2026-10-28؛ وفي النسخة ٣ تملأ خاناتِ الحسّ الموجودة بدل أن تُضيف مداخل): خريطةُ اعتقادٍ يبنيها العاملُ من مشاهداته وحدها.

ما يُحرَس هنا:
 ١) **تُحدَّث من الرؤية**: ما في المدى يُكتب كما هو (طعامٌ ١ أو فراغ ٠)، وما لم يُرَ قطّ اعتقادُه المعدّلُ الأساسيّ المقدَّر لا رقمٌ مكتوب.
 ٢) **ما خرج من الرؤية يميل نحو المعدّل الأساسيّ بمعدّلٍ يُقدَّر من البيانات**: عالمٌ ساكنٌ ← k صغير فتبقى الذاكرةُ؛ وعالمٌ متقلّب ← k كبير فتتلاشى نحو ρ.
 ٣) **ملءُ الحسّ (النسخة ٣)**: حيث لا يُرى طعامٌ (أو شيءٌ جديد) تُملأ خانتا إزاحته الجاهزتان بإزاحة أحسن ما يُتذكَّر مضروبةً في اعتقاده ومقصوصة؛ وحيث يُرى فالرؤيةُ تغلب؛
    والحسُّ بالشكل نفسه (٢٩) بلا مداخلَ جديدة، وبلا ذاكرةٍ لا يُمسّ شيء.
 ٤) **لا تقرأ العالمَ**: بنيوياً (لا استيراد ولا اسم) وسلوكياً (مخرجُها دالّةٌ في سيل `RawSense` وحده).
 ٥) **نسيانُ العالم** (`reset_plan`) يمحو الخريطةَ ويُبقي ما قُدِّر عن العالم.
 ٦) المخطِّطُ: وزنُ المكافأة الأولى `first` يزيد درجةَ التسلسل بـ first × r̂₀ بالضبط.
"""

from __future__ import annotations

import ast
import itertools
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.agent.agent import Agent
from zubair.brain.agent.memory import SpatialMemory, cells_of
from zubair.brain.agent.planner import SENSE_CLIP, Planner
from zubair.brain.agent.senses import (
    BASE_DIM,
    CH_FOOD,
    CH_NEW,
    I_FOOD,
    I_FOOD_OFF,
    I_NEW,
    I_NEW_OFF,
    I_PROSPECT,
    PRIMARY_DIM,
    SENSE_DIM,
    Geometry,
    RawSense,
    derive,
    featurize,
)
from zubair.brain.agent.spec import DriveSpec, MemorySpec, PlannerSpec
from zubair.lab.bridge import drive_spec
from zubair.lab.phase2 import VARIANTS, variant_spec
from zubair.lab.settings import load_phase2
from zubair.world.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent / "zubair"
SIZE, RADIUS = 20, 3


def frame(pos: tuple[int, int], food: set[tuple[int, int]] = frozenset(), new: set[tuple[int, int]] = frozenset()) -> RawSense:
    """مشاهدةٌ نهاريةٌ كاملة المدى (٧×٧) من موضع `pos` لعالمٍ فيه `food` و`new` — كما يبنيها الجسرُ من العالم، دون أن تعرف الذاكرةُ من أين."""
    side = 2 * RADIUS + 1
    vision = np.zeros((side, side, 5), dtype=np.float32)
    for (x, y) in food:
        u, v = x - pos[0] + RADIUS, y - pos[1] + RADIUS
        if 0 <= u < side and 0 <= v < side:
            vision[u, v, CH_FOOD] = 1.0
    for (x, y) in new:
        u, v = x - pos[0] + RADIUS, y - pos[1] + RADIUS
        if 0 <= u < side and 0 <= v < side:
            vision[u, v, CH_NEW] = 1.0
    return RawSense(vision, np.ones((side, side), dtype=np.float32), np.zeros(4, dtype=np.float32), False, pos, SIZE)


def memory(**over) -> SpatialMemory:
    return SpatialMemory(replace(MemorySpec(), **over), SIZE)


# ————— ١) تُحدَّث من الرؤية —————


def test_ما_في_المدى_يُكتب_كما_هو_وما_لم_يُرَ_اعتقادُه_المعدّلُ_المقدَّر() -> None:
    m = memory()
    m.observe(frame((5, 5), food={(6, 5)}))
    belief = m.effective()[0].reshape(SIZE, SIZE)
    assert belief[6, 5] == pytest.approx(1.0) and belief[5, 5] == pytest.approx(0.0) and belief[4, 6] == pytest.approx(0.0)
    unseen = belief[15, 15]
    assert unseen == pytest.approx(m.base_rate()[0], rel=1e-5) and 0.0 < unseen < 0.2, "ما لم يُرَ قطّ: ρ المقدَّر لا رقمٌ مكتوب"
    # والمعدّلُ الأساسيّ يتحدّث من المشاهدات: خاناتٌ كثيرة بلا طعامٍ تُنزله عن فرضيّته الأولى
    start = memory().base_rate()[0]
    for x in range(3, 17, 3):
        m.observe(frame((x, 8)))
    assert m.base_rate()[0] < start


def test_قناة_الشيء_الجديد_منفصلةٌ_عن_الطعام() -> None:
    m = memory()
    m.observe(frame((10, 10), food={(11, 10)}, new={(9, 9)}))
    eff = m.effective().reshape(2, SIZE, SIZE)
    assert eff[0, 11, 10] == pytest.approx(1.0) and eff[1, 11, 10] == pytest.approx(0.0)
    assert eff[1, 9, 9] == pytest.approx(1.0) and eff[0, 9, 9] == pytest.approx(0.0)


def test_ما_أكله_يُرى_فارغاً_فيُمحى_من_الخريطة() -> None:
    m = memory()
    m.observe(frame((5, 5), food={(5, 5)}))
    assert m.effective()[0].reshape(SIZE, SIZE)[5, 5] == pytest.approx(1.0)
    m.observe(frame((5, 5)))  # أكله: رآه فارغاً
    assert m.effective()[0].reshape(SIZE, SIZE)[5, 5] == pytest.approx(0.0)


# ————— ٢) يميل ما غاب نحو المعدّل الأساسيّ بمعدّلٍ يُقدَّر —————


def _wander(m: SpatialMemory, world_flip: float, steps: int, seed: int) -> set[tuple[int, int]]:
    """عاملٌ يتنقّل بين موضعين متباعدين، في عالمٍ تتقلّب فيه حالةُ كلّ خانةٍ بالاحتمال `world_flip` في الدورة — فتُرى الخانات مراراً بعد غياب. يعيد حالَ العالم الأخيرة."""
    rng = np.random.default_rng(seed)
    state = rng.random((SIZE, SIZE)) < 0.1
    for t in range(steps):
        state ^= rng.random((SIZE, SIZE)) < world_flip
        # يقضي ١٥ دورة هنا ثم ١٥ هناك: كلُّ منطقةٍ تغيب عنه ١٥ دورةً بين الزيارتين
        pos = (4, 4) if (t // 15) % 2 == 0 else (14, 14)
        m.observe(frame(pos, food={(int(x), int(y)) for x, y in np.argwhere(state)}))
    return {(int(x), int(y)) for x, y in np.argwhere(state)}


def test_تقديرُ_المعدّل_يهبط_في_عالمٍ_ساكنٍ_ويرتفع_في_عالمٍ_متقلّب() -> None:
    still, noisy = memory(), memory()
    _wander(still, 0.0, 600, 1)
    _wander(noisy, 0.01, 600, 1)
    k_still, k_noisy = still.relaxation()[0], noisy.relaxation()[0]
    start = memory().relaxation()[0]
    assert k_still < start / 3, (k_still, start)
    assert k_noisy > 10 * k_still and k_noisy > start, (k_noisy, k_still)
    # ويُقدَّر الاتجاهان من البيانات: يتجدّد الفارغُ (r↑) ويزول الموجودُ (r↓) في العالم المتقلّب
    up, down = noisy.rates()
    assert up[0] > 1e-3 and down[0] > 1e-3


def test_ما_غاب_في_عالمٍ_متقلّب_يميل_نحو_المعدّل_الأساسيّ_وفي_الساكن_يبقى() -> None:
    def after_absence(world_flip: float) -> tuple[float, float]:
        m = memory()
        world = _wander(m, world_flip, 600, 2) | {(5, 4)}
        # خانةٌ رآها موجودةً الآن ثم غاب عنها: كم يبقى اعتقادُه بعد غيابٍ طويل؟ (والعالمُ كما هو في المشاهدتين)
        m.observe(frame((4, 4), food=world))
        for _ in range(300):
            m.observe(frame((16, 16), food=world))
        return float(m.effective()[0].reshape(SIZE, SIZE)[5, 4]), float(m.base_rate()[0])

    kept_still, _ = after_absence(0.0)
    kept_noisy, rho = after_absence(0.01)
    assert kept_still > 0.85, "عالمٌ ساكن: ما رُئي يبقى"
    assert kept_noisy < kept_still - 0.3, "عالمٌ متقلّب: يتلاشى"
    assert abs(kept_noisy - rho) < 0.1, "ويصل إلى المعدّل الأساسيّ المقدَّر ρ"


def test_المعدّلان_يُقدَّران_من_إعادة_الرؤية_بعد_غياب_لا_من_أكل_العاملِ_نفسِه() -> None:
    """أكلُ العامل (رؤيةٌ متصلة: كان وصار فارغاً بلا غياب) لا يُعدّ زوالاً للطعام في العالم."""
    m = memory()
    for _ in range(300):
        m.observe(frame((5, 5), food={(5, 5)}))
        m.observe(frame((5, 5)))  # أكله ثم رآه فارغاً بلا غياب
        m.observe(frame((5, 5), food={(5, 5)}))
    _, down = m.rates()
    assert down[0] < 1e-3, down


# ————— ٣) ملءُ الحسّ —————


def _filled(m: SpatialMemory, raw: RawSense) -> np.ndarray:
    """متّجهُ الحسّ كما يبنيه العامل: `featurize` ثم ملءُ الذاكرة."""
    feat = featurize(raw, Geometry(SIZE, RADIUS))
    m.fill(feat[None, :], RADIUS)
    return feat


def _out_of_view(m: SpatialMemory, pos: tuple[int, int]) -> np.ndarray:
    """حسٌّ فارغٌ من الطعام والجديد في الموضع `pos` (لا يرى شيئاً) تملؤه الذاكرةُ — أساسُه أصفارٌ إلا الموضع."""
    sense = np.zeros((1, SENSE_DIM), dtype=np.float32)
    sense[0, 0:2] = 2.0 * np.asarray(pos, dtype=np.float64) / (SIZE - 1) - 1.0
    return m.fill(sense, RADIUS)[0]


def test_حيث_لا_يُرى_طعامٌ_تُملأ_خانتا_إزاحته_بإزاحة_أحسن_طعامٍ_متذكَّر() -> None:
    m = memory()
    world = {(12, 10)}
    m.observe(frame((10, 10), food=world))
    for pos in ((10, 11), (11, 12), (14, 14)):  # يبتعد حتى يخرج الطعامُ من المدى
        m.observe(frame(pos, food=world))
    assert m.last_t.reshape(-1)[12 * SIZE + 10] < m.t, "وقد غاب عن الرؤية فعلاً"
    raw = frame((14, 14), food=world)
    assert raw.vision[:, :, CH_FOOD].sum() == 0, "ولا يُرى الآن"
    feat = _filled(m, raw)
    belief = float(m.table()[2][0][14 * SIZE + 14])
    assert belief > 0.95
    # الإزاحةُ (غرباً ٢ وشمالاً ٤) ÷ مدى الرؤية × الاعتقاد، ضمن القصّ
    assert feat[I_FOOD_OFF] == pytest.approx((12 - 14) / RADIUS * belief, abs=1e-5)
    assert feat[I_FOOD_OFF + 1] == pytest.approx((10 - 14) / RADIUS * belief, abs=1e-5)
    assert feat[I_FOOD] == 0.0, "علمُ «يُرى» لا يمسّه الملء: العاملُ لا يدّعي أنه يراه"


def test_الرؤيةُ_تغلب_الذاكرة_فما_يُرى_لا_يُمسّ_ولا_تتغيّر_مدخلاتُه() -> None:
    m = memory()
    m.observe(frame((5, 5), food={(18, 18)}))  # طعامٌ بعيدٌ متذكَّر
    m.observe(frame((10, 10), food={(11, 10), (18, 18)}))
    raw = frame((10, 10), food={(11, 10)})
    plain = featurize(raw, Geometry(SIZE, RADIUS))
    feat = _filled(m, raw)
    assert plain[I_FOOD] == 1.0 and plain[I_NEW] == 0.0
    without_new = np.delete(np.arange(SENSE_DIM), [I_NEW_OFF, I_NEW_OFF + 1])
    assert np.array_equal(feat[without_new], plain[without_new]), "طعامٌ مرئيّ: لا يُملأ شيءٌ فوق ما تراه العين (وقناةُ الجديد وحدها تُملأ لأنه لا يُرى)"


def test_الجديد_قناةٌ_منفصلة_تُملأ_وحدها_حين_يغيب_الجديد_ويُرى_الطعام() -> None:
    m = memory()
    m.observe(frame((9, 9), new={(9, 12)}))  # شيءٌ جديدٌ رآه ثم ابتعد
    m.observe(frame((9, 16)))
    raw = frame((9, 16), food={(9, 17)})
    plain = featurize(raw, Geometry(SIZE, RADIUS))
    feat = _filled(m, raw)
    assert plain[I_FOOD] == 1.0 and plain[I_NEW] == 0.0
    assert np.array_equal(feat[I_FOOD_OFF : I_FOOD_OFF + 2], plain[I_FOOD_OFF : I_FOOD_OFF + 2]), "الطعامُ مرئيّ فلا يُمسّ"
    assert feat[I_NEW_OFF + 1] < -0.5 and feat[I_NEW_OFF] == pytest.approx(0.0, abs=1e-6), "والجديدُ المتذكَّر شمالاً"


def test_الإزاحةُ_المملوءة_مقصوصةٌ_ومضروبةٌ_باعتقادها() -> None:
    m = memory(clip=1.0)
    world = {(18, 18)}
    m.observe(frame((16, 16), food=world))
    m.observe(frame((2, 2)))  # بعيدٌ جداً عن الطعام الذي رآه
    near = _out_of_view(m, (2, 2))
    assert abs(near[I_FOOD_OFF]) <= 1.0 + 1e-6 and abs(near[I_FOOD_OFF + 1]) <= 1.0 + 1e-6, "ضمن القصّ"
    dist = np.hypot(18 - 2, 18 - 2) / RADIUS
    assert dist > 1.0, "ولولا القصّ لتجاوزته"
    # اعتقادٌ نصفُه يُنصِّف الإزاحة: الإزاحةُ ∝ الاعتقاد
    wide = memory(clip=100.0)
    wide.observe(frame((16, 16), food=world))
    wide.observe(frame((2, 2)))
    full = _out_of_view(wide, (2, 2))
    belief = float(wide.table()[2][0][2 * SIZE + 2])
    assert full[I_FOOD_OFF] == pytest.approx((18 - 2) / RADIUS * belief, abs=1e-4)


def test_الموضعُ_المتخيَّل_الكسريّ_تُحسَب_إزاحتُه_منه_لا_من_أقرب_خلية() -> None:
    m = memory(clip=100.0)
    m.observe(frame((10, 10), food={(12, 10)}))
    m.observe(frame((16, 16)))
    sense = np.zeros((3, SENSE_DIM), dtype=np.float32)
    px = np.array([14.0, 14.4, 14.6])  # كسورٌ تقرّب إلى الخلية ١٤ ثم ١٤ ثم ١٥
    sense[:, 0] = 2.0 * px / (SIZE - 1) - 1.0
    sense[:, 1] = 2.0 * 10.0 / (SIZE - 1) - 1.0
    m.fill(sense, RADIUS)
    cells = cells_of(sense[:, :2], SIZE)
    assert np.allclose(cells[:, 0], px, atol=1e-5)
    # الهدفُ ثابتٌ (١٢،١٠) لكلّ الثلاثة، والإزاحةُ تتبع الكسر
    belief = m.table()[2][0][14 * SIZE + 10]
    assert np.allclose(sense[:, I_FOOD_OFF] * RADIUS / belief, 12.0 - px, atol=1e-3)


def test_بلا_طعامٍ_متذكَّر_يجذبه_أقربُ_ما_لم_يره_قطّ_لا_ما_رآه_فارغاً() -> None:
    m = memory()
    m.observe(frame((3, 3)))
    f = _out_of_view(m, (3, 3))
    # كلُّ ما في مداه رُئي فارغاً (اعتقادُه ٠)، فأحسنُ ما يُتذكَّر أقربُ خانةٍ لم تُرَ (اعتقادُها ρ) خارجَ المدى، واعتقادُها ضعيف
    dx, dy = f[I_FOOD_OFF] * RADIUS / m.table()[2][0][3 * SIZE + 3], f[I_FOOD_OFF + 1] * RADIUS / m.table()[2][0][3 * SIZE + 3]
    assert max(abs(dx), abs(dy)) >= RADIUS + 1 - 1e-6, (dx, dy)
    assert m.table()[2][0][3 * SIZE + 3] < 0.2


def test_الحسُّ_٢٩_مشتقّةً_وخانةُ_الأفق_والذاكرةُ_لا_تضيف_مداخلَ_غيرها_ولا_تغيّر_حجمَ_أيّ_شبكة() -> None:
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    with_mem = Agent(p2.agent, drive_spec(st), geo, seed=1)
    without = Agent(variant_spec(p2.agent, "nomem"), drive_spec(st), geo, seed=1)
    assert BASE_DIM == 29 and SENSE_DIM == BASE_DIM + 1 and I_PROSPECT == BASE_DIM, "النسخة ٤: خانةٌ واحدةٌ للأفق تملؤها الذاكرةُ بعد المشتقّة"
    raw = frame((10, 10), food={(11, 10)})
    a, b = with_mem._sense(raw), without._sense(raw)
    assert a.shape == b.shape == (SENSE_DIM,)
    skip_new = np.delete(np.arange(SENSE_DIM), [I_NEW_OFF, I_NEW_OFF + 1, I_PROSPECT])
    assert np.array_equal(a[skip_new], b[skip_new]), "طعامٌ مرئيّ: الذاكرةُ لا تمسّه (وتملأ قناةَ الجديد وحدها لأنه لا يُرى)"
    far = frame((10, 16), food={(11, 10)})  # خرج الطعامُ من المدى
    c, d = with_mem._sense(far), without._sense(far)
    assert np.any(c[I_FOOD_OFF : I_FOOD_OFF + 2] != 0.0) and np.all(d[I_FOOD_OFF : I_FOOD_OFF + 2] == 0.0)
    other = np.delete(np.arange(SENSE_DIM), [I_FOOD_OFF, I_FOOD_OFF + 1, I_NEW_OFF, I_NEW_OFF + 1, I_PROSPECT])
    assert np.array_equal(c[other], d[other]), "وما سوى خانات الإزاحة الأربع من الحسّ لا يتغيّر"
    assert with_mem.model.net.parameters() == without.model.net.parameters() and with_mem.value.net.parameters() == without.value.net.parameters()
    assert "nomem" in VARIANTS and variant_spec(p2.agent, "nomem").memory.enabled is False


def test_التخيّل_يملأ_إزاحةَ_الطعام_من_الموضع_المتخيَّل_حيث_لا_يُرى() -> None:
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = Agent(p2.agent, drive_spec(st), geo, seed=1)
    agent.memory.observe(frame((10, 10), food={(12, 10)}))
    agent.memory.observe(frame((10, 16)))
    sense = np.zeros((3, SENSE_DIM), dtype=np.float32)
    sense[:, 0:2] = [[-0.5, 0.0], [0.0, 0.0], [0.5, 0.0]]
    dev = np.zeros((3, 4), dtype=np.float32)
    nxt, _ = agent._imagine(sense, dev, np.array([5, 5, 5]))  # «يرتاح»: لا يتحرّك
    assert nxt.shape == (3, SENSE_DIM)
    assert np.all(nxt[:, I_FOOD] == 0.0), "لا يُرى طعامٌ في المتخيَّل"
    px = cells_of(nxt[:, :2], SIZE)[:, 0]  # الموضعُ المتخيَّل كسريّ ولا يُقرَّب
    belief = agent.memory.table()[2][0][np.rint(px).astype(int) * SIZE + np.rint(cells_of(nxt[:, :2], SIZE)[:, 1]).astype(int)]
    assert np.allclose(nxt[:, I_FOOD_OFF] * RADIUS / belief, 12.0 - px, atol=1e-3), (nxt[:, I_FOOD_OFF], px)


def test_المخطِّطُ_لا_يقصّ_إزاحةَ_الذاكرة_المتخيَّلة_دون_قصّها_هي() -> None:
    """عطبٌ قِيس في النسخة ٣: قصُّ الحسّ المتخيَّل في المخطِّط (±١٫٥ المصمَّم لحسّ النسخة ١) كان يقصّ إزاحةَ الذاكرة (حتى ٢٫٥) فتصير مسطّحةً لكلّ طعامٍ أبعدَ من ٤٫٥ خلايا
    في التخيّل وحده، ويرتاح العاملُ جائعاً (حركتُه نحو الهدف المتذكَّر كالصدفة: ٥٠٪). إصلاحُه: قصُّ الحسّ المتخيَّل لا يقلّ عن قصّ الملء."""
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = Agent(p2.agent, drive_spec(st), geo, seed=1)
    assert p2.agent.memory.clip <= SENSE_CLIP, "قصُّ التخيّل لا يقلّ عن قصّ الملء"
    agent.memory.observe(frame((13, 8), food={(14, 8)}))
    agent.memory.observe(frame((3, 8)))
    sense = agent._sense(frame((3, 8)))
    assert sense[I_FOOD_OFF] == pytest.approx(p2.agent.memory.clip, abs=1e-5), "طعامٌ متذكَّر على بُعد ١١ خلية: إزاحةٌ مقصوصةٌ إلى حدّ الملء"
    seen: list[float] = []

    def leaf(s: np.ndarray, d: np.ndarray) -> np.ndarray:
        seen.append(float(s[0, I_FOOD_OFF]))
        return np.zeros(len(s))

    spec = replace(p2.agent.planner, horizon=1, sequences=1, method="shoot", warm=0, mix=0.0, first=0.0)
    planner = Planner(spec, 0.95, agent.drive, agent._imagine, leaf, 7, seed=1)
    planner._score(np.array([[5]]), sense, np.zeros(4, dtype=np.float32))
    assert seen and seen[0] > 2.0, ("وبعد خطوةٍ متخيَّلة تبقى الإزاحةُ فوق ١٫٥", seen)


def test_مدخلُ_نموذج_العالم_لا_يرى_ما_ملأته_الذاكرة() -> None:
    """النموذجُ يتنبّأ بديناميكا العالم؛ والذاكرةُ حالٌ مشتقّةٌ من الخريطة تدخل القيمةَ وحدها: مشتقّتُه تُعاد من الأوّلية، فخاناتُ الإزاحة المملوءة لا تصله."""
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = Agent(p2.agent, drive_spec(st), geo, seed=1)
    a = np.zeros(SENSE_DIM, dtype=np.float32)
    b = a.copy()
    b[I_FOOD_OFF : I_FOOD_OFF + 2] = 0.7  # ملأته الذاكرةُ (لا طعامَ مرئيّ)
    dev = np.zeros(4, dtype=np.float32)
    assert np.array_equal(agent.model.inputs(a, dev, 3), agent.model.inputs(b, dev, 3))
    assert agent.model.in_dim == (BASE_DIM + 4 + 1) * 8 + 7, "الحسُّ الأساسيّ (٢٩) وحاجاتُه (٤) وإشباعُ الجديد الجاري (١)"
    assert PRIMARY_DIM == 22 and np.array_equal(derive(a[None, :PRIMARY_DIM], geo)[0], a[:BASE_DIM]), "والمشتقّةُ من الأوّلية وحدها"


# ————— ٤) لا تقرأ العالم —————


def test_الذاكرةُ_لا_تستورد_العالمَ_ولا_إعداداتِه_ولا_تذكرهما() -> None:
    path = ROOT / "brain" / "agent" / "memory.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(("." * node.level) + node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    assert not {m for m in imported if "world" in m or "lab" in m or "settings" in m}, imported
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not {"World", "Settings", "food_regrow", "object_every", "regrow"} & names


def test_مخرجُ_الذاكرة_دالّةٌ_في_سيل_المشاهدات_وحده() -> None:
    """نسختان تأكلان السيلَ نفسَه بالمشاهدات نفسها تعطيان الأرقامَ نفسها (لا مصدرَ ثانيَ للمعلومات: لا عالمَ ولا ساعة ولا عشوائية)."""
    stream = [frame((x, 8), food={(x + 1, 8)} if x % 4 == 0 else set()) for x in range(2, 18)]
    a, b = memory(), memory()
    for raw in stream:
        a.observe(raw)
    for raw in stream:
        b.observe(raw)
    assert np.array_equal(a.effective(), b.effective()) and a.summary() == b.summary()
    for pos in ((3, 3), (15, 9)):
        assert np.array_equal(_out_of_view(a, pos), _out_of_view(b, pos))


# ————— ٥) نسيانُ العالم —————


def test_نسيانُ_العالم_يمحو_الخريطةَ_ويُبقي_ما_قُدِّر_عن_العالم() -> None:
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = Agent(p2.agent, drive_spec(st), geo, seed=1)
    for x in range(3, 17, 2):
        agent.memory.observe(frame((x, 8), food={(x, 9)}))
    rho, k = agent.memory.base_rate().copy(), agent.memory.relaxation().copy()
    assert (agent.memory.last_t >= 0).any()
    agent.reset_plan()
    assert not (agent.memory.last_t >= 0).any() and agent.memory.effective()[0].max() == pytest.approx(rho[0], rel=1e-5)
    assert np.array_equal(agent.memory.base_rate(), rho) and np.array_equal(agent.memory.relaxation(), k)


# ————— ٦) وزنُ المكافأة الأولى في المخطِّط —————


def test_first_يزيد_درجةَ_التسلسل_بـfirst_في_مكافأته_الأولى_بالضبط() -> None:
    drive = DriveSpec(*(np.array([v], dtype=np.float64) for v in (0.0, 1.0, 1.0, -1.0, 1.0)))

    def step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        eat = (actions == 4) & (sense[:, 0] > 0.5)
        return sense.copy(), (dev + 0.5 * eat[:, None]).astype(np.float32)

    base = PlannerSpec(sequences=4, horizon=3, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0)
    seqs = np.array([[4, 5, 5], [5, 4, 5], [5, 5, 4], [5, 5, 5]])
    sense, dev = np.array([1.0], dtype=np.float32), np.array([-0.5], dtype=np.float32)
    plain = Planner(base, 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    boosted = Planner(replace(base, first=2.0), 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    plain.plan(sense, dev, sequences=seqs)
    chosen = boosted.plan(sense, dev, sequences=seqs)
    gap = boosted.last_scores - plain.last_scores
    assert gap[0] == pytest.approx(2.0 * 0.25) and np.allclose(gap[1:], 0.0), "r̂₀ = D قبل (٠٫٥²) − D بعد (٠) = ٠٫٢٥ للتسلسل الأوّل وحده"
    assert chosen == 4
    assert boosted.last_scores[0] - boosted.last_scores[1] > plain.last_scores[0] - plain.last_scores[1], "وفرقُ أكلِ الآن عن أكلِ بعد خطوةٍ يكبر بالوزن"


def test_first_مكسبٌ_فقط_فالمكافأةُ_السالبة_الأولى_لا_تُعاقَب_بها_الحركة() -> None:
    """وزنُ المكافأة الأولى يُضاف حين تكون موجبة وحدها: وإلا غلا كلُّ ما يزيد D (كلُّ حركةٍ تكلّف) ثلاثة أضعاف فيقلّ تحرّكه (قِيس: وصولٌ ٠٫٧٩ ← ٠٫٤٧)."""
    drive = DriveSpec(*(np.array([v], dtype=np.float64) for v in (0.0, 1.0, 1.0, -1.0, 1.0)))

    def step(sense: np.ndarray, dev: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return sense.copy(), (dev - 0.3 * (actions == 0)[:, None]).astype(np.float32)  # التحرّك يبعده عن المثلى

    base = PlannerSpec(sequences=2, horizon=2, epsilon=0.0, epsilon_start=0.0, epsilon_decay=0, warm=0, mutate=0.0)
    seqs = np.array([[0, 5], [5, 5]])
    sense, dev = np.array([0.0], dtype=np.float32), np.array([-0.1], dtype=np.float32)
    plain = Planner(base, 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    boosted = Planner(replace(base, first=5.0), 0.95, drive, step, lambda s, d: np.zeros(len(s)), 7, seed=1)
    plain.plan(sense, dev, sequences=seqs)
    boosted.plan(sense, dev, sequences=seqs)
    assert plain.last_scores[0] < plain.last_scores[1], "الحركةُ تزيد D فمكافأتُها الأولى سالبة"
    assert np.allclose(boosted.last_scores, plain.last_scores), "ولا يُضاف لها شيء"


def test_الهدفُ_يُختار_بالاعتقاد_المخصوم_بالمسافة_reach() -> None:
    """طعامٌ قريب ضعيفُ الاعتقاد وبعيدٌ قويُّه: يفوز ما يعظّم `اعتقاد × reach^مانهاتن` — أيُّ ما تقرّبه القيمةُ المتعلَّمة أصلاً (≈ γ^مسافة × مكافأة)."""
    m = memory(reach=0.9)
    # الخانة (12،10) رُئيت موجودةً ثم قلّ اعتقادُها، و(16،10) رُئيت موجودةً حديثاً: من (10،10) المسافتان ٢ و٦
    m.observe(frame((10, 10), food={(12, 10)}))
    m.belief[0, 12, 10] = 0.40
    m.observe(frame((16, 10), food={(16, 10)}))
    m._eff = None
    m._table = None
    tx, ty, tb = m.table()
    here = 10 * SIZE + 10
    near_score, far_score = 0.40 * 0.9**2, float(m.effective()[0][16 * SIZE + 10]) * 0.9**6
    assert (tx[0][here], ty[0][here]) == ((12.0, 10.0) if near_score > far_score else (16.0, 10.0))
    # وبخصمٍ أشدّ تغلب القريبةُ الضعيفة
    strict = memory(reach=0.5)
    strict.observe(frame((10, 10), food={(12, 10)}))
    strict.belief[0, 12, 10] = 0.40
    strict.observe(frame((16, 10), food={(16, 10)}))
    strict._eff = None
    strict._table = None
    sx, sy, _ = strict.table()
    assert (sx[0][here], sy[0][here]) == (12.0, 10.0)
    assert float(tb[0][here]) > 0.0


# ————— ٧) عائدُ n خطوة —————


def test_عائدُ_n_خطوة_مجموعٌ_مخصوم_من_الانتقالات_التالية_ويقصر_قربَ_رأس_الحلقة() -> None:
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    spec = replace(p2.agent, replay=6, value=replace(p2.agent.value, nstep=3))
    agent = Agent(spec, drive_spec(st), geo, seed=1)
    gamma = spec.value.gamma
    agent._rr[:] = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    agent._rs2[:, 0] = np.arange(10, 16)
    agent._ptr = 5  # أحدثُ انتقالٍ في الخانة ٤، وأقدمُها ٥ (الحلقةُ ممتلئة)
    returns, boot, discount = agent._nstep(np.array([0, 3, 4, 5]))
    assert returns[0] == pytest.approx(1.0 + gamma * 2.0 + gamma**2 * 3.0) and boot[0, 0] == 12 and discount[0] == pytest.approx(gamma**3)
    assert returns[1] == pytest.approx(4.0 + gamma * 5.0) and boot[1, 0] == 14 and discount[1] == pytest.approx(gamma**2), "قربَ الرأس: ما بعد الأحدث لم يقع بعد"
    assert returns[2] == pytest.approx(5.0) and boot[2, 0] == 14 and discount[2] == pytest.approx(gamma), "الأحدثُ وحده: خطوةٌ واحدة (TD(0))"
    assert returns[3] == pytest.approx(6.0 + gamma * 1.0 + gamma**2 * 2.0) and boot[3, 0] == 11, "والأقدمُ يتّصل بما بعده عبر نهاية الحلقة"
    plain = Agent(replace(spec, value=replace(spec.value, nstep=1)), drive_spec(st), geo, seed=1)
    assert plain.spec.value.nstep == 1, "ويبقى TD(0) الخيارَ الافتراضيّ كما في الخطّة"


def test_إعداداتُ_الذاكرة_في_النسخة_٣_باقيةٌ_في_النسخة_٤() -> None:
    p2 = load_phase2()
    assert p2.version == 4
    mem = p2.agent.memory
    assert mem.enabled and mem.reach == 0.95 and mem.prior_present == 0.05 and mem.clip == 2.5
    assert p2.agent.planner.first == 1.0 and p2.agent.value.nstep == 1
    assert p2.raw["spec_planner"]["first"] == 0.0, "الخطّة حرفاً لا وزنَ إضافياً فيها"


# ————— ٨) محاولاتُ التذكّر (للإعلام) —————


class _Rememberer:
    """عاملٌ مكتوبٌ باليد بذاكرةٍ حقيقية: يمشي إلى أحسن ما تتذكّره (أو إلى الطعام المرئيّ)، وبلا ذاكرةٍ يتحرّك عشوائياً."""

    relief = 0.0

    def __init__(self, geo: Geometry, seed: int = 0) -> None:
        self.memory = SpatialMemory(MemorySpec(), geo.size)
        self.size = geo.size
        self.rng = np.random.default_rng(seed)
        self.firsts: list[bool] = []

    def reset_plan(self) -> None:
        self.memory.forget_map()

    def act(self, raw: RawSense, levels, *, explore: bool = True) -> int:
        self.memory.observe(raw)
        if not self.memory.enabled:
            return int(self.rng.integers(0, 4))
        tx, ty, _ = self.memory.table()
        here = raw.pos[0] * self.size + raw.pos[1]
        dx, dy = tx[0][here] - raw.pos[0], ty[0][here] - raw.pos[1]
        if dx == 0 and dy == 0:
            return int(self.rng.integers(0, 4))
        if abs(dx) >= abs(dy):
            return 2 if dx > 0 else 3
        return 1 if dy > 0 else 0


def test_محاولةُ_التذكّر_تقيس_ما_تضيفه_الذاكرةُ_لعاملٍ_يمشي_إلى_ما_يتذكّر() -> None:
    from zubair.lab.run import RECALL_MAX, recall_attempts

    st = load_settings()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = _Rememberer(geo)
    on = recall_attempts(agent, st, seed=7, attempts=40, hungry_energy=0.45)  # type: ignore[arg-type]
    off = recall_attempts(agent, st, seed=7, attempts=40, hungry_energy=0.45, memory=False)  # type: ignore[arg-type]
    assert np.mean([r.reached for r in on]) >= 0.9, "يعود إلى ما رآه"
    assert np.mean([r.reached for r in off]) <= 0.5, "وبتعطيل الذاكرة وقت الاختبار يتخبّط"
    assert all(st.world.vision_day < r.manhattan <= RECALL_MAX for r in on), "ومسافةُ العودة خارج المدى المرئيّ وضمن الحدّ"
    assert agent.memory.enabled, "ويُعاد تفعيلُ الذاكرة بعد الاختبار"
    assert on[0].manhattan == off[0].manhattan, "والمحاولاتُ نفسُها في الحالتين (بذرةٌ واحدة)"


# ————— النسخة ٤: «الأفق» وسلسلةُ الحالتين —————


def _fill_at(m: SpatialMemory, x: float, y: float) -> np.ndarray:
    """الحسُّ الكامل عند الموضع (بالخلايا، كسريّاً) كما يملؤه `fill` من خريطة الذاكرة."""
    sense = np.zeros((1, SENSE_DIM), dtype=np.float32)
    sense[0, 0] = 2.0 * x / (SIZE - 1) - 1.0
    sense[0, 1] = 2.0 * y / (SIZE - 1) - 1.0
    return m.fill(sense, RADIUS)[0]


def test_الأفقُ_صفرٌ_ما_لم_يُفعَّل_ولا_يمسّ_غيرَه_من_الحسّ() -> None:
    off, on = memory(), memory(prospect=True)
    for m in (off, on):
        m.observe(frame((10, 10), food={(12, 10)}))
        m.observe(frame((10, 16)))
    a, b = _fill_at(off, 10.0, 16.0), _fill_at(on, 10.0, 16.0)
    assert a[I_PROSPECT] == 0.0 and b[I_PROSPECT] > 0.0
    assert np.array_equal(np.delete(a, I_PROSPECT), np.delete(b, I_PROSPECT))


def test_الأفقُ_جذرُ_اعتقادِ_أحسن_طعامٍ_في_الخريطة_مخصوماً_بالمسافة_ويهبط_بالبُعد() -> None:
    m = memory(prospect=True)
    m.observe(frame((10, 10), food={(12, 10)}))
    m.observe(frame((10, 16)))  # خرج الطعامُ من الرؤية ولا يزال متذكَّراً (اعتقادُه ١)
    gamma = m.gamma
    on_it = _fill_at(m, 12.0, 10.0)[I_PROSPECT]
    assert on_it == pytest.approx(1.0, abs=1e-3), "واقفٌ على طعامٍ متذكَّر"
    values = [_fill_at(m, 12.0 - d, 10.0)[I_PROSPECT] for d in range(0, 11)]
    assert all(a >= b for a, b in itertools.pairwise(values)), values
    assert values[3] == pytest.approx(np.sqrt(gamma**3), abs=2e-3) and values[10] == pytest.approx(np.sqrt(gamma**10), abs=2e-3)
    # ويمتدّ أبعدَ من إزاحةٍ مقصوصةٍ بـ٢٫٥ (٧٫٥ خلايا): الإزاحةُ المملوءة مسطّحة والأفقُ لا يزال يميّز ١٠ من ١٥
    far = [_fill_at(m, x, 10.0)[I_PROSPECT] for x in (2.0, 7.0)]  # الطعامُ على ١٠ و٥ خلايا شرقاً
    assert far[1] > far[0] > 0.0
    clipped = [abs(_fill_at(m, x, 10.0)[I_FOOD_OFF]) for x in (0.0, 1.0)]
    assert clipped[0] == pytest.approx(clipped[1], abs=1e-4) and clipped[0] == pytest.approx(m.spec.clip, abs=1e-4), "الإزاحةُ مقصوصة"


def test_الأفقُ_يُحسَب_في_التخيّل_من_الموضع_المتخيَّل_على_خريطة_اللحظة() -> None:
    st, p2 = load_settings(), load_phase2()
    geo = Geometry(st.world.size, st.world.vision_day)
    agent = Agent(replace(p2.agent, memory=replace(p2.agent.memory, prospect=True)), drive_spec(st), geo, seed=1)
    agent.memory.observe(frame((10, 10), food={(12, 10)}))
    agent.memory.observe(frame((10, 16)))
    sense = np.zeros((3, SENSE_DIM), dtype=np.float32)
    sense[:, 0:2] = [[-0.5, 0.0], [0.0, 0.0], [0.5, 0.0]]
    nxt, _ = agent._imagine(sense, np.zeros((3, 4), dtype=np.float32), np.array([5, 5, 5]))
    assert nxt.shape == (3, SENSE_DIM) and np.all(nxt[:, I_PROSPECT] > 0.0) and np.all(nxt[:, I_PROSPECT] <= 1.0)
    px = cells_of(nxt[:, :2], SIZE)
    assert np.argmax(nxt[:, I_PROSPECT]) == int(np.argmin(np.abs(px[:, 0] - 12.0) + np.abs(px[:, 1] - 10.0)))


def test_سلسلةُ_الحالتين_تُرجع_الخانةَ_الغائبة_المحتملةَ_بقدر_غيابها_ويبقى_الموجودُ_ما_لم_يُرَ_غيرُه() -> None:
    mixture, markov = memory(), memory(relax="markov")
    for m in (mixture, markov):
        m.observe(frame((10, 10), food={(12, 10)}))  # (12,10) فيه طعامٌ و(9,10) فارغ
        for _ in range(3):
            m.observe(frame((10, 16)))  # يغيب عن الرؤية
    empty0 = markov.effective()[0].reshape(SIZE, SIZE)[9, 10]
    for _ in range(3000):
        markov.observe(frame((10, 16)))
        mixture.observe(frame((10, 16)))
    eff_markov, eff_mix = markov.effective()[0].reshape(SIZE, SIZE), mixture.effective()[0].reshape(SIZE, SIZE)
    assert eff_markov[12, 10] > 0.7 and eff_markov[12, 10] > eff_mix[12, 10], "الطعامُ لا يزول وهو بعيدٌ عن العين (إلا بمعدّل زوالٍ لم يُرَ في البيانات)"
    assert eff_markov[9, 10] > empty0 + 0.005, "وفارغٌ غاب ٣٠٠٠ دورة يرتفع احتمالُ أن يكون فيه طعامٌ جديد"
    assert eff_markov[9, 10] > 5 * eff_mix[9, 10], "النسخةُ ٣ تميله نحو المعدّل الأساسيّ الصغير (ρ) بمعدّلٍ أصغر فلا إشارةَ استكشافٍ تُذكَر"
